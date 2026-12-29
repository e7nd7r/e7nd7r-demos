from pathlib import Path

import pytest
from pydantic import ValidationError

from chat.settings import Settings

SECRETS = ["CHAT_API_KEY", "DATABASE_URL", "ANTHROPIC_API_KEY"]


@pytest.fixture(autouse=True)
def folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """An empty folder to start in, without a `.env` file."""
    monkeypatch.chdir(tmp_path)
    for name in SECRETS:
        monkeypatch.setenv(name, f"secret-{name}")
    return tmp_path


@pytest.mark.parametrize("name", SECRETS)
def test_does_not_start_without_a_secret(monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    monkeypatch.delenv(name)

    with pytest.raises(ValidationError) as error:
        Settings()

    assert name.lower() in str(error.value)
    assert "secret-" not in str(error.value)


def test_the_environment_wins_over_the_file_and_the_file_over_the_code(
    monkeypatch: pytest.MonkeyPatch, folder: Path
) -> None:
    monkeypatch.delenv("PAYLOAD_URL")
    assert Settings().payload_url == "http://localhost:3000"

    (folder / ".env").write_text("PAYLOAD_URL=http://file.example\n")
    assert Settings().payload_url == "http://file.example"

    monkeypatch.setenv("PAYLOAD_URL", "http://environment.example")
    assert Settings().payload_url == "http://environment.example"


def test_the_secrets_are_not_shown() -> None:
    assert "secret-" not in repr(Settings())
