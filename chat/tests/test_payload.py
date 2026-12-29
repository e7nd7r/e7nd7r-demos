"""Against the real site, with its content as the migrations leave it."""

import logging
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest
from conftest import CHAT, example_values
from pydantic import AnyHttpUrl, SecretStr

from chat.config import Environment, load_client
from chat.payload import PayloadHotel
from chat.service.ports import DocumentLibrary, HotelCatalog

pytestmark = pytest.mark.anyio


def connect() -> PayloadHotel:
    environment = Environment()  # type: ignore[call-arg]
    client = load_client(environment.client_file)
    return PayloadHotel(environment.payload_url, environment.chat_api_key, client.documents)


@pytest.fixture
def catalog() -> HotelCatalog:
    return connect()


@pytest.fixture
def library() -> DocumentLibrary:
    return connect()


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
    answer = owner.get(f"/{collection}", params={"pagination": "false", "sort": "id"})
    docs: list[dict[str, Any]] = answer.raise_for_status().json()["docs"]
    return docs


async def test_gives_all_that_a_room_has(catalog: HotelCatalog, owner: httpx.Client) -> None:
    rooms = {room.slug: room for room in await catalog.rooms()}

    [saved] = [room for room in all_of(owner, "rooms") if room["slug"] == "ocean-suite"]
    room = rooms["ocean-suite"]
    assert room.id == saved["id"]
    assert room.name == "Ocean Suite"
    assert room.type == "Suite"
    assert room.description.startswith("A suite on the top floor")
    assert room.beds == "1 king and 1 sofa bed"
    assert room.capacity == 4
    assert room.quantity == 2
    assert room.price_per_night == 240
    assert room.included_services == ["Breakfast", "Beach kit", "Airport transfer"]
    assert [(amenity.name, amenity.description) for amenity in room.amenities] == [
        ("Balcony", "Two chairs, shade in the afternoon and a view of the sea."),
        ("Air conditioning", None),
        ("Wi-Fi", None),
        ("Coffee maker", "With coffee grown in Nayarit."),
    ]


async def test_gives_every_type_of_room(catalog: HotelCatalog) -> None:
    prices = {room.slug: room.price_per_night for room in await catalog.rooms()}

    assert prices == {
        "garden-room": 120,
        "palm-room": 150,
        "ocean-suite": 240,
        "family-loft": 210,
    }


async def test_gives_all_that_a_place_has(catalog: HotelCatalog, owner: httpx.Client) -> None:
    places = {place.name: place for place in await catalog.places()}

    saved = {place["name"]: place["id"] for place in all_of(owner, "places")}
    assert {name: place.id for name, place in places.items()} == saved
    restaurant = places["Fogón Pelícano"]
    assert restaurant.description.startswith("Ceviche, grilled fish")
    assert restaurant.category == "restaurant"
    assert restaurant.travel_time == "4 min walk"
    assert restaurant.schedule == "Every day, 1:00 PM to 10:00 PM"
    assert restaurant.website == "https://fogon-pelicano.example"
    beach = places["Playa Sayulita"]
    assert (beach.category, beach.schedule, beach.website) == ("beach", None, None)


async def test_gives_a_new_price_at_once(catalog: HotelCatalog, owner: httpx.Client) -> None:
    room, *_ = await catalog.rooms()

    async def price() -> int:
        return next(r.price_per_night for r in await catalog.rooms() if r.id == room.id)

    try:
        changed = {"pricePerNight": room.price_per_night + 7}
        owner.patch(f"/rooms/{room.id}", json=changed).raise_for_status()
        assert await price() == room.price_per_night + 7
    finally:
        original = {"pricePerNight": room.price_per_night}
        owner.patch(f"/rooms/{room.id}", json=original).raise_for_status()
    assert await price() == room.price_per_night


async def test_gives_a_room_that_includes_no_service(
    catalog: HotelCatalog, owner: httpx.Client
) -> None:
    room, *_ = all_of(owner, "rooms")
    included = [service["id"] for service in room["includedServices"]]
    try:
        owner.patch(f"/rooms/{room['id']}", json={"includedServices": []}).raise_for_status()
        services = {r.id: r.included_services for r in await catalog.rooms()}
        assert services[room["id"]] == []
    finally:
        original = {"includedServices": included}
        owner.patch(f"/rooms/{room['id']}", json=original).raise_for_status()


async def test_gives_every_place_when_there_are_many(
    catalog: HotelCatalog, owner: httpx.Client
) -> None:
    # Payload gives ten at a time unless it is asked for all.
    before = all_of(owner, "places")
    copied = ("description", "category", "latitude", "longitude", "travelTime")
    place = {name: before[0][name] for name in copied}
    place["photos"] = [photo["id"] for photo in before[0]["photos"]]
    created: list[int] = []
    try:
        for number in range(11 - len(before)):
            data = {**place, "name": f"Test {number}"}
            answer = owner.post("/places", json=data).raise_for_status().json()
            created.append(answer["doc"]["id"])

        assert len(await catalog.places()) == 11
    finally:
        for id in created:
            owner.delete(f"/places/{id}").raise_for_status()


async def test_lists_the_documents_that_the_file_names(library: DocumentLibrary) -> None:
    index = await library.index()

    assert [entry.id for entry in index] == [
        "general-information",
        "policies",
        "frequent-questions",
        "services",
    ]
    for entry in index:
        assert entry.title
        assert entry.summary


@pytest.mark.parametrize(
    ("document", "texts"),
    [
        (
            "general-information",
            [
                "Hotel Brisa Caracola",
                "A small hotel with eleven rooms",
                "12 Camino de la Caracola",
                "+1 619 555 0142",
                "hello@brisa-caracola.example",
                "3:00 PM",
                "11:00 AM",
            ],
        ),
        ("policies", ["Free cancellation up to 7 days", "One dog of up to 15 kg", "Cots are free"]),
        (
            "frequent-questions",
            ["Is there parking?", "six free spaces", "Is there Wi-Fi?", "in the garden"],
        ),
        (
            "services",
            ["Breakfast", "Eggs to order", "7:30 AM to 10:30 AM", "14", "Massage", "70", "dollars"],
        ),
    ],
)
async def test_reads_each_document(
    library: DocumentLibrary, document: str, texts: list[str]
) -> None:
    text = await library.read(document)

    assert text is not None
    for expected in texts:
        assert expected in text
    # Neither the data's own marks nor the fields that are empty.
    for mark in ("None", "null", "{", "createdAt"):
        assert mark not in text


async def test_leaves_out_a_field_that_the_owner_empties(
    library: DocumentLibrary, owner: httpx.Client
) -> None:
    service = next(s for s in all_of(owner, "services") if s["schedule"])
    address = f"/services/{service['id']}"
    before = await library.read("services")
    assert before is not None
    try:
        # What the admin panel saves when the text of a field is deleted.
        owner.patch(address, json={"schedule": ""}).raise_for_status()
        after = await library.read("services")
    finally:
        owner.patch(address, json={"schedule": service["schedule"]}).raise_for_status()

    assert after == before.replace(f"Schedule: {service['schedule']}\n", "", 1)


async def test_gives_nothing_for_a_document_that_does_not_exist(library: DocumentLibrary) -> None:
    assert await library.read("users") is None


async def test_the_documents_are_those_of_the_client_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    file = tmp_path / "another-client.toml"
    file.write_text("""
        [[documents]]
        id = "outings"
        title = "Outings"
        summary = "What to do nearby."
        source = "places"
        list = "docs"

        [documents.fields]
        name = "Outing"
        travelTime = "How far"
    """)
    monkeypatch.setenv("CLIENT_FILE", str(file))
    library = connect()

    assert [entry.model_dump() for entry in await library.index()] == [
        {"id": "outings", "title": "Outings", "summary": "What to do nearby."}
    ]
    text = await library.read("outings")
    assert text is not None
    assert "Outing: Playa Sayulita\nHow far: 5 min walk" in text
    assert "beach of the town" not in text
    assert await library.read("services") is None


async def test_the_code_holds_nothing_of_this_hotel(owner: httpx.Client) -> None:
    hotel = owner.get("/globals/hotel").raise_for_status().json()
    own = [hotel[field] for field in ("name", "address", "phone", "email")]
    for collection in ("rooms", "places", "services"):
        own += [record["name"] for record in all_of(owner, collection)]
    own += [room["slug"] for room in all_of(owner, "rooms")]
    own += [entry.id for entry in await connect().index()]
    # Words that the code can use for any hotel.
    own.remove("services")
    code = "\n".join(file.read_text() for file in (CHAT / "src").rglob("*.py")).lower()

    assert [text for text in own if text.lower() in code] == []


async def test_a_wrong_key_is_an_error_and_not_an_empty_answer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("CHAT_API_KEY", "a-wrong-key")
    hotel = connect()

    for ask in (hotel.rooms, hotel.places, lambda: hotel.read("policies")):
        with pytest.raises(httpx.HTTPStatusError, match="403"):
            await ask()


async def test_the_key_is_never_logged(
    caplog: pytest.LogCaptureFixture,
    capfd: pytest.CaptureFixture[str],
    environment: dict[str, str],
) -> None:
    caplog.set_level(logging.DEBUG)
    key = SecretStr(environment["CHAT_API_KEY"])
    log = logging.getLogger("chat")
    # Nothing listens on port 9.
    unreachable = PayloadHotel(AnyHttpUrl("http://127.0.0.1:9"), key, [])
    hotel = connect()

    await hotel.rooms()
    with pytest.raises(httpx.ConnectError) as error:
        await unreachable.rooms()
    log.info("%r %r %r", Environment(), hotel, vars(hotel))  # type: ignore[call-arg]
    log.error("Payload does not answer", exc_info=error.value)

    written = capfd.readouterr()
    assert "/api/rooms" in caplog.text
    assert key.get_secret_value() not in caplog.text + written.out + written.err
