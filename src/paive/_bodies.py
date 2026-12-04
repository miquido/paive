import re
from collections.abc import Mapping, MutableMapping, MutableSequence, Sequence
from email.message import Message
from email.parser import BytesHeaderParser, HeaderParser
from email.utils import decode_rfc2231
from http import HTTPStatus
from typing import Final, Literal, NoReturn
from urllib.parse import parse_qsl, unquote_to_bytes

from haiway import State, ctx
from starlette.exceptions import HTTPException
from starlette.requests import Request

__all__ = (
    "MultipartForm",
    "UploadedFile",
    "read_body",
    "read_form",
    "read_form_values",
    "read_multipart",
)

# telemetry, recorded into the scope of the request - haiway's middleware already records the
# route, the status and the duration of each, so only what it can not see is added here. Every
# value is bounded: never a path, a query, a header or anything of the user
# the reasons which concern the size of a body carry the limit which was set, the others do not
type _SizeRejection = Literal["too_large", "invalid_length"]
type _FormRejection = Literal["not_multipart", "not_urlencoded", "malformed"]
_BODY_REJECTED: Final = "paive.body.rejected"


def _rejected_size(reason: _SizeRejection, /, *, limit: int) -> None:
    ctx.record_warning(
        event=_BODY_REJECTED,
        attributes={"paive.body.reason": reason, "paive.body.limit": limit},
    )


def _rejected_form(reason: _FormRejection, /) -> None:
    ctx.record_warning(event=_BODY_REJECTED, attributes={"paive.body.reason": reason})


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


def has_control_characters(text: str, /) -> bool:
    """Whether the text holds a control character - the rule of the names of fields and files."""
    return any(ord(char) < _SPACE or ord(char) == _DELETE for char in text)


def _checked_name(name: str, /, *, what: str) -> str:
    # one rule for the names of fields and of files: no control characters
    if has_control_characters(name):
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
