"""What describes an agent."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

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
class AgentDefinition:
    actions: list[Action[Any]]
