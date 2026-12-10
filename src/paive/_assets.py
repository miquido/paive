import re
from collections.abc import Mapping, MutableMapping, Sequence
from functools import cache, lru_cache
from gzip import compress
from hashlib import sha256
from http import HTTPStatus
from importlib.resources import files
from json import loads
from typing import Annotated, Final, Literal

from haiway import State, Verifier, ctx
from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import BaseRoute, Route

from paive import components
from paive._context import state_of
from paive.branding import Branding, LightDark, Token, asset_text
from paive.markup import MarkupError, Styles, check_url
from paive.markup._htmx import NOSNIFF

__all__ = (
    "CSS",
    "JS",
    "MAIN_CSS",
    "MAIN_JS",
    "check_unicode_range",
    "main_css_src",
    "main_js_src",
    "no_store",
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
# the characters of the sha256 which are the version of content
_VERSION_LENGTH: Final = 12


def no_store(response: Response) -> Response:
    """Mark a response as uncacheable and not sniffable, for anything which may carry secrets."""
    response.headers["Cache-Control"] = "no-store"
    response.headers.update(NOSNIFF)
    return response


# telemetry, recorded into the scope of the request - haiway's middleware already records the
# route, the status and the duration of each, so only what it can not see is added here. Every
# value is bounded: never a path, a query, a header or anything of the user
type _AssetKind = Literal["stylesheet", "script", "font", "static"]
type _AssetVersion = Literal["current", "stale", "none"]
_ASSET_REQUESTS: Final = "paive.asset.requests"
_ASSET_UNIT: Final = "{request}"


class _Asset(State):
    """Content served at an address of its version, with what identifies it - hashed once.

    Compressed once as well, when that makes it smaller: the content never changes, so it is never
    compressed again per request. Each encoding is its own representation, with its own tag - both
    tags derived from the one digest, the version from ``static_version``.
    """

    body: bytes
    digest: str
    gzipped: bytes | None

    @property
    def version(self) -> str:
        """The version of the content, as ``static_version`` gives it."""
        return self.digest[:_VERSION_LENGTH]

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
    return sha256(body).hexdigest()[:_VERSION_LENGTH]


def _asset_of(content: str | bytes, /) -> _Asset:
    body: bytes = content.encode() if isinstance(content, str) else content
    # no time in the header, so the same content is always the same bytes. Content which is already
    # compressed, like WOFF2, does not shrink and stays without the gzip variant
    gzipped: bytes = compress(body, compresslevel=9, mtime=0)
    return _Asset(
        body=body,
        digest=sha256(body).hexdigest(),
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
        **NOSNIFF,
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


# one range of a ``unicode-range`` descriptor: code points, a span of them or a wildcard
_UNICODE_RANGE_ITEM: Final = r"U\+(?:[0-9A-F]{1,6}(?:-[0-9A-F]{1,6})?|[0-9A-F]{0,5}\?{1,6})"
_UNICODE_RANGE: Final = re.compile(rf"{_UNICODE_RANGE_ITEM}(?:, ?{_UNICODE_RANGE_ITEM})*")


def check_unicode_range(value: str) -> str:
    """Accept the value of a ``unicode-range`` descriptor - written into a stylesheet as it is."""
    if _UNICODE_RANGE.fullmatch(value) is None:
        raise ValueError(f"Not a unicode-range: {value!r}")

    return value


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


@lru_cache(maxsize=16)
def _main_css(
    variables: Sequence[tuple[Token, str | LightDark]],
    styles: Styles,
    /,
) -> _Asset:
    # keyed by what the text depends on: the overrides of the tokens and the application's styles.
    # The font faces come first - the tokens name their families - then the tokens, the base
    # styles, every style of the components and the application's own, once each - the
    # application may declare the styles of the components too
    branding: Branding = Branding(variables=dict(variables))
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
    branding: Branding = state_of(Branding)
    return _main_css(
        tuple(sorted(branding.variables.items())),
        state_of(Styles),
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
