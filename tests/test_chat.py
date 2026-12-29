import asyncio
import inspect
import re
from collections.abc import AsyncIterable, AsyncIterator, MutableSequence
from datetime import UTC, datetime, tzinfo
from pathlib import Path
from typing import Self

import pytest
from haiway import ObservabilityLevel, ValidationError, ctx
from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Route

import paive
from paive import (
    STREAM_END,
    DownloadSources,
    Endpoint,
    _moments,
    event_stream_response,
    view,
)
from paive._hooks import (
    CHAT_APPROVAL,
    CHAT_EARLIER,
    CHAT_EARLIER_FAILED,
    CHAT_END,
    CHAT_FILLED,
    CHAT_INTERRUPTED,
    CHAT_NEW,
    CHAT_NOT_RECEIVED,
    CHAT_NOT_SENT,
    CHAT_OWN,
    CHAT_PENDING_LINE,
    CHAT_RETRY,
    CHAT_STOP,
    CHAT_STOPPED,
    CHAT_STREAM,
    DOWNLOAD_FRAME,
    DROP_ZONE,
    DROP_ZONE_ADDED,
    DROP_ZONE_PART,
    DROP_ZONE_STATUS,
    TYPING_WAVE,
)
from paive.branding import PULSE
from paive.components import (
    CHAT_COMPOSER,
    CHAT_LOG,
    CHAT_PENDING,
    STYLES,
    Action,
    ChatApproval,
    ChatAttachment,
    ChatAttachments,
    ChatEmpty,
    ChatPending,
    ChatStatus,
    Target,
    ui,
)
from paive.components._base import PANEL_GROUND, TONE_MARKS
from paive.components._buttons import button_styles
from paive.components._chat import (
    _BUBBLE,  # pyright: ignore[reportPrivateUsage]
    _CARET_BLOCKS,  # pyright: ignore[reportPrivateUsage]
    _CARET_TEXT,  # pyright: ignore[reportPrivateUsage]
    _CLOSED,  # pyright: ignore[reportPrivateUsage]
    _COMPOSER,  # pyright: ignore[reportPrivateUsage]
    _COMPOSER_BOX,  # pyright: ignore[reportPrivateUsage]
    _COMPOSER_BUTTONS,  # pyright: ignore[reportPrivateUsage]
    _COMPOSER_ROW,  # pyright: ignore[reportPrivateUsage]
    _COMPOSER_TEXT,  # pyright: ignore[reportPrivateUsage]
    _EARLIER,  # pyright: ignore[reportPrivateUsage]
    _EMPTY,  # pyright: ignore[reportPrivateUsage]
    _GLINT,  # pyright: ignore[reportPrivateUsage]
    _HINT_AT_REST,  # pyright: ignore[reportPrivateUsage]
    _HINT_FILLED,  # pyright: ignore[reportPrivateUsage]
    _NEW,  # pyright: ignore[reportPrivateUsage]
    _SPARK,  # pyright: ignore[reportPrivateUsage]
    _SPARK_LATE,  # pyright: ignore[reportPrivateUsage]
    _STEP_APPROVAL,  # pyright: ignore[reportPrivateUsage]
    _STEP_HEAD,  # pyright: ignore[reportPrivateUsage]
    _STEP_PLAIN,  # pyright: ignore[reportPrivateUsage]
    _STEP_SUMMARY,  # pyright: ignore[reportPrivateUsage]
    _TONED,  # pyright: ignore[reportPrivateUsage]
    _TYPING,  # pyright: ignore[reportPrivateUsage]
    _TYPING_DOT,  # pyright: ignore[reportPrivateUsage]
    _WAITING,  # pyright: ignore[reportPrivateUsage]
    chat_closed,
    chat_composer,
    chat_earlier,
    chat_log,
    chat_message,
    chat_notice,
    chat_step,
    chat_stream,
    typing,
)
from paive.components._drop_zone import CHIP
from paive.components._icons import icon
from paive.components._layout import VISUALLY_HIDDEN
from paive.formatting import Formats
from paive.markup import MarkupError, Node, htmx, render
from paive.pages import ON_READY
from paive.texts import Texts
from tests._asgi import Serve, call
from tests._client import CLIENT, client_source
from tests._helpers import compact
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


# the time of an item of a day which is not today
_TIME = '<time datetime="2026-03-04T12:30:00+00:00">2026-03-04 12:30</time>'


def test_chat_message_shows_the_time_and_the_status() -> None:
    moment = datetime(2026, 3, 4, 12, 30, tzinfo=UTC)
    html = render(chat_message("Hi", author="Ann", at=moment, status=ChatStatus(text="Sent")))
    assert _TIME in html
    assert ">Sent</span>" in html
    # the status follows the message
    assert html.index("Hi") < html.index("Sent")


@pytest.mark.asyncio
async def test_an_item_of_today_shows_its_time_alone_and_an_older_one_its_date(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class Clock(datetime):
        @classmethod
        def now(cls, tz: tzinfo | None = None) -> Self:
            # half an hour into 5 March in Warsaw
            return cls(2026, 3, 4, 23, 30, tzinfo=UTC).astimezone(tz)

    monkeypatch.setattr(_moments, "datetime", Clock)
    early = datetime(2026, 3, 4, 8, 5, tzinfo=UTC)
    late = datetime(2026, 3, 4, 23, 5)
    after = datetime(2026, 3, 5, 0, 1, tzinfo=UTC)

    def written(at: datetime) -> str:
        shown = {
            re.findall(r"<time .*?</time>", item)[0]
            for item in (
                render(chat_message("Hi", author="Ann", at=at)),
                render(chat_step("Looked up", at=at)),
                render(chat_notice("Archived", at=at)),
            )
        }
        assert len(shown) == 1
        return shown.pop()

    # the day of UTC, the default
    assert written(early) == '<time datetime="2026-03-04T08:05:00+00:00">08:05</time>'
    assert written(late) == '<time datetime="2026-03-04T23:05:00+00:00">23:05</time>'
    assert written(after).endswith(">2026-03-05 00:01</time>")
    # the day, the clock and the order of the ``Formats`` of the application
    formats = Formats(time_zone="Europe/Warsaw", clock="12h", date_order="dmy", date_mark=".")
    async with ctx.scope("test", formats):
        assert written(early) == (
            '<time datetime="2026-03-04T08:05:00+00:00">04.03.2026 9:05 AM</time>'
        )
        assert written(late) == '<time datetime="2026-03-04T23:05:00+00:00">12:05 AM</time>'
        assert written(after).endswith(">1:01 AM</time>")


def test_a_message_with_a_status_and_no_content_has_no_bubble() -> None:
    for status in (ChatPending(), ChatStatus(text="Stopped")):
        for empty in (None, " ", ui.markdown("")):
            assert _BUBBLE.name not in render(chat_message(empty, author="Ann", status=status))

        # an element an application fills later is content
        assert _BUBBLE.name in render(
            chat_message(htmx.div(id="reply"), author="Ann", status=status)
        )


def test_a_pending_message_without_a_text_has_no_bubble() -> None:
    empty = render(chat_message("", author="Ann", status=ChatPending()))
    assert empty == render(chat_message(None, author="Ann", status=ChatPending()))
    # who writes, then the pending line, with nothing between them
    assert re.search(r"<strong>Ann</strong></div><span data-chat-pending-line", empty)
    begun = render(chat_message("Hel", author="Ann", status=ChatPending()))
    assert ">Hel</div>" in begun


def test_the_two_sides_differ_in_style_and_both_are_valid() -> None:
    incoming = render(chat_message("a", author="x"))
    outgoing = render(chat_message("a", author="x", side="outgoing"))
    assert incoming == render(chat_message("a", author="x", side="incoming"))
    assert incoming != outgoing
    # the client script tells the reader's own message from a reply by it
    assert f'data-{CHAT_OWN}=""' in outgoing
    assert CHAT_OWN not in incoming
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
    assert "max-width:min(520px,85%)" in sheet.replace(" ", "")


def test_the_composer_is_one_row_of_the_field_and_the_buttons_kept_at_its_bottom() -> None:
    row = _COMPOSER_ROW.css.replace(" ", "")
    assert "display:flex;align-items:flex-end;gap:0.5rem" in row
    composer = _COMPOSER.css.replace(" ", "")
    assert "max-width:45rem" in composer
    # an empty error takes no row, and an error which says something hides the hints after it
    assert "[role=alert]:empty{position:absolute}" in composer
    assert '>[role=alert]:not(:empty)~[id$="-hint"]{display:none}' in composer
    assert '>[role=alert]:not(:empty)~[id$="-keys"]{display:none}' in composer
    box = _COMPOSER_BOX.css.replace(" ", "")
    # 40 high at least, filled, with no visible edge, the bars of a field at its bottom
    assert "min-height:2.5rem" in box
    assert "background-color:var(--pv-surface-2)" in box
    assert "border:1pxsolidtransparent" in box
    assert "border-radius:var(--pv-radius)" in box
    assert ":has(textarea:focus-visible){outline:2pxsolidtransparent" in box
    assert "--bar-focus:100%" in box
    assert ':has(textarea[aria-invalid="true"]){--bar-error:100%}' in box
    # the text area has no box of its own and grows to eight lines of 20
    text = _COMPOSER_TEXT.css.replace(" ", "")
    assert "field-sizing:content" in text
    assert "max-height:10rem" in text
    assert "background:transparent" in text
    assert "resize:none" in text
    buttons = _COMPOSER_BUTTONS.css.replace(" ", "")
    assert "display:contents" in buttons
    assert ">button{flex:none;height:2.5rem;min-width:5.5rem}" in buttons


def test_send_is_secondary_and_takes_the_primary_look_while_the_composer_holds_a_message() -> None:
    html = render(chat_composer(endpoint="/s", target="#log"))
    send = html[html.index('<button type="submit"') :].split("</button>", 1)[0]
    for style in button_styles("secondary", "medium", False):
        assert style.name in send
    assert render(icon("send", size="small")) in send
    assert "disabled" not in send
    stop = html[html.index(f"data-{CHAT_STOP}") :].split("</button>", 1)[0]
    assert '<rect x="7" y="7" width="10" height="10"' in stop
    buttons = _COMPOSER_BUTTONS.css.replace(" ", "")
    filled = f":is([data-{CHAT_FILLED}]*)>[type=submit]"
    assert f"{filled}{{color:var(--pv-accent-text);background:var(--pv-accent)}}" in buttons
    assert f"{filled}:not([disabled]):hover{{background:var(--pv-accent-hover)}}" in buttons


def test_the_label_of_the_composer_names_its_area_and_is_not_shown() -> None:
    html = render(chat_composer(endpoint="/s", target="#log", label="Your message"))
    assert f'<label for="pv-message" class="{VISUALLY_HIDDEN.name}">Your message</label>' in html


@pytest.mark.asyncio
async def test_the_composer_tells_the_keys_in_place_of_its_hint_while_it_holds_a_message() -> None:
    html = render(chat_composer(endpoint="/s", target="#log", hint="Text or images"))
    hint = html.split('id="pv-message-hint"', 1)[1].split("</span>", 1)[0]
    keys = html.split('id="pv-message-keys"', 1)[1].split("</span>", 1)[0]
    assert hint.endswith(">Text or images")
    assert keys.endswith(">Enter sends, Shift+Enter adds a line")
    assert _HINT_AT_REST.name in hint
    assert _HINT_FILLED.name in keys
    assert f":is([data-{CHAT_FILLED}] *){{display:none}}" in _HINT_AT_REST.css
    assert f":not([data-{CHAT_FILLED}] *){{display:none}}" in _HINT_FILLED.css
    # described by both, and the error; the error stands before them, which it hides
    assert 'aria-describedby="pv-message-hint pv-message-keys pv-message-error"' in html
    assert html.index('id="pv-message-error"') < html.index('id="pv-message-hint"')
    # an error replaces the hint, never the keys, which its style hides
    refused = render(chat_composer(endpoint="/s", target="#log", hint="Text", error="Too long"))
    assert "pv-message-hint" not in refused
    assert 'aria-describedby="pv-message-keys pv-message-error"' in refused
    async with ctx.scope("test", Texts(chat_composer_keys_text="Enter wysyła")):
        assert ">Enter wysyła</span>" in render(chat_composer(endpoint="/s", target="#log"))


@pytest.mark.asyncio
async def test_the_composer_carries_what_it_says_of_a_send_which_got_no_answer_or_lost_it() -> None:
    html = render(chat_composer(endpoint="/s", target="#log"))
    assert f'data-{CHAT_NOT_SENT}="Not sent. Check the connection and try again."' in html
    lost = "The answer was not received. Check whether the message was sent."
    assert f'data-{CHAT_NOT_RECEIVED}="{lost}"' in html
    texts = Texts(
        chat_composer_not_sent_text='Nie wysłano "<b>"',
        chat_composer_not_received_text='Bez odpowiedzi "<b>"',
    )
    async with ctx.scope("test", texts):
        html = render(chat_composer(endpoint="/s", target="#log"))
    assert f'data-{CHAT_NOT_SENT}="Nie wysłano &quot;&lt;b&gt;&quot;"' in html
    assert f'data-{CHAT_NOT_RECEIVED}="Bez odpowiedzi &quot;&lt;b&gt;&quot;"' in html


def test_the_composer_buttons_grow_with_their_label() -> None:
    css = _COMPOSER_BUTTONS.css.replace(" ", "")
    assert "min-width:5.5rem" in css
    assert ";width:" not in css


def test_a_step_rail_is_straight_and_its_titles_line_up() -> None:
    # the rounded corners belong to the fill and the ring of the summary, never to a row which
    # carries the rail
    assert "border-radius" not in _STEP_HEAD.css
    assert "border-radius:var(--pv-radius)" in _STEP_SUMMARY.css
    # a row of a chevron stands 2px + 0.5rem + 1rem + 0.5rem from the rail
    assert "padding-inline-start:calc(2rem + 2px)" in _STEP_PLAIN.css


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
    assert "Wyślij</button>" in html
    assert "Enter wysyła, Shift+Enter nowa linia" in html
    assert 'aria-describedby="pv-text-hint pv-text-keys pv-text-error"' in html


def test_chat_composer_without_a_hint_says_only_the_keys_and_escapes() -> None:
    plain = render(chat_composer(endpoint="s", target="#c"))
    assert plain.count("Enter sends") == 1
    assert "pv-message-hint" not in plain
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
    assert "<span>Writing…</span>" in html
    assert "<span>Pisze…</span>" in render(typing("Pisze…"))
    assert "<script>" not in render(typing(HOSTILE))


def test_typing_pulses_and_keeps_pulsing_for_reduced_motion() -> None:
    sheet = STYLES.stylesheet()
    assert f"animation:{TYPING_WAVE} 1.2s" in sheet.replace(" 1.2s ease-in-out infinite", " 1.2s")
    # reduced motion slows the dots and softens them, never stops them: dots which stood still
    # would look stuck
    css = _TYPING_DOT.css.replace(" ", "")
    assert "prefers-reduced-motion:reduce){" in css
    assert "animation-duration:2.4s" in css
    assert "--typing-low:0.6" in css
    assert "animation:none" not in css
    assert "animation-delay:0.16s" in css
    assert "animation-delay:0.32s" in css
    assert "background:var(--pv-border-strong)" in css


def test_the_bubble_keeps_its_shape_in_forced_colors_and_the_own_fill() -> None:
    css = _BUBBLE.css.replace(" ", "")
    assert "border:1pxsolidtransparent" in css
    sheet = STYLES.stylesheet().replace(" ", "")
    assert "background:var(--pv-message-own)" in sheet
    assert "border-start-start-radius:var(--pv-radius-sm)" in sheet
    assert "border-start-end-radius:var(--pv-radius-sm)" in sheet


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


def test_the_typing_wave_fades_its_dots_from_30_percent_and_leaves_the_shared_pulse_alone() -> None:
    base = (Path(paive.__file__).parent / "base.css").read_text()
    wave = base.split(f"@keyframes {TYPING_WAVE} ")[1].split("\n}\n")[0].replace(" ", "")
    assert "opacity:var(--typing-low,0.3);" in wave
    assert "opacity:1;" in wave
    # the pulse of a skeleton keeps its own low point
    pulse = base.split(f"@keyframes {PULSE} ")[1].split("\n}\n")[0].replace(" ", "")
    assert "opacity:0.35;" in pulse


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
    html = render(chat_composer(endpoint="send", target="#chat", hint="Text only"))
    assert 'aria-describedby="pv-message-hint pv-message-keys pv-message-error"' in html
    assert '<span id="pv-message-error"' in html
    assert 'role="alert"' in html
    assert "></span>" in html.split('id="pv-message-error"', 1)[1][:80]
    assert "aria-invalid" not in html
    assert 'aria-describedby="pv-message-keys pv-message-error"' in render(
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
    # the dots, and the icons of the two end texts written hidden
    assert html.count('aria-hidden="true"') == 3
    assert f"<span>{Texts().typing_text}</span></span>" in html
    assert 'role="' not in html
    own = render(chat_message("Draft", author="Ann", status=ChatPending(text="Drafting")))
    assert "<span>Drafting</span>" in own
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
    assert _TIME in html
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
    error = _TONED["error"]
    assert error is not None
    assert error.name in failed
    assert error.name not in plain
    assert "font-weight:500" in error.css.replace(" ", "")


def test_the_statuses_and_notices_of_a_tone_are_500_not_the_shared_600() -> None:
    for tone in ("success", "warning", "error"):
        toned, shared = _TONED[tone], TONE_MARKS[tone]
        assert toned is not None
        assert shared is not None
        for html in (
            render(chat_message("a", author="x", status=ChatStatus(text="Said", tone=tone))),
            render(chat_step("a", status=ChatStatus(text="Said", tone=tone))),
            render(chat_notice("Said", tone=tone)),
        ):
            assert toned.name in html
            assert shared.name not in html

        # the colour of the shared look, a step lighter
        assert toned.css.split("{", 1)[1].replace("500", "600") == shared.css.split("{", 1)[1]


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
    assert _TIME in html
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
    # the messages of the event stream of ``chat_stream`` over ``source``: all of its body after
    # the comment every stream starts with
    observability = None if recorder is None else recorder.observability()
    async with ctx.scope("test", observability=observability):
        response = event_stream_response(chat_stream(source))
        opened, *chunks = [_stream_text(chunk) async for chunk in response.body_iterator]

    assert opened == _OPEN
    return "".join(chunks)


_OPEN = ":\n\n"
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
    assert body.decode() == _OPEN + _frame(first) + _frame(step) + _frame(morphed) + _END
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
    warning, error = _TONED["warning"], _TONED["error"]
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


# -- attachments: the files of a composer and the chips of a message


def test_a_composer_with_attachments_is_a_multipart_drop_zone_with_an_attach_button() -> None:
    html = render(
        ui.chat_composer(
            endpoint="/send",
            target="#log",
            attachments=ChatAttachments(
                name="files", accept=(".txt", "image/*"), max_size=1000, max_files=2
            ),
        )
    )
    assert 'enctype="multipart/form-data"' in html
    assert 'hx-encoding="multipart/form-data"' in html
    # the composer inside the form is the zone, so files are dropped anywhere on it
    assert html.index(f"data-{DROP_ZONE}=") < html.index("<textarea")
    assert f'data-{DROP_ZONE}-accept=".txt,image/*"' in html
    assert f'data-{DROP_ZONE}-max-size="1000"' in html
    assert f'data-{DROP_ZONE}-max-files="2"' in html
    assert f'data-{DROP_ZONE}-too-large="{{name}} is larger than {{limit}}."' in html
    # the input is named by the attach button it is in, and described by its own error
    assert (
        '<input id="pv-message-attachments" name="files" type="file" accept=".txt,image/*" '
        'multiple aria-describedby="pv-message-attachments-error"'
    ) in html
    assert '<span id="pv-message-attachments-error" role="alert"' in html
    assert 'id="pv-message-attachments-files"' in html
    assert 'aria-label="Remove {name}"' in html
    assert '<label title="Attach files"' in html
    assert ">Attach files</span><input" in html
    # the chips come before the actions: the focus goes from the area to them, then to the buttons
    assert html.index("-files") < html.index("Attach files") < html.index(">Send<")
    # the error of the area keeps its own element
    assert 'id="pv-message-error"' in html


@pytest.mark.asyncio
async def test_a_composer_tells_of_the_files_added_in_a_status_which_a_drop_zone_has_not() -> None:
    html = render(ui.chat_composer(endpoint="/s", target="#l", attachments=ChatAttachments()))
    # empty from the start, as a live region added later is not announced reliably
    assert f'<span role="status" data-{DROP_ZONE_PART}="{DROP_ZONE_STATUS}" class=' in html
    assert f'data-{DROP_ZONE_ADDED}="{{names}} attached"' in html
    async with ctx.scope("test", Texts(chat_composer_attached_text="Załączono: {names}")):
        worded = render(ui.chat_composer(endpoint="/s", target="#l", attachments=ChatAttachments()))

    assert f'data-{DROP_ZONE_ADDED}="Załączono: {{names}}"' in worded
    zone = render(ui.drop_zone("Files", name="files"))
    assert 'role="status"' not in zone
    assert f"data-{DROP_ZONE_ADDED}" not in zone


def test_a_composer_without_attachments_takes_no_files() -> None:
    html = render(ui.chat_composer(endpoint="/send", target="#log"))
    assert "multipart" not in html
    assert f"data-{DROP_ZONE}" not in html
    assert 'type="file"' not in html


def test_the_attachments_of_a_composer_follow_its_id_and_take_one_file_or_any() -> None:
    single = render(
        ui.chat_composer(
            endpoint="/s", target="#l", id="second", attachments=ChatAttachments(max_files=1)
        )
    )
    assert 'id="second-attachments"' in single
    assert " multiple" not in single
    unlimited = render(ui.chat_composer(endpoint="/s", target="#l", attachments=ChatAttachments()))
    assert " multiple" in unlimited
    assert f"data-{DROP_ZONE}-max-files" not in unlimited
    assert f"data-{DROP_ZONE}-accept" not in unlimited


@pytest.mark.asyncio
async def test_the_attach_button_is_worded_by_the_call_or_the_texts_and_escaped() -> None:
    given = render(
        ui.chat_composer(
            endpoint="/s", target="#l", attachments=ChatAttachments(attach_label=HOSTILE)
        )
    )
    assert HOSTILE not in given
    assert "&lt;script&gt;" in given
    async with ctx.scope("test", Texts(chat_composer_attach_label="Załącz")):
        html = render(ui.chat_composer(endpoint="/s", target="#l", attachments=ChatAttachments()))

    assert '<label title="Załącz"' in html


def test_the_limits_of_attachments_are_checked_as_those_of_a_drop_zone() -> None:
    for given in (
        {"accept": ".pdf"},
        {"accept": (HOSTILE,)},
        {"accept": ("pdf",)},
        {"max_size": 0},
        {"max_size": -1},
        {"max_size": True},
        {"max_size": 1.5},
        {"max_files": 0},
        {"max_files": True},
        {"attach_label": " "},
        {"name": ""},
        {"name": "two words"},
        {"name": 'a"b'},
    ):
        with pytest.raises(ValidationError):
            ChatAttachments(**given)  # pyright: ignore[reportArgumentType]

        drop_zone = {
            key: value for key, value in given.items() if key in {"accept", "max_size", "max_files"}
        }
        if drop_zone:
            with pytest.raises(MarkupError):
                ui.drop_zone("F", name="f", **drop_zone)  # pyright: ignore[reportArgumentType]


def test_a_message_shows_its_attachments_as_escaped_chips_under_the_bubble() -> None:
    html = render(
        chat_message(
            "see",
            author="A",
            attachments=[ChatAttachment(name=HOSTILE, size=7), ChatAttachment(name="b.txt")],
        )
    )
    assert HOSTILE not in html
    assert html.count("&lt;script&gt;") == 2  # the name and its tooltip
    assert html.index(_BUBBLE.name) < html.index("<ul")
    assert html.count("<li ") == 2
    # each chip begins with the icon of a file
    chip = f'<li class="{CHIP.name}">{render(icon("file", size="small"))}'
    assert html.count(chip) == 2
    assert ">7 byte</span>" in html
    # without a size there is none, without an endpoint nothing to save
    assert "<a " not in html
    assert "<ul" not in render(chat_message("see", author="A"))


def test_a_chip_ends_as_far_from_its_text_as_it_starts_unless_a_button_ends_it() -> None:
    css = CHIP.css
    name = CHIP.name
    assert "height:2rem;padding:0 calc(0.625rem - 1px);" in css
    for button in ("a", "button"):
        assert f".{name}:has(> {button}){{padding-inline-end:calc(0.25rem - 1px)}}" in css


def test_a_message_of_attachments_alone_has_no_bubble() -> None:
    chip = ChatAttachment(name="a.txt")
    for empty in (None, "", "  ", htmx.fragment(), ui.markdown("")):
        assert _BUBBLE.name not in render(chat_message(empty, author="A", attachments=[chip]))

    # without attachments and a status a message always has its bubble, as before
    assert _BUBBLE.name in render(chat_message(None, author="A"))


@pytest.mark.parametrize(
    ("size", "text"),
    [
        (0, "0 byte"),
        (999, "999 byte"),
        (1000, "1 kB"),
        (1049, "1 kB"),
        (1050, "1.1 kB"),
        (1150, "1.2 kB"),
        (1450, "1.5 kB"),
        (999_949, "999.9 kB"),
        (999_950, "1 MB"),
        (999_999, "1 MB"),
        (1_000_000, "1 MB"),
        (1_234_567, "1.2 MB"),
        (2_250_000, "2.3 MB"),
        (12_345_678_901, "12 345.7 MB"),
    ],
)
def test_the_size_of_an_attachment_is_written_by_the_one_rule_of_a_size(
    size: int, text: str
) -> None:
    # the steps, the rounding (half up) and the words and marks of ``Texts`` and ``Formats``, which
    # the client takes from the zone for the chips of the files held (e2e/chat_attachments.spec.mjs)
    html = render(chat_message("x", author="A", attachments=[ChatAttachment(name="f", size=size)]))
    assert f">{text}</span>" in html


@pytest.mark.asyncio
async def test_the_size_takes_the_formats_and_the_words_of_the_context() -> None:
    texts = Texts(
        file_size_bytes_text="{size} B",
        file_size_kilobytes_text="kB: {size}",
        file_size_megabytes_text="{size} megabajtów",
    )
    chips = [ChatAttachment(name="f", size=size) for size in (5, 1_550, 1_234_567_890)]
    async with ctx.scope("test", texts, Formats(decimal_mark=",", group_mark=".")):
        html = render(chat_message("x", author="A", attachments=chips))

    assert ">5 B</span>" in html
    assert ">kB: 1,6</span>" in html
    assert ">1.234,6 megabajtów</span>" in html


def test_the_words_of_attachments_take_their_placeholders_only() -> None:
    for field, template in (
        ("chat_attachment_download_label", "Download"),
        ("chat_attachment_download_label", "{size}"),
        ("file_size_bytes_text", "bytes"),
        ("file_size_kilobytes_text", "{name} kB"),
        ("file_size_megabytes_text", "{size!r} MB"),
        ("chat_composer_attach_label", " "),
        ("chat_composer_attached_text", " "),
        ("chat_composer_attached_text", "{name} attached"),
        ("chat_composer_attached_text", "{{names}} attached"),
    ):
        with pytest.raises(ValidationError, match=field):
            Texts(**{field: template})


def test_an_attachment_has_a_name_and_a_size_of_whole_bytes() -> None:
    for given in (
        {"name": ""},
        {"name": "  "},
        {"name": "a", "size": -1},
        {"name": "a", "size": True},
        {"name": "a", "size": 1.5},
    ):
        with pytest.raises(ValidationError):
            ChatAttachment(**given)  # pyright: ignore[reportArgumentType]


@pytest.mark.asyncio
async def test_an_attachment_is_saved_by_the_one_rule_of_a_download() -> None:
    def chip(endpoint: str) -> str:
        return render(
            chat_message(
                "x", author="A", attachments=[ChatAttachment(name="a<b>.txt", endpoint=endpoint)]
            )
        )

    own = chip("/files/a.txt")
    assert '<a href="/files/a.txt" download aria-label="Download a&lt;b&gt;.txt"' in own
    assert f"data-{DOWNLOAD_FRAME}" not in own
    for refused in ("javascript:alert(1)", "https://elsewhere.example/a.txt", "//evil.example/a"):
        with pytest.raises(MarkupError):
            chip(refused)

    async with ctx.scope("test", DownloadSources(origins=("https://files.example",))):
        foreign = chip("https://files.example/a.txt")

    # a file of another origin is saved through a frame, as a download button's is
    assert '<a href="https://files.example/a.txt" download' in foreign
    assert f"data-{DOWNLOAD_FRAME}" in foreign


@pytest.mark.asyncio
async def test_an_attachment_saved_from_a_handler_is_resolved_to_its_route(serve: Serve) -> None:
    async def report(request: Request) -> Response:
        return Response("x")

    async def page(request: Request) -> Response:
        html = render(
            chat_message(
                "x",
                author="A",
                attachments=[
                    ChatAttachment(name="r.csv", endpoint=Endpoint(report, query={"rows": 3}))
                ],
            )
        )
        return Response(html)

    _, _, body = await call(await serve([Route("/", page), Route("/report", report)]), "GET", "/")
    assert 'href="/report?rows=3"' in body.decode()


@pytest.mark.asyncio
async def test_the_attach_and_download_words_are_the_texts_of_the_context() -> None:
    texts = Texts(chat_attachment_download_label="Pobierz {name}")
    async with ctx.scope("test", texts):
        html = render(
            chat_message("x", author="A", attachments=[ChatAttachment(name="a", endpoint="/a")])
        )

    assert 'aria-label="Pobierz a"' in html
    assert 'title="Pobierz a"' in html


def test_the_chat_script_reaches_the_files_of_a_composer_through_the_drop_zone_script() -> None:
    chat = (CLIENT / "chat.js").read_text(encoding="utf-8")
    zone = (CLIENT / "drop_zone.js").read_text(encoding="utf-8")
    for exported in ("heldFiles", "holdFiles", "addFiles"):
        assert f"export const {exported} =" in zone
        assert exported in chat

    assert "pvComposerFiles" in chat
    assert '"paste"' in chat
    assert "clipboardData" in chat
    assert "DROP_ZONE" in chat
    assert "htmx:before:request" in client_source()


# -- the design of revision 3: icons of the tones, Retry, approval, the caret, code in a bubble

_ACTION = Action(endpoint="/retry", method="post")
_APPROVE = Action(endpoint="/approve", method="post")
_REJECT = Action(endpoint="/reject", method="post")


def _approval(**given: str) -> ChatApproval:
    return ChatApproval(prompt="Refund 8.50?", approve=_APPROVE, reject=_REJECT, **given)


def test_a_status_of_a_tone_has_the_icon_of_its_tone_before_its_text() -> None:
    for tone in ("success", "warning", "error"):
        html = render(chat_message("a", author="x", status=ChatStatus(text="Said", tone=tone)))
        drawn = render(icon(tone, size="small"))
        assert drawn in html
        assert html.index(drawn) < html.index("Said")
        step = render(chat_step("a", status=ChatStatus(text="Said", tone=tone)))
        assert drawn in step

    plain = render(chat_message("a", author="x", status=ChatStatus(text="Sent")))
    assert "<svg" not in plain


def test_the_end_texts_of_a_pending_item_carry_the_icons_of_their_tones() -> None:
    html = render(chat_step("a", status=ChatPending()))
    stopped = html[html.index(f'data-{CHAT_END}="{CHAT_STOPPED}"') :]
    interrupted = html[html.index(f'data-{CHAT_END}="{CHAT_INTERRUPTED}"') :]
    assert stopped.index(render(icon("warning", size="small"))) < stopped.index("Stopped")
    assert interrupted.index(render(icon("error", size="small"))) < interrupted.index("Interrupted")


def test_the_default_pending_words_are_writing_and_working() -> None:
    assert Texts().typing_text == "Writing…"
    assert Texts().chat_step_pending_text == "Working…"


def test_retry_is_a_small_ghost_button_named_with_the_message_after_its_status() -> None:
    failed = ChatStatus(text="Failed · not sent", tone="error")
    html = render(chat_message("Approve it", author="A", status=failed, id="m", retry=_ACTION))
    assert (
        f'<button type="button" aria-label="Retry Approve it" data-{CHAT_RETRY}="m" '
        'hx-post="/retry"'
    ) in html
    assert 'hx-sync="this:drop"' in html
    assert render(icon("rotate-ccw", size="small")) + "Retry</button>" in html
    assert html.index("Failed · not sent") < html.index("Retry Approve it")
    for style in button_styles("ghost", "small", False):
        assert style.name in html[html.index("Retry Approve it") :]

    assert "Retry" not in render(chat_message("Approve it", author="A", id="m"))
    assert " id=" not in render(chat_message("Approve it", author="A", id="m")).split(">", 1)[1]


def _retry_name(content: Node, /) -> str:
    html = render(chat_message(content, author="A", id="m", retry=_ACTION))
    return html.split('aria-label="', 1)[1].split('"', 1)[0]


def test_retry_is_named_by_the_start_of_its_message_so_two_are_told_apart() -> None:
    long = "Is a refund possible for order 1042 and for the order after it?"
    assert _retry_name(long) == "Retry Is a refund possible for order 1042 and…"
    other = long.replace("1042", "1043")
    assert _retry_name(other) == "Retry Is a refund possible for order 1043 and…"
    assert _retry_name("Is a refund possible for order 1042?") == (
        "Retry Is a refund possible for order 1042?"
    )
    # a word longer than the start is cut inside it; the white-space is the words' alone
    assert _retry_name("x" * 60) == f"Retry {'x' * 40}…"
    assert _retry_name("  two\n\nlines ") == "Retry two lines"
    # the words of markdown are read, escaped; what is hidden is not
    assert _retry_name(ui.markdown("**Bold** start\n\n- item <x>")) == (
        "Retry Bold start item &lt;x&gt;"
    )
    hidden = htmx.span(htmx.span("not", hidden=True), icon("check", size="small"), "shown")
    assert _retry_name(hidden) == "Retry shown"
    assert _retry_name(htmx.fragment("a ", 7, [" b"])) == "Retry a 7 b"
    # a message which shows no word is named by the text of the button alone
    html = render(chat_message(htmx.span(hidden=True), author="A", id="m", retry=_ACTION))
    assert "aria-label" not in html


def test_retry_of_a_message_of_files_alone_is_named_with_their_names() -> None:
    html = render(
        chat_message(
            None,
            author="A",
            attachments=[ChatAttachment(name="a.txt"), ChatAttachment(name="b c.txt")],
            id="m",
            retry=_ACTION,
        )
    )
    assert 'aria-label="Retry a.txt b c.txt"' in html


def test_retry_needs_an_id_or_the_root_of_a_view() -> None:
    with pytest.raises(MarkupError, match="needs an id"):
        chat_message("x", author="A", retry=_ACTION)

    html = render(_retried())
    identifier = _retried.target().id
    assert f'aria-label="Retry x" data-{CHAT_RETRY}="{identifier}"' in html
    with pytest.raises(MarkupError, match="needs an id"):
        _nested_retried()


def test_a_pending_message_cannot_be_retried() -> None:
    with pytest.raises(MarkupError, match="pending chat message cannot have retry"):
        chat_message("x", author="A", id="m", status=ChatPending(), retry=_ACTION)

    for status in (None, ChatStatus(text="Failed", tone="error")):
        html = render(chat_message("x", author="A", id="m", status=status, retry=_ACTION))
        assert "Retry" in html


@view()
def _retried() -> Node:
    return chat_message("x", author="A", retry=_ACTION)


@view()
def _nested_retried() -> Node:
    return ui.vstack(chat_message("x", author="A", retry=_ACTION))


@pytest.mark.asyncio
async def test_the_retry_label_is_the_text_of_the_context() -> None:
    async with ctx.scope("test", Texts(chat_message_retry_label="Again")):
        html = render(chat_message("x", author="A", id="m", retry=_ACTION))

    assert "Again</button>" in html
    assert "Retry" not in html


def test_an_approval_has_a_prompt_and_names_which_are_not_blank() -> None:
    for blank in ({"prompt": " "}, {"approve_label": ""}, {"reject_label": " "}, {"text": ""}):
        with pytest.raises(ValidationError):
            ChatApproval(
                **{"prompt": "p", "approve": _APPROVE, "reject": _REJECT, **blank}  # pyright: ignore[reportArgumentType]
            )


def test_a_step_waiting_for_approval_is_open_with_its_question_and_the_main_action_last() -> None:
    html = render(chat_step("Approve the refund", description="8.50", status=_approval(), id="s"))
    assert html.startswith(f'<details id="s" open data-{CHAT_APPROVAL}=""')
    assert _STEP_APPROVAL.name in html
    assert "aria-busy" not in html
    summary = html[: html.index("</summary>")]
    clock = render(icon("clock", size="small"))
    assert summary.index(clock) < summary.index("Waiting for you")
    body = html[html.index("</summary>") :]
    assert body.index("<p>Refund 8.50?</p>") < body.index("Reject") < body.index("Approve")
    reject = body[body.index('hx-post="/reject"') :]
    approve = body[body.index('hx-post="/approve"') :]
    assert all(style.name in reject for style in button_styles("secondary", "small", False))
    assert all(style.name in approve for style in button_styles("primary", "small", False))
    assert _WAITING.name in summary
    # the two buttons share one sync on the step: one decision is sent at a time
    sync = f'hx-sync="closest [data-{CHAT_APPROVAL}]:drop"'
    assert body.count(sync) == 2
    assert "this:drop" not in body


def test_an_approval_is_worded_by_its_fields_or_the_texts() -> None:
    html = render(
        chat_step(
            "x",
            status=_approval(approve_label="Yes", reject_label="No", text="Your turn"),
            id="s",
        )
    )
    assert ">Yes</button>" in html
    assert ">No</button>" in html
    assert "Your turn" in html
    assert "Waiting for you" not in html


@pytest.mark.asyncio
async def test_the_approval_words_are_the_texts_of_the_context() -> None:
    texts = Texts(
        chat_step_approve_label="Zatwierdź",
        chat_step_reject_label="Odrzuć",
        chat_step_waiting_text="Czeka",
    )
    async with ctx.scope("test", texts):
        html = render(chat_step("x", status=_approval(), id="s"))

    assert ">Zatwierdź</button>" in html
    assert ">Odrzuć</button>" in html
    assert "Czeka" in html


def test_an_approval_comes_before_the_details_and_needs_an_id() -> None:
    html = render(chat_step("x", ui.text("the query"), status=_approval(), id="s"))
    assert html.index("Refund 8.50?") < html.index("the query")
    with pytest.raises(MarkupError, match="needs an id"):
        chat_step("x", status=_approval())

    identifier = _waiting.target().id
    assert render(_waiting()).startswith(f'<details id="{identifier}" open')


@view()
def _waiting() -> Node:
    return chat_step("x", status=_approval())


def test_a_decided_step_is_no_approval_any_more() -> None:
    html = render(chat_step("x", status=ChatStatus(text="Approved", tone="success"), id="s"))
    assert CHAT_APPROVAL not in html
    assert " open" not in html


def test_a_pending_message_with_content_ends_in_a_caret() -> None:
    text = render(chat_message("Draft", author="A", status=ChatPending()))
    markdown = render(chat_message(ui.markdown("- one"), author="A", status=ChatPending()))
    assert _CARET_TEXT.name in text
    assert _CARET_BLOCKS.name not in text
    assert _CARET_BLOCKS.name in markdown
    for settled in (
        render(chat_message("Draft", author="A")),
        render(chat_message("Draft", author="A", status=ChatStatus(text="Sent"))),
        render(chat_message("", author="A", status=ChatPending())),
    ):
        assert _CARET_TEXT.name not in settled
        assert _CARET_BLOCKS.name not in settled


def test_the_caret_is_a_border_drawn_only_while_its_message_is_pending() -> None:
    for style in (_CARET_TEXT, _CARET_BLOCKS):
        css = style.css.replace(" ", "")
        assert "border-inline-start:2pxsolidvar(--pv-text)" in css
        # every rule waits for the mark which the end of the stream takes away
        selectors = [part.split("{")[0] for part in css.split("}") if "{" in part]
        assert selectors
        assert all(f":is([data-{CHAT_PENDING}]>*)" in selector for selector in selectors)
        assert all(selector.endswith("::after") for selector in selectors)

    blocks = _CARET_BLOCKS.css.replace(" ", "")
    assert ">:last-child>:last-child>:is(p,li,h1,h2,h3,h4,h5,h6,pre):last-child::after" in blocks
    assert _CARET_BLOCKS.name in STYLES.stylesheet()


def test_code_in_a_bubble_stands_on_the_surface_and_wraps() -> None:
    css = _BUBBLE.css.replace(" ", "")
    assert ":not(pre)>code{" in css
    # the ground of a tree of JSON, which is no ``pre``
    assert f"{PANEL_GROUND}:var(--pv-surface)" in css
    pre = css[css.index("pre{") :].split("}")[0]
    assert "white-space:pre-wrap" in pre
    assert "background:var(--pv-surface)" in pre
    assert "border-radius:var(--pv-radius-md)" in pre
    assert "font-size:0.75rem" in pre


def test_a_notice_of_a_tone_has_its_icon_and_its_time_after_a_hidden_dot() -> None:
    moment = datetime(2026, 3, 4, 12, 30, tzinfo=UTC)
    html = render(chat_notice("Shortened", tone="warning", at=moment))
    drawn = render(icon("warning", size="small"))
    assert html.index(drawn) < html.index("Shortened")
    assert '<span aria-hidden="true">·</span>' + _TIME in html
    plain = render(chat_notice("Archived", at=moment))
    assert "<svg" not in plain
    assert "·" not in render(chat_notice("Archived"))


def test_the_client_script_keeps_an_approval_open_and_gives_the_focus_back_after_it() -> None:
    source = client_source()
    assert "focusDecided" in source
    assert CHAT_APPROVAL in source


def test_an_empty_log_shows_its_spark_title_and_description_only_while_it_has_no_item() -> None:
    html = render(
        chat_log(
            label="L", id="log", empty=ChatEmpty(title="Ask <support>", description="Orders & more")
        )
    )
    empty = html.split(f'class="{_EMPTY.name}"', 1)[1]
    assert "Ask &lt;support&gt;</p>" in empty
    assert "Orders &amp; more</p>" in empty
    # the spark is decoration, before the words; the state stands after the button of new messages
    assert f'<span aria-hidden="true" class="{_GLINT.name}">' in empty
    assert html.index(f"data-{CHAT_NEW}") < html.index(_EMPTY.name)
    assert ":not(:last-child){display:none}" in _EMPTY.css
    # a message after it hides it
    assert html.index(_EMPTY.name) < render(
        chat_log(chat_message("Hi", author="A"), label="L", id="log", empty=ChatEmpty(title="T"))
    ).index("<article")
    assert "<p " not in render(chat_log(label="L", id="log"))
    assert html.count("<p ") == 2
    assert render(chat_log(label="L", id="log", empty=ChatEmpty(title="T"))).count("<p ") == 1


def test_the_glint_runs_for_a_time_of_the_motion_tokens_so_never_under_reduced_motion() -> None:
    assert "animation:pv-glint-star calc(var(--pv-duration-slow) * 2.8) ease-out" in _GLINT.css
    assert "animation:pv-glint-spark calc(var(--pv-duration-slow) * 2.8) ease-out" in _SPARK.css
    assert "opacity:0" in _SPARK.css
    assert "animation-delay:var(--pv-duration-slow)" in _SPARK_LATE.css
    for frames in ("@keyframes pv-glint-star ", "@keyframes pv-glint-spark "):
        assert frames in (Path(paive.__file__).parent / "base.css").read_text()


def test_an_empty_chat_needs_a_title_and_a_description_which_is_not_blank() -> None:
    with pytest.raises(ValidationError):
        ChatEmpty(title=" ")
    with pytest.raises(ValidationError):
        ChatEmpty(title="T", description="")


@pytest.mark.asyncio
async def test_a_log_holds_the_hidden_button_of_new_messages_with_its_text_template() -> None:
    html = render(chat_log(label="L", id="log"))
    button = html.split("<button", 1)[1].split("</button>", 1)[0]
    assert ' type="button" hidden aria-live="off" ' in button
    assert f'data-{CHAT_NEW}="New messages: {{count}}"' in button
    assert render(icon("arrow-down", size="small")) + "<span></span>" in button
    assert f'class="{_NEW.name}"' in button
    css = _NEW.css.replace(" ", "")
    assert "position:sticky;bottom:0" in css
    assert "background-color:var(--pv-surface);border:1pxsolidvar(--pv-border)" in css
    assert "box-shadow:" not in css
    async with ctx.scope("test", Texts(chat_log_new_text="Nowe: {count}")):
        assert f'data-{CHAT_NEW}="Nowe: {{count}}"' in render(chat_log(label="L", id="log"))
    with pytest.raises(ValidationError):
        Texts(chat_log_new_text="New messages")


def test_chat_earlier_loads_in_view_in_place_of_itself_and_again_after_a_failure() -> None:
    html = render(chat_earlier(endpoint="/earlier?before=5"))
    assert html.startswith(f'<div data-{CHAT_EARLIER}="" hx-get="/earlier?before=5"')
    # not "once": an item left in place by a load which failed asks again when it is seen again,
    # and never while its request runs
    assert 'hx-trigger="intersect" hx-sync="this:drop" hx-swap="outerHTML"' in html
    assert "<span>Loading earlier messages</span>" in html
    assert html.count(_TYPING_DOT.name) == 3
    # the words of a failed load follow, shown in place of the load by the value the script writes
    assert html.endswith(
        f'<span class="{_TYPING.name}">'
        "Couldn&#x27;t load earlier messages. Scroll up to retry.</span></div>"
    )
    sheet = compact(STYLES)
    failed = f"[data-{CHAT_EARLIER}={CHAT_EARLIER_FAILED}]"
    assert f".{_EARLIER.name}{failed} > :first-child{{display:none}}" in sheet
    assert f".{_EARLIER.name}:not({failed}) > :last-child{{display:none}}" in sheet
    assert "<span>Older &lt;b&gt;</span>" in render(
        chat_earlier(endpoint="/e", loading="Older <b>")
    )
    with pytest.raises(MarkupError):
        chat_earlier(endpoint="/e", loading=" ")


def test_chat_closed_is_a_bar_of_a_lock_and_the_reason() -> None:
    html = render(chat_closed("Closed <now>", id="closed"))
    assert html == (
        f'<p id="closed" class="{_CLOSED.name}">'
        f"{render(icon('lock', size='small'))}Closed &lt;now&gt;</p>"
    )
    css = _CLOSED.css.replace(" ", "")
    assert "min-height:2.5rem" in css
    assert "background:var(--pv-bg)" in css
    assert "color:var(--pv-muted)" in css
    assert "<input" not in html
    assert "<button" not in html
    with pytest.raises(MarkupError):
        chat_closed(" ")


def test_the_chips_of_a_composer_say_they_upload_and_cancel_the_message() -> None:
    html = render(chat_composer(endpoint="/s", target="#log", attachments=ChatAttachments()))
    item = html.split('data-drop-zone-part="item">', 1)[1].split("</template>", 1)[0]
    assert 'aria-label="Remove {name}"' in item
    assert 'aria-label="Cancel upload {name}"' in item
    assert ">Uploading</span>" in item
    assert 'data-drop-zone-part="cancel"' in item
    # the refused files are chips too, with the word of their cause from the root
    refused = html.split('data-drop-zone-part="refused-item">', 1)[1].split("</template>", 1)[0]
    assert 'data-drop-zone-part="reason"' in refused
    assert 'data-drop-zone-part="dismiss"' in refused
    assert 'data-drop-zone-wrong-type-word="Not supported"' in html
    assert 'data-drop-zone-too-large-word="Too large"' in html
    assert 'data-drop-zone-too-many-word="Too many"' in html
    # in the field: the chips, then the attach button before the area
    box = html.split(f'class="{_COMPOSER_BOX.name}', 1)[1]
    assert box.index("-files") < box.index("-refused") < box.index("Attach files")
    assert box.index("Attach files") < box.index("<textarea")


def test_the_text_area_of_the_composer_takes_the_focus_only_when_asked_to() -> None:
    assert " autofocus" not in render(chat_composer(endpoint="/s", target="#log"))
    assert " autofocus" in render(chat_composer(endpoint="/s", target="#log", autofocus=True))
