import asyncio
from collections.abc import Mapping, MutableSequence
from typing import Any
from urllib.parse import unquote

from starlette.types import ASGIApp, Message, Scope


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
