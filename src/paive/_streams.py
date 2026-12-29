import re
from collections.abc import AsyncGenerator, AsyncIterable
from typing import Annotated, Any, Final

from haiway import State, Verifier, ctx
from haiway.starlette import StreamResponse

from paive._events import STREAM_END
from paive.markup import MarkupError, Node
from paive.markup._htmx import (
    EVENT_STREAM_RESPONSE,
    FRAGMENT_DEFAULTS,
    NOSNIFF,
    RESPONSE_KIND,
    record_response,
)
from paive.markup._htmx_values import check_event
from paive.markup._nodes import render_with_sources

__all__ = (
    "STREAM_END",
    "ServerEvent",
    "event_stream_response",
)

_STREAM_RENDER_FAILED: Final = "paive.event_stream.render_failed"
# never cached nor sniffed, and under the policy of a fragment - nothing runs when it is opened on
# its own; no proxy buffers it
_STREAM_HEADERS: Final = {
    **FRAGMENT_DEFAULTS,
    **NOSNIFF,
    "X-Accel-Buffering": "no",
}


def _verified_event_name(value: str) -> str:
    # a name is written on a line of its own: the pattern of an event name holds no CR, LF or NUL
    return check_event(value, what="Server event name")


def _verified_event_data(value: str) -> str:
    if "\x00" in value:
        raise MarkupError("Server event data contains NUL")

    try:
        value.encode("utf-8")

    except UnicodeEncodeError as exc:
        raise MarkupError("Server event data is not valid unicode") from exc

    return value


class ServerEvent(State):
    """A named event of a stream: fired on the connected element (``htmx.trigger``), never swapped.

    Parameters
    ----------
    name : str
        Name of the event, checked as any event name when made - never CR, LF or NUL. The page
        listens to it, or ``hx_sse_close`` names it to close the stream.
    data : str
        Text carried by the event, available to listeners as ``event.detail.data``. May hold
        newlines, which are written as several ``data:`` lines. No NUL.
    """

    name: Annotated[str, Verifier(_verified_event_name)]
    data: Annotated[str, Verifier(_verified_event_data)] = ""


_LINE_BREAK: Final = re.compile(r"\r\n|\r|\n")


def _frame(message: Node | ServerEvent, /) -> bytes:
    # one message: the optional event name, a data line per line of the text, a blank line. A
    # message is written whole or - when it does not render - not at all
    if isinstance(message, ServerEvent):
        head: str = f"event: {message.name}\n"
        text: str = message.data

    else:
        head = ""
        text, sources = render_with_sources(message)
        # the page's policy allows the inline code it held when it was served - never what a
        # message brings, which would be sent and silently blocked
        if sources.scripts or sources.styles:
            raise MarkupError("A stream message cannot carry inline scripts or styles")

    lines: str = "".join(f"data: {line}\n" for line in _LINE_BREAK.split(text))
    return f"{head}{lines}\n".encode()


async def close_source(source: AsyncIterable[Any], /) -> None:
    """Close the iterable a response was given, when it can be closed (an async generator is).

    A response which stops reading before the source is done - the client went away, a message
    did not render - owns what it was given: a generator holding a connection or a scope is closed
    here, not left to the garbage collector.
    """
    closer = getattr(source, "aclose", None)
    if closer is not None:
        await closer()


async def _stream(messages: AsyncIterable[Node | ServerEvent], /) -> AsyncGenerator[bytes]:
    try:
        # a comment, which a reader of the stream skips: a request sent by an XMLHttpRequest (a form
        # with files, client/transport.js) knows its answer only by the first byte of the body, so
        # the stream is open at once and not with its first message
        yield b":\n\n"
        async for message in messages:
            try:
                frame: bytes = _frame(message)

            except MarkupError as exc:
                # the response is under way: nothing can be answered any more, only the stream
                # ended. The cause is recorded by its class - never its message, which may quote
                # the content
                ctx.record_error(
                    event=_STREAM_RENDER_FAILED,
                    attributes={
                        RESPONSE_KIND: EVENT_STREAM_RESPONSE,
                        "paive.error.type": type(exc).__name__,
                    },
                )
                break

            yield frame

        # reached when the source ends or a message failed to render - an error of the source or a
        # cancellation leaves the loop by raising, so the client reconnects, as a live feed should
        yield _frame(ServerEvent(name=STREAM_END))

    finally:
        await close_source(messages)


def event_stream_response(messages: AsyncIterable[Node | ServerEvent], /) -> StreamResponse:
    """Answer with a stream of server-sent events, which the page receives through htmx.

    Each ``Node`` is rendered on its own - fully escaped and within the limits of ``render`` - and
    sent as an unnamed message: the extension swaps it into the target of the connected element,
    by its ``hx-swap``. A ``ServerEvent`` is a named message: it is fired on the element as an
    event and swaps nothing. Messages are sent as they are produced, after an empty comment
    (``:``) which opens the stream before the first of them. Beside it only ``event:`` and
    ``data:`` are written; ``id:`` and ``retry:`` are not supported.

    The page connects with ``htmx.div(hx_sse_connect="updates", hx_swap="beforeend")`` - a URL
    relative to the page, as any other. The connection opens on ``load`` unless ``hx_trigger``
    says otherwise; on a page guarded by the library use ``hx_trigger=ON_READY`` from
    ``paive.pages``. ``hx_sse_close`` names an event which closes the stream when it arrives. The
    extension reconnects on its own whenever the stream ends, so the endpoint may be asked again at
    any time.

    A stream which is finite ends with the named event ``STREAM_END`` (``"pv:end"``), written when
    ``messages`` ends and when a message does not render. A page whose stream is finite puts
    ``hx_sse_close=STREAM_END`` on the connected element; without it the extension reconnects
    and replays the stream. If ``messages`` raises, or the response is cancelled (the server
    shuts down, the client is gone), nothing more is written and the client reconnects - right for
    a live feed.

    A message which does not render ends the stream - the error is recorded, nothing of that
    message is written, as the status has been sent already, and ``STREAM_END`` follows. Errors
    of ``messages`` itself are not caught. The line breaks of ``ServerEvent.data`` (``\\r\\n``,
    ``\\r`` or ``\\n``) reach listeners as ``\\n``.

    Parameters
    ----------
    messages : AsyncIterable[Node | ServerEvent]
        What to send, in order. The stream ends when it does.

    Returns
    -------
    StreamResponse
        Never cached nor buffered by a proxy, under the policy of a fragment. It is the response
        of haiway, which keeps the scope of the request for the whole stream and records a failure
        of ``messages`` - an ``OSError`` of its own included - instead of taking it for a client
        which went away.
    """
    record_response(EVENT_STREAM_RESPONSE)
    return StreamResponse(
        _stream(messages),
        media_type="text/event-stream; charset=utf-8",
        headers=_STREAM_HEADERS,
    )
