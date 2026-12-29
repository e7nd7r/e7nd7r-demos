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


def test_starts_with_a_valid_configuration(configuration: Path) -> None:
    configuration.write_text(VALID)

    start()


@pytest.mark.parametrize(
    ("before", "after", "reason"),
    [
        ('name = "find_dish"', "", r"actions\.0\.name"),
        ("output =", "ouput =", "ouput"),
        ('type = "text"', 'type = "colour"', r"dish\.type"),
        ('description = "The dish\'s name"', "", r"dish\.description"),
        ("/dishes/{dish}", "/dishes/{dihs}", "dihs"),
        ('output = "docs"', 'body = { order = { of = ["{dihs}"] } }', "dihs"),
    ],
    ids=[
        "no name",
        "a misspelt setting of an action",
        "an unknown type",
        "a field without a description",
        "a field that is not in the input, in the URL",
        "a field that is not in the input, in the body",
    ],
)
def test_does_not_start_with_a_wrong_configuration(
    configuration: Path, before: str, after: str, reason: str
) -> None:
    assert before in VALID
    configuration.write_text(VALID.replace(before, after, 1))

    with pytest.raises(ValueError, match=reason):
        start()


@pytest.mark.parametrize("name", ["CHAT_CONFIGURATION", "PAYLOAD_URL", "CHAT_API_KEY"])
def test_does_not_start_when_the_environment_lacks_a_value(
    monkeypatch: pytest.MonkeyPatch, environment: dict[str, str], name: str
) -> None:
    monkeypatch.delenv(name)

    with pytest.raises(ValueError, match=name) as error:
        start()

    if name != "CHAT_API_KEY":
        assert environment["CHAT_API_KEY"] not in "".join(traceback.format_exception(error.value))
