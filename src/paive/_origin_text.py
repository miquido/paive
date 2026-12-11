# the text form of an origin, which imports nothing of paive: ``same_origin`` checks the origins it
# trusts with it, ``DownloadSources`` and ``MediaSources`` the ones a page may save files or play
# media from, and a download address is reduced to it to be compared with them

import ipaddress
import re
from collections.abc import Mapping, MutableMapping, Sequence
from typing import Final
from urllib.parse import urlsplit

from haiway import Verifying

__all__ = (
    "checked_origin",
    "origin_of",
    "verified_origins",
)

# a domain host as browsers keep it: labels of letters, digits, hyphens and underscores, none empty
# but for the one a trailing dot makes
_HOST: Final = re.compile(r"[a-z0-9_-]+(?:\.[a-z0-9_-]+)*\.?")
# a last label which makes the host a number to a browser: digits or ``0x`` and hex digits
_NUMBER: Final = re.compile(r"[0-9]+|0x[0-9a-f]*")
# the port a browser leaves out of an origin, by the scheme
_DEFAULT_PORTS: Final[Mapping[str, int]] = {"http": 80, "https": 443}
_MAX_PORT: Final = 65535

# the hosts which are the machine itself: a page of a developer is served from one and the files
# from another, over http, as they never leave the machine
_LOOPBACK: Final = frozenset({"localhost", "127.0.0.1"})

# a host a policy can name: the host-char of the grammar of CSP is a letter, a digit or a hyphen, so
# an underscore cannot be in a source; a trailing dot and a label which begins or ends with a hyphen
# are allowed by the grammar but refused here by choice - no host of a file server is written so
_POLICY_LABEL: Final = r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?"
_POLICY_HOST: Final = re.compile(rf"{_POLICY_LABEL}(?:\.{_POLICY_LABEL})*")


def _ipv6_text(address: ipaddress.IPv6Address, /) -> str:
    # an IPv6 address as a browser writes it (the URL standard): eight hex pieces, the first longest
    # run of two or more zero pieces compressed, never a dotted IPv4 tail
    pieces: Sequence[int] = [int.from_bytes(address.packed[i : i + 2]) for i in range(0, 16, 2)]
    start: int = -1
    length: int = 1
    run_start: int = 0
    for index, piece in enumerate([*pieces, 1]):
        if piece != 0:
            if index - run_start > length:
                start, length = run_start, index - run_start

            run_start = index + 1

    if start < 0:
        return ":".join(f"{piece:x}" for piece in pieces)

    head: str = ":".join(f"{piece:x}" for piece in pieces[:start])
    tail: str = ":".join(f"{piece:x}" for piece in pieces[start + length :])
    return f"{head}::{tail}"


def _host_error(host: str, /) -> str | None:
    # why a host can never be the one of an origin a browser writes, ``None`` when it may: the one
    # rule of both readings. An IPv6 address is bracketed and written as the browsers write it
    if host.startswith("["):
        inner: str = host[1:-1]
        try:
            address: ipaddress.IPv6Address = ipaddress.IPv6Address(inner)

        except ValueError:
            return "it is not an IPv6 address in brackets, like '[::1]'"

        written: str = _ipv6_text(address)
        if "%" in inner or written != inner or not host.endswith("]"):
            return f"an IPv6 address is written as eight hex pieces, compressed: '[{written}]'"

        return None

    if _HOST.fullmatch(host) is None:
        return (
            "a host name is labels of letters, digits, hyphens and underscores joined by dots - "
            "none empty, no wildcard"
        )

    # the last label being a number makes the whole an IPv4 address to a browser
    if _NUMBER.fullmatch(host.rstrip(".").rsplit(".", 1)[-1]):
        try:
            ipaddress.IPv4Address(host)

        except ValueError:
            return "it is not an IPv4 address in dotted form, like '127.0.0.1'"

    return None


def _port_error(port: str, /) -> str | None:
    # why a port is not one a browser writes, ``None`` when it is
    if not (port.isascii() and port.isdigit()):
        return "a port is a decimal number"

    if len(port) > 1 and port.startswith("0"):
        return "a port is written without leading zeros"

    if not 1 <= int(port) <= _MAX_PORT:
        return f"a port is from 1 to {_MAX_PORT}"

    return None


def _split(authority: str, /) -> tuple[str, str | None]:
    # the host (an IPv6 address with its brackets) and the port text, ``None`` without a colon
    if authority.startswith("["):
        end: int = authority.find("]") + 1
        rest: str = authority[end:]
        # anything else after the brackets leaves the whole as the host, which is refused
        if end > 0 and rest.startswith(":"):
            return authority[:end], rest[1:]

        return authority, None

    host, colon, port = authority.partition(":")
    return host, port if colon else None


def checked_origin(origin: str, /, *, what: str = "trusted origin") -> str:
    # ``scheme://host[:port]`` and nothing else, in the form the browsers write an origin in
    if not origin.isascii():
        raise ValueError(
            f"The {what} {origin!r} has a host which is not ASCII: write it in punycode, "
            "as a browser sends it ('https://xn--bcher-kva.example')"
        )

    lowered: str = origin.lower()
    scheme, separator, authority = lowered.partition("://")
    if (
        not separator
        or scheme not in _DEFAULT_PORTS
        or not authority
        or any(char in authority for char in "/?#@\\")
    ):
        raise ValueError(
            f"The {what} {origin!r} has to be a scheme, a host and an optional port, "
            "like 'https://example.com' or 'http://localhost:8000' - no path, query or trailing "
            "slash"
        )

    host, port = _split(authority)
    if (reason := _host_error(host)) is not None:
        raise ValueError(
            f"The {what} {origin!r} has a host which can never be the origin of a page: {reason}"
        )

    if port is not None:
        if (reason := _port_error(port)) is not None:
            raise ValueError(
                f"The {what} {origin!r} has a port which can never be the origin of a page: "
                f"{reason}"
            )

        if int(port) == _DEFAULT_PORTS[scheme]:
            raise ValueError(
                f"The {what} {origin!r} names the default port of its scheme, which a browser "
                f"leaves out of an origin: write it without ':{port}'"
            )

    return lowered


def origin_of(address: str, /) -> str | None:
    # the origin of an absolute address as a browser writes it, ``None`` for an address which has
    # none: relative, another scheme than http(s), a host which is none (the rule of
    # ``checked_origin``), a user, or a port which is no number. The one normalisation of an
    # origin: a listed origin is accepted only when it is its own
    try:
        parts = urlsplit(address)
        port: int | None = parts.port

    except ValueError:
        return None

    scheme: str = parts.scheme.lower()
    host: str = parts.hostname or ""
    if ":" in host:
        # ``urlsplit`` accepts a bracketed host which is no IPv6 address (IPvFuture)
        try:
            if "%" in host:
                return None

            host = f"[{_ipv6_text(ipaddress.IPv6Address(host))}]"

        except ValueError:
            return None

    if (
        scheme not in _DEFAULT_PORTS
        or _host_error(host) is not None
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


def verified_origins(what: str, /) -> Verifying[Sequence[str]]:
    # the one rule of the origins a policy lists (``DownloadSources``, ``MediaSources``): each is
    # exactly an origin, a host a policy can name, secure; ``what`` names it in the messages
    def verify(value: Sequence[str]) -> Sequence[str]:
        checked: MutableMapping[str, None] = {}
        for origin in value:
            written: str = checked_origin(origin, what=what)
            host: str | None = urlsplit(written).hostname
            # a policy cannot name an IPv6 address: a browser drops it from the host sources
            if host is not None and ":" in host:
                raise ValueError(
                    f"The {what} {origin!r} is an IPv6 address, which a policy cannot name: "
                    "use a host name"
                )

            if host is not None and _POLICY_HOST.fullmatch(host) is None:
                raise ValueError(
                    f"The {what} {origin!r} has a host a policy cannot name: its labels are "
                    "letters, digits and hyphens, none beginning or ending with a hyphen, no "
                    "underscore or trailing dot"
                )

            if urlsplit(written).scheme != "https" and host not in _LOOPBACK:
                raise ValueError(
                    f"The {what} {origin!r} is not secure: a source is 'https', or 'http' "
                    "for 'localhost' and '127.0.0.1' only"
                )

            # a repeated origin is one origin, in the order it was first written
            checked[written] = None

        return tuple(checked)

    return verify
