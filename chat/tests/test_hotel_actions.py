"""The hotel's actions against the real site, with its content as the migrations leave it."""

import json
import logging
import os
from collections.abc import Iterator
from typing import Any

import httpx
import pytest
from conftest import CHAT, example_values
from pydantic import JsonValue

from chat.hotel import hotel_agent
from chat.main import agent
from chat.payload import Payload
from chat.service.ports import ActionFailed

pytestmark = pytest.mark.anyio

ACTIONS = {action.name: action for action in agent.actions}


async def run(name: str, **values: Any) -> Any:
    return await ACTIONS[name].run(ACTIONS[name].input(**values))


@pytest.fixture
def owner() -> Iterator[httpx.Client]:
    """The owner, signed in to the site's API."""
    site = example_values(CHAT.parent / "site")
    credentials = {"email": site["ADMIN_EMAIL"], "password": site["ADMIN_PASSWORD"]}
    with httpx.Client(base_url=f"{os.environ['PAYLOAD_URL']}/api") as client:
        answer = client.post("/users/login", json=credentials).raise_for_status().json()
        client.headers["Authorization"] = f"JWT {answer['token']}"
        yield client


def all_of(owner: httpx.Client, collection: str) -> list[dict[str, Any]]:
    answer = owner.get(f"/{collection}", params={"pagination": "false", "depth": 1})
    docs: list[dict[str, Any]] = answer.raise_for_status().json()["docs"]
    return docs


def hotel(owner: httpx.Client) -> dict[str, Any]:
    answer: dict[str, Any] = owner.get("/globals/hotel").raise_for_status().json()
    return answer


def only(record: dict[str, Any], *fields: str) -> dict[str, Any]:
    """Those fields of a record, and its id, which Payload always gives."""
    return {field: record[field] for field in ("id", *fields)}


def by_id(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(records, key=lambda record: str(record["id"]))


async def test_gives_the_general_information(owner: httpx.Client) -> None:
    output = await run("general_information")

    fields = ("name", "description", "address", "phone", "email", "checkIn", "checkOut")
    assert output == only(hotel(owner), *fields)
    assert output["name"] == "Hotel Brisa Caracola"


async def test_gives_the_policies(owner: httpx.Client) -> None:
    output = await run("policies")

    fields = ("cancellationPolicy", "petPolicy", "childrenPolicy")
    assert output == only(hotel(owner), *fields)
    assert output["petPolicy"].startswith("One dog of up to 15 kg")


async def test_gives_the_frequent_questions(owner: httpx.Client) -> None:
    output = await run("frequent_questions")

    assert output == [only(faq, "question", "answer") for faq in hotel(owner)["faqs"]]
    assert "Is there parking?" in [faq["question"] for faq in output]


async def test_gives_the_services(owner: httpx.Client) -> None:
    output = await run("services")

    fields = ("name", "description", "schedule", "price")
    saved = [only(service, *fields) for service in all_of(owner, "services")]
    assert by_id(output) == by_id(saved)
    assert {service["name"]: service["price"] for service in output} == {
        "Breakfast": 14,
        "Beach kit": 20,
        "Airport transfer": 85,
        "Massage": 70,
    }


async def test_gives_the_rooms(owner: httpx.Client) -> None:
    output = await run("list_rooms")

    simple = ("slug", "name", "type", "description", "beds", "capacity", "quantity")
    saved = [
        only(room, *simple, "pricePerNight")
        | {
            "amenities": [only(a, "name", "description") for a in room["amenities"]],
            "includedServices": [only(s, "name") for s in room["includedServices"]],
        }
        for room in all_of(owner, "rooms")
    ]
    assert by_id(output) == by_id(saved)
    assert {room["slug"]: room["pricePerNight"] for room in output} == {
        "garden-room": 120,
        "palm-room": 150,
        "ocean-suite": 240,
        "family-loft": 210,
    }


async def test_gives_the_places(owner: httpx.Client) -> None:
    output = await run("list_places")

    fields = ("name", "description", "category", "travelTime", "schedule", "website")
    saved = [only(place, *fields) for place in all_of(owner, "places")]
    assert by_id(output) == by_id(saved)
    websites = {place["name"]: place["website"] for place in output}
    assert websites["Fogón Pelícano"] == "https://fogon-pelicano.example"


async def test_gives_a_new_price_at_once(owner: httpx.Client) -> None:
    room, *_ = all_of(owner, "rooms")

    async def price() -> int:
        rooms = await run("list_rooms")
        [found] = [r["pricePerNight"] for r in rooms if r["id"] == room["id"]]
        assert isinstance(found, int)
        return found

    assert await price() == room["pricePerNight"]
    try:
        changed = {"pricePerNight": room["pricePerNight"] + 7}
        owner.patch(f"/rooms/{room['id']}", json=changed).raise_for_status()
        assert await price() == room["pricePerNight"] + 7
    finally:
        original = {"pricePerNight": room["pricePerNight"]}
        owner.patch(f"/rooms/{room['id']}", json=original).raise_for_status()


async def test_gives_every_place_when_there_are_many(owner: httpx.Client) -> None:
    # Payload gives ten at a time unless it is asked for all.
    before = all_of(owner, "places")
    copied = ("description", "category", "latitude", "longitude", "travelTime")
    place = {field: before[0][field] for field in copied}
    place["photos"] = [photo["id"] for photo in before[0]["photos"]]
    created: list[int] = []
    try:
        for number in range(11 - len(before)):
            data = {**place, "name": f"Test {number}"}
            answer = owner.post("/places", json=data).raise_for_status().json()
            created.append(answer["doc"]["id"])

        assert len(await run("list_places")) == 11
    finally:
        for id in created:
            owner.delete(f"/places/{id}").raise_for_status()


async def room_ids(*names: str) -> list[int]:
    ids = {room["name"]: room["id"] for room in await run("list_rooms")}
    return [ids[name] for name in names]


async def test_compares_the_price_per_night() -> None:
    ocean, palm = await room_ids("Ocean Suite", "Palm Room")

    output = await run("calculate_stay", room_ids=[ocean, palm])

    # The cheapest is the Palm Room, though the hotel has a cheaper one.
    assert by_id(output) == by_id(
        [
            {
                "id": ocean,
                "name": "Ocean Suite",
                "price_per_night": 240,
                "difference_per_night": 90,
            },
            {"id": palm, "name": "Palm Room", "price_per_night": 150, "difference_per_night": 0},
        ]
    )


@pytest.mark.parametrize(
    "stay",
    [{"nights": 3}, {"arrival": "2026-12-30", "departure": "2027-01-02"}],
    ids=["nights", "dates"],
)
async def test_calculates_a_stay(stay: dict[str, Any]) -> None:
    ocean, palm = await room_ids("Ocean Suite", "Palm Room")

    # As many people as fit in the Ocean Suite, and one too many for the Palm Room.
    output = await run("calculate_stay", room_ids=[ocean, palm], people=4, **stay)

    fields = ("nights", "total", "difference_in_total", "people_fit")
    assert {room["name"]: tuple(room[field] for field in fields) for room in output} == {
        "Ocean Suite": (3, 720, 270, True),
        "Palm Room": (3, 450, 0, False),
    }


@pytest.mark.parametrize("missing", ["id", "name", "pricePerNight", "capacity"])
async def test_gives_no_number_when_a_field_is_missing(missing: str) -> None:
    room: dict[str, JsonValue] = {"id": 1, "name": "A room", "pricePerNight": 100, "capacity": 2}
    del room[missing]

    class Incomplete(Payload):
        async def read(self, path: str, fields: list[str], output: str | None = None) -> JsonValue:
            return [room]

    actions = {action.name: action for action in hotel_agent(Incomplete("", "")).actions}
    calculate_stay = actions["calculate_stay"]

    with pytest.raises(ActionFailed):
        await calculate_stay.run(calculate_stay.input(room_ids=[1]))


async def test_the_key_is_never_shown(
    caplog: pytest.LogCaptureFixture,
    capfd: pytest.CaptureFixture[str],
) -> None:
    caplog.set_level(logging.DEBUG)

    # `calculate_stay` reads the same rooms as `list_rooms`.
    outputs = json.dumps([await run(name) for name in ACTIONS if name != "calculate_stay"])

    written = capfd.readouterr()
    # The addresses are logged, so a key in one of them would be too.
    assert "/api/rooms" in caplog.text
    assert os.environ["CHAT_API_KEY"] not in outputs + caplog.text + written.out + written.err


def test_the_data_comes_only_from_the_site(owner: httpx.Client) -> None:
    saved = hotel(owner)
    own = [saved[field] for field in ("name", "address", "phone", "email")]
    for collection in ("rooms", "places", "services"):
        own += [record["name"] for record in all_of(owner, collection)]
    own += [room["slug"] for room in all_of(owner, "rooms")]
    code = "\n".join(file.read_text() for file in (CHAT / "src").rglob("*.py")).lower()

    assert code
    assert [text for text in own if text.lower() in code] == []
