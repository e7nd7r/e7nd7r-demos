import asyncio
import hmac
import logging
import time
from collections import defaultdict
from collections.abc import AsyncIterator
from datetime import datetime, timedelta
from typing import Any, Literal
from uuid import UUID

from pydantic import JsonValue

from chat.service.agent import Agent
from chat.service.events import Event, EventLog
from chat.service.ports import (
    AgentDefinition,
    AssistantMessage,
    ConversationStore,
    Message,
    MessageDetails,
    Record,
    Tokens,
    UserMessage,
    VisitorCheck,
)

logger = logging.getLogger(__name__)

PARAGRAPH = "\n\n"
"""Separates what the model writes before it calls an action from what it writes after."""

SECONDS_BETWEEN_DELETIONS = 24 * 60 * 60


class StillAnswering(Exception):
    pass


class Closed(Exception):
    """The conversation has all the messages that it can have."""


class NotAccepted(Exception):
    """The visitor may be a bot."""


class TooManyConversations(Exception):
    """The visitor has started all those of a day."""


class Unavailable(Exception):
    """The tokens of the month are spent."""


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
        self,
        agent: Agent,
        store: ConversationStore,
        check: VisitorCheck,
        definition: AgentDefinition,
        visitor_key: str,
    ) -> None:
        self._agent = agent
        self._store = store
        self._check = check
        self._definition = definition
        self._visitor_key = visitor_key.encode()
        self._live: defaultdict[UUID, Live] = defaultdict(Live)
        # The event loop keeps no strong reference to a task.
        self._answers: set[asyncio.Task[None]] = set()

    async def add_message(
        self, conversation: UUID, text: str, page: str, address: str, token: str | None
    ) -> None:
        """Saves the message of the user and starts its answer, which arrives as events."""
        live = self._live[conversation]
        start = time.monotonic()
        sent_at = datetime.now(self._definition.time_zone)
        visitor = hmac.digest(self._visitor_key, address.encode(), "sha256").hex()
        async with live.saving:
            if live.answer_after is not None:
                raise StillAnswering
            messages = await self._store.load(conversation)
            await self._check_limits(messages, visitor, token)
            details = MessageDetails(sent_at=sent_at, page=page)
            await self._store.add_user_message(
                conversation, visitor, UserMessage(text=text), details
            )
            live.answer_after = live.log.last
        answer = asyncio.create_task(self._answer(conversation, live, text, sent_at, start))
        self._answers.add(answer)
        answer.add_done_callback(self._answers.discard)

    async def _check_limits(self, messages: list[Message], visitor: str, token: str | None) -> None:
        if self._closed(messages):
            raise Closed
        spent = await self._store.tokens_this_month()
        if (
            spent.input >= self._definition.monthly_input_tokens
            or spent.output >= self._definition.monthly_output_tokens
        ):
            raise Unavailable
        if messages:
            return
        if await self._store.started_today(visitor) >= self._definition.conversations_per_day:
            raise TooManyConversations
        # The last one, because a token works only once.
        if token is None or not await self._check.accepts(token):
            raise NotAccepted

    def _closed(self, messages: list[Message]) -> bool:
        sent = sum(isinstance(message, UserMessage) for message in messages)
        return sent >= self._definition.messages_per_conversation

    async def _answer(
        self, conversation: UUID, live: Live, text: str, asked_at: datetime, start: float
    ) -> None:
        first_token: timedelta | None = None
        tokens = Tokens()
        conversation_so_far: list[Message] = []
        written: list[Message] = []
        result: Literal["answered", "failed"] = "failed"
        try:
            conversation_so_far = await self._store.load(conversation)
            async for piece in self._agent.answer(conversation_so_far, asked_at.date()):
                if isinstance(piece, str):
                    first_token = first_token or timedelta(seconds=time.monotonic() - start)
                    live.log.add("text", {"text": piece})
                elif isinstance(piece, Tokens):
                    tokens.input += piece.input
                    tokens.cached += piece.cached
                    tokens.output += piece.output
                else:
                    written.append(piece)
                    if isinstance(piece, AssistantMessage) and piece.text and piece.calls:
                        live.log.add("text", {"text": PARAGRAPH})
            if not (isinstance(written[-1], AssistantMessage) and written[-1].text):
                raise ValueError("The model ended without an answer")
            result = "answered"
        except Exception:
            logger.exception("An answer failed")

        answers = [message for message in written if isinstance(message, AssistantMessage)]
        record = Record(
            asked_at=asked_at,
            question=text,
            answer=PARAGRAPH.join(message.text for message in answers if message.text),
            time_to_first_token=first_token,
            total_time=timedelta(seconds=time.monotonic() - start),
            tokens=tokens,
            model=self._definition.model.name,
            tools=[call.name for message in answers for call in message.calls],
            result=result,
        )
        async with live.saving:
            try:
                await self._store.save_answer(
                    conversation, written if result == "answered" else [], record
                )
            except Exception:
                logger.exception("An answer was not saved")
                result = "failed"
            live.log.add("done" if result == "answered" else "failed", {})
            if self._closed(conversation_so_far):
                live.log.add("closed", {})
            live.answer_after = None

    async def delete_old_ones(self) -> None:
        """Deletes the conversations whose days have passed, now and then once a day."""
        while True:
            try:
                await self._store.delete_older_than(self._definition.days_kept)
            except Exception:
                logger.exception("The old conversations were not deleted")
            await asyncio.sleep(SECONDS_BETWEEN_DELETIONS)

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
        return {
            "messages": [*shown],
            "answering": answering,
            "closed": self._closed(messages),
            "days_kept": self._definition.days_kept,
        }
