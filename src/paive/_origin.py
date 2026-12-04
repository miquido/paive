from collections.abc import Mapping, Sequence, Set
from types import MappingProxyType
from typing import Final, final
from urllib.parse import urlsplit

from starlette.datastructures import Headers
from starlette.middleware import Middleware
from starlette.requests import Request
from starlette.types import ASGIApp, Receive, Scope, Send

from paive._errors import error_response

__all__ = (
    "SameOrigin",
    "SameOriginMiddleware",
    "same_origin",
)

# the methods which only read: never refused
_SAFE: Final[Set[str]] = frozenset({"GET", "HEAD", "OPTIONS"})
# the values of ``Sec-Fetch-Site`` of a request the user's own page or the user made
_OWN: Final[Set[str]] = frozenset({"same-origin", "none"})
# the port a browser leaves out of an origin, by the scheme
_DEFAULT_PORTS: Final[Mapping[str, int]] = {"http": 80, "https": 443}


def _checked(origin: str, /) -> str:
    # ``scheme://host[:port]`` and nothing else, in the form the browsers write an origin in
    try:
        parts = urlsplit(origin)
        port: int | None = parts.port

    except ValueError as exc:
        raise ValueError(f"The trusted origin {origin!r} is not a valid origin: {exc}") from exc

    if not origin.isascii():
        raise ValueError(
            f"The trusted origin {origin!r} has a host which is not ASCII: write it in punycode, "
            "as a browser sends it ('https://xn--bcher-kva.example')"
        )

    if port is not None and port == _DEFAULT_PORTS.get(parts.scheme):
        raise ValueError(
            f"The trusted origin {origin!r} names the default port of its scheme, which a browser "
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
            f"The trusted origin {origin!r} has to be a scheme, a host and an optional port, "
            "like 'https://example.com' or 'http://localhost:8000' - no path, query or trailing "
            "slash"
        )

    return lowered


def _host_of(origin: str, /) -> str | None:
    # the host and port of an ``Origin`` header, ``None`` for "null" or what is no origin
    try:
        parts = urlsplit(origin)

    except ValueError:
        return None

    return parts.netloc.lower() if parts.scheme and parts.netloc else None


@final
class SameOriginMiddleware:
    def __init__(self, app: ASGIApp, trusted: Set[str]) -> None:
        self._app: Final[ASGIApp] = app
        self._trusted: Final[Set[str]] = trusted

    def _allowed(self, method: str, headers: Headers, /) -> bool:
        if method in _SAFE:
            return True

        # an empty header is an absent one, as in Go
        origin: str = headers.get("origin", "")
        site: str = headers.get("sec-fetch-site", "")
        if site:
            # the browser tells where the request comes from; another site only when trusted
            return site in _OWN or origin.lower() in self._trusted

        if not origin:
            # no browser, or one which tells nothing: nothing to protect from
            return True

        if origin.lower() in self._trusted:
            return True

        # the scheme may differ behind a proxy which ends TLS, the host does not
        host: str | None = headers.get("host")
        return host is not None and _host_of(origin) == host.lower()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or self._allowed(scope["method"], Headers(scope=scope)):
            await self._app(scope, receive, send)
            return

        # this sits above the exception handling of Starlette: the answer is written here
        response = error_response(Request(scope, receive), 403)
        await response(scope, receive, send)


@final
class SameOrigin(Middleware):
    """The middleware of ``same_origin``, a Starlette ``Middleware`` of a type of its own.

    Make it with ``same_origin(...)``. It is a type of its own so that ``application`` accepts as
    ``origin_check`` this middleware and no other.

    Parameters
    ----------
    trusted_origins : Sequence[str]
        Origins of other sites which may send requests changing something, as ``same_origin``
        takes them.

    Raises
    ------
    ValueError
        When one of ``trusted_origins`` is not an origin of that form, names the default port of its
        scheme, or has a host which is not ASCII.
    """

    def __init__(self, *, trusted_origins: Sequence[str] = ()) -> None:
        trusted: Set[str] = frozenset(_checked(origin) for origin in trusted_origins)
        super().__init__(SameOriginMiddleware, trusted=trusted)
        # read-only: what the origins were checked into cannot be replaced after
        self.kwargs = MappingProxyType(self.kwargs)


def same_origin(*, trusted_origins: Sequence[str] = ()) -> SameOrigin:
    """The middleware which refuses a request changing something that another site sent.

    A cross-site request forgery makes the browser of a user send a request to the application
    from a page of another site. The check is the one of Go's ``http.CrossOriginProtection``, with
    no token and no state:

    - ``GET``, ``HEAD`` and ``OPTIONS`` always pass, as do requests which are not HTTP (lifespan,
      WebSocket); those must not change anything.
    - Otherwise, with a ``Sec-Fetch-Site`` header (an empty header counts as absent):
      ``same-origin`` and ``none`` (the user typed the address) pass; any other value is refused
      unless the ``Origin`` is one of ``trusted_origins``.
    - Otherwise, with an ``Origin`` header: it passes when its host and port are those of the
      ``Host`` header (the scheme is not compared, which may differ behind a proxy) or when it is
      one of ``trusted_origins``; ``Origin: null`` and any other are refused.
    - With neither header the request does not come from a browser, and passes.

    A site served over plain HTTP (not ``localhost``) gets no ``Sec-Fetch-Site`` from the browsers,
    which send it to secure contexts only, so the ``Origin`` is compared with the ``Host``. Behind a
    proxy over plain HTTP the proxy has to forward the original ``Host`` header, else an unsafe
    request is refused.

    A refused request is answered by ``error_response`` with ``403``: an error page, or a toast
    for a partial request of htmx. The middleware is nested below that of Haiway like any
    other, see ``application``, which adds it by default.

    Parameters
    ----------
    trusted_origins : Sequence[str]
        Origins of other sites which may send such requests - ``https://app.example.com`` or
        ``http://localhost:3000``: a scheme (``http`` or ``https``), a host and optionally a port,
        no path, query or trailing slash; compared without regard to case. Without the default
        port of the scheme (``https://x:443`` and ``http://x:80`` are refused: a browser leaves it
        out), and a host which is not ASCII in punycode.

    Returns
    -------
    SameOrigin
        The Starlette middleware, to give as ``origin_check`` of ``application``.

    Raises
    ------
    ValueError
        When one of ``trusted_origins`` is not an origin of that form, names the default port of its
        scheme, or has a host which is not ASCII.
    """
    return SameOrigin(trusted_origins=trusted_origins)
