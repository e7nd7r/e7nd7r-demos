from collections.abc import AsyncIterator
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from fastapi.sse import EventSourceResponse, ServerSentEvent
from pydantic import BaseModel, Field

from chat.service.conversation import (
    Closed,
    Conversations,
    NotAccepted,
    StillAnswering,
    TooManyConversations,
    Unavailable,
)

router = APIRouter()


def conversations(request: Request) -> Conversations:
    service: Conversations = request.app.state.conversations
    return service


type Service = Annotated[Conversations, Depends(conversations)]


class Ui(BaseModel):
    # Only a path, because it reaches the model in a message that the model trusts.
    page: Annotated[str, Field(pattern=r"^/[A-Za-z0-9/_-]*$", max_length=100)]


class NewMessage(BaseModel):
    text: Annotated[str, Field(pattern=r"\S", max_length=2000)]
    ui: Ui
    # Only the message that starts a conversation needs Turnstile's token.
    turnstile: Annotated[str | None, Field(max_length=2048)] = None


REFUSED = {
    NotAccepted: status.HTTP_403_FORBIDDEN,
    StillAnswering: status.HTTP_409_CONFLICT,
    Closed: status.HTTP_410_GONE,
    TooManyConversations: status.HTTP_429_TOO_MANY_REQUESTS,
    Unavailable: status.HTTP_503_SERVICE_UNAVAILABLE,
}


@router.get("/conversations/{id}/events", response_class=EventSourceResponse)
async def events(
    id: UUID, service: Service, last_event_id: Annotated[str | None, Header()] = None
) -> AsyncIterator[ServerSentEvent]:
    async for event in service.events(id, last_event_id):
        yield ServerSentEvent(id=event.id, event=event.name, data=event.data)


@router.post("/conversations/{id}/messages", status_code=status.HTTP_202_ACCEPTED)
async def add_message(id: UUID, message: NewMessage, request: Request, service: Service) -> None:
    assert request.client is not None
    address = request.client.host
    try:
        await service.add_message(id, message.text, message.ui.page, address, message.turnstile)
    except tuple(REFUSED) as error:
        raise HTTPException(REFUSED[type(error)], type(error).__name__) from error


@router.get("/health")
def health() -> dict[str, str]:
    """Tells the container's health check that the server is accepting requests."""
    return {"status": "ok"}
