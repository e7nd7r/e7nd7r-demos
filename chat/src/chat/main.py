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
    configuration = load_configuration(Path(os.environ["CHAT_CONFIGURATION"]))
    build_actions(configuration, os.environ)
    yield


app = FastAPI(lifespan=lifespan)


@app.get("/health")
def health() -> dict[str, str]:
    """Tells the container's health check that the server is accepting requests."""
    return {"status": "ok"}
