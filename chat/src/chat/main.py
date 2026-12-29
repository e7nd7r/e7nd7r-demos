import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI

from chat.builder import build_actions
from chat.config import load_configuration


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Stops the server from starting with a wrong configuration."""
    file = os.environ.get("CHAT_CONFIGURATION")
    if file is None:
        raise ValueError("the environment has no CHAT_CONFIGURATION")
    build_actions(load_configuration(Path(file)), os.environ)
    yield


app = FastAPI(lifespan=lifespan)


@app.get("/health")
def health() -> dict[str, str]:
    """Tells the container's health check that the server is accepting requests."""
    return {"status": "ok"}
