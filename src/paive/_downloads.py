import unicodedata
from collections.abc import AsyncGenerator, AsyncIterable, Mapping
from mimetypes import MimeTypes
from pathlib import Path
from typing import Final
from urllib.parse import quote

from haiway.starlette import StreamResponse
from starlette.exceptions import HTTPException
from starlette.responses import FileResponse, Response

from paive._bodies import has_control_characters
from paive.markup import MarkupError
from paive.markup._htmx import DOWNLOAD_RESPONSE, NOSNIFF, record_response
from paive.markup._values import check_header

__all__ = ("download_response",)

# what every download carries: never cached, never sniffed, and a policy under which nothing of the
# file runs when it is opened - an SVG or an HTML file saved by a browser is data, not a page
_DOWNLOAD_HEADERS: Final[Mapping[str, str]] = {
    **NOSNIFF,
    "Cache-Control": "no-store",
    "Content-Security-Policy": "default-src 'none'; sandbox",
}
# the stem of the plain name of a file whose name has no letter of the ASCII range
_FALLBACK_STEM: Final = "download"
# the characters which a quoted name cannot hold as they are: browsers read ``%`` as an escape, and
# the quote, the backslash and the semicolon end or escape the text
_UNQUOTABLE: Final = frozenset('"\\%;')
_OCTET_STREAM: Final = "application/octet-stream"
# the types known from the names of files, without reading the files of the system: the answer is
# the same on every machine
_MEDIA_TYPES: Final = MimeTypes(filenames=())


def _checked_filename(filename: str, /) -> str:
    if not filename or filename in {".", ".."}:
        raise MarkupError("The filename of a download is a name, not empty, '.' or '..'")

    if has_control_characters(filename):
        raise MarkupError("The filename of a download holds control characters")

    if "/" in filename or "\\" in filename:
        raise MarkupError("The filename of a download holds a path separator, it is a name only")

    return filename


def _plain_name(filename: str, /) -> str:
    # the name for the clients which do not read ``filename*``: what ASCII keeps of it, letters
    # without their accents, the characters of a quoted text replaced - a name left with no stem
    # gets a fixed one, so the file never has only an extension
    folded: str = unicodedata.normalize("NFKD", filename).encode("ascii", "ignore").decode("ascii")
    plain: str = "".join("_" if char in _UNQUOTABLE else char for char in folded)
    stem, dot, extension = plain.rpartition(".")
    if not dot:
        stem, extension = plain, ""

    if not stem.strip(" ."):
        return f"{_FALLBACK_STEM}{dot}{extension}" if dot else _FALLBACK_STEM

    return plain


def _disposition(filename: str, /) -> str:
    # the one place which writes Content-Disposition: an attachment, with the plain name and the
    # whole one (RFC 6266), which wins where it is read
    return (
        f'attachment; filename="{_plain_name(filename)}"; '
        f"filename*=UTF-8''{quote(filename, safe='')}"
    )


def _media_type(filename: str, media_type: str | None, /) -> str:
    if media_type is not None:
        return media_type

    guessed, encoding = _MEDIA_TYPES.guess_file_type(filename)
    # a compressed file (``a.tar.gz``) is of its encoding, not of the type inside
    return _OCTET_STREAM if guessed is None or encoding is not None else guessed


def _headers(filename: str, content_type: str, /) -> Mapping[str, str]:
    given: Mapping[str, str] = {
        **_DOWNLOAD_HEADERS,
        "Content-Type": content_type,
        "Content-Disposition": _disposition(filename),
    }
    return dict(check_header(name, value) for name, value in given.items())


async def _chunks(content: AsyncIterable[bytes], /) -> AsyncGenerator[bytes]:
    # the response of haiway closes a generator, which any async iterable is made one by
    async for chunk in content:
        yield chunk


def download_response(
    content: bytes | str | AsyncIterable[bytes] | Path,
    /,
    *,
    filename: str,
    media_type: str | None = None,
) -> Response:
    """Answer with a file which the browser saves, named by the server.

    The one way to send a download: the response is an attachment, never shown by the browser, with
    the name written for every browser (``Content-Disposition`` with the plain name and the
    whole one, so a name of any language arrives as it is), never cached, never sniffed, and under
    a policy which runs nothing of the file. It is what ``ui.download_button`` and the ``Download``
    answer of ``update`` lead to. A browser which follows a link takes the status as the whole
    answer: a refusal behind a link is not shown to the user, so the handler of a link answers only
    what the page has just listed, and a handler which can refuse is reached by ``Download``.

    Parameters
    ----------
    content : bytes | str | AsyncIterable[bytes] | Path
        The file. ``bytes`` are sent whole, with their length. ``str`` is UTF-8, written as such in
        the type. An async iterable of ``bytes`` is streamed as it is produced, in the scope of
        the request like the response of ``event_stream_response`` - a failure of the iterable
        ends the transfer, which the browser reports as failed. A ``Path`` is sent from the disk
        by Starlette, which answers ranges and conditional requests, and must be a file when this is
        called.
    filename : str
        The name the file is saved as: one name, not a path, with no control characters, never
        empty, ``.`` or ``..``. Quotes, semicolons and percent signs are fine, they are written
        encoded.
    media_type : str | None
        The type of the file. By default it comes from the extension of ``filename``, and is
        ``application/octet-stream`` when that is unknown.

    Returns
    -------
    Response
        The response. Starlette's ``FileResponse`` for a ``Path``, haiway's ``StreamResponse`` for
        an async iterable, and a ``Response`` of its own otherwise.

    Raises
    ------
    MarkupError
        When the name is refused, or the type is not a header value.
    HTTPException
        With status ``404`` when ``content`` is a ``Path`` which is not a file - answered by the
        error handlers of the application like any other missing page.
    """
    content_type: str = _media_type(_checked_filename(filename), media_type)
    response: Response
    if isinstance(content, Path):
        if not content.is_file():
            raise HTTPException(status_code=404)

        response = FileResponse(
            content,
            headers=_headers(filename, content_type),
            media_type=content_type,
        )

    elif isinstance(content, bytes):
        response = Response(content, headers=_headers(filename, content_type))

    elif isinstance(content, str):
        if "charset=" not in content_type.lower():
            content_type = f"{content_type}; charset=utf-8"

        response = Response(content.encode("utf-8"), headers=_headers(filename, content_type))

    else:
        response = StreamResponse(_chunks(content), headers=_headers(filename, content_type))

    record_response(DOWNLOAD_RESPONSE)
    return response
