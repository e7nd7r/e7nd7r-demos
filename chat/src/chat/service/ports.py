"""What describes an agent, and what the service needs from outside."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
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
    messages_per_conversation: int
    """Those of the visitor."""
    conversations_per_day: int
    """Those that one visitor can start."""
    monthly_input_tokens: int
    monthly_output_tokens: int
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


class Tokens(BaseModel):
    input: int = 0
    """The cached ones too."""
    cached: int = 0
    output: int = 0


class Record(BaseModel):
    """How the answer to a question went."""

    asked_at: datetime
    question: str
    answer: str
    time_to_first_token: timedelta | None
    """None if the answer failed before its first word."""
    total_time: timedelta
    tokens: Tokens
    model: str
    tools: list[str]
    result: Literal["answered", "failed"]


class VisitorCheck(Protocol):
    async def accepts(self, token: str) -> bool:
        """Tells whether the token shows that the visitor is not a bot."""


class ConversationStore(Protocol):
    async def load(self, conversation: UUID) -> list[Message]:
        """Gives its messages in order, or none if it has not started."""

    async def add_user_message(
        self, conversation: UUID, visitor: str, message: UserMessage, details: MessageDetails
    ) -> None:
        """Saves both or neither. Starts the conversation too, if this is its first message."""

    async def save_answer(
        self, conversation: UUID, messages: list[Message], record: Record
    ) -> None:
        """Saves the answer, without messages if it failed, and adds its tokens to the month."""

    async def started_today(self, visitor: str) -> int:
        """Gives how many conversations the visitor has started today."""

    async def tokens_this_month(self) -> Tokens: ...

    async def delete_older_than(self, days: int) -> None:
        """Deletes the conversations that started before that, with their records."""
