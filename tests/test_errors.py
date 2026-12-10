from collections.abc import Mapping

import pytest
from haiway import ValidationError
from haiway.starlette import ServerContext
from starlette.applications import Starlette
from starlette.exceptions import HTTPException
from starlette.requests import Request
from starlette.responses import PlainTextResponse, Response
from starlette.routing import Mount, Route

from paive import (
    ErrorText,
    ErrorWording,
    Texts,
    _errors,  # pyright: ignore[reportPrivateUsage]
    application,
    error_handlers,
    error_response,
    read_body,
    refusal,
    server_error,
)
from paive import serving as serving_module
from tests._asgi import ask, request_of

PLAIN: Mapping[str, str] = {}
BOOSTED: Mapping[str, str] = {"HX-Request": "true", "HX-Boosted": "true"}
FULL: Mapping[str, str] = {
    "HX-Request": "true",
    "HX-Request-Type": "full",
    "HX-Target": "body",
}
FULL_WITH_ID: Mapping[str, str] = {**FULL, "HX-Target": "body#shell"}
# ``hx-select`` makes htmx say "full" for a target which is not the body
SELECTED: Mapping[str, str] = {**FULL, "HX-Target": "div#panel"}
SELECTED_WITHOUT_TARGET: Mapping[str, str] = {"HX-Request": "true", "HX-Request-Type": "full"}
SELECTED_SOMETHING_BODY_LIKE: Mapping[str, str] = {**FULL, "HX-Target": "bodyguard#x"}
BOOSTED_PARTIAL: Mapping[str, str] = {**BOOSTED, "HX-Request-Type": "partial", "HX-Target": "div"}
PARTIAL: Mapping[str, str] = {"HX-Request": "true", "HX-Request-Type": "partial"}
# htmx 4 says so for every request; one which is not boosted and not full is a part of a page
PLAIN_HTMX: Mapping[str, str] = {"HX-Request": "true"}

SECRET = "the secret of the failure"


async def home(request: Request) -> Response:
    return PlainTextResponse("home")


async def only_post(request: Request) -> Response:
    return PlainTextResponse("posted")


async def boom(request: Request) -> Response:
    raise RuntimeError(SECRET)


async def big(request: Request) -> Response:
    if await read_body(request, limit=3) is None:
        return error_response(request, 413)

    return PlainTextResponse("small")


async def read_all(request: Request) -> Response:
    return PlainTextResponse(str(len(await request.body())))


async def worded(request: Request) -> Response:
    return error_response(request, 422, text="The title is too long.")


async def teapot(request: Request) -> Response:
    raise HTTPException(418, detail=SECRET, headers={"X-Extra": "kept"})


async def not_modified(request: Request) -> Response:
    raise HTTPException(304)


def app_of(*texts: Texts, **extra: object) -> Starlette:
    return application(
        ServerContext(*texts),
        routes=[
            Route("/", home),
            Route("/post", only_post, methods=["POST"]),
            Route("/boom", boom),
            Route("/big", big, methods=["POST"]),
            Route("/limited", read_all, methods=["POST"], max_body_size=3),
            Route("/worded", worded),
            Route("/teapot", teapot),
            Route("/modified", not_modified),
        ],
        debug=False,
        **extra,
    )


def is_page(status: int, headers: Mapping[str, str], content: str, *, code: int) -> bool:
    return (
        status == code
        and headers["content-type"].startswith("text/html")
        and content.startswith("<!doctype html>")
        and "<h1" in content
        and "toast" in content
    )


def is_toast(status: int, headers: Mapping[str, str], content: str, *, code: int) -> bool:
    return (
        status == code
        and headers.get("hx-reswap") == "none"
        and 'role="alert"' in content
        and "<h1" not in content
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("headers", [PLAIN, BOOSTED, BOOSTED_PARTIAL, FULL, FULL_WITH_ID])
async def test_a_request_for_a_page_is_answered_with_an_error_page(
    headers: Mapping[str, str],
) -> None:
    status, answered, body = await ask(app_of(), "GET", "/missing", headers=headers)
    content = body.decode()
    assert is_page(status, answered, content, code=404)
    assert "Page not found" in content
    assert "There is nothing at this address." in content
    assert 'href="/"' in content
    assert "Back to the start" in content
    assert "hx-reswap" not in answered


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "headers",
    [
        PLAIN_HTMX,
        PARTIAL,
        SELECTED,
        SELECTED_WITHOUT_TARGET,
        SELECTED_SOMETHING_BODY_LIKE,
    ],
)
async def test_a_partial_request_of_htmx_is_answered_with_a_toast(
    headers: Mapping[str, str],
) -> None:
    status, answered, body = await ask(app_of(), "GET", "/missing", headers=headers)
    content = body.decode()
    assert is_toast(status, answered, content, code=404)
    assert "There is nothing at this address." in content
    assert "Page not found" not in content


@pytest.mark.asyncio
async def test_a_method_not_allowed_keeps_the_allow_header() -> None:
    status, answered, body = await ask(app_of(), "GET", "/post")
    assert is_page(status, answered, body.decode(), code=405)
    assert answered["allow"] == "POST"
    assert "Not supported" in body.decode()

    status, answered, body = await ask(app_of(), "GET", "/post", headers=PARTIAL)
    assert is_toast(status, answered, body.decode(), code=405)
    assert answered["allow"] == "POST"


@pytest.mark.asyncio
async def test_the_headers_of_an_exception_are_kept_and_its_detail_is_not_shown() -> None:
    status, answered, body = await ask(app_of(), "GET", "/teapot")
    assert is_page(status, answered, body.decode(), code=418)
    assert answered["x-extra"] == "kept"
    assert "Request not accepted" in body.decode()
    assert SECRET not in body.decode()


@pytest.mark.asyncio
async def test_a_status_without_a_body_is_answered_without_one() -> None:
    status, answered, body = await ask(app_of(), "GET", "/modified")
    assert status == 304
    assert body == b""
    assert "content-type" not in answered


@pytest.mark.asyncio
async def test_a_body_over_the_limit_is_a_413_page_or_toast() -> None:
    status, answered, body = await ask(app_of(), "POST", "/big", body=b"too large")
    assert is_page(status, answered, body.decode(), code=413)
    assert "What was sent is too large." in body.decode()

    status, answered, body = await ask(app_of(), "POST", "/big", body=b"too large", headers=PARTIAL)
    assert is_toast(status, answered, body.decode(), code=413)

    status, _, body = await ask(app_of(), "POST", "/big", body=b"ok")
    assert (status, body) == (200, b"small")


@pytest.mark.asyncio
async def test_a_body_over_the_limit_of_a_route_is_a_413_page_or_toast() -> None:
    status, answered, body = await ask(app_of(), "POST", "/limited", body=b"too large")
    assert is_page(status, answered, body.decode(), code=413)
    assert "What was sent is too large." in body.decode()
    assert "max_body_size" not in body.decode()

    status, answered, body = await ask(
        app_of(), "POST", "/limited", body=b"toolarge", headers=PARTIAL
    )
    assert is_toast(status, answered, body.decode(), code=413)
    assert answered["cache-control"] == "no-store"


@pytest.mark.asyncio
async def test_a_text_of_the_failure_replaces_the_message() -> None:
    status, answered, body = await ask(app_of(), "GET", "/worded")
    assert is_page(status, answered, body.decode(), code=422)
    assert "The title is too long." in body.decode()
    assert "The request could not be handled." not in body.decode()

    status, answered, body = await ask(app_of(), "GET", "/worded", headers=PARTIAL)
    assert is_toast(status, answered, body.decode(), code=422)
    assert "The title is too long." in body.decode()


@pytest.mark.asyncio
@pytest.mark.parametrize("headers", [PLAIN, PARTIAL])
async def test_an_unhandled_failure_is_a_500_which_does_not_show_it(
    headers: Mapping[str, str],
) -> None:
    status, answered, body = await ask(
        app_of(), "GET", "/boom", headers=headers, failure=RuntimeError
    )
    content = body.decode()
    assert SECRET not in content
    assert "RuntimeError" not in content
    assert "Traceback" not in content
    assert "The server could not handle the request." in content
    check = is_toast if headers is PARTIAL else is_page
    assert check(status, answered, content, code=500)


@pytest.mark.asyncio
async def test_a_failing_error_page_falls_back_to_plain_text(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def broken(request: Request, status_code: int, /, *, text: str | None = None) -> Response:
        raise ValueError("the page cannot be written")

    monkeypatch.setattr(_errors, "error_response", broken)
    status, answered, body = await ask(app_of(), "GET", "/boom", failure=RuntimeError)
    assert status == 500
    assert answered["content-type"].startswith("text/plain")
    assert body == b"Internal Server Error"
    assert answered["cache-control"] == "no-store"
    assert answered["x-content-type-options"] == "nosniff"
    assert SECRET not in body.decode()
    assert "the page cannot be written" not in body.decode()


@pytest.mark.asyncio
async def test_the_texts_of_the_context_are_the_words_of_the_answers() -> None:
    texts = Texts(
        errors=ErrorText(
            not_found=ErrorWording(title="Nie znaleziono", message="Nic tu nie ma."),
            server_error=ErrorWording(title="Błąd", message="Coś poszło nie tak."),
            home_label="Do początku",
        )
    )
    status, answered, body = await ask(app_of(texts), "GET", "/missing")
    content = body.decode()
    assert is_page(status, answered, content, code=404)
    assert "Nie znaleziono" in content
    assert "Nic tu nie ma." in content
    assert "Do początku" in content
    assert "Page not found" not in content

    status, _, body = await ask(app_of(texts), "GET", "/missing", headers=PARTIAL)
    assert "Nic tu nie ma." in body.decode()

    _, _, body = await ask(app_of(texts), "GET", "/boom", failure=RuntimeError)
    assert "Coś poszło nie tak." in body.decode()
    # the words of a failure which has none of its own are still the defaults
    _, _, body = await ask(app_of(texts), "GET", "/post")
    assert "This address does not take this kind of request." in body.decode()


@pytest.mark.asyncio
async def test_an_error_page_is_in_the_language_of_the_texts() -> None:
    texts = Texts(lang="pl")
    _, _, body = await ask(app_of(texts), "GET", "/missing")
    assert '<html lang="pl"' in body.decode()

    _, _, body = await ask(app_of(), "GET", "/missing")
    assert '<html lang="en"' in body.decode()


def test_the_language_of_the_texts_is_a_language_tag() -> None:
    assert Texts(lang="pt-BR").lang == "pt-BR"
    for bad in ("", " ", "e", "english language", "pl_PL", '"><script>'):
        with pytest.raises(ValidationError, match="lang"):
            Texts(lang=bad)


def test_a_text_of_the_errors_is_not_blank() -> None:
    for part in ("title", "message"):
        with pytest.raises(ValidationError, match=part):
            ErrorWording(**{"title": "x", "message": "x", part: " "})

    with pytest.raises(ValidationError, match="home_label"):
        ErrorText(home_label=" ")


@pytest.mark.asyncio
async def test_the_start_of_the_application_is_its_mount_base() -> None:
    _, _, body = await ask(app_of(), "GET", "/missing", root_path="/proxy")
    assert 'href="/proxy/"' in body.decode()

    mounted = application(
        ServerContext(),
        routes=[Mount("/app", routes=[Route("/", home)])],
        debug=False,
    )
    # the start of the router which did not find the address, not of the site
    _, _, body = await ask(mounted, "GET", "/app/missing")
    assert 'href="/app/"' in body.decode()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("prefix", "target", "failure", "code"),
    [
        ("", "/boom", RuntimeError, 500),
        ("/app", "/app/boom", RuntimeError, 500),
        ("/app", "/app/missing", None, 404),
    ],
)
async def test_an_error_page_links_the_assets_below_the_mount_which_failed(
    prefix: str, target: str, failure: type[Exception] | None, code: int
) -> None:
    # a 500 is answered above the routing middleware: the base is the one of the failed request
    routes = [Route("/", home), Route("/boom", boom)]
    mounted = application(
        ServerContext(),
        routes=[Mount(prefix, routes=routes)] if prefix else routes,
        debug=False,
    )
    status, headers, body = await ask(mounted, "GET", target, failure=failure)
    content = body.decode()
    assert is_page(status, headers, content, code=code)
    assert f'href="{prefix}/assets/paive.css?v=' in content
    assert f'src="{prefix}/assets/paive.js?v=' in content


@pytest.mark.asyncio
@pytest.mark.parametrize("code", [403, 404, 405, 413, 418, 500, 503])
async def test_every_answer_is_never_cached(code: int) -> None:
    for headers in (PLAIN, PARTIAL):
        request = request_of(headers=headers)
        response = error_response(request, code)
        assert response.status_code == code
        assert response.headers["cache-control"] == "no-store"
        assert response.headers["x-content-type-options"] == "nosniff"


def test_a_refusal_is_an_error_toast_which_swaps_nothing() -> None:
    response = refusal("No such task.", status_code=404)
    assert response.status_code == 404
    assert response.headers["hx-reswap"] == "none"
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert b"No such task." in bytes(response.body)
    assert b'role="alert"' in bytes(response.body)


def test_a_status_which_is_no_error_is_refused() -> None:
    request = request_of()
    for code in (200, 302, 399, 600):
        with pytest.raises(ValueError, match="not the status of an error"):
            error_response(request, code)


@pytest.mark.asyncio
async def test_the_handlers_are_those_of_http_exceptions_only() -> None:
    handlers = error_handlers()
    assert set(handlers) == {HTTPException}
    assert Exception not in handlers
    assert 500 not in handlers
    # the handler is only given the exception of its class, anything else is raised again
    request = request_of()
    with pytest.raises(RuntimeError, match="other"):
        await handlers[HTTPException](request, RuntimeError("other"))


@pytest.mark.asyncio
async def test_the_error_names_are_public_from_paive_and_its_serving_module() -> None:
    for name in ("error_handlers", "error_response", "refusal", "server_error"):
        assert getattr(serving_module, name) is globals()[name]
        assert name in serving_module.__all__

    assert server_error is serving_module.server_error


@pytest.mark.asyncio
async def test_the_debugging_response_stays_while_debug_is_on() -> None:
    app = application(ServerContext(), routes=[Route("/boom", boom)], debug=True)
    status, _, body = await ask(
        app, "GET", "/boom", headers={"Accept": "text/plain"}, failure=RuntimeError
    )
    assert status == 500
    assert "RuntimeError" in body.decode()


@pytest.mark.asyncio
async def test_the_default_hides_the_exception() -> None:
    app = application(ServerContext(), routes=[Route("/boom", boom)])
    status, _, body = await ask(
        app, "GET", "/boom", headers={"Accept": "text/plain"}, failure=RuntimeError
    )
    assert status == 500
    assert "RuntimeError" not in body.decode()
    assert SECRET not in body.decode()
    assert "Something went wrong" in body.decode()
