import json
import re
from collections.abc import Sequence
from pathlib import Path

import pytest
from haiway import ValidationError, ctx
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Mount, Route

from paive import (
    Branding,
    MediaSources,
    fragment_response,
    mount_base,
    mount_base_of,
    no_store,
    page,
    page_policy,
    page_response,
    routing,
    shared_routes,
    static_route,
)
from paive._assets import (
    MAIN_CSS,
    MAIN_JS,
    _Asset,  # pyright: ignore[reportPrivateUsage]
    _asset_of,  # pyright: ignore[reportPrivateUsage]
    _asset_response,  # pyright: ignore[reportPrivateUsage]
    _current_css,  # pyright: ignore[reportPrivateUsage]
    _Font,  # pyright: ignore[reportPrivateUsage]
    _fonts,  # pyright: ignore[reportPrivateUsage]
    check_unicode_range,
)
from paive.markup import Document, Styles, htmx
from paive.pages import page_head
from tests._asgi import call, request_of

FONTS_PATH = Path(__file__).parent.parent / "src" / "paive" / "fonts"


def endpoint_of(routes: Sequence[Route], path: str, /):
    return next(route.endpoint for route in routes if route.path == path)


def test_mount_base_is_the_root_path_with_a_trailing_slash() -> None:
    assert mount_base_of({}) == "/"
    assert mount_base_of({"root_path": ""}) == "/"
    assert mount_base_of({"root_path": "/app"}) == "/app/"
    assert mount_base_of({"root_path": "/app/"}) == "/app/"
    assert mount_base(request_of(scope={"root_path": "/app/auth"})) == "/app/auth/"


def test_no_store_marks_a_response_uncacheable_and_not_sniffable() -> None:
    response = no_store(Response("x"))
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-content-type-options"] == "nosniff"


def test_a_fragment_is_never_cached() -> None:
    response = fragment_response(htmx.p("hi"), status_code=422)
    assert response.status_code == 422
    assert response.body == b"<p>hi</p>"
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["content-type"].startswith("text/html")


def test_a_page_carries_the_policy_made_from_its_inline_sources() -> None:
    page = htmx.document(
        page_head("T", base="/", script=htmx.inline_script("run();")),
        htmx.body(htmx.p("x")),
        lang="en",
    )
    response = page_response(page)
    assert response.headers["content-security-policy"] == page_policy(page)
    policy = response.headers["content-security-policy"]
    sources = page.inline_sources()
    assert all(digest in policy for digest in (*sources.scripts, *sources.styles))
    assert "default-src 'none'" in policy
    assert "font-src 'self'" in policy
    assert "media-src 'self'; connect-src" in policy
    assert response.headers["referrer-policy"] == "no-referrer"
    assert response.headers["cache-control"] == "no-store"


def _bare_page() -> Document:
    return htmx.document(htmx.head(), htmx.body(), lang="en")


def test_no_origin_is_a_media_source_by_default() -> None:
    assert MediaSources().origins == ()


@pytest.mark.asyncio
async def test_the_policy_allows_the_own_site_as_the_only_media_source_by_default() -> None:
    assert "media-src 'self'; connect-src" in page_policy(_bare_page())
    async with ctx.scope("test", MediaSources()):
        assert "media-src 'self'; connect-src" in page_policy(_bare_page())


@pytest.mark.asyncio
async def test_the_policy_allows_the_media_sources_after_the_own_site_in_their_order() -> None:
    sources = MediaSources(
        origins=("https://b.example", "http://localhost:8765", "https://b.example")
    )
    async with ctx.scope("test", sources):
        policy = page_policy(_bare_page())
        response = page_response(_bare_page())

    assert "media-src 'self' https://b.example http://localhost:8765; connect-src" in policy
    assert response.headers["content-security-policy"] == policy
    assert "blob:" not in policy


@pytest.mark.parametrize(
    ("origin", "reason"),
    [
        ("http://media.example.com", "not secure"),
        ("https://media.example.com/", "no path"),
        ("https://media.example.com/path", "no path"),
        ("https://[::1]", "IPv6 address, which a policy"),
        ("https://my_app.example", "a policy cannot name"),
        ("https://media.example.com:443", "default port"),
    ],
)
def test_a_media_source_which_is_not_exactly_a_secure_origin_is_refused_as_such(
    origin: str, reason: str
) -> None:
    with pytest.raises(ValidationError, match=f"media source.*{reason}"):
        MediaSources(origins=(origin,))


@pytest.mark.asyncio
async def test_shared_routes_serve_the_main_stylesheet_and_script() -> None:
    style = htmx.style(color="red")
    routes = [route for route in shared_routes() if isinstance(route, Route)]
    paths = {route.path for route in routes}
    assert {f"/{MAIN_CSS}", f"/{MAIN_JS}"} <= paths
    assert paths - {f"/{MAIN_CSS}", f"/{MAIN_JS}"} == {
        f"/assets/fonts/{font.file}" for font in _fonts()
    }
    async with ctx.scope("test", Branding(variables={"--pv-accent": "#123456"}), Styles.of(style)):
        sheet = await endpoint_of(routes, f"/{MAIN_CSS}")(request_of())
        script = await endpoint_of(routes, f"/{MAIN_JS}")(request_of())

    assert sheet.status_code == 200
    assert sheet.headers["content-type"].startswith("text/css")
    assert "etag" in sheet.headers
    assert b"--pv-accent" in sheet.body
    assert style.name.encode() in sheet.body
    assert script.status_code == 200
    assert script.headers["content-type"].startswith("text/javascript")
    assert "etag" in script.headers
    assert b"htmx" in script.body
    assert "immutable" not in sheet.headers["cache-control"]


@pytest.mark.asyncio
async def test_the_stylesheet_is_the_same_without_a_declared_branding_or_styles() -> None:
    routes = [route for route in shared_routes() if isinstance(route, Route)]
    outside = await endpoint_of(routes, f"/{MAIN_CSS}")(request_of())
    async with ctx.scope("test"):
        inside = await endpoint_of(routes, f"/{MAIN_CSS}")(request_of())

    assert outside.body == inside.body
    assert b"--pv-accent" in outside.body


def _served(request: Request, asset: _Asset) -> Response:
    return _asset_response(request, asset, "text/css", "static")


def _asset(text: str) -> _Asset:
    return _asset_of(text)


def _versioned(asset: _Asset, **headers: str) -> Request:
    return request_of(headers=headers, scope={"query_string": f"v={asset.version}".encode()})


def test_an_asset_answers_not_modified_for_a_matching_etag() -> None:
    asset = _asset("body {}")
    first = _served(request_of(), asset)
    tag = first.headers["etag"]
    assert tag == asset.tag
    assert first.status_code == 200
    assert first.body == b"body {}"
    assert first.headers["x-content-type-options"] == "nosniff"

    matching = _served(request_of(headers={"if-none-match": tag}), asset)
    assert matching.status_code == 304
    assert matching.body == b""
    assert matching.headers["etag"] == tag

    among = _served(request_of(headers={"if-none-match": f'"other", {tag}'}), asset)
    assert among.status_code == 304

    changed = _served(request_of(headers={"if-none-match": tag}), _asset("p {}"))
    assert changed.status_code == 200


def test_a_weak_tag_and_a_star_match_the_content() -> None:
    asset = _asset("body {}")
    for header in (f"W/{asset.tag}", f'"x", W/{asset.tag}', "*", f"  {asset.tag} "):
        response = _served(request_of(headers={"if-none-match": header}), asset)
        assert response.status_code == 304, header

    for header in ("", '"x"', 'W/"x"', asset.tag[:-1]):
        response = _served(request_of(headers={"if-none-match": header}), asset)
        assert response.status_code == 200, header


def test_the_current_version_is_kept_for_good_and_any_other_is_asked_for_again() -> None:
    asset = _asset("body {}")
    current = _served(_versioned(asset), asset)
    assert current.headers["cache-control"] == "public, max-age=31536000, immutable"
    assert current.headers["etag"] == asset.tag

    other = request_of(scope={"query_string": b"v=0123456789ab"})
    for request in (request_of(), other, request_of(scope={"query_string": b"v="})):
        response = _served(request, asset)
        assert response.status_code == 200
        assert response.headers["cache-control"] == "no-cache"
        assert response.headers["etag"] == asset.tag
        assert response.body == b"body {}"


def test_a_not_modified_answer_carries_the_cache_control_of_its_address() -> None:
    asset = _asset("body {}")
    kept = _served(_versioned(asset, **{"if-none-match": asset.tag}), asset)
    assert kept.status_code == 304
    assert kept.headers["cache-control"] == "public, max-age=31536000, immutable"
    asked = _served(request_of(headers={"if-none-match": asset.tag}), asset)
    assert asked.status_code == 304
    assert asked.headers["cache-control"] == "no-cache"


def test_the_version_and_the_tag_come_from_the_content() -> None:
    first, second = _asset("a {}"), _asset("b {}")
    assert first == _asset("a {}")
    assert first.version != second.version
    assert first.tag != second.tag
    assert first.tag.startswith('"') and first.tag.endswith('"')


@pytest.mark.asyncio
async def test_a_static_route_serves_its_content_by_the_same_rules() -> None:
    route = static_route("/x.css", "p {}", "text/css")
    asset = _asset("p {}")
    plain = await route.endpoint(request_of())
    kept = await route.endpoint(_versioned(asset))
    assert plain.headers["cache-control"] == "no-cache"
    assert kept.headers["cache-control"] == "public, max-age=31536000, immutable"
    assert plain.headers["etag"] == asset.tag


@pytest.mark.asyncio
async def test_the_assets_of_a_mounted_router_are_found_from_a_page_at_any_depth() -> None:
    async def deep(request: Request) -> Response:
        return page("Deep", htmx.p("x"))

    app = Starlette(
        routes=[
            Mount(
                "/app/mod",
                routes=[Route("/items/{id}", deep), *shared_routes()],
            )
        ],
        middleware=[routing()],
    )
    status, _, body = await call(app, "GET", "/app/mod/items/42")
    assert status == 200
    page_html = body.decode()
    css = re.search(r'href="([^"]+paive\.css\?v=[^"]+)"', page_html)
    script = re.search(r'src="([^"]+paive\.js\?v=[^"]+)"', page_html)
    assert css
    assert script
    assert css.group(1).startswith("/app/mod/assets/paive.css?v=")
    for link in (css.group(1), script.group(1)):
        status, headers, content = await call(app, "GET", link)
        assert status == 200, link
        assert headers["cache-control"] == "public, max-age=31536000, immutable"
        assert "etag" in headers
        assert content


def test_an_asset_is_sent_compressed_to_whoever_takes_gzip() -> None:
    import gzip

    text = "body { color: red; }\n" * 50
    asset = _asset_of(text)
    assert asset.gzipped is not None
    for accepted in (
        "gzip",
        "br, gzip;q=0.5",
        "*",
        "GZIP",
        "*;q=0, gzip",
        "gzip;level=1;q=1",
        "gzip;q=0.5;x=1",
    ):
        response = _served(request_of(headers={"accept-encoding": accepted}), asset)
        assert response.headers["content-encoding"] == "gzip", accepted
        assert response.headers["vary"] == "Accept-Encoding"
        assert response.headers["etag"] == asset.gzipped_tag != asset.tag
        assert gzip.decompress(response.body).decode() == text

    for refused in ("", "br", "gzip;q=0", "gzip; q=0.0", "identity", "*;q=1, gzip;q=0", "*;q=0"):
        plain = request_of(headers={"accept-encoding": refused})
        response = _served(plain, asset)
        assert "content-encoding" not in response.headers, refused
        assert response.headers["vary"] == "Accept-Encoding"
        assert response.headers["etag"] == asset.tag
        assert response.body == text.encode()


def test_each_encoding_is_revalidated_by_its_own_tag() -> None:
    asset = _asset_of("body { color: red; }\n" * 50)
    zipped = {"accept-encoding": "gzip"}
    kept = _served(request_of(headers={**zipped, "if-none-match": asset.gzipped_tag}), asset)
    assert kept.status_code == 304
    assert kept.headers["vary"] == "Accept-Encoding"
    plain_tag = _served(request_of(headers={**zipped, "if-none-match": asset.tag}), asset)
    assert plain_tag.status_code == 200


def test_content_which_compression_does_not_shrink_is_sent_as_it_is() -> None:
    asset = _asset_of("a")
    assert asset.gzipped is None
    response = _served(request_of(headers={"accept-encoding": "gzip"}), asset)
    assert "content-encoding" not in response.headers
    assert response.body == b"a"
    assert _asset_of("a") == asset  # the same content is the same bytes, compressed or not


def test_the_font_metadata_lists_every_file_and_every_file_is_listed() -> None:
    listed = {entry["file"] for entry in json.loads((FONTS_PATH / "fonts.json").read_text())}
    assert listed == {path.name for path in FONTS_PATH.glob("*.woff2")}
    assert {font.file for font in _fonts()} == listed
    assert {font.family for font in _fonts()} == {"Fira Sans", "Fira Code"}


@pytest.mark.asyncio
async def test_each_font_is_served_as_woff2_kept_for_good_at_its_versioned_address() -> None:
    routes = [route for route in shared_routes() if isinstance(route, Route)]
    for font in _fonts():
        serve = endpoint_of(routes, f"/assets/fonts/{font.file}")
        gzip_accepted = {"accept-encoding": "gzip"}
        plain = await serve(request_of(headers=gzip_accepted))
        assert plain.status_code == 200
        assert plain.headers["content-type"] == "font/woff2"
        assert plain.headers["cache-control"] == "no-cache"
        assert plain.headers["etag"] == font.asset.tag
        assert plain.body == (FONTS_PATH / font.file).read_bytes()
        # WOFF2 is compressed already, so no gzip variant exists
        assert font.asset.gzipped is None
        assert "content-encoding" not in plain.headers
        versioned = await serve(_versioned(font.asset))
        assert versioned.headers["cache-control"] == "public, max-age=31536000, immutable"
        again = await serve(request_of(headers={"if-none-match": font.asset.tag}))
        assert again.status_code == 304
        assert again.headers["cache-control"] == "no-cache"


def test_the_stylesheet_starts_with_the_font_faces_matching_the_font_routes() -> None:
    sheet = _current_css().text
    faces = re.findall(r"@font-face \{\n(.*?)\n\}\n", sheet, flags=re.DOTALL)
    assert len(faces) == len(_fonts())
    assert sheet.startswith("@font-face {")
    # the faces come before the tokens which name the families
    assert sheet.rindex("@font-face") < sheet.index("--pv-font:")
    for font, face in zip(_fonts(), faces, strict=True):
        assert f'font-family: "{font.family}";' in face
        assert f"font-weight: {font.weight};" in face
        assert "font-style: normal;" in face
        assert "font-display: swap;" in face
        assert f"unicode-range: {font.unicode_range};" in face
        # relative to the stylesheet, so it holds below any mount base
        assert f'src: url("fonts/{font.file}?v={font.asset.version}") format("woff2");' in face
        assert "://" not in face


def test_a_unicode_range_is_nothing_but_ranges() -> None:
    for good in ("U+0000-00FF", "U+0131,U+0152-0153", "U+26", "U+4??", "U+0000-00FF, U+0131"):
        assert check_unicode_range(good) == good

    bad_ranges = ("", "0000", "U+", "U+110000F", "U+0-1;}", "U+0000;color:red", "U+0000-", "u+0")
    for bad in bad_ranges:
        with pytest.raises(ValueError, match="unicode-range"):
            check_unicode_range(bad)

    # every range of the bundled fonts is one, and a font face is made only of such a range
    for entry in json.loads((FONTS_PATH / "fonts.json").read_text()):
        assert check_unicode_range(entry["unicode_range"]) == entry["unicode_range"]

    with pytest.raises(ValidationError):
        _Font(
            file="a.woff2",
            family="A",
            weight=400,
            unicode_range="U+0;}",
            asset=_asset_of("a"),
        )


def test_the_static_version_is_the_one_of_the_address_the_content_is_served_at() -> None:
    from hashlib import sha256

    from paive._assets import _asset_of, static_version  # pyright: ignore[reportPrivateUsage]

    content = "p { color: red }"
    assert static_version(content) == sha256(content.encode()).hexdigest()[:12]
    assert _asset_of(content).version == static_version(content)
    assert static_version(content) != static_version(content + " ")
