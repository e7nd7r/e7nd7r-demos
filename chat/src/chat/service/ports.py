"""What the chat needs from outside, whoever gives it."""

from typing import Protocol

from pydantic import BaseModel, JsonValue


class ActionFailed(Exception):
    """An action without an output. Its text is the reason, written for the model to explain."""


class Action(Protocol):
    """Something that the chat can read or do in another system."""

    name: str
    description: str
    """Tells the model what the action does and what it returns."""
    input: type[BaseModel]
    """Its schema goes to the model."""

    async def run(self, input: dict[str, JsonValue]) -> JsonValue:
        """Gives the output, or raises ActionFailed.

        Whoever calls it checks the values with `input` first, and passes its
        `model_dump(mode="json")`.
        """
        ...
