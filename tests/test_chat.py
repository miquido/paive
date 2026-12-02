import inspect
from datetime import UTC, datetime

import pytest
from haiway import ValidationError

from paive.components import CHAT_COMPOSER, CHAT_LOG, STYLES, ChatStatus, Target, ui
from paive.components._chat import chat_composer, chat_log, chat_message, typing
from paive.formatting import time_of
from paive.markup import MarkupError, htmx, render
from tests._client import client_source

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


def test_the_chat_hooks_are_the_ones_the_client_script_reads() -> None:
    script = client_source()
    assert f"[data-{CHAT_LOG}]" in script
    assert f"[data-{CHAT_COMPOSER}]" in script
    assert (CHAT_LOG, CHAT_COMPOSER) == ("chat-log", "chat-composer")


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


def test_the_muted_text_of_an_outgoing_bubble_has_a_colour_of_its_own() -> None:
    # --pv-muted on --pv-accent-soft is 4.42:1 in light; the override is 5.43:1 (6.43:1 in dark)
    sheet = STYLES.stylesheet().replace(": ", ":")
    sheet = sheet.replace(", ", ",")
    assert "--pv-muted:color-mix(in srgb,var(--pv-text) 70%,var(--pv-accent-soft))" in sheet


def test_a_status_tone_is_not_a_plain_status() -> None:
    plain = render(chat_message("a", author="x", status=ChatStatus(text="Failed")))
    failed = render(chat_message("a", author="x", status=ChatStatus(text="Failed", tone="error")))
    warned = render(chat_message("a", author="x", status=ChatStatus(text="Failed", tone="warning")))
    assert len({plain, failed, warned}) == 3
    with pytest.raises(ValidationError):
        ChatStatus(text="x", tone="nope")  # pyright: ignore[reportArgumentType]


def test_the_client_script_settles_a_log_when_its_panel_is_shown() -> None:
    assert '"pv:show", settle' in client_source()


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


def test_the_client_marks_the_area_after_an_answer_and_restores_a_failed_send() -> None:
    script = client_source()
    assert "`${area.id}-error`" in script
    assert 'setAttribute("aria-invalid", "true")' in script
    assert 'removeAttribute("aria-invalid")' in script
    assert 'area.value === ""' in script
    assert "area.setSelectionRange(text.length, text.length)" in script


def test_the_client_clears_the_composer_when_the_request_is_built_and_restores_a_failure() -> None:
    script = client_source()
    assert "pvComposerText" in script
    assert "htmx:finally:request" in script
    assert 'source.closest("[data-chat-composer]")' in script
    assert "area.value = text" in script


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
