from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from chat.main import app

VALID = """
[[documents]]
id = "menu"
title = "Menu"
summary = "What there is to eat."
source = "globals/menu"

[documents.fields]
starters = "Starters"
"""


def start() -> None:
    with TestClient(app) as client:
        assert client.get("/health").status_code == 200


@pytest.fixture
def client_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    file = tmp_path / "another-client.toml"
    monkeypatch.setenv("CLIENT_FILE", str(file))
    return file


def test_starts_with_the_file_of_another_client(client_file: Path) -> None:
    client_file.write_text(VALID)

    start()


@pytest.mark.parametrize(
    ("content", "reason"),
    [
        ("", "documents"),
        ("documents = []", "documents"),
        (VALID.replace('title = "Menu"', ""), "title"),
        (VALID.replace('"Menu"', '" "'), "title"),
        (VALID.replace('"What there is to eat."', "3"), "summary"),
        (VALID.replace('starters = "Starters"', ""), "fields"),
        (VALID.replace("[documents.fields]", 'lits = "docs"\n[documents.fields]'), "lits"),
        ("documnets = 1\n" + VALID, "documnets"),
        (VALID + VALID, "same id"),
        ("not toml", "line 1"),
    ],
    ids=[
        "empty file",
        "no documents",
        "document without a title",
        "blank title",
        "summary that is not text",
        "document without fields",
        "misspelt name in a document",
        "misspelt name",
        "two documents with the same id",
        "not TOML",
    ],
)
def test_does_not_start_with_a_client_file_that_is_not_valid(
    client_file: Path, content: str, reason: str
) -> None:
    client_file.write_text(content)

    with pytest.raises(ValueError, match=reason):
        start()


def test_does_not_start_without_the_client_file(client_file: Path) -> None:
    with pytest.raises(FileNotFoundError, match=client_file.name):
        start()


@pytest.mark.parametrize("name", ["CLIENT_FILE", "PAYLOAD_URL", "CHAT_API_KEY"])
def test_does_not_start_when_the_environment_lacks_a_value(
    monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    monkeypatch.delenv(name)

    with pytest.raises(ValueError, match=name.lower()):
        start()


@pytest.mark.parametrize(
    ("name", "value"), [("PAYLOAD_URL", "not an address"), ("CHAT_API_KEY", "")]
)
def test_does_not_start_when_a_value_of_the_environment_is_not_valid(
    monkeypatch: pytest.MonkeyPatch, name: str, value: str
) -> None:
    monkeypatch.setenv(name, value)

    with pytest.raises(ValueError, match=name.lower()):
        start()


def test_the_error_about_the_environment_does_not_show_the_key(
    monkeypatch: pytest.MonkeyPatch, environment: dict[str, str]
) -> None:
    monkeypatch.delenv("PAYLOAD_URL")

    with pytest.raises(ValueError) as error:
        start()

    assert environment["CHAT_API_KEY"] not in str(error.value)
