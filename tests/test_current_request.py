import asyncio
from collections.abc import MutableSequence, Sequence
from contextlib import aclosing

import pytest
from haiway import ctx
from haiway.starlette import ServerContext
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import PlainTextResponse, Response
from starlette.routing import Route, WebSocketRoute
from starlette.types import Message, Scope
from starlette.websockets import WebSocket

from paive import application, current_request, page, read_form
from paive.markup import MarkupError
from tests._asgi import Serve, call

FORM = b"name=Ada&role=admin"
CHUNKS: Sequence[bytes] = (b"first,", b"second,", b"third")
# a read which would wait for a body the server does not send again fails the test, not the run
PATIENCE = 5.0


async def exchange(app: Starlette, path: str, chunks: Sequence[bytes]) -> tuple[int, bytes]:
    """POST ``chunks`` to ``app``, each as one message of the body; the status and the body sent.

    Once the body is sent, ``receive`` waits for the response to end, as a server waits for the
    client to leave: a second read of the body hangs, as it would with a server.
    """
    incoming: MutableSequence[Message] = [
        {"type": "http.request", "body": chunk, "more_body": index < len(chunks) - 1}
        for index, chunk in enumerate(chunks)
    ]
    sent: MutableSequence[Message] = []
    done = asyncio.Event()

    async def receive() -> Message:
        if incoming:
            return incoming.pop(0)

        await done.wait()
        return {"type": "http.disconnect"}

    async def send(message: Message) -> None:
        sent.append(message)
        if message["type"] == "http.response.body" and not message.get("more_body", False):
            done.set()

    scope: Scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.4"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": path,
        "raw_path": path.encode(),
        "query_string": b"",
        "root_path": "",
        "headers": [],
        "server": ("test", 80),
    }
    async with app.router.lifespan_context(app):
        await app(scope, receive, send)

    start = next(message for message in sent if message["type"] == "http.response.start")
    body = b"".join(m.get("body", b"") for m in sent if m["type"] == "http.response.body")
    return start["status"], body


def app_of(*routes: Route) -> Starlette:
    return application(ServerContext(), routes=routes, debug=False)


@pytest.mark.asyncio
async def test_a_handler_reads_a_form_through_the_current_request(serve: Serve) -> None:
    async def save(request: Request) -> Response:
        form = await read_form(current_request(), limit=1_024)
        assert form is not None
        return PlainTextResponse(f"{form['name']} {form['role']}")

    app = await serve([Route("/save", save, methods=["POST"])])
    status, _, body = await call(
        app,
        "POST",
        "/save",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        body=FORM,
    )
    assert (status, body) == (200, b"Ada admin")


@pytest.mark.asyncio
async def test_the_current_request_is_one_request_which_keeps_its_body() -> None:
    async def save(request: Request) -> Response:
        first = current_request()
        assert current_request() is first
        assert request is not first
        assert first.scope is request.scope
        async with asyncio.timeout(PATIENCE):
            once = await current_request().body()
            again = await current_request().body()

        assert once == again
        return PlainTextResponse(once)

    status, body = await exchange(app_of(Route("/", save, methods=["POST"])), "/", CHUNKS)
    assert (status, body) == (200, b"".join(CHUNKS))


@pytest.mark.asyncio
async def test_the_handler_gets_the_whole_body_read_through_the_current_request_first() -> None:
    async def save(request: Request) -> Response:
        async with asyncio.timeout(PATIENCE):
            read = await current_request().body()
            own = await request.body()

        return PlainTextResponse(b"|".join((read, own)))

    status, body = await exchange(app_of(Route("/", save, methods=["POST"])), "/", CHUNKS)
    whole = b"".join(CHUNKS)
    assert (status, body) == (200, whole + b"|" + whole)


@pytest.mark.asyncio
async def test_the_handler_gets_the_rest_of_a_body_partly_read_by_the_current_request() -> None:
    async def save(request: Request) -> Response:
        async with asyncio.timeout(PATIENCE):
            async with aclosing(current_request().stream()) as stream:
                first = await anext(stream)

            own = await request.body()

        return PlainTextResponse(b"|".join((first, own)))

    status, body = await exchange(app_of(Route("/", save, methods=["POST"])), "/", CHUNKS)
    assert (status, body) == (200, CHUNKS[0] + b"|" + b"".join(CHUNKS))


@pytest.mark.asyncio
@pytest.mark.parametrize("read", ["whole", "partly"])
async def test_a_body_read_by_the_handler_is_refused_to_the_current_request_at_once(
    read: str,
) -> None:
    async def save(request: Request) -> Response:
        async with asyncio.timeout(PATIENCE):
            if read == "whole":
                await request.body()

            else:
                async with aclosing(request.stream()) as stream:
                    await anext(stream)

            try:
                await current_request().body()

            except RuntimeError as exc:
                return PlainTextResponse(str(exc))

        return PlainTextResponse("read twice")

    status, body = await exchange(app_of(Route("/", save, methods=["POST"])), "/", CHUNKS)
    assert status == 200
    assert body.startswith(b"The body of the request was read below the routing middleware")


def test_the_current_request_is_refused_outside_a_request() -> None:
    for read in (current_request, lambda: page("T")):
        with pytest.raises(MarkupError, match="No request is being served"):
            read()


@pytest.mark.asyncio
async def test_the_current_request_names_the_missing_routing_middleware(serve: Serve) -> None:
    async with ctx.scope("test"):
        for read in (current_request, lambda: page("T")):
            with pytest.raises(MarkupError, match=r"no routing middleware.*routing\(\)"):
                read()

    async def home(request: Request) -> Response:
        try:
            return page("T")

        except MarkupError as exc:
            return PlainTextResponse(str(exc))

    app = await serve([Route("/", home)], middleware=False)
    _, _, body = await call(app, "GET", "/")
    assert b"the application has no routing middleware" in body


@pytest.mark.asyncio
async def test_the_current_request_is_refused_in_a_websocket() -> None:
    async def socket(connection: WebSocket) -> None:
        await connection.accept()
        try:
            current_request()

        except MarkupError as exc:
            await connection.send_text(str(exc))

        await connection.close()

    app = application(ServerContext(), routes=[WebSocketRoute("/ws", socket)])
    sent: MutableSequence[Message] = []
    incoming: MutableSequence[Message] = [{"type": "websocket.connect"}]

    async def receive() -> Message:
        return incoming.pop(0) if incoming else {"type": "websocket.disconnect", "code": 1000}

    async def send(message: Message) -> None:
        sent.append(message)

    scope: Scope = {
        "type": "websocket",
        "asgi": {"version": "3.0"},
        "scheme": "ws",
        "path": "/ws",
        "raw_path": b"/ws",
        "query_string": b"",
        "root_path": "",
        "headers": [],
        "subprotocols": [],
        "server": ("test", 80),
    }
    async with app.router.lifespan_context(app):
        await app(scope, receive, send)

    assert [message.get("text") for message in sent if message["type"] == "websocket.send"] == [
        "A websocket is being served, not a request"
    ]
