# the text form of an origin, which imports nothing of paive: ``same_origin`` checks the origins it
# trusts with it, ``DownloadSources`` the ones a page may save files from, and a download address
# is reduced to it to be compared with them

import re
from collections.abc import Mapping
from typing import Final
from urllib.parse import urlsplit

__all__ = (
    "checked_origin",
    "origin_of",
)

# a host name: labels of letters, digits and hyphens, none empty and none beginning or ending with
# a hyphen, joined by dots - an IPv4 address is one; the host sources of a policy are no more
_LABEL: Final = r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?"
_HOST: Final = re.compile(rf"{_LABEL}(?:\.{_LABEL})*")
# the port a browser leaves out of an origin, by the scheme
_DEFAULT_PORTS: Final[Mapping[str, int]] = {"http": 80, "https": 443}


def checked_origin(origin: str, /, *, what: str = "trusted origin") -> str:
    # ``scheme://host[:port]`` and nothing else, in the form the browsers write an origin in
    try:
        parts = urlsplit(origin)
        port: int | None = parts.port

    except ValueError as exc:
        raise ValueError(f"The {what} {origin!r} is not a valid origin: {exc}") from exc

    if not origin.isascii():
        raise ValueError(
            f"The {what} {origin!r} has a host which is not ASCII: write it in punycode, "
            "as a browser sends it ('https://xn--bcher-kva.example')"
        )

    if port is not None and port == _DEFAULT_PORTS.get(parts.scheme):
        raise ValueError(
            f"The {what} {origin!r} names the default port of its scheme, which a browser "
            f"leaves out of an origin: write it without ':{port}'"
        )

    lowered: str = origin.lower()
    if (
        parts.scheme not in ("http", "https")
        or not parts.hostname
        or "@" in parts.netloc
        or port == 0
        or lowered != f"{parts.scheme}://{parts.netloc.lower()}"
    ):
        raise ValueError(
            f"The {what} {origin!r} has to be a scheme, a host and an optional port, "
            "like 'https://example.com' or 'http://localhost:8000' - no path, query or trailing "
            "slash"
        )

    return lowered


def origin_of(address: str, /) -> str | None:
    # the origin of an absolute address as a browser writes it, ``None`` for an address which has
    # none: relative, another scheme than http(s), no host name (an IPv6 address is none, as a
    # policy cannot name it), a user, or a port which is no number. The one normalisation of
    # an origin: a listed origin is accepted only when it is its own
    try:
        parts = urlsplit(address)
        port: int | None = parts.port

    except ValueError:
        return None

    scheme: str = parts.scheme.lower()
    host: str = parts.hostname or ""
    if (
        scheme not in _DEFAULT_PORTS
        or _HOST.fullmatch(host) is None
        or "@" in parts.netloc
        or not parts.netloc.isascii()
        or port == 0
    ):
        return None

    return (
        f"{scheme}://{host}"
        if port in (None, _DEFAULT_PORTS[scheme])
        else f"{scheme}://{host}:{port}"
    )
