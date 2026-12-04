from collections.abc import AsyncGenerator, Mapping, MutableMapping, MutableSequence, Sequence
from typing import Any
from uuid import UUID

import pytest
from haiway import (
    ContextIdentifier,
    Observability,
    ObservabilityAttribute,
    ObservabilityLevel,
    ObservabilityLink,
    ctx,
)
from haiway.context.observability import ObservabilityMetricKind
from haiway.starlette import ServerContext, application
from starlette.exceptions import HTTPException
from starlette.requests import Request
from starlette.routing import Route

from paive import (
    Branding,
    ServerEvent,
    event_stream_response,
    fragment_response,
    page_response,
    shared_routes,
)
from paive.markup import Node, document_response, html_response, htmx
from paive.serving import (
    MAIN_CSS,
    MAIN_JS,
    read_body,
    read_form,
    read_form_values,
    read_multipart,
    static_route,
)
from tests._asgi import call
from tests._asgi import request_of as shared_request_of


class Recorder:
    def __init__(self) -> None:
        self.attributes: MutableSequence[Mapping[str, ObservabilityAttribute]] = []
        self.metrics: MutableSequence[tuple[str, float | int, str, Mapping[str, Any]]] = []
        self.units: MutableSequence[str | None] = []
        self.logs: MutableSequence[tuple[ObservabilityLevel, str, BaseException | None]] = []
        self.events: MutableSequence[tuple[ObservabilityLevel, str, Mapping[str, Any]]] = []

    def observability(self) -> Observability:
        def trace(scope: ContextIdentifier, /) -> UUID:
            return UUID(int=1)

        def log(
            scope: ContextIdentifier,
            /,
            level: ObservabilityLevel,
            message: str,
            *args: Any,
            exception: BaseException | None,
        ) -> None:
            self.logs.append((level, message, exception))

        def metric(
            scope: ContextIdentifier,
            /,
            level: ObservabilityLevel,
            *,
            metric: str,
            value: float | int,
            unit: str | None,
            kind: ObservabilityMetricKind,
            attributes: Mapping[str, ObservabilityAttribute],
        ) -> None:
            self.metrics.append((metric, value, kind, dict(attributes)))
            self.units.append(unit)

        def event(
            scope: ContextIdentifier,
            /,
            level: ObservabilityLevel,
            *,
            event: str,
            attributes: Mapping[str, ObservabilityAttribute],
        ) -> None:
            self.events.append((level, event, dict(attributes)))

        def attributes(
            scope: ContextIdentifier,
            /,
            level: ObservabilityLevel,
            attributes: Mapping[str, ObservabilityAttribute],
        ) -> None:
            self.attributes.append(dict(attributes))

        def entering(
            scope: ContextIdentifier,
            /,
            *,
            links: Sequence[ObservabilityLink],
        ) -> str:
            return UUID(int=1).hex

        def exiting(scope: ContextIdentifier, /, *, exception: BaseException | None) -> None:
            pass

        return Observability(
            trace_identifying=trace,
            log_recording=log,
            metric_recording=metric,
            event_recording=event,
            attributes_recording=attributes,
            scope_entering=entering,
            scope_exiting=exiting,
        )


URLENCODED = {"content-type": "application/x-www-form-urlencoded"}


def request_of(
    *,
    query: bytes = b"",
    headers: Mapping[str, str] | None = None,
    body: bytes | None = None,
) -> Request:
    chunks: MutableSequence[bytes] = [body or b""]

    async def receive() -> MutableMapping[str, Any]:
        return {"type": "http.request", "body": chunks.pop() if chunks else b"", "more_body": False}

    return shared_request_of(
        method="POST" if body is not None else "GET",
        query=query,
        headers=headers,
        receive=receive,
    )


def endpoint_of(path: str, /):
    routes = [route for route in shared_routes() if isinstance(route, Route)]
    return next(route.endpoint for route in routes if route.path == path)


@pytest.mark.asyncio
async def test_an_asset_request_is_counted_by_what_was_served() -> None:
    recorder = Recorder()
    async with ctx.scope("test", observability=recorder.observability()):
        first = await endpoint_of(f"/{MAIN_JS}")(request_of(headers={"accept-encoding": "gzip"}))
        await endpoint_of(f"/{MAIN_JS}")(
            request_of(
                query=b"v=old",
                headers={"if-none-match": first.headers["etag"], "accept-encoding": "gzip"},
            )
        )

    assert recorder.metrics == [
        (
            "paive.asset.requests",
            1,
            "counter",
            {
                "paive.asset.kind": "script",
                "paive.asset.version": "none",
                "paive.asset.encoding": "gzip",
                "paive.asset.revalidated": False,
            },
        ),
        (
            "paive.asset.requests",
            1,
            "counter",
            {
                "paive.asset.kind": "script",
                "paive.asset.version": "stale",
                "paive.asset.encoding": "gzip",
                "paive.asset.revalidated": True,
            },
        ),
    ]
    # the same, bounded attributes are kept on the scope of the request
    assert recorder.attributes == [metric[3] for metric in recorder.metrics]


@pytest.mark.asyncio
async def test_every_shared_and_static_asset_names_its_kind() -> None:
    recorder = Recorder()
    routes = [route for route in shared_routes() if isinstance(route, Route)]
    font = next(route for route in routes if route.path.startswith("/assets/fonts/"))
    static = static_route("/x.css", "p {}", "text/css")
    async with ctx.scope(
        "test",
        Branding(variables={"--pv-accent": "#123456"}),
        observability=recorder.observability(),
    ):
        sheet = await endpoint_of(f"/{MAIN_CSS}")(request_of())
        version = str(sheet.headers["etag"]).strip('"')[:12]
        await endpoint_of(f"/{MAIN_CSS}")(request_of(query=f"v={version}".encode()))
        await font.endpoint(request_of())
        await static.endpoint(request_of())

    assert [metric[3]["paive.asset.kind"] for metric in recorder.metrics] == [
        "stylesheet",
        "stylesheet",
        "font",
        "static",
    ]
    assert recorder.metrics[1][3]["paive.asset.version"] == "current"
    assert all(
        isinstance(value, str | bool) for metric in recorder.metrics for value in metric[3].values()
    )


@pytest.mark.asyncio
async def test_assets_are_served_without_a_context() -> None:
    response = await endpoint_of(f"/{MAIN_CSS}")(request_of())
    assert response.status_code == 200
    assert b"--pv-accent" in response.body


@pytest.mark.asyncio
async def test_page_and_fragment_responses_mark_the_request() -> None:
    recorder = Recorder()
    async with ctx.scope("test", observability=recorder.observability()):
        page_response(htmx.document(htmx.head(htmx.title("x")), htmx.body(htmx.p("x")), lang="en"))
        fragment_response(htmx.p("x"))

    assert recorder.attributes == [
        {"paive.response.kind": "page"},
        {"paive.response.kind": "fragment"},
    ]


@pytest.mark.asyncio
async def test_every_response_of_the_library_records_its_kind_once() -> None:
    page = htmx.document(htmx.head(htmx.title("x")), htmx.body(htmx.p("x")), lang="en")
    recorder = Recorder()
    async with ctx.scope("test", observability=recorder.observability()):
        document_response(page, policy=lambda _: "default-src 'none'")
        html_response(htmx.p("x"))
        htmx.respond(htmx.p("x"), trigger="done")
        event_stream_response(_nothing())

    assert recorder.attributes == [
        {"paive.response.kind": "page"},
        {"paive.response.kind": "fragment"},
        {"paive.response.kind": "fragment"},
        {"paive.response.kind": "event_stream"},
    ]


async def _nothing() -> AsyncGenerator[Node | ServerEvent]:
    return
    yield  # pragma: no cover


@pytest.mark.asyncio
async def test_a_message_which_does_not_render_records_its_error_type_only() -> None:
    recorder = Recorder()
    async with ctx.scope("test", observability=recorder.observability()):
        response = event_stream_response(_unrenderable())
        chunks = [chunk async for chunk in response.body_iterator]

    assert chunks[-1] == b"event: pv:end\ndata: \n\n"
    assert recorder.events == [
        (
            ObservabilityLevel.ERROR,
            "paive.event_stream.render_failed",
            {"paive.response.kind": "event_stream", "paive.error.type": "MarkupError"},
        )
    ]
    # the message of the error, which may quote the content, is never recorded
    assert "too long" not in str(recorder.events)


async def _unrenderable() -> AsyncGenerator[Node | ServerEvent]:
    yield htmx.p("x" * 9_000_000)


@pytest.mark.asyncio
async def test_the_encodings_and_the_counter_unit_are_recorded() -> None:
    recorder = Recorder()
    async with ctx.scope("test", observability=recorder.observability()):
        await endpoint_of(f"/{MAIN_JS}")(request_of())
        await endpoint_of(f"/{MAIN_JS}")(request_of(headers={"accept-encoding": "gzip"}))

    assert [metric[3]["paive.asset.encoding"] for metric in recorder.metrics] == [
        "identity",
        "gzip",
    ]
    assert [(name, kind) for name, _, kind, _ in recorder.metrics] == [
        ("paive.asset.requests", "counter")
    ] * 2
    assert recorder.units == ["{request}", "{request}"]


@pytest.mark.asyncio
async def test_a_refused_body_is_recorded_with_its_reason() -> None:
    recorder = Recorder()
    async with ctx.scope("test", observability=recorder.observability()):
        for body, length in ((b"x" * 10, "10"), (b"x", "x"), (b"x", "-1")):
            refused = request_of(body=body, headers={"content-length": length})
            assert await read_body(refused, limit=4) is None

        assert await read_form(request_of(body=b"x" * 10, headers=URLENCODED), limit=4) is None
        with pytest.raises(HTTPException):
            await read_multipart(request_of(body=b"a=b"), limit=100)
        with pytest.raises(HTTPException):
            await read_multipart(
                request_of(body=b"garbage", headers={"content-type": "multipart/form-data"}),
                limit=100,
            )
        assert await read_body(request_of(body=b"ok"), limit=4) == b"ok"
        with pytest.raises(HTTPException):
            await read_form(
                request_of(body=b"a=b", headers={"content-type": "multipart/form-data"}), limit=100
            )
        with pytest.raises(HTTPException):
            await read_form_values(request_of(body=b"a=b"), limit=100)

    reasons = [(lvl, event, attrs["paive.body.reason"]) for lvl, event, attrs in recorder.events]
    assert reasons == [
        (ObservabilityLevel.WARNING, "paive.body.rejected", "too_large"),
        (ObservabilityLevel.WARNING, "paive.body.rejected", "invalid_length"),
        (ObservabilityLevel.WARNING, "paive.body.rejected", "invalid_length"),
        (ObservabilityLevel.WARNING, "paive.body.rejected", "too_large"),
        (ObservabilityLevel.WARNING, "paive.body.rejected", "not_multipart"),
        (ObservabilityLevel.WARNING, "paive.body.rejected", "malformed"),
        (ObservabilityLevel.WARNING, "paive.body.rejected", "not_urlencoded"),
        (ObservabilityLevel.WARNING, "paive.body.rejected", "not_urlencoded"),
    ]
    # only the reasons about size carry the limit which was set
    limits = [attrs.get("paive.body.limit") for _, _, attrs in recorder.events]
    assert limits == [4, 4, 4, 4, None, None, None, None]
    assert [set(attrs) for _, _, attrs in recorder.events] == [
        {"paive.body.reason", "paive.body.limit"}
    ] * 4 + [{"paive.body.reason"}] * 4


@pytest.mark.asyncio
async def test_too_many_fields_of_a_form_are_recorded_as_malformed() -> None:
    recorder = Recorder()
    async with ctx.scope("test", observability=recorder.observability()):
        with pytest.raises(HTTPException) as caught:
            await read_form(
                request_of(body=b"&".join(b"a=1" for _ in range(1001)), headers=URLENCODED),
                limit=100_000,
            )

    assert caught.value.status_code == 400
    assert recorder.events == [
        (ObservabilityLevel.WARNING, "paive.body.rejected", {"paive.body.reason": "malformed"})
    ]


@pytest.mark.asyncio
async def test_asset_records_land_on_the_request_scope_of_the_haiway_middleware() -> None:
    recorder = Recorder()
    app = application(
        ServerContext(
            Branding(variables={"--pv-accent": "#123456"}), observability=recorder.observability()
        ),
        routes=shared_routes(),
    )
    async with app.router.lifespan_context(app):
        status, _, _ = await call(app, "GET", f"/{MAIN_JS}")

    assert status == 200
    recorded = {key for attributes in recorder.attributes for key in attributes}
    assert {"http.route", "http.response.status_code", "paive.asset.kind"} <= recorded
    assert [metric[0] for metric in recorder.metrics if metric[0].startswith("paive.")] == [
        "paive.asset.requests"
    ]
