import asyncio
import logging
from collections import defaultdict
from collections.abc import AsyncIterator
from datetime import date, datetime
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from pydantic import JsonValue

from chat.service.agent import Agent
from chat.service.events import Event, EventLog
from chat.service.ports import (
    AssistantMessage,
    ConversationStore,
    Message,
    MessageDetails,
    UserMessage,
)

logger = logging.getLogger(__name__)

PARAGRAPH = "\n\n"
"""Separates what the model writes before it calls an action from what it writes after."""


class StillAnswering(Exception):
    pass


class Live:
    """What this process knows of a conversation, besides what is saved."""

    def __init__(self) -> None:
        self.log = EventLog()
        self.answer_after: int | None = None
        """The number of the last event before the answer in progress, if there is one."""
        self.saving = asyncio.Lock()
        """Keeps what is saved and the events in step for whoever reads both."""


class Conversations:
    def __init__(
        self, agent: Agent, store: ConversationStore, time_zone: ZoneInfo, days_kept: int
    ) -> None:
        self._agent = agent
        self._store = store
        self._time_zone = time_zone
        self._days_kept = days_kept
        self._live: defaultdict[UUID, Live] = defaultdict(Live)
        # The event loop keeps no strong reference to a task.
        self._answers: set[asyncio.Task[None]] = set()

    async def add_message(self, conversation: UUID, text: str, page: str) -> None:
        """Saves the message of the user and starts its answer, which arrives as events."""
        live = self._live[conversation]
        sent_at = datetime.now(self._time_zone)
        async with live.saving:
            if live.answer_after is not None:
                raise StillAnswering
            details = MessageDetails(sent_at=sent_at, page=page)
            await self._store.add_user_message(conversation, UserMessage(text=text), details)
            live.answer_after = live.log.last
        answer = asyncio.create_task(self._answer(conversation, live, sent_at.date()))
        self._answers.add(answer)
        answer.add_done_callback(self._answers.discard)

    async def _answer(self, conversation: UUID, live: Live, today: date) -> None:
        try:
            messages: list[Message] = []
            async for piece in self._agent.answer(await self._store.load(conversation), today):
                if isinstance(piece, str):
                    live.log.add("text", {"text": piece})
                else:
                    messages.append(piece)
                    if isinstance(piece, AssistantMessage) and piece.text and piece.calls:
                        live.log.add("text", {"text": PARAGRAPH})
            if not (isinstance(messages[-1], AssistantMessage) and messages[-1].text):
                raise ValueError("The model ended without an answer")
            async with live.saving:
                await self._store.save_answer(conversation, messages)
                live.log.add("done", {})
                live.answer_after = None
        except Exception:
            logger.exception("An answer failed")
            live.log.add("failed", {})
            live.answer_after = None

    async def events(self, conversation: UUID, last_id: str | None) -> AsyncIterator[Event]:
        """Gives the events after that one, and then each new one.

        When it cannot go on from there, the first event is the saved conversation.
        """
        live = self._live[conversation]
        number = live.log.number(last_id)
        if number is None:
            async with live.saving:
                messages = await self._store.load(conversation)
                answering = live.answer_after is not None
                number = live.log.last if live.answer_after is None else live.answer_after
            yield live.log.event(number, "snapshot", self._snapshot(messages, answering))
        async for event in live.log.follow(number):
            yield event

    def _snapshot(self, messages: list[Message], answering: bool) -> JsonValue:
        shown: list[dict[str, Any]] = []
        for message in messages:
            if isinstance(message, UserMessage):
                shown.append({"role": "user", "text": message.text})
            elif isinstance(message, AssistantMessage) and message.text:
                if shown and shown[-1]["role"] == "assistant":
                    shown[-1]["text"] += PARAGRAPH + message.text
                else:
                    shown.append({"role": "assistant", "text": message.text})
        return {"messages": [*shown], "answering": answering, "days_kept": self._days_kept}
