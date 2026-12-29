from collections.abc import AsyncIterator, MutableMapping, MutableSequence, Sequence
from hashlib import sha256
from pathlib import Path
from typing import Any

import pytest
from haiway import ObservabilityLevel, ValidationError, ctx

from paive import STREAM_END, ServerEvent, event_stream_response
from paive.markup import MarkupError, Node, html_response, htmx, render
from tests.test_telemetry import Recorder

SSE = Path(__file__).parent.parent / "src" / "paive" / "hx-sse.min.js"
# The core (htmx.min.js) and the extension are upgraded together, from the same htmx tag: take
# both files from the same release and change this sum with them.
SSE_SHA256 = "650d88a96a017a50ca0e16ffcf8663ca9ebd12a7e2e73ab22086540e5924ce5f"


def test_the_vendored_extension_is_the_pinned_one() -> None:
    assert sha256(SSE.read_bytes()).hexdigest() == SSE_SHA256


async def _source(messages: Sequence[Node | ServerEvent], /) -> AsyncIterator[Node | ServerEvent]:
    for message in messages:
        yield message


def _text(chunk: str | bytes | memoryview, /) -> str:
    return chunk if isinstance(chunk, str) else bytes(chunk).decode()


_OPEN = ":\n\n"
_END = "event: pv:end\ndata: \n\n"


async def _body(messages: Sequence[Node | ServerEvent], /) -> str:
    # the messages: what follows the comment every stream starts with
    async with ctx.scope("test"):
        response = event_stream_response(_source(messages))
        opened, *chunks = [_text(chunk) async for chunk in response.body_iterator]

    assert opened == _OPEN
    return "".join(chunks)


@pytest.mark.asyncio
async def test_a_stream_is_opened_by_a_comment_before_its_source_has_a_message() -> None:
    steps: MutableSequence[str] = []

    async def messages() -> AsyncIterator[Node | ServerEvent]:
        try:
            steps.append("asked")
            yield htmx.p("one")

        finally:
            steps.append("closed")

    async with ctx.scope("test"):
        body = event_stream_response(messages()).body_iterator
        assert _text(await anext(body)) == _OPEN
        assert steps == []
        assert _text(await anext(body)) == "data: <p>one</p>\n\n"
        await body.aclose()  # pyright: ignore[reportAttributeAccessIssue]

    assert steps == ["asked", "closed"]


@pytest.mark.asyncio
async def test_a_source_is_closed_when_the_client_goes_away_at_the_opening_comment() -> None:
    class Source:
        closed = False

        def __aiter__(self) -> Source:
            return self

        async def __anext__(self) -> Node:
            raise AssertionError("never asked")

        async def aclose(self) -> None:
            self.closed = True

    source = Source()
    async with ctx.scope("test"):
        body = event_stream_response(source).body_iterator
        await anext(body)
        await body.aclose()  # pyright: ignore[reportAttributeAccessIssue]

    assert source.closed


@pytest.mark.asyncio
async def test_a_node_is_one_unnamed_message_with_a_data_line_per_line() -> None:
    node = htmx.div("a\nb\r\nc\rd")
    assert render(node) == "<div>a\nb\r\nc\rd</div>"
    assert await _body([node]) == "data: <div>a\ndata: b\ndata: c\ndata: d</div>\n\n" + _END


@pytest.mark.asyncio
async def test_a_single_line_node_and_following_messages_are_separate() -> None:
    body = await _body([htmx.p("one"), htmx.p("two")])
    assert body == "data: <p>one</p>\n\ndata: <p>two</p>\n\n" + _END


@pytest.mark.asyncio
async def test_hostile_text_of_a_streamed_node_is_escaped() -> None:
    body = await _body([htmx.p('<script>alert("x")</script>\ndata: forged\n\nevent: boom')])
    assert "<script>" not in body
    assert "&lt;script&gt;" in body
    # every line of the message is a data line, so the text forges neither field nor message
    message = body.removesuffix(_END)
    assert message.endswith("\n\n")
    assert all(line.startswith("data: ") for line in message.rstrip("\n").split("\n"))
    assert message.count("\n\n") == 1


@pytest.mark.asyncio
async def test_a_named_event_has_its_name_and_data_lines() -> None:
    assert await _body([ServerEvent(name="done")]) == "event: done\ndata: \n\n" + _END
    assert await _body([ServerEvent(name="tick", data="1\n2\r\n3")]) == (
        "event: tick\ndata: 1\ndata: 2\ndata: 3\n\n" + _END
    )


@pytest.mark.asyncio
async def test_nothing_but_event_and_data_is_written() -> None:
    body = await _body([htmx.p("x"), ServerEvent(name="e", data="y")])
    assert "id:" not in body
    assert "retry:" not in body


@pytest.mark.parametrize("name", ["", "a\nb", "a\rb", "a\x00b", "a b", "1a", "x\n"])
def test_a_bad_event_name_is_refused(name: str) -> None:
    with pytest.raises(ValidationError):
        ServerEvent(name=name)


def test_event_data_may_hold_newlines_but_no_nul() -> None:
    assert ServerEvent(name="e", data="a\nb\rc").data == "a\nb\rc"
    with pytest.raises(ValidationError):
        ServerEvent(name="e", data="a\x00b")

    with pytest.raises(ValidationError):
        ServerEvent(name="e", data="\ud800")


@pytest.mark.asyncio
async def test_the_response_headers() -> None:
    async with ctx.scope("test"):
        response = event_stream_response(_source([ServerEvent(name="done")]))

    assert response.status_code == 200
    assert response.headers["content-type"] == "text/event-stream; charset=utf-8"
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-accel-buffering"] == "no"
    # the policy of a fragment, read from the response of one: the two never drift apart
    fragment = html_response(htmx.span("x"))
    assert (
        response.headers["content-security-policy"] == (fragment.headers["content-security-policy"])
    )
    assert "default-src 'none'" in response.headers["content-security-policy"]


@pytest.mark.asyncio
async def test_a_message_which_does_not_render_ends_the_stream_without_a_partial_one() -> None:
    too_deep: Node = htmx.span("x")
    for _ in range(300):
        too_deep = htmx.span(too_deep)

    async with ctx.scope("test"):
        response = event_stream_response(
            _source([htmx.p("before"), too_deep, htmx.p("after")]),
        )
        chunks = [_text(chunk) async for chunk in response.body_iterator]

    assert chunks == [_OPEN, "data: <p>before</p>\n\n", _END]


@pytest.mark.asyncio
async def test_a_finite_stream_ends_with_the_end_event() -> None:
    assert STREAM_END == "pv:end"
    assert await _body([]) == _END
    assert (await _body([htmx.p("one")])).endswith(f"event: {STREAM_END}\ndata: \n\n")


@pytest.mark.asyncio
async def test_an_error_of_the_source_propagates_and_ends_nothing() -> None:
    async def failing() -> AsyncIterator[Node | ServerEvent]:
        yield htmx.p("one")
        raise RuntimeError("source")

    chunks: MutableSequence[str] = []
    async with ctx.scope("test"):
        response = event_stream_response(failing())
        with pytest.raises(RuntimeError):
            async for chunk in response.body_iterator:
                chunks.append(_text(chunk))

    assert chunks == [_OPEN, "data: <p>one</p>\n\n"]


def test_the_connect_and_close_attributes() -> None:
    assert render(htmx.div(hx_sse_connect="updates", hx_swap="beforeend")) == (
        '<div hx-sse:connect="updates" hx-swap="beforeend"></div>'
    )
    assert render(htmx.div(hx_sse_close="done")) == '<div hx-sse:close="done"></div>'


@pytest.mark.parametrize("url", ["javascript:alert(1)", "data:text/html,x"])
def test_a_script_url_is_refused_by_connect(url: str) -> None:
    with pytest.raises(MarkupError):
        htmx.div(hx_sse_connect=url)


@pytest.mark.parametrize("name", ["", "a b", "a\nb"])
def test_a_bad_close_event_is_refused(name: str) -> None:
    with pytest.raises(MarkupError):
        htmx.div(hx_sse_close=name)


@pytest.mark.asyncio
async def test_a_source_which_fails_with_an_os_error_is_recorded_in_the_scope() -> None:
    recorder = Recorder()

    async def failing() -> AsyncIterator[Node | ServerEvent]:
        yield htmx.p("one")
        raise ConnectionResetError("source gone")

    sent: MutableSequence[bytes] = []

    async def send(message: MutableMapping[str, Any]) -> None:
        sent.append(message.get("body", b""))

    async with ctx.scope("test", observability=recorder.observability()):
        response = event_stream_response(failing())
        with pytest.raises(ConnectionResetError):
            await response.stream_response(send)

    # the failure of the source is an error of the stream - not a client which went away
    assert [(level, message) for level, message, _ in recorder.logs] == [
        (ObservabilityLevel.ERROR, "Response streaming failed")
    ]
    assert isinstance(recorder.logs[0][2], ConnectionResetError)
    assert b"data: <p>one</p>\n\n" in sent


@pytest.mark.asyncio
async def test_a_message_with_inline_code_ends_the_stream_and_is_recorded() -> None:
    recorder = Recorder()
    async with ctx.scope("test", observability=recorder.observability()):
        response = event_stream_response(
            _source([htmx.p("ok"), htmx.div(htmx.inline_script("run()")), htmx.p("after")])
        )
        chunks = [_text(chunk) async for chunk in response.body_iterator]

    assert chunks == [_OPEN, "data: <p>ok</p>\n\n", _END]
    assert [
        (level, event, attrs["paive.error.type"]) for level, event, attrs in recorder.events
    ] == [(ObservabilityLevel.ERROR, "paive.event_stream.render_failed", "MarkupError")]


@pytest.mark.asyncio
async def test_a_message_with_a_repeated_id_ends_the_stream_and_is_recorded() -> None:
    recorder = Recorder()
    async with ctx.scope("test", observability=recorder.observability()):
        response = event_stream_response(
            _source([htmx.p("ok", id="a"), htmx.div(htmx.p(id="b"), htmx.p(id="b")), htmx.p("x")])
        )
        chunks = [_text(chunk) async for chunk in response.body_iterator]

    assert chunks == [_OPEN, 'data: <p id="a">ok</p>\n\n', _END]
    assert [
        (level, event, attrs["paive.error.type"]) for level, event, attrs in recorder.events
    ] == [(ObservabilityLevel.ERROR, "paive.event_stream.render_failed", "MarkupError")]


@pytest.mark.asyncio
async def test_the_messages_are_closed_when_the_client_goes_away() -> None:
    finished: MutableSequence[str] = []

    async def messages() -> AsyncIterator[Node | ServerEvent]:
        try:
            yield htmx.p("one")
            yield htmx.p("two")

        finally:
            finished.append("closed")

    async with ctx.scope("test"):
        response = event_stream_response(messages())
        body = response.body_iterator
        assert _text(await anext(body)) == _OPEN
        assert _text(await anext(body)) == "data: <p>one</p>\n\n"
        await body.aclose()  # pyright: ignore[reportAttributeAccessIssue]

    assert finished == ["closed"]


@pytest.mark.asyncio
async def test_the_messages_are_closed_when_a_message_does_not_render() -> None:
    finished: MutableSequence[str] = []

    async def messages() -> AsyncIterator[Node | ServerEvent]:
        try:
            yield htmx.p("one")
            yield htmx.inline_script("x = 1")  # a stream message cannot carry inline code
            yield htmx.p("never sent")

        finally:
            finished.append("closed")

    body = await _body_of(messages())

    assert body.endswith(_END)
    assert "never sent" not in body
    assert finished == ["closed"]


async def _body_of(source: AsyncIterator[Node | ServerEvent], /) -> str:
    async with ctx.scope("test"):
        response = event_stream_response(source)
        return "".join([_text(chunk) async for chunk in response.body_iterator])
