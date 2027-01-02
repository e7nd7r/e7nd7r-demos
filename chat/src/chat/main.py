import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from chat.api import router
from chat.builder import build_agent
from chat.hotel import hotel_agent
from chat.payload import Payload
from chat.postgres import PostgresConversations
from chat.service.conversation import Conversations
from chat.service.ports import AgentDefinition
from chat.settings import Settings
from chat.turnstile import Turnstile


def create_app(settings: Settings, definition: AgentDefinition) -> FastAPI:
    # Its lines have the visitors' IP addresses.
    logging.getLogger("uvicorn.access").disabled = True
    conversations = Conversations(
        build_agent(definition, settings.anthropic_api_key),
        PostgresConversations(settings.database_url.get_secret_value(), definition.time_zone),
        Turnstile(settings.turnstile_url, settings.turnstile_secret_key.get_secret_value()),
        definition,
        settings.visitor_key.get_secret_value(),
    )

    @asynccontextmanager
    async def deleting(app: FastAPI) -> AsyncIterator[None]:
        task = asyncio.create_task(conversations.delete_old_ones())
        yield
        task.cancel()

    app = FastAPI(lifespan=deleting)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.site_url],
        allow_methods=["GET", "POST"],
    )
    app.include_router(router)
    app.state.conversations = conversations
    return app


settings = Settings()
agent = hotel_agent(Payload(settings.payload_url, settings.chat_api_key.get_secret_value()))
app = create_app(settings, agent)
