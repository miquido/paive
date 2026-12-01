import re
from collections.abc import (
    AsyncGenerator,
    AsyncIterable,
    Mapping,
    MutableMapping,
    MutableSequence,
    Sequence,
)
from email.message import Message
from email.parser import BytesHeaderParser, HeaderParser
from email.utils import decode_rfc2231
from functools import cache, lru_cache
from gzip import compress
from hashlib import sha256
from http import HTTPStatus
from importlib.resources import files
from json import loads
from typing import Annotated, Any, Final, Literal, NoReturn
from urllib.parse import parse_qsl, unquote_to_bytes

from haiway import ContextMissing, State, Verifier, ctx
from haiway.starlette import StreamResponse
from starlette.exceptions import HTTPException
from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import BaseRoute, Route

from paive import components
from paive.branding import Branding, Token, asset_text
from paive.markup import (
    Document,
    InlineSources,
    MarkupError,
    Node,
    Styles,
    check_url,
    document_response,
    html_response,
)
from paive.markup._htmx import (
    _FRAGMENT_DEFAULTS,  # pyright: ignore[reportPrivateUsage]
    EVENT_STREAM_RESPONSE,
    RESPONSE_KIND,
    record_response,
)
from paive.markup._htmx_values import check_event
from paive.markup._nodes import render_with_sources
from paive.markup._values import check_unicode_range

__all__ = (
    "CSS",
    "JS",
    "MAIN_CSS",
    "MAIN_JS",
    "STREAM_END",
    "MultipartForm",
    "ServerEvent",
    "UploadedFile",
    "event_stream_response",
    "fragment_response",
    "main_css_src",
    "main_js_src",
    "mount_base",
    "mount_base_of",
    "no_store",
    "page_policy",
    "page_response",
    "read_body",
    "read_form",
    "read_form_values",
    "read_multipart",
    "shared_routes",
    "static_route",
    "static_version",
)

CSS: Final = "text/css; charset=utf-8"
JS: Final = "text/javascript; charset=utf-8"
# addresses of the two shared assets, below the mount base of the router serving them
MAIN_CSS: Final = "assets/paive.css"
MAIN_JS: Final = "assets/paive.js"
# the bundled fonts, below the stylesheet - its @font-face rules point at them relative to it
_FONTS: Final = "assets/fonts"
_WOFF2: Final = "font/woff2"
_NOSNIFF: Final = {"X-Content-Type-Options": "nosniff"}
# the event which ends a finite event stream: ``hx_sse_close`` of the connected element names it
STREAM_END: Final = "pv:end"

# telemetry, recorded into the scope of the request - haiway's middleware already records the
# route, the status and the duration of each, so only what it can not see is added here. Every
# value is bounded: never a path, a query, a header or anything of the user
type _AssetKind = Literal["stylesheet", "script", "font", "static"]
type _AssetVersion = Literal["current", "stale", "none"]
# the reasons which concern the size of a body carry the limit which was set, the others do not
type _SizeRejection = Literal["too_large", "invalid_length"]
type _FormRejection = Literal["not_multipart", "not_urlencoded", "malformed"]
_ASSET_REQUESTS: Final = "paive.asset.requests"
_ASSET_UNIT: Final = "{request}"
_BODY_REJECTED: Final = "paive.body.rejected"
_STREAM_RENDER_FAILED: Final = "paive.event_stream.render_failed"


def _rejected_size(reason: _SizeRejection, /, *, limit: int) -> None:
    ctx.record_warning(
        event=_BODY_REJECTED,
        attributes={"paive.body.reason": reason, "paive.body.limit": limit},
    )


def _rejected_form(reason: _FormRejection, /) -> None:
    ctx.record_warning(event=_BODY_REJECTED, attributes={"paive.body.reason": reason})


def no_store(response: Response) -> Response:
    """Mark a response as uncacheable and not sniffable, for anything which may carry secrets."""
    response.headers["Cache-Control"] = "no-store"
    response.headers.update(_NOSNIFF)
    return response


def _policy(sources: InlineSources, /) -> str:
    scripts: str = " ".join(("'self'", *sources.scripts))
    styles: str = " ".join(("'self'", *sources.styles))
    return (
        f"default-src 'none'; script-src {scripts}; style-src {styles}; "
        "img-src 'self' https: data:; font-src 'self'; connect-src 'self'; form-action 'self'; "
        "base-uri 'none'; frame-ancestors 'none'"
    )


def page_policy(page: Document, /) -> str:
    """The content security policy of a page: inline code only by the hash of what it holds.

    The sources come from the document itself, so nothing is listed by hand and nothing which is
    not in the page is allowed. The main script and stylesheet are linked, hence ``'self'``.
    """
    return _policy(page.inline_sources())


def page_response(page: Document, /, *, status_code: int = 200) -> Response:
    """Answer with a whole page, under the content security policy of the library.

    The page is rendered completely first, so a failure is an error and never a half page.
    """
    response: Response = document_response(
        page,
        policy=_policy,
        status_code=status_code,
        headers={"Referrer-Policy": "no-referrer"},
    )
    return no_store(response)


def fragment_response(fragment: Node, /, *, status_code: int = 200) -> Response:
    """Answer with a fragment for htmx to place in a page. Never cached - it may carry secrets."""
    return html_response(fragment, status_code=status_code)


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


async def _stream(messages: AsyncIterable[Node | ServerEvent], /) -> AsyncGenerator[bytes]:
    async for message in messages:
        try:
            frame: bytes = _frame(message)

        except MarkupError as exc:
            # the response is under way: nothing can be answered any more, only the stream ended.
            # The cause is recorded by its class - never its message, which may quote the content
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


def event_stream_response(messages: AsyncIterable[Node | ServerEvent], /) -> StreamResponse:
    """Answer with a stream of server-sent events, which the page receives through htmx.

    Each ``Node`` is rendered on its own - fully escaped and within the limits of ``render`` - and
    sent as an unnamed message: the extension swaps it into the target of the connected element,
    by its ``hx-swap``. A ``ServerEvent`` is a named message: it is fired on the element as an
    event and swaps nothing. Messages are sent as they are produced. Only ``event:`` and ``data:``
    are written; ``id:`` and ``retry:`` are not supported.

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
        headers={
            **_FRAGMENT_DEFAULTS,
            **_NOSNIFF,
            "X-Accel-Buffering": "no",
        },
    )


def mount_base_of(scope: Mapping[str, Any], /) -> str:
    """Path prefix an application is mounted at, with a trailing slash - ``/app/auth/``."""
    return str(scope.get("root_path", "")).rstrip("/") + "/"


def mount_base(request: Request) -> str:
    """Path prefix a router is mounted at, with a trailing slash - ``/app/auth/``."""
    return mount_base_of(request.scope)


async def read_body(request: Request, *, limit: int) -> bytes | None:
    """Read the body of a request, at most ``limit`` bytes - ``None`` when it is larger.

    A declared ``Content-Length`` above the limit - or one which is not a non-negative number - is
    refused without reading anything. Otherwise the body is streamed and reading stops as soon as
    more than ``limit`` bytes arrived, so no more than the limit and one chunk is ever held in
    memory. The caller answers ``413`` or its own refusal for ``None``.
    """
    if (declared := request.headers.get("content-length")) is not None:
        try:
            size: int = int(declared)

        except ValueError:
            _rejected_size("invalid_length", limit=limit)
            return None

        if size < 0:
            _rejected_size("invalid_length", limit=limit)
            return None

        if size > limit:
            _rejected_size("too_large", limit=limit)
            return None

    collected: bytearray = bytearray()
    async for chunk in request.stream():
        collected.extend(chunk)
        if len(collected) > limit:
            _rejected_size("too_large", limit=limit)
            return None

    return bytes(collected)


# a form of more fields than any page sends is hostile - the body limit bounds the bytes, this the
# work of the parser: the most fields of an urlencoded form and the most parts of a multipart one
_MAX_FIELDS: Final = 1000


def _malformed(reason: str, /) -> HTTPException:
    return HTTPException(status_code=HTTPStatus.BAD_REQUEST, detail=f"Malformed form: {reason}")


_URLENCODED: Final = "application/x-www-form-urlencoded"


def _refuse_not_urlencoded() -> NoReturn:
    _rejected_form("not_urlencoded")
    raise _malformed("not urlencoded")


async def _urlencoded_body(request: Request, /, *, limit: int) -> bytes | None:
    # a body of another type (a multipart form) would be read as urlencoded junk, silently. No type
    # is accepted for an empty body only: a form with no fields
    media_type: str = request.headers.get("content-type", "").partition(";")[0].strip().lower()
    if media_type not in {"", _URLENCODED}:
        _refuse_not_urlencoded()

    body: bytes | None = await read_body(request, limit=limit)
    if body and not media_type:
        _refuse_not_urlencoded()

    return body


def _pairs_of(body: bytes, /, *, keep_blank_values: bool) -> Sequence[tuple[str, str]]:
    try:
        return parse_qsl(
            body.decode(errors="replace"),
            keep_blank_values=keep_blank_values,
            max_num_fields=_MAX_FIELDS,
        )

    except ValueError:
        _rejected_form("malformed")
        raise _malformed("too many fields") from None


async def read_form(
    request: Request,
    *,
    limit: int,
    keep_blank_values: bool = False,
) -> Mapping[str, str] | None:
    """Read an urlencoded form of at most ``limit`` bytes - ``None`` when it is larger.

    Reads like ``read_body``. Invalid UTF-8 is replaced, the last value wins when a key repeats,
    and fields with no value are dropped unless ``keep_blank_values`` is set. Use
    ``read_form_values`` where a key repeats (a ``checkbox_group`` sends one value for each choice)
    and ``read_multipart`` for a form of files.

    Raises
    ------
    HTTPException
        With status 400 when the body is of another content type than
        ``application/x-www-form-urlencoded`` (parameters such as ``charset`` are ignored; no
        content type is accepted for an empty body) or the form holds more than 1000 fields.
        Starlette answers it as a ``400`` with the reason.
    """
    body: bytes | None = await _urlencoded_body(request, limit=limit)
    if body is None:
        return None

    return dict(_pairs_of(body, keep_blank_values=keep_blank_values))


async def read_form_values(
    request: Request,
    *,
    limit: int,
    keep_blank_values: bool = False,
) -> Mapping[str, Sequence[str]] | None:
    """Read an urlencoded form of at most ``limit`` bytes, every value of every key.

    As ``read_form`` - ``None`` when it is larger, invalid UTF-8 replaced, blank values dropped
    unless ``keep_blank_values``, ``HTTPException`` with status 400 for another content type or more
    than 1000 fields - but a key which repeats keeps all of its values, in the order they were
    sent: ``{"tags": ("a", "b")}``.
    """
    body: bytes | None = await _urlencoded_body(request, limit=limit)
    if body is None:
        return None

    return _grouped(_pairs_of(body, keep_blank_values=keep_blank_values))


def _grouped(pairs: Sequence[tuple[str, str]], /) -> Mapping[str, Sequence[str]]:
    # collected in lists and frozen once: extending a tuple per value is quadratic
    collected: MutableMapping[str, MutableSequence[str]] = {}
    for key, value in pairs:
        collected.setdefault(key, []).append(value)

    return {key: tuple(values) for key, values in collected.items()}


class UploadedFile(State):
    """A file of a multipart form.

    Parameters
    ----------
    name : str
        The name of the field which sent it.
    filename : str
        The name the browser gives it - what the user's computer calls it, never to be trusted as
        a path.
    content_type : str
        What the browser says the file is - a claim, to be checked by the server.
    data : bytes
        The content.
    """

    name: str
    filename: str
    content_type: str
    data: bytes


class MultipartForm(State):
    """The parts of a ``multipart/form-data`` body, by the name of the field.

    Parameters
    ----------
    fields : Mapping[str, Sequence[str]]
        The values of the fields which are no files, every one of a repeated name in order.
    files : Mapping[str, Sequence[UploadedFile]]
        The files, every one of a repeated name (``multiple``) in order. A file input with no file
        chosen sends an empty part, which is left out - so it has no entry here.
    """

    fields: Mapping[str, Sequence[str]]
    files: Mapping[str, Sequence[UploadedFile]]


_TRANSFER_ENCODINGS: Final = frozenset({"7bit", "8bit", "binary"})
# what the header block of one part may take - browsers send two or three short lines
_MAX_PART_HEADERS: Final = 8 * 1024
# and all the parts of a body together
_MAX_HEADERS: Final = 64 * 1024
_MAX_BOUNDARY: Final = 70  # RFC 2046
_CRLF: Final = b"\r\n"
# what the standard library raises for a header it cannot read
_UNREADABLE: Final = (IndexError, ValueError, LookupError, RecursionError)
_SPACE: Final = 0x20
_DELETE: Final = 0x7F


def _boundary_of(content_type: str, /) -> bytes:
    # read from the headers alone, with no body to parse - the policy of the standard library which
    # does not parse the parameters further than it is asked to
    head: Message = BytesHeaderParser().parsebytes(
        b"Content-Type: " + content_type.encode("latin-1") + b"\r\n\r\n"
    )
    boundary: str | None = head.get_boundary()
    if (
        head.get_content_maintype() != "multipart"
        or head.get_content_subtype() != "form-data"
        or not boundary
        or len(boundary) > _MAX_BOUNDARY
    ):
        raise _malformed("not multipart/form-data with a boundary")

    return boundary.encode("ascii")


# a parameter list split at the semicolons outside quotes. A quoted string ends at the next quote:
# browsers write names raw, a backslash is a character like any other. A quote which is never
# closed holds the rest
_TOKEN: Final = re.compile(r'(?:"[^"]*(?:"|\Z)|[^;"])+')
_PADDING: Final = re.compile(rb"[ \t]*")
# a line end of a header block is CRLF - a lone CR or LF is read differently by different parsers
_BARE_BREAK: Final = re.compile(rb"(?<!\r)\n|\r(?!\n)")


def _parameters_of(value: str, /) -> tuple[str, Mapping[str, str]]:
    # the value of a header: the main value, then the parameters by their lowercase name. Browsers
    # write ``"`` in a name as ``%22`` and nothing else - that is read back, no other escape is
    tokens: Sequence[str] = [token.strip() for token in _TOKEN.findall(value)]
    parameters: MutableMapping[str, str] = {}
    for token in tokens[1:]:
        name, _, text = token.partition("=")
        key: str = name.strip().lower()
        if key in parameters:
            raise _malformed(f"a parameter is repeated: {key}")

        text = text.strip()
        if len(text) >= 2 and text.startswith('"') and text.endswith('"'):  # noqa: PLR2004
            text = text[1:-1]

        # ``filename*`` is percent encoded by itself, decoded as a whole later
        parameters[key] = text if key.endswith("*") else text.replace("%22", '"')

    return (tokens[0].lower() if tokens else "", parameters)


def _checked_name(name: str, /, *, what: str) -> str:
    # one rule for the names of fields and of files: no control characters
    if any(ord(char) < _SPACE or ord(char) == _DELETE for char in name):
        raise _malformed(f"{what} holds control characters")

    return name


def _filename_of(parameters: Mapping[str, str], /) -> str | None:
    # a part is a file when it has a filename of either kind. RFC 6266: ``filename*`` (encoded) wins
    # when it holds a name, otherwise ``filename`` stands
    if "filename*" not in parameters and "filename" not in parameters:
        return None

    filename: str = ""
    if encoded := parameters.get("filename*"):
        charset, _, text = decode_rfc2231(encoded)
        filename = unquote_to_bytes(text).decode(charset or "ascii", errors="replace")

    if not filename:
        filename = parameters.get("filename", "")

    return _checked_name(filename, what="a filename")


def _parts_of(body: bytes, boundary: bytes, /) -> Sequence[bytes]:
    # the parts as RFC 2046 delimits them: an ignored preamble, then each part after a line of the
    # delimiter and up to the CRLF which belongs to the next one, the closing delimiter ending it.
    # Found by plain searches, so the work is linear in the body
    delimiter: bytes = b"--" + boundary
    if body.startswith(delimiter):
        position: int = 0

    elif (found := body.find(_CRLF + delimiter)) >= 0:
        position = found + len(_CRLF)

    else:
        raise _malformed("no boundary found")

    parts: MutableSequence[bytes] = []
    while True:
        position += len(delimiter)
        if body.startswith(b"--", position):
            return parts

        # transport padding, then the line break which ends the delimiter line
        position = _PADDING.match(body, position).end()  # pyright: ignore[reportOptionalMemberAccess]
        if not body.startswith(_CRLF, position):
            raise _malformed("a boundary is not followed by a line break")

        position += len(_CRLF)
        end: int = body.find(_CRLF + delimiter, position)
        if end < 0:
            raise _malformed("no closing boundary")

        parts.append(body[position:end])
        if len(parts) > _MAX_FIELDS:
            raise _malformed("too many parts")

        position = end + len(_CRLF)


def _split_part(part: bytes, /) -> tuple[bytes, bytes]:
    # the header block ends at the first empty line - looked for in the room a block may take only
    if part.startswith(_CRLF):
        return b"", part[len(_CRLF) :]

    end: int = part.find(_CRLF * 2, 0, _MAX_PART_HEADERS + len(_CRLF) * 2)
    if end < 0:
        raise _malformed("a part has no headers or they are too long")

    return part[:end], part[end + len(_CRLF) * 2 :]


def _field_of(headers: bytes, data: bytes, /) -> tuple[str, str | None, str, bytes]:
    # name, filename (None for a field), content type and content of one part - its headers read
    # once each, its content never read
    if _BARE_BREAK.search(headers) is not None:
        raise _malformed("a header line ends with a lone CR or LF")

    # browsers write names in the charset of the form, which is UTF-8 on every page of paive
    head: Message = HeaderParser().parsestr(headers.decode("utf-8"), headersonly=True)
    if head.defects:
        raise _malformed(str(head.defects[0]) or type(head.defects[0]).__name__)

    values: MutableMapping[str, str] = {}
    for key, value in head.raw_items():
        lowered: str = key.lower()
        if lowered in values:
            raise _malformed(f"a part repeats {lowered}")

        values[lowered] = str(value)

    disposition, parameters = _parameters_of(values.get("content-disposition", ""))
    if disposition != "form-data":
        raise _malformed("a part is not a field")

    name: str = _checked_name(parameters.get("name", ""), what="a name")
    if not name:
        raise _malformed("a part has no name")

    content_type: str = _parameters_of(values.get("content-type", ""))[0]
    maintype, _, subtype = content_type.partition("/")
    if maintype == "multipart":
        raise _malformed("a part is nested")

    # the content is taken as sent: a part which says it is encoded is not decoded for the caller
    encoding: str = values.get("content-transfer-encoding", "7bit").strip().lower()
    if encoding not in _TRANSFER_ENCODINGS:
        raise _malformed("a part has a content transfer encoding")

    return (
        name,
        _filename_of(parameters),
        content_type if maintype and subtype and "/" in content_type else "text/plain",
        data,
    )


def _multipart_of(content_type: str, body: bytes, /) -> MultipartForm:
    try:
        boundary: bytes = _boundary_of(content_type)
        # delimiters are counted before any is looked at - a body of nothing else costs nothing
        if body.count(b"--" + boundary) > _MAX_FIELDS + 1:
            raise _malformed("too many parts")

        fields: MutableMapping[str, MutableSequence[str]] = {}
        files: MutableMapping[str, MutableSequence[UploadedFile]] = {}
        header_bytes: int = 0
        for part in _parts_of(body, boundary):
            headers, data = _split_part(part)
            header_bytes += len(headers)
            if header_bytes > _MAX_HEADERS:
                raise _malformed("the headers of the parts are too long")

            name, filename, part_type, data = _field_of(headers, data)
            if filename is None:
                fields.setdefault(name, []).append(data.decode(errors="replace"))

            elif filename or data:
                files.setdefault(name, []).append(
                    UploadedFile(name=name, filename=filename, content_type=part_type, data=data)
                )

            # else: a file input with no file chosen - nothing was uploaded

    except _UNREADABLE:
        # whatever the standard library finds it cannot read in a header
        raise _malformed("unreadable headers") from None

    return MultipartForm(
        fields={name: tuple(values) for name, values in fields.items()},
        files={name: tuple(values) for name, values in files.items()},
    )


async def read_multipart(request: Request, *, limit: int) -> MultipartForm | None:
    """Read a ``multipart/form-data`` body - the form of ``form(multipart=True)`` - of at most
    ``limit`` bytes, ``None`` when it is larger.

    Reads like ``read_body``, so the limit bounds what is held (all of it, the files included) and
    an oversized body is refused before it is parsed. Never ``Request.form()``, which needs
    ``python-multipart`` - paive depends on haiway and starlette only. Paive splits the body at the
    boundaries itself, in time linear in its size; only the header block of each part goes through
    the standard library, and none may be longer than 8 KiB (64 KiB for all of a body).

    The work runs on the event loop and holds the body once more for each copy it makes: measured
    with ``tracemalloc``, the peak is about 3 times the body for a body of a file part and 4 times
    for one of a text field, on top of what the server buffered. A limit is a cost: choose it for
    the largest upload accepted, not for the largest body which could be held.

    Names and filenames are read as browsers write them: raw UTF-8 (the header block of a part is
    decoded strictly, invalid bytes are refused), a quoted string closing at the next ``"`` with a
    backslash an ordinary character, and ``%22`` read back as ``"`` - no other escape is read, so
    ``%0A`` stays literal. A name or filename holding control characters, a repeated ``name`` or
    ``filename`` parameter, and a header line ending in a lone CR or LF are refused. A part with a
    ``filename`` (or ``filename*``) is a file, any other a field.

    A file input with no file chosen sends an empty part, which is left out of ``files``. Of a part
    with both ``filename`` and ``filename*`` the latter is used (RFC 6266), unless it is empty.

    Raises
    ------
    HTTPException
        With status 400 when the body is no multipart form: another content type, no boundary, a
        malformed or nested part, a part with a content transfer encoding other than ``7bit``,
        ``8bit`` or ``binary``, a part without a name, or more than 1000 parts. Starlette answers
        it as a ``400`` with the reason.
    """
    content_type: str = request.headers.get("content-type", "")
    if not content_type.lower().startswith("multipart/form-data"):
        _rejected_form("not_multipart")
        raise _malformed("not multipart/form-data")

    body: bytes | None = await read_body(request, limit=limit)
    if body is None:
        return None

    try:
        return _multipart_of(content_type, body)

    except HTTPException:
        _rejected_form("malformed")
        raise


class _Asset(State):
    """Content served at an address of its version, with what identifies it - hashed once.

    Compressed once as well, when that makes it smaller: the content never changes, so it is never
    compressed again per request. Each encoding is its own representation, with its own tag - both
    tags derived from the one digest, the version from ``static_version``.
    """

    body: bytes
    digest: str
    version: str
    gzipped: bytes | None

    @property
    def tag(self) -> str:
        """The ``ETag`` of the content as it is."""
        return f'"{self.digest[:32]}"'

    @property
    def gzipped_tag(self) -> str:
        """The ``ETag`` of the compressed content."""
        return f'"{self.digest[:32]}-gzip"'

    @property
    def text(self) -> str:
        """The content as text."""
        return self.body.decode()


def static_version(content: str | bytes, /) -> str:
    """The version of content served by ``static_route``, to link it with as ``?v=``.

    The first 12 characters of the sha256 of the content in hex - the same the served assets of
    the library are versioned by. A request for the address of the current version is kept by
    browsers for good, and any change of the content is a new address.

    Parameters
    ----------
    content : str | bytes
        The content served, as the route is given it. Text is taken as UTF-8.

    Returns
    -------
    str
        Twelve hexadecimal characters.
    """
    body: bytes = content.encode() if isinstance(content, str) else content
    return sha256(body).hexdigest()[:12]


def _asset_of(content: str | bytes, /) -> _Asset:
    body: bytes = content.encode() if isinstance(content, str) else content
    # no time in the header, so the same content is always the same bytes. Content which is already
    # compressed, like WOFF2, does not shrink and stays without the gzip variant
    gzipped: bytes = compress(body, compresslevel=9, mtime=0)
    return _Asset(
        body=body,
        digest=sha256(body).hexdigest(),
        version=static_version(body),
        gzipped=gzipped if len(gzipped) < len(body) else None,
    )


def _quality(parameters: str, /) -> float:
    # the q parameter among any others, 1 when not given - one which cannot be read refuses
    for parameter in parameters.split(";"):
        name, _, value = parameter.partition("=")
        if name.strip().lower() == "q":
            try:
                return float(value.strip())

            except ValueError:
                return 0.0

    return 1.0


def _accepts_gzip(header: str, /) -> bool:
    # gzip as named wherever it stands, otherwise as ``*`` - which covers only what is not named
    qualities: MutableMapping[str, float] = {}
    for item in header.split(","):
        coding, _, parameters = item.partition(";")
        qualities.setdefault(coding.strip().lower(), _quality(parameters))

    return qualities.get("gzip", qualities.get("*", 0.0)) > 0


def _matches(header: str, tag: str, /) -> bool:
    # ``*`` matches any content, and a weak tag matches the strong one it is made of
    return any(
        item in ("*", tag) or item.removeprefix("W/") == tag
        for item in (item.strip() for item in header.split(","))
    )


def _asset_response(
    request: Request,
    asset: _Asset,
    media_type: str,
    kind: _AssetKind,
) -> Response:
    """Answer with an asset, kept for good only at the address of its version.

    A request carrying ``?v=`` of the current content is cached for a year and ``immutable``: the
    address changes with the content, so what it names never does. Any other request - no ``v``, or
    one of another version - gets the current content to be asked for again each time, so a stale
    or mismatched address is never kept. Asking again costs a ``304`` without a body, as the
    ``ETag`` is that of the content. There is no difference between development and production:
    a changed asset is at a new address, so nothing needs to be kept short.
    """
    requested: str | None = request.query_params.get("v")
    versioned: bool = requested == asset.version
    gzipped: bool = asset.gzipped is not None and _accepts_gzip(
        request.headers.get("accept-encoding", "")
    )
    tag: str = asset.gzipped_tag if gzipped else asset.tag
    headers: MutableMapping[str, str] = {
        "Cache-Control": "public, max-age=31536000, immutable" if versioned else "no-cache",
        "ETag": tag,
        "Vary": "Accept-Encoding",
        **_NOSNIFF,
    }
    revalidated: bool = _matches(request.headers.get("if-none-match", ""), tag)
    version: _AssetVersion = "current" if versioned else "none" if requested is None else "stale"
    attributes: Mapping[str, str | bool] = {
        "paive.asset.kind": kind,
        "paive.asset.version": version,
        "paive.asset.encoding": "gzip" if gzipped else "identity",
        "paive.asset.revalidated": revalidated,
    }
    ctx.record_info(attributes=attributes)
    ctx.record_info(
        metric=_ASSET_REQUESTS,
        value=1,
        unit=_ASSET_UNIT,
        kind="counter",
        attributes=attributes,
    )
    if revalidated:
        return Response(status_code=HTTPStatus.NOT_MODIFIED, headers=headers)

    if gzipped:
        headers["Content-Encoding"] = "gzip"
        return Response(asset.gzipped, media_type=media_type, headers=headers)

    return Response(asset.body, media_type=media_type, headers=headers)


def static_route(
    path: str,
    content: str,
    media_type: str,
) -> Route:
    """Prepare a route serving fixed content, asked for again by browsers until it changes.

    Link it as ``f"{path}?v={static_version(content)}"`` to have it kept for good - a request
    without the current version is revalidated with its ``ETag`` instead.

    Parameters
    ----------
    path : str
        Where the route answers, below the router it is mounted in.
    content : str
        What it serves. Fixed: it is hashed and compressed once, when the route is prepared.
    media_type : str
        Its content type, such as ``text/css``.

    Returns
    -------
    Route
        A ``GET`` route.
    """
    asset: _Asset = _asset_of(content)

    async def serve(request: Request) -> Response:
        return _asset_response(request, asset, media_type, "static")

    return Route(path, serve, methods=["GET"])


class _Font(State):
    """A bundled font file with what its ``@font-face`` declares, from ``fonts/fonts.json``."""

    file: str
    family: str
    weight: int
    unicode_range: Annotated[str, Verifier(check_unicode_range)]
    asset: _Asset

    def face(self) -> str:
        """The ``@font-face`` rule of the file, its address relative to the stylesheet."""
        # `swap` shows the text in a fallback at once; no italics are bundled, so only `normal`
        return (
            "@font-face {\n"
            f'  font-family: "{self.family}";\n'
            f"  font-weight: {self.weight};\n"
            "  font-style: normal;\n"
            "  font-display: swap;\n"
            f'  src: url("fonts/{self.file}?v={self.asset.version}") format("woff2");\n'
            f"  unicode-range: {self.unicode_range};\n"
            "}\n"
        )


@cache
def _fonts() -> Sequence[_Font]:
    # read once - the files never change. fonts.json is written by `make fonts` next to the files
    directory = files("paive").joinpath("fonts")
    return tuple(
        _Font(
            file=entry["file"],
            family=entry["family"],
            weight=entry["weight"],
            unicode_range=entry["unicode_range"],
            asset=_asset_of(directory.joinpath(entry["file"]).read_bytes()),
        )
        for entry in loads(directory.joinpath("fonts.json").read_text(encoding="utf-8"))
    )


def _state_of[Value: State](state: type[Value], /) -> Value:
    # what the context does not hold is its default, outside of a context as well
    try:
        return ctx.state(state)

    except ContextMissing:
        return state()


@lru_cache(maxsize=16)
def _main_css(
    variables: Sequence[tuple[Token, str]],
    dark_variables: Sequence[tuple[Token, str]],
    styles: Styles,
    /,
) -> _Asset:
    # keyed by what the text depends on - the overrides of the tokens and the application's styles,
    # The font faces - the tokens name their families - then the tokens,
    # the base styles, every style of the components and the application's own, once each - the
    # application may declare the styles of the components too
    branding: Branding = Branding(variables=dict(variables), dark_variables=dict(dark_variables))
    library: Styles = components.STYLES.merged(styles)
    return _asset_of(
        "\n".join(
            (
                "".join(font.face() for font in _fonts()),
                branding.stylesheet(),
                asset_text("paive", "base.css"),
                library.stylesheet(),
            )
        )
    )


def _current_css() -> _Asset:
    branding: Branding = _state_of(Branding)
    return _main_css(
        tuple(sorted(branding.variables.items())),
        tuple(sorted(branding.dark_variables.items())),
        _state_of(Styles),
    )


@cache
def _main_js() -> _Asset:
    return _asset_of(asset_text("paive", "paive.min.js"))


def _checked_base(base: str, /) -> str:
    # the addresses are written into pages: a path of the site, which starts and ends with a slash
    if not base.startswith("/") or base.startswith("//") or not base.endswith("/"):
        raise ValueError("The base of the assets has to be a path of the site, like '/' or '/app/'")

    try:
        check_url(base, "resource", what="Base of the assets")

    except MarkupError as exc:
        raise ValueError(f"Invalid base of the assets: {exc}") from exc

    return base


def main_css_src(base: str, /) -> str:
    """The address of the main stylesheet below ``base``, versioned by its content.

    ``base`` is the path the router serving ``shared_routes()`` is mounted at, ending with a slash
    - ``mount_base(request)`` - so the address is the same from a page at any depth. It follows the
    ``Branding`` and ``Styles`` of the context, so a changed one is fetched anew.
    """
    return f"{_checked_base(base)}{MAIN_CSS}?v={_current_css().version}"


def main_js_src(base: str, /) -> str:
    """The address of the main script below ``base``, versioned by its content."""
    return f"{_checked_base(base)}{MAIN_JS}?v={_main_js().version}"


def _font_route(font: _Font, /) -> Route:
    async def serve(request: Request) -> Response:
        return _asset_response(request, font.asset, _WOFF2, "font")

    return Route(f"/{_FONTS}/{font.file}", serve, methods=["GET"])


def shared_routes() -> Sequence[BaseRoute]:
    """Routes serving the assets shared by all pages: the main stylesheet, script and fonts.

    The stylesheet holds the ``@font-face`` rules of the bundled fonts (Fira Sans and Fira Code,
    each file served below ``assets/fonts/``), the design tokens of the ``Branding`` of the
    context, the base styles, the styles of every component and the ``Styles`` of the
    application; the script holds htmx and the behaviour of the components. Every router serving
    pages includes them, so each stays mountable on its own - the pages link them below the mount
    base, see ``main_css_src``.

    The stylesheet is linked in the head of a page, so boosted navigation to a page of a router
    with other ``Styles`` keeps the stylesheet of the first page: declare the same ``Styles`` for
    every router of an application.
    """

    async def stylesheet(request: Request) -> Response:
        return _asset_response(request, _current_css(), CSS, "stylesheet")

    async def script(request: Request) -> Response:
        return _asset_response(request, _main_js(), JS, "script")

    return (
        Route(f"/{MAIN_CSS}", stylesheet, methods=["GET"]),
        Route(f"/{MAIN_JS}", script, methods=["GET"]),
        *(_font_route(font) for font in _fonts()),
    )
