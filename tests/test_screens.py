import asyncio
import copy
import sys
from collections.abc import (
    AsyncGenerator,
    Awaitable,
    Callable,
    Mapping,
    MutableSequence,
    Sequence,
    Set,
)
from dataclasses import FrozenInstanceError
from datetime import UTC, date, datetime, time, timedelta, timezone
from enum import Enum, StrEnum
from functools import partial, wraps
from types import ModuleType
from typing import Annotated, Any, Literal, get_args, get_origin
from urllib.parse import quote
from uuid import UUID
from zoneinfo import ZoneInfo

import pytest
from haiway import Alias, Sensitive, State, Verifier, ctx
from haiway.starlette import ServerContext
from haiway.starlette.application import application as haiway_application
from hypothesis import given, settings
from hypothesis import strategies as st
from starlette.applications import Starlette
from starlette.exceptions import HTTPException
from starlette.middleware import Middleware
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import PlainTextResponse, Response
from starlette.routing import BaseRoute, Host, Mount, Route, Router
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from paive import (
    Action,
    ActionHandler,
    Bounds,
    Download,
    Endpoint,
    FieldError,
    Formats,
    Language,
    Length,
    Localization,
    Node,
    ScreenHandler,
    Target,
    Texts,
    action,
    address,
    application,
    current_request,
    declared,
    download_response,
    event_stream_response,
    fragment,
    routing,
    screen,
    ui,
    update,
)
from paive._params import Parameters
from paive.binding import FieldKind
from paive.components import NavTab
from paive.markup import MarkupError, htmx, render
from tests._asgi import ask, call, surviving
from tests.test_telemetry import Recorder

HTMX = {"HX-Request": "true"}
WARSAW = ZoneInfo("Europe/Warsaw")
ID = UUID("12345678-1234-5678-1234-567812345678")


class Color(Enum):
    RED = 1
    BLUE = 2


class Shade(StrEnum):
    LIGHT = "light"
    DARK = "dark"


class Place(State):
    city: str = ""
    zip_code: Annotated[str, Alias("zip")] = ""


class Query(State):
    q: str = ""
    page: Annotated[int, Bounds(min=1)] = 1
    tags: Sequence[str] = ()
    open_only: Annotated[bool, Alias("open")] = False
    place: Place = Place()


type Tab = Literal["details", "history"]
type Received = MutableSequence[Mapping[str, Any]]

_REQUIRED = object()


def taking(
    path: str, kind: Any, default: Any = _REQUIRED, *, received: Received | None = None
) -> ScreenHandler[...]:
    """A screen with one parameter, ``value``, of any type."""

    async def handler(value: Any) -> Response:
        if received is not None:
            received.append({"value": value})

        return PlainTextResponse("ok")

    handler.__annotations__ = {"value": kind}
    if default is not _REQUIRED:
        handler.__defaults__ = (default,)

    return screen(path)(handler)


async def written(target: Any, routes: Sequence[BaseRoute], **options: Any) -> str:
    """The address of ``target`` in a request of an application of ``routes``."""

    async def probe(request: Request) -> Response:
        return PlainTextResponse(address(target))

    app = application(ServerContext(), routes=[Route("/-probe", probe), *routes])
    status, _, body = await ask(app, "GET", "/-probe", **options)
    assert status == 200, body
    return body.decode()


async def opened(address: str, routes: Sequence[BaseRoute], *state: State) -> int:
    """The status of an address, sent as a browser sends it: encoded."""
    app = application(ServerContext(*state), routes=routes)
    async with app.router.lifespan_context(app):
        return (await call(app, "GET", address, encoded=True))[0]


async def read_back(handler: ScreenHandler[...], received: Received, value: Any) -> str:
    """The address ``.at`` writes for ``value``, asserted to be read as the same value."""
    routes = declared(handler)
    text = await written(handler.at(value=value), routes)
    received.clear()
    assert await opened(text, routes) == 200, text
    assert received == [{"value": value}], text
    return text


# a type, a value of it, how the value is written, what it is read by, and a text it refuses
TYPES: Sequence[tuple[Any, Any, str, FieldKind, str | None]] = (
    (str, "a b/c?d#e%f&g=h+é", "a%20b%2Fc", "text", None),
    (int, 7, "7", "int", "x"),
    (float, 1.5, "1.5", "float", "nan"),
    (date, date(2026, 12, 28), "2026-12-28", "date", "2026-13-01"),
    (time, time(8, 5), "08%3A05", "time", "25:00"),
    (
        datetime,
        datetime(2026, 12, 28, 9, 30, tzinfo=UTC),
        "2026-12-28T09%3A30%3A00Z",
        "datetime",
        "yesterday",
    ),
    (UUID, ID, str(ID), "uuid", "1234"),
    (Color, Color.BLUE, "2", "choice", "3"),
    (Shade, Shade.DARK, "dark", "choice", "dim"),
    (Literal["details", "history"], "history", "history", "choice", "nope"),
    (Literal[1, 2], 2, "2", "choice", "3"),
    (Tab, "history", "history", "choice", "nope"),
    (Shade | Literal["all"], "all", "all", "choice", "nope"),
    (Literal["all"] | Color, Color.BLUE, "2", "choice", "3"),
    (Annotated[int, Bounds(min=1, max=9)], 9, "9", "int", "10"),
    (Annotated[str, Length(max=3)], "abc", "abc", "text", "abcd"),
)


def _plain(kind: Any) -> Any:
    # haiway takes ``Annotated`` as the outermost annotation only
    return get_args(kind)[0] if get_origin(kind) is Annotated else kind


@pytest.mark.asyncio
@pytest.mark.parametrize(("kind", "value", "text", "read", "bad"), TYPES)
async def test_a_value_of_every_type_goes_through_the_path_and_the_query(
    kind: Any, value: Any, text: str, read: FieldKind, bad: str | None
) -> None:
    received: Received = []
    in_path = taking("/x/{value}", kind, received=received)
    if value == "a b/c?d#e%f&g=h+é":
        with pytest.raises(MarkupError, match="cannot write value"):
            in_path.at(value=value)

    else:
        assert await read_back(in_path, received, value) == f"/x/{text}"

    in_query = taking("/x", kind, received=received)
    assert (await read_back(in_query, received, value)).startswith("/x?value=")
    many = taking("/x", Sequence[_plain(kind)], received=received)
    assert (await read_back(many, received, (value, value))).count("value=") == 2
    received.clear()
    if bad is not None:
        assert await opened(f"/x/{bad}", declared(in_path)) == 404
        assert await opened(f"/x?value={bad}", declared(in_query)) == 404
        if kind is _plain(kind):
            assert await opened(f"/x?value={bad}", declared(many)) == 404

    assert await opened("/x", declared(in_query)) == 404
    assert await opened("/x?value=%20", declared(in_query)) == 404
    assert received == []


@pytest.mark.parametrize(("kind", "value", "text", "read", "bad"), TYPES)
def test_the_record_of_the_parameters_has_the_shape_of_every_type(
    kind: Any, value: Any, text: str, read: FieldKind, bad: str | None
) -> None:
    async def handler(one: Any, many: Any, some: Any, held: Any = None) -> Response:
        return Response()

    handler.__annotations__ = {
        "one": kind,
        "many": Sequence[_plain(kind)],
        "some": Set[_plain(kind)],
        "held": Annotated[_plain(kind) | None, Alias("kept")],
    }
    record = Parameters.of(handler, "/x/{one}")
    assert list(record.shapes) == ["one", "many", "some", "kept"]
    assert {shape.kind for shape in record.shapes.values()} == {read}
    assert [shape.many for shape in record.shapes.values()] == [False, True, True, False]
    assert [shape.required for shape in record.shapes.values()] == [True, True, True, False]
    assert record.in_path == {"one"}
    assert record.route == {"int": "/x/{one:int}", "uuid": "/x/{one:uuid}"}.get(read, "/x/{one}")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("kind", "default", "value", "expected"),
    [
        (bool, _REQUIRED, True, "/x?value=true"),
        (bool, _REQUIRED, False, "/x"),
        (bool, True, True, "/x?value=true"),
        (bool, True, False, "/x"),
        (bool, False, False, "/x"),
        (int, 1, 1, "/x"),
        (int, 1, -5, "/x?value=-5"),
        (float, 1.0, 1e300, "/x?value=1e%2B300"),
        (str, "", "", "/x"),
        (str, "a", " a ", "/x?value=+a+"),
        (str, "", "a\r\nb\x00\U0001f600", "/x?value=a%0D%0Ab%00%F0%9F%98%80"),
        (str | None, None, None, "/x"),
        (str | None, "a", "b", "/x?value=b"),
        (Sequence[str], (), (), "/x"),
        (Sequence[str], ("a",), ("a",), "/x"),
        (Sequence[str], ("a",), ("b", "a", "b"), "/x?value=b&value=a&value=b"),
        (Sequence[Tab], (), ("history", "details"), "/x?value=history&value=details"),
        (Set[int], frozenset(), frozenset({2, 1}), "/x?value=1&value=2"),
        (Set[Shade], frozenset(), frozenset(Shade), "/x?value=dark&value=light"),
        (Sequence[str] | None, None, None, "/x"),
        (
            datetime,
            _REQUIRED,
            datetime(2026, 7, 1, 12, 0, 0, 123456, tzinfo=WARSAW),
            "/x?value=2026-07-01T10%3A00%3A00.123456Z",
        ),
    ],
)
async def test_a_value_is_written_so_that_it_is_read_back(
    kind: Any, default: Any, value: Any, expected: str
) -> None:
    received: Received = []
    handler = taking("/x", kind, default, received=received)
    assert await read_back(handler, received, value) == expected


@pytest.mark.asyncio
@pytest.mark.parametrize("fold", [0, 1])
async def test_a_moment_is_the_same_in_any_time_zone_and_in_an_hour_shown_twice(fold: int) -> None:
    received: Received = []
    handler = taking("/x", datetime, received=received)
    repeated = datetime(2026, 10, 25, 2, 30, fold=fold, tzinfo=WARSAW)
    routes = declared(handler)
    text = await written(handler.at(repeated), routes)
    assert text == f"/x?value=2026-10-25T0{fold}%3A30%3A00Z"
    # opened where the clocks are others
    assert await opened(text, routes, Formats(time_zone="Asia/Tokyo")) == 200
    assert received[0]["value"].astimezone(UTC) == repeated.astimezone(UTC)
    # the same in a sequence and in a set
    for many in (taking("/x", Sequence[datetime]), taking("/x", Set[datetime])):
        assert many.at([repeated]).query == {"value": f"2026-10-25T0{fold}:30:00Z"}


@pytest.mark.parametrize(
    ("kind", "default", "value"),
    [
        (str, _REQUIRED, ""),
        (str, _REQUIRED, " \n"),
        (str, "a", ""),
        (str, "", " "),
        (str, _REQUIRED, "\ud800"),
        (str, _REQUIRED, 7),
        (int, _REQUIRED, "7"),
        (int, _REQUIRED, True),
        pytest.param(int, _REQUIRED, 10**5000, id="digits"),
        (Annotated[int, Bounds(min=1)], _REQUIRED, 0),
        (Annotated[str, Length(max=2)], _REQUIRED, "abc"),
        (float, _REQUIRED, float("nan")),
        (float, _REQUIRED, float("inf")),
        (str | None, "a", None),
        (int | None, 1, None),
        (Sequence[str], ("a",), ()),
        (Sequence[str], _REQUIRED, ()),
        (Sequence[str], (), ("a", " ")),
        (Sequence[str] | None, None, ()),
        (datetime, _REQUIRED, datetime(2026, 1, 1)),
        (datetime, _REQUIRED, datetime(1, 1, 1, tzinfo=timezone(timedelta(hours=14)))),
        (date, _REQUIRED, datetime(2026, 1, 1)),
        (time, _REQUIRED, time(8, 5, 0, 1)),
        (time, _REQUIRED, time(8, 5, tzinfo=UTC)),
        (Tab, _REQUIRED, "nope"),
        (Color, _REQUIRED, 9),
    ],
)
def test_a_value_no_address_is_read_back_as_is_refused(kind: Any, default: Any, value: Any) -> None:
    with pytest.raises(MarkupError, match=r"handler\.at"):
        taking("/x", kind, default).at(value=value)


@pytest.mark.parametrize(
    ("path", "kind", "value"),
    [
        ("/x/{value}", str, "a/b"),
        ("/x/{value}", str, "."),
        ("/x/{value}", str, ".."),
        ("/x/{value}", str, ""),
        ("/x/{value}", str, " "),
        ("/x/{value}", int, -1),
        ("/x/{value:path}", str, "../secret"),
        ("/x/{value:path}", str, "a/./b"),
        ("/x/{value:path}", str, "a\nb"),
        ("/x/{value:path}", str, ""),
        # the browser reads ``//evil.example`` as another host
        ("/{value:path}", str, "/evil.example"),
    ],
)
def test_a_path_which_leads_elsewhere_is_refused(path: str, kind: Any, value: Any) -> None:
    with pytest.raises(MarkupError, match="cannot write value"):
        taking(path, kind).at(value=value)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("path", "value"),
    [
        ("/x/{value}", "a b?c#d%2Fé+&\\;:@"),
        ("/x/{value}", "%2e%2e"),
        ("/x/{value}", "{value}"),
        ("/x/{value}", " a\n"),
        ("/x-{value}.csv", ".."),
        ("/x/{value:path}", "a//b/c d/"),
        ("/{value:path}", "a/b?c"),
    ],
)
async def test_an_odd_text_of_a_path_is_read_back(path: str, value: str) -> None:
    received: Received = []
    await read_back(taking(path, str, received=received), received, value)


def test_two_parameters_of_one_segment_are_refused_where_they_split_otherwise() -> None:
    @screen("/{first}-{last}")
    async def span(first: str, last: str) -> Response:
        return Response()

    assert span.at("a-b", "c") == Endpoint(span, first="a-b", last="c")
    with pytest.raises(MarkupError, match="cannot write first, last"):
        span.at("a", "b-c")


async def _status(handler: ScreenHandler[...], target: str) -> int:
    return (await call(Starlette(routes=declared(handler)), "GET", target))[0]


ANY_TEXT = st.one_of(
    st.text(max_size=30),
    st.text(alphabet="0123456789+-:.TZeE_/ \u0663", max_size=40),
    st.datetimes().map(str),
    st.integers().map(str),
    st.sampled_from(["0001-01-01T00:00+14:00", "9999-12-31T23:59-14:00", "1" * 5000]),
)


@pytest.mark.parametrize("kind", [kind for kind, *_ in TYPES])
@given(text=ANY_TEXT)
@settings(max_examples=60, deadline=None)
def test_no_text_of_an_address_is_a_failure_of_the_server(kind: Any, text: str) -> None:
    in_path, in_query = taking("/x/{value}", kind), taking("/x", kind)
    many = taking("/x", Sequence[_plain(kind)], ())
    for zone in ("UTC", "Europe/Warsaw"):
        with ctx.updating(Formats(time_zone=zone)):
            assert asyncio.run(_status(in_path, f"/x/{text.replace('?', '')}")) in (200, 404, 307)
            for handler in (in_query, many):
                target = f"/x?value={quote(text)}"
                assert asyncio.run(_status(handler, target)) in (200, 404)


@given(value=st.text(max_size=20), path=st.sampled_from(["/x", "/x/{value}", "/{value:path}"]))
@settings(max_examples=150, deadline=None)
def test_any_text_is_read_back_or_refused(value: str, path: str) -> None:
    received: Received = []
    handler = taking(path, str, received=received)
    try:
        handler.at(value=value)

    except MarkupError:
        return

    asyncio.run(read_back(handler, received, value))


@given(
    value=st.one_of(
        st.floats(),
        st.integers(),
        st.times(),
        st.dates(),
        st.datetimes(timezones=st.sampled_from([UTC, WARSAW, ZoneInfo("America/St_Johns")])),
    )
)
@settings(max_examples=150, deadline=None)
def test_any_value_is_read_back_or_refused(value: Any) -> None:
    received: Received = []
    handler = taking("/x", type(value), received=received)
    try:
        target = handler.at(value=value)

    except MarkupError:
        return

    if isinstance(value, datetime):
        # the hour the clocks repeat is equal to no datetime of another zone
        value = value.astimezone(UTC)

    assert set(target.query) == {"value"}
    asyncio.run(read_back(handler, received, value))


@pytest.mark.asyncio
@pytest.mark.parametrize("digits", [19, 4300, 4301, 100_000])
async def test_a_number_of_any_length_is_no_failure(digits: int) -> None:
    received: Received = []
    in_path = taking("/x/{value}", int, received=received)
    in_query = taking("/x", int, received=received)
    text = "9" * digits
    expected = 200 if digits <= sys.get_int_max_str_digits() else 404
    assert await opened(f"/x/{text}", declared(in_path)) == expected
    assert await opened(f"/x?value={text}", declared(in_query)) == expected


@pytest.mark.asyncio
async def test_a_state_parameter_is_the_query_read_as_a_form() -> None:
    received: Received = []

    @screen("/tasks/{task_id}")
    async def tasks(query: Query, task_id: int, *, tab: Tab = "details") -> Response:
        received.append({"query": query, "task_id": task_id, "tab": tab})
        return PlainTextResponse("ok")

    routes = declared(tasks)
    given_query = Query(
        q="a b", page=3, tags=("x", "y"), open_only=True, place=Place(city="Łódź", zip_code="90")
    )
    text = await written(tasks.at(given_query, 7, tab="history"), routes)
    assert text == (
        "/tasks/7?q=a+b&page=3&tags=x&tags=y&open=true"
        "&place.city=%C5%81%C3%B3d%C5%BA&place.zip=90&tab=history"
    )
    assert await opened(text, routes) == 200
    assert received.pop() == {"query": given_query, "task_id": 7, "tab": "history"}
    # the defaults are left out, what is unknown is ignored and the path is not taken from the query
    assert await written(tasks.at(Query(), 7), routes) == "/tasks/7"
    assert await opened("/tasks/7?task_id=8&utm=x&query=y&pv-lists=tags&pv-lists=no", routes) == 200
    assert received.pop() == {"query": Query(), "task_id": 7, "tab": "details"}
    assert await opened("/tasks/7?page=0", routes) == 404
    with pytest.raises(MarkupError, match=r"cannot write query\.page"):
        tasks.at(Query(page=0), 7)


@pytest.mark.asyncio
async def test_a_moment_in_an_address_is_one_text_or_the_two_of_a_form() -> None:
    received: Received = []

    class Window(State):
        until: Annotated[datetime | None, Alias("to")] = None

    @screen("/runs/{at}")
    async def runs(at: datetime, window: Window, since: datetime | None = None) -> Response:
        received.append({"at": at, "window": window, "since": since})
        return PlainTextResponse("ok")

    routes = declared(runs)
    at = datetime(2026, 1, 31, 8, 5, tzinfo=UTC)
    whole = "/runs/2026-01-31T08:05:00Z?to=2026-01-31T08:05:00Z&since=2026-01-31T08:05:00Z"
    assert (await written(runs.at(at, Window(until=at), at), routes)).replace("%3A", ":") == whole
    expected = {"at": at, "window": Window(until=at), "since": at}
    assert await opened(whole, routes) == 200
    assert received.pop() == expected
    # as a form with the method "get" sends it; the path is not taken from the query
    base = "/runs/2026-01-31T08:05"
    sent = "since-date=2026-01-31&since-time=08:05&to-date=2026-01-31&to-time=08:05"
    assert await opened(f"{base}?{sent}&at-date=2027-01-01&at-time=09:00", routes) == 200
    assert received.pop() == expected
    blank = "since-date=&since-time=&to-date=&to-time="
    assert await opened(f"{base}?{blank}", routes) == 200
    assert received.pop() == {"at": at, "window": Window(), "since": None}
    # half of a moment is none
    assert await opened(f"{base}?since-date=2026-01-31&since-time=", routes) == 404


def test_a_parameter_sent_as_a_half_of_a_moment_is_refused() -> None:
    async def runs(
        since: datetime | None = None, day: Annotated[str, Alias("since-date")] = ""
    ) -> Response:
        return PlainTextResponse("ok")

    with pytest.raises(TypeError, match="since-date"):
        screen("/runs")(runs)


@pytest.mark.asyncio
async def test_a_state_parameter_may_have_a_default() -> None:
    received: Received = []

    class Listed(State):
        tags: Sequence[str] = ("a",)
        page: int = 1
        note: str | None = None

    @screen("/preset")
    async def preset(query: Listed = Listed(page=4)) -> Response:  # noqa: B008 - immutable
        received.append({"query": query})
        return PlainTextResponse("ok")

    @screen("/absent")
    async def absent(query: Listed | None = None) -> Response:
        received.append({"query": query})
        return PlainTextResponse("ok")

    routes = declared(preset, absent)
    for handler, value, expected in (
        (preset, Listed(page=4), "/preset"),
        (preset, Listed(page=1), "/preset?page=1"),
        (absent, None, "/absent"),
        # left out, every default would read as ``None``
        (absent, Listed(), "/absent?tags=a&page=1"),
        (absent, Listed(page=2, note="n"), "/absent?tags=a&page=2&note=n"),
    ):
        text = await written(handler.at(query=value), routes)
        assert text == expected
        assert await opened(text, routes) == 200
        assert received.pop() == {"query": value}

    # a filter form which cleared its list says so by the key of the lists; ``.at`` cannot
    assert await opened("/preset?pv-lists=tags", routes) == 200
    assert received.pop() == {"query": Listed(tags=(), page=4)}
    with pytest.raises(MarkupError, match="cannot write query"):
        preset.at(Listed(tags=()))


@pytest.mark.asyncio
async def test_what_a_verifier_refuses_is_no_address() -> None:
    def even(value: int) -> int:
        if value % 2:
            raise FieldError("Give an even number")

        return value

    handler = taking("/x/{value}", Annotated[int, Verifier(even)])
    assert await opened("/x/2", declared(handler)) == 200
    assert await opened("/x/3", declared(handler)) == 404
    with pytest.raises(MarkupError, match="cannot write"):
        handler.at(3)


@screen("/")
async def home(q: str = "", archived: bool = True) -> Response:
    return PlainTextResponse(f"home {q} {archived}")


@screen("/tasks/{task_id}")
async def task_page(task_id: int, *, tab: Tab = "details") -> Response:
    return PlainTextResponse(f"task {task_id} {tab}")


@screen("/tasks/new")
async def new_task() -> Response:
    return PlainTextResponse("new")


@screen("/list")
async def listing(query: Query) -> Response:
    return PlainTextResponse(f"list {query.page}")


@fragment("/tasks/{task_id}/history")
async def history(task_id: int) -> Response:
    return PlainTextResponse(f"history {task_id}")


@action("/tasks/{task_id}", method="put")
async def save_task(task_id: int) -> Response:
    return update(navigate=task_page.at(task_id))


@action("/tasks")
async def add_task() -> Response:
    return update(navigate=home)


async def plain(request: Request) -> Response:
    return PlainTextResponse("plain")


ALL = (home, task_page, new_task, listing, history, save_task, add_task)


def test_calling_a_handler_calls_its_function() -> None:
    assert asyncio.run(_body(task_page(7, tab="history"))) == b"task 7 history"


async def _body(answer: Awaitable[Response]) -> bytes:
    return bytes((await answer).body)


def test_a_handler_is_immutable_and_itself() -> None:
    with pytest.raises(FrozenInstanceError):
        task_page.parameters = home.parameters  # pyright: ignore[reportAttributeAccessIssue]

    assert task_page != screen("/tasks/{task_id}")(task_page.parameters.function)
    assert copy.copy(task_page.at(7)) == task_page.at(7)


@pytest.mark.asyncio
async def test_a_declared_handler_is_an_address_wherever_one_is_taken() -> None:
    async def probe(request: Request) -> Response:
        return PlainTextResponse(
            render(
                htmx.fragment(
                    ui.link("Task", href=task_page.at(task_id=7, tab="history")),
                    ui.link("Home", href=home),
                    ui.link("List", href=listing),
                    ui.button("Save", Action(endpoint=save_task.at(7))),
                    ui.button("Add", Action(endpoint=add_task)),
                    ui.lazy(endpoint=history.at(7)),
                )
            )
        )

    app = application(ServerContext(), routes=[*declared(*ALL), Route("/-probe", probe)])
    _, _, body = await ask(app, "GET", "/-probe")
    html = body.decode()
    assert 'href="/tasks/7?tab=history"' in html
    # an address without a query would read as ``False`` what is ``True`` by default
    assert 'href="/?archived=true"' in html
    assert 'href="/list"' in html
    assert 'hx-put="/tasks/7"' in html
    assert 'hx-post="/tasks"' in html
    assert 'hx-get="/tasks/7/history"' in html


def _pushed(address: Any, panel: str = "panel", /) -> Node:
    return ui.nav_tabs(
        NavTab(label="Tab", endpoint="/part", push_url=address),
        target=Target(id=panel),
        label="Tabs",
        current="/part",
    )


@pytest.mark.asyncio
async def test_the_address_bar_shows_a_page_never_a_fragment_or_an_action() -> None:
    @fragment("/part")
    async def unserved_part() -> Response:
        return Response()

    async def probe(request: Request) -> Response:
        for target, shows in (
            (history.at(1), r"<fragment \S+history> .*screen which shows it"),
            (unserved_part, r"<fragment \S+unserved_part> .*screen which shows it"),
            (add_task, r"<action \S+add_task> .*screen which shows what changed"),
        ):
            match = rf"{shows}"
            with pytest.raises(MarkupError, match=match) as refused:
                _pushed(target)

            assert "is no page to put in the address bar" in str(refused.value)

        with pytest.raises(MarkupError, match=r"<fragment \S+history> is no page to put in"):
            ui.button("History", Action(endpoint=history.at(1), push_url=True))

        with pytest.raises(MarkupError, match=r"<action \S+add_task> is no page to put in"):
            ui.button("Add", Action(endpoint=add_task, push_url=True))

        return PlainTextResponse(
            render(
                htmx.fragment(
                    _pushed(task_page.at(task_id=7)),
                    # a handler which is not declared, and a text, are as they were
                    _pushed(probe, "other"),
                    _pushed("/text", "third"),
                    ui.button("Home", Action(endpoint=home, push_url=True)),
                    ui.button("Probe", Action(endpoint=probe, push_url=True)),
                    ui.button("Part", Action(endpoint=history.at(1), push_url="/tasks/1")),
                    ui.button("Quiet", Action(endpoint=history.at(1), push_url=False)),
                )
            )
        )

    app = application(ServerContext(), routes=[*declared(*ALL), Route("/-probe", probe)])
    status, _, body = await ask(app, "GET", "/-probe")
    assert status == 200
    html = body.decode()
    for pushed in ("/tasks/7", "/-probe", "/text", "true", "/tasks/1", "false"):
        assert f'hx-push-url="{pushed}"' in html


@pytest.mark.asyncio
async def test_a_page_is_navigated_to_and_an_action_is_not() -> None:
    routes = declared(*ALL)
    app = application(ServerContext(), routes=routes)
    _, headers, _ = await ask(app, "PUT", "/tasks/7", headers={"HX-Request": "true"})
    assert "/tasks/7" in str(headers)

    async def probe(request: Request) -> Response:
        # refused by what it is, also where nothing serves it
        for target, instead in (
            (save_task.at(1), r"<action \S+save_task> .*screen .*Action\(endpoint=\.\.\.\)"),
            (add_task, r"<action \S+add_task> .*screen"),
            (history.at(1), r"<fragment \S+history> .*screen .*view.*Download\(endpoint="),
            (unserved_part, r"<fragment \S+unserved_part> .*screen"),
        ):
            with pytest.raises(MarkupError, match=rf"{instead}") as refused:
                update(navigate=target)

            assert "is no page to navigate to" in str(refused.value)

        # the file a fragment sends is saved, and the page stays
        update(navigate=Download(endpoint=history.at(1)))

        with pytest.raises(MarkupError, match=r"takes post, not 'get': <action \S+> is a change"):
            render(ui.link("Add", href=add_task))

        with pytest.raises(MarkupError, match=r"takes put, not 'post': <action \S+> is a change"):
            render(ui.button("Save", Action(endpoint=save_task.at(1), method="post")))

        with pytest.raises(MarkupError, match=r"not 'post': <screen \S+> only shows .*@action"):
            render(ui.button("Send", Action(endpoint=home, method="post")))

        with pytest.raises(MarkupError, match=r"task_page has parameters .*\.at\(\.\.\.\)"):
            address(task_page)

        with pytest.raises(MarkupError, match=r"handler has parameters"):
            address(taking("/x", int))

        with pytest.raises(MarkupError, match=r"unserved.*routed by declared"):
            address(unserved)

        return PlainTextResponse(address(Endpoint(task_page, task_id=7)))

    @screen("/unserved")
    async def unserved() -> Response:
        return Response()

    @fragment("/part")
    async def unserved_part() -> Response:
        return Response()

    app = application(ServerContext(), routes=[*routes, Route("/-probe", probe)])
    assert (await ask(app, "GET", "/-probe"))[2] == b"/tasks/7"


@pytest.mark.asyncio
async def test_a_declared_handler_is_found_by_itself_alone() -> None:
    @screen("/here")
    async def here(archived: bool = True) -> Response:
        # neither reads what an address without a query leaves out
        for other in (current_request().scope["endpoint"], here.parameters.function):
            with pytest.raises(MarkupError, match=r"here is not .* is found by itself, not by its"):
                address(other)

        return PlainTextResponse(address(here))

    app = application(ServerContext(), routes=declared(here))
    assert (await ask(app, "GET", "/here"))[2] == b"/here?archived=true"


@pytest.mark.asyncio
async def test_a_declared_handler_given_to_a_route_is_refused() -> None:
    raw: Any = task_page
    message = r"Route\('/raw', \.\.\.\) is given the declared handler .*task_page.*declared\("
    for routes in (
        [Route("/raw", raw)],
        [Mount("/a", routes=[Mount("/b", routes=[Route("/raw", raw)])])],
        [Mount("/a", app=Starlette(routes=[Route("/raw", raw)]))],
        [Host("a.example", app=Router([Route("/raw", raw)]))],
    ):
        with pytest.raises(ValueError, match=message):
            application(ServerContext(), routes=routes)

    async def probe(request: Request) -> Response:
        with pytest.raises(MarkupError, match=message):
            address(probe)

        return PlainTextResponse("ok")

    # an application made otherwise, once its routes are looked through
    app = haiway_application(
        ServerContext(),
        routes=[Route("/-probe", probe), Route("/raw", raw)],
        middleware=[routing()],
    )
    assert (await ask(app, "GET", "/-probe"))[2] == b"ok"


@pytest.mark.asyncio
async def test_an_endpoint_written_by_hand_is_one_the_handler_reads() -> None:
    anything = taking("/{value:path}", str)
    rest = taking("/files/{value:path}", str)
    name = taking("/names/{value}", str)
    listed = taking("/listed", Annotated[int, Bounds(min=1)], 1)
    routes = declared(anything, rest, name, listed, task_page)
    for target, expected in (
        (Endpoint(rest, value="a/b c"), "/files/a/b%20c"),
        (Endpoint(name, value=7), "/names/7"),
        (Endpoint(task_page, task_id="7", query={"tab": "history"}), "/tasks/7?tab=history"),
        # what the handler does not name is kept, as it is ignored when read
        (Endpoint(listed, query={"utm": ["a", "b"], "value": 2}), "/listed?utm=a&utm=b&value=2"),
    ):
        assert await written(target, routes) == expected

    refused: Sequence[Endpoint] = (
        Endpoint(anything, value="/evil.example"),
        Endpoint(rest, value="../../n/1"),
        Endpoint(name, value=".."),
        Endpoint(name, value=" "),
        Endpoint(listed, query={"value": "zzz"}),
        Endpoint(listed, query={"value": 0}),
        Endpoint(task_page, task_id=7, query={"tab": "nope"}),
    )

    async def probe(request: Request) -> Response:
        for target in refused:
            with pytest.raises(MarkupError, match=r"does not read the address .*\.at\(\.\.\.\)"):
                address(target)

        # another set of parameters is told as for any route
        with pytest.raises(MarkupError, match=r"parameters \(task_id\), not with \(id=7\)"):
            address(Endpoint(task_page, id=7))

        # a plain handler is given what it is given
        return PlainTextResponse(address(Endpoint(probe, rest="/x", query={"tab": "nope"})))

    # after the others, which it would take the requests of
    app = application(ServerContext(), routes=[Route("/-probe/{rest:path}", probe), *routes])
    assert (await ask(app, "GET", "/-probe/x"))[2] == b"/-probe//x?tab=nope"


def test_at_is_called_as_the_function_is() -> None:
    call_it: Callable[..., Endpoint] = task_page.at
    for arguments, message in (
        ({}, "missing a required argument: 'task_id'"),
        ({"task_id": 1, "other": 2}, "unexpected keyword argument 'other'"),
    ):
        with pytest.raises(TypeError, match=rf"task_page\.at: .*{message}"):
            call_it(**arguments)

    with pytest.raises(TypeError, match="too many positional arguments"):
        call_it(1, "history")


@pytest.mark.asyncio
async def test_a_bad_address_is_a_404_page_or_toast_which_does_not_show_it() -> None:
    app = application(ServerContext(), routes=declared(*ALL))
    async with app.router.lifespan_context(app):
        for target in ("/tasks/x1x", "/tasks/7?tab=x1x", "/list?page=x1x", "/tasks/-1"):
            status, headers, body = await call(app, "GET", target)
            assert status == 404
            assert b"<html" in body
            assert b"x1x" not in body
            status, headers, body = await call(app, "GET", target, headers=HTMX)
            assert status == 404
            assert headers["hx-reswap"] == "none"
            assert b"<html" not in body
            assert b"x1x" not in body


@pytest.mark.asyncio
async def test_a_refused_value_is_not_recorded() -> None:
    recorder = Recorder()
    app = application(
        ServerContext(observability=recorder.observability()), routes=declared(task_page)
    )
    assert (await ask(app, "GET", "/tasks/7?tab=x1x"))[0] == 404
    assert "x1x" not in str((recorder.logs, recorder.events, recorder.metrics, recorder.attributes))


@pytest.mark.asyncio
async def test_a_handler_answers_its_method_alone() -> None:
    removing = action("/r/{key}", method="delete")(_keyed)
    patching = action("/p/{key}", method="patch")(_keyed)
    app = application(ServerContext(), routes=declared(*ALL, removing, patching))
    async with app.router.lifespan_context(app):
        for method, target, expected in (
            ("GET", "/tasks/7", 200),
            ("HEAD", "/tasks/7", 200),
            ("HEAD", "/tasks/7/history", 200),
            ("PUT", "/tasks/7", 200),
            ("POST", "/tasks", 200),
            ("DELETE", "/r/a", 200),
            ("PATCH", "/p/a", 200),
            ("GET", "/r/a", 405),
            ("HEAD", "/tasks", 405),
            ("POST", "/list", 405),
        ):
            status, headers, _ = await call(app, method, target)
            assert (status, method, target) == (expected, method, target)
            if target == "/r/a" and status == 405:
                assert headers["allow"] == "DELETE"

        # the check of the origin is above the routes
        crossed = {"Sec-Fetch-Site": "cross-site", "Host": "testserver"}
        assert (await call(app, "PUT", "/tasks/7", headers=crossed))[0] == 403

    # neither by the decorator nor by hand: a ``GET`` would pass the check of the origin
    any_method: Any = "get"
    with pytest.raises(ValueError, match="The method of an action is one of"):
        action("/x", method=any_method)(_keyed)

    with pytest.raises(ValueError, match="The method of an action is one of"):
        ActionHandler(removing.parameters, None, any_method)


async def _keyed(key: str) -> Response:
    return PlainTextResponse(key)


@pytest.mark.asyncio
async def test_what_a_handler_answers_and_raises_passes_unchanged() -> None:
    @fragment("/stream")
    async def stream() -> Response:
        async def events() -> AsyncGenerator[Any]:
            yield htmx.p("one")

        return event_stream_response(events())

    @fragment("/file")
    async def file() -> Response:
        return download_response(b"a,b", filename="x.csv")

    @screen("/gone")
    async def gone() -> Response:
        raise HTTPException(410, headers={"X-Why": "old"})

    @screen("/broken")
    async def broken() -> Response:
        raise RuntimeError("broken")

    app = application(ServerContext(), routes=declared(stream, file, gone, broken))
    async with app.router.lifespan_context(app):
        status, headers, body = await call(app, "GET", "/stream")
        assert (status, headers["content-type"].split(";")[0]) == (200, "text/event-stream")
        assert b"<p>one</p>" in body
        status, headers, body = await call(app, "GET", "/file")
        assert (status, body) == (200, b"a,b")
        assert "x.csv" in headers["content-disposition"]
        status, headers, _ = await call(app, "GET", "/gone")
        assert (status, headers["x-why"]) == (410, "old")
        with pytest.raises(RuntimeError, match="broken"):
            await call(app, "GET", "/broken")


@pytest.mark.asyncio
async def test_the_narrower_path_is_tried_first_whatever_the_order() -> None:
    def answering(path: str) -> ScreenHandler[...]:
        async def none() -> Response:
            return PlainTextResponse(path)

        async def one(x: str) -> Response:
            return PlainTextResponse(path)

        async def two(x: str, ext: str) -> Response:
            return PlainTextResponse(path)

        return screen(path)((none, one, two)[path.count("{")])

    paths = (
        "/{x:path}",
        "/{x:path}.csv",
        "/{x:path}/edit.csv",
        "/{x:path}/{ext}.csv",
        "/f/{x:path}",
        "/{x:path}/edit",
        "/a/{x}",
        "/a/b",
        "/a/{x}.csv",
        "/a/{x}.{ext}",
        "/a/{x}/c",
        "/a/b/{x}",
        "/{x}/b/c/d",
    )
    for order in (paths, paths[::-1]):
        app = application(ServerContext(), routes=declared(*map(answering, order)))
        async with app.router.lifespan_context(app):
            for target, expected in (
                ("/a/b", "/a/b"),
                ("/a/q", "/a/{x}"),
                ("/a/q.csv", "/a/{x}.csv"),
                ("/a/q.txt", "/a/{x}.{ext}"),
                ("/a/b/c", "/a/b/{x}"),
                ("/a/q/c", "/a/{x}/c"),
                ("/q/b/c/d", "/{x}/b/c/d"),
                ("/q/r/s/edit", "/{x:path}/edit"),
                ("/q/r/s", "/{x:path}"),
                ("/q/edit.csv", "/{x:path}/edit.csv"),
                ("/q/r.csv", "/{x:path}/{ext}.csv"),
                ("/q.csv", "/{x:path}.csv"),
                ("/f/q/edit.csv", "/f/{x:path}"),
            ):
                assert (await call(app, "GET", target))[2].decode() == expected, target


@pytest.mark.parametrize("path", ["/tasks/{other}", "/tasks/{task_id}", "/tasks/{rest:path}"])
def test_two_handlers_of_one_method_and_path_are_refused(path: str) -> None:
    async def other(other: str) -> Response:
        return Response()

    async def task_id(task_id: UUID) -> Response:
        return Response()

    async def rest(rest: str) -> Response:
        return Response()

    second = screen(path)({"{o": other, "{t": task_id, "{r": rest}[path[7:9]])
    with pytest.raises(ValueError, match=r"task_page \(/tasks/\{task_id:int\}\) and .*answer GET"):
        declared(task_page, second)

    # another method at the same path is another handler
    assert len(declared(second, save_task)) == 2


@pytest.mark.asyncio
async def test_plain_routes_keep_the_place_they_are_given() -> None:
    routes = [Route("/tasks/7", plain), *declared(*ALL), Route("/tasks/{name}", plain)]
    app = application(ServerContext(), routes=routes)
    async with app.router.lifespan_context(app):
        assert (await call(app, "GET", "/tasks/7"))[2] == b"plain"
        assert (await call(app, "GET", "/tasks/8"))[2] == b"task 8 details"
        assert (await call(app, "GET", "/tasks/new"))[2] == b"new"
        # no number: the route after the declared ones takes it
        assert (await call(app, "GET", "/tasks/eight"))[2] == b"plain"
        assert (await call(app, "GET", f"/tasks/{'9' * 5000}"))[2] == b"plain"


@pytest.mark.asyncio
async def test_mounted_handlers_resolve_below_their_mount_and_the_root_path() -> None:
    @screen("/where")
    async def where() -> Response:
        return PlainTextResponse(address(task_page.at(7)))

    once = [Mount("/admin", routes=declared(task_page, where))]
    twice = [*once, Mount("/other", routes=declared(task_page, where))]
    app = application(ServerContext(), routes=once)
    assert (await ask(app, "GET", "/admin/where"))[2] == b"/admin/tasks/7"
    app = application(ServerContext(), routes=once)
    assert (await ask(app, "GET", "/root/admin/where", root_path="/root"))[2] == (
        b"/root/admin/tasks/7"
    )
    app = application(ServerContext(), routes=twice)
    async with app.router.lifespan_context(app):
        assert (await call(app, "GET", "/other/where"))[2] == b"/other/tasks/7"
        assert (await call(app, "GET", "/admin/where"))[2] == b"/admin/tasks/7"

    # below a mount with a parameter there is no address, as for a plain handler
    app = application(
        ServerContext(), routes=[Mount("/{tenant}", routes=declared(task_page, where))]
    )
    async with app.router.lifespan_context(app):
        assert (await call(app, "GET", "/acme/tasks/7"))[2] == b"task 7 details"
        with pytest.raises(MarkupError, match="has path parameters"):
            await call(app, "GET", "/acme/where")


@pytest.mark.asyncio
async def test_a_handler_at_two_addresses_of_one_mount_is_refused_as_an_address() -> None:
    async def probe(request: Request) -> Response:
        with pytest.raises(MarkupError, match="new_task is routed at more than one address"):
            address(new_task)

        return PlainTextResponse("ok")

    routes = [
        *declared(new_task),
        Mount("/again", routes=declared(new_task)),
        Route("/-probe", probe),
    ]
    assert (await ask(application(ServerContext(), routes=routes), "GET", "/-probe"))[0] == 200


@pytest.mark.asyncio
async def test_the_language_of_the_request_is_carried() -> None:
    @screen("/where")
    async def where() -> Response:
        return PlainTextResponse(address(task_page.at(7, tab="history")) + " " + address(new_task))

    app = application(
        ServerContext(),
        routes=declared(where, task_page, new_task),
        localization=Localization(
            languages=[Language(texts=Texts()), Language(texts=Texts(lang="pl"))],
            default="en",
        ),
    )
    _, _, body = await ask(app, "GET", "/where?lang=pl")
    assert body == b"/tasks/7?tab=history&lang=pl /tasks/new?lang=pl"


@pytest.mark.asyncio
async def test_the_language_of_the_request_is_no_parameter_a_handler_has_itself() -> None:
    class Choice(State):
        language: Annotated[str, Alias("lang")] = "en"

    @screen("/t")
    async def text(lang: str = "en") -> Response:
        return PlainTextResponse(lang)

    @screen("/c")
    async def chosen(choice: Choice) -> Response:
        return PlainTextResponse(choice.language)

    @screen("/p/{lang}")
    async def within(lang: str) -> Response:
        return PlainTextResponse(lang)

    async def probe(request: Request) -> Response:
        targets = (
            *(text, text.at(lang="en"), text.at(lang="de"), chosen),
            *(within.at("de"), Endpoint(probe)),
        )
        return PlainTextResponse(" ".join(address(target) for target in targets))

    app = application(
        ServerContext(),
        routes=[*declared(text, chosen, within), Route("/w", probe)],
        localization=Localization(
            languages=[Language(texts=Texts()), Language(texts=Texts(lang="pl"))],
            default="en",
        ),
    )
    async with app.router.lifespan_context(app):
        assert (await call(app, "GET", "/w?lang=pl"))[2] == (
            b"/t /t /t?lang=de /c /p/de?lang=pl /w?lang=pl"
        )
        assert (await call(app, "GET", "/t"))[2] == b"en"


@pytest.mark.asyncio
async def test_a_request_is_recorded_as_one_of_a_plain_route() -> None:
    async def task_page(request: Request) -> Response:
        return PlainTextResponse("")

    recorded: MutableSequence[Sequence[Any]] = []
    routes = ([Route("/tasks/{task_id:int}", task_page)], declared(ALL[1]))
    for given_routes in routes:
        recorder = Recorder()
        app = application(
            ServerContext(observability=recorder.observability()), routes=given_routes
        )
        await ask(app, "GET", "/tasks/7")
        recorded.append(
            [
                {name: value for name, value in attributes.items() if "duration" not in name}
                for attributes in recorder.attributes
            ]
        )
        route = given_routes[0]
        recorded[-1].append((route.name, route.endpoint.__name__, route.path))

    assert recorded[0] == recorded[1]
    assert {"http.route": "/tasks/{task_id}"}.items() <= recorded[0][0].items()


def _module(name: str, **values: object) -> ModuleType:
    module = ModuleType(name)
    vars(module).update(values)
    return module


def test_a_module_serves_the_handlers_it_defines() -> None:
    here = sys.modules[__name__]
    found = declared(here)
    assert {route.name for route in found} == {
        handler.parameters.function.__name__ for handler in ALL
    }
    # one reached by the module and by its name, or by two names, is one route
    assert len(declared(here, task_page, task_page)) == len(ALL)
    assert len(declared(_module(__name__, one=task_page, two=task_page))) == 1
    assert declared() == ()
    # one imported from elsewhere is not served, which a module of imports alone says
    with pytest.raises(ValueError, match="The module pages defines no screen"):
        declared(_module("pages", task_page=task_page))


def test_what_is_no_source_of_handlers_is_refused() -> None:
    for wrong in (plain, "pages", [task_page], None):
        source: Any = wrong
        with pytest.raises(TypeError, match=r"declared takes modules and declared .* a Route"):
            declared(source)


def test_a_handler_is_declared_once() -> None:
    twice: Any = history
    with pytest.raises(TypeError, match=r"<fragment \S+history> is already declared"):
        screen("/history")(twice)

    for declare in (fragment("/again"), action("/again")):
        with pytest.raises(TypeError, match=r"<fragment \S+history> is already declared"):
            declare(twice)

    with pytest.raises(TypeError, match=r"is another screen, not <fragment \S+history>"):
        screen("/x", parent=twice)


@pytest.mark.parametrize(
    "path",
    [
        "",
        "tasks",
        "{task_id}",
        "//tasks",
        "/.",
        "/a/../{task_id}",
        "/{task_id}/.",
        "/tasks/{task_id:int}",
        "/tasks/{}",
        "/tasks/{task id}",
        "/tasks/{task_id",
        "/tasks?x",
        "/tasks#x",
        "/a%20b",
        "/a b",
        "/a\\b",
        "/{task_id}/{task_id}",
    ],
)
def test_a_path_which_is_none_is_refused(path: str) -> None:
    with pytest.raises(ValueError, match=r"The path|Duplicated param name"):
        taking(path.replace("task_id", "value"), int)


class Secret(State):
    token: Annotated[str, Sensitive] = ""


class Holder(State):
    page: int = 1


def _synchronous(value: int) -> Response:
    return Response()


async def _positional(value: int, /) -> Response:
    return Response()


async def _spread(*value: int) -> Response:
    return Response()


async def _named(**value: int) -> Response:
    return Response()


async def _bare(value) -> Response:
    return Response()


async def _undefined(value: Missing) -> Response:  # noqa: F821  # pyright: ignore
    return Response()


async def _crossed(page: int, holder: Holder) -> Response:
    return Response()


async def _twice(first: Holder, second: Holder) -> Response:
    return Response()


async def _lists(value: Annotated[Sequence[str], Alias("pv-lists")] = ()) -> Response:
    return Response()


async def _query(query: str) -> Response:
    return Response()


async def _generator() -> AsyncGenerator[Response]:
    yield Response()


async def _shadowing(updating: int) -> Response:
    return Response()


@pytest.mark.parametrize(
    ("path", "function", "message"),
    [
        ("/x", _synchronous, "is not an async function"),
        ("/x", _generator, "is not an async function"),
        ("/x", partial(_keyed, key="a"), "is not an async function"),
        ("/x", _positional, "_positional.value is positional-only"),
        ("/x", _spread, "_spread.value is positional-only"),
        ("/x", _named, "_named.value is positional-only"),
        ("/x", _bare, "_bare.value has no annotation"),
        ("/x", _undefined, "annotation which is not defined"),
        ("/x", _crossed, "_crossed.holder.page is sent as 'page'"),
        ("/x/{page}", _crossed, "_crossed.holder.page is sent as 'page'"),
        ("/x", _twice, "_twice.second.page is sent as 'page'"),
        ("/x", _lists, "pv-lists"),
        ("/x", _shadowing, "updating"),
        ("/x", plain, "plain.request has a type"),
        ("/x/{query}", _query, "the name is one of an Endpoint"),
        ("/x/{other}", _keyed, "names 'other', no parameter of _keyed"),
    ],
)
def test_a_function_an_address_cannot_call_is_refused(
    path: str, function: Any, message: str
) -> None:
    with pytest.raises(TypeError, match=message):
        screen(path)(function)


@pytest.mark.parametrize(
    ("path", "kind", "default", "message"),
    [
        ("/x", dict, _REQUIRED, "has a type"),
        ("/x", Mapping[str, int], _REQUIRED, "has a type"),
        ("/x", bytes, _REQUIRED, "has a type"),
        ("/x", int | str, _REQUIRED, "has a type"),
        ("/x", bool | None, None, "optional bool"),
        ("/x", int | None, _REQUIRED, "give it = None"),
        ("/x", Query | None, _REQUIRED, "give it = None"),
        ("/x", int, None, r"The default of .*handler\.value is not of its type"),
        ("/x", Tab, "nope", r"The default of .*handler\.value is not of its type"),
        ("/x", Annotated[int, Length(max=1)], _REQUIRED, "has a Length"),
        ("/x", Annotated[str, Bounds(min=1)], _REQUIRED, "has Bounds"),
        ("/x", Annotated[str, Sensitive], _REQUIRED, "is Sensitive"),
        ("/x/{value}", Annotated[str, Sensitive], _REQUIRED, "is Sensitive"),
        ("/x", Secret, _REQUIRED, r"value\.token is Sensitive"),
        ("/x", Annotated[Query, Sensitive], _REQUIRED, "marked Sensitive"),
        ("/x", Sequence[Query], _REQUIRED, "a sequence or a set of a State"),
        ("/x/{value}", int, 1, "no default"),
        ("/x/{value}", bool, _REQUIRED, "a single value, no bool"),
        ("/x/{value}", Sequence[str], _REQUIRED, "a single value, no bool"),
        ("/x/{value}", Query, _REQUIRED, "a single value, no bool"),
        ("/x/{value:path}", int, _REQUIRED, "which is for a str"),
    ],
)
def test_a_parameter_an_address_cannot_hold_is_refused(
    path: str, kind: Any, default: Any, message: str
) -> None:
    with pytest.raises(TypeError, match=message):
        taking(path, kind, default)


@pytest.mark.asyncio
async def test_a_bound_method_and_a_wrapped_function_are_handlers() -> None:
    class Desk:
        async def ticket(self, number: int) -> Response:
            return PlainTextResponse(f"ticket {number}")

    def traced(function: Any) -> Any:
        @wraps(function)
        async def around(*args: Any, **kwargs: Any) -> Response:
            response = await function(*args, **kwargs)
            response.headers["x-traced"] = "yes"
            return response

        return around

    @screen("/wrapped/{number}")
    @traced
    async def wrapped(number: int) -> Response:
        return PlainTextResponse(f"wrapped {number}")

    ticket = screen("/tickets/{number}")(Desk().ticket)
    routes = declared(ticket, wrapped)
    assert await written(ticket.at(3), routes) == "/tickets/3"
    app = application(ServerContext(), routes=routes)
    async with app.router.lifespan_context(app):
        assert (await call(app, "GET", "/tickets/3"))[2] == b"ticket 3"
        _, headers, body = await call(app, "GET", "/wrapped/4")
        assert (headers["x-traced"], body) == ("yes", b"wrapped 4")

    # in the body of a class it is a function which takes ``self``
    with pytest.raises(TypeError, match=r"self has no annotation"):
        screen("/x")(Desk.ticket)


class Reading(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        await request.body()
        return await call_next(request)


class Replacing:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        async def replaced() -> Message:
            message = await receive()
            return {**message, "body": message["body"].upper()}

        await self.app(scope, replaced, send)


class ReadingCurrent:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        await current_request().body()
        await self.app(scope, receive, send)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("middleware", "read"), [(Reading, b"sent"), (Replacing, b"SENT"), (ReadingCurrent, b"sent")]
)
async def test_the_current_request_is_the_one_the_middleware_passed_on(
    middleware: Any, read: bytes
) -> None:
    @action("/sent")
    async def sent() -> Response:
        return Response(await current_request().body())

    app = application(ServerContext(), routes=declared(sent), middleware=[Middleware(middleware)])
    async with app.router.lifespan_context(app), asyncio.timeout(5):
        assert (await call(app, "POST", "/sent", body=b"sent"))[2] == read


@pytest.mark.asyncio
async def test_a_mount_limits_the_body_a_handler_reads() -> None:
    @action("/sent")
    async def sent() -> Response:
        return Response(await current_request().body())

    routes = [Mount("/app", routes=declared(sent), max_body_size=3)]
    app = application(ServerContext(), routes=routes)
    async with app.router.lifespan_context(app):
        assert (await call(app, "POST", "/app/sent", body=b"abc"))[0] == 200
        assert (await call(app, "POST", "/app/sent", body=b"abcd"))[0] == 413


@pytest.mark.asyncio
async def test_a_state_refuses_its_values_with_a_field_error_and_fails_with_any_other() -> None:
    class Range(State):
        low: int = 0
        high: int = 9

        def __init__(self, **values: Any) -> None:
            super().__init__(**values)
            if self.low > self.high:
                raise FieldError("Low is above high")

            if self.low == self.high:
                raise ValueError("Low is high")

    @screen("/range")
    async def ranged(between: Range) -> Response:
        return PlainTextResponse(f"{between.low}-{between.high}")

    routes = declared(ranged)
    app = application(ServerContext(), routes=routes)
    async with app.router.lifespan_context(app):
        assert (await call(app, "GET", "/range?low=3"))[2] == b"3-9"
        assert (await call(app, "GET", "/range?low=10"))[0] == 404
        assert (await call(surviving(app, ValueError), "GET", "/range?low=9"))[0] == 500


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", [screen, fragment])
async def test_a_declaration_answers_an_address_which_does_not_fit(kind: Any) -> None:
    async def absent(exc: HTTPException) -> Response | None:
        sent = current_request().query_params["tab"]
        return None if sent == "z" else Response(f"no {sent}", status_code=exc.status_code)

    @kind("/items/{key}", refused=absent)
    async def item(key: int, tab: Tab = "details") -> Response:
        raise HTTPException(404)

    app = application(ServerContext(), routes=declared(item))
    async with app.router.lifespan_context(app):
        status, _, body = await call(app, "GET", "/items/7?tab=x")
        assert (status, body) == (404, b"no x")
        # left to the standard answer; raised by the function; matched by no route
        for target in ("/items/7?tab=z", "/items/7?tab=details", "/items/x?tab=y"):
            status, _, body = await call(app, "GET", target)
            assert status == 404
            assert b"<html" in body


@pytest.mark.asyncio
async def test_a_state_which_fails_is_not_answered_as_a_refusal() -> None:
    class Failing(State):
        low: int = 0

        def __init__(self, **values: Any) -> None:
            super().__init__(**values)
            if self.low == 9:
                raise ValueError("Failed")

    async def own(exc: HTTPException) -> Response:
        return Response("own", status_code=exc.status_code)

    @screen("/failing", refused=own)
    async def failing(state: Failing) -> Response:
        return Response()

    app = application(ServerContext(), routes=declared(failing))
    async with app.router.lifespan_context(app):
        assert (await call(app, "GET", "/failing?low=x"))[2] == b"own"
        assert (await call(surviving(app, ValueError), "GET", "/failing?low=9"))[0] == 500


@pytest.mark.parametrize("kind", [screen, fragment, action])
@pytest.mark.parametrize("refused", ["own", lambda exc: None, home, Response()])
def test_an_answer_to_a_refusal_is_an_async_function(kind: Any, refused: Any) -> None:
    with pytest.raises(TypeError, match="refused= is an async function"):
        kind("/x", refused=refused)
