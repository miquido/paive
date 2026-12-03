from collections.abc import Mapping
from datetime import datetime
from typing import Annotated, Final, Literal

from haiway import State, Verifier

from paive._context import state_of
from paive._routing import Address
from paive.branding import PULSE
from paive.components._base import (
    TONES,
    Target,
    Tone,
    accessible_name,
    adopts_id,
    element_id,
    names_control,
    picked,
    styled,
    target_selector,
)
from paive.components._buttons import button
from paive.components._fields import ERROR_SUFFIX, field_id, unlabelled_text_area
from paive.components._forms import form_actions, form_answering
from paive.formatting import time_of
from paive.markup import Child, Node, Style, Styles, htmx
from paive.texts import Texts, is_blank

type Side = Literal["incoming", "outgoing"]

# the ``data-`` attributes (without their prefix) which mark the log of a chat, kept at the bottom
# while it grows, and the composer whose text area sends on Enter; the client script reads the same
# names, test_chat.py keeps them equal
CHAT_LOG: Final = "chat-log"
CHAT_COMPOSER: Final = "chat-composer"

_LOG: Final = htmx.style(
    display="flex",
    flex_direction="column",
    gap="0.75rem",
    min_height="8rem",
    max_height="32rem",
    padding="0.75rem",
    overflow_y="auto",
    overscroll_behavior="contain",
    scrollbar_gutter="stable",
    background="var(--pv-surface)",
    border="1px solid var(--pv-border)",
    border_radius="var(--pv-radius)",
    when={":focus-visible": {"outline": "2px solid var(--pv-accent)", "outline-offset": "2px"}},
)
# a message is as wide as its text, up to a share of the log, and its words wrap where they must
_MESSAGE: Final = htmx.style(
    display="grid",
    gap="0.2rem",
    min_width=0,
    max_width="min(40rem, 85%)",
)
_SIDES: Final[Mapping[Side, Style]] = {
    "incoming": htmx.style(align_self="flex-start"),
    "outgoing": htmx.style(align_self="flex-end", justify_items="end"),
}
_MESSAGE_META: Final = htmx.style(
    display="flex",
    flex_wrap="wrap",
    align_items="baseline",
    gap="0.1rem 0.5rem",
    font_size="0.8rem",
    color="var(--pv-muted)",
    when={" > strong": {"color": "var(--pv-text)", "font-weight": 600}},
)
# the border is the shape beside the colour, which forced colors keep
_BUBBLE: Final = htmx.style(
    min_width=0,
    max_width="100%",
    padding="0.5rem 0.75rem",
    overflow_wrap="anywhere",
    border="1px solid var(--pv-border)",
    border_radius="var(--pv-radius)",
    when={" > :first-child": {"margin-top": 0}, " > :last-child": {"margin-bottom": 0}},
)
# a bubble of plain text (a ``str``) keeps the line breaks which were typed; the words which are
# longer than the bubble wrap by the ``overflow-wrap`` of ``_BUBBLE`` (``pre-wrap`` keeps them
# breakable). Markdown nodes lay their own blocks out and keep the normal white-space
_BUBBLE_TEXT: Final = htmx.style(white_space="pre-wrap")
_BUBBLE_SIDES: Final[Mapping[Side, Style]] = {
    "incoming": htmx.style(background="var(--pv-surface-2)"),
    # --pv-muted on --pv-accent-soft is 4.42:1 in the light theme, short of 4.5:1, so the muted text
    # of an outgoing bubble (the quotes, captions and code notes of ``markdown``) takes a colour of
    # its own, 70% of --pv-text over the bubble: 5.43:1 in light (#59606a on #e5eefc)
    # and 6.43:1 in dark (the mix of #e3e7ec and #1e2b40 on #1e2b40). It refers to --pv-text, not
    # to itself - a custom property cannot be defined by its own value
    "outgoing": htmx.style(
        {"--pv-muted": "color-mix(in srgb, var(--pv-text) 70%, var(--pv-accent-soft))"},
        background="var(--pv-accent-soft)",
        border_color="var(--pv-accent)",
    ),
}
_STATUS: Final = htmx.style(font_size="0.75rem", color="var(--pv-muted)")
# a status which is not plain (a failure, a warning) takes the colour of its tone and is heavier,
# so it is not told by the colour alone
_STATUS_TONES: Final[Mapping[Tone, Style | None]] = {
    tone: htmx.style(color=color, font_weight=600) if color else None
    for tone, (_, color) in TONES.items()
}
_TYPING: Final = htmx.style(
    display="inline-flex",
    align_items="center",
    gap="0.5rem",
    font_size="0.85rem",
    color="var(--pv-muted)",
)
_TYPING_DOTS: Final = htmx.style(display="inline-flex", gap="0.2rem")
# with less motion the dots stand still, half visible
_TYPING_DOT: Final = htmx.style(
    width="0.4rem",
    height="0.4rem",
    background="currentColor",
    border_radius="50%",
    animation=f"{PULSE} 1.2s ease-in-out infinite",
    when={
        ":nth-child(2)": {"animation-delay": "0.2s"},
        ":nth-child(3)": {"animation-delay": "0.4s"},
    },
    media={"(prefers-reduced-motion: reduce)": {"animation": "none", "opacity": 0.6}},
)

# every style above, for the application to declare them
STYLES: Final = Styles.of(
    _LOG,
    _MESSAGE,
    _SIDES.values(),
    _MESSAGE_META,
    _BUBBLE,
    _BUBBLE_TEXT,
    _BUBBLE_SIDES.values(),
    _STATUS,
    (style for style in _STATUS_TONES.values() if style is not None),
    _TYPING,
    _TYPING_DOTS,
    _TYPING_DOT,
)


def chat_log(*messages: Child, label: str, id: str | Target) -> Node:  # noqa: A002
    """The conversation: ``chat_message``s one under another, in a scrolling, named log.

    It is a ``role="log"`` region, which assistive technology reads new messages of politely, and
    focusable, as any region which scrolls has to be. Add messages with htmx into it - the
    ``target`` of ``chat_composer`` and of any request or poll answering with ``chat_message``s,
    swapped ``beforeend``. The client script (by ``CHAT_LOG``) shows the end of the log when it
    first appears and keeps it in view as messages arrive - only while the reader is at the end: one
    who scrolled up to read is left there. Smooth scrolling is left out for
    ``prefers-reduced-motion``. ``id`` is the id of the log, or the ``Target`` which holds it,
    checked by the one rule of ids (``selectable_id``).
    """
    return htmx.div(
        *messages,
        id=element_id(id, what="Chat log id"),
        role="log",
        aria_label=accessible_name(label, what="A chat log label"),
        tabindex=0,
        data={CHAT_LOG: ""},
        css=_LOG,
    )


def _verified_status_text(value: str) -> str:
    if is_blank(value):
        raise ValueError("The text of a status cannot be empty")

    return value


class ChatStatus(State):
    """How a ``chat_message`` went - the short text after it, and what colours it.

    Parameters
    ----------
    text : str
        What the status says - sent, failed, edited; not empty. Say the outcome in words, as the
        colour is no more than a hint.
    tone : Tone
        Colours the status and makes it heavier (``warning``, ``error``, ``success``); ``info``,
        the default, is the plain look.
    """

    text: Annotated[str, Verifier(_verified_status_text)]
    tone: Tone = "info"


@adopts_id
def chat_message(
    content: Child,
    *,
    author: str,
    side: Side = "incoming",
    at: datetime | None = None,
    status: ChatStatus | None = None,
    id: str | Target | None = None,  # noqa: A002
) -> Node:
    """One message of a ``chat_log``: who wrote it, when, what, and how it went.

    The ``author`` is always written, so who spoke is not told by the side or the color alone;
    ``incoming`` messages sit at the start of the log and ``outgoing`` ones at its end. ``content``
    is any node - ``ui.markdown(...)`` for a message with formatting; long words wrap. A plain
    ``str`` keeps its line breaks and runs of spaces (``white-space: pre-wrap``), as the sender
    typed them; any other node, markdown included, keeps the normal white-space. ``at`` is
    shown as a ``time`` and ``status`` is a ``ChatStatus``: a short text after the message - sent,
    failed, edited - with a ``tone`` (``warning``, ``error``, ``success``) which colours it and
    makes it heavier, so a failed message is not told from a sent one by the text alone; write
    the outcome in words as well - the colour is no more than a hint.
    """
    return htmx.article(
        htmx.div(
            htmx.strong(author),
            time_of(at) if at is not None else None,
            css=_MESSAGE_META,
        ),
        htmx.div(
            content,
            css=[
                _BUBBLE,
                *picked(_BUBBLE_SIDES, side, "chat message side"),
                *([_BUBBLE_TEXT] if isinstance(content, str) else []),
            ],
        ),
        (
            htmx.span(
                status.text,
                css=styled(_STATUS, _STATUS_TONES, status.tone, "chat message status tone"),
            )
            if status is not None
            else None
        ),
        id=element_id(id, what="Chat message id") if id is not None else None,
        css=[_MESSAGE, *picked(_SIDES, side, "chat message side")],
    )


@names_control
def chat_composer(
    *,
    endpoint: Address,
    target: str | Target,
    name: str = "message",
    label: str | None = None,
    placeholder: str | None = None,
    send_label: str | None = None,
    hint: str | None = None,
    error: str | None = None,
    id: str | Target | None = None,  # noqa: A002
) -> Node:
    """The form which sends a message: a growing text area and a ``Send`` button.

    The ``endpoint`` is an address - a path, or a handler or ``Endpoint`` resolved through the
    ``routing()`` middleware.

    The message is posted to ``endpoint`` as ``name`` and the answer - the new ``chat_message``s -
    is put at the end of ``target`` - a CSS selector such as ``"#chat"``, or the ``Target`` of the
    ``chat_log``. The client script (by ``CHAT_COMPOSER``) clears the text area as soon as the
    request is built, so the next message is typed while the answer is on its way and the first one
    is not sent again with it; the focus stays in the area. The form is not a ``reset`` one: the
    text is not cleared by the answer. The client script also sends on Enter and lets Shift+Enter
    write a new line, except while an input method is composing a character; a blank text is not
    sent that way. The button stays for whoever does not use the keyboard for it. The ``hint`` is
    the place to tell about the keys, in the language of the page.

    The server refuses what it does not accept - an empty message too, the form does not. A refusal
    is answered with a ``4xx`` status and the text of the error as the body, for instance
    ``fragment_response(htmx.fragment("Write a message first."), status_code=422)``. The body of
    any answer of a ``4xx`` or ``5xx`` status is put into the error of the text area
    (``hx-status:4xx`` and ``hx-status:5xx``, ``innerHTML``)
    - never into ``target``, so nothing is added to the log, and never over the text area, so the
    text typed stays. The composer always writes that element, empty
    (``<area id>-error``, a ``role="alert"`` the area is described by), and ``error`` is its text
    from the start, with ``aria-invalid``.
    The client script marks the area ``aria-invalid`` after such an answer and, after a ``2xx``,
    empties the element and removes the mark; the focus stays in the area. A failed send (any
    answer but a ``2xx``, or none) puts the sent text back, only into an area which is still empty
    - what was typed meanwhile is left alone - with the caret at its end. An out-of-band element
    of a refusal is processed as in any answer, so a ``toast`` can come with it, as
    ``htmx.fragment("Write a message first.", ui.toast(...))`` - the toast is taken out of the
    body, the error is what is left. So is the answer of ``server_error`` to a failure of the
    server: it is a toast alone, which is shown, and the error is left empty.

    ``id`` is the id of the text area, left to the field when not given; two composers in one
    page need one each, or their labels and hints point at the same control.
    """
    texts: Texts = state_of(Texts)
    label = texts.chat_composer_label if label is None else label
    send_label = accessible_name(
        texts.chat_composer_send_label if send_label is None else send_label,
        what="The send button of a chat composer",
    )
    area_id: str = field_id(id, name)
    # an answer of an error status is the composer's error, never a message of the log
    refusal: str = f"target:#{area_id}{ERROR_SUFFIX} swap:innerHTML"
    return form_answering(
        unlabelled_text_area(
            label,
            name=name,
            rows=1,
            autogrow=True,
            id=area_id,
            placeholder=placeholder,
            hint=hint,
            error=error,
            error_slot=True,
        ),
        form_actions(button(send_label, "submit"), align="end"),
        endpoint=endpoint,
        target=target_selector(target),
        swap="beforeend",
        data={CHAT_COMPOSER: ""},
        statuses={"4xx": refusal, "5xx": refusal},
    )


def typing(text: str | None = None) -> Node:
    """A status that the other side is writing - three dots and ``text``, which is what is read.

    The dots pulse, and stand still for ``prefers-reduced-motion``. It has no id of its own: wrap
    it in an element of yours to take it out of the ``chat_log`` when the message arrives.
    """
    texts: Texts = state_of(Texts)
    text = texts.typing_text if text is None else text
    return htmx.div(
        htmx.span(
            htmx.span(css=_TYPING_DOT),
            htmx.span(css=_TYPING_DOT),
            htmx.span(css=_TYPING_DOT),
            aria_hidden=True,
            css=_TYPING_DOTS,
        ),
        htmx.span(text),
        role="status",
        css=_TYPING,
    )
