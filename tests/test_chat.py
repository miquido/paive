import asyncio
import inspect
from collections.abc import AsyncIterable, AsyncIterator, MutableSequence
from datetime import UTC, datetime

import pytest
from haiway import ObservabilityLevel, ValidationError, ctx
from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Route

from paive import STREAM_END, event_stream_response
from paive._hooks import (
    CHAT_END,
    CHAT_INTERRUPTED,
    CHAT_PENDING_LINE,
    CHAT_STOP,
    CHAT_STOPPED,
    CHAT_STREAM,
)
from paive.components import (
    CHAT_COMPOSER,
    CHAT_LOG,
    CHAT_PENDING,
    STYLES,
    ChatPending,
    ChatStatus,
    Target,
    ui,
)
from paive.components._chat import (
    _STATUS_TONES,  # pyright: ignore[reportPrivateUsage]
    chat_composer,
    chat_log,
    chat_message,
    chat_notice,
    chat_step,
    chat_stream,
    typing,
)
from paive.formatting import time_of
from paive.markup import MarkupError, Node, htmx, render
from paive.pages import ON_READY
from paive.texts import Texts
from tests._asgi import Serve, call
from tests._client import CLIENT, client_source
from tests.test_telemetry import Recorder

HOSTILE = '"><script>alert(1)</script>'


def test_chat_log_is_a_named_focusable_log_region() -> None:
    html = render(chat_log(chat_message("Hi", author="Ann"), label="Conversation", id="chat"))
    assert html.startswith('<div id="chat" role="log" aria-label="Conversation" tabindex="0"')
    assert f"data-{CHAT_LOG}" in html
    assert "<article" in html


def test_chat_log_takes_a_target_or_an_id_and_refuses_a_bad_one() -> None:
    assert 'id="messages"' in render(chat_log(label="x", id=Target(id="messages")))
    with pytest.raises(MarkupError):
        chat_log(label="x", id="a b")
    with pytest.raises(MarkupError):
        chat_log(label="x", id='a"b')


def test_an_empty_chat_log_is_still_a_log() -> None:
    assert 'role="log"' in render(chat_log(label="x", id="c"))


def test_chat_message_names_its_author_and_wraps_the_content_in_a_bubble() -> None:
    html = render(chat_message("Hello", author="Ann"))
    assert html.startswith("<article")
    assert "<strong>Ann</strong>" in html
    assert ">Hello</div>" in html
    assert html.index("Ann") < html.index("Hello")
    assert "<time" not in html


def test_chat_message_shows_the_time_and_the_status() -> None:
    moment = datetime(2026, 3, 4, 12, 30, tzinfo=UTC)
    html = render(chat_message("Hi", author="Ann", at=moment, status=ChatStatus(text="Sent")))
    assert render(time_of(moment)) in html
    assert ">Sent</span>" in html
    # the status follows the message
    assert html.index("Hi") < html.index("Sent")


def test_the_two_sides_differ_in_style_and_both_are_valid() -> None:
    incoming = render(chat_message("a", author="x"))
    outgoing = render(chat_message("a", author="x", side="outgoing"))
    assert incoming == render(chat_message("a", author="x", side="incoming"))
    assert incoming != outgoing
    sheet = STYLES.stylesheet()
    assert "align-self:flex-start" in sheet
    assert "align-self:flex-end" in sheet


def test_chat_message_refuses_an_unknown_side_and_a_bad_id() -> None:
    with pytest.raises(MarkupError):
        chat_message("a", author="x", side="left")  # pyright: ignore[reportArgumentType]
    with pytest.raises(MarkupError):
        chat_message("a", author="x", id="a b")
    assert 'id="m-1"' in render(chat_message("a", author="x", id="m-1"))


def test_chat_message_takes_markdown_and_escapes_the_rest() -> None:
    assert "<strong>bold</strong>" in render(chat_message(ui.markdown("**bold**"), author="x"))
    html = render(chat_message(HOSTILE, author=HOSTILE, status=ChatStatus(text=HOSTILE)))
    assert "<script>" not in html


def test_the_bubble_wraps_long_words_and_is_limited_in_width() -> None:
    sheet = STYLES.stylesheet()
    assert "overflow-wrap:anywhere" in sheet
    assert "max-width:min(40rem,85%)" in sheet.replace(" ", "")


def test_chat_composer_is_a_form_appending_to_the_log() -> None:
    html = render(chat_composer(endpoint="send", target="#chat"))
    assert html.startswith("<form")
    assert f'data-{CHAT_COMPOSER}=""' in html.split(">", 1)[0]
    assert 'hx-post="send"' in html
    assert 'hx-target="#chat"' in html
    assert 'hx-swap="beforeend"' in html
    # the client script clears the text area itself, as soon as the request is built
    assert "data-reset-on-success" not in html
    assert '<textarea id="pv-message" name="message" rows="1"' in html
    assert ">Message</label>" in html
    assert 'type="submit"' in html
    assert ">Send</button>" in html


def test_chat_composer_takes_a_target_and_its_texts() -> None:
    html = render(
        chat_composer(
            endpoint="/s",
            target=Target(id="log"),
            name="text",
            label="Wiadomość",
            placeholder="Napisz…",
            send_label="Wyślij",
            hint="Enter wysyła, Shift+Enter nowa linia",
        )
    )
    assert 'hx-target="#log"' in html
    assert 'name="text"' in html
    assert ">Wiadomość</label>" in html
    assert 'placeholder="Napisz…"' in html
    assert ">Wyślij</button>" in html
    assert "Enter wysyła, Shift+Enter nowa linia" in html
    assert 'aria-describedby="pv-text-hint pv-text-error"' in html


def test_chat_composer_without_a_hint_says_nothing_of_keys_and_escapes() -> None:
    assert "Enter" not in render(chat_composer(endpoint="s", target="#c"))
    html = render(
        chat_composer(
            endpoint="s",
            target="#c",
            label=HOSTILE,
            placeholder=HOSTILE,
            send_label=HOSTILE,
            hint=HOSTILE,
        )
    )
    assert "<script>" not in html


def test_chat_composer_refuses_an_endpoint_which_runs_code() -> None:
    with pytest.raises(MarkupError):
        chat_composer(endpoint="javascript:alert(1)", target="#c")


def test_typing_is_a_polite_status_with_hidden_dots() -> None:
    html = render(typing())
    assert html.startswith('<div role="status"')
    assert html.count('aria-hidden="true"') == 1
    assert html.count("<span class=") == 3  # the dots
    assert "<span>Typing…</span>" in html
    assert "<span>Pisze…</span>" in render(typing("Pisze…"))
    assert "<script>" not in render(typing(HOSTILE))


def test_typing_pulses_and_stands_still_for_reduced_motion() -> None:
    sheet = STYLES.stylesheet()
    assert "animation:pv-pulse 1.2s" in sheet.replace(" 1.2s ease-in-out infinite", " 1.2s")
    assert "prefers-reduced-motion" in sheet


def test_the_client_sends_on_enter_unless_composing_and_follows_the_end() -> None:
    script = client_source()
    assert "event.isComposing" in script
    assert "event.shiftKey" in script
    assert "requestSubmit" in script
    assert "prefers-reduced-motion" in script
    assert "htmx:before:swap" in script


def test_the_namespace_holds_the_chat() -> None:
    assert ui.chat_log is chat_log
    assert ui.chat_message is chat_message
    assert ui.chat_composer is chat_composer
    assert ui.typing is typing


def test_a_composer_gives_its_text_area_the_id_it_is_given() -> None:
    assert 'id="pv-message"' in render(chat_composer(endpoint="/m", target="#log"))
    html = render(chat_composer(endpoint="/m", target="#log", id="reply-text"))
    assert 'id="reply-text"' in html
    assert 'id="pv-message"' not in html


def test_a_status_tone_is_not_a_plain_status() -> None:
    plain = render(chat_message("a", author="x", status=ChatStatus(text="Failed")))
    failed = render(chat_message("a", author="x", status=ChatStatus(text="Failed", tone="error")))
    warned = render(chat_message("a", author="x", status=ChatStatus(text="Failed", tone="warning")))
    assert len({plain, failed, warned}) == 3
    with pytest.raises(ValidationError):
        ChatStatus(text="x", tone="nope")  # pyright: ignore[reportArgumentType]


def test_the_client_script_settles_a_log_when_its_panel_is_shown() -> None:
    assert "SHOW, settle" in client_source()


def test_only_a_plain_text_message_keeps_its_line_breaks() -> None:
    text = render(chat_message("one\ntwo", author="x"))
    markdown = render(chat_message(ui.markdown("one\n\ntwo"), author="x"))
    node = render(chat_message(htmx.span("one"), author="x"))
    # the stylesheet carries the rule once; which bubbles name it is told by the class
    from paive.components._chat import _BUBBLE_TEXT  # pyright: ignore[reportPrivateUsage]

    assert "white-space:pre-wrap" in _BUBBLE_TEXT.css.replace(" ", "")
    assert _BUBBLE_TEXT.name in text
    assert _BUBBLE_TEXT.name not in markdown
    assert _BUBBLE_TEXT.name not in node
    assert _BUBBLE_TEXT.name in STYLES.stylesheet()
    assert "overflow-wrap:anywhere" in STYLES.stylesheet()


def test_a_refusal_is_shown_in_the_error_element_of_the_area_not_in_the_log() -> None:
    html = render(chat_composer(endpoint="send", target="#chat"))
    opening = html.split(">", 1)[0]
    assert 'hx-status:4xx="target:#pv-message-error swap:innerHTML"' in opening
    # a failure of the server is the composer's error too, not a message of the log
    assert 'hx-status:5xx="target:#pv-message-error swap:innerHTML"' in opening
    assert 'hx-target="#chat"' in opening
    assert 'hx-swap="beforeend"' in opening
    other = render(chat_composer(endpoint="send", target="#chat", id="reply"))
    assert 'hx-status:4xx="target:#reply-error swap:innerHTML"' in other.split(">", 1)[0]
    assert 'hx-status:5xx="target:#reply-error swap:innerHTML"' in other.split(">", 1)[0]


def test_the_composer_always_writes_the_empty_error_element_its_area_is_described_by() -> None:
    html = render(chat_composer(endpoint="send", target="#chat", hint="Enter sends"))
    assert 'aria-describedby="pv-message-hint pv-message-error"' in html
    assert '<span id="pv-message-error"' in html
    assert 'role="alert"' in html
    assert "></span>" in html.split('id="pv-message-error"', 1)[1][:80]
    assert "aria-invalid" not in html
    assert 'aria-describedby="pv-message-error"' in render(
        chat_composer(endpoint="send", target="#chat")
    )
    assert html.count('id="pv-message-error"') == 1


def test_the_composer_shows_an_error_given_from_the_start() -> None:
    html = render(chat_composer(endpoint="send", target="#chat", error="Write a message first."))
    assert ">Write a message first.</span>" in html
    assert 'aria-invalid="true"' in html
    assert html.count('id="pv-message-error"') == 1
    assert "value" not in inspect.signature(chat_composer).parameters


def test_a_tone_belongs_to_a_status_and_a_status_has_a_text() -> None:
    with pytest.raises(TypeError):
        chat_message("x", author="A", status_tone="error")  # pyright: ignore[reportCallIssue]

    with pytest.raises(ValidationError):
        ChatStatus(text=" ", tone="error")

    status = ChatStatus(text="failed", tone="error")
    assert "failed" in render(chat_message("x", author="A", status=status))
    assert "failed" not in render(chat_message("x", author="A"))


def test_the_ids_of_a_chat_are_checked_by_the_one_rule_of_ids() -> None:
    assert render(chat_log(label="L", id=Target(id="log"))) == render(chat_log(label="L", id="log"))
    for bad in ("1a", "a.b", "a b"):
        with pytest.raises(MarkupError):
            chat_log(label="L", id=bad)

        with pytest.raises(MarkupError):
            chat_message("x", author="A", id=bad)


def test_a_chat_status_tone_is_always_one_of_the_tones() -> None:
    assert ChatStatus(text="x").tone == "info"
    with pytest.raises(ValidationError):
        ChatStatus(text="x", tone=None)  # pyright: ignore[reportArgumentType]

    plain = render(chat_message("a", author="x", status=ChatStatus(text="Sent")))
    info = ChatStatus(text="Sent", tone="info")
    assert plain == render(chat_message("a", author="x", status=info))


def test_a_pending_message_is_busy_and_shows_the_pending_line_in_place_of_a_status() -> None:
    html = render(chat_message("Draft", author="Ann", status=ChatPending()))
    assert 'aria-busy="true"' in html
    assert f"data-{CHAT_PENDING}" in html
    assert html.count('aria-hidden="true"') == 1
    assert f"<span>{Texts().typing_text}</span></span>" in html
    assert 'role="' not in html
    own = render(chat_message("Draft", author="Ann", status=ChatPending(text="Writing")))
    assert "<span>Writing</span>" in own
    assert Texts().typing_text not in own
    settled = render(chat_message("Draft", author="Ann", status=ChatStatus(text="Sent")))
    assert "aria-busy" not in settled
    assert CHAT_PENDING not in settled
    assert "aria-busy" not in render(chat_message("Draft", author="Ann"))


def test_a_pending_text_is_not_blank_and_is_escaped() -> None:
    assert ChatPending().text is None
    with pytest.raises(ValidationError):
        ChatPending(text=" ")

    assert "<script>" not in render(chat_step("x", status=ChatPending(text=HOSTILE)))


def test_a_step_with_details_is_a_native_details_with_the_row_as_its_summary() -> None:
    html = render(chat_step("Looked up", ui.text("order 12"), ui.text("shipped")))
    assert html.startswith("<details")
    assert "<summary" in html
    assert html.index("</summary>") < html.index("order 12") < html.index("shipped")
    assert html.index("Looked up") < html.index("</summary>")
    assert " open" not in html


def test_a_step_without_details_is_a_plain_row_which_cannot_be_opened() -> None:
    html = render(chat_step("Looked up"))
    assert html.startswith("<div")
    assert "<details" not in html
    assert "<summary" not in html
    assert "<article" not in html


def test_a_step_shows_its_description_its_status_and_its_time() -> None:
    moment = datetime(2026, 3, 4, 12, 30, tzinfo=UTC)
    html = render(
        chat_step(
            "Looked up",
            description="order 12",
            status=ChatStatus(text="Done", tone="success"),
            at=moment,
        )
    )
    assert html.index("Looked up") < html.index("order 12") < html.index("Done")
    assert render(time_of(moment)) in html
    bare = render(chat_step("Looked up"))
    assert "<time" not in bare
    assert "order 12" not in bare


def test_a_pending_step_is_busy_and_says_in_progress_by_default() -> None:
    html = render(chat_step("Searching", status=ChatPending()))
    assert html.startswith('<div aria-busy="true"')
    assert f"data-{CHAT_PENDING}" in html
    assert f"<span>{Texts().chat_step_pending_text}</span>" in html
    assert "<span>Searching…</span>" in render(
        chat_step("Searching", status=ChatPending(text="Searching…"))
    )
    detailed = render(chat_step("Searching", ui.text("x"), status=ChatPending()))
    assert detailed.startswith('<details aria-busy="true"')


def test_a_step_escapes_what_it_is_given_and_refuses_a_blank_title_or_description() -> None:
    html = render(chat_step(HOSTILE, HOSTILE, description=HOSTILE, status=ChatStatus(text=HOSTILE)))
    assert "<script>" not in html
    for title in ("", "  "):
        with pytest.raises(MarkupError):
            chat_step(title)

    with pytest.raises(MarkupError):
        chat_step("x", description=" ")


def test_a_step_takes_an_id_checked_by_the_one_rule() -> None:
    assert 'id="s-1"' in render(chat_step("x", id="s-1"))
    assert 'id="s-1"' in render(chat_step("x", ui.text("d"), id=Target(id="s-1")))
    with pytest.raises(MarkupError):
        chat_step("x", id="a b")


def test_a_failed_step_is_heavier_and_coloured_by_its_tone() -> None:
    plain = render(chat_step("x", status=ChatStatus(text="Done")))
    failed = render(chat_step("x", status=ChatStatus(text="Failed", tone="error")))
    assert plain != failed.replace("Failed", "Done")
    error = _STATUS_TONES["error"]
    assert error is not None
    assert error.name in failed
    assert error.name not in plain
    assert "font-weight:600" in error.css.replace(" ", "")


def test_a_step_is_muted_and_distinct_from_a_bubble() -> None:
    html = render(chat_step("x"))
    assert "<article" not in html
    sheet = STYLES.stylesheet().replace(" ", "")
    assert "border-inline-start:2pxsolidvar(--pv-border)" in sheet


def test_a_notice_is_one_muted_line_which_is_no_bubble() -> None:
    moment = datetime(2026, 3, 4, 12, 30, tzinfo=UTC)
    html = render(chat_notice("Earlier messages were archived.", at=moment))
    assert html.startswith("<p")
    assert "Earlier messages were archived." in html
    assert render(time_of(moment)) in html
    assert "<article" not in html
    assert "<time" not in render(chat_notice("x"))


def test_a_notice_takes_a_tone_an_id_and_refuses_blank_text() -> None:
    info = render(chat_notice("x"))
    assert info == render(chat_notice("x", tone="info"))
    assert info != render(chat_notice("x", tone="warning"))
    assert 'id="n-1"' in render(chat_notice("x", id="n-1"))
    for text in ("", "  "):
        with pytest.raises(MarkupError):
            chat_notice(text)

    with pytest.raises(MarkupError):
        chat_notice("x", tone="loud")  # pyright: ignore[reportArgumentType]

    with pytest.raises(MarkupError):
        chat_notice("x", id="a b")

    assert "<script>" not in render(chat_notice(HOSTILE))


def test_a_live_chat_log_connects_when_the_page_is_ready_and_adds_at_the_end() -> None:
    html = render(chat_log(label="L", id="chat", live_endpoint="/events"))
    assert 'hx-sse:connect="/events"' in html
    assert f'hx-trigger="{ON_READY}"' in html
    assert 'hx-swap="beforeend"' in html
    assert f'hx-sse:close="{STREAM_END}"' in html
    plain = render(chat_log(label="L", id="chat"))
    assert "hx-sse" not in plain
    assert "hx-swap" not in plain
    assert "hx-trigger" not in plain


def test_the_colour_of_a_notice_tone_is_not_overridden_by_its_base() -> None:
    sheet = STYLES.stylesheet()
    for tone in ("info", "error"):
        classes = render(chat_notice("x", tone=tone)).split('class="')[1].split('"')[0].split()
        rules = [sheet[sheet.index(f".{name}{{") :].split("}")[0] for name in classes]
        assert sum("color:" in rule for rule in rules) == 1


def _stream_text(chunk: str | bytes | memoryview, /) -> str:
    return chunk if isinstance(chunk, str) else bytes(chunk).decode()


async def _items(*items: Node) -> AsyncIterator[Node]:
    for item in items:
        yield item


async def _streamed(source: AsyncIterable[Node], recorder: Recorder | None = None, /) -> str:
    # the whole body of the event stream of ``chat_stream`` over ``source``
    observability = None if recorder is None else recorder.observability()
    async with ctx.scope("test", observability=observability):
        response = event_stream_response(chat_stream(source))
        return "".join([_stream_text(chunk) async for chunk in response.body_iterator])


_END = f"event: {STREAM_END}\ndata: \n\n"


def _frame(node: Node, /) -> str:
    return f"data: {render(node)}\n\n"


# what a failed stream adds to the log before its end, whether an item was pending or not
_FAILED = _frame(chat_notice("Interrupted", tone="error")) + _END


@pytest.mark.asyncio
async def test_a_chat_stream_sends_an_item_first_as_it_is_and_then_morphs_it_by_its_id(
    serve: Serve,
) -> None:
    first = chat_message("Hel", author="A", status=ChatPending(), id="reply")
    step = chat_step("Looked up", status=ChatPending(), id="step")
    done = chat_message("Hello", author="A", id="reply")

    async def reply(request: Request) -> Response:
        return event_stream_response(chat_stream(_items(first, step, done)))

    app = await serve([Route("/reply", reply, methods=["POST"])])
    status, headers, body = await call(app, "POST", "/reply")

    assert (status, headers["content-type"]) == (200, "text/event-stream; charset=utf-8")
    morphed = htmx.place("#reply", done, swap="outerMorph")
    assert body.decode() == _frame(first) + _frame(step) + _frame(morphed) + _END
    assert body.decode().count('<article id="reply"') == 2


@pytest.mark.asyncio
async def test_the_ids_a_chat_stream_has_seen_are_those_of_its_own_call() -> None:
    item = chat_notice("Joined", id="n")
    assert await _streamed(_items(item)) == _frame(item) + _END
    # a second stream sends the item as it is again: nothing is kept between calls
    assert await _streamed(_items(item, item)) == (
        _frame(item) + _frame(htmx.place("#n", item, swap="outerMorph")) + _END
    )


@pytest.mark.asyncio
async def test_a_toast_passes_through_a_chat_stream_as_it_is() -> None:
    toast = ui.toast("Saved")
    item = chat_notice("Joined", id="n")
    assert await _streamed(_items(toast, item, toast)) == (
        _frame(toast) + _frame(item) + _frame(toast) + _END
    )


@pytest.mark.parametrize(
    "item",
    [
        htmx.p("no id"),
        htmx.fragment(chat_notice("x", id="n")),
        htmx.fragment("plain"),
        chat_message(ui.toast("inside"), author="A", id="m"),
    ],
)
@pytest.mark.asyncio
async def test_an_item_without_an_id_or_holding_a_toast_ends_the_stream_and_is_recorded(
    item: Node,
) -> None:
    recorder = Recorder()
    closed: MutableSequence[str] = []
    before = chat_notice("ok", id="ok")

    async def source() -> AsyncIterator[Node]:
        try:
            yield before
            yield item
            yield chat_notice("never sent", id="later")

        finally:
            closed.append("closed")

    body = await _streamed(source(), recorder)

    assert body == _frame(before) + _FAILED
    assert closed == ["closed"]
    assert [(level, event, attributes) for level, event, attributes in recorder.events] == [
        (ObservabilityLevel.ERROR, "paive.chat_stream.failed", {"paive.error.type": "MarkupError"})
    ]


@pytest.mark.asyncio
async def test_a_failing_source_ends_the_stream_as_a_finished_one_and_is_recorded_by_class() -> (
    None
):
    recorder = Recorder()
    closed: MutableSequence[str] = []
    before = chat_message("Hel", author="A", status=ChatPending(), id="reply")

    async def source() -> AsyncIterator[Node]:
        try:
            yield before
            raise LookupError("secret content of the reply")

        finally:
            closed.append("closed")

    body = await _streamed(source(), recorder)

    assert body == _frame(before) + _FAILED
    assert closed == ["closed"]
    assert [(event, attributes) for _, event, attributes in recorder.events] == [
        ("paive.chat_stream.failed", {"paive.error.type": "LookupError"})
    ]
    # never the message of the failure, which may quote the content
    assert "secret" not in repr((recorder.events, recorder.logs, recorder.attributes))
    assert "secret" not in body


@pytest.mark.asyncio
async def test_a_source_failing_before_its_first_item_still_says_so_in_the_log() -> None:
    async def source() -> AsyncIterator[Node]:
        raise LookupError("before anything")
        yield chat_notice("never", id="n")  # pyright: ignore[reportUnreachable]

    assert await _streamed(source()) == _FAILED
    async with ctx.scope("test", Texts(chat_interrupted_text="Przerwano")):
        notice = render(chat_notice("Przerwano", tone="error"))
        assert await _streamed(source()) == f"data: {notice}\n\n" + _END


@pytest.mark.asyncio
async def test_a_chat_stream_closes_its_source_when_it_is_closed() -> None:
    closed: MutableSequence[str] = []

    async def source() -> AsyncIterator[Node]:
        try:
            yield chat_notice("one", id="one")
            yield chat_notice("two", id="two")

        finally:
            closed.append("closed")

    async with ctx.scope("test"):
        stream = chat_stream(source())
        assert render(await anext(stream)).startswith('<p id="one"')
        await stream.aclose()

    assert closed == ["closed"]


@pytest.mark.asyncio
async def test_a_cancellation_of_a_chat_stream_reaches_its_source_and_is_never_caught() -> None:
    recorder = Recorder()
    waiting = asyncio.Event()
    seen: MutableSequence[str] = []

    async def parked() -> AsyncIterator[Node]:
        try:
            yield chat_notice("one", id="one")
            waiting.set()
            await asyncio.sleep(3_600)
            yield chat_notice("never", id="never")

        except asyncio.CancelledError:
            seen.append("cancelled")
            raise

        finally:
            seen.append("closed")

    async def consume() -> None:
        async with ctx.scope("test", observability=recorder.observability()):
            async for _ in chat_stream(parked()):
                pass

    task = asyncio.create_task(consume())
    await asyncio.wait_for(waiting.wait(), 5)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await asyncio.wait_for(task, 5)

    assert seen == ["cancelled", "closed"]
    assert recorder.events == []


def test_the_composer_writes_a_stop_button_which_sends_nothing() -> None:
    html = render(chat_composer(endpoint="/s", target="#log"))
    stop = html[html.index(f"data-{CHAT_STOP}") :]
    assert html[: html.index(f"data-{CHAT_STOP}")].endswith('<button type="button" ')
    assert stop.split("</button>")[0].endswith(f">{Texts().chat_composer_stop_label}")
    assert html.index('type="submit"') < html.index(f"data-{CHAT_STOP}")
    # only the streaming state the client script writes shows it, and hides Send
    sheet = STYLES.stylesheet()
    assert f":not([data-{CHAT_STREAM}])>[data-{CHAT_STOP}]{{display:none" in sheet.replace(" ", "")
    assert f"[data-{CHAT_STREAM}]>[type=submit]{{display:none" in sheet.replace(" ", "")
    own = render(chat_composer(endpoint="/s", target="#log", stop_label="Zatrzymaj"))
    assert ">Zatrzymaj</button>" in own
    with pytest.raises(MarkupError):
        chat_composer(endpoint="/s", target="#log", stop_label=" ")


@pytest.mark.parametrize(
    "item",
    [
        chat_message("x", author="A", status=ChatPending()),
        chat_step("x", status=ChatPending()),
        chat_step("x", ui.text("details"), status=ChatPending()),
    ],
)
def test_a_pending_item_writes_its_end_texts_hidden_after_its_pending_line(item: Node) -> None:
    html = render(item)
    line = html.index(f"data-{CHAT_PENDING_LINE}")
    stopped = html.index(f'<span hidden data-{CHAT_END}="{CHAT_STOPPED}"')
    interrupted = html.index(f'<span hidden data-{CHAT_END}="{CHAT_INTERRUPTED}"')
    assert line < stopped < interrupted
    assert f">{Texts().chat_stopped_text}</span>" in html[stopped:]
    assert f">{Texts().chat_interrupted_text}</span>" in html[interrupted:]
    # the tones of a status: stopped is a warning, interrupted an error
    warning, error = _STATUS_TONES["warning"], _STATUS_TONES["error"]
    assert warning is not None
    assert error is not None
    assert warning.name in html[stopped:interrupted]
    assert error.name in html[interrupted:]


@pytest.mark.asyncio
async def test_the_end_texts_are_the_texts_of_the_context_and_never_blank() -> None:
    async with ctx.scope(
        "test", Texts(chat_stopped_text="Przerwano", chat_interrupted_text="Utracono")
    ):
        html = render(chat_message("x", author="A", status=ChatPending()))

    assert ">Przerwano</span>" in html
    assert ">Utracono</span>" in html
    with pytest.raises(ValidationError):
        Texts(chat_stopped_text=" ")

    with pytest.raises(ValidationError):
        Texts(chat_interrupted_text="")

    with pytest.raises(ValidationError):
        Texts(chat_composer_stop_label=" ")

    settled = render(chat_message("x", author="A", status=ChatStatus(text="Sent")))
    assert CHAT_END not in settled
    assert CHAT_PENDING_LINE not in settled


def test_the_client_script_ends_the_pending_items_of_its_stream_and_stops_it() -> None:
    script = client_source()
    assert "htmx:sse:after:connection" in script
    assert '"htmx:abort"' in script
    assert "htmx:finally:request" in script
    for hook in ("CHAT_STREAM", "CHAT_STOP", "CHAT_END", "CHAT_PENDING_LINE", "CHAT_STOPPED"):
        assert hook in script
    # the words are the page's: the script writes none of its own
    chat = (CLIENT / "chat.js").read_text(encoding="utf-8")
    for word in (Texts().chat_stopped_text, Texts().chat_interrupted_text, "Stop"):
        assert f'"{word}"' not in chat
