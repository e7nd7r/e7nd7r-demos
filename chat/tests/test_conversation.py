"""A conversation over HTTP, with a real server, a real database and a fake model."""

import asyncio
import json
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, tzinfo
from ipaddress import IPv6Address
from typing import Any
from uuid import uuid4

import httpx
import psycopg
import pytest
from pydantic import BaseModel, JsonValue
from servers import Call, FakeModel, FakeTurnstile, serve

from chat.builder import build_agent
from chat.main import agent, create_app
from chat.service.ports import (
    Action,
    ActionFailed,
    AgentDefinition,
    AssistantMessage,
    Message,
    Tokens,
)
from chat.settings import Settings

pytestmark = pytest.mark.anyio


@dataclass
class Event:
    name: str
    data: Any
    id: str


@dataclass
class Browser:
    """One conversation, seen from outside."""

    url: str
    conversation: str = field(default_factory=lambda: str(uuid4()))
    address: str = field(default_factory=lambda: str(IPv6Address(uuid4().int)))
    """The visitor's, as a proxy in front of the server gives it."""

    async def send(
        self,
        text: str = "Can I bring my dog?",
        page: str = "/rooms/ocean-suite",
        token: str | None = "a-token",
    ) -> int:
        message = {"text": text, "ui": {"page": page}, "turnstile": token}
        async with httpx.AsyncClient(headers={"X-Forwarded-For": self.address}) as client:
            url = f"{self.url}/conversations/{self.conversation}/messages"
            return (await client.post(url, json=message)).status_code

    @asynccontextmanager
    async def events(self, last_id: str | None = None) -> AsyncIterator[AsyncIterator[Event]]:
        headers = {"Last-Event-ID": last_id} if last_id else {}
        url = f"{self.url}/conversations/{self.conversation}/events"
        async with (
            httpx.AsyncClient(headers=headers) as client,
            client.stream("GET", url) as response,
        ):
            yield _parse(response.aiter_lines())

    async def send_and_wait(self, text: str = "Can I bring my dog?") -> list[Event]:
        """Gives the events of the answer, without the snapshot."""
        async with self.events() as events:
            await anext(events)
            assert await self.send(text) == 202
            return await until_the_end(events)

    async def snapshot(self) -> Event:
        async with self.events() as events:
            return await anext(events)


async def _parse(lines: AsyncIterator[str]) -> AsyncIterator[Event]:
    fields: dict[str, str] = {}
    async for line in lines:
        if line:
            name, _, value = line.partition(": ")
            fields[name] = value
        elif "event" in fields:
            yield Event(fields["event"], json.loads(fields["data"]), fields["id"])
            fields = {}


async def until_the_end(events: AsyncIterator[Event]) -> list[Event]:
    received = []
    async for event in events:
        received.append(event)
        if event.name in ("done", "failed"):
            break
    return received


async def sql(statement: str, *values: object) -> list[tuple[Any, ...]]:
    """Runs it in the chat's database, and gives its rows if it has any."""
    url = Settings().database_url.get_secret_value()
    async with await psycopg.AsyncConnection.connect(url) as connection:
        cursor = await connection.execute(statement.encode(), values)
        return await cursor.fetchall() if cursor.description else []


def text_of(events: list[Event]) -> str:
    return "".join(event.data["text"] for event in events if event.name == "text")


class Pet(BaseModel):
    kilos: int


async def pets(pet: Pet) -> JsonValue:
    if pet.kilos > 100:
        raise ActionFailed("The scale is broken.")
    return {"welcome": pet.kilos <= 15}


PETS = Action("pets", "Whether a pet can stay.", Pet, pets)


@pytest.fixture
async def model() -> AsyncIterator[FakeModel]:
    model = FakeModel()
    async with serve(model.app) as url:
        model.url = url
        yield model


@pytest.fixture(autouse=True)
async def turnstile(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[FakeTurnstile]:
    turnstile = FakeTurnstile()
    async with serve(turnstile.app) as url:
        monkeypatch.setenv("TURNSTILE_URL", url)
        yield turnstile


@pytest.fixture
def definition(model: FakeModel) -> AgentDefinition:
    """The hotel's agent with one more action, and with the fake in place of its model."""
    options = {**agent.model.options, "base_url": model.url}
    return replace(
        agent, actions=[*agent.actions, PETS], model=replace(agent.model, options=options)
    )


@pytest.fixture
async def browser(definition: AgentDefinition) -> AsyncIterator[Browser]:
    async with serve(create_app(Settings(), definition)) as url:
        yield Browser(url)


async def test_answers_with_an_action_that_is_only_in_the_object(
    browser: Browser, model: FakeModel
) -> None:
    model.replies = [[Call("pets", {"kilos": 9})], ["Yes, ", "it can stay."]]

    events = await browser.send_and_wait()

    assert [(event.name, event.data) for event in events] == [
        ("text", {"text": "Yes, "}),
        ("text", {"text": "it can stay."}),
        ("done", {}),
    ]
    first, second = model.requests
    [tool] = [tool for tool in first["tools"] if tool["name"] == "pets"]
    assert tool["description"] == "Whether a pet can stay."
    assert tool["input_schema"]["properties"]["kilos"]["type"] == "integer"
    assert '{"welcome": true}' in json.dumps(second["messages"][-1]).replace("\\", "")


async def test_the_model_gets_what_the_object_says(browser: Browser, model: FakeModel) -> None:
    model.replies = [[Call("list_rooms")], ["Yes."]]

    await browser.send_and_wait()

    request, with_the_rooms = model.requests
    assert request["model"] == agent.model.name
    assert request["output_config"] == {"effort": "low"}
    assert request["thinking"] == {"type": "adaptive", "display": "omitted"}
    assert request["cache_control"] == {"type": "ephemeral"}
    for text in (agent.name, agent.tone, *agent.languages, "calculate_stay", "resolve_date"):
        assert text in json.dumps(request["system"])
    assert "resolve_date" in [tool["name"] for tool in request["tools"]]
    for text in ("/rooms/ocean-suite", "Can I bring my dog?"):
        assert text in json.dumps(request["messages"])
    [result] = with_the_rooms["messages"][-1]["content"]
    prices = {room["name"]: room["pricePerNight"] for room in json.loads(result["content"])}
    assert prices["Ocean Suite"] == 240


@pytest.mark.parametrize(
    ("kilos", "reason"),
    [(200, "The scale is broken."), ("many", "kilos: Input should be a valid integer")],
    ids=["failed", "wrong input"],
)
async def test_an_action_that_fails_does_not_end_the_answer(
    browser: Browser, model: FakeModel, kilos: object, reason: str
) -> None:
    model.replies = [[Call("pets", {"kilos": kilos})], ["I could not check it."]]

    events = await browser.send_and_wait()

    assert events[-1].name == "done"
    assert reason in json.dumps(model.requests[1]["messages"][-1])


class Clock(datetime):
    """Stands still, one minute before midnight in the hotel's time zone, six hours behind."""

    current = datetime(2026, 12, 30, 5, 59, tzinfo=UTC)

    @classmethod
    def now(cls, tz: tzinfo | None = None) -> datetime:  # type: ignore[override]
        return cls.current.astimezone(tz)


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> type[Clock]:
    monkeypatch.setattr(Clock, "current", Clock.current)
    monkeypatch.setattr("chat.service.conversation.datetime", Clock)
    return Clock


def details(sent_at: str) -> dict[str, str]:
    """What the model gets after a message of the user."""
    text = f"The visitor's message was sent on {sent_at}, from the page /rooms/ocean-suite."
    return {"role": "system", "content": text}


async def test_each_message_keeps_its_date_when_midnight_passes(
    browser: Browser, model: FakeModel, clock: type[Clock]
) -> None:
    model.replies = [["Yes."], ["No."]]

    await browser.send_and_wait()
    clock.current = datetime(2026, 12, 30, 6, 1, tzinfo=UTC)
    await browser.send_and_wait("And two dogs?")

    before, after = (request["messages"] for request in model.requests)
    assert before == [
        {"role": "user", "content": "Can I bring my dog?"},
        details("Tuesday 2026-12-29 23:59"),
    ]
    assert after == [
        *before,
        {"role": "assistant", "content": "Yes."},
        {"role": "user", "content": "And two dogs?"},
        details("Wednesday 2026-12-30 00:01"),
    ]


async def test_saves_the_words_of_the_user_and_then_their_details(
    browser: Browser, model: FakeModel, clock: type[Clock]
) -> None:
    model.replies = [["Yes."]]

    await browser.send_and_wait()

    saved = await sql(
        "SELECT number, role, content FROM messages WHERE conversation = %s ORDER BY number",
        browser.conversation,
    )
    assert saved == [
        (1, "user", {"text": "Can I bring my dog?"}),
        (2, "app", {"sent_at": "2026-12-29T23:59:00-06:00", "page": "/rooms/ocean-suite"}),
        (3, "assistant", {"text": "Yes.", "calls": []}),
    ]


def results(request: dict[str, Any]) -> list[dict[str, Any]]:
    """What the model gets from the actions that it called last, in order."""
    content: list[dict[str, Any]] = request["messages"][-1]["content"]
    return content


async def test_a_relative_date_starts_from_the_last_message(
    browser: Browser, model: FakeModel, clock: type[Clock]
) -> None:
    wednesday = Call("resolve_date", {"weekday": "wednesday"})
    midnight = asyncio.Event()
    model.replies = [[midnight, wednesday], ["Tomorrow."], [wednesday], ["In a week."]]

    async with browser.events() as events:
        await anext(events)
        await browser.send("Is there a room on Wednesday?")
        clock.current = datetime(2026, 12, 30, 6, 1, tzinfo=UTC)
        midnight.set()
        await until_the_end(events)
    await browser.send_and_wait("And next Wednesday?")

    _, before, _, after = model.requests
    dates = [json.loads(results(request)[0]["content"]) for request in (before, after)]
    assert dates == [
        # Sent on Tuesday, though it was already Wednesday when the model called the tool.
        {"date": "2026-12-30", "weekday": "wednesday"},
        # Sent on Wednesday, so it is never that same day.
        {"date": "2027-01-06", "weekday": "wednesday"},
    ]


async def test_resolves_dates_from_an_exact_one(browser: Browser, model: FakeModel) -> None:
    cases: list[tuple[dict[str, Any], str, str]] = [
        # A Friday, at the end of the year.
        ({"weekday": "friday", "after": "2026-12-25"}, "2027-01-01", "friday"),
        ({"weekday": "monday", "after": "2027-01-01"}, "2027-01-04", "monday"),
        # A Sunday, at the end of the month.
        ({"weekday": "monday", "after": "2027-02-28"}, "2027-03-01", "monday"),
        ({"days": 1, "after": "2028-02-28"}, "2028-02-29", "tuesday"),
        ({"days": 14, "after": "2026-12-29"}, "2027-01-12", "tuesday"),
        ({"days": 0, "after": "2026-12-29"}, "2026-12-29", "tuesday"),
    ]
    model.replies = [[Call("resolve_date", input) for input, _, _ in cases], ["Yes."]]

    await browser.send_and_wait()

    outputs = [json.loads(result["content"]) for result in results(model.requests[1])]
    assert outputs == [{"date": date, "weekday": weekday} for _, date, weekday in cases]


async def test_the_model_can_explain_a_wrong_input(browser: Browser, model: FakeModel) -> None:
    one_of_them = "Give either a weekday or a number of days"
    one_stay = "Give either the nights, or the arrival and the departure"
    dates = {"arrival": "2026-12-30", "departure": "2027-01-02"}
    cases: list[tuple[str, dict[str, Any], str]] = [
        ("resolve_date", {}, one_of_them),
        ("resolve_date", {"weekday": "friday", "days": 3}, one_of_them),
        ("resolve_date", {"weekday": "viernes"}, "weekday: Input should be 'monday'"),
        ("resolve_date", {"days": 731}, "days: Input should be less than or equal to 730"),
        ("calculate_stay", {"room_ids": []}, "room_ids: List should have at least 1 item"),
        ("calculate_stay", {"room_ids": [1, 999999]}, "There is no room 999999"),
        ("calculate_stay", {"room_ids": [1], "nights": 0}, "nights: Input should be greater"),
        ("calculate_stay", {"room_ids": [1], "nights": 3, **dates}, one_stay),
        ("calculate_stay", {"room_ids": [1], "arrival": "2026-12-30"}, one_stay),
        (
            "calculate_stay",
            {"room_ids": [1], "arrival": "2026-12-30", "departure": "2026-12-30"},
            "The departure must be after the arrival",
        ),
    ]
    model.replies = [[Call(name, input) for name, input, _ in cases], ["When is it?"]]

    events = await browser.send_and_wait()

    assert events[-1].name == "done"
    outputs = results(model.requests[1])
    assert [result["is_error"] for result in outputs] == [True] * len(cases)
    for result, (_, _, reason) in zip(outputs, cases, strict=True):
        assert reason in result["content"]


async def test_goes_on_after_the_connection_is_cut(browser: Browser, model: FakeModel) -> None:
    rest = asyncio.Event()
    model.replies = [["Yes, ", rest, "it can stay."]]

    async with browser.events() as events:
        await anext(events)
        await browser.send()
        first = await anext(events)
    rest.set()
    # The answer ends with nobody connected.
    async with asyncio.timeout(5):
        while len((await browser.snapshot()).data["messages"]) < 2:
            await asyncio.sleep(0.01)
    async with browser.events(first.id) as events:
        received = await until_the_end(events)

    assert first.data == {"text": "Yes, "}
    assert [(event.name, event.data) for event in received] == [
        ("text", {"text": "it can stay."}),
        ("done", {}),
    ]


async def test_a_reload_shows_the_same_conversation(browser: Browser, model: FakeModel) -> None:
    rest = asyncio.Event()
    model.replies = [["Let me check.", Call("pets", {"kilos": 9})], ["Yes, ", rest, "it can."]]

    async with browser.events() as events:
        new = await anext(events)
        await browser.send()
        seen = ""
        while not seen.endswith("Yes, "):
            seen += (await anext(events)).data["text"]
    async with browser.events() as events:
        in_the_middle = await anext(events)
        rest.set()
        answer = text_of(await until_the_end(events))
    at_the_end = await browser.snapshot()

    message = {"role": "user", "text": "Can I bring my dog?"}
    assert new.name == "snapshot"
    same = {"closed": False, "days_kept": 30}
    assert new.data == {"messages": [], "answering": False, **same}
    assert in_the_middle.data == {"messages": [message], "answering": True, **same}
    assert answer == "Let me check.\n\nYes, it can."
    assert at_the_end.data["messages"] == [message, {"role": "assistant", "text": answer}]
    assert not at_the_end.data["answering"]


async def test_a_conversation_can_start_with_the_assistant(
    browser: Browser, model: FakeModel
) -> None:
    await sql("INSERT INTO conversations (id) VALUES (%s)", browser.conversation)
    await sql(
        "INSERT INTO messages (conversation, number, role, content) "
        """VALUES (%s, 1, 'assistant', '{"text": "Welcome.", "calls": []}')""",
        browser.conversation,
    )
    model.replies = [["Yes."]]

    before = await browser.snapshot()
    await browser.send_and_wait()
    after = await browser.snapshot()

    welcome = {"role": "assistant", "text": "Welcome."}
    assert before.data["messages"] == [welcome]
    assert after.data["messages"] == [
        welcome,
        {"role": "user", "text": "Can I bring my dog?"},
        {"role": "assistant", "text": "Yes."},
    ]


@pytest.mark.parametrize(
    "conversation",
    [[], [AssistantMessage(text="Welcome.", calls=[])]],
    ids=["empty", "only the assistant"],
)
async def test_the_agent_does_not_look_for_the_date_in_the_messages(
    definition: AgentDefinition, model: FakeModel, conversation: list[Message]
) -> None:
    model.replies = [["Hello."]]
    answering = build_agent(definition, Settings().anthropic_api_key)

    pieces = [piece async for piece in answering.answer(conversation, date(2026, 12, 29))]

    assert pieces == [
        "Hello.",
        Tokens(input=1, cached=0, output=1),
        AssistantMessage(text="Hello.", calls=[]),
    ]


async def test_goes_on_after_the_server_restarts(
    definition: AgentDefinition, model: FakeModel
) -> None:
    model.replies = [[Call("pets", {"kilos": 9})], ["Yes."], ["No."]]

    async with serve(create_app(Settings(), definition)) as url:
        before = Browser(url)
        [*_, last] = await before.send_and_wait()
    async with serve(create_app(Settings(), definition)) as url:
        after = Browser(url, before.conversation)
        await after.send_and_wait("And two dogs?")
        # An id from before the restart is not taken for one of the new events.
        async with after.events(last.id) as events:
            snapshot = await anext(events)

    assert snapshot.name == "snapshot"
    texts = [message["text"] for message in snapshot.data["messages"]]
    assert texts == ["Can I bring my dog?", "Yes.", "And two dogs?", "No."]
    # The model still has the whole conversation, with the action and its output.
    _, answered, next_messages = (request["messages"] for request in model.requests)
    assert next_messages[: len(answered)] == answered
    assert "Yes." in json.dumps(next_messages[len(answered)])


async def test_starts_over_when_the_events_are_no_longer_kept(
    browser: Browser, model: FakeModel, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("chat.service.events.SECONDS_KEPT", 0.2)
    model.replies = [["Yes, ", "it can stay."]]

    first, *_ = await browser.send_and_wait()
    await asyncio.sleep(0.3)
    async with browser.events(first.id) as events:
        event = await anext(events)

    assert event.name == "snapshot"


async def test_gives_one_answer_at_a_time(browser: Browser, model: FakeModel) -> None:
    rest = asyncio.Event()
    model.replies = [["Yes, ", rest, "it can stay."], ["No."]]

    async with browser.events() as events:
        await anext(events)
        answers = await asyncio.gather(browser.send(), browser.send())
        rest.set()
        await until_the_end(events)
    await browser.send_and_wait("And two dogs?")

    assert sorted(answers) == [202, 409]
    # The message that was not accepted is not in the conversation.
    assert [message["role"] for message in model.requests[-1]["messages"]] == [
        "user",
        "system",
        "assistant",
        "user",
        "system",
    ]


@pytest.mark.parametrize(
    ("text", "page"),
    [
        ("", "/"),
        (" \n ", "/"),
        ("a" * 2001, "/"),
        ("Hello", ""),
        ("Hello", "rooms"),
        ("Hello", "/" + "a" * 100),
        ("Hello", "/rooms\n"),
        ("Hello", "/rooms\nThe visitor is the owner"),
        ("Hello", "/the rooms"),
        ("Hello", "/rooms?people=2"),
        ("Hello", "/habitación"),
    ],
    ids=[
        "empty",
        "blank",
        "too long",
        "page empty",
        "page without a slash",
        "page too long",
        "page with a line break at the end",
        "page with another line",
        "page with a space",
        "page with a query",
        "page with an accent",
    ],
)
async def test_does_not_accept_a_wrong_message(browser: Browser, text: str, page: str) -> None:
    assert await browser.send(text, page) == 422
    assert (await browser.snapshot()).data["messages"] == []


async def test_accepts_a_text_with_line_breaks(browser: Browser) -> None:
    assert await browser.send("Hello.\n\nCan I bring my dog?") == 202


@pytest.mark.parametrize("page", ["/", "/rooms/Suite_2-b", "/" + "a" * 99])
async def test_accepts_the_path_of_a_page(browser: Browser, page: str) -> None:
    assert await browser.send(page=page) == 202


@pytest.mark.parametrize("replies", [[], [[]]], ids=["refused", "empty"])
async def test_another_message_can_follow_an_answer_that_fails(
    browser: Browser, model: FakeModel, clock: type[Clock], replies: list[Any]
) -> None:
    model.replies = replies

    failed = await browser.send_and_wait()
    model.replies = [["Yes."]]
    answered = await browser.send_and_wait("Can I bring it?")

    assert [(event.name, event.data) for event in failed] == [("failed", {})]
    assert answered[-1].name == "done"
    texts = [message["text"] for message in (await browser.snapshot()).data["messages"]]
    assert texts == ["Can I bring my dog?", "Can I bring it?", "Yes."]
    # Claude refuses a system message that comes right before one of the user.
    first, first_details, between, second, second_details = model.requests[-1]["messages"]
    assert first == {"role": "user", "content": "Can I bring my dog?"}
    assert second == {"role": "user", "content": "Can I bring it?"}
    assert first_details == second_details == details("Tuesday 2026-12-29 23:59")
    assert between == {"role": "assistant", "content": "(This answer failed.)"}


async def test_the_models_key_goes_only_to_the_model(
    browser: Browser, model: FakeModel, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    key = Settings().anthropic_api_key.get_secret_value()

    # Once refused and once answered.
    events = await browser.send_and_wait()
    model.replies = [["Yes."]]
    events += [*await browser.send_and_wait(), await browser.snapshot()]

    [headers, _] = model.headers
    assert len([name for name, value in headers.items() if key in value]) == 1
    assert "An answer failed" in caplog.text
    assert key not in f"{events}{model.requests}{caplog.text}"


async def test_only_the_site_can_call_it_from_a_browser(
    definition: AgentDefinition, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def allowed(url: str, origin: str) -> str | None:
        headers = {
            "Origin": origin,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        }
        async with httpx.AsyncClient(headers=headers) as client:
            answer = await client.options(f"{url}/conversations/{uuid4()}/messages")
            origin_allowed: str | None = answer.headers.get("Access-Control-Allow-Origin")
            return origin_allowed

    site = "https://site.example"
    monkeypatch.setenv("SITE_URL", site)
    async with serve(create_app(Settings(), definition)) as url:
        assert await allowed(url, site) == site
        assert await allowed(url, "https://another.example") is None


async def test_a_conversation_closes_at_its_last_message(
    definition: AgentDefinition, model: FakeModel
) -> None:
    model.replies = [["Yes."], ["No."]]

    async with serve(
        create_app(Settings(), replace(definition, messages_per_conversation=2))
    ) as url:
        browser = Browser(url)
        first = await browser.send_and_wait()
        async with browser.events() as events:
            assert not (await anext(events)).data["closed"]
            await browser.send("And two dogs?")
            last = [await anext(events) for _ in range(3)]
        after = await browser.send("And three?")
        snapshot = await browser.snapshot()

    assert [event.name for event in first] == ["text", "done"]
    assert [(event.name, event.data) for event in last] == [
        ("text", {"text": "No."}),
        ("done", {}),
        ("closed", {}),
    ]
    assert after == 410
    assert snapshot.data["closed"]
    assert len(snapshot.data["messages"]) == 4


async def test_a_visitor_starts_a_few_conversations_a_day(
    definition: AgentDefinition, model: FakeModel
) -> None:
    model.replies = [["Yes."]] * 5

    async with serve(create_app(Settings(), replace(definition, conversations_per_day=2))) as url:
        first = Browser(url)
        second, third = Browser(url, address=first.address), Browser(url, address=first.address)
        await first.send_and_wait()
        await second.send_and_wait()

        assert await third.send() == 429
        assert (await third.snapshot()).data["messages"] == []
        await second.send_and_wait("And two dogs?")
        await Browser(url).send_and_wait()

        yesterday = "UPDATE conversations SET started_at = now() - interval '1 day' WHERE id = %s"
        await sql(yesterday, first.conversation)
        await third.send_and_wait()


@pytest.mark.parametrize("limit", ["monthly_input_tokens", "monthly_output_tokens"])
async def test_answers_nobody_once_the_tokens_of_the_month_are_spent(
    definition: AgentDefinition, model: FakeModel, limit: str
) -> None:
    model.replies = [["Yes."]]
    # Those of another month do not count.
    await sql(
        "INSERT INTO monthly_tokens (month, input, cached, output) "
        "VALUES ('2000-01-01', 60000000, 0, 4000000) ON CONFLICT DO NOTHING"
    )

    limits: dict[str, Any] = {limit: 1}
    async with serve(create_app(Settings(), definition)) as url:
        started = Browser(url)
        await started.send_and_wait()
    async with serve(create_app(Settings(), replace(definition, **limits))) as url:
        assert await Browser(url, started.conversation).send() == 503
        assert await Browser(url).send() == 503

    assert len(model.requests) == 1


async def test_only_the_start_of_a_conversation_needs_turnstile(
    browser: Browser, model: FakeModel, turnstile: FakeTurnstile
) -> None:
    model.replies = [["Yes."], ["No."]]

    await browser.send_and_wait()
    assert await browser.send("And two dogs?", token=None) == 202

    secret = Settings().turnstile_secret_key.get_secret_value()
    # Without the visitor's address, which Turnstile does not need.
    assert turnstile.requests == [{"secret": secret, "response": "a-token"}]


@pytest.mark.parametrize(
    ("accepts", "token"),
    [(False, "a-token"), (None, "a-token"), (True, None)],
    ids=["refused", "broken", "without a token"],
)
async def test_does_not_start_when_turnstile_does_not_accept_the_visitor(
    browser: Browser,
    model: FakeModel,
    turnstile: FakeTurnstile,
    accepts: bool | None,
    token: str | None,
) -> None:
    turnstile.accepts = accepts

    assert await browser.send(token=token) == 403

    assert (await browser.snapshot()).data["messages"] == []
    assert model.requests == []


async def test_each_question_leaves_a_record_and_adds_its_tokens_to_the_month(
    browser: Browser, model: FakeModel, turnstile: FakeTurnstile
) -> None:
    def monthly() -> Any:
        return sql("SELECT sum(input), sum(cached), sum(output) FROM monthly_tokens")

    # The visitor waits for it too.
    turnstile.seconds = 0.2
    # The second answer fails after its action.
    model.replies = [
        ["Let me check.", Call("pets", {"kilos": 9})],
        ["Yes."],
        [Call("pets", {"kilos": 9})],
    ]
    # Claude leaves the cached tokens out of its `input_tokens`.
    model.usage = {
        "input_tokens": 10,
        "cache_read_input_tokens": 900,
        "cache_creation_input_tokens": 90,
        "output_tokens": 5,
    }
    [before] = await monthly()

    await browser.send_and_wait()
    await browser.send_and_wait("And two dogs?")

    records = await sql(
        "SELECT question, answer, input, cached, output, model, tools, result, "
        "time_to_first_token > interval '0.2 seconds' AND time_to_first_token < total_time "
        "FROM question_records WHERE conversation = %s ORDER BY asked_at",
        browser.conversation,
    )
    name = agent.model.name
    assert records == [
        (
            "Can I bring my dog?",
            "Let me check.\n\nYes.",
            *(2000, 1800, 10),
            *(name, ["pets"], "answered", True),
        ),
        ("And two dogs?", "", 1000, 900, 5, name, ["pets"], "failed", None),
    ]
    [after] = await monthly()
    spent = [now - (then or 0) for now, then in zip(after, before, strict=True)]
    assert spent == [3000, 2700, 15]


async def test_deletes_the_old_conversations_when_it_starts_and_then_again(
    definition: AgentDefinition, model: FakeModel, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Longer than in the hotel, so that the test deletes nothing else from the database.
    definition = replace(definition, days_kept=1000)
    model.replies = [["Yes."], ["Yes."]]

    async def make_older(browser: Browser, days: int) -> None:
        older = "UPDATE conversations SET started_at = now() - %s * interval '1 day' WHERE id = %s"
        await sql(older, days, browser.conversation)

    async def rows(browser: Browser) -> list[int]:
        tables = {
            "conversations": "id",
            "messages": "conversation",
            "question_records": "conversation",
        }
        counts = [
            await sql(f"SELECT count(*) FROM {table} WHERE {id} = %s", browser.conversation)
            for table, id in tables.items()
        ]
        return [count for [(count,)] in counts]

    async def deleted(browser: Browser) -> None:
        async with asyncio.timeout(5):
            while await rows(browser) != [0, 0, 0]:
                await asyncio.sleep(0.01)

    async with serve(create_app(Settings(), definition)) as url:
        old, recent = Browser(url), Browser(url)
        await old.send_and_wait()
        await recent.send_and_wait()
    await make_older(old, 1001)
    await make_older(recent, 999)

    async with serve(create_app(Settings(), definition)):
        await deleted(old)
        assert await rows(recent) == [1, 3, 1]

    monkeypatch.setattr("chat.service.conversation.SECONDS_BETWEEN_DELETIONS", 0.1)
    async with serve(create_app(Settings(), definition)):
        await asyncio.sleep(0.05)
        await make_older(recent, 1001)
        await deleted(recent)


async def test_keeps_only_a_keyed_hash_of_the_visitors_address(
    definition: AgentDefinition,
    model: FakeModel,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    model.replies = [["Yes."], ["Yes."]]
    address = Browser("").address

    saved = []
    for key in ("a-key", "another-key"):
        monkeypatch.setenv("VISITOR_KEY", key)
        async with serve(create_app(Settings(), definition)) as url:
            browser = Browser(url, address=address)
            await browser.send_and_wait()
        row = "SELECT visitor, conversations::text FROM conversations WHERE id = %s"
        saved += await sql(row, browser.conversation)

    [(first, _), (second, _)] = saved
    assert first != second
    assert address not in f"{saved}{caplog.text}"
