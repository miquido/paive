from collections.abc import AsyncIterator, Awaitable, Callable, Mapping, MutableSequence, Sequence
from contextlib import AsyncExitStack
from typing import Any

import pytest
import pytest_asyncio
from haiway import ctx
from haiway.starlette import ServerContext, application
from haiway.starlette.middleware import ContextMiddleware
from starlette.applications import Starlette
from starlette.endpoints import HTTPEndpoint
from starlette.requests import Request
from starlette.responses import PlainTextResponse, Response
from starlette.routing import BaseRoute, Mount, Route
from starlette.types import ASGIApp

from paive import Action, Address, Branding, Endpoint, Target, address, routing
from paive._routing import _RoutingMiddleware  # pyright: ignore[reportPrivateUsage]
from paive.components import BulkAction, Selection, Suggestions, ui
from paive.markup import MarkupError, Trigger, check_url, render
from tests._asgi import call


async def plain(request: Request) -> Response:
    return PlainTextResponse("plain")


async def item(request: Request) -> Response:
    return PlainTextResponse("item")


async def tag(request: Request) -> Response:
    return PlainTextResponse("tag")


async def files(request: Request) -> Response:
    return PlainTextResponse("files")


async def twin(request: Request) -> Response:
    return PlainTextResponse("twin")


async def lone(request: Request) -> Response:
    return PlainTextResponse("lone")


async def create(request: Request) -> Response:
    return PlainTextResponse("create")


async def both(request: Request) -> Response:
    return PlainTextResponse("both")


async def split(request: Request) -> Response:
    return PlainTextResponse("split")


async def clash(request: Request) -> Response:
    return PlainTextResponse("clash")


async def wrapped(request: Request) -> Response:
    return PlainTextResponse("wrapped")


async def unrouted(request: Request) -> Response:
    return PlainTextResponse("unrouted")


async def searched(request: Request) -> Response:
    return PlainTextResponse("searched")


class Classy(HTTPEndpoint):
    async def get(self, request: Request) -> Response:
        return PlainTextResponse("classy")


type Plain = Callable[[Request], Awaitable[Response]]


def guard(handler: Plain) -> Plain:
    async def guarded(request: Request) -> Response:
        return await handler(request)

    return guarded


# what the probe resolves, by the name given in the query of the request
CASES: Mapping[str, Address] = {
    "plain": plain,
    "item": Endpoint(item, task_id=7),
    "item_query": Endpoint(item, task_id=7, query={"tab": "history", "page": 2}),
    "item_negative": Endpoint(item, task_id=-1),
    "item_none": item,
    "item_wrong": Endpoint(item, other=1),
    "item_extra": Endpoint(item, task_id=1, other=1),
    "tag": Endpoint(tag, name="a/b?c#d"),
    "files": Endpoint(files, path="docs/a b.txt"),
    "twin_one": Endpoint(twin, one="x"),
    "twin_two": Endpoint(twin, one="x", two="y"),
    "twin_none": twin,
    "text": "/already/text",
    "unrouted": unrouted,
    "wrapped": wrapped,
    "searched": Endpoint(searched, query={"q": "a&b=c"}),
    "lone": lone,
    "clash": clash,
    "clash_task": Endpoint(clash, task_id=1),
}


async def probe(request: Request) -> Response:
    name: str = request.query_params["case"]
    try:
        return PlainTextResponse(address(CASES[name]))

    except MarkupError as error:
        return PlainTextResponse(f"ERROR {error}", status_code=500)


async def methods(request: Request) -> Response:
    # the address and the method of an Action, or why it is refused
    name: str = request.query_params["case"]
    chosen: str | None = request.query_params.get("method")
    try:
        method: Any = chosen
        action = Action(endpoint=METHOD_CASES[name], method=method)
        endpoint, verb = action.request()
        return PlainTextResponse(f"{verb} {endpoint}")

    except MarkupError as error:
        return PlainTextResponse(f"ERROR {error}", status_code=500)


METHOD_CASES: Mapping[str, Address] = {
    "get": plain,
    "post": create,
    "both": both,
    "class": Classy,
    "split": split,
    "item": Endpoint(item, task_id=3),
    "unrouted": unrouted,
}


async def suggesting(request: Request) -> Response:
    name: str = request.query_params["case"]
    try:
        suggestions = Suggestions(endpoint=METHOD_CASES[name])
        html = render(ui.combobox("C", name="c", suggestions=suggestions))
        return PlainTextResponse(html)

    except MarkupError as error:
        return PlainTextResponse(f"ERROR {error}", status_code=500)


def _routes() -> Sequence[BaseRoute]:
    return (
        Route("/probe", probe),
        Route("/methods", methods),
        Route("/suggesting", suggesting),
        Route("/plain", plain),
        Route("/items/{task_id:int}", item),
        Route("/tags/{name}", tag),
        Route("/files/{path:path}", files),
        Route("/twin/{one}", twin),
        Route("/twin/{one}/{two}", twin),
        Route("/lone", lone),
        Route("/search", searched),
        Route("/wrapped", guard(wrapped)),
        Route("/clash", clash),
        Route("/also/clash", clash),
        Route("/clash/{task_id:int}", clash),
        Route("/create", create, methods=["POST"]),
        Route("/both", both, methods=["GET", "POST"]),
        Route("/split", split, methods=["GET"]),
        Route("/split", split, methods=["DELETE"]),
        Route("/classy", Classy),
    )


type Serve = Callable[..., Awaitable[Starlette]]


@pytest_asyncio.fixture
async def serve() -> AsyncIterator[Serve]:
    # an application of haiway with its lifespan started, for as long as the test runs
    async with AsyncExitStack() as stack:

        async def serving(
            *, routes: Sequence[BaseRoute] | None = None, middleware: bool = True
        ) -> Starlette:
            app = application(
                ServerContext(),
                routes=routes if routes is not None else _routes(),
                middleware=(routing(),) if middleware else (),
            )
            await stack.enter_async_context(app.router.lifespan_context(app))
            return app

        yield serving


async def resolved(app: ASGIApp, case: str, *, prefix: str = "", root_path: str = "") -> str:
    status, _, content = await call(
        app, "GET", f"{root_path}{prefix}/probe?case={case}", root_path=root_path
    )
    text: str = content.decode()
    assert status == 200, text
    return text


async def refused(app: ASGIApp, case: str, *, prefix: str = "") -> str:
    status, _, content = await call(app, "GET", f"{prefix}/probe?case={case}")
    text: str = content.decode()
    assert status == 500
    assert text.startswith("ERROR ")
    return text


@pytest.mark.asyncio
async def test_a_handler_is_resolved_to_the_path_of_its_route(serve: Serve) -> None:
    app = await serve()
    assert await resolved(app, "plain") == "/plain"
    assert await resolved(app, "item") == "/items/7"
    assert await resolved(app, "text") == "/already/text"
    assert address("/anything") == "/anything"


@pytest.mark.asyncio
async def test_a_query_is_appended_in_the_order_given_and_encoded(serve: Serve) -> None:
    app = await serve()
    assert await resolved(app, "item_query") == "/items/7?tab=history&page=2"
    assert await resolved(app, "searched") == "/search?q=a%26b%3Dc"


@pytest.mark.asyncio
async def test_path_parameters_are_written_as_path_segments(serve: Serve) -> None:
    app = await serve()
    assert await resolved(app, "tag") == "/tags/a%2Fb%3Fc%23d"
    assert await resolved(app, "files") == "/files/docs/a%20b.txt"


@pytest.mark.asyncio
async def test_a_value_the_convertor_does_not_take_is_refused(serve: Serve) -> None:
    app = await serve()
    text = await refused(app, "item_negative")
    assert "path parameters" in text
    assert "/items/{task_id:int}" in text


@pytest.mark.asyncio
async def test_every_resolved_address_passes_every_url_policy(serve: Serve) -> None:
    app = await serve()
    for case in ("plain", "item", "item_query", "tag", "files", "searched", "twin_two"):
        found = await resolved(app, case)
        for policy in ("link", "resource", "image", "icon", "local"):
            assert check_url(found, policy) == found  # pyright: ignore[reportArgumentType]


@pytest.mark.asyncio
async def test_a_handler_routed_more_than_once_is_told_by_its_path_parameters(serve: Serve) -> None:
    app = await serve()
    assert await resolved(app, "twin_one") == "/twin/x"
    assert await resolved(app, "twin_two") == "/twin/x/y"
    assert await resolved(app, "clash_task") == "/clash/1"


@pytest.mark.asyncio
async def test_a_handler_which_two_routes_take_alike_is_refused(serve: Serve) -> None:
    text = await refused(await serve(), "clash")
    assert "/clash" in text
    assert "/also/clash" in text
    assert "more than one address" in text


@pytest.mark.asyncio
async def test_wrong_path_parameters_name_what_the_route_takes(serve: Serve) -> None:
    app = await serve()
    for case in ("item_none", "item_wrong", "item_extra", "twin_none"):
        text = await refused(app, case)
        assert "probe" not in text
        assert "path parameters" in text

    assert "(task_id)" in await refused(app, "item_none")
    assert "task_id" in await refused(app, "item_extra")


@pytest.mark.asyncio
async def test_a_handler_without_a_route_is_refused_naming_how_it_gets_lost(serve: Serve) -> None:
    app = await serve()
    for case in ("unrouted", "wrapped"):
        text = await refused(app, case)
        assert "not the handler of any route" in text
        assert "wrapped" in text
        assert "static_route" in text


@pytest.mark.asyncio
async def test_a_parametrised_mount_is_refused(serve: Serve) -> None:
    app = await serve(
        routes=(Route("/probe", probe), Mount("/t/{tenant}", routes=[Route("/lone", lone)]))
    )
    text = await refused(app, "lone")
    assert "mount" in text
    assert "/t/{tenant}" in text


@pytest.mark.asyncio
async def test_a_route_with_a_path_parameter_named_query_is_refused(serve: Serve) -> None:
    async def by_query(request: Request) -> Response:
        return PlainTextResponse("x")

    CASES_WITH = {"q": Endpoint(by_query)}

    async def local_probe(request: Request) -> Response:
        try:
            return PlainTextResponse(address(CASES_WITH["q"]))

        except MarkupError as error:
            return PlainTextResponse(f"ERROR {error}", status_code=500)

    app = await serve(routes=(Route("/probe", local_probe), Route("/by/{query}", by_query)))
    status, _, content = await call(app, "GET", "/probe")
    assert status == 500
    assert "named 'query'" in content.decode()


@pytest.mark.asyncio
async def test_a_mounted_application_is_resolved_below_its_mount(serve: Serve) -> None:
    inner = await serve()
    outer = Starlette(routes=[Mount("/app", app=inner)])
    assert await resolved(outer, "plain", prefix="/app") == "/app/plain"
    assert await resolved(outer, "item_query", prefix="/app") == "/app/items/7?tab=history&page=2"


@pytest.mark.asyncio
async def test_mounted_routes_and_nested_mounts_resolve_below_their_mounts(serve: Serve) -> None:
    app = await serve(routes=(Mount("/m", routes=[Mount("/n", routes=list(_routes()))]),))
    assert await resolved(app, "plain", prefix="/m/n") == "/m/n/plain"
    assert await resolved(app, "twin_two", prefix="/m/n") == "/m/n/twin/x/y"


@pytest.mark.asyncio
async def test_the_root_path_of_the_server_comes_first(serve: Serve) -> None:
    app = await serve()
    assert await resolved(app, "item", root_path="/ext") == "/ext/items/7"
    assert await resolved(app, "plain", root_path="/ext/deep") == "/ext/deep/plain"


@pytest.mark.asyncio
async def test_a_mount_below_a_root_path_comes_after_it(serve: Serve) -> None:
    inner = await serve()
    outer = Starlette(routes=[Mount("/app", app=inner)])
    assert await resolved(outer, "item", prefix="/app", root_path="/ext") == "/ext/app/items/7"


@pytest.mark.asyncio
async def test_the_application_mounted_twice_resolves_below_the_current_mount(serve: Serve) -> None:
    inner = await serve()
    outer = Starlette(routes=[Mount("/a", app=inner), Mount("/b", app=inner)])
    assert await resolved(outer, "plain", prefix="/a") == "/a/plain"
    assert await resolved(outer, "plain", prefix="/b") == "/b/plain"
    assert await resolved(outer, "item", prefix="/b") == "/b/items/7"


@pytest.mark.asyncio
async def test_resolution_without_the_middleware_names_it(serve: Serve) -> None:
    app = await serve(middleware=False)
    text = await refused(app, "plain")
    assert "routing()" in text
    assert "middleware=[routing()]" in text


@pytest.mark.asyncio
async def test_resolution_outside_of_a_request_names_the_middleware() -> None:
    with pytest.raises(MarkupError, match=r"routing\(\)"):
        address(plain)

    async with ctx.scope("test"):
        with pytest.raises(MarkupError, match=r"routing\(\)"):
            address(Endpoint(item, task_id=1))


@pytest.mark.asyncio
async def test_the_middleware_runs_within_the_context_middleware_of_haiway(serve: Serve) -> None:
    app = await serve()
    order = [middleware.cls for middleware in app.user_middleware]
    assert order.index(ContextMiddleware) < order.index(_RoutingMiddleware)
    assert await resolved(app, "plain") == "/plain"

    async def state(request: Request) -> Response:
        # what the context declares is still there with the routes in it
        return PlainTextResponse(f"{ctx.state(Branding).icon} {address(plain)}")

    app = application(
        ServerContext(Branding(icon="/i.png")),
        routes=[Route("/state", state), Route("/plain", plain)],
        middleware=[routing()],
    )
    async with app.router.lifespan_context(app):
        _, _, content = await call(app, "GET", "/state")
    assert content == b"/i.png /plain"


@pytest.mark.asyncio
async def test_a_websocket_or_lifespan_scope_passes_through() -> None:
    seen: MutableSequence[str] = []

    async def inner(scope: Any, receive: Any, send: Any) -> None:
        seen.append(scope["type"])

    middleware = routing().cls(inner)
    await middleware({"type": "lifespan"}, None, None)  # pyright: ignore[reportArgumentType]
    assert seen == ["lifespan"]


async def method_of(app: ASGIApp, case: str, method: str | None = None) -> str:
    suffix = "" if method is None else f"&method={method}"
    _, _, content = await call(app, "GET", f"/methods?case={case}{suffix}")
    return content.decode()


@pytest.mark.asyncio
async def test_the_method_is_the_one_of_the_route_without_head(serve: Serve) -> None:
    app = await serve()
    assert await method_of(app, "get") == "get /plain"
    assert await method_of(app, "post") == "post /create"
    assert await method_of(app, "item") == "get /items/3"


@pytest.mark.asyncio
async def test_a_route_with_more_methods_or_none_known_asks_for_the_method(serve: Serve) -> None:
    app = await serve()
    assert "takes get, post, so the method has to be given" in await method_of(app, "both")
    assert "takes delete, get" in await method_of(app, "split")
    assert "does not tell its methods" in await method_of(app, "class")
    assert await method_of(app, "both", "post") == "post /both"
    assert await method_of(app, "class", "post") == "post /classy"


@pytest.mark.asyncio
async def test_a_method_the_route_does_not_take_is_refused(serve: Serve) -> None:
    app = await serve()
    assert "takes post, not 'get'" in await method_of(app, "post", "get")
    assert "takes get, not 'delete'" in await method_of(app, "get", "delete")


@pytest.mark.asyncio
async def test_an_unrouted_handler_makes_an_action_refuse_to_render(serve: Serve) -> None:
    assert "not the handler of any route" in await method_of(await serve(), "unrouted", "get")


def test_a_text_address_needs_its_method_at_construction() -> None:
    with pytest.raises(MarkupError, match="needs a method"):
        Action(endpoint="/go")

    assert Action(endpoint="/go", method="post").request() == ("/go", "post")
    assert Action(endpoint=plain).method is None
    # a copy is not made again, so what the construction refuses is refused when it is written
    with pytest.raises(MarkupError, match="needs a method"):
        Action(endpoint="/go", method="get").updating(method=None).request()


def test_an_endpoint_is_a_handler_with_parameters_and_a_query() -> None:
    value = Endpoint(item, task_id=7, query={"tab": "x"})
    assert value.handler is item
    assert dict(value.params) == {"task_id": 7}
    assert dict(value.query or {}) == {"tab": "x"}
    assert Endpoint(item).query is None
    assert value.updating(query=None).query is None
    assert dict(value.updating(handler=tag).params) == {"task_id": 7}


@pytest.mark.asyncio
async def test_an_action_with_a_handler_writes_the_attributes_of_its_route(serve: Serve) -> None:
    async def page_of(request: Request) -> Response:
        action = Action(endpoint=Endpoint(item, task_id=5), target="#x")
        return PlainTextResponse(render(ui.button("Go", action)))

    app = await serve(routes=(Route("/page", page_of), Route("/items/{task_id:int}", item)))
    _, _, content = await call(app, "GET", "/page")
    assert 'hx-get="/items/5"' in content.decode()


@pytest.mark.asyncio
async def test_suggestions_take_a_handler_and_ask_with_get(serve: Serve) -> None:
    app = await serve()
    _, _, content = await call(app, "GET", "/suggesting?case=get")
    assert 'hx-get="/plain"' in content.decode()
    _, _, content = await call(app, "GET", "/suggesting?case=post")
    assert "takes post, not 'get'" in content.decode()


def test_an_action_updated_keeps_its_endpoint_and_nested_values() -> None:
    action = Action(
        endpoint=Endpoint(item, task_id=1, query={"a": 1}),
        method="get",
        target=Target(id="x"),
        trigger=Trigger(event="click", delay="500ms"),
    ).updating(include="#y")
    assert action.endpoint == Endpoint(item, task_id=1, query={"a": 1})
    assert action.target == Target(id="x")
    assert action.include == "#y"
    assert action.trigger == Trigger(event="click", delay="500ms")


@pytest.mark.asyncio
async def test_a_bulk_action_with_a_handler_is_written_in_a_request(serve: Serve) -> None:
    async def bulk(request: Request) -> Response:
        # a ``get`` action is given the selection by ``include``, which updates the action
        actions = [BulkAction(label="Open", action=Action(endpoint=Endpoint(item, task_id=2)))]
        selection = Selection(form=Target(id="bar"))
        return PlainTextResponse(render(ui.bulk_actions(actions, selection=selection)))

    app = await serve(routes=(Route("/bulk", bulk), Route("/items/{task_id:int}", item)))
    status, _, content = await call(app, "GET", "/bulk")
    assert status == 200
    assert 'hx-get="/items/2"' in content.decode()
