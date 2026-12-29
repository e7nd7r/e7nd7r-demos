"""The hotel's actions against the real site, with its content as the migrations leave it."""

import json
import logging
import os
import traceback
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest
from conftest import CHAT, example_values

from chat.builder import build_actions
from chat.config import load_configuration
from chat.service.ports import Action, ActionFailed

pytestmark = pytest.mark.anyio

NAMES = [
    "general_information",
    "policies",
    "frequent_questions",
    "services",
    "list_rooms",
    "list_places",
]


def hotel_actions() -> dict[str, Action]:
    configuration = load_configuration(Path("agents/hotel-demo.toml"))
    return {action.name: action for action in build_actions(configuration, os.environ)}


async def run(name: str) -> Any:
    return await hotel_actions()[name].run({})


@pytest.fixture
def owner(environment: dict[str, str]) -> Iterator[httpx.Client]:
    """The owner, signed in to the site's API."""
    site = example_values(CHAT.parent / "site")
    credentials = {"email": site["ADMIN_EMAIL"], "password": site["ADMIN_PASSWORD"]}
    with httpx.Client(base_url=f"{environment['PAYLOAD_URL']}/api") as client:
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


def test_the_hotel_has_six_actions_that_take_no_input() -> None:
    actions = hotel_actions()

    assert sorted(actions) == sorted(NAMES)
    for action in actions.values():
        assert action.input.model_json_schema()["properties"] == {}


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
    list_rooms = hotel_actions()["list_rooms"]

    async def price() -> int:
        output: Any = await list_rooms.run({})
        [found] = [r["pricePerNight"] for r in output if r["id"] == room["id"]]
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


@pytest.mark.parametrize(
    ("name", "collection", "copied"),
    [
        ("services", "services", ["description", "price"]),
        (
            "list_rooms",
            "rooms",
            ["type", "description", "pricePerNight", "capacity", "beds", "quantity"],
        ),
        (
            "list_places",
            "places",
            ["description", "category", "latitude", "longitude", "travelTime"],
        ),
    ],
)
async def test_gives_every_record_when_there_are_many(
    owner: httpx.Client, name: str, collection: str, copied: list[str]
) -> None:
    # Payload gives ten at a time unless it is asked for all.
    before = all_of(owner, collection)
    record = {field: before[0][field] for field in copied}
    record["photos"] = [photo["id"] for photo in before[0]["photos"] or []]
    if collection == "rooms":
        record["amenities"] = [{"name": "Wi-Fi"}]
    created: list[int] = []
    try:
        for number in range(11 - len(before)):
            data = {**record, "name": f"Test {number}"}
            if collection == "rooms":
                data["slug"] = f"test-{number}"
            answer = owner.post(f"/{collection}", json=data).raise_for_status().json()
            created.append(answer["doc"]["id"])

        assert len(await run(name)) == 11
    finally:
        for id in created:
            owner.delete(f"/{collection}/{id}").raise_for_status()


@pytest.mark.parametrize("name", NAMES)
async def test_fails_with_a_wrong_key(monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    monkeypatch.setenv("CHAT_API_KEY", "a-wrong-key")

    with pytest.raises(ActionFailed, match="403") as error:
        await run(name)

    assert "a-wrong-key" not in "".join(traceback.format_exception(error.value))


async def test_the_key_is_never_shown(
    caplog: pytest.LogCaptureFixture,
    capfd: pytest.CaptureFixture[str],
    environment: dict[str, str],
) -> None:
    caplog.set_level(logging.DEBUG)

    outputs = json.dumps([await run(name) for name in NAMES])

    written = capfd.readouterr()
    # The addresses are logged, so a key in one of them would be too.
    assert "/api/rooms" in caplog.text
    assert environment["CHAT_API_KEY"] not in outputs + caplog.text + written.out + written.err


async def test_the_code_holds_nothing_of_this_hotel(owner: httpx.Client) -> None:
    saved = hotel(owner)
    own = [saved[field] for field in ("name", "address", "phone", "email")]
    for collection in ("rooms", "places", "services"):
        own += [record["name"] for record in all_of(owner, collection)]
    own += [room["slug"] for room in all_of(owner, "rooms")]
    # Each as it would be written in the code, and not as a part of another word.
    own += [f'"{name}"' for name in NAMES]
    code = "\n".join(file.read_text() for file in (CHAT / "src").rglob("*.py")).lower()

    assert code
    assert [text for text in own if text.lower() in code] == []
