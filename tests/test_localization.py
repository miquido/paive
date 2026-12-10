import copy
import json
from collections.abc import Mapping, MutableSequence
from functools import partial

import pytest
from haiway import State, ValidationError, ctx
from haiway.starlette import ServerContext
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import PlainTextResponse, Response
from starlette.routing import Route, WebSocketRoute
from starlette.types import Message, Scope
from starlette.websockets import WebSocket

from paive import (
    Endpoint,
    ErrorText,
    ErrorWording,
    Formats,
    Language,
    Localization,
    Target,
    Texts,
    address,
    application,
    language_address,
    localization_middleware,
    page,
    ui,
)
from paive._localization import _language_for, localized_handler
from paive.components import NavItem, NavTab
from paive.markup import MarkupError
from tests._asgi import ask, call, request_of

HTMX = {"HX-Request": "true", "Host": "testserver"}
CROSS = {"Sec-Fetch-Site": "cross-site"}


class Words(State):
    greeting: str


class Extra(State):
    value: int = 0


POLISH = Texts(
    lang="pl",
    errors=ErrorText(
        forbidden=ErrorWording(title="Zabronione", message="Nie wolno."),
        server_error=ErrorWording(title="Błąd serwera", message="Coś poszło nie tak."),
    ),
    page_skip_label="Przejdź do treści",
)


def config(**values: object) -> Localization:
    return Localization(
        **{
            "languages": [
                Language(texts=Texts(), content=[Words(greeting="Hello")]),
                Language(
                    texts=POLISH,
                    formats=Formats(decimal_mark=","),
                    content=[Words(greeting="Cześć")],
                ),
            ],
            "default": "en",
            **values,
        }
    )


async def home(request: Request) -> Response:
    return page(request, "Home")


async def fragment(request: Request) -> Response:
    return PlainTextResponse(
        f"{ctx.state(Texts).lang}|{ctx.state(Words).greeting}|{ctx.state(Formats).decimal_mark}"
    )


async def action(request: Request) -> Response:
    return PlainTextResponse("done")


async def boom(request: Request) -> Response:
    raise RuntimeError("failure")


async def links(request: Request) -> Response:
    return PlainTextResponse(
        "|".join(
            (
                address(action),
                address(Endpoint(action, query={"lang": "en", "x": 1})),
                address(Endpoint(action, query={"x": 1})),
                address(Endpoint(action, query={"lang": ["a", "b"]})),
            )
        )
    )


async def switch(request: Request) -> Response:
    return PlainTextResponse(language_address(request, request.query_params["to"]))


def app_of(localized: Localization | None = None, **extra: object) -> Starlette:
    return application(
        ServerContext(Texts(lang="de")),
        routes=[
            Route("/", home),
            Route("/fragment", fragment),
            Route("/action", action, methods=["GET", "POST"]),
            Route("/boom", boom),
            Route("/links", links),
            Route("/switch", switch),
            Route("/{anywhere:path}", switch),
        ],
        localization=config() if localized is None else localized,
        debug=False,
        **extra,
    )


async def text_of(
    target: str, *, headers: Mapping[str, str] | None = None, app: Starlette | None = None
) -> str:
    status, _, body = await ask(app or app_of(), "GET", target, headers=headers)
    assert status == 200
    return body.decode()


@pytest.mark.asyncio
async def test_a_request_without_the_parameter_is_in_the_default_language() -> None:
    html = await text_of("/")
    assert '<html lang="en"' in html
    assert "Przejdź do treści" not in html
    assert await text_of("/fragment") == "en|Hello|."


@pytest.mark.asyncio
async def test_the_parameter_chooses_the_language_with_its_texts_formats_and_content() -> None:
    html = await text_of("/?lang=pl")
    assert '<html lang="pl"' in html
    assert "Przejdź do treści" in html
    assert await text_of("/fragment?lang=pl") == "pl|Cześć|,"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("lang=PL", "pl"),
        ("lang=Pl&x=1", "pl"),
        ("lang=de", "en"),
        ("lang=", "en"),
        ("lang", "en"),
        ("lang=%ff%00", "en"),
        ("other=pl", "en"),
        ("lang=pl&lang=", "pl"),
        ("lang=en&lang=pl", "pl"),
        ("lang=xx&lang=pl&lang=yy", "pl"),
    ],
)
async def test_the_value_is_matched_without_regard_to_case_and_a_bad_one_is_no_error(
    query: str, expected: str
) -> None:
    assert (await text_of(f"/fragment?{query}")).split("|")[0] == expected


@pytest.mark.asyncio
async def test_a_request_of_htmx_takes_the_language_of_its_page() -> None:
    page_url = {"HX-Current-URL": "http://testserver/page?x=1&lang=pl"}
    assert (await text_of("/fragment", headers={**HTMX, **page_url})).startswith("pl|")
    # the request's own parameter wins
    assert (await text_of("/fragment?lang=en", headers={**HTMX, **page_url})).startswith("en|")
    # only a request of htmx tells its page
    assert (await text_of("/fragment", headers=page_url)).startswith("en|")
    # a page which is no language, or no URL at all, is the default
    for current in ("http://testserver/page?lang=zz", "http://[::1/page?lang=pl", ""):
        headers = {**HTMX, "HX-Current-URL": current}
        assert (await text_of("/fragment", headers=headers)).startswith("en|")


@pytest.mark.asyncio
async def test_the_parameter_name_is_configurable() -> None:
    assert (await text_of("/fragment?hl=pl", app=app_of(config(parameter="hl")))).startswith("pl|")
    assert (await text_of("/fragment?lang=pl", app=app_of(config(parameter="hl")))).startswith(
        "en|"
    )


@pytest.mark.asyncio
async def test_an_address_of_a_handler_carries_the_language_unless_it_is_the_default() -> None:
    assert (await text_of("/links")).split("|") == [
        "/action",
        "/action?lang=en&x=1",
        "/action?x=1",
        "/action?lang=a&lang=b",
    ]
    assert (await text_of("/links?lang=pl")).split("|") == [
        "/action?lang=pl",
        "/action?lang=en&x=1",
        "/action?x=1&lang=pl",
        "/action?lang=a&lang=b",
    ]
    # a text address is not changed
    assert (await text_of("/links?lang=pl", headers=HTMX)).split("|")[0] == "/action?lang=pl"


@pytest.mark.asyncio
async def test_a_handler_in_a_component_keeps_the_language() -> None:
    async def with_link(request: Request) -> Response:
        return page(request, "Home", ui.link("go", href=action))

    def app() -> Starlette:
        return application(
            ServerContext(),
            routes=[Route("/", with_link), Route("/action", action)],
            localization=config(),
            debug=False,
        )

    assert 'href="/action?lang=pl"' in await text_of("/?lang=pl", app=app())
    assert 'href="/action"' in await text_of("/", app=app())


@pytest.mark.asyncio
async def test_the_current_item_of_a_navigation_is_still_marked() -> None:
    async def nav(request: Request) -> Response:
        return page(
            request,
            "Home",
            ui.nav_list(
                NavItem(label="Home", href=nav),
                NavItem(label="Act", href=action),
                label="Main",
                current=nav,
            ),
        )

    app = application(
        ServerContext(),
        routes=[Route("/", nav), Route("/action", action)],
        localization=config(),
        debug=False,
    )
    assert 'aria-current="page"' in await text_of("/?lang=pl", app=app)


@pytest.mark.asyncio
async def test_a_refusal_of_the_origin_check_is_in_the_language() -> None:
    status, _, body = await ask(app_of(), "POST", "/action?lang=pl", headers=CROSS)
    assert status == 403
    assert "Zabronione" in body.decode()
    status, _, body = await ask(app_of(), "POST", "/action", headers=CROSS)
    assert status == 403
    assert "Zabronione" not in body.decode()
    # also the refusal of a request of htmx, by the page it comes from
    status, _, body = await ask(
        app_of(),
        "POST",
        "/action",
        headers={**CROSS, **HTMX, "HX-Current-URL": "http://testserver/?lang=pl"},
    )
    assert status == 403
    assert "Nie wolno." in body.decode()


@pytest.mark.asyncio
async def test_the_server_error_page_is_in_the_language() -> None:
    status, _, body = await ask(app_of(), "GET", "/boom?lang=pl", failure=RuntimeError)
    assert status == 500
    assert "Błąd serwera" in body.decode()
    _, _, body = await ask(app_of(), "GET", "/boom", failure=RuntimeError)
    assert "Błąd serwera" not in body.decode()


@pytest.mark.asyncio
@pytest.mark.parametrize("asynchronous", [True, False])
async def test_a_given_exception_handler_is_run_in_the_language(asynchronous: bool) -> None:
    async def answer(request: Request, exc: Exception) -> Response:
        return PlainTextResponse(ctx.state(Texts).lang, status_code=500)

    def sync_answer(request: Request, exc: Exception) -> Response:
        return PlainTextResponse(ctx.state(Texts).lang, status_code=500)

    app = app_of(exception_handler=answer if asynchronous else sync_answer)
    _, _, body = await ask(app, "GET", "/boom?lang=pl", failure=RuntimeError)
    assert body == b"pl"


@pytest.mark.asyncio
async def test_other_scopes_pass_through() -> None:
    seen: MutableSequence[str] = []

    async def inner(scope: object, receive: object, send: object) -> None:
        seen.append("called")

    middleware = localization_middleware(config()).cls(inner, localization=config())  # type: ignore[call-arg]
    await middleware({"type": "lifespan"}, None, None)  # type: ignore[arg-type]
    assert seen == ["called"]


def test_the_language_of_a_scope_is_chosen_without_a_request() -> None:
    chosen = _language_for(config(), request_of(query=b"lang=PL").scope)
    assert chosen.tag == "pl"
    assert _language_for(config(), {"type": "http", "headers": []}).tag == "en"


def test_a_localization_knows_its_languages() -> None:
    value = config(default="PL")
    assert value.tags == ("en", "pl")
    # the default is kept as its language spells it
    assert value.default == "pl"
    assert value.default_language.tag == "pl"
    assert (
        Localization.from_mapping(
            {"languages": [{"texts": {"lang": "pt-BR"}}], "default": "PT-br"}
        ).default
        == "pt-BR"
    )
    assert value.find("EN") is not None
    assert value.find("de") is None
    assert value.updating(parameter="hl").parameter == "hl"
    assert copy.replace(value, parameter="hl").parameter == "hl"
    # the content of a language stays what it is: it is not turned into mappings
    assert copy.replace(value, parameter="hl").find("pl").content == value.find("pl").content
    with pytest.raises(ValueError, match="not one of"):
        value.updating(default="de")


def test_a_localization_refuses_what_cannot_work() -> None:
    en = Language(texts=Texts(), content=[Words(greeting="Hello")])
    pl = Language(texts=POLISH, content=[Words(greeting="Cześć")])

    with pytest.raises(ValueError, match="at least one"):
        Localization(languages=[], default="en")

    with pytest.raises(ValueError, match="more than once"):
        Localization(
            languages=[en, Language(texts=Texts(lang="EN"), content=en.content)], default="en"
        )

    with pytest.raises(ValueError, match="'de' is not one of"):
        Localization(languages=[en, pl], default="de")

    with pytest.raises(ValueError, match=r"'pl'.*missing Words.*extra -"):
        Localization(languages=[en, Language(texts=POLISH)], default="en")

    with pytest.raises(ValueError, match=r"'pl'.*missing -.*extra Extra"):
        Localization(
            languages=[en, Language(texts=POLISH, content=[Words(greeting="x"), Extra()])],
            default="en",
        )

    with pytest.raises(ValidationError):
        Localization(languages=[en, pl], default="en", parameter="")

    with pytest.raises(ValidationError):
        Localization(languages=[en, pl], default="en", parameter="a b")


def test_a_language_refuses_what_cannot_work() -> None:
    with pytest.raises(ValueError, match="more than one Extra"):
        Language(texts=Texts(), content=[Extra(), Extra(value=1)])

    with pytest.raises(ValueError, match="holds a Texts"):
        Language(texts=Texts(), content=[Texts()])

    with pytest.raises(ValueError, match="holds a Formats"):
        Language(texts=Texts(), content=[Formats()])

    with pytest.raises(ValidationError):
        Language(texts=Texts(), content=[1])  # type: ignore[list-item]

    assert Language(texts=POLISH).tag == "pl"


@pytest.mark.asyncio
async def test_the_application_refuses_the_localization_middleware_given_twice() -> None:
    with pytest.raises(ValueError, match="localization"):
        application(
            ServerContext(),
            middleware=[localization_middleware(config())],
            localization=config(),
        )

    with pytest.raises(ValueError, match="localization"):
        application(ServerContext(), middleware=[localization_middleware(config())])


@pytest.mark.asyncio
async def test_the_middleware_serves_an_application_made_otherwise() -> None:
    from haiway.starlette.application import application as haiway_application

    from paive import routing

    app = haiway_application(
        ServerContext(),
        routes=[Route("/fragment", fragment)],
        middleware=[localization_middleware(config()), routing(), *[]],
        debug=False,
    )
    assert (await text_of("/fragment?lang=pl", app=app)).startswith("pl|")


@pytest.mark.asyncio
async def test_a_language_address_replaces_or_removes_the_parameter() -> None:
    async def to(target: str, tag: str, headers: Mapping[str, str] | None = None) -> str:
        sep = "&" if "?" in target else "?"
        return await text_of(f"{target}{sep}to={tag}", headers=headers)

    # the page is the request itself: what is asked for stays, `to` is the test's own
    assert await to("/switch?lang=pl", "pl") == "/switch?to=pl&lang=pl"
    assert await to("/switch?lang=pl", "en") == "/switch?to=en&lang=en"
    assert await to("/switch", "PL") == "/switch?to=PL&lang=pl"
    assert await to("/switch?lang=pl&lang=en", "pl") == "/switch?to=pl&lang=pl"


@pytest.mark.asyncio
async def test_a_language_address_of_an_htmx_request_is_the_one_of_its_page() -> None:
    headers = {**HTMX, "HX-Current-URL": "http://testserver/tasks/1?page=2&lang=pl#top"}
    assert await text_of("/switch?to=en", headers=headers) == "/tasks/1?page=2&lang=en"
    assert await text_of("/switch?to=pl", headers=headers) == "/tasks/1?page=2&lang=pl"
    # the host of the page is not compared: behind a proxy which rewrites it, it is still the page,
    # in the language the resolver chose for it as well
    other = {**HTMX, "HX-Current-URL": "http://elsewhere.test/tasks/1?lang=pl"}
    assert await text_of("/switch?to=pl", headers=other) == "/tasks/1?lang=pl"
    assert (await text_of("/fragment", headers=other)).startswith("pl|")
    # a URL which is none
    broken = {**HTMX, "HX-Current-URL": "http://[::1/x"}
    assert await text_of("/switch?to=en", headers=broken) == "/switch?to=en&lang=en"
    # a page without a query
    bare = {**HTMX, "HX-Current-URL": "http://testserver/tasks"}
    assert await text_of("/switch?to=en", headers=bare) == "/tasks?lang=en"


@pytest.mark.asyncio
async def test_a_language_address_keeps_the_path_encoded_and_the_root_path() -> None:
    _, _, body = await ask(
        app_of(),
        "GET",
        "/ext/switch?to=pl&q=a%20b",
        root_path="/ext",
    )
    assert body == b"/ext/switch?to=pl&q=a+b&lang=pl"


@pytest.mark.asyncio
async def test_a_language_address_refuses_an_unknown_tag() -> None:
    async def bad(request: Request) -> Response:
        try:
            language_address(request, "de")

        except ValueError as exc:
            return PlainTextResponse(str(exc))

        return PlainTextResponse("accepted")

    app = application(ServerContext(), routes=[Route("/", bad)], localization=config(), debug=False)
    text = await text_of("/", app=app)
    assert "'de' is not a language" in text
    assert "en, pl" in text


@pytest.mark.asyncio
async def test_a_language_address_needs_a_localization() -> None:
    async def plain(request: Request) -> Response:
        try:
            language_address(request, "pl")

        except MarkupError as exc:
            return PlainTextResponse(str(exc))

        return PlainTextResponse("accepted")

    app = application(ServerContext(), routes=[Route("/", plain)], debug=False)
    assert "localization" in await text_of("/", app=app)


@pytest.mark.asyncio
async def test_a_handler_is_resolved_as_before_without_a_localization() -> None:
    app = application(
        ServerContext(),
        routes=[Route("/links", links), Route("/action", action)],
        debug=False,
    )
    assert (await text_of("/links?lang=pl", app=app)).startswith("/action|")


@pytest.mark.asyncio
async def test_a_failure_of_choosing_the_language_leaves_the_handler_its_own_answer() -> None:
    async def answer(request: Request, exc: Exception) -> Response:
        return PlainTextResponse("answered", status_code=500)

    # a scope no server would make: its query string is no bytes
    request = request_of(scope={"query_string": 1})
    response = await localized_handler(config(), answer)(request, RuntimeError())
    assert isinstance(response, Response)
    assert response.body == b"answered"


@pytest.mark.asyncio
async def test_navigation_of_htmx_asks_for_the_language_it_names() -> None:
    page_url = {"HX-Current-URL": "http://testserver/page?lang=pl"}
    # a boosted link to the default language has no parameter: it is the default, not the page's
    boosted = {**HTMX, **page_url, "HX-Boosted": "true", "HX-Request-Type": "full"}
    assert (await text_of("/fragment", headers=boosted)).startswith("en|")
    assert (await text_of("/fragment?lang=pl", headers=boosted)).startswith("pl|")
    # a request which replaces the body or selects a part of the answer (`full`) which is neither
    # boosted nor a restore leaves the page as it is: it keeps the language of the page
    full = {**HTMX, **page_url, "HX-Request-Type": "full"}
    assert (await text_of("/fragment", headers=full)).startswith("pl|")
    # a boosted link or form without the history is no different from a navigation without it
    boosted_only = {**HTMX, **page_url, "HX-Boosted": "true"}
    assert (await text_of("/fragment", headers=boosted_only)).startswith("en|")
    # a restore of history is a navigation too
    restore = {**HTMX, **page_url, "HX-History-Restore-Request": "true", "HX-Request-Type": "full"}
    assert (await text_of("/fragment", headers=restore)).startswith("en|")
    # a part of a page keeps the language of the page
    partial = {**HTMX, **page_url, "HX-Request-Type": "partial"}
    assert (await text_of("/fragment", headers=partial)).startswith("pl|")


@pytest.mark.asyncio
async def test_a_callable_object_with_an_async_call_is_awaited() -> None:
    class Answer:
        async def __call__(self, request: Request, exc: Exception) -> Response:
            return PlainTextResponse(ctx.state(Texts).lang, status_code=500)

    class Later:
        async def method(self, request: Request, exc: Exception) -> Response:
            return PlainTextResponse("method", status_code=500)

    for handler, expected in (
        (Answer(), b"pl"),
        (
            partial(
                Answer(),
            ),
            b"pl",
        ),
        (Later().method, b"method"),
    ):
        _, _, body = await ask(
            app_of(exception_handler=handler), "GET", "/boom?lang=pl", failure=RuntimeError
        )
        assert body == expected


def test_a_language_made_again_is_checked() -> None:
    language = Language(texts=Texts(), content=[Extra()])
    assert copy.replace(language, texts=POLISH).tag == "pl"
    assert copy.replace(language, texts=POLISH).content == language.content
    assert language.updating(formats=Formats(decimal_mark=",")).formats.decimal_mark == ","
    for make in (language.updating, lambda **v: copy.replace(language, **v)):
        with pytest.raises(ValueError, match="holds a Texts"):
            make(content=[Texts()])

        with pytest.raises(ValueError, match="more than one Extra"):
            make(content=[Extra(), Extra()])


@pytest.mark.asyncio
async def test_a_language_address_is_written_once_and_with_one_slash() -> None:
    async def at(path: str, tag: str, headers: Mapping[str, str] | None = None) -> str:
        # the path as a server gives it: decoded
        app = app_of()
        async with app.router.lifespan_context(app):
            _, _, body = await call(app, "GET", f"{path}?to={tag}", headers=headers, encoded=True)
        return body.decode()

    # a path with characters which end it or start something else, escaped once
    assert await at("/switch", "pl") == "/switch?to=pl&lang=pl"
    assert await at("/a%23b%3Fc%5Cd/switch", "pl") == "/a%23b%3Fc%5Cd/switch?to=pl&lang=pl"
    assert await at("/caf%C3%A9/switch", "pl") == "/caf%C3%A9/switch?to=pl&lang=pl"
    # two slashes at the start would be an address of another host
    assert await at("//evil.example/x", "pl") == "/evil.example/x?to=pl&lang=pl"
    header = {**HTMX, "HX-Current-URL": "http://testserver//evil.example/x%23y?q=1"}
    assert await at("/switch", "pl", header) == "/evil.example/x%23y?q=1&lang=pl"
    assert await at("/switch", "en", {**HTMX, "HX-Current-URL": "http://testserver/a%20b"}) == (
        "/a%20b?lang=en"
    )
    # an escaped slash is not a slash: it stays, in the path of the request and in the one given
    assert await at("/files/a%2Fb", "pl") == "/files/a%2Fb?to=pl&lang=pl"
    header = {**HTMX, "HX-Current-URL": "http://testserver/files/a%2Fb?x=1"}
    assert await at("/switch", "pl", header) == "/files/a%2Fb?x=1&lang=pl"


@pytest.mark.asyncio
async def test_a_language_address_is_below_the_root_path_added_by_the_server_or_not() -> None:
    for path in ("/ext/switch", "/switch"):
        app = app_of()
        async with app.router.lifespan_context(app):
            _, _, body = await call(app, "GET", f"{path}?to=pl", root_path="/ext")
        assert body == b"/ext/switch?to=pl&lang=pl"


@pytest.mark.asyncio
async def test_the_language_address_of_a_navigation_is_the_page_of_the_request() -> None:
    page_url = {"HX-Current-URL": "http://testserver/a?lang=pl"}
    for kind in ({"HX-Boosted": "true"}, {"HX-History-Restore-Request": "true"}):
        headers = {**HTMX, **page_url, **kind}
        assert await text_of("/switch?to=pl", headers=headers) == "/switch?to=pl&lang=pl"

    # a request which selects a part of the answer works on the page it comes from
    selecting = {**HTMX, **page_url, "HX-Request-Type": "full"}
    assert await text_of("/switch?to=en", headers=selecting) == "/a?lang=en"


@pytest.mark.asyncio
async def test_a_switch_to_the_default_language_names_it() -> None:
    # `HX-Location` and a request aimed at the body are not boosted: without the parameter they
    # would keep the language of the page they come from
    page_url = {"HX-Current-URL": "http://testserver/a?lang=pl"}
    headers = {**HTMX, **page_url, "HX-Request-Type": "full"}
    address = await text_of("/switch?to=en", headers=headers)
    assert address == "/a?lang=en"
    assert (await text_of(address.replace("/a", "/fragment"), headers=headers)).startswith("en|")


@pytest.mark.asyncio
async def test_navigation_components_compare_addresses_without_the_language() -> None:
    async def home(request: Request) -> Response:
        return page(request, "Home")

    async def tasks(request: Request) -> Response:
        return page(
            request,
            "Tasks",
            ui.nav_list(
                NavItem(label="Tasks", href="/tasks"),
                NavItem(label="Home", href=home),
                label="Main",
                current=tasks,
            ),
        )

    async def by_text(request: Request) -> Response:
        return page(
            request,
            "Tasks",
            ui.nav_list(
                NavItem(label="Tasks", href=by_text), label="Main", current=request.url.path
            ),
        )

    async def tabs(request: Request) -> Response:
        return page(
            request,
            "Tabs",
            ui.nav_tabs(
                NavTab(label="Home", endpoint=home),
                NavTab(label="Tasks", endpoint="/tasks"),
                current="/",
                target=Target(id="panel"),
                label="Tabs",
            ),
        )

    for target, marked in (("/tasks", "Tasks"), ("/by-text", "Tasks"), ("/tabs", "Home")):
        for query in ("", "?lang=pl"):

            def build() -> Starlette:
                return application(
                    ServerContext(),
                    routes=[
                        Route("/", home),
                        Route("/tasks", tasks),
                        Route("/by-text", by_text),
                        Route("/tabs", tabs),
                    ],
                    localization=config(),
                    debug=False,
                )

            html = await text_of(f"{target}{query}", app=build())
            assert 'aria-current="page"' in html or 'aria-current="true"' in html, (target, query)
            assert marked in html


@pytest.mark.asyncio
async def test_the_home_link_of_an_error_page_keeps_the_language() -> None:
    status, _, body = await ask(app_of(), "POST", "/action?lang=pl", headers=CROSS)
    assert status == 403
    assert 'href="/?lang=pl"' in body.decode()
    status, _, body = await ask(app_of(), "POST", "/action", headers=CROSS)
    assert 'href="/"' in body.decode()


def test_every_way_of_making_a_localization_checks_it() -> None:
    bad = {"languages": [{"texts": {}}], "default": "de"}
    twice = {"languages": [{"texts": {"lang": "pl"}}, {"texts": {"lang": "PL"}}], "default": "pl"}
    for values in (bad, twice):
        for make in (
            Localization.from_mapping,
            Localization.validate,
            lambda v: Localization.from_json(json.dumps(v)),
        ):
            with pytest.raises(ValueError, match=r"not one of|more than once"):
                make(values)

    plain = Localization(languages=[Language(texts=Texts()), Language(texts=POLISH)], default="en")
    assert Localization.validate(plain) == plain
    assert Localization.from_mapping(plain.to_mapping()).tags == ("en", "pl")
    assert Localization.from_json(plain.to_json()).default == "en"
    # the content of a language is a State of any type: it cannot be read back from plain values
    with pytest.raises(ValidationError, match="content"):
        Localization.from_mapping(config().to_mapping())


def test_a_language_gives_its_content_of_a_type() -> None:
    language = Language(texts=Texts(), content=[Words(greeting="Hello")])
    assert language.content_of(Words).greeting == "Hello"
    with pytest.raises(ValueError, match="no content of the type Extra"):
        language.content_of(Extra)


def test_making_again_keeps_every_field() -> None:
    value = config(parameter="hl")
    again = value.updating()
    assert again == value
    language = value.find("pl")
    assert language is not None
    assert language.updating() == language


@pytest.mark.asyncio
async def test_websocket_scopes_choose_the_language_by_the_query_only() -> None:
    async def socket(websocket: WebSocket) -> None:
        await websocket.accept()
        await websocket.send_text(
            f"{ctx.state(Texts).lang}|{ctx.state(Words).greeting}|{ctx.state(Localization).default}"
        )
        await websocket.close()

    async def connect(target: str, headers: Mapping[str, str] | None = None) -> str:
        app = application(
            ServerContext(),
            routes=[WebSocketRoute("/ws", socket)],
            localization=config(),
            debug=False,
        )
        path, _, query = target.partition("?")
        scope: Scope = {
            "type": "websocket",
            "asgi": {"version": "3.0"},
            "scheme": "ws",
            "path": path,
            "raw_path": path.encode(),
            "query_string": query.encode(),
            "root_path": "",
            "headers": [(k.lower().encode(), v.encode()) for k, v in (headers or {}).items()],
            "server": ("test", 80),
            "subprotocols": [],
        }
        incoming: MutableSequence[Message] = [{"type": "websocket.connect"}]
        sent: MutableSequence[Message] = []

        async def receive() -> Message:
            return incoming.pop(0) if incoming else {"type": "websocket.disconnect", "code": 1000}

        async def send(message: Message) -> None:
            sent.append(message)

        async with app.router.lifespan_context(app):
            await app(scope, receive, send)

        return next(message["text"] for message in sent if message["type"] == "websocket.send")

    assert await connect("/ws?lang=pl") == "pl|Cześć|en"
    assert await connect("/ws") == "en|Hello|en"
    # the page of htmx is not read for a socket
    headers = {"HX-Request": "true", "HX-Current-URL": "http://testserver/?lang=pl"}
    assert await connect("/ws", headers) == "en|Hello|en"
