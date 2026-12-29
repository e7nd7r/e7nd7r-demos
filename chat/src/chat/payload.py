from typing import Any

import httpx
from pydantic import AnyHttpUrl, SecretStr

from chat.config import Document
from chat.service.ports import DocumentEntry, Place, Room


class PayloadHotel:
    """Reads the documents, the rooms and the places from Payload, each time they are asked for."""

    def __init__(self, url: AnyHttpUrl, api_key: SecretStr, documents: list[Document]) -> None:
        self._url = f"{url}api/"
        self._api_key = api_key
        self._documents = {document.id: document for document in documents}

    async def index(self) -> list[DocumentEntry]:
        return [
            DocumentEntry(id=document.id, title=document.title, summary=document.summary)
            for document in self._documents.values()
        ]

    async def read(self, id: str) -> str | None:
        document = self._documents.get(id)
        if document is None:
            return None
        answer = await self._get(document.source)
        records = [answer] if document.list is None else answer[document.list]
        return "\n\n".join(_text(record, document.fields) for record in records)

    async def rooms(self) -> list[Room]:
        answer = await self._get("rooms")
        return [
            Room.model_validate(
                room
                | {
                    "included_services": [service["name"] for service in room["includedServices"]],
                    "price_per_night": room["pricePerNight"],
                }
            )
            for room in answer["docs"]
        ]

    async def places(self) -> list[Place]:
        answer = await self._get("places")
        return [
            Place.model_validate(place | {"travel_time": place["travelTime"]})
            for place in answer["docs"]
        ]

    async def _get(self, address: str) -> Any:
        headers = {"Authorization": f"apiClients API-Key {self._api_key.get_secret_value()}"}
        async with httpx.AsyncClient(base_url=self._url, headers=headers) as client:
            # Otherwise Payload gives only the first ten. The depth brings the services' names.
            response = await client.get(
                address, params={"pagination": "false", "sort": "id", "depth": 1}
            )
        return response.raise_for_status().json()


def _text(record: dict[str, Any], fields: dict[str, str]) -> str:
    # A name that Payload doesn't know is an error in the client's file, and not an empty field.
    return "\n".join(
        f"{label}: {record[field]}"
        for field, label in fields.items()
        if record[field] not in (None, "")
    )
