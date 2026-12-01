from collections.abc import AsyncIterator, Awaitable, Callable, Mapping, Sequence
from contextlib import AsyncExitStack

import pytest
import pytest_asyncio
from haiway.starlette import ServerContext, application
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import PlainTextResponse, Response
from starlette.routing import BaseRoute, Mount, Route

from paive import Endpoint, Paging, routing
from paive.components import (
    Crumb,
    LazyTab,
    MenuLink,
    NavItem,
    NavSection,
    NavTab,
    Tab,
    Target,
    ui,
)
from paive.markup import MarkupError, Node, render
from tests._asgi import call


async def plain(request: Request) -> Response:
    return PlainTextResponse("plain")


async def item(request: Request) -> Response:
    return PlainTextResponse("item")


async def searched(request: Request) -> Response:
    return PlainTextResponse("searched")


async def create(request: Request) -> Response:
    return PlainTextResponse("create")


async def rename(request: Request) -> Response:
    return PlainTextResponse("rename")


async def validating(request: Request) -> Response:
    return PlainTextResponse("validating")


def _build_form() -> Node:
    return ui.form(ui.field("A", name="a"), endpoint=create, method="post")


def _build_form_endpoint() -> Node:
    endpoint = Endpoint(rename, task_id=1)
    return ui.form(ui.field("A", name="a"), endpoint=endpoint, method="put")


def _build_filters() -> Node:
    return ui.filters(
        ui.field("Q", name="q"), endpoint=plain, target=Target(id="out"), label="Filter"
    )


def _build_link() -> Node:
    return ui.link("Go", href=Endpoint(item, task_id=3))


def _build_external_link() -> Node:
    return ui.link("Go", href=plain, external=True)


def _build_link_button() -> Node:
    return ui.link_button("Go", href=plain)


def _build_field() -> Node:
    return ui.field("A", name="a", validate=validating)


def _build_list_row() -> Node:
    return ui.list_row("Row", href=Endpoint(item, task_id=4))


def _build_breadcrumbs() -> Node:
    return ui.breadcrumbs([Crumb(label="Home", href=plain), Crumb(label="Here")])


def _build_menu() -> Node:
    return ui.menu("Menu", id="m", items=[MenuLink(label="Open", href=Endpoint(item, task_id=5))])


def _build_load_more() -> Node:
    return ui.load_more(endpoint=Endpoint(searched, query={"q": "x"}))


def _build_pagination() -> Node:
    return ui.pagination(
        Paging(total=30, per_page=10, number=2),
        endpoint=Endpoint(searched, query={"q": "x"}),
        target=Target(id="list"),
    )


def _build_lazy_tab() -> Node:
    return ui.tabs(
        [
            Tab(key="a", label="A", content=ui.text("A")),
            LazyTab(key="b", label="B", load=Endpoint(item, task_id=6)),
        ],
        label="Tabs",
        id="tabs",
    )


def _build_editable() -> Node:
    return ui.editable("Value", id="v", endpoint=Endpoint(item, task_id=7))


def _build_chat_composer() -> Node:
    return ui.chat_composer(endpoint=create, target=Target(id="log"))


def _build_search() -> Node:
    return ui.search("Find", name="q", endpoint=searched, target=Target(id="found"))


def _build_nav_list() -> Node:
    # a handler as the current item matches the same handler as an href...
    return ui.nav_list(
        NavItem(label="Plain", href=plain),
        NavSection(title="More", items=[NavItem(label="Item", href=Endpoint(item, task_id=1))]),
        label="Main",
        id="nav",
        current=Endpoint(item, task_id=1),
    )


def _build_nav_list_text_current() -> Node:
    # ... and the address as text, which is what the handler resolves to
    return ui.nav_list(
        NavItem(label="Plain", href=plain),
        NavItem(label="Other", href="/other"),
        label="Main",
        current="/plain",
    )


def _build_nav_list_text_href() -> Node:
    return ui.nav_list(
        NavItem(label="Plain", href="/plain"),
        NavItem(label="Other", href="/other"),
        label="Main",
        current=plain,
    )


def _build_nav_list_unknown() -> Node:
    return ui.nav_list(
        NavItem(label="Plain", href=plain), label="Main", current=Endpoint(item, task_id=9)
    )


def _build_nav_tabs() -> Node:
    return ui.nav_tabs(
        [
            NavTab(label="One", href=Endpoint(searched, query={"tab": "one"})),
            NavTab(label="Two", href=Endpoint(searched, query={"tab": "two"})),
        ],
        current=Endpoint(searched, query={"tab": "two"}),
        target=Target(id="panel"),
        label="Tabs",
    )


def _build_nav_tabs_text_current() -> Node:
    return ui.nav_tabs(
        [NavTab(label="One", href=plain), NavTab(label="Two", href=item_two())],
        current="/plain",
        target=Target(id="panel"),
        label="Tabs",
    )


def _build_nav_tabs_unknown() -> Node:
    return ui.nav_tabs(
        [NavTab(label="One", href=plain)],
        current=Endpoint(searched, query={"tab": "x"}),
        target=Target(id="panel"),
        label="Tabs",
    )


def _page(case: str) -> Node:
    builders: Mapping[str, Callable[[], Node]] = {
        "form": _build_form,
        "form_endpoint": _build_form_endpoint,
        "filters": _build_filters,
        "link": _build_link,
        "external_link": _build_external_link,
        "link_button": _build_link_button,
        "field": _build_field,
        "list_row": _build_list_row,
        "breadcrumbs": _build_breadcrumbs,
        "menu": _build_menu,
        "load_more": _build_load_more,
        "pagination": _build_pagination,
        "lazy_tab": _build_lazy_tab,
        "editable": _build_editable,
        "chat_composer": _build_chat_composer,
        "search": _build_search,
        "nav_list": _build_nav_list,
        "nav_list_text_current": _build_nav_list_text_current,
        "nav_list_text_href": _build_nav_list_text_href,
        "nav_list_unknown": _build_nav_list_unknown,
        "nav_tabs": _build_nav_tabs,
        "nav_tabs_text_current": _build_nav_tabs_text_current,
        "nav_tabs_unknown": _build_nav_tabs_unknown,
    }
    return builders[case]()


def item_two() -> Endpoint:
    return Endpoint(item, task_id=2)


async def page(request: Request) -> Response:
    try:
        return PlainTextResponse(render(_page(request.query_params["case"])))

    except MarkupError as error:
        return PlainTextResponse(f"ERROR {error}", status_code=500)


def _routes() -> Sequence[BaseRoute]:
    return (
        Route("/page", page),
        Route("/plain", plain),
        Route("/items/{task_id:int}", item),
        Route("/items/{task_id:int}", rename, methods=["PUT"]),
        Route("/search", searched),
        Route("/create", create, methods=["POST"]),
        Route("/validating", validating, methods=["POST"]),
    )


type Serve = Callable[[Sequence[BaseRoute]], Awaitable[Starlette]]


@pytest_asyncio.fixture
async def serve() -> AsyncIterator[Serve]:
    # an application of haiway with its lifespan started, for as long as the test runs
    async with AsyncExitStack() as stack:

        async def serving(routes: Sequence[BaseRoute]) -> Starlette:
            app = application(ServerContext(), routes=routes, middleware=(routing(),))
            await stack.enter_async_context(app.router.lifespan_context(app))
            return app

        yield serving


async def rendered(
    app: Starlette, case: str, *, prefix: str = "", root_path: str = "", status: int = 200
) -> str:
    code, _, content = await call(
        app, "GET", f"{root_path}{prefix}/page?case={case}", root_path=root_path
    )

    text: str = content.decode()
    assert code == status, text
    return text


# the attribute each component writes for the address it was given, at the root of a server
EXPECTED: Mapping[str, str] = {
    "form": 'hx-post="/create"',
    "form_endpoint": 'hx-put="/items/1"',
    "filters": 'hx-get="/plain"',
    "link": 'href="/items/3"',
    "external_link": 'href="/plain"',
    "link_button": 'href="/plain"',
    "field": 'hx-post="/validating"',
    "list_row": 'href="/items/4"',
    "breadcrumbs": 'href="/plain"',
    "menu": 'href="/items/5"',
    "load_more": 'hx-get="/search?q=x"',
    "pagination": 'hx-get="/search?q=x&amp;page=1"',
    "lazy_tab": 'hx-get="/items/6"',
    "editable": 'hx-get="/items/7"',
    "chat_composer": 'hx-post="/create"',
    "search": 'hx-get="/search"',
}


@pytest.mark.asyncio
@pytest.mark.parametrize("case", sorted(EXPECTED))
async def test_a_component_resolves_a_handler_to_the_address_of_its_route(
    serve: Serve, case: str
) -> None:
    assert EXPECTED[case] in await rendered(await serve(_routes()), case)


@pytest.mark.asyncio
@pytest.mark.parametrize("case", sorted(EXPECTED))
async def test_a_component_resolves_a_handler_below_a_mount_and_a_root_path(
    serve: Serve, case: str
) -> None:
    app = await serve([Mount("/m", routes=list(_routes()))])
    html = await rendered(app, case, prefix="/m", root_path="/ext")
    # the address is the one from the root of the site: root path, mount, then the route
    expected = EXPECTED[case].replace('="/', '="/ext/m/')
    assert expected in html


@pytest.mark.asyncio
async def test_a_text_address_is_written_as_it_is(serve: Serve) -> None:
    async def text_page(request: Request) -> Response:
        return PlainTextResponse(render(ui.link("Go", href="/anywhere?a=1")))

    app = await serve((Route("/page", text_page),))
    _, _, content = await call(app, "GET", "/page")

    assert 'href="/anywhere?a=1"' in content.decode()


@pytest.mark.asyncio
async def test_the_current_item_of_a_navigation_is_found_by_the_resolved_address(
    serve: Serve,
) -> None:
    app = await serve(_routes())
    # the current is an ``Endpoint``, the item with it is one of the two
    html = await rendered(app, "nav_list")
    assert html.count('aria-current="page"') == 1
    assert 'href="/items/1" aria-current="page"' in html
    # a handler or an address as text on one side, the other as the other
    for case in ("nav_list_text_current", "nav_list_text_href"):
        html = await rendered(app, case)
        assert html.count('aria-current="page"') == 1, case
        assert 'href="/plain" aria-current="page"' in html, case


@pytest.mark.asyncio
async def test_the_current_item_of_a_navigation_is_found_below_a_mount(serve: Serve) -> None:
    app = await serve([Mount("/m", routes=list(_routes()))])
    html = await rendered(app, "nav_list", prefix="/m", root_path="/ext")
    assert html.count('aria-current="page"') == 1
    assert 'href="/ext/m/items/1" aria-current="page"' in html

    # an address written as text does not know of the mount, a handler resolves to the full one
    html = await rendered(app, "nav_list_text_href", prefix="/m", root_path="/ext", status=500)
    assert "0 navigation items lead to the current '/ext/m/plain', not 1" in html


@pytest.mark.asyncio
async def test_a_current_which_no_item_leads_to_is_refused_with_its_address(serve: Serve) -> None:
    html = await rendered(await serve(_routes()), "nav_list_unknown", status=500)
    assert "0 navigation items lead to the current '/items/9', not 1" in html


@pytest.mark.asyncio
async def test_the_current_tab_is_marked_by_the_resolved_address(serve: Serve) -> None:
    app = await serve(_routes())
    html = await rendered(app, "nav_tabs")
    assert html.count('aria-current="true"') == 1
    assert 'aria-current="true" hx-get="/search?tab=two"' in html
    assert 'aria-current="true" hx-get="/plain"' in await rendered(app, "nav_tabs_text_current")
    assert "No tab loads '/search?tab=x'" in await rendered(app, "nav_tabs_unknown", status=500)


@pytest.mark.asyncio
async def test_a_handler_without_the_middleware_is_named_when_rendered() -> None:
    app = application(ServerContext(), routes=_routes())
    async with app.router.lifespan_context(app):
        status, _, content = await call(app, "GET", "/page?case=link")

    assert status == 500
    assert "routing()" in content.decode()
