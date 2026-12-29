import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from small_server import SmallServer

CHAT = Path(__file__).parents[1]


def example_values(folder: Path) -> dict[str, str]:
    lines = (folder / ".env.example").read_text().splitlines()
    return dict(line.split("=", 1) for line in lines if line and not line.startswith("#"))


@pytest.fixture(autouse=True)
def environment(monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    """The example values, as in a local run. PAYLOAD_URL can point the tests to another site."""
    values = example_values(CHAT)
    values["PAYLOAD_URL"] = os.environ.get("PAYLOAD_URL", values["PAYLOAD_URL"])
    for name, value in values.items():
        monkeypatch.setenv(name, value)
    monkeypatch.chdir(CHAT)
    return values


@pytest.fixture
def server() -> Iterator[SmallServer]:
    with SmallServer() as server:
        yield server


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"
