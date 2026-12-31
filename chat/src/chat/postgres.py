from uuid import UUID

from psycopg import AsyncConnection
from psycopg.rows import scalar_row
from psycopg.types.json import Jsonb
from pydantic import TypeAdapter

from chat.service.ports import Message, MessageDetails, UserMessage

MESSAGES: TypeAdapter[list[Message]] = TypeAdapter(list[Message])


class PostgresConversations:
    def __init__(self, url: str) -> None:
        self._url = url

    async def load(self, conversation: UUID) -> list[Message]:
        async with await AsyncConnection.connect(self._url, row_factory=scalar_row) as connection:
            rows = await connection.execute(
                "SELECT content || jsonb_build_object('role', role) FROM messages "
                "WHERE conversation = %s ORDER BY number",
                [conversation],
            )
            return MESSAGES.validate_python(await rows.fetchall())

    async def add_user_message(
        self, conversation: UUID, message: UserMessage, details: MessageDetails
    ) -> None:
        async with await AsyncConnection.connect(self._url) as connection:
            await connection.execute(
                "INSERT INTO conversations (id) VALUES (%s) ON CONFLICT DO NOTHING", [conversation]
            )
            await self._add(connection, conversation, message)
            await self._add(connection, conversation, details)

    async def save_answer(self, conversation: UUID, messages: list[Message]) -> None:
        async with await AsyncConnection.connect(self._url) as connection:
            for message in messages:
                await self._add(connection, conversation, message)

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
