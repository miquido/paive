from collections.abc import MutableMapping, Sequence
from typing import Annotated, Final
from urllib.parse import urlsplit

from haiway import State, Verifier

from paive._context import state_of
from paive._origin_text import checked_origin, origin_of
from paive.markup import MarkupError
from paive.markup._urls import check_url

__all__ = (
    "CheckedDownload",
    "DownloadSources",
    "checked_download",
)

# the hosts which are the machine itself: a page of a developer is served from one and the files
# from another, over http, as they never leave the machine
_LOOPBACK: Final = frozenset({"localhost", "127.0.0.1"})


def _verified_origins(value: Sequence[str]) -> Sequence[str]:
    checked: MutableMapping[str, None] = {}
    for origin in value:
        written: str = checked_origin(origin, what="download source")
        # the origin of an address is written one way only, and a source which is not that is one
        # which no address could match
        if origin_of(written) != written:
            raise ValueError(
                f"The download source {origin!r} is not the origin of any address: it needs a "
                "host name (letters, digits, hyphens and dots, no wildcard or IPv6 address) and "
                "a port written as a browser writes it, without leading zeros"
            )

        if urlsplit(written).scheme != "https" and urlsplit(written).hostname not in _LOOPBACK:
            raise ValueError(
                f"The download source {origin!r} is not secure: a source is 'https', or 'http' "
                "for 'localhost' and '127.0.0.1' only"
            )

        # a repeated origin is one origin, in the order it was first written
        checked[written] = None

    return tuple(checked)


class DownloadSources(State):
    """The other origins the files of a page are saved from - a ``State`` of the context.

    By default a page saves only what its own site sends (``ui.download_button``, the ``Download``
    answer of ``update``). A file kept elsewhere - an object store, a CDN, the address a signed URL
    points at - is saved when its origin is listed here: the address is accepted by both, and
    ``page_policy`` allows the origins as ``frame-src``, as the script of the page saves such a
    file through a hidden frame (see ``ui.download_button``). Read from the context as ``Branding``
    and ``Texts`` are::

        async with ctx.scope("app", DownloadSources(origins=("https://files.example.com",))):
            ...

    Parameters
    ----------
    origins : Sequence[str]
        Each an origin exactly - ``https://files.example.com`` or ``https://files.example.com:8443``:
        a scheme, a host and an optional port, no path, query or trailing slash, in lower case,
        without the default port of the scheme, the host a name in punycode (no wildcard, no IPv6
        address). ``https`` only, except ``http`` for ``localhost`` and ``127.0.0.1``. An origin
        written twice is kept once, in the order it first stands. None by default: only this site.

    Raises
    ------
    ValidationError
        When an origin is not of that form or is ``http`` of a host which is not the machine itself.
    """

    origins: Annotated[Sequence[str], Verifier(_verified_origins)] = ()


class CheckedDownload(State):
    """The address of a download which passed the rule of ``checked_download`` (internal).

    ``foreign`` tells which way it passed: ``False`` for an address of this site, ``True`` for one
    of an origin of the ``DownloadSources`` - the one decision the button and the ``Download``
    answer pass on to the client script, which saves a foreign file through a frame.
    """

    address: str
    foreign: bool


def checked_download(address: str, /) -> CheckedDownload:
    """The address of a file to save, as text: of this site, or of an origin of ``DownloadSources``.

    Internal. The one rule of ``ui.download_button`` and of the ``Download`` of ``update``, applied
    to the text; a handler is resolved to its path first, see ``download_address``. A relative
    address is of this site; an absolute one has to be ``http`` or ``https`` and its origin, as a
    browser writes it (lower case, the default port left out), one of the ``DownloadSources`` of
    the context.

    Raises
    ------
    MarkupError
        When the address is no URL for a resource, is absolute with no host or with a user, or
        its origin is not one of the ``DownloadSources`` of the context.
    """
    try:
        return CheckedDownload(address=check_url(address, "local", what="Download"), foreign=False)

    except MarkupError:
        pass

    check_url(address, "resource", what="Download")
    origin: str | None = origin_of(address)
    if origin is None or origin not in state_of(DownloadSources).origins:
        raise MarkupError(
            f"Download address {address!r} is not of this site, and its origin is not one of "
            "the DownloadSources of the context: the page saves files of its own site and of "
            "the origins listed there"
        )

    return CheckedDownload(address=address, foreign=True)
