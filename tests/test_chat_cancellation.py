"""Stop of a chat composer, end to end on a real server: the source of the reply is cancelled.

The Stop button aborts the request and nothing else - there is no endpoint to stop a reply, and
paive watches no disconnect of its own. That the generator behind the reply is cancelled when the
client goes away is today's behaviour of uvicorn, which advertises ASGI spec 2.3, with Starlette's
``StreamingResponse`` (below 2.4 it listens for ``http.disconnect`` in a task group and cancels the
streaming) and haiway's ``StreamResponse`` (which closes the body where the streaming ends). This
test pins it, so an upgrade of one of them cannot silently break Stop.
"""

import asyncio
from collections.abc import AsyncIterator, Mapping, MutableMapping
from typing import Any

import pytest
import uvicorn
from haiway.starlette import ServerContext
from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Route

from paive import application, event_stream_response, ui
from paive.markup import Node

LIMIT = 5.0  # seconds any step of the test may take - the server, the connection, the reading
CANCELLED_WITHIN = 1.0  # seconds after the client went away


@pytest.mark.asyncio
async def test_a_client_going_away_cancels_the_source_of_a_chat_stream() -> None:
    seen: MutableMapping[str, Any] = {}
    reached = asyncio.Event()
    cancelled = asyncio.Event()
    finished = asyncio.Event()

    async def parked() -> AsyncIterator[Node]:
        try:
            yield ui.chat_message("Thinking", author="Reply", id="reply")
            reached.set()
            await asyncio.sleep(3_600)

        except asyncio.CancelledError:
            cancelled.set()
            raise

        finally:
            finished.set()

    async def reply(request: Request) -> Response:
        seen["asgi"] = request.scope["asgi"]
        return event_stream_response(ui.chat_stream(parked()))

    app = application(ServerContext(), routes=[Route("/reply", reply, methods=["POST"])])
    server = uvicorn.Server(
        uvicorn.Config(
            app,
            host="127.0.0.1",
            port=0,
            lifespan="on",
            log_level="warning",
            timeout_graceful_shutdown=1,
        )
    )
    serving = asyncio.create_task(server.serve())
    try:
        async with asyncio.timeout(LIMIT):
            while not server.started:
                await asyncio.sleep(0.01)

        port: int = server.servers[0].sockets[0].getsockname()[1]
        reader, writer = await asyncio.wait_for(asyncio.open_connection("127.0.0.1", port), LIMIT)
        head: Mapping[str, str] = {
            "Host": f"127.0.0.1:{port}",
            "Sec-Fetch-Site": "same-origin",
            "Content-Type": "application/x-www-form-urlencoded",
            "Content-Length": "0",
            "Accept": "text/event-stream",
        }
        writer.write(
            "".join(
                ["POST /reply HTTP/1.1\r\n", *(f"{k}: {v}\r\n" for k, v in head.items()), "\r\n"]
            ).encode()
        )
        await writer.drain()
        status: bytes = await asyncio.wait_for(reader.readline(), LIMIT)
        # the first message: the item, sent as it is
        received: bytes = await asyncio.wait_for(reader.readuntil(b"</article>"), LIMIT)
        await asyncio.wait_for(reached.wait(), LIMIT)

        writer.close()
        await asyncio.wait_for(writer.wait_closed(), LIMIT)
        await asyncio.wait_for(finished.wait(), CANCELLED_WITHIN)

    finally:
        server.should_exit = True
        await asyncio.wait_for(serving, LIMIT)

    assert status.startswith(b"HTTP/1.1 200")
    assert b'data: <article id="reply"' in received
    # the spec version this behaviour rests on: with 2.4 Starlette no longer cancels the stream,
    # a gone client is told by a failing send only - which a parked source never makes
    assert seen["asgi"]["spec_version"] == "2.3"
    assert cancelled.is_set()
