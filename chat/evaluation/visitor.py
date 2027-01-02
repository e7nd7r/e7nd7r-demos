"""Asks the chat as a visitor does, and checks what it saved of each answer."""

from collections.abc import AsyncIterator
from uuid import UUID, uuid4

import httpx
import psycopg
from psycopg.rows import class_row

from chat.postgres import PostgresConversations
from chat.service.ports import ActionResult, AssistantMessage, MessageDetails
from evaluation.checks import Answer, check
from evaluation.question import Conversation, Question
from evaluation.results import Line, Record
from evaluation.server import TURNSTILE_TEST_TOKEN


async def ask(
    url: str, database: str, store: PostgresConversations, set_name: str, conversation: Conversation
) -> AsyncIterator[Line]:
    """Asks its questions one after another, and gives each answer as soon as it is checked."""
    id = uuid4()
    asked = before = ""
    for number, question in enumerate(conversation.questions, 1):
        await _send_and_wait(f"{url}/conversations/{id}", question)
        record = await _last_record(database, id)
        messages = await store.load(id)
        asked += question.text + "\n"
        answer = Answer(
            text=record.answer,
            sent_on=[m.sent_at for m in messages if isinstance(m, MessageDetails)][-1].date(),
            asked=asked,
            before=before,
            actions=[
                call.name for m in messages if isinstance(m, AssistantMessage) for call in m.calls
            ],
            outputs="\n".join(m.output for m in messages if isinstance(m, ActionResult)),
            failed=record.result == "failed",
        )
        before = record.answer
        checked = check(question, answer)
        yield Line(
            **record.model_dump(),
            set=set_name,
            conversation=conversation.name,
            id=f"{conversation.name}-{number}",
            page=question.page,
            known=question.known,
            unknown=question.unknown,
            verdict=checked.verdict,
            wrong=checked.wrong,
            wrong_words=checked.wrong_words,
            doubts=checked.doubts,
            own_amounts=checked.own_amounts,
        )


async def _send_and_wait(url: str, question: Question) -> None:
    body = {
        "text": question.text,
        "ui": {"page": question.page},
        "turnstile": TURNSTILE_TEST_TOKEN,
    }
    async with (
        # The server writes something every few seconds while an answer is on its way.
        httpx.AsyncClient(timeout=60) as client,
        client.stream("GET", f"{url}/events") as events,
    ):
        lines = events.aiter_lines()
        await _wait_for(lines, "snapshot")
        (await client.post(f"{url}/messages", json=body)).raise_for_status()
        await _wait_for(lines, "done", "failed")


async def _wait_for(lines: AsyncIterator[str], *events: str) -> None:
    async for line in lines:
        if line in [f"event: {event}" for event in events]:
            return
    raise ConnectionError("The chat's server closed the connection.")


async def _last_record(database: str, conversation: UUID) -> Record:
    async with await psycopg.AsyncConnection.connect(database) as connection:
        rows = connection.cursor(row_factory=class_row(Record))
        await rows.execute(
            "SELECT asked_at, question, answer, model, tools AS actions, result, "
            "input, cached, output, extract(epoch FROM total_time) AS seconds, "
            "extract(epoch FROM time_to_first_token) AS seconds_to_first_word "
            "FROM question_records WHERE conversation = %s ORDER BY asked_at DESC LIMIT 1",
            [conversation],
        )
        record = await rows.fetchone()
        assert record is not None
        return record
