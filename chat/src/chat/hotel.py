"""The hotel's agent."""

from zoneinfo import ZoneInfo

from pydantic import BaseModel

from chat.payload import Payload
from chat.service.ports import Action, AgentDefinition, Model


class NoInput(BaseModel):
    pass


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
        site="http://localhost:3000",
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
                run=lambda _: payload.read(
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
                ),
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
    )
