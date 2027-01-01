import os
from pathlib import Path

import pytest

CHAT = Path(__file__).parents[1]


def example_values(folder: Path) -> dict[str, str]:
    lines = (folder / ".env.example").read_text().splitlines()
    return dict(line.split("=", 1) for line in lines if line and not line.startswith("#"))


# Before any test imports the server, which reads them. PAYLOAD_URL and DATABASE_URL can be set
# to where the site and the database are running.
os.environ |= example_values(CHAT) | os.environ
# The tests never use a real key.
os.environ["ANTHROPIC_API_KEY"] = "a-key-that-nobody-may-see"
# Nor call Cloudflare. Nothing listens there.
os.environ["TURNSTILE_URL"] = "http://127.0.0.1:1"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"
