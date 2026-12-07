from collections.abc import Mapping, MutableSequence, Sequence

import pytest
from haiway.starlette import ServerContext
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import PlainTextResponse, Response
from starlette.routing import Mount, Route
from starlette.types import Message, Receive, Scope, Send

from paive import ErrorText, ErrorWording, Texts, application, same_origin
from tests._asgi import ask

HOST = {"Host": "example.com"}
SAFE = ["GET", "HEAD", "OPTIONS"]


async def act(request: Request) -> Response:
    return PlainTextResponse("done")


def app_of(*, trusted: Sequence[str] = (), texts: Texts | None = None) -> Starlette:
    return application(
        ServerContext(*([texts] if texts is not None else [])),
        routes=[
            Route("/act", act, methods=[*SAFE, "POST", "PUT", "PATCH", "DELETE"]),
            Mount("/app", routes=[Route("/act", act, methods=["POST"])]),
        ],
        origin_check=same_origin(trusted_origins=trusted),
        debug=False,
    )


async def status_of(
    headers: Mapping[str, str],
    *,
    method: str = "POST",
    trusted: Sequence[str] = (),
    target: str = "/act",
) -> int:
    status, _, _ = await ask(app_of(trusted=trusted), method, target, headers=headers)
    return status


@pytest.mark.asyncio
@pytest.mark.parametrize("method", ["GET", "HEAD", "OPTIONS"])
async def test_a_request_which_only_reads_always_passes(method: str) -> None:
    for headers in (
        {"Sec-Fetch-Site": "cross-site", "Origin": "https://evil.test", **HOST},
        {"Origin": "null", **HOST},
    ):
        assert await status_of(headers, method=method) == 200


@pytest.mark.asyncio
@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH", "DELETE"])
async def test_a_request_which_changes_something_is_checked(method: str) -> None:
    assert await status_of({"Sec-Fetch-Site": "same-origin"}, method=method) == 200
    assert await status_of({"Sec-Fetch-Site": "cross-site"}, method=method) == 403
    assert await status_of({"Origin": "https://evil.test", **HOST}, method=method) == 403


@pytest.mark.asyncio
async def test_sec_fetch_site_decides_when_it_is_present() -> None:
    assert await status_of({"Sec-Fetch-Site": "same-origin"}) == 200
    assert await status_of({"Sec-Fetch-Site": "none"}) == 200
    assert await status_of({"Sec-Fetch-Site": "same-site"}) == 403
    assert await status_of({"Sec-Fetch-Site": "cross-site"}) == 403
    # a header of the browser is stronger than the Origin, which could match the host
    matching = {"Origin": "https://example.com", **HOST}
    assert await status_of({"Sec-Fetch-Site": "cross-site", **matching}) == 403
    other = {"Origin": "https://evil.test", **HOST}
    assert await status_of({"Sec-Fetch-Site": "same-origin", **other}) == 200
    # an empty header is an absent one, as in Go
    assert await status_of({"Sec-Fetch-Site": "", **matching}) == 200
    assert await status_of({"Sec-Fetch-Site": "", **other}) == 403


@pytest.mark.asyncio
async def test_the_origin_decides_without_sec_fetch_site() -> None:
    assert await status_of({"Origin": "https://example.com", **HOST}) == 200
    # the scheme may differ behind a proxy which ends TLS
    assert await status_of({"Origin": "http://example.com", **HOST}) == 200
    assert await status_of({"Origin": "https://EXAMPLE.com", **HOST}) == 200
    assert await status_of({"Origin": "https://evil.test", **HOST}) == 403
    assert await status_of({"Origin": "https://sub.example.com", **HOST}) == 403
    assert await status_of({"Origin": "null", **HOST}) == 403
    assert await status_of({"Origin": "", **HOST}) == 200  # empty is absent, as in Go
    assert await status_of({"Origin": "example.com", **HOST}) == 403
    assert await status_of({"Origin": "http://[", **HOST}) == 403
    # an origin which cannot be compared to a host is no origin of this one
    assert await status_of({"Origin": "https://example.com"}) == 403


@pytest.mark.asyncio
async def test_the_port_is_a_part_of_the_host() -> None:
    local = {"Host": "localhost:8000"}
    assert await status_of({"Origin": "http://localhost:8000", **local}) == 200
    assert await status_of({"Origin": "http://localhost:9000", **local}) == 403
    assert await status_of({"Origin": "http://localhost", **local}) == 403


@pytest.mark.asyncio
async def test_a_request_with_neither_header_is_not_from_a_browser() -> None:
    assert await status_of({}) == 200
    assert await status_of(HOST) == 200


@pytest.mark.asyncio
async def test_a_trusted_origin_passes_by_either_header() -> None:
    trusted = ("https://app.test", "http://localhost:3000")
    # as the Origin of a request which says nothing else
    assert await status_of({"Origin": "https://app.test", **HOST}, trusted=trusted) == 200
    assert await status_of({"Origin": "https://APP.test", **HOST}, trusted=trusted) == 200
    assert await status_of({"Origin": "http://localhost:3000", **HOST}, trusted=trusted) == 200
    # and as the Origin of one which comes from another site
    cross = {"Sec-Fetch-Site": "cross-site", **HOST}
    assert await status_of({**cross, "Origin": "https://app.test"}, trusted=trusted) == 200
    assert await status_of({**cross, "Origin": "https://evil.test"}, trusted=trusted) == 403
    assert await status_of(cross, trusted=trusted) == 403
    # the same origin with another scheme or port is another one
    assert await status_of({**cross, "Origin": "http://app.test"}, trusted=trusted) == 403
    assert await status_of({"Origin": "https://app.test:8443", **HOST}, trusted=trusted) == 403
    assert await status_of({"Origin": "https://evil.test", **HOST}, trusted=trusted) == 403


@pytest.mark.parametrize(
    "origin",
    [
        "",
        "example.com",
        "//example.com",
        "https://",
        "https://example.com/",
        "https://example.com/path",
        "https://example.com?x=1",
        "https://example.com#top",
        "https://user@example.com",
        "ftp://example.com",
        "null",
        "https://example.com:abc",
        "https://example.com:0",
        "https://example.com:99999",
        "https://[::1",
        "https://x:08443",
        "https://x:",
        "https://x:65536",
        "https://x:-1",
        "https://a..b",
        "https://*.example.com",
        "https://999.1.1.1",
        "https://1.2.3",
        "https://01.2.3.4",
        "https://0x7f.0.0.1",
        "https://example.123",
        "https://1.2.3.4.",
        "http://[::ffff:1.2.3.4]",
        "http://[::1.2.3.4]",
        "http://[v1.a:b]",
        "https://.",
        "http://[0:0::1]",
        "http://[::1]x",
        "http://[::1]:",
        "http://[::1]:08000",
        "http://[::1%eth0]",
        "http://[::g]",
        "http://[::1]/",
        "https://example.com:443",
        "http://example.com:80",
        "https://bücher.example",
    ],
)
def test_a_malformed_trusted_origin_is_refused_when_the_middleware_is_made(origin: str) -> None:
    with pytest.raises(ValueError, match="trusted origin"):
        same_origin(trusted_origins=[origin])

    with pytest.raises(ValueError, match="trusted origin"):
        application(ServerContext(), origin_check=same_origin(trusted_origins=[origin]))


@pytest.mark.parametrize("origin", ["https://example.com:443", "http://example.com:80"])
def test_the_default_port_of_the_scheme_is_refused(origin: str) -> None:
    with pytest.raises(ValueError, match="default port"):
        same_origin(trusted_origins=[origin])


@pytest.mark.parametrize("origin", ["https://bücher.example", "https://例え.jp:8443"])
def test_a_host_which_is_not_ascii_is_refused(origin: str) -> None:
    with pytest.raises(ValueError, match="punycode"):
        same_origin(trusted_origins=[origin])


def test_well_formed_trusted_origins_are_accepted() -> None:
    same_origin()
    same_origin(
        trusted_origins=[
            "https://example.com",
            "http://localhost:8000",
            "https://[::1]:8443",
            "HTTP://Example.com",
            "https://example.com:8443",
            "http://example.com:443",
            "https://xn--bcher-kva.example",
        ]
    )


@pytest.mark.asyncio
async def test_a_refusal_is_an_error_page_for_a_page_and_a_toast_for_a_partial_request() -> None:
    status, headers, body = await ask(
        app_of(), "POST", "/act", headers={"Sec-Fetch-Site": "cross-site"}
    )
    content = body.decode()
    assert status == 403
    assert content.startswith("<!doctype html>")
    assert "Not allowed" in content
    assert "This request is not allowed." in content
    assert headers["cache-control"] == "no-store"
    assert "done" not in content

    status, headers, body = await ask(
        app_of(),
        "POST",
        "/act",
        headers={
            "Sec-Fetch-Site": "cross-site",
            "HX-Request": "true",
            "HX-Request-Type": "partial",
        },
    )
    assert status == 403
    assert headers["hx-reswap"] == "none"
    assert 'role="alert"' in body.decode()
    assert "<h1" not in body.decode()

    boosted = {"Sec-Fetch-Site": "cross-site", "HX-Request": "true", "HX-Boosted": "true"}
    status, headers, body = await ask(app_of(), "POST", "/act", headers=boosted)
    assert status == 403
    assert body.decode().startswith("<!doctype html>")


@pytest.mark.asyncio
async def test_a_refusal_is_written_in_the_texts_of_the_context() -> None:
    texts = Texts(errors=ErrorText(forbidden=ErrorWording(title="Zabronione", message="Odmowa.")))
    status, _, body = await ask(
        app_of(texts=texts), "POST", "/act", headers={"Sec-Fetch-Site": "cross-site"}
    )
    assert status == 403
    assert "Zabronione" in body.decode()
    assert "Odmowa." in body.decode()


@pytest.mark.asyncio
async def test_a_mounted_application_and_a_root_path_are_checked_alike() -> None:
    cross = {"Sec-Fetch-Site": "cross-site"}
    assert await status_of(cross, target="/app/act") == 403
    assert await status_of({"Sec-Fetch-Site": "same-origin"}, target="/app/act") == 200

    status, _, body = await ask(app_of(), "POST", "/app/act", headers=cross, root_path="/proxy")
    assert status == 403
    # the link leads to the start of the application behind the proxy
    assert 'href="/proxy/"' in body.decode()


@pytest.mark.asyncio
async def test_what_is_not_http_passes_untouched() -> None:
    seen: MutableSequence[str] = []

    async def inner(scope: Scope, receive: Receive, send: Send) -> None:
        seen.append(scope["type"])

    middleware = same_origin()
    wrapped = middleware.cls(inner, *middleware.args, **middleware.kwargs)

    async def receive() -> Message:
        raise AssertionError("not read")

    async def send(message: Message) -> None:
        raise AssertionError("nothing is sent")

    for kind in ("lifespan", "websocket"):
        # a method and the headers of a websocket are of no matter: nothing is checked
        await wrapped(
            {"type": kind, "method": "POST", "headers": [(b"origin", b"https://evil.test")]},
            receive,
            send,
        )

    assert seen == ["lifespan", "websocket"]


@pytest.mark.parametrize(
    ("origin", "reason"),
    [
        ("https://x:08443", "leading zeros"),
        ("https://x:", "decimal number"),
        ("https://x:65536", "from 1 to 65535"),
        ("https://a..b", "labels of letters"),
        ("https://*.example.com", "no wildcard"),
        ("https://1.2.3", "IPv4"),
        ("http://[0:0::1]", r"'\[::1\]'"),
        ("http://[::ffff:1.2.3.4]", r"'\[::ffff:102:304\]'"),
        ("http://[::1.2.3.4]", r"'\[::102:304\]'"),
        ("http://[::g]", "IPv6 address in brackets"),
        ("https://example.com:443", "default port"),
        ("https://bücher.example", "punycode"),
        ("https://example.com/", "no path"),
    ],
)
def test_the_error_of_a_trusted_origin_names_what_is_wrong(origin: str, reason: str) -> None:
    with pytest.raises(ValueError, match=reason):
        same_origin(trusted_origins=[origin])


@pytest.mark.asyncio
async def test_an_origin_a_browser_writes_is_trusted_as_written() -> None:
    trusted = (
        "http://[::1]:8000",
        "https://example.com:8443",
        "http://127.0.0.1:8000",
        "https://[2001:db8::1]",
        "https://Upper.EXAMPLE.com",
        "http://[::ffff:102:304]",
        "https://my_app.example",
        "https://example.com.",
        "https://-a.example",
        "https://a-.example",
    )
    cross = {"Sec-Fetch-Site": "cross-site"}
    for origin in (
        "http://[::1]:8000",
        "https://example.com:8443",
        "http://127.0.0.1:8000",
        "https://[2001:db8::1]",
        "https://upper.example.com",
        "https://UPPER.example.com",
        "http://[::ffff:102:304]",
        "https://my_app.example",
        "https://example.com.",
        "https://-a.example",
        "https://a-.example",
    ):
        assert await status_of({**cross, "Origin": origin}, trusted=trusted) == 200

    assert await status_of({**cross, "Origin": "http://[::1]:9000"}, trusted=trusted) == 403
