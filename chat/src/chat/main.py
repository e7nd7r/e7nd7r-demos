from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from chat.config import Environment, load_client


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Stops the server from starting with a client's file or an environment that is not valid."""
    # Pydantic fills the fields from the environment, which mypy cannot see.
    environment = Environment()  # type: ignore[call-arg]
    load_client(environment.client_file)
    yield


app = FastAPI(lifespan=lifespan)


@app.get("/health")
def health() -> dict[str, str]:
    """Tells the container's health check that the server is accepting requests."""
    return {"status": "ok"}
