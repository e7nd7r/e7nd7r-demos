"""The calls to Payload, against a small server."""

import logging
import traceback
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread

import pytest

from chat.payload import Payload
from chat.service.ports import ActionFailed

pytestmark = pytest.mark.anyio

KEY = "a-key-that-nobody-may-see"


class SmallServer(HTTPServer):
    """Keeps the requests that it receives and gives the answer that the test chooses."""

    def __init__(self) -> None:
        super().__init__(("127.0.0.1", 0), Request)
        self.url = f"http://127.0.0.1:{self.server_port}"
        self.received: list[Request] = []
        self.status = 200
        self.answer = b'{"docs": []}'


class Request(BaseHTTPRequestHandler):
    server: SmallServer

    def do_GET(self) -> None:
        self.server.received.append(self)
        self.send_response(self.server.status)
        self.send_header("Location", "/elsewhere")
        self.end_headers()
        self.wfile.write(self.server.answer)

    def log_message(self, format: str, *args: object) -> None:
        """Nothing, so that the output has only what the chat writes."""


@pytest.fixture
def server() -> Iterator[SmallServer]:
    with SmallServer() as server:
        Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
        yield server
        server.shutdown()


@pytest.mark.parametrize(
    ("status", "answer"),
    [(302, b'{"docs": []}'), (403, b'{"docs": []}'), (200, b"<p>Hello</p>"), (200, b"{}")],
    ids=["another address", "refused", "not JSON", "without the output"],
)
async def test_fails_without_showing_the_key(
    server: SmallServer,
    status: int,
    answer: bytes,
    caplog: pytest.LogCaptureFixture,
    capfd: pytest.CaptureFixture[str],
) -> None:
    caplog.set_level(logging.DEBUG)
    server.status, server.answer = status, answer

    with pytest.raises(ActionFailed, match="could not be read") as error:
        await Payload(server.url, KEY).read("rooms", ["name"], output="docs")

    # Only one request, because another address would receive the key.
    [request] = server.received
    assert [name for name, value in request.headers.items() if KEY in value] == ["Authorization"]
    written = capfd.readouterr()
    shown = "".join(traceback.format_exception(error.value)) + written.out + written.err
    assert "/api/rooms" in caplog.text
    assert KEY not in request.path + shown + caplog.text


async def test_fails_when_nothing_listens() -> None:
    with pytest.raises(ActionFailed, match="could not be read"):
        await Payload("http://127.0.0.1:9", KEY).read("rooms", ["name"])
