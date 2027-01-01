"""Real servers for the tests: the chat, and fakes of the model's API and of Turnstile."""

import asyncio
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Any

import uvicorn
from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse, StreamingResponse


@asynccontextmanager
async def serve(app: FastAPI) -> AsyncIterator[str]:
    """Runs a server on a free port and gives its address."""
    config = uvicorn.Config(app, port=0, log_config=None, timeout_graceful_shutdown=1)
    server = uvicorn.Server(config)
    task = asyncio.create_task(server.serve())
    while not server.started:
        assert not task.done(), "The server did not start"
        await asyncio.sleep(0.01)
    try:
        yield f"http://127.0.0.1:{server.servers[0].sockets[0].getsockname()[1]}"
    finally:
        server.should_exit = True
        await task


@dataclass
class Call:
    """The model asks for an action."""

    name: str
    input: dict[str, Any] = field(default_factory=dict)


class FakeModel:
    """Keeps each request, and answers it with the next reply.

    A reply has pieces of text, calls to actions, and events that it waits for before going on.
    When there is none left, it refuses the key.
    """

    def __init__(self) -> None:
        self.url = ""
        self.replies: list[list[str | Call | asyncio.Event]] = []
        self.requests: list[dict[str, Any]] = []
        self.headers: list[dict[str, str]] = []
        self.usage = {"input_tokens": 1, "output_tokens": 1}
        """The tokens of each reply, as Claude counts them."""
        self.app = FastAPI()
        self.app.post("/v1/messages")(self._answer)

    async def _answer(self, request: Request) -> Response:
        self.requests.append(await request.json())
        self.headers.append(dict(request.headers))
        # Otherwise the client would close it later, perhaps in the event loop of another test.
        headers = {"Connection": "close"}
        if not self.replies:
            return JSONResponse({"error": {"type": "authentication_error"}}, 401, headers)
        reply = _events(self.replies.pop(0), self.usage)
        return StreamingResponse(reply, headers=headers, media_type="text/event-stream")


class FakeTurnstile:
    """Keeps what it is asked, and answers whether it accepts the visitor."""

    def __init__(self) -> None:
        self.accepts: bool | None = True
        """When it is None, it breaks."""
        self.seconds = 0.0
        """How long it takes to answer."""
        self.requests: list[dict[str, str]] = []
        self.app = FastAPI()
        self.app.post("/")(self._answer)

    async def _answer(self, request: Request) -> Response:
        self.requests.append(await request.json())
        await asyncio.sleep(self.seconds)
        if self.accepts is None:
            return Response("Broken", 500)
        return JSONResponse({"success": self.accepts})


async def _events(
    reply: list[str | Call | asyncio.Event], usage: dict[str, int]
) -> AsyncIterator[str]:
    message = {"id": "msg_1", "type": "message", "role": "assistant", "model": "fake"}
    yield _event("message_start", message={**message, "content": [], "usage": usage})
    for index, piece in enumerate(reply):
        block: dict[str, Any]
        delta: dict[str, Any]
        match piece:
            case asyncio.Event():
                await piece.wait()
                continue
            case Call(name, input):
                block = {"type": "tool_use", "id": f"call_{index}", "name": name, "input": {}}
                delta = {"type": "input_json_delta", "partial_json": json.dumps(input)}
            case text:
                block = {"type": "text", "text": ""}
                delta = {"type": "text_delta", "text": text}
        yield _event("content_block_start", index=index, content_block=block)
        yield _event("content_block_delta", index=index, delta=delta)
        yield _event("content_block_stop", index=index)
    reason = "tool_use" if any(isinstance(piece, Call) for piece in reply) else "end_turn"
    yield _event("message_delta", delta={"stop_reason": reason}, usage=usage)
    yield _event("message_stop")


def _event(type: str, **data: Any) -> str:
    return f"event: {type}\ndata: {json.dumps({'type': type, **data})}\n\n"
