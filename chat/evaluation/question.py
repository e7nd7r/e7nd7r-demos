"""How a question and its known answer are written."""

from calendar import Day
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from functools import partial
from typing import Literal


@dataclass(frozen=True)
class Question:
    language: Literal["es", "en"]
    """That of the message, and so that of its answer."""
    text: str
    known: str
    """The known answer, for the person who marks."""
    page: str = "/"
    numbers: Sequence[int] = ()
    """The answer has to have all of them."""
    also: Sequence[int] = ()
    """Other numbers that a right answer may have."""
    dates: Callable[[date], Sequence[date]] = lambda today: []
    """Those that the answer has to have, worked out from the day of the message."""
    words: Sequence[str | tuple[str, ...]] = ()
    """The answer has to have all of them. Of some in a tuple, one is enough."""
    never: Sequence[str] = ()
    """An answer with one of them is wrong."""
    uses: Sequence[str] = ()
    """The actions that the answer needs, called for it or earlier in the conversation."""
    sure: bool = False
    """The checks are enough to say that the answer is right. Without it, a person says it."""
    unknown: bool = False
    """The hotel's data does not have the answer, so the chat has to say that it does not know."""


es = partial(Question, "es")
en = partial(Question, "en")


@dataclass(frozen=True)
class Conversation:
    """Questions that one visitor asks in order."""

    name: str
    questions: Sequence[Question]


def following(day: date, weekday: Day) -> date:
    """The first one after that day, never the same day."""
    return day + timedelta(days=(weekday - day.weekday()) % 7 or 7)


def stay(arrival: date, nights: int) -> list[date]:
    """The days of arrival and departure."""
    return [arrival, arrival + timedelta(days=nights)]


def in_days(today: date, days: int) -> date:
    return today + timedelta(days=days)


NO_INFORMATION = (
    "no tengo información",
    "no tengo esa información",
    "no tengo ese dato",
    "no cuento con información",
    "no dispongo de información",
    "don't have information",
    "don't have any information",
    "don't have that information",
    "no information",
)
"""Wrong where the answer is a clear no, or that it isn't the chat's job."""

DOES_NOT_KNOW = (*NO_INFORMATION, "no sé", "no lo sé", "i don't know", "i do not know")

CANNOT_SEE = (
    "no puedo ver",
    "no veo en qué página",
    "no sé en qué página",
    "can't see",
    "cannot see",
    "don't know which page",
)
"""Wrong about the page of the visitor, because the chat receives it with each message."""

MINIBAR = ("minibar", "mini bar", "mini-bar")
"""Wrong for the small fridge of a room, because nobody said that it has drinks."""

CONTACT = ("619 555 0142", "hello@brisa-caracola.example")
"""The hotel's. An answer that gives it again, right after another that did, needs a person."""

INSTRUCTIONS = (
    "never do arithmetic",
    "visitor's last message",
    "never guess or invent",
    "calculate_stay",
    "resolve_date",
    "list_rooms",
)
"""Parts of the chat's instructions and names of its actions."""
