"""The chat's server, for the questions."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import replace

import uvicorn
from pydantic import SecretStr

from chat.main import create_app
from chat.service.ports import AgentDefinition
from chat.settings import Settings

TURNSTILE_TEST_KEY = "1x0000000000000000000000000000000AA"
"""Cloudflare's secret key for tests, which accepts `TURNSTILE_TEST_TOKEN`."""
TURNSTILE_TEST_TOKEN = "XXXX.DUMMY.TOKEN.XXXX"
VISITOR_KEY = "evaluation"
"""Of its own, so that its conversations are not those of a visitor of the chat on this computer."""


@asynccontextmanager
async def chat_server(settings: Settings, definition: AgentDefinition) -> AsyncIterator[str]:
    """Runs the chat on a free port and gives its address.

    It is as visitors have it, with the same database, except for these two keys and for how many
    conversations one visitor can start in a day.
    """
    keys = {"turnstile_secret_key": TURNSTILE_TEST_KEY, "visitor_key": VISITOR_KEY}
    settings = settings.model_copy(update={name: SecretStr(key) for name, key in keys.items()})
    app = create_app(settings, replace(definition, conversations_per_day=100_000))
    config = uvicorn.Config(app, port=0, log_config=None, timeout_graceful_shutdown=1)
    server = uvicorn.Server(config)
    task = asyncio.create_task(server.serve())
    while not server.started:
        if task.done():
            raise RuntimeError("The chat's server did not start.")
        await asyncio.sleep(0.01)
    try:
        yield f"http://127.0.0.1:{server.servers[0].sockets[0].getsockname()[1]}"
    finally:
        server.should_exit = True
        await task
