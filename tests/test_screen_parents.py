"""The parent of a declared screen, and what is found from the screen which serves the request:
the current item of the navigation and the link back."""

import asyncio
import re
from collections.abc import Callable, Sequence
from datetime import date, datetime, time
from enum import StrEnum
from functools import partial
from typing import Annotated, Any, Literal
from uuid import UUID

import pytest
from haiway import State, Validator, Verifier
from haiway.starlette import ServerContext
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import PlainTextResponse, Response
from starlette.routing import BaseRoute, Host, Mount, Route

from paive import (
    Address,
    Bounds,
    Endpoint,
    FieldError,
    Language,
    Length,
    Localization,
    Node,
    ScreenHandler,
    Target,
    Texts,
    action,
    application,
    current_request,
    declared,
    fragment,
    page,
    screen,
    ui,
)
from paive.components import NavItem, NavSection, NavTab
from paive.markup import MarkupError, render
from tests._asgi import ask, call

ID = "12345678-1234-5678-1234-567812345678"
PANEL = Target(id="panel")
MARKED = re.compile(r'<a href="([^"]*)" aria-current="page"')
MARKED_TAB = re.compile(r'aria-current="true" hx-get="([^"]*)"')


# --- the declaration ----------------------------------------------------------------------------


class Filter(State):
    day: date
    page: int = 1


class Search(State):
    q: str = ""


class Tagged(State):
    name: str
    tags: Sequence[str] = ("a",)


class Ends(State):
    low: int = 0
    high: int = 0

    def __init__(self, **values: Any) -> None:
        super().__init__(**values)
        if self.low >= self.high:
            raise FieldError("Give both ends", field="low")


class Failing(State):
    low: int = 0

    def __init__(self, **values: Any) -> None:
        super().__init__(**values)
        if not self.low:
            raise ValueError("low is missing")


class Shade(StrEnum):
    LIGHT = "light"
    DARK = "dark"


def _even(value: int) -> int:
    if value % 2:
        raise ValueError("odd")

    return value


def _stripped(value: Any) -> Any:
    return value.strip() if isinstance(value, str) else value


def taking(
    path: str,
    kind: Any,
    *default: Any,
    parent: ScreenHandler[...] | None = None,
    answer: Callable[[], Node] | None = None,
) -> ScreenHandler[...]:
    """A screen with one parameter, ``value``, of any type."""

    async def handler(value: Any) -> Response:
        return PlainTextResponse("ok" if answer is None else render(answer()))

    handler.__annotations__ = {"value": kind}
    handler.__defaults__ = default
    return screen(path, parent=parent)(handler)


@pytest.mark.parametrize("parent", ["/tasks", object(), fragment, ScreenHandler])
def test_a_parent_is_a_screen(parent: Any) -> None:
    with pytest.raises(TypeError, match="The parent of a screen is another screen"):
        screen("/x", parent=parent)


def test_a_fragment_and_an_action_are_no_parent() -> None:
    async def handler() -> Response:
        return Response()

    for made in (fragment("/x")(handler), action("/x")(handler)):
        with pytest.raises(TypeError, match="The parent of a screen is another screen"):
            screen("/x/y", parent=made)  # pyright: ignore[reportArgumentType]


def test_a_child_without_a_parameter_of_the_parent_is_refused() -> None:
    with pytest.raises(TypeError) as refused:

        @screen("/tasks", parent=taking("/projects/{value}", int))
        async def tasks(other: int) -> Response:
            return Response()

    message = str(refused.value)
    assert "test_screen_parents.taking.<locals>.handler cannot be the parent of" in message
    assert ".tasks, whose address has to give its parameter 'value'" in message
    assert "no parameter of that name" in message


# the parent and the child: the path, the type and the default of ``value``, and why it is refused
REFUSED: Sequence[tuple[Sequence[Any], Sequence[Any], str]] = [
    # another type, which may have other values
    (("/p/{value}", int), ("/c/{value}", str), "the same type"),
    (("/p", int), ("/c", int | None, None), "the same type"),
    (("/p", Sequence[int]), ("/c", int), "the same type"),
    (("/p", Filter), ("/c", Search), "the same type"),
    (("/p", date), ("/c", Filter), "the same type"),
    # other limits, and rules which are not there
    (("/p", Annotated[int, Bounds(max=9)]), ("/c", int), "the same type"),
    (("/p", Annotated[int, Bounds(max=9)]), ("/c", Annotated[int, Bounds(max=10)]), "the same"),
    (("/p", Annotated[int, Bounds(min=2)]), ("/c", Annotated[int, Bounds(min=1)]), "the same"),
    (("/p", int), ("/c", Annotated[int, Bounds(max=9)]), "the same"),
    (("/p", Annotated[str, Length(max=9)]), ("/c", Annotated[str, Length(max=10)]), "the same"),
    (("/p", Annotated[int, Verifier(_even)]), ("/c", int), "the same type"),
    (("/p", Annotated[str, Validator(_stripped)]), ("/c", str), "the same type"),
    # other choices
    (("/p", Literal["a", "b"]), ("/c", Literal["a", "b", "c"]), "the same type"),
    (("/p", Literal["light"]), ("/c", Shade), "the same type"),
    (("/p", Literal["a", "b"]), ("/c", Literal["b"]), "the same type"),
    # a default which no address of the parent holds
    (("/p", str), ("/c", str, ""), "its default is no value of that one"),
    (("/p", Sequence[str]), ("/c", Sequence[str], ()), "its default is no value of that one"),
    (("/p", Literal["a"]), ("/c", Literal["a"] | None, None), "the same type"),
    # in the path of the parent only, or where it may hold a ``/``
    (("/p/{value}", str), ("/c", str), "none this path holds"),
    (("/p/{value}", UUID), ("/c", UUID), "none this path holds"),
    (("/p/{value}", str), ("/c/{value:path}", str), "none this path holds"),
    # ``write_bare`` refuses a ``State`` which cannot be read from nothing, whatever the reason
    (("/p", Ends), ("/c", Search), "the same type"),
    (("/p", Failing), ("/c", Search), "the same type"),
]


@pytest.mark.parametrize(("parent", "child", "reason"), REFUSED)
def test_a_child_with_values_the_parent_does_not_take_is_refused(
    parent: Sequence[Any], child: Sequence[Any], reason: str
) -> None:
    above = taking(*parent)
    with pytest.raises(TypeError, match="cannot be the parent of") as refused:
        taking(*child, parent=above)

    assert reason in str(refused.value)
    taking(*child)  # without a parent it is a screen


def test_two_parameters_in_one_segment_are_in_the_same_one_of_the_child() -> None:
    @screen("/r/{low}-{high}")
    async def span(low: str, high: str) -> Response:
        return Response()

    async def handler(low: str, high: str) -> Response:
        return Response()

    screen("/r/{low}-{high}/more", parent=span)(handler)
    with pytest.raises(TypeError, match="none this path holds"):
        screen("/r/{low}/{high}", parent=span)(handler)

    @screen("/s/{low}-{high}")
    async def numbers(low: UUID, high: UUID) -> Response:
        return Response()

    async def queried(low: UUID, high: UUID) -> Response:
        return Response()

    with pytest.raises(TypeError, match="none this path holds"):
        screen("/s", parent=numbers)(queried)


# the parent, the child, the address the child is asked for, and the one it leads back to
TAKEN: Sequence[tuple[Sequence[Any], Sequence[Any], str, str]] = [
    (("/p/{value}", int), ("/c/{value}", int), "/c/007", "/p/7"),
    (("/p", int), ("/c/{value}", int), "/c/7", "/p?value=7"),
    (("/p", int), ("/c", int, 3), "/c", "/p?value=3"),
    (("/p", int), ("/c", int, 3), "/c?value=-4", "/p?value=-4"),
    (("/p/{value}", UUID), ("/c/{value}", UUID), f"/c/{ID}", f"/p/{ID}"),
    (("/p/{value}", date), ("/c/{value}", date), "/c/2026-01-31", "/p/2026-01-31"),
    (("/p/{value}", Shade), ("/c/{value}", Shade), "/c/dark", "/p/dark"),
    (("/p/{value}", str), ("/c/v{value}", str), "/c/va%20b", "/p/a%20b"),
    (("/p/{value:path}", str), ("/c/{value:path}", str), "/c/a/b", "/p/a/b"),
    (("/p/{value:path}", str), ("/c/{value}", str), "/c/a", "/p/a"),
    (("/p", Sequence[str]), ("/c", Sequence[str]), "/c?value=b&value=a", "/p?value=b&value=a"),
    (
        ("/p", Annotated[int, Bounds(min=1, max=9)]),
        ("/c", Annotated[int, Bounds(min=1, max=9)]),
        "/c?value=2",
        "/p?value=2",
    ),
    (
        ("/p", Annotated[str, Length(max=9)]),
        ("/c", Annotated[str, Length(max=9)]),
        "/c?value=abc",
        "/p?value=abc",
    ),
    (
        ("/p", Annotated[int, Verifier(_even)]),
        ("/c", Annotated[int, Verifier(_even)]),
        "/c?value=2",
        "/p?value=2",
    ),
    (
        ("/p", datetime),
        ("/c", datetime),
        "/c?value=2026-01-31T10:00Z",
        "/p?value=2026-01-31T10%3A00%3A00Z",
    ),
    (
        ("/p", Filter),
        ("/c", Filter),
        "/c?day=2026-01-31&page=2",
        "/p?day=2026-01-31&page=2",
    ),
    (("/p", Ends), ("/c", Ends), "/c?low=1&high=2", "/p?low=1&high=2"),
    # a fraction of a second, and a list which is cleared, are in no address
    (("/p", time), ("/c", time), "/c?value=10:00:00.5", "/p?value=10%3A00"),
    (("/p", Tagged), ("/c", Tagged), "/c?name=x&tags=b&pv-lists=tags", "/p?name=x&tags=b"),
    (("/p", Tagged), ("/c", Tagged), "/c?name=x&pv-lists=tags", "/p?name=x"),
    # what the parent can do without has its default, also where the child has another value
    (("/p", int, 1), ("/c", int), "/c?value=7", "/p"),
    (("/p", int, 1), ("/c", str), "/c?value=x", "/p"),
    (("/p", Search), ("/c", Search), "/c?q=x", "/p"),
    (("/p", bool), ("/c", bool), "/c?value=true", "/p"),
]


@pytest.mark.asyncio
@pytest.mark.parametrize(("parent", "child", "target", "back"), TAKEN)
async def test_the_address_of_the_parent_is_written_from_the_request_of_the_child(
    parent: Sequence[Any], child: Sequence[Any], target: str, back: str
) -> None:
    above = taking(*parent)
    below = taking(*child, parent=above, answer=ui.back_link)
    app = application(ServerContext(), routes=declared(above, below))
    async with app.router.lifespan_context(app):
        status, _, answer = await call(app, "GET", target, encoded=True)
        assert status == 200
        assert f'href="{back}"'.replace("&", "&amp;") in answer.decode()
        assert (await call(app, "GET", back, encoded=True))[0] == 200


# the paths of the parent and of the child, the type, and an address made by hand
CRAFTED: Sequence[tuple[str, str, Any, str]] = [
    ("/p/{value}", "/c/v{value}", str, "/c/v.."),
    ("/p/{value}", "/c/v{value}", str, "/c/v."),
    ("/{value:path}", "/c/{value:path}", str, "/c//example.com"),
    ("/p/{value:path}", "/c/{value:path}", str, "/c/a/../b"),
    ("/p", "/c", datetime, "/c?value=0001-01-01T00:00%2B05:00"),
]


@pytest.mark.asyncio
@pytest.mark.parametrize(("parent", "child", "kind", "target"), CRAFTED)
async def test_a_value_no_address_of_the_parent_holds_is_not_found(
    parent: str, child: str, kind: Any, target: str
) -> None:
    above = taking(parent, kind)
    for answer, expected in ((None, 200), (ui.back_link, 404)):
        below = taking(child, kind, parent=above, answer=answer)
        app = application(ServerContext(), routes=declared(below, above))
        async with app.router.lifespan_context(app):
            assert (await call(app, "GET", target, encoded=True))[0] == expected


# --- the screen which is served -----------------------------------------------------------------


type Build = Callable[[], Node]


def listed(*items: Address, current: Address | None = None) -> Node:
    return ui.nav_list(
        *(NavItem(label="Item", href=href) for href in items), label="Main", current=current
    )


def tabbed(*tabs: Address | tuple[Address, Address], current: Address | None = None) -> Node:
    return ui.nav_tabs(
        *(
            NavTab(label="Tab", endpoint=tab[0], push_url=tab[1])
            if isinstance(tab, tuple)
            else NavTab(label="Tab", endpoint=tab)
            for tab in tabs
        ),
        target=PANEL,
        label="Tabs",
        current=current,
    )


async def answered(
    routes: Sequence[BaseRoute], target: str, *, localized: bool = False, **options: Any
) -> str:
    app = application(
        ServerContext(),
        routes=routes,
        localization=Localization(
            languages=[Language(texts=Texts()), Language(texts=Texts(lang="pl"))], default="en"
        )
        if localized
        else None,
    )
    status, _, answer = await ask(app, "GET", target, **options)
    assert status == 200, target
    return answer.decode()


class Site:
    """Three screens, one below another, which all answer with what ``build`` makes."""

    def __init__(self) -> None:
        self.build: Build = listed

        @screen("/projects")
        async def projects(q: str = "", sort: Literal["name", "date"] = "name") -> Response:
            return self.answer()

        @screen("/projects/{key}", parent=projects)
        async def project(key: int, tab: Literal["all", "open"] = "all") -> Response:
            return self.answer()

        @screen("/projects/{key}/tasks/{task}", parent=project)
        async def task(key: int, task: int, q: str = "") -> Response:
            return self.answer()

        self.projects = projects
        self.project = project
        self.task = task
        self.routes = declared(projects, project, task)

    def answer(self) -> Response:
        return PlainTextResponse(render(self.build()))

    async def marked(self, target: str, build: Build, **options: Any) -> Sequence[str]:
        """The addresses which are marked in the answer of ``target``."""
        self.build = build
        answer = await answered(self.routes, target, **options)
        return [*MARKED.findall(answer), *MARKED_TAB.findall(answer)]


@pytest.fixture
def site() -> Site:
    return Site()


@pytest.mark.asyncio
async def test_the_item_which_leads_to_the_screen_or_its_nearest_ancestor_is_marked(
    site: Site,
) -> None:
    exact = partial(listed, "/other", site.projects, site.project.at(1), site.task.at(1, 2))
    assert await site.marked("/projects/1/tasks/2", exact) == ["/projects/1/tasks/2"]
    assert await site.marked("/projects/1/tasks/3", exact) == ["/projects/1"]
    assert await site.marked("/projects/1?tab=open", exact) == ["/projects/1"]
    # over two levels: the arguments of the grandparent come from those of the parent
    assert await site.marked("/projects/2/tasks/3", exact) == ["/projects"]
    assert await site.marked("/projects?q=x", exact) == ["/projects"]
    assert await site.marked("/projects/1", partial(listed, "/other")) == []
    assert await site.marked("/projects/1", listed) == []


@pytest.mark.asyncio
async def test_the_path_parameters_tell_the_items(site: Site) -> None:
    items = partial(listed, site.project.at(key=1), site.project.at(key=2))
    assert await site.marked("/projects/2", items) == ["/projects/2"]
    assert await site.marked("/projects/002", items) == ["/projects/2"]
    assert await site.marked("/projects/1/tasks/9", items) == ["/projects/1"]
    assert await site.marked("/projects/3", items) == []


@pytest.mark.asyncio
async def test_of_items_with_one_path_the_one_with_the_query_is_marked(site: Site) -> None:
    items = partial(
        listed, site.projects, site.projects.at(q="a b", sort="date"), "/projects?q=%C5%82"
    )
    assert await site.marked("/projects", items) == ["/projects"]
    assert await site.marked("/projects?sort=name&utm=1", items) == ["/projects"]
    assert await site.marked("/projects?sort=date&q=a%20b", items) == [
        "/projects?q=a+b&amp;sort=date"
    ]
    assert await site.marked("/projects?q=%C5%82", items) == ["/projects?q=%C5%82"]
    # none has the query: none is marked, nor an ancestor
    assert await site.marked("/projects?q=b", items) == []
    tabs = partial(listed, site.projects, site.project.at(1, tab="open"), "/projects/1?tab=open")
    assert await site.marked("/projects/1", tabs) == []
    assert await site.marked("/projects/1?tab=open", tabs) == []
    # an ancestor has the query of its defaults
    assert await site.marked("/projects/1/tasks/2?q=x", items) == ["/projects"]
    # the order of two names says nothing, and a fragment is no part of what is served
    text = partial(listed, "/projects?sort=date&q=x#top", "/projects?q=y")
    assert await site.marked("/projects?q=x&sort=date", text) == ["/projects?sort=date&amp;q=x#top"]


@pytest.mark.asyncio
async def test_a_text_is_an_item_as_the_address_it_is(site: Site) -> None:
    items = partial(
        listed, "projects/1", "https://example.com/projects/1", "/projects/1#top", "/projects/"
    )
    assert await site.marked("/projects/1", items) == ["/projects/1#top"]
    assert await site.marked("/projects", items) == []


@pytest.mark.asyncio
async def test_an_item_of_a_section_is_marked(site: Site) -> None:
    def build() -> Node:
        return ui.nav_list(
            NavItem(label="Other", href="/other"),
            NavSection(title="Empty", items=[]),
            NavSection(
                title="Work",
                items=[
                    NavItem(label="One", href=site.project.at(1)),
                    NavItem(label="All", href=site.projects),
                ],
            ),
            label="Main",
            id="nav",
        )

    assert await site.marked("/projects/2/tasks/1", build) == ["/projects"]
    assert await site.marked("/projects/1/tasks/1", build) == ["/projects/1"]


@pytest.mark.asyncio
async def test_a_tab_is_marked_by_its_endpoint_or_the_address_it_pushes(site: Site) -> None:
    panels = partial(
        tabbed,
        ("/panel/a", site.project.at(1)),
        ("/panel/b", site.project.at(1, tab="open")),
        "/panel/c",
    )
    assert await site.marked("/projects/1?tab=open", panels) == ["/panel/b"]
    assert await site.marked("/projects/1", panels) == ["/panel/a"]
    assert await site.marked("/projects/2", panels) == []
    # by both of its addresses it is still one tab
    both = partial(tabbed, (site.project.at(1), "/projects/1?tab=open"), "/panel")
    assert await site.marked("/projects/1", both) == ["/projects/1"]
    assert await site.marked("/projects/1/tasks/5", both) == ["/projects/1"]
    assert await site.marked("/projects/1/tasks/5", partial(tabbed, site.projects)) == ["/projects"]


@pytest.mark.asyncio
async def test_a_current_which_is_given_wins_and_is_still_checked(site: Site) -> None:
    items = (site.projects, site.project.at(1))
    for made in (listed, tabbed):
        given = partial(made, *items, current=site.projects)
        assert await site.marked("/projects/1", given) == ["/projects"]

    for made, message in (
        (listed, "0 navigation items lead to the current '/other', not 1"),
        (tabbed, "No tab loads '/other'"),
    ):
        with pytest.raises(MarkupError, match=re.escape(message)):
            await site.marked("/projects/1", partial(made, *items, current="/other"))

    with pytest.raises(MarkupError, match="2 navigation items lead to the current '/projects'"):
        await site.marked("/projects", partial(listed, *items, "/projects", current="/projects"))


@pytest.mark.asyncio
async def test_a_screen_is_found_below_its_mount_and_the_root_path(site: Site) -> None:
    once = [Mount("/a", routes=site.routes)]
    twice = [*once, Mount("/b", routes=site.routes)]
    site.build = lambda: paired(site)
    for routes, target, options, up in (
        (once, "/a/projects/1", {}, "/a/projects"),
        (once, "/root/a/projects/1", {"root_path": "/root"}, "/root/a/projects"),
        (twice, "/a/projects/1", {}, "/a/projects"),
        (twice, "/b/projects/1", {}, "/b/projects"),
        (twice, "/root/b/projects/1", {"root_path": "/root"}, "/root/b/projects"),
    ):
        answer = await answered(routes, target, **options)
        assert MARKED.findall(answer) == [up]
        assert answer.count(f'href="{up}"') == 2, "the item and the link back"

    # a text is found there too
    site.build = partial(listed, "/projects", "/a/projects", "/b/projects")
    assert MARKED.findall(await answered(twice, "/b/projects/1")) == ["/b/projects"]


def paired(site: Site) -> Node:
    return ui.flow(listed(site.projects, "/other"), ui.back_link())


@pytest.mark.asyncio
async def test_a_screen_without_an_address_marks_nothing(site: Site) -> None:
    site.build = partial(listed, "/projects", "/acme/projects")
    for routes, target, headers in (
        ([Mount("/{tenant}", routes=site.routes)], "/acme/projects/1", {}),
        ([Host("a.test", app=Mount("", routes=site.routes))], "/projects/1", {"host": "a.test"}),
        ([*site.routes, Mount("/acme", routes=site.routes)], "/projects/1", {}),
    ):
        assert MARKED.findall(await answered(routes, target, headers=headers)) == []

    # one whose parent is not served, nor the parent of that
    alone = declared(site.task)
    assert MARKED.findall(await answered(alone, "/projects/1/tasks/2")) == []
    site.build = ui.back_link
    with pytest.raises(MarkupError, match=r"project is not the handler of any route"):
        await answered(alone, "/projects/1/tasks/2")

    # the parent alone is missing: the grandparent is an ancestor all the same
    site.build = partial(listed, "/projects")
    routes = declared(site.task, site.projects)
    assert MARKED.findall(await answered(routes, "/projects/1/tasks/2")) == ["/projects"]


@pytest.mark.asyncio
async def test_a_request_no_address_is_written_as_marks_by_its_path_and_never_fails() -> None:
    build: Build = partial(listed, "/list")

    @screen("/list")
    async def listing(tags: Sequence[str] = ("a",)) -> Response:
        return PlainTextResponse(render(build()))

    @screen("/list/{name}", parent=listing)
    async def item(name: str) -> Response:
        return PlainTextResponse(render(build()))

    @screen("/at/{when}")
    async def moment(when: datetime) -> Response:
        return PlainTextResponse(render(build()))

    @screen("/below/{when}", parent=moment)
    async def below(when: datetime) -> Response:
        return PlainTextResponse(render(build()))

    @screen("/tagged")
    async def tagged(held: Tagged) -> Response:
        return Response()

    @screen("/tagged/{key}", parent=tagged)
    async def tag(key: int, held: Tagged) -> Response:
        return PlainTextResponse(render(build()))

    routes = declared(listing, item, moment, below, tagged, tag)
    # the list is cleared, which no address of ``at`` says
    cleared = "/list?pv-lists=tags"
    assert MARKED.findall(await answered(routes, cleared)) == ["/list"]
    build = partial(listed, "/list", "/list?tags=b")
    assert MARKED.findall(await answered(routes, cleared)) == []
    # below it, with the list cleared as well: the parent is an ancestor all the same
    build = partial(listed, "/tagged")
    for target in ("/tagged/1?name=x&pv-lists=tags", "/tagged/1?name=x&tags=b"):
        assert MARKED.findall(await answered(routes, target)) == ["/tagged"]

    build = partial(listed, "/list")
    # a segment a browser never sends, and a moment past the calendar in UTC
    assert MARKED.findall(await answered(routes, "/list/..")) == ["/list"]
    early = "0001-01-01T00:00:00+05:00"
    assert MARKED.findall(await answered(routes, f"/at/{early}")) == []
    assert MARKED.findall(await answered(routes, f"/below/{early}")) == []


@pytest.mark.asyncio
async def test_what_is_no_screen_marks_nothing_and_answers_as_before() -> None:
    @screen("/here")
    async def here() -> Response:
        return Response()

    def build() -> Node:
        return ui.flow(listed("/here/x", "/other"), tabbed("/here/x"))

    async def handler() -> Response:
        return PlainTextResponse(render(build()))

    async def plain(request: Request) -> Response:
        return PlainTextResponse(render(build()))

    outside = render(build())
    assert "aria-current" not in outside
    for routes, method in (
        (declared(fragment("/here/x")(handler), here), "GET"),
        (declared(action("/here/x")(handler), here), "POST"),
        ([Route("/here/x", plain), *declared(here)], "GET"),
    ):
        app = application(ServerContext(), routes=routes)
        _, _, answer = await ask(app, method, "/here/x")
        assert answer.decode() == outside

    # and without the middleware a screen is not known either
    app = Starlette(routes=declared(screen("/here/x")(handler)))
    assert (await call(app, "GET", "/here/x"))[2].decode() == outside


# --- the language -------------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_the_language_a_request_carries_is_no_part_of_the_screen(site: Site) -> None:
    items = partial(listed, "/projects", site.project.at(1))
    marked = await site.marked("/projects/1?lang=pl", items, localized=True)
    assert marked == ["/projects/1?lang=pl"]
    assert await site.marked("/projects?lang=pl", items, localized=True) == ["/projects"]
    queries = partial(listed, site.projects, site.projects.at(q="x"))
    marked = await site.marked("/projects?lang=pl", queries, localized=True)
    assert marked == ["/projects?lang=pl"]
    site.build = ui.back_link
    answer = await answered(site.routes, "/projects/1?lang=pl", localized=True)
    assert 'href="/projects?lang=pl"' in answer


@pytest.mark.asyncio
@pytest.mark.parametrize("given", [True, False])
@pytest.mark.parametrize("made", [listed, tabbed])
async def test_a_parameter_of_the_handler_itself_is_not_the_language_carried(
    made: Callable[..., Node], given: bool
) -> None:
    build: Build = listed

    @screen("/t")
    async def text(lang: str = "en") -> Response:
        return PlainTextResponse(render(build()))

    async def plain(request: Request) -> Response:
        return PlainTextResponse(render(build()))

    async def marked(target: str) -> Sequence[str]:
        routes = [*declared(text), Route("/plain", plain)]
        answer = await answered(routes, target, localized=True)
        return [*MARKED.findall(answer), *MARKED_TAB.findall(answer)]

    def shown(*items: Address, current: Address) -> Build:
        return partial(made, *items, current=current if given else None)

    build = shown(text.at(lang="pl"), text, current=text.at(lang="pl"))
    assert await marked("/t?lang=pl") == ["/t?lang=pl"]
    build = shown(text.at(lang="pl"), text, current=text)
    assert await marked("/t" if not given else "/t?lang=pl") == ["/t"]
    # a text of the same address is the same item
    build = shown(text.at(lang="pl"), "/other", current="/t?lang=pl")
    assert await marked("/t?lang=pl") == ["/t?lang=pl"]
    build = shown("/t?lang=pl", text, current=text.at(lang="pl"))
    assert await marked("/t?lang=pl") == ["/t?lang=pl"]
    # and one of another address is another one
    build = shown("/t?lang=pl", text, current=text)
    assert await marked("/t" if not given else "/t?lang=pl") == ["/t"]
    if given:
        # a plain handler and a text are compared without it, as ever
        for current in (plain, "/plain", "/plain?lang=pl"):
            build = shown(plain, "/other", current=current)
            assert await marked("/plain?lang=pl") == ["/plain?lang=pl"]


# --- the link back ------------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_a_back_link_leads_to_the_parent(site: Site) -> None:
    site.build = ui.back_link
    answer = await answered(site.routes, "/projects/7/tasks/2?q=x")
    assert answer.startswith('<a href="/projects/7"')
    assert "<svg" in answer
    assert 'aria-hidden="true"' in answer
    assert "data-mirrored" in answer
    assert answer.endswith("Back</a>")
    # the parent has its default, not the value the child has under the same name
    assert 'href="/projects"' in await answered(site.routes, "/projects/7?tab=open")

    site.build = partial(ui.back_link, "All projects", href=site.projects.at(sort="date"))
    answer = await answered(site.routes, "/projects/7/tasks/2")
    assert 'href="/projects?sort=date"' in answer
    assert answer.endswith("All projects</a>")


@pytest.mark.asyncio
async def test_a_back_link_is_worded_in_the_language_of_the_request(site: Site) -> None:
    site.build = ui.back_link
    app = application(
        ServerContext(),
        routes=site.routes,
        localization=Localization(
            languages=[
                Language(texts=Texts()),
                Language(texts=Texts(lang="pl", back_link_label="Wróć")),
            ],
            default="en",
        ),
    )
    assert (await ask(app, "GET", "/projects/7?lang=pl"))[2].decode().endswith("Wróć</a>")


@pytest.mark.asyncio
async def test_a_back_link_without_a_parent_is_refused(site: Site) -> None:
    site.build = ui.back_link
    with pytest.raises(MarkupError, match=r"projects has none: declare it, .*parent=.* href="):
        await answered(site.routes, "/projects")

    async def handler() -> Response:
        return site.answer()

    async def plain(request: Request) -> Response:
        return site.answer()

    for routes in ([Route("/x", plain)], declared(fragment("/x")(handler))):
        with pytest.raises(MarkupError, match=r"no declared screen is being served.* href="):
            await answered(routes, "/x")

    with pytest.raises(MarkupError, match="no declared screen is being served"):
        ui.back_link()

    # with an address it needs neither
    assert 'href="/up"' in render(ui.back_link(href="/up"))


# --- the request --------------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_requests_at_once_each_see_their_own_screen() -> None:
    count = 8
    arrived = asyncio.Barrier(count)

    @screen("/")
    async def home() -> Response:
        return Response()

    async def answer() -> Response:
        # every request is in its handler before any is answered
        await arrived.wait()
        items = [one.at(n) for n in range(count)] + [other.at(n) for n in range(count)]
        await asyncio.sleep(0)
        return PlainTextResponse(render(listed(*items)) + current_request().url.path)

    @screen("/one/{n}", parent=home)
    async def one(n: int) -> Response:
        return await answer()

    @screen("/other/{n}", parent=home)
    async def other(n: int) -> Response:
        return await answer()

    app = application(ServerContext(), routes=declared(home, one, other))
    targets = [f"/{'one' if n % 2 else 'other'}/{n}" for n in range(count)]
    async with app.router.lifespan_context(app):
        answers = await asyncio.gather(*(call(app, "GET", target) for target in targets))

    for target, (_, _, body) in zip(targets, answers, strict=True):
        assert MARKED.findall(body.decode()) == [target]
        assert body.decode().endswith(target)


@pytest.mark.asyncio
async def test_a_whole_page_marks_its_item_and_leads_back() -> None:
    def shell(title: str, *, leading: Node = None) -> Response:
        return page(title, listed(tasks), ui.header_bar(title, leading=leading))

    @screen("/tasks")
    async def tasks() -> Response:
        return shell("Tasks")

    @screen("/tasks/{key}", parent=tasks)
    async def task(key: int) -> Response:
        return shell("Task", leading=ui.back_link())

    routes = declared(tasks, task)
    assert MARKED.findall(await answered(routes, "/tasks")) == ["/tasks"]
    answer = await answered(routes, "/tasks/1")
    assert MARKED.findall(answer) == ["/tasks"]
    assert re.search(r'<header[^>]*><a href="/tasks"', answer) is not None


def test_an_endpoint_of_a_parent_is_no_parent() -> None:
    declared_parent = taking("/p", int, 1)
    with pytest.raises(TypeError, match="another screen"):
        screen("/c", parent=Endpoint(declared_parent))  # pyright: ignore[reportArgumentType]
