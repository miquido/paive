import asyncio
from collections.abc import Iterator, Mapping, MutableSequence, Sequence
from contextlib import contextmanager
from typing import Any, Protocol
from urllib.parse import unquote

from haiway import ctx
from starlette.applications import Starlette
from starlette.requests import Request, empty_receive
from starlette.routing import BaseRoute
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from paive._routing import _Routing, root_of  # pyright: ignore[reportPrivateUsage]


async def call(
    app: ASGIApp,
    method: str,
    target: str,
    /,
    *,
    headers: Mapping[str, str] | None = None,
    body: bytes = b"",
    root_path: str = "",
    encoded: bool = False,
) -> tuple[int, Mapping[str, str], bytes]:
    """Send one request to an ASGI application, return its status, headers and whole body.

    The ``target`` is taken as the path is written (``encoded``) - a server hands the application
    the decoded path, and the encoded one as ``raw_path`` - or as it is.
    """
    path, _, query = target.partition("?")
    scope: Scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.4"},
        "http_version": "1.1",
        "method": method,
        "scheme": "http",
        "path": unquote(path) if encoded else path,
        "raw_path": path.encode(),
        "query_string": query.encode(),
        "root_path": root_path,
        "headers": [(k.lower().encode(), v.encode()) for k, v in (headers or {}).items()],
        "server": ("test", 80),
    }
    sent: MutableSequence[Mapping[str, Any]] = []
    requests: MutableSequence[Message] = [
        {"type": "http.request", "body": body, "more_body": False}
    ]
    gone = asyncio.Event()

    async def receive() -> Message:
        if requests:
            return requests.pop()

        # ASGI 2.4: a streamed response learns about a gone client from a failing send, so
        # nothing is listening here; never answer, or the stream would be cut short
        await gone.wait()
        return {"type": "http.disconnect"}

    async def send(message: Message) -> None:
        sent.append(message)

    await app(scope, receive, send)
    start = next(message for message in sent if message["type"] == "http.response.start")
    response_headers = {name.decode(): value.decode() for name, value in start["headers"]}
    content = b"".join(m.get("body", b"") for m in sent if m["type"] == "http.response.body")
    return start["status"], response_headers, content


def surviving(app: ASGIApp, failure: type[Exception], /) -> ASGIApp:
    """The application which swallows ``failure``, raised again once the answer to it was sent.

    The server error handling of Starlette sends its answer and then raises the failure again, for
    the server to report it; ``call`` would never return the answer.
    """

    async def wrapped(scope: Scope, receive: Receive, send: Send) -> None:
        try:
            await app(scope, receive, send)

        except failure:
            pass

    return wrapped


async def ask(
    app: Starlette,
    method: str,
    target: str,
    /,
    *,
    failure: type[Exception] | None = None,
    headers: Mapping[str, str] | None = None,
    body: bytes = b"",
    root_path: str = "",
) -> tuple[int, Mapping[str, str], bytes]:
    """``call`` an application within its lifespan, which prepares the context of its requests.

    A ``failure`` the application answers and then raises again is swallowed, see ``surviving``.
    """
    async with app.router.lifespan_context(app):
        return await call(
            app if failure is None else surviving(app, failure),
            method,
            target,
            headers=headers,
            body=body,
            root_path=root_path,
        )


def request_of(
    *,
    method: str = "GET",
    path: str = "/",
    query: bytes = b"",
    headers: Mapping[str, str] | None = None,
    scope: Mapping[str, object] | None = None,
    receive: Receive | None = None,
) -> Request:
    """A request which was never sent anywhere, ``scope`` overriding or adding to its scope."""
    return Request(
        {
            "type": "http",
            "method": method,
            "path": path,
            "query_string": query,
            "headers": [(k.lower().encode(), v.encode()) for k, v in (headers or {}).items()],
            **(scope or {}),
        },
        empty_receive if receive is None else receive,
    )


@contextmanager
def served(*, root_path: str = "") -> Iterator[None]:
    """Within it a request is served through the routing middleware, as within a handler.

    For what reads the request being served (``page``), called outside an application.
    """
    request = request_of(scope={"root_path": root_path})
    with ctx.updating(_Routing(provider=None, root=root_of(request.scope), connection=request)):
        yield


class Serve(Protocol):
    """The ``serve`` fixture: an application of haiway with its lifespan running during the test."""

    async def __call__(
        self, routes: Sequence[BaseRoute], *, middleware: bool = True
    ) -> Starlette: ...
