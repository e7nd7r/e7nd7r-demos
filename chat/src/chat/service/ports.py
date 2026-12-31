"""What describes an agent, and what the service needs from outside."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal, Protocol
from uuid import UUID
from zoneinfo import ZoneInfo

from pydantic import BaseModel, JsonValue


class ActionFailed(Exception):
    """An action without an output. Its text is the reason, written for the model to explain."""


@dataclass
class Action[Input: BaseModel]:
    """Something that the chat can read or do in another system."""

    name: str
    description: str
    """Tells the model what the action does and what it returns."""
    input: type[Input]
    """Its schema goes to the model."""
    run: Callable[[Input], Awaitable[JsonValue]]
    """Gives the output, or raises ActionFailed."""


@dataclass
class Model:
    name: str
    options: dict[str, Any] = field(default_factory=dict)
    """The arguments of LangChain's class for the model."""


@dataclass
class AgentDefinition:
    name: str
    tone: str
    languages: list[str]
    time_zone: ZoneInfo
    model: Model
    days_kept: int
    """How long a conversation is kept."""
    site: str
    """The only address whose pages can call the chat from a browser."""
    actions: list[Action[Any]]
    instructions: list[str]
    """What the model is told besides what every agent is told."""


class UserMessage(BaseModel):
    role: Literal["user"] = "user"
    text: str


class MessageDetails(BaseModel):
    """What the application tells the model about the message of the user before it."""

    role: Literal["app"] = "app"
    sent_at: datetime
    """In the time zone of the agent."""
    page: str
    """The page that the visitor was on."""


class ActionCall(BaseModel):
    id: str
    name: str
    input: dict[str, JsonValue]


class AssistantMessage(BaseModel):
    role: Literal["assistant"] = "assistant"
    text: str
    calls: list[ActionCall]
    """The actions that the model asked for after the text."""


class ActionResult(BaseModel):
    role: Literal["tool"] = "tool"
    call: str
    """The id of the call."""
    output: str


type Message = UserMessage | MessageDetails | AssistantMessage | ActionResult


class ConversationStore(Protocol):
    async def load(self, conversation: UUID) -> list[Message]:
        """Gives its messages in order, or none if it has not started."""

    async def add_user_message(
        self, conversation: UUID, message: UserMessage, details: MessageDetails
    ) -> None:
        """Saves both or neither. Starts the conversation too, if this is its first message."""

    async def save_answer(self, conversation: UUID, messages: list[Message]) -> None: ...
