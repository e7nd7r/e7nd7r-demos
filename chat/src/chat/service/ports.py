"""What the chat needs from outside, whoever gives it."""

from typing import Protocol

from pydantic import BaseModel


class DocumentEntry(BaseModel):
    id: str
    title: str
    summary: str


class DocumentLibrary(Protocol):
    async def index(self) -> list[DocumentEntry]: ...

    async def read(self, id: str) -> str | None:
        """The document's text, or None if there is no such document."""
        ...


class Amenity(BaseModel):
    name: str
    description: str | None = None


class Room(BaseModel):
    """A type of room, of which there can be several."""

    id: int
    slug: str
    name: str
    type: str
    description: str
    beds: str
    amenities: list[Amenity]
    included_services: list[str]
    capacity: int
    quantity: int
    price_per_night: int


class Place(BaseModel):
    id: int
    name: str
    description: str
    category: str
    travel_time: str
    schedule: str | None
    website: str | None


class HotelCatalog(Protocol):
    async def rooms(self) -> list[Room]: ...

    async def places(self) -> list[Place]: ...
