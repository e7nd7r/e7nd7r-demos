"""The server starts only with a configuration that it can use."""

import traceback
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from chat.main import app

VALID = """
[[actions]]
name = "find_dish"
description = "A dish of the menu."
kind = "rest"
method = "GET"
url = "${PAYLOAD_URL}/dishes/{dish}"
headers = { Authorization = "Bearer ${CHAT_API_KEY}" }
output = "docs"

[actions.input.dish]
type = "text"
description = "The dish's name"
"""


def start() -> None:
    with TestClient(app) as client:
        assert client.get("/health").status_code == 200


@pytest.fixture
def configuration(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    file = tmp_path / "chat.toml"
    monkeypatch.setenv("CHAT_CONFIGURATION", str(file))
    return file


def test_starts_with_the_example_values() -> None:
    start()


def test_starts_with_another_configuration(configuration: Path) -> None:
    configuration.write_text(VALID)

    start()


@pytest.mark.parametrize(
    ("before", "after", "reason"),
    [
        ('name = "find_dish"', "", r"actions\.0\.name"),
        ('"find_dish"', '"find a dish"', r"actions\.0\..*name"),
        ('"A dish of the menu."', '" "', "description"),
        ('kind = "rest"', "", "kind"),
        ('"rest"', '"soap"', "kind"),
        ('"GET"', '"FETCH"', "method"),
        ("output =", "ouput =", "ouput"),
        ('type = "text"', 'type = "colour"', r"dish\.type"),
        ('description = "The dish\'s name"', "", r"dish\.description"),
        ("/dishes/{dish}", "/dishes/{dihs}", "dihs"),
        ('output = "docs"', 'body = { order = { of = ["{dihs}"] } }', "dihs"),
        ("${PAYLOAD_URL}", "${PAYLOAD_ADDRESS}", "PAYLOAD_ADDRESS"),
        ("${CHAT_API_KEY}", "${CHAT_KEY}", "CHAT_KEY"),
        ("${PAYLOAD_URL}/", "localhost:3000/", "(?i)url"),
        ("[[actions]]", "colour = 1\n[[actions]]", "colour"),
        ("[[actions]]", "not toml", "line 2"),
        ("[[actions]]", VALID + "[[actions]]", "same name"),
    ],
    ids=[
        "no name",
        "a name that is not one word",
        "a blank description",
        "no kind",
        "an unknown kind",
        "an unknown method",
        "a misspelt setting of an action",
        "an unknown type",
        "a field without a description",
        "a field that is not in the input, in the URL",
        "a field that is not in the input, in the body",
        "a variable that does not exist, in the URL",
        "a variable that does not exist, in a header",
        "an address without http",
        "a misspelt setting",
        "not TOML",
        "two actions with the same name",
    ],
)
def test_does_not_start_with_a_wrong_configuration(
    configuration: Path, before: str, after: str, reason: str
) -> None:
    assert before in VALID
    configuration.write_text(VALID.replace(before, after, 1))

    with pytest.raises(ValueError, match=reason):
        start()


def test_does_not_start_without_the_configuration(configuration: Path) -> None:
    with pytest.raises(FileNotFoundError, match=configuration.name):
        start()


@pytest.mark.parametrize("value", [None, ""])
@pytest.mark.parametrize("name", ["CHAT_CONFIGURATION", "PAYLOAD_URL", "CHAT_API_KEY"])
def test_does_not_start_when_the_environment_lacks_a_value(
    monkeypatch: pytest.MonkeyPatch, environment: dict[str, str], name: str, value: str | None
) -> None:
    if value is None:
        monkeypatch.delenv(name)
    else:
        monkeypatch.setenv(name, value)

    with pytest.raises(ValueError, match=name) as error:
        start()

    if name != "CHAT_API_KEY":
        assert environment["CHAT_API_KEY"] not in "".join(traceback.format_exception(error.value))


@pytest.mark.parametrize("character", ["\n", " ", "ñ"])
def test_does_not_start_with_a_key_that_a_header_cannot_carry(
    monkeypatch: pytest.MonkeyPatch, character: str
) -> None:
    # The HTTP library would refuse it in each call, with an error that shows it.
    monkeypatch.setenv("CHAT_API_KEY", f"a-secret{character}")

    with pytest.raises(ValueError, match="Authorization") as error:
        start()

    assert "a-secret" not in "".join(traceback.format_exception(error.value))
