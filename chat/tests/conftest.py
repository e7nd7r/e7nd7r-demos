import os
from pathlib import Path

import pytest

CHAT = Path(__file__).parents[1]


def example_values(folder: Path) -> dict[str, str]:
    lines = (folder / ".env.example").read_text().splitlines()
    return dict(line.split("=", 1) for line in lines if line and not line.startswith("#"))


# Before any test imports the server, which reads them. PAYLOAD_URL can be set to the address where
# the site is running.
os.environ |= example_values(CHAT) | os.environ


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"
