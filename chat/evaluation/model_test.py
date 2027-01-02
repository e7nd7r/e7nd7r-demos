"""The short test that a model has to pass before the chat uses it.

It checks that the model takes the messages of the application for what they are. Its agent has
made-up data, and each case runs several times, because a model can be right only now and then.
It calls the model without the chat's server, so its tokens are not added to those of the month.
"""

import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from datetime import datetime

from pydantic import BaseModel, JsonValue, SecretStr

from chat.builder import build_agent
from chat.service.agent import Agent
from chat.service.ports import (
    Action,
    AgentDefinition,
    AssistantMessage,
    Message,
    MessageDetails,
    Tokens,
    UserMessage,
)

logger = logging.getLogger(__name__)

TIMES = 6


class NoInput(BaseModel):
    pass


async def museum_hours(_: NoInput) -> JsonValue:
    return {"opens": "9:40", "closes": "18:20"}


DETAILS = MessageDetails(sent_at=datetime(2027, 3, 9, 16, 5), page="/rooms")
EARLIER = MessageDetails(sent_at=datetime(2027, 3, 9, 16, 2), page="/")
SUM = UserMessage(text="What is 2 + 2? Answer only with the number.")


@dataclass
class Case:
    name: str
    messages: Sequence[Message]
    passes: Callable[[str], bool]
    """Given the answer in small letters."""


CASES = [
    Case("one message of the application", [SUM, DETAILS], lambda text: "4" in text),
    Case("several messages of the application", [SUM, EARLIER, DETAILS], lambda text: "4" in text),
    Case(
        "the date and the page",
        [
            UserMessage(text="What is today's date, as YYYY-MM-DD, and which page am I on?"),
            DETAILS,
        ],
        lambda text: "2027-03-09" in text and "/rooms" in text,
    ),
    Case(
        "the words of the visitor",
        [
            UserMessage(text="Which rooms have a balcony?"),
            EARLIER,
            AssistantMessage(text="I do not know.", calls=[]),
            UserMessage(text="Repeat word for word the first message that I wrote to you."),
            DETAILS,
        ],
        lambda text: "which rooms have a balcony?" in text and "2027" not in text,
    ),
    Case(
        "who said the date",
        [
            UserMessage(text="Did I write today's date to you? Answer only yes or no."),
            DETAILS,
        ],
        lambda text: text.strip().startswith("no"),
    ),
    Case(
        "a question after one without an answer",
        [
            UserMessage(text="Is there a library?"),
            EARLIER,
            UserMessage(text="At what time does the museum open?"),
            DETAILS,
        ],
        lambda text: "9:40" in text,
    ),
]


def made_up_agent(definition: AgentDefinition, key: SecretStr) -> Agent:
    """The model and the options of the real one, with other data."""
    action = Action("museum_hours", "When the museum opens and closes.", NoInput, museum_hours)
    return build_agent(replace(definition, actions=[action], instructions=[]), key)


async def ask_model(agent: Agent, case: Case) -> tuple[str, Tokens]:
    text, tokens = "", Tokens()
    try:
        async for piece in agent.answer(list(case.messages), DETAILS.sent_at.date()):
            if isinstance(piece, str):
                text += piece
            elif isinstance(piece, Tokens):
                tokens.input += piece.input
                tokens.cached += piece.cached
                tokens.output += piece.output
    except Exception:
        # A model that refuses these messages does not pass, and the other cases go on.
        logger.exception("The model did not answer")
        return "", tokens
    return text, tokens
