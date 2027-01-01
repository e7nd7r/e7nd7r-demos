from uuid import UUID
from zoneinfo import ZoneInfo

from psycopg import AsyncConnection
from psycopg.rows import class_row, scalar_row
from psycopg.types.json import Jsonb
from pydantic import TypeAdapter

from chat.service.ports import Message, MessageDetails, Record, Tokens, UserMessage

MESSAGES: TypeAdapter[list[Message]] = TypeAdapter(list[Message])


class PostgresConversations:
    def __init__(self, url: str, time_zone: ZoneInfo) -> None:
        self._url = url
        # Where a day and a month begin.
        self._time_zone = time_zone.key

    async def load(self, conversation: UUID) -> list[Message]:
        async with await AsyncConnection.connect(self._url, row_factory=scalar_row) as connection:
            rows = await connection.execute(
                "SELECT content || jsonb_build_object('role', role) FROM messages "
                "WHERE conversation = %s ORDER BY number",
                [conversation],
            )
            return MESSAGES.validate_python(await rows.fetchall())

    async def add_user_message(
        self, conversation: UUID, visitor: str, message: UserMessage, details: MessageDetails
    ) -> None:
        async with await AsyncConnection.connect(self._url) as connection:
            await connection.execute(
                "INSERT INTO conversations (id, visitor) VALUES (%s, %s) ON CONFLICT DO NOTHING",
                [conversation, visitor],
            )
            await self._add(connection, conversation, message)
            await self._add(connection, conversation, details)

    async def save_answer(
        self, conversation: UUID, messages: list[Message], record: Record
    ) -> None:
        async with await AsyncConnection.connect(self._url) as connection:
            for message in messages:
                await self._add(connection, conversation, message)
            values = {
                **record.model_dump(exclude={"tokens"}),
                **record.tokens.model_dump(),
                "conversation": conversation,
                "time_zone": self._time_zone,
            }
            await connection.execute(
                "INSERT INTO question_records VALUES (%(conversation)s, %(asked_at)s, "
                "%(question)s, %(answer)s, %(time_to_first_token)s, %(total_time)s, %(input)s, "
                "%(cached)s, %(output)s, %(model)s, %(tools)s, %(result)s)",
                values,
            )
            await connection.execute(
                "INSERT INTO monthly_tokens AS saved "
                "VALUES (date_trunc('month', now() AT TIME ZONE %(time_zone)s), "
                "%(input)s, %(cached)s, %(output)s) "
                "ON CONFLICT (month) DO UPDATE SET input = saved.input + excluded.input, "
                "cached = saved.cached + excluded.cached, output = saved.output + excluded.output",
                values,
            )

    async def started_today(self, visitor: str) -> int:
        async with await AsyncConnection.connect(self._url, row_factory=scalar_row) as connection:
            rows = await connection.execute(
                "SELECT count(*) FROM conversations "
                "WHERE visitor = %s AND started_at >= date_trunc('day', now(), %s)",
                [visitor, self._time_zone],
            )
            return int(await rows.fetchone() or 0)

    async def tokens_this_month(self) -> Tokens:
        async with await AsyncConnection.connect(self._url) as connection:
            rows = connection.cursor(row_factory=class_row(Tokens))
            await rows.execute(
                "SELECT input, cached, output FROM monthly_tokens "
                "WHERE month = date_trunc('month', now() AT TIME ZONE %s)",
                [self._time_zone],
            )
            return await rows.fetchone() or Tokens()

    async def delete_older_than(self, days: int) -> None:
        async with await AsyncConnection.connect(self._url) as connection:
            await connection.execute(
                "DELETE FROM conversations WHERE started_at < now() - %s * interval '1 day'", [days]
            )

    async def _add(self, connection: AsyncConnection, conversation: UUID, message: Message) -> None:
        await connection.execute(
            "INSERT INTO messages (conversation, number, role, content) "
            "SELECT %(id)s, count(*) + 1, %(role)s, %(content)s FROM messages "
            "WHERE conversation = %(id)s",
            {
                "id": conversation,
                "role": message.role,
                "content": Jsonb(message.model_dump(mode="json", exclude={"role"})),
            },
        )
