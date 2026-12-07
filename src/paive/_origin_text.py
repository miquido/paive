# the text form of an origin, which imports nothing of paive: ``same_origin`` checks the origins it
# trusts with it, ``DownloadSources`` the ones a page may save files from, and a download address
# is reduced to it to be compared with them

import ipaddress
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
_IPV4_SHAPE: Final = re.compile(r"[0-9.]+")
# the port a browser leaves out of an origin, by the scheme
_DEFAULT_PORTS: Final[Mapping[str, int]] = {"http": 80, "https": 443}
_MAX_PORT: Final = 65535


def _host_error(host: str, /) -> str | None:
    # why a host is not one a browser writes in an origin, ``None`` when it is: the one rule of
    # both readings. An IPv6 address is bracketed and written as ``IPv6Address.compressed`` does
    if host.startswith("["):
        inner: str = host[1:-1]
        try:
            address: ipaddress.IPv6Address = ipaddress.IPv6Address(inner)

        except ValueError:
            return "it is not an IPv6 address in brackets, like '[::1]'"

        if "%" in inner or address.compressed != inner or not host.endswith("]"):
            return (
                f"an IPv6 address is written compressed, without a zone: '[{address.compressed}]'"
            )

        return None

    if _HOST.fullmatch(host) is None:
        return (
            "a host name is labels of letters, digits and hyphens joined by dots - none empty, "
            "none beginning or ending with a hyphen, no wildcard or trailing dot"
        )

    if _IPV4_SHAPE.fullmatch(host) is not None:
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
        raise ValueError(f"The {what} {origin!r} has a host a browser never writes: {reason}")

    if port is not None:
        if (reason := _port_error(port)) is not None:
            raise ValueError(f"The {what} {origin!r} has a port a browser never writes: {reason}")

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
        # ``urlsplit`` has refused a bracketed host which is no IPv6 address
        host = f"[{ipaddress.IPv6Address(host).compressed}]"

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
