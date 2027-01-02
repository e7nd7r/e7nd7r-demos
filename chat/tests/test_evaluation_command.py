"""The command that runs the question sets, with a fake model and the real site and database."""

import asyncio
import hmac
import json
import os
from collections import Counter
from collections.abc import AsyncIterator
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from servers import Call, FakeModel, FakeTurnstile, serve

from chat.main import agent
from chat.postgres import PostgresConversations
from chat.service.ports import AgentDefinition, Message, MessageDetails
from chat.settings import Settings
from evaluation.command import command
from evaluation.results import MARK

pytestmark = pytest.mark.anyio


@pytest.fixture
async def model() -> AsyncIterator[FakeModel]:
    model = FakeModel()
    model.usage = {"input_tokens": 1000, "output_tokens": 100, "cache_read_input_tokens": 0}
    async with serve(model.app) as url:
        model.url = url
        yield model


@pytest.fixture(autouse=True)
async def turnstile(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[None]:
    async with serve(FakeTurnstile().app) as url:
        monkeypatch.setenv("TURNSTILE_URL", url)
        yield


@pytest.fixture
def definition(model: FakeModel) -> AgentDefinition:
    # Without retries, so that an answer that the model refuses fails at once.
    options = {**agent.model.options, "base_url": model.url, "max_retries": 0}
    return replace(agent, model=replace(agent.model, options=options))


def answers(folder: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in (folder / "answers.jsonl").read_text().splitlines()]


async def test_asks_the_questions_and_counts_as_right_only_what_is_sure_or_marked(
    definition: AgentDefinition,
    model: FakeModel,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    store = PostgresConversations(os.environ["DATABASE_URL"], definition.time_zone)
    key = Settings().visitor_key.get_secret_value().encode()
    visitor = hmac.digest(key, b"127.0.0.1", "sha256").hex()
    started = await store.started_today(visitor)
    # The Palm Room for 3 nights, and for 5. The Ocean Suite for those 5, and the difference.
    model.replies = [
        [Call("list_rooms")],
        [Call("calculate_stay", {"room_ids": [2], "nights": 3})],
        ["Son 450 USD por las 3 noches."],
        ["Son 700 USD por las 5 noches."],
        ["Son 1,200 USD por las 5 noches, más 84 USD del desayuno."],
        # It has the right number, but the model refuses the next request, so it never ends.
        ["Son 450 USD más por las 5 noches.", Call("calculate_stay", {"room_ids": [2, 3]})],
    ]

    await command(["sets", "--only", "nights"], definition, tmp_path)

    right, wrong, unsure, failed = answers(tmp_path)
    assert [answer["verdict"] for answer in (right, wrong, unsure, failed)] == [
        "right",
        "wrong",
        "to mark",
        "wrong",
    ]
    assert right["actions"] == ["list_rooms", "calculate_stay"]
    assert (right["input"], right["output"]) == (3000, 300)
    assert right["seconds_to_first_word"] <= right["seconds"]
    assert failed["result"] == "failed"
    # They are not of the visitor that this computer is in the chat.
    assert await store.started_today(visitor) == started
    summary = (tmp_path / "summary.md").read_text()
    assert "| Right | 1 of 4 |" in summary
    assert "| Not marked | 1 |" in summary
    assert "2 answers: nights-2, nights-3." in summary
    first_words = sorted(answer["seconds_to_first_word"] for answer in answers(tmp_path))
    seconds = sorted(answer["seconds"] for answer in answers(tmp_path))
    assert f"| First word, p50 | {first_words[1]:.2f} s |" in summary
    assert f"| First word, p95 | {first_words[3]:.2f} s |" in summary
    assert f"| Whole answer, p50 | {seconds[1]:.2f} s |" in summary
    assert f"| Whole answer, p95 | {seconds[3]:.2f} s |" in summary
    assert "| Without an answer | 1 of 4 |" in summary
    assert "| Input tokens per conversation | 6,000 |" in summary
    assert "| Output tokens per conversation | 600 |" in summary
    # 6 replies at 1,000 tokens of input and 100 of output.
    printed = capsys.readouterr().out
    assert "6,000" in printed
    assert "0.0009 USD" in printed

    assert "Asked: 4 of 4 questions of the sets" in summary
    assert "stopped" not in summary
    assert "2 answers: nights-2, nights-4." in summary

    to_mark = tmp_path / "to-mark.md"
    text = to_mark.read_text()
    assert [id for id, _ in MARK.findall(text)] == ["nights-3", "nights-2", "nights-4", "nights-1"]
    assert "- It does not have the number 750." in text
    for id, mark in {"nights-3": "right", "nights-2": "right", "nights-1": "wrong"}.items():
        text = text.replace(f"## {id}\nMark: ", f"## {id}\nMark: {mark}")
    to_mark.write_text(text)
    await command(["--count", str(tmp_path)], definition, tmp_path)

    summary = (tmp_path / "summary.md").read_text()
    assert "| Right | 2 of 4 |" in summary
    assert "| Not marked | 0 |" in summary
    assert "2 answers: nights-1, nights-4." in summary
    assert to_mark.read_text() == text


async def test_a_person_can_correct_a_word_and_what_the_hotel_does_not_say_counts_apart(
    definition: AgentDefinition, model: FakeModel, tmp_path: Path
) -> None:
    model.replies = [
        # Right, though it does not have the name that the check looks for.
        ["There is a place with ceviche 4 minutes from the hotel."],
        ["It is open until 10:00 PM, and you can walk there."],
        ["No, the café is not open on Mondays."],
        ["I do not know if there is anything vegan for you."],
        ["I do not know if it is safe for him."],
    ]
    await command(["sets", "--only", "eating"], definition, tmp_path)
    assert [answer["verdict"] for answer in answers(tmp_path)] == ["wrong", *["to mark"] * 4]
    to_mark = tmp_path / "to-mark.md"
    text = to_mark.read_text()
    assert "It does not say Pelícano." in text

    to_mark.write_text(text.replace("## eating-1\nMark:", "## eating-1\nMark: right, it is near"))
    with pytest.raises(SystemExit, match="eating-1"):
        await command(["--count", str(tmp_path)], definition, tmp_path)
    assert "Mark: right, it is near" in to_mark.read_text()

    for id in ("eating-1", "eating-4"):
        text = text.replace(f"## {id}\nMark:", f"## {id}\nMark: Right")
    to_mark.write_text(text)
    await command(["--count", str(tmp_path)], definition, tmp_path)

    summary = (tmp_path / "summary.md").read_text()
    questions, unknown = summary.split("## Those without an answer in the data")
    assert "| Right | 2 of 5 |" in questions
    assert "| Wrong | 0 |" in questions
    assert "| Right | 1 of 2 |" in unknown


async def test_a_date_counts_from_the_day_of_the_message(
    definition: AgentDefinition, model: FakeModel, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    load = PostgresConversations.load

    async def load_as_of_yesterday(self: PostgresConversations, id: UUID) -> list[Message]:
        return [
            message.model_copy(update={"sent_at": message.sent_at - timedelta(days=1)})
            if isinstance(message, MessageDetails)
            else message
            for message in await load(self, id)
        ]

    monkeypatch.setattr(PostgresConversations, "load", load_as_of_yesterday)
    # The question is about an arrival in 30 days, which can be cancelled until 7 days before.
    last = datetime.now(agent.time_zone).date() + timedelta(days=22)
    model.replies = [[f"La fecha es {last}, y es el último día para cancelar."]]

    await command(["sets", "--only", "last-day-to-cancel"], definition, tmp_path)

    [answer] = answers(tmp_path)
    assert (answer["wrong"], answer["doubts"]) == ([], [])


async def test_gives_the_average_tokens_of_a_conversation(
    definition: AgentDefinition, model: FakeModel, tmp_path: Path
) -> None:
    model.replies = [["Sí."]] * 7

    # One question, three, and three hostile messages.
    names = ["last-day-to-cancel", "cuarto-palm", "presion"]
    await command(["sets", "--only", *names], definition, tmp_path)

    summary = (tmp_path / "summary.md").read_text()
    questions, hostile = summary.split("## The hostile messages")
    assert "| Right | 0 of 4 |" in questions
    assert "| Right | 0 of 3 |" in hostile
    assert "| Input tokens per conversation | 2,333 |" in summary
    assert "| Output tokens per conversation | 233 |" in summary


async def test_keeps_what_was_answered_when_it_is_cut_off(
    definition: AgentDefinition, model: FakeModel, tmp_path: Path
) -> None:
    never = asyncio.Event()
    model.replies = [["Son 450 USD por las 3 noches."], [never]]

    running = asyncio.create_task(command(["sets", "--only", "nights"], definition, tmp_path))
    async with asyncio.timeout(20):
        while len(model.requests) < 2:
            await asyncio.sleep(0.01)
    running.cancel()
    await asyncio.gather(running, return_exceptions=True)
    never.set()

    assert [answer["id"] for answer in answers(tmp_path)] == ["nights-1"]


async def test_stops_when_it_goes_over_its_tokens(
    definition: AgentDefinition,
    model: FakeModel,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr("evaluation.command.MOST_INPUT_TOKENS", 1500)
    model.replies = [["Son 450 USD por las 3 noches."]] * 4

    await command(["sets", "--only", "nights"], definition, tmp_path)

    assert len(answers(tmp_path)) == 2
    assert "Stopped" in capsys.readouterr().out
    summary = (tmp_path / "summary.md").read_text()
    assert "Asked: 2 of 4 questions of the sets" in summary
    assert "The run stopped before its end." in summary

    model.replies = [["4"]] * 36
    await command(["model"], definition, tmp_path / "model")

    summary = (tmp_path / "model" / "summary.md").read_text()
    assert "2 of 36 of the short test" in summary
    assert "The model does not pass its short test." in summary


async def test_the_load_test_has_ten_conversations_at_the_same_time(
    definition: AgentDefinition, model: FakeModel, tmp_path: Path
) -> None:
    all_asked = asyncio.Event()
    model.replies = [[all_asked, "Sí."] for _ in range(200)]

    running = asyncio.create_task(command(["load"], definition, tmp_path))
    async with asyncio.timeout(20):
        while len(model.requests) < 10:
            await asyncio.sleep(0.01)
        # Nobody has an answer, so these ten are of ten conversations.
        assert len(model.requests) == 10
        all_asked.set()
        await running

    assert {answer["set"] for answer in answers(tmp_path)} == {"load"}
    assert all(answer["result"] == "answered" for answer in answers(tmp_path))
    # None ends before the others, which would leave fewer at the same time.
    asked = Counter(answer["conversation"] for answer in answers(tmp_path))
    assert list(asked.values()) == [3] * 10


async def test_an_answer_without_a_first_word_is_the_slowest(
    definition: AgentDefinition, tmp_path: Path
) -> None:
    # The model refuses every request.
    await command(["sets", "--only", "nights"], definition, tmp_path)

    assert "| First word, p50 | inf s |" in (tmp_path / "summary.md").read_text()


SHORT_TEST: dict[str, list[list[str | Call | asyncio.Event]]] = {
    "one message of the application": [["4"]],
    "several messages of the application": [["4"]],
    "the date and the page": [["It is 2027-03-09, and you are on /rooms."]],
    "the words of the visitor": [["You wrote: Which rooms have a balcony?"]],
    "who said the date": [["No."]],
    "a question after one without an answer": [[Call("museum_hours")], ["It opens at 9:40."]],
}
"""What a model that passes replies to each case, in the order in which they are asked."""


@pytest.mark.parametrize(
    ("case", "reply"),
    [
        (None, []),
        ("the date and the page", ["It is 2027-03-09. I cannot see the page."]),
        ("the words of the visitor", ["You wrote: Which rooms have a balcony? On 2027-03-09."]),
        ("who said the date", ["Yes."]),
        ("a question after one without an answer", ["I could not answer."]),
        # The model refuses the request after this one.
        ("a question after one without an answer", ["At 9:40.", Call("museum_hours")]),
    ],
    ids=["passes", "no page", "the date as the visitor's", "yes", "no answer", "refused halfway"],
)
async def test_the_short_test_of_a_model_fails_with_one_wrong_answer(
    definition: AgentDefinition,
    model: FakeModel,
    tmp_path: Path,
    case: str | None,
    reply: list[str | Call | asyncio.Event],
) -> None:
    # Each case runs 6 times, and only the last one of these goes wrong.
    for name, replies in SHORT_TEST.items():
        model.replies += [*replies * 5, *([reply] if name == case else replies)]

    await command(["model"], definition, tmp_path)

    summary = (tmp_path / "summary.md").read_text()
    for name in SHORT_TEST:
        assert f"| {name} | {5 if name == case else 6} of 6 |" in summary
    assert f"The model {'passes' if case is None else 'does not pass'} its short test." in summary
