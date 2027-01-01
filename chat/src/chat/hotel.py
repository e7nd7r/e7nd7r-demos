"""The hotel's agent."""

from datetime import date
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field, JsonValue, TypeAdapter, ValidationError

from chat.payload import Payload
from chat.service.ports import Action, ActionFailed, AgentDefinition, Model


class NoInput(BaseModel):
    pass


class Stay(BaseModel):
    room_ids: list[int] = Field(min_length=1, description="The `id` of each room in `list_rooms`.")
    nights: int | None = Field(
        default=None, ge=1, description="Instead of the arrival and the departure."
    )
    arrival: date | None = None
    departure: date | None = None
    people: int | None = Field(default=None, ge=1)


class Room(BaseModel):
    """What the sums need of each room that `list_rooms` gives."""

    id: int
    name: str
    price_per_night: int = Field(alias="pricePerNight")
    capacity: int


async def list_rooms(payload: Payload) -> JsonValue:
    return await payload.read(
        "rooms?pagination=false&populate[services][name]=true",
        [
            "slug",
            "name",
            "type",
            "description",
            "beds",
            "amenities.name",
            "amenities.description",
            "includedServices",
            "capacity",
            "quantity",
            "pricePerNight",
        ],
        output="docs",
    )


async def calculate_stay(payload: Payload, stay: Stay) -> JsonValue:
    nights = _nights(stay)
    try:
        rooms = TypeAdapter(list[Room]).validate_python(await list_rooms(payload))
    except ValidationError as error:
        raise ActionFailed("The data of the rooms is not complete.") from error
    by_id = {room.id: room for room in rooms}
    for room_id in stay.room_ids:
        if room_id not in by_id:
            raise ActionFailed(f"There is no room {room_id}.")

    chosen = [by_id[room_id] for room_id in stay.room_ids]
    cheapest = min(room.price_per_night for room in chosen)
    output: list[JsonValue] = []
    for room in chosen:
        difference = room.price_per_night - cheapest
        numbers: dict[str, JsonValue] = {
            "id": room.id,
            "name": room.name,
            "price_per_night": room.price_per_night,
            "difference_per_night": difference,
        }
        if nights is not None:
            numbers["nights"] = nights
            numbers["total"] = room.price_per_night * nights
            numbers["difference_in_total"] = difference * nights
        if stay.people is not None:
            numbers["people_fit"] = stay.people <= room.capacity
        output.append(numbers)
    return output


def _nights(stay: Stay) -> int | None:
    match stay.nights, stay.arrival, stay.departure:
        case nights, None, None:
            return nights
        case None, date() as arrival, date() as departure:
            if departure <= arrival:
                raise ActionFailed("The departure must be after the arrival.")
            return (departure - arrival).days
        case _:
            raise ActionFailed("Give either the nights, or the arrival and the departure.")


def hotel_agent(payload: Payload) -> AgentDefinition:
    return AgentDefinition(
        name="Marea",
        tone="You are warm, clear and brief, like a good receptionist.",
        languages=["English", "Spanish"],
        time_zone=ZoneInfo("America/Bahia_Banderas"),
        model=Model(
            "claude-haiku-5-5",
            {
                "effort": "low",
                # Otherwise a summary of its thinking, which nobody reads, delays the first word.
                "thinking": {"type": "adaptive", "display": "omitted"},
                # Claude caches the prompt only when the request asks for it.
                "model_kwargs": {"cache_control": {"type": "ephemeral"}},
            },
        ),
        days_kept=30,
        messages_per_conversation=30,
        conversations_per_day=5,
        monthly_input_tokens=60_000_000,
        monthly_output_tokens=4_000_000,
        actions=[
            Action(
                name="general_information",
                description="What the hotel is, its address, phone and e-mail, and the hours of "
                "check-in and check-out.",
                input=NoInput,
                run=lambda _: payload.read(
                    "globals/hotel",
                    ["name", "description", "address", "phone", "email", "checkIn", "checkOut"],
                ),
            ),
            Action(
                name="policies",
                description="The hotel's rules about cancellations, pets and children.",
                input=NoInput,
                run=lambda _: payload.read(
                    "globals/hotel", ["cancellationPolicy", "petPolicy", "childrenPolicy"]
                ),
            ),
            Action(
                name="frequent_questions",
                description="The questions that guests ask most, with their answers: the airport, "
                "parking, Wi-Fi, luggage and prices, among others.",
                input=NoInput,
                run=lambda _: payload.read(
                    "globals/hotel", ["faqs.question", "faqs.answer"], output="faqs"
                ),
            ),
            Action(
                name="services",
                description="What the hotel offers besides the rooms, with its schedule and its "
                "price in US dollars, which is for a room that does not include it.",
                input=NoInput,
                run=lambda _: payload.read(
                    # Payload gives ten records at a time unless `pagination` is off.
                    "services?pagination=false",
                    ["name", "description", "schedule", "price"],
                    output="docs",
                ),
            ),
            Action(
                name="list_rooms",
                description="The hotel's types of room: price per night in US dollars, how many "
                "people fit, beds, amenities, included services, and how many rooms of each type "
                "there are.",
                input=NoInput,
                run=lambda _: list_rooms(payload),
            ),
            Action(
                name="calculate_stay",
                description="The numbers of each room given, on its own: price per night and, with "
                "the nights or the dates, its total for the stay. The totals of several rooms are "
                "not added up. Each difference is with the cheapest of the rooms given, not of the "
                "hotel. Prices are in US dollars. With `people`, also whether all of them fit in "
                "that one room.",
                input=Stay,
                run=lambda stay: calculate_stay(payload, stay),
            ),
            Action(
                name="list_places",
                description="Beaches, restaurants and activities near the hotel: what each one is, "
                "how long it takes to get there, its schedule and its website.",
                input=NoInput,
                run=lambda _: payload.read(
                    "places?pagination=false",
                    ["name", "description", "category", "travelTime", "schedule", "website"],
                    output="docs",
                ),
            ),
        ],
        instructions=[
            "Never do arithmetic yourself.",
            "Take totals, differences in price and whether people fit from calculate_stay.",
        ],
    )
