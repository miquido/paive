import inspect
import re
from collections.abc import AsyncGenerator, AsyncIterator, MutableSequence, Sequence
from contextlib import asynccontextmanager

import pytest
from haiway import ContextMissing, ctx
from haiway.starlette import ServerContext
from starlette.applications import Starlette
from starlette.exceptions import HTTPException
from starlette.middleware import Middleware
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import JSONResponse, PlainTextResponse, Response
from starlette.routing import Mount, Route

from paive import (
    Action,
    Branding,
    Endpoint,
    SameOrigin,
    Texts,
    address,
    application,
    fragment_response,
    page,
    routing,
    same_origin,
    shared_routes,
    ui,
    update,
    view,
)
from paive._origin import SameOriginMiddleware
from paive.markup import Child, Node, Styles, htmx
from tests._asgi import ask, call

CROSS = {"Sec-Fetch-Site": "cross-site"}


async def act(request: Request) -> Response:
    return PlainTextResponse("done")


async def item(request: Request) -> Response:
    return PlainTextResponse("item")


async def links(request: Request) -> Response:
    return fragment_response(
        ui.vstack(ui.link("act", href=act), ui.link("item", href=Endpoint(item, number=7)))
    )


async def boom(request: Request) -> Response:
    raise RuntimeError("failure")


async def forbid(request: Request) -> Response:
    raise HTTPException(403)


def routes_of() -> Sequence[Route]:
    return [
        Route("/links", links),
        Route("/act", act, methods=["GET", "POST"]),
        Route("/items/{number:int}", item),
        Route("/boom", boom),
        Route("/forbid", forbid),
    ]


# a context is prepared by one lifespan only, so each request is made to an application of its own


@pytest.mark.asyncio
async def test_handlers_resolve_to_addresses() -> None:
    app = application(ServerContext(), routes=routes_of())
    status, _, body = await ask(app, "GET", "/links")
    assert status == 200
    assert 'href="/act"' in body.decode()
    assert 'href="/items/7"' in body.decode()


@pytest.mark.asyncio
async def test_the_shared_assets_are_served_after_the_routes_of_the_application() -> None:
    app = application(ServerContext(), routes=routes_of())
    status, headers, _ = await ask(app, "GET", "/assets/paive.css")
    assert status == 200
    assert headers["content-type"].startswith("text/css")
    status, headers, _ = await ask(
        application(ServerContext(), routes=routes_of()), "GET", "/assets/paive.js"
    )
    assert status == 200
    assert "javascript" in headers["content-type"]
    # the routes of the application come first
    paths = [route.path for route in app.routes if isinstance(route, Route)]
    assert paths[:5] == ["/links", "/act", "/items/{number:int}", "/boom", "/forbid"]
    assert len(app.routes) == 5 + len(shared_routes())


@pytest.mark.asyncio
async def test_the_origin_is_checked_unless_it_is_given_up() -> None:
    status, _, _ = await ask(
        application(ServerContext(), routes=routes_of()), "POST", "/act", headers=CROSS
    )
    assert status == 403
    status, _, _ = await ask(application(ServerContext(), routes=routes_of()), "POST", "/act")
    assert status == 200

    unchecked = application(ServerContext(), routes=routes_of(), origin_check=None)
    status, _, body = await ask(unchecked, "POST", "/act", headers=CROSS)
    assert (status, body) == (200, b"done")


@pytest.mark.asyncio
async def test_a_trusted_origin_passes() -> None:
    for origin, expected in (("https://app.test", 200), ("https://evil.test", 403)):
        app = application(
            ServerContext(),
            routes=routes_of(),
            origin_check=same_origin(trusted_origins=["https://app.test"]),
        )
        status, _, _ = await ask(app, "POST", "/act", headers={**CROSS, "Origin": origin})
        assert status == expected


@pytest.mark.asyncio
async def test_the_middleware_of_the_application_runs_after_the_ones_of_paive() -> None:
    order: MutableSequence[str] = []

    class Mark(BaseHTTPMiddleware):
        async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
            # within the context of the request, and after the routing and the origin check
            order.append(f"mark {address(act)}")
            return await call_next(request)

    for headers in ({}, CROSS):
        app = application(ServerContext(), routes=routes_of(), middleware=[Middleware(Mark)])
        await ask(app, "POST", "/act", headers=headers)

    # the refused request never reaches it
    assert order == ["mark /act"]


@pytest.mark.asyncio
async def test_paive_answers_are_the_default_errors() -> None:

    def made() -> Starlette:
        return application(ServerContext(), routes=routes_of(), debug=False)

    status, _, body = await ask(made(), "GET", "/missing")
    assert status == 404
    assert "Page not found" in body.decode()

    status, _, body = await ask(made(), "GET", "/forbid")
    assert status == 403
    assert "Not allowed" in body.decode()

    status, headers, body = await ask(made(), "GET", "/boom", failure=RuntimeError)
    assert status == 500
    assert "Something went wrong" in body.decode()
    assert "failure" not in body.decode()
    assert headers["cache-control"] == "no-store"


@pytest.mark.asyncio
async def test_the_exception_handlers_of_the_application_are_merged_and_win() -> None:
    async def only_not_found(request: Request, exc: Exception) -> Response:
        return PlainTextResponse("own", status_code=getattr(exc, "status_code", 500))

    async def on_value(request: Request, exc: Exception) -> Response:
        return PlainTextResponse("value", status_code=400)

    async def fail(request: Request) -> Response:
        raise ValueError("bad")

    def made() -> Starlette:
        return application(
            ServerContext(),
            routes=[*routes_of(), Route("/value", fail)],
            exception_handlers={HTTPException: only_not_found, ValueError: on_value},
            debug=False,
        )

    # the one of the application replaces that of paive for HTTPException
    status, _, body = await ask(made(), "GET", "/missing")
    assert (status, body) == (404, b"own")
    # one for another exception is added to it
    status, _, body = await ask(made(), "GET", "/value")
    assert (status, body) == (400, b"value")
    # and the 500 is still paive's
    status, _, body = await ask(made(), "GET", "/boom", failure=RuntimeError)
    assert status == 500
    assert "Something went wrong" in body.decode()

    # with none given, that of paive stays
    plain = application(ServerContext(), routes=routes_of(), exception_handlers=None, debug=False)
    status, _, body = await ask(plain, "GET", "/missing")
    assert "Page not found" in body.decode()


@pytest.mark.asyncio
async def test_a_given_exception_handler_replaces_the_one_of_paive() -> None:
    async def own(request: Request, exc: Exception) -> Response:
        return PlainTextResponse(f"own {type(exc).__name__} {ctx.state(Texts).table_empty}", 500)

    app = application(ServerContext(), routes=routes_of(), exception_handler=own, debug=False)
    status, _, body = await ask(app, "GET", "/boom", failure=RuntimeError)
    assert status == 500
    assert body == b"own RuntimeError Nothing to show."


def test_the_rest_is_given_to_starlette() -> None:
    app = application(ServerContext(), routes=routes_of(), debug=False)
    assert app.debug is False
    assert application(ServerContext(), debug=True).debug is True
    # not given, it is off: Haiway would turn it on
    assert application(ServerContext(), routes=routes_of()).debug is False


def test_an_application_without_a_context_is_made() -> None:
    assert application().routes


def test_the_origin_check_is_a_starlette_middleware_which_is_a_same_origin() -> None:
    check = same_origin(trusted_origins=["https://a.test"])
    assert isinstance(check, SameOrigin)
    assert isinstance(check, Middleware)
    assert check.kwargs == {"trusted": frozenset({"https://a.test"})}


def test_the_origin_check_is_a_same_origin_or_none() -> None:
    async def other(request: Request) -> Response:
        return PlainTextResponse("x")

    with pytest.raises(ValueError, match="origin_check"):
        application(ServerContext(), origin_check=routing())  # pyright: ignore[reportArgumentType]

    with pytest.raises(ValueError, match="origin_check"):
        application(
            ServerContext(),
            origin_check=Middleware(BaseHTTPMiddleware, dispatch=other),  # pyright: ignore[reportArgumentType]
        )

    # the plain specification of the same class is no SameOrigin either
    with pytest.raises(ValueError, match="origin_check"):
        application(
            ServerContext(),
            origin_check=Middleware(SameOriginMiddleware, trusted=frozenset()),  # pyright: ignore[reportArgumentType]
        )


def test_what_a_same_origin_holds_cannot_be_changed() -> None:
    check = same_origin(trusted_origins=["https://a.test"])
    with pytest.raises(TypeError):
        check.kwargs["trusted"] = frozenset({"https://evil.test"})  # pyright: ignore[reportIndexIssue]

    default = inspect.signature(application).parameters["origin_check"].default
    with pytest.raises(TypeError):
        default.kwargs["trusted"] = frozenset({"https://evil.test"})


def test_the_same_origin_middleware_is_not_given_twice() -> None:
    with pytest.raises(ValueError, match="same_origin"):
        application(ServerContext(), middleware=[same_origin()])

    with pytest.raises(ValueError, match="same_origin"):
        application(ServerContext(), middleware=[same_origin(trusted_origins=["https://a.test"])])

    # the plain specification of the same class
    with pytest.raises(ValueError, match="same_origin"):
        application(
            ServerContext(),
            middleware=[Middleware(SameOriginMiddleware, trusted=frozenset())],
        )


@pytest.mark.asyncio
async def test_the_default_origin_check_is_shared_between_applications_without_state() -> None:
    default = inspect.signature(application).parameters["origin_check"].default
    assert isinstance(default, Middleware)
    # a Middleware is a specification: a class, its arguments - a frozen set of origins here
    assert default.args == ()
    assert default.kwargs == {"trusted": frozenset()}
    for _ in range(2):
        status, _, _ = await ask(
            application(ServerContext(), routes=routes_of()), "POST", "/act", headers=CROSS
        )
        assert status == 403


def test_exception_handlers_of_exception_and_500_are_refused() -> None:
    async def own(request: Request, exc: Exception) -> Response:
        return PlainTextResponse("own")

    for key in (Exception, 500):
        with pytest.raises(ValueError, match="exception_handler"):
            application(ServerContext(), exception_handlers={key: own})

    # another exception class is the application's to handle
    assert application(ServerContext(), exception_handlers={ValueError: own}, debug=False)


def test_a_lifespan_is_refused() -> None:
    @asynccontextmanager
    async def lifespan(app: Starlette) -> AsyncIterator[None]:
        yield

    with pytest.raises(ValueError, match="ServerContext"):
        application(ServerContext(), lifespan=lifespan)


def test_the_routing_middleware_is_not_given_twice() -> None:
    with pytest.raises(ValueError, match="routing"):
        application(ServerContext(), routes=routes_of(), middleware=[routing()])


def test_the_shared_routes_are_not_given_twice() -> None:
    with pytest.raises(ValueError, match=r"shared_routes\(\)"):
        application(ServerContext(), routes=[*routes_of(), *shared_routes()])

    only_one = next(route for route in shared_routes() if isinstance(route, Route))
    with pytest.raises(ValueError, match="shared_routes"):
        application(ServerContext(), routes=[only_one])


# a whole application mounted under a prefix of a host server with routes and a lifespan of its own

BOX = htmx.style(border="3px dashed var(--pv-accent)")
SAME_SITE = {"Origin": "http://test", "Sec-Fetch-Site": "same-origin", "HX-Request": "true"}
CROSS_SITE = {"Origin": "http://evil.example", "Sec-Fetch-Site": "cross-site", "HX-Request": "true"}


@view
def greeting(*content: Child) -> Node:
    return ui.section(*content, title="Greeting")


async def greet(request: Request) -> Response:
    return update(greeting(ui.message("Hello from the server.", tone="success")))


async def home(request: Request) -> Response:
    return page(
        request,
        "Hello",
        htmx.div(
            ui.card(greeting(ui.text("none")), ui.button("Greet", Action(endpoint=greet))),
            css=BOX,
        ),
    )


async def health(request: Request) -> Response:
    return JSONResponse({"ok": True})


def inner_of() -> Starlette:
    return application(
        ServerContext(Branding(variables={"--pv-accent": "#0a7"}), Styles.of(BOX)),
        routes=(Route("/", home), Route("/greet", greet, methods=["POST"])),
    )


def host_of(events: MutableSequence[str]) -> Starlette:
    inner = inner_of()

    @asynccontextmanager
    async def lifespan(app: Starlette) -> AsyncGenerator[None]:
        events.append("start")
        async with inner.router.lifespan_context(inner):
            yield

        events.append("stop")

    return Starlette(
        routes=[Route("/api/health", health), Mount("/ui", app=inner)], lifespan=lifespan
    )


@pytest.mark.asyncio
async def test_a_mounted_application_serves_its_page_and_assets_under_the_prefix() -> None:
    host = host_of([])
    async with host.router.lifespan_context(host):
        status, headers, body = await call(host, "GET", "/ui/")
        assert status == 200
        assert headers["content-type"].startswith("text/html")
        html = body.decode()
        assert re.search(r"/ui/assets/paive\.css\?v=", html)
        assert re.search(r"/ui/assets/paive\.js\?v=", html)
        assert 'hx-post="/ui/greet"' in html

        css_link = re.search(r'(/ui/assets/paive\.css\?v=[^"]+)', html)
        js_link = re.search(r'(/ui/assets/paive\.js\?v=[^"]+)', html)
        assert css_link is not None
        assert js_link is not None
        status, headers, body = await call(host, "GET", css_link.group(1))
        assert status == 200
        assert headers["content-type"].startswith("text/css")
        css = body.decode()
        assert "#0a7" in css
        assert "dashed" in css

        font = re.search(r'url\("(fonts/[^"]+)"\)', css)
        assert font is not None
        status, _, content = await call(host, "GET", f"/ui/assets/{font.group(1)}")
        assert status == 200
        assert content

        status, headers, _ = await call(host, "GET", js_link.group(1))
        assert status == 200
        assert "javascript" in headers["content-type"]


@pytest.mark.asyncio
async def test_a_mounted_application_answers_actions_and_refuses_cross_site_ones() -> None:
    host = host_of([])
    async with host.router.lifespan_context(host):
        status, _, body = await call(host, "POST", "/ui/greet", headers=SAME_SITE)
        assert status == 200
        assert "<hx-partial" in body.decode()
        assert "Hello from the server." in body.decode()

        status, _, _ = await call(host, "POST", "/ui/greet", headers=CROSS_SITE)
        assert status == 403

        status, headers, body = await call(host, "GET", "/ui/missing")
        assert status == 404
        assert headers["content-type"].startswith("text/html")
        assert "Page not found" in body.decode()


@pytest.mark.asyncio
async def test_a_mounted_application_leaves_the_routes_of_the_host_alone() -> None:
    events: MutableSequence[str] = []
    host = host_of(events)
    async with host.router.lifespan_context(host):
        assert events == ["start"]
        status, headers, body = await call(host, "GET", "/api/health")
        assert (status, body) == (200, b'{"ok":true}')
        assert headers["content-type"] == "application/json"

        status, headers, body = await call(host, "GET", "/api/missing")
        assert status == 404
        assert not headers["content-type"].startswith("text/html")
        assert "pv-" not in body.decode()

        # the origin check of paive does not run for the routes of the host
        status, _, _ = await call(host, "POST", "/api/health", headers=CROSS_SITE)
        assert status == 405

    assert events == ["start", "stop"]


@pytest.mark.asyncio
async def test_a_mounted_application_needs_its_lifespan_to_be_run_by_the_host() -> None:
    host = Starlette(routes=[Mount("/ui", app=inner_of())])
    async with host.router.lifespan_context(host):
        with pytest.raises(ContextMissing, match=r"ServerContext\.lifespan"):
            await call(host, "GET", "/ui/")
