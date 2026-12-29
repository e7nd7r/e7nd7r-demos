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


def create_app(settings: Settings, definition: AgentDefinition) -> FastAPI:
    app = FastAPI()
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[definition.site],
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )
    app.include_router(router)
    app.state.conversations = Conversations(
        build_agent(definition, settings.anthropic_api_key),
        PostgresConversations(settings.database_url.get_secret_value()),
        definition.time_zone,
        definition.days_kept,
    )
    return app


settings = Settings()
agent = hotel_agent(Payload(settings.payload_url, settings.chat_api_key.get_secret_value()))
app = create_app(settings, agent)
