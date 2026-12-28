from collections.abc import Callable, Mapping, Sequence

import pytest
from haiway import ctx
from haiway.starlette import ServerContext, application
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import PlainTextResponse, Response
from starlette.routing import BaseRoute, Mount, Route

from paive import Branding, Endpoint, Logo, Paging, address
from paive._routing import resolve
from paive.components import (
    Crumb,
    LazyTab,
    MenuLink,
    NavItem,
    NavSection,
    NavTab,
    Refresh,
    Tab,
    Target,
    ui,
)
from paive.markup import MarkupError, Node, render
from tests._asgi import Serve, call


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


class Handlers:
    # the routes of a method: found by the object and the method, not by the bound method itself
    async def handle(self, request: Request) -> Response:
        return PlainTextResponse("handled")


handlers = Handlers()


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


def _build_download_button() -> Node:
    return ui.download_button("Get", endpoint=plain)


def _build_link_button() -> Node:
    return ui.link_button("Go", href=plain)


def _build_field() -> Node:
    return ui.field("A", name="a", validate_endpoint=validating)


def _build_list_row() -> Node:
    return ui.list_row("Row", href=Endpoint(item, task_id=4))


def _build_breadcrumbs() -> Node:
    return ui.breadcrumbs(Crumb(label="Home", href=plain), Crumb(label="Here"))


def _build_menu() -> Node:
    return ui.menu("Menu", MenuLink(label="Open", href=Endpoint(item, task_id=5)), id="m")


def _build_load_more() -> Node:
    return ui.load_more(endpoint=Endpoint(searched, query={"q": "x"}))


def _build_timeline_more() -> Node:
    return ui.timeline(label="Activity", more_endpoint=Endpoint(searched, query={"q": "x"}))


def _build_timeline_entries_more() -> Node:
    return ui.timeline_entries(more_endpoint=Endpoint(searched, query={"q": "y"}))


def _build_timeline_live() -> Node:
    return ui.timeline(label="Activity", live_endpoint=Endpoint(item, task_id=11))


def _build_chat_log_live() -> Node:
    return ui.chat_log(label="Chat", id="chat", live_endpoint=Endpoint(item, task_id=13))


def _build_graph_live() -> Node:
    return ui.graph(label="Flow", id="flow", live_endpoint=Endpoint(item, task_id=12))


def _build_pagination() -> Node:
    return ui.pagination(
        Paging(total=30, per_page=10, number=2),
        endpoint=Endpoint(searched, query={"q": "x"}),
        target=Target(id="list"),
    )


def _build_lazy_tab() -> Node:
    return ui.tabs(
        Tab(key="a", label="A", content=ui.text("A")),
        LazyTab(key="b", label="B", endpoint=Endpoint(item, task_id=6)),
        label="Tabs",
        id="tabs",
    )


def _build_lazy() -> Node:
    return ui.lazy(endpoint=Endpoint(item, task_id=14))


def _build_region_refresh() -> Node:
    return ui.region(
        id="found", refresh=Refresh(endpoint=Endpoint(searched, query={"q": "z"}), on="items")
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
        NavTab(label="One", endpoint=Endpoint(searched, query={"tab": "one"})),
        NavTab(label="Two", endpoint=Endpoint(searched, query={"tab": "two"})),
        current=Endpoint(searched, query={"tab": "two"}),
        target=Target(id="panel"),
        label="Tabs",
    )


def _build_nav_tabs_text_current() -> Node:
    return ui.nav_tabs(
        NavTab(label="One", endpoint=plain),
        NavTab(label="Two", endpoint=item_two()),
        current="/plain",
        target=Target(id="panel"),
        label="Tabs",
    )


def _build_nav_tabs_unknown() -> Node:
    return ui.nav_tabs(
        NavTab(label="One", endpoint=plain),
        current=Endpoint(searched, query={"tab": "x"}),
        target=Target(id="panel"),
        label="Tabs",
    )


def _build_edit_form() -> Node:
    return ui.edit_form(
        ui.field("A", name="a"),
        id="e",
        endpoint=Endpoint(rename, task_id=1),
        cancel_endpoint=Endpoint(item, task_id=8),
    )


def _build_markdown_editor() -> Node:
    return ui.markdown_editor("Text", name="body", preview_endpoint=create)


def _build_select_validate() -> Node:
    return ui.select("S", name="s", options=["a"], validate_endpoint=validating)


def _build_text_area_validate() -> Node:
    return ui.text_area("T", name="t", validate_endpoint=validating)


def _build_combobox_validate() -> Node:
    return ui.combobox("C", name="c", options=["a"], validate_endpoint=validating)


def _build_logo() -> Node:
    with ctx.updating(Branding(logo=Logo(src="/logo.svg", alt="App"))):
        return ui.logo(href=plain)


def _build_bound_method() -> Node:
    return ui.link("Go", href=handlers.handle)


def _build_posted_logo() -> Node:
    with ctx.updating(Branding(logo=Logo(src="/logo.svg", alt="App"))):
        return ui.logo(href=create)


# each component with the handler of a POST only route where a GET is sent
POSTED: Mapping[str, Callable[[], Node]] = {
    "filters": lambda: ui.filters(
        ui.field("Q", name="q"), endpoint=create, target=Target(id="out"), label="F"
    ),
    "pagination": lambda: ui.pagination(
        Paging(total=30, per_page=10), endpoint=create, target=Target(id="l")
    ),
    "nav_tabs": lambda: ui.nav_tabs(
        NavTab(label="One", endpoint=create),
        current=create,
        target=Target(id="panel"),
        label="Tabs",
    ),
    "lazy_tab": lambda: ui.tabs(
        LazyTab(key="b", label="B", endpoint=create), label="Tabs", id="tabs"
    ),
    "lazy": lambda: ui.lazy(endpoint=create),
    "region_refresh": lambda: ui.region(id="r", refresh=Refresh(endpoint=create, on="items")),
    "link": lambda: ui.link("Go", href=create),
    "link_button": lambda: ui.link_button("Go", href=create),
    "back_link": lambda: ui.back_link(href=create),
    "download_button": lambda: ui.download_button("Go", endpoint=create),
    "list_row": lambda: ui.list_row("Row", href=create),
    "breadcrumbs": lambda: ui.breadcrumbs(Crumb(label="Home", href=create), Crumb(label="Here")),
    "menu": lambda: ui.menu("Menu", MenuLink(label="Open", href=create), id="m"),
    "nav_list": lambda: ui.nav_list(NavItem(label="Go", href=create), label="Main"),
    "logo": _build_posted_logo,
}


def _page(case: str) -> Node:
    if case.startswith("posted_"):
        return POSTED[case.removeprefix("posted_")]()

    if case.startswith("relative_"):
        return _build_relative(case.removeprefix("relative_"))

    builders: Mapping[str, Callable[[], Node]] = {
        "form": _build_form,
        "form_endpoint": _build_form_endpoint,
        "filters": _build_filters,
        "link": _build_link,
        "external_link": _build_external_link,
        "link_button": _build_link_button,
        "download_button": _build_download_button,
        "field": _build_field,
        "list_row": _build_list_row,
        "breadcrumbs": _build_breadcrumbs,
        "menu": _build_menu,
        "load_more": _build_load_more,
        "timeline_more": _build_timeline_more,
        "timeline_entries_more": _build_timeline_entries_more,
        "timeline_live": _build_timeline_live,
        "graph_live": _build_graph_live,
        "chat_log_live": _build_chat_log_live,
        "pagination": _build_pagination,
        "lazy_tab": _build_lazy_tab,
        "lazy": _build_lazy,
        "region_refresh": _build_region_refresh,
        "editable": _build_editable,
        "chat_composer": _build_chat_composer,
        "search": _build_search,
        "edit_form": _build_edit_form,
        "edit_form_save": _build_edit_form,
        "markdown_editor": _build_markdown_editor,
        "select_validate": _build_select_validate,
        "text_area_validate": _build_text_area_validate,
        "combobox_validate": _build_combobox_validate,
        "logo": _build_logo,
        "bound_method": _build_bound_method,
        "nav_list": _build_nav_list,
        "nav_list_text_current": _build_nav_list_text_current,
        "nav_list_text_href": _build_nav_list_text_href,
        "nav_list_unknown": _build_nav_list_unknown,
        "nav_tabs": _build_nav_tabs,
        "nav_tabs_text_current": _build_nav_tabs_text_current,
        "nav_tabs_unknown": _build_nav_tabs_unknown,
    }
    return builders[case]()


def _build_relative(case: str) -> Node:
    # a relative text address never equals the root-absolute address of a handler
    match case:
        case "nav_list_current":
            return ui.nav_list(NavItem(label="Plain", href="plain"), label="Main", current=plain)

        case "nav_list_handler_href":
            return ui.nav_list(
                NavItem(label="Plain", href=plain),
                NavItem(label="Other", href="other"),
                label="Main",
                current="/other",
            )

        case "nav_tabs":
            return ui.nav_tabs(
                NavTab(label="One", endpoint="plain"),
                current=plain,
                target=Target(id="panel"),
                label="Tabs",
            )

        case _:
            raise AssertionError(case)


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
        Route("/handled", handlers.handle),
        Route("/validating", validating, methods=["POST"]),
    )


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
    "download_button": 'href="/plain"',
    "field": 'hx-post="/validating"',
    "list_row": 'href="/items/4"',
    "breadcrumbs": 'href="/plain"',
    "menu": 'href="/items/5"',
    "load_more": 'hx-get="/search?q=x"',
    "timeline_more": 'hx-get="/search?q=x"',
    "timeline_entries_more": 'hx-get="/search?q=y"',
    "timeline_live": 'hx-sse:connect="/items/11"',
    "graph_live": 'hx-sse:connect="/items/12"',
    "chat_log_live": 'hx-sse:connect="/items/13"',
    "pagination": 'hx-get="/search?q=x&amp;page=1"',
    "lazy_tab": 'hx-get="/items/6"',
    "lazy": 'hx-get="/items/14"',
    "region_refresh": 'hx-get="/search?q=z"',
    "editable": 'hx-get="/items/7"',
    "chat_composer": 'hx-post="/create"',
    "search": 'hx-get="/search"',
    "edit_form": 'hx-get="/items/8"',
    "edit_form_save": 'hx-put="/items/1"',
    "markdown_editor": 'hx-post="/create"',
    "select_validate": 'hx-post="/validating"',
    "text_area_validate": 'hx-post="/validating"',
    "combobox_validate": 'hx-post="/validating"',
    "logo": 'href="/plain"',
    "bound_method": 'href="/handled"',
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
    assert "no routing middleware" in content.decode()
    assert "routing()" in content.decode()
    assert "paive.application" in content.decode()


@pytest.mark.asyncio
async def test_a_handler_outside_a_request_says_so() -> None:
    with pytest.raises(MarkupError, match="only while a request is served"):
        address(plain)

    with pytest.raises(MarkupError, match="only while a request is served"):
        ui.link("Go", href=plain)


@pytest.mark.asyncio
async def test_a_handler_in_a_context_without_the_middleware_names_it() -> None:
    async with ctx.scope("test"):
        with pytest.raises(MarkupError, match="no routing middleware"):
            address(plain)


@pytest.mark.asyncio
@pytest.mark.parametrize("case", sorted(POSTED))
async def test_a_get_of_a_handler_which_does_not_take_get_is_refused_when_rendered(
    serve: Serve, case: str
) -> None:
    html = await rendered(await serve(_routes()), f"posted_{case}", status=500)
    assert "The route '/create' takes post, not 'get'" in html


@pytest.mark.asyncio
@pytest.mark.parametrize("case", ["nav_list_current", "nav_list_handler_href", "nav_tabs"])
async def test_a_relative_text_address_never_matches_a_handler_and_the_error_says_so(
    serve: Serve, case: str
) -> None:
    html = await rendered(await serve(_routes()), f"relative_{case}", status=500)
    assert "Relative text addresses never match a handler" in html


@pytest.mark.asyncio
async def test_a_current_without_a_handler_has_no_hint_of_relative_addresses(
    serve: Serve,
) -> None:
    async def only_text(request: Request) -> Response:
        try:
            return PlainTextResponse(
                render(ui.nav_list(NavItem(label="A", href="a"), label="Main", current="/b"))
            )

        except MarkupError as error:
            return PlainTextResponse(f"ERROR {error}", status_code=500)

    app = await serve((Route("/page", only_text),))
    code, _, content = await call(app, "GET", "/page")
    assert code == 500
    assert "0 navigation items lead to the current '/b', not 1" in content.decode()
    assert "Relative" not in content.decode()


@pytest.mark.asyncio
async def test_a_route_added_to_the_application_is_found_and_a_bound_method_by_its_object(
    serve: Serve,
) -> None:
    app = await serve(_routes())

    async def late(request: Request) -> Response:
        return PlainTextResponse(f"{resolve(late).address} {resolve(handlers.handle).address}")

    app.router.routes.append(Route("/late", late))
    code, _, content = await call(app, "GET", "/late")
    assert code == 200
    assert content.decode() == "/late /handled"
