"""Actions added only to the configuration, against a small server."""

import json
import logging
import os
import traceback
from collections.abc import Callable
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

import pytest
from pydantic import ValidationError
from small_server import SmallServer

from chat.builder import build_actions
from chat.config import load_configuration
from chat.service.ports import Action, ActionFailed

pytestmark = pytest.mark.anyio

type Build = Callable[[str], Action]

READ = """
[[actions]]
name = "read_menu"
description = "What there is to eat."
kind = "rest"
method = "GET"
url = "${API_URL}/menu?day=today"
headers = { Authorization = "Bearer ${API_KEY}" }
"""

FIND = """
[[actions]]
name = "find_dish"
description = "A dish of a menu."
kind = "rest"
method = "GET"
url = "${API_URL}/menus/{menu}/dishes?name={dish}&people={people}"

[actions.input.menu]
type = "text"
description = "The menu's name"

[actions.input.dish]
type = "text"
description = "The dish's name"

[actions.input.people]
type = "integer"
description = "How many people eat"
"""

ORDER = """
[[actions]]
name = "order"
description = "Orders a dish."
kind = "rest"
method = "POST"
url = "${API_URL}/orders"

[actions.body]
dish = "{dish}"
people = "{people}"
note = "{dish} for {people}"
urgent = false
table = { number = 7, guests = ["{people}", "nobody else"] }

[actions.input.dish]
type = "text"
description = "The dish's name"

[actions.input.people]
type = "integer"
description = "How many people eat"
"""

KEY = "a-key-that-nobody-may-see"


@pytest.fixture
def build(server: SmallServer, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Build:
    monkeypatch.setenv("API_URL", server.url)
    monkeypatch.setenv("API_KEY", KEY)

    def build(content: str) -> Action:
        file = tmp_path / "chat.toml"
        file.write_text(content)
        [action] = build_actions(load_configuration(file), os.environ)
        return action

    return build


async def test_calls_the_address_with_its_headers(build: Build, server: SmallServer) -> None:
    server.answer = '{"dishes": ["Jalapeños", 3, null]}'.encode()
    action = build(READ)

    assert await action.run({}) == {"dishes": ["Jalapeños", 3, None]}
    assert (action.name, action.description) == ("read_menu", "What there is to eat.")
    [request] = server.received
    assert (request.method, request.address) == ("GET", "/menu?day=today")
    assert request.headers["authorization"] == f"Bearer {KEY}"
    assert request.body == b""


async def test_gives_only_the_part_that_is_the_output(build: Build, server: SmallServer) -> None:
    server.answer = b'{"dishes": [{"name": "Soup"}], "total": 1}'

    assert await build(READ + 'output = "dishes"').run({}) == [{"name": "Soup"}]


@pytest.mark.parametrize("output", ["[]", "0", "null", '""'])
async def test_gives_an_output_that_is_empty(
    build: Build, server: SmallServer, output: str
) -> None:
    server.answer = f'{{"dishes": {output}}}'.encode()

    assert await build(READ + 'output = "dishes"').run({}) == json.loads(output)


def test_tells_the_model_its_input(build: Build) -> None:
    schema = build(FIND).input.model_json_schema()

    assert {name: (f["type"], f["description"]) for name, f in schema["properties"].items()} == {
        "menu": ("string", "The menu's name"),
        "dish": ("string", "The dish's name"),
        "people": ("integer", "How many people eat"),
    }
    assert sorted(schema["required"]) == ["dish", "menu", "people"]
    assert build(READ).input.model_json_schema()["properties"] == {}


@pytest.mark.parametrize(
    "values",
    [
        {"menu": "lunch", "dish": "Soup"},
        {"menu": "lunch", "dish": "Soup", "people": "many"},
        {"menu": "lunch", "dish": "Soup", "people": 1.5},
        {"menu": ["lunch"], "dish": "Soup", "people": 2},
    ],
    ids=["field missing", "text for an integer", "part of an integer", "list for a text"],
)
def test_its_input_refuses_values_that_do_not_fit(build: Build, values: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        build(FIND).input.model_validate(values)


@pytest.mark.parametrize(
    "text",
    [
        "Fish & chips",
        "a/b",
        "../../orders",
        "?name=x&people=9#end",
        "100%25",
        "1+1=2",
        "café 魚",
        "{people}",
        "${API_KEY}",
        "a\r\nb",
    ],
)
async def test_puts_values_in_the_url_without_changing_the_rest(
    build: Build, server: SmallServer, text: str
) -> None:
    await build(FIND).run({"menu": text, "dish": text, "people": 3})

    [request] = server.received
    address = urlsplit(request.address)
    assert [unquote(part) for part in address.path.split("/")] == ["", "menus", text, "dishes"]
    assert parse_qs(address.query) == {"name": [text], "people": ["3"]}


@pytest.mark.parametrize("value", ["", ".", ".."])
async def test_refuses_in_the_path_a_value_that_changes_the_address(
    build: Build, server: SmallServer, value: str
) -> None:
    with pytest.raises(ActionFailed, match="menu"):
        await build(FIND).run({"menu": value, "dish": "Soup", "people": 2})

    assert server.received == []


@pytest.mark.parametrize("value", ["", ".", ".."])
async def test_takes_any_value_after_the_path(
    build: Build, server: SmallServer, value: str
) -> None:
    await build(FIND).run({"menu": "lunch", "dish": value, "people": 2})

    [request] = server.received
    query = parse_qs(urlsplit(request.address).query, keep_blank_values=True)
    assert query["name"] == [value]


async def test_sends_a_body_whose_values_keep_their_type(build: Build, server: SmallServer) -> None:
    dish = 'Soup "of the day" {people} ${API_KEY}'

    await build(ORDER).run({"dish": dish, "people": 3})

    [request] = server.received
    assert (request.method, request.address) == ("POST", "/orders")
    assert request.headers["content-type"] == "application/json"
    assert json.loads(request.body) == {
        "dish": dish,
        "people": 3,
        "note": f"{dish} for 3",
        "urgent": False,
        "table": {"number": 7, "guests": [3, "nobody else"]},
    }


async def test_each_call_has_only_its_own_values(build: Build, server: SmallServer) -> None:
    order, find = build(ORDER), build(FIND)

    for dish, people in (("Soup", 3), ("Rice", 4)):
        await order.run({"dish": dish, "people": people})
        await find.run({"menu": "lunch", "dish": dish, "people": people})

    ordered, found = server.received[::2], server.received[1::2]
    assert [json.loads(request.body)["note"] for request in ordered] == ["Soup for 3", "Rice for 4"]
    assert [request.address for request in found] == [
        "/menus/lunch/dishes?name=Soup&people=3",
        "/menus/lunch/dishes?name=Rice&people=4",
    ]


@pytest.mark.parametrize("status", [302, 400, 403, 404, 500])
async def test_fails_when_the_answer_is_not_a_success(
    build: Build, server: SmallServer, status: int
) -> None:
    server.status = status
    server.headers = {"Location": f"{server.url}/elsewhere"}

    with pytest.raises(ActionFailed, match=str(status)):
        await build(READ).run({})

    # Another address would receive the key.
    assert len(server.received) == 1


@pytest.mark.parametrize("answer", [b"", b"<p>Hello</p>", b'{"dishes": [', b'"\xff"'])
async def test_fails_when_the_answer_is_not_json(
    build: Build, server: SmallServer, answer: bytes
) -> None:
    server.answer = answer

    with pytest.raises(ActionFailed, match="JSON"):
        await build(READ).run({})


@pytest.mark.parametrize("answer", [b'{"drinks": []}', b'["dishes"]', b'"dishes"', b"null"])
async def test_fails_when_the_answer_lacks_the_output(
    build: Build, server: SmallServer, answer: bytes
) -> None:
    server.answer = answer

    with pytest.raises(ActionFailed, match="dishes"):
        await build(READ + 'output = "dishes"').run({})


async def test_fails_when_the_service_hangs_up(build: Build, server: SmallServer) -> None:
    server.hangs_up = True

    with pytest.raises(ActionFailed, match=r"\w"):
        await build(READ).run({})


async def test_fails_when_nothing_listens(build: Build, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("API_URL", "http://127.0.0.1:9")

    with pytest.raises(ActionFailed, match=r"\w"):
        await build(READ).run({})


@pytest.mark.parametrize("problem", ["none", "refused", "not JSON", "hangs up"])
async def test_the_key_goes_only_in_the_header(
    build: Build,
    server: SmallServer,
    problem: str,
    caplog: pytest.LogCaptureFixture,
    capfd: pytest.CaptureFixture[str],
) -> None:
    caplog.set_level(logging.DEBUG)
    if problem == "refused":
        server.status = 403
    if problem == "not JSON":
        server.answer = b"Hello"
    if problem == "hangs up":
        server.hangs_up = True
    action = build(READ)
    logging.getLogger("chat").info("%r %s", action, action)

    shown = ""
    try:
        shown = json.dumps(await action.run({}))
    except ActionFailed as error:
        shown = "".join(traceback.format_exception(error))
        logging.getLogger("chat").exception("The action failed")

    assert shown
    written = capfd.readouterr()
    assert KEY not in shown + caplog.text + written.out + written.err
    for request in server.received:
        assert KEY not in request.address
        assert [name for name, value in request.headers.items() if KEY in value] == [
            "authorization"
        ]
