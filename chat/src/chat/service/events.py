import asyncio
from collections import deque
from collections.abc import AsyncIterator
from dataclasses import dataclass
from uuid import uuid4

from pydantic import JsonValue

SECONDS_KEPT = 5 * 60


@dataclass
class Event:
    id: str
    number: int
    name: str
    data: JsonValue


class EventLog:
    """The last events of one conversation, numbered from 1."""

    def __init__(self) -> None:
        # Part of each id, because the numbers begin again when the server restarts.
        self._start = uuid4().hex
        self.last = 0
        self._forgotten = 0
        self._events: deque[Event] = deque()
        self._added = asyncio.Event()

    def event(self, number: int, name: str, data: JsonValue) -> Event:
        return Event(f"{self._start}-{number}", number, name, data)

    def add(self, name: str, data: JsonValue) -> None:
        self.last += 1
        self._events.append(self.event(self.last, name, data))
        asyncio.get_running_loop().call_later(SECONDS_KEPT, self._forget_first)
        self._added.set()
        self._added = asyncio.Event()

    def _forget_first(self) -> None:
        self._forgotten = self._events.popleft().number

    def number(self, id: str | None) -> int | None:
        """Gives the number of the event with that id, if every one after it is still here."""
        start, _, number = (id or "").partition("-")
        if start != self._start or not number.isdecimal():
            return None
        return int(number) if self._forgotten <= int(number) <= self.last else None

    async def follow(self, number: int) -> AsyncIterator[Event]:
        """Gives the events after that number, and then each new one, without end."""
        while True:
            # Taken before looking, so that an event added in the meantime is not missed.
            added = self._added
            for event in [event for event in self._events if event.number > number]:
                yield event
                number = event.number
            await added.wait()
