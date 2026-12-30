"""The form of a declared action: ``Submitted``, its limit and what a declaration refuses."""

import asyncio
from collections.abc import Callable, Mapping, MutableMapping, MutableSequence, Sequence, Set
from typing import Annotated, Any, Literal, cast

import pytest
from haiway import Alias, Sensitive, State, ValidationError, ctx
from haiway.starlette import ServerContext
from haiway.starlette.application import application as haiway_application
from starlette.applications import Starlette
from starlette.exceptions import HTTPException
from starlette.middleware import Middleware
from starlette.responses import PlainTextResponse, Response
from starlette.routing import Mount
from starlette.types import Receive, Scope, Send

from paive import (
    ActionHandler,
    FieldError,
    FormErrors,
    Language,
    Length,
    Localization,
    Submitted,
    Texts,
    UploadedFile,
    action,
    address,
    application,
    current_request,
    declared,
    fragment,
    refusal,
    screen,
    ui,
    update,
    view,
)
from paive.markup import Node
from tests._asgi import ask, call
from tests.test_screens import Reading, Replacing
from tests.test_serving_body import Stream, multipart

LIMIT = 1_000
URLENCODED = "application/x-www-form-urlencoded"
HTMX = {"HX-Request": "true"}


class Place(State):
    street: str
    phones: Sequence[str] = ()


class Order(State):
    title: Annotated[str, Length(max=10)]
    count: int = 1
    tags: Sequence[str] = ("default",)
    urgent: bool = False
    place: Place | None = None
    colors: Annotated[Set[Literal["red", "blue"]], Alias("colour")] = frozenset()


class Account(State):
    name: str
    password: Annotated[str, Sensitive]


class Clash(State):
    first: str = ""
    second: str = ""

    def __init__(self, **values: Any) -> None:
        super().__init__(**values)
        if self.first and self.first == self.second:
            raise FieldError("The two are the same")


type Taken = MutableSequence[Submitted[Any]]


def taking(
    path: str = "/orders", kind: Any = Order, **options: Any
) -> tuple[ActionHandler[...], Taken]:
    """An action which keeps the forms it is given."""
    taken: Taken = []

    async def handler(submitted: Submitted[Any]) -> Response:
        taken.append(submitted)
        return PlainTextResponse("taken")

    handler.__annotations__["submitted"] = Submitted[kind]
    return action(path, **{"limit": LIMIT, **options})(handler), taken


async def send(
    app: Starlette,
    body: bytes | Stream,
    /,
    *,
    method: str = "POST",
    target: str = "/orders",
    content_type: str | None = URLENCODED,
    headers: Mapping[str, str] | None = None,
) -> tuple[int, Mapping[str, str], str]:
    """Send a form: ``bytes`` with their length, a ``Stream`` in its chunks and without one."""
    stream: Stream = body if isinstance(body, Stream) else Stream([body])
    sent: MutableMapping[str, str] = dict(headers or {})
    if content_type is not None:
        sent["Content-Type"] = content_type

    if not isinstance(body, Stream):
        sent["Content-Length"] = str(len(body))

    async def streamed(scope: Scope, receive: Receive, send: Send) -> None:
        await app(scope, stream.receive, send)

    async with app.router.lifespan_context(app):
        status, answered, content = await call(streamed, method, target, headers=sent)

    return status, answered, content.decode()


def app_of(handler: ActionHandler[...], /) -> Starlette:
    return application(ServerContext(), routes=declared(handler))


async def result_of(body: bytes, kind: Any, /) -> Any:
    """What a form sent to an action is read as."""
    handler, taken = taking(kind=kind)
    assert (await send(app_of(handler), body))[0] == 200
    (submitted,) = taken
    return submitted.result


@pytest.mark.asyncio
async def test_an_urlencoded_form_is_read_with_its_nested_states_and_lists() -> None:
    handler, taken = taking()
    status, _, body = await send(
        app_of(handler),
        b"title=Paper&count=3&tags=a&tags=b&urgent=true&place.street=Main&place.phones=1"
        b"&place.phones=2&colour=red&token=x",
    )
    assert (status, body) == (200, "taken")
    (submitted,) = taken
    assert submitted.result == Order(
        title="Paper",
        count=3,
        tags=("a", "b"),
        urgent=True,
        place=Place(street="Main", phones=("1", "2")),
        colors={"red"},
    )
    # as sent, with what is no field of the ``State``
    assert submitted.values["tags"] == ("a", "b")
    assert submitted.values["token"] == ("x",)
    assert submitted.files == {}
    assert type(submitted) is Submitted[Order]


@pytest.mark.asyncio
async def test_a_blank_or_cleared_field_is_kept_in_the_values_and_read_as_a_form_is() -> None:
    handler, taken = taking()
    await send(app_of(handler), b"title=A&count=&pv-lists=tags")
    (submitted,) = taken
    assert submitted.values["count"] == ("",)
    assert submitted.result == Order(title="A", count=1, tags=())


@pytest.mark.asyncio
@pytest.mark.parametrize("content_type", [URLENCODED, None])
async def test_an_empty_body_is_a_form_without_fields(content_type: str | None) -> None:
    handler, taken = taking()
    assert (await send(app_of(handler), b"", content_type=content_type))[0] == 200
    (submitted,) = taken
    assert submitted.values == {}
    assert isinstance(submitted.result, FormErrors)
    assert list(submitted.result.fields) == ["title"]


def _file(name: str, filename: str, data: bytes) -> bytes:
    return (
        f'Content-Disposition: form-data; name="{name}"; filename="{filename}"\r\n'
        "Content-Type: text/plain\r\n\r\n"
    ).encode() + data


_TITLE = b'Content-Disposition: form-data; name="title"\r\n\r\nPaper'


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("parts", "files"),
    [
        ((), {}),
        # an input with no file chosen sends an empty part
        ((_file("scan", "", b""),), {}),
        ((_file("scan", "a.txt", b"\x00a"),), {"scan": [("a.txt", b"\x00a")]}),
        (
            (_file("scan", "a", b"1"), _file("scan", "b", b"2"), _file("photo", "c", b"3")),
            {"scan": [("a", b"1"), ("b", b"2")], "photo": [("c", b"3")]},
        ),
    ],
)
async def test_a_multipart_form_is_read_with_its_files(
    parts: Sequence[bytes], files: Mapping[str, Sequence[tuple[str, bytes]]]
) -> None:
    handler, taken = taking()
    body, content_type = multipart(_TITLE, *parts)
    # a media type is the same in any case
    content_type = content_type.replace("multipart/form-data", "Multipart/Form-Data")
    assert (await send(app_of(handler), body, content_type=content_type))[0] == 200
    (submitted,) = taken
    assert submitted.result == Order(title="Paper")
    assert submitted.values == {"title": ("Paper",)}
    assert {
        name: [(file.filename, file.data) for file in sent]
        for name, sent in submitted.files.items()
    } == files


@pytest.mark.asyncio
@pytest.mark.parametrize("form", ["urlencoded", "multipart"])
@pytest.mark.parametrize("chunked", [False, True])
async def test_a_body_of_the_limit_is_read_and_one_above_it_is_a_413(
    form: str, chunked: bool
) -> None:
    body, content_type = (b"title=Paper", URLENCODED) if form == "urlencoded" else multipart(_TITLE)

    def sent() -> bytes | Stream:
        return Stream([body[:5], body[5:]]) if chunked else body

    fitting, fitted = taking(limit=len(body))
    assert (await send(app_of(fitting), sent(), content_type=content_type))[0] == 200
    assert len(fitted) == 1

    small, refused = taking(limit=len(body) - 1)
    status, headers, answer = await send(
        app_of(small), sent(), content_type=content_type, headers=HTMX
    )
    # a toast for a part of a page
    assert (status, headers["hx-reswap"]) == (413, "none")
    assert "too large" in answer
    assert "<html" not in answer
    status, headers, answer = await send(app_of(small), sent(), content_type=content_type)
    # and a page for a page
    assert status == 413
    assert "hx-reswap" not in headers
    assert "<html" in answer
    assert not refused


@pytest.mark.asyncio
async def test_a_body_above_the_limit_is_read_no_further_than_it() -> None:
    handler, taken = taking(limit=10)
    stream = Stream([b"title=", b"x" * 10, b"y" * 10, b"z" * 10])
    assert (await send(app_of(handler), stream))[0] == 413
    assert stream.taken == 2
    # and not at all when it says so
    stream = Stream([b"title=x"])
    assert (await send(app_of(handler), stream, headers={"Content-Length": "11"}))[0] == 413
    assert stream.taken == 0
    assert not taken


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "content_type",
    [
        None,
        "",
        "application/json",
        "text/plain",
        "multipart/mixed; boundary=BND",
        "multipart/form-data",
        "multipart/form-data; boundary=OTHER",
        "multipart/form-datax; boundary=BND",
        "nonsense",
    ],
)
async def test_a_body_which_is_no_form_is_a_400(content_type: str | None) -> None:
    handler, taken = taking()
    body, _ = multipart(_TITLE)
    status, headers, _ = await send(app_of(handler), body, content_type=content_type, headers=HTMX)
    assert (status, headers["hx-reswap"]) == (400, "none")
    assert not taken


@view
def order_form(values: Mapping[str, Sequence[str]], errors: Mapping[str, str]) -> Node:
    return ui.form(
        *(
            ui.field(name, name=name, value=" ".join(values.get(name, ())), error=errors.get(name))
            for name in ("title", "count")
        ),
        endpoint=change_order.at(order_id=7),
        method="put",
    )


@action("/orders/{order_id}", method="put", limit=LIMIT, messages={"count": "How many?"})
async def change_order(
    submitted: Submitted[Order], order_id: int, *, tab: Literal["a", "b"] = "a"
) -> Response:
    match submitted.result:
        case FormErrors() as errors:
            return update(order_form(submitted.values, errors.fields), status_code=422)

        case order:
            return PlainTextResponse(f"{order_id} {tab} {order.title} {order.count}")


@pytest.mark.asyncio
async def test_a_form_is_read_beside_the_parameters_of_the_address() -> None:
    for target, answer in (
        ("/orders/7", "7 a Paper 2"),
        ("/orders/7?tab=b", "7 b Paper 2"),
        # the query is no form, nor the form the query
        ("/orders/7?title=Other&count=9", "7 a Paper 2"),
    ):
        status, _, body = await send(
            app_of(change_order),
            b"title=Paper&count=2&tab=nope&order_id=8",
            method="PUT",
            target=target,
        )
        assert (status, body) == (200, answer)


@pytest.mark.asyncio
async def test_a_refused_form_is_answered_with_what_was_sent_and_its_errors() -> None:
    status, _, body = await send(
        app_of(change_order), b"title=+&count=many%22", method="PUT", target="/orders/7"
    )
    assert status == 422
    assert 'hx-put="/orders/7"' in body
    assert 'value="many&quot;"' in body or 'value="many&#34;"' in body
    assert "How many?" in body
    assert body.count('aria-invalid="true"') == 2


@pytest.mark.asyncio
@pytest.mark.parametrize("target", ["/orders/x", "/orders/7?tab=c"])
async def test_a_bad_address_is_a_404_and_the_body_is_not_read(target: str) -> None:
    stream = Stream([b"title=Paper"])
    # nor is its type looked at
    status, _, _ = await send(
        app_of(change_order), stream, method="PUT", target=target, content_type="text/plain"
    )
    assert (status, stream.taken) == (404, 0)


@pytest.mark.asyncio
@pytest.mark.parametrize("method", ["post", "put", "patch"])
async def test_a_form_is_read_with_each_method(method: str) -> None:
    handler, taken = taking(method=method)
    assert (await send(app_of(handler), b"title=A", method=method.upper()))[0] == 200
    assert taken[0].result == Order(title="A")


@pytest.mark.asyncio
async def test_the_texts_are_stripped_when_asked_and_the_values_are_as_sent() -> None:
    padded = b"name=+Ann+&password=+p+"
    assert await result_of(padded, Account) == Account(name=" Ann ", password=" p ")
    handler, taken = taking(kind=Account, strip=True)
    await send(app_of(handler), padded)
    (submitted,) = taken
    # a secret is not
    assert submitted.result == Account(name="Ann", password=" p ")
    assert submitted.values["name"] == (" Ann ",)


@pytest.mark.asyncio
async def test_the_messages_are_those_given_at_the_declaration() -> None:
    messages = {"title": "Name it", "place.street": "Where?", "colour": "Which?"}
    handler, taken = taking(messages=messages)
    messages["title"] = "Changed"
    await send(app_of(handler), b"place.phones=1&colour=green")
    result = taken[0].result
    assert result.fields == {"title": "Name it", "place.street": "Where?", "colour": "Which?"}


@pytest.mark.asyncio
async def test_the_messages_of_a_function_are_in_the_language_of_the_request() -> None:
    words = {"en": "Name it", "pl": "Podaj nazwę"}
    handler, taken = taking(messages=lambda: {"title": words[ctx.state(Texts).lang]})
    languages = [Language(texts=Texts()), Language(texts=Texts(lang="pl"))]
    for target in ("/orders?lang=pl", "/orders"):
        app = application(
            ServerContext(),
            routes=declared(handler),
            localization=Localization(languages=languages, default="en"),
        )
        assert (await send(app, b"count=2", target=target))[0] == 200

    assert [submitted.result.fields["title"] for submitted in taken] == ["Podaj nazwę", "Name it"]


@pytest.mark.asyncio
async def test_a_message_of_a_function_for_no_field_is_refused_when_it_is_called() -> None:
    handler, taken = taking(messages=lambda: {"titel": "?"})
    with pytest.raises(TypeError, match=r"messages of Order .*titel"):
        await send(app_of(handler), b"title=A")

    assert not taken


@pytest.mark.asyncio
async def test_a_failure_of_the_form_as_a_whole_is_in_the_result() -> None:
    result = await result_of(b"first=a&second=a", Clash)
    assert result == FormErrors(fields={}, form="The two are the same")


@pytest.mark.asyncio
async def test_a_secret_of_a_form_is_read_and_never_printed() -> None:
    handler, taken = taking(kind=Account)
    await send(app_of(handler), b"name=Ann&password=hunter2")
    (submitted,) = taken
    assert submitted.result.password == "hunter2"
    assert submitted.values["password"] == ("hunter2",)
    assert "hunter2" not in f"{submitted} {submitted!r}"
    assert "Ann" in repr(submitted)


@pytest.mark.asyncio
async def test_the_body_was_read_through_the_current_request() -> None:
    @action("/orders", limit=LIMIT)
    async def handler(submitted: Submitted[Order]) -> Response:
        # refused by Starlette at once, not waiting for a body which never comes
        with pytest.raises(RuntimeError, match="Stream consumed"):
            await current_request().body()

        return PlainTextResponse(current_request().headers["content-type"])

    assert (await send(app_of(handler), b"title=A"))[2] == URLENCODED


@pytest.mark.asyncio
async def test_an_action_without_a_form_reads_no_body() -> None:
    @action("/orders")
    async def ignoring() -> Response:
        return PlainTextResponse("done")

    stream = Stream([b"title=A"])
    assert (await send(app_of(ignoring), stream))[0] == 200
    assert stream.taken == 0

    @action("/orders")
    async def reading() -> Response:
        return Response(await current_request().body())

    assert (await send(app_of(reading), Stream([b"raw ", b"body"])))[2] == "raw body"


@pytest.mark.asyncio
async def test_a_request_of_another_origin_is_refused_and_its_form_not_read() -> None:
    handler, taken = taking()
    stream = Stream([b"title=A"])
    status, _, _ = await send(app_of(handler), stream, headers={"Sec-Fetch-Site": "cross-site"})
    assert (status, stream.taken) == (403, 0)
    assert not taken


@pytest.mark.asyncio
async def test_the_address_of_an_action_leaves_the_form_out() -> None:
    @screen("/")
    async def addresses() -> Response:
        return PlainTextResponse(
            f"{address(change_order.at(7, tab='b'))} {address(add_order)} "
            f"{address(change_order.at(order_id=7))}"
        )

    @action("/orders", limit=LIMIT)
    async def add_order(submitted: Submitted[Order]) -> Response:
        return Response()

    app = application(
        ServerContext(), routes=[Mount("/app", routes=declared(addresses, change_order, add_order))]
    )
    _, _, body = await ask(app, "GET", "/app/")
    assert body.decode() == "/app/orders/7?tab=b /app/orders /app/orders/7"

    given: Any = change_order
    form = Submitted(values={}, files={}, result=Order(title="A"))
    for arguments in ((form, 7), (7, "a")):
        with pytest.raises(TypeError, match=r"change_order\.at: too many positional arguments"):
            given.at(*arguments)

    with pytest.raises(TypeError, match=r"change_order\.at: .*unexpected keyword.*submitted"):
        given.at(submitted=form, order_id=7)


@pytest.mark.asyncio
async def test_a_call_takes_a_form_made_for_it() -> None:
    order = Order(title="Paper", count=2)
    submitted = Submitted(values={"title": ["Paper"]}, files={}, result=order)
    assert submitted.result is order
    answer = await change_order(submitted, order_id=7, tab="b")
    assert bytes(answer.body) == b"7 b Paper 2"

    # an action which asks for its form by position alone is given it so
    @action("/x/{number}", limit=1)
    async def positional(form: Submitted[Order], /, number: int) -> Response:
        return PlainTextResponse(f"{number} {type(form.result).__name__}")

    assert bytes((await positional(submitted, 3)).body) == b"3 Order"
    assert (await send(app_of(positional), b"", target="/x/4"))[2] == "4 FormErrors"


def test_a_form_is_immutable() -> None:
    files = {"scan": [UploadedFile(name="scan", filename="a", content_type="text/plain", data=b"")]}
    submitted = Submitted(values={"title": ["A"]}, files=files, result=Order(title="A"))
    files.clear()
    assert submitted.files["scan"][0].filename == "a"
    with pytest.raises(AttributeError):
        submitted.result = Order(title="B")  # pyright: ignore[reportAttributeAccessIssue]

    values: Any = submitted.values
    with pytest.raises(AttributeError):
        values["title"] = ("B",)

    with pytest.raises(ValidationError):
        Submitted[Order](values={}, files={}, result=cast(Any, None))


type OrderForm = Submitted[Order]
type OrderAlias = Order


@pytest.mark.asyncio
async def test_a_form_may_be_named_by_an_alias_and_taken_by_a_method() -> None:
    class Desk:
        async def add(self, submitted: OrderForm) -> Response:
            return PlainTextResponse(type(submitted.result).__name__)

    add = action("/orders", limit=LIMIT)(Desk().add)
    assert (await send(app_of(add), b"title=A"))[2] == "Order"
    assert await result_of(b"title=A", OrderAlias) == Order(title="A")


class Unreadable(State):
    raw: bytes


async def _none(order_id: int) -> Response:
    return Response()


async def _one(submitted: Submitted[Order]) -> Response:
    return Response()


async def _second(order_id: int, submitted: Submitted[Order]) -> Response:
    return Response()


async def _twice(submitted: Submitted[Order], other: Submitted[Order]) -> Response:
    return Response()


async def _keyword(*, submitted: Submitted[Order]) -> Response:
    return Response()


async def _spread(*submitted: Submitted[Order]) -> Response:
    return Response()


async def _default(
    submitted: Submitted[Order] = Submitted(values={}, files={}, result=Order(title="A")),  # noqa: B008
) -> Response:
    return Response()


async def _bare(submitted: Submitted) -> Response:  # pyright: ignore
    return Response()


async def _open[F: State](submitted: Submitted[F]) -> Response:
    return Response()


async def _scalar(submitted: Submitted[int]) -> Response:  # pyright: ignore
    return Response()


async def _unreadable(submitted: Submitted[Unreadable]) -> Response:
    return Response()


type _Form[F: State] = Submitted[F]


async def _aliased(submitted: _Form[Order]) -> Response:
    return Response()


async def _optional(submitted: Submitted[Order] | None) -> Response:
    return Response()


LIMITED: Mapping[str, Any] = {"limit": LIMIT}


@pytest.mark.parametrize(
    ("path", "function", "options", "message"),
    [
        ("/x", _none, LIMITED, "_none takes no Submitted, the form which limit= is for"),
        ("/x", _optional, LIMITED, "_optional takes no Submitted"),
        ("/x", _aliased, LIMITED, r"_aliased takes no Submitted.* an alias which has no param"),
        ("/x", _one, {}, r"_one\.submitted is a Submitted.*limit="),
        ("/x", _second, LIMITED, "_second takes a Submitted otherwise than once"),
        ("/x", _twice, LIMITED, "_twice takes a Submitted otherwise than once"),
        ("/x", _keyword, LIMITED, "_keyword takes a Submitted otherwise.*by position"),
        ("/x", _spread, LIMITED, "_spread takes a Submitted otherwise.*by position"),
        ("/x", _default, LIMITED, "_default takes a Submitted otherwise.*without a default"),
        ("/x", _bare, LIMITED, r"_bare\.submitted does not say.*Submitted\[TaskForm\]"),
        ("/x", _open, LIMITED, r"_open\.submitted does not say.*Submitted\[TaskForm\]"),
        ("/x", _scalar, LIMITED, "is bound to 'State'"),
        ("/x", _unreadable, LIMITED, r"Unreadable\.raw has a type bind_form cannot read"),
        ("/x/{submitted}", _one, LIMITED, "names 'submitted', no parameter of _one"),
        ("/x", _one, {**LIMITED, "messages": {"titel": "?"}}, "messages of Order .*titel"),
        ("/x", _one, {**LIMITED, "method": "delete"}, "with the method 'delete'.*query"),
    ],
)
def test_a_function_which_takes_a_form_otherwise_is_refused(
    path: str, function: Any, options: Mapping[str, Any], message: str
) -> None:
    with pytest.raises(TypeError, match=message):
        action(path, **options)(function)


@pytest.mark.parametrize("kind", [screen, fragment])
def test_a_form_is_only_given_to_an_action(kind: Callable[[str], Any]) -> None:
    with pytest.raises(TypeError, match="which only an action is given"):
        kind("/x")(_one)


@pytest.mark.parametrize("options", [{"strip": True}, {"messages": {}}, {"messages": {"a": "b"}}])
def test_how_a_form_is_read_is_not_said_without_a_limit(options: Mapping[str, Any]) -> None:
    with pytest.raises(TypeError, match="needs a limit"):
        action("/x", **options)


@pytest.mark.parametrize("limit", [0, -1, True, 1.5, float("inf"), float("nan"), "10"])
def test_a_limit_which_is_no_number_of_bytes_is_refused(limit: Any) -> None:
    with pytest.raises(ValueError, match="positive number of bytes"):
        action("/x", limit=limit)


@pytest.mark.asyncio
@pytest.mark.parametrize(("middleware", "title"), [(Reading, "x=a"), (Replacing, "X=A")])
async def test_a_form_is_read_as_the_middleware_passed_it_on(middleware: Any, title: str) -> None:
    handler, taken = taking()
    name, value = title.split("=")
    app = application(
        ServerContext(), routes=declared(handler), middleware=[Middleware(middleware)]
    )
    async with app.router.lifespan_context(app), asyncio.timeout(5):
        # a server sends nothing after the body until the client is gone, as ``call`` does
        status, _, _ = await call(
            app, "POST", "/orders", headers={"Content-Type": URLENCODED}, body=b"x=a"
        )

    assert status == 200
    assert taken[0].values == {name: (value,)}


@pytest.mark.asyncio
async def test_a_form_is_read_without_the_routing_middleware() -> None:
    handler, taken = taking()
    app = haiway_application(ServerContext(), routes=declared(handler))
    assert (await send(app, b"title=Paper"))[0] == 200
    assert taken[0].result == Order(title="Paper")


@pytest.mark.asyncio
async def test_a_mount_limits_a_form_sent_without_its_length() -> None:
    handler, taken = taking()
    routes = [Mount("/app", routes=declared(handler), max_body_size=3)]
    app = application(ServerContext(), routes=routes)
    assert (await send(app, Stream([b"titl", b"e=Paper"]), target="/app/orders"))[0] == 413
    assert not taken


async def _told(exc: HTTPException) -> Response:
    request = current_request()
    return refusal(
        f"{ctx.state(Texts).back_link_label} {request.path_params} {address(add_one)}",
        status_code=exc.status_code,
    )


@action("/one")
async def add_one() -> Response:
    return Response()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("body", "target", "content_type", "status"),
    [
        (b"title=" + b"x" * LIMIT, "/orders/7", URLENCODED, 413),
        (Stream([b"title=", b"x" * LIMIT]), "/orders/7", URLENCODED, 413),
        (b"--BND--" + b"x" * LIMIT, "/orders/7", "multipart/form-data; boundary=BND", 413),
        (b"{}", "/orders/7", "application/json", 400),
        (b"nothing", "/orders/7", "multipart/form-data; boundary=BND", 400),
        (b"title=Paper", "/orders/7?tab=c", URLENCODED, 404),
    ],
)
async def test_a_declaration_answers_what_is_refused_before_its_function(
    body: bytes | Stream, target: str, content_type: str, status: int
) -> None:
    called: MutableSequence[int] = []

    @action("/orders/{order_id}", limit=LIMIT, refused=_told)
    async def order(
        submitted: Submitted[Order], order_id: int, tab: Literal["a", "b"] = "a"
    ) -> Response:
        called.append(order_id)
        return Response()

    app = application(
        ServerContext(Texts(back_link_label="Wstecz")), routes=declared(order, add_one)
    )
    answered, _, text = await send(app, body, target=target, content_type=content_type)
    assert answered == status
    # in the context of the request, with its texts, its path and the addresses of the application
    assert "Wstecz" in text
    assert "order_id" in text
    assert "/one" in text
    assert "<html" not in text  # the answer of the function, not the page of the error
    assert not called


@pytest.mark.asyncio
async def test_a_refusal_a_declaration_leaves_has_the_standard_answer() -> None:
    asked: MutableSequence[int] = []

    async def left(exc: HTTPException) -> Response | None:
        asked.append(exc.status_code)
        return None

    handler, taken = taking(refused=left)
    plain, _ = taking()
    body = b"title=" + b"x" * LIMIT
    for headers in ({}, HTMX):
        status, _, text = await send(app_of(handler), body, headers=headers)
        assert (status, text) == (413, (await send(app_of(plain), body, headers=headers))[2])

    assert asked == [413, 413]
    assert not taken


@pytest.mark.asyncio
async def test_a_body_refused_by_its_length_is_unread_when_it_is_answered() -> None:
    handler, _ = taking(refused=_told, limit=10)
    app = application(ServerContext(), routes=declared(handler, add_one))
    stream = Stream([b"title=x"])
    assert (await send(app, stream, headers={"Content-Length": "11"}))[0] == 413
    assert stream.taken == 0


@pytest.mark.asyncio
async def test_a_mount_which_limits_a_form_is_answered_by_the_declaration() -> None:
    handler, _ = taking(refused=_told)
    app = application(
        ServerContext(), routes=[Mount("/app", routes=declared(handler, add_one), max_body_size=3)]
    )
    status, _, text = await send(app, Stream([b"titl", b"e=Paper"]), target="/app/orders")
    assert status == 413
    assert "/app/one" in text


@pytest.mark.asyncio
async def test_what_the_function_and_the_answer_raise_goes_its_own_way() -> None:
    asked: MutableSequence[int] = []

    async def failing(exc: HTTPException) -> Response:
        asked.append(exc.status_code)
        raise HTTPException(409)

    @action("/orders", limit=LIMIT, refused=failing)
    async def order(submitted: Submitted[Order]) -> Response:
        raise HTTPException(413)

    assert (await send(app_of(order), b"title=Paper", headers=HTMX))[0] == 413
    assert not asked
    # raised by the answer itself: answered as any other
    status, headers, _ = await send(app_of(order), b"{}", content_type="text/plain", headers=HTMX)
    assert (status, headers["hx-reswap"]) == (409, "none")
    assert asked == [400]


@pytest.mark.asyncio
async def test_a_refusal_is_answered_without_the_routing_middleware() -> None:
    async def own(exc: HTTPException) -> Response:
        return PlainTextResponse("own", status_code=exc.status_code)

    handler, _ = taking(refused=own)
    app = haiway_application(ServerContext(), routes=declared(handler))
    status, _, text = await send(app, b"{}", content_type="text/plain")
    assert (status, text) == (400, "own")
