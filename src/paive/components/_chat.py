from collections.abc import (
    AsyncGenerator,
    AsyncIterable,
    AsyncIterator,
    Mapping,
    MutableSequence,
    MutableSet,
    Sequence,
)
from datetime import datetime
from typing import Annotated, Final, Literal

from haiway import State, Verifier, ctx

from paive._context import state_of
from paive._download_sources import CheckedDownload
from paive._events import ON_READY, STREAM_END
from paive._hooks import (
    CHAT_APPROVAL,
    CHAT_COMPOSER,
    CHAT_END,
    CHAT_INTERRUPTED,
    CHAT_LOG,
    CHAT_PENDING,
    CHAT_PENDING_LINE,
    CHAT_STOP,
    CHAT_STOPPED,
    CHAT_STREAM,
    DROP_ZONE_ADDED,
    DROP_ZONE_PART,
    DROP_ZONE_STATUS,
    ERROR_SUFFIX,
)
from paive._routing import Address, address_for, download_address
from paive._streams import close_source
from paive.branding import PULSE
from paive.components._base import (
    STATE_MOTION,
    TEXT_STYLES,
    TONE_MARKS,
    Action,
    Target,
    Tone,
    accessible_name,
    adopts_id,
    awaiting_id,
    element_id,
    focus_ring,
    is_empty,
    named,
    named_or_none,
    names_control,
    own_id,
    partial,
    picked,
    places_itself,
    selectable_id,
    styled,
    target_selector,
)
from paive.components._buttons import (
    action_attributes,
    button,
    button_styles,
    download_data,
    icon_button_styles,
    split_data,
)
from paive.components._drop_zone import (
    CHIP_LOOK,
    FILE_BUTTON,
    FILE_SIZE,
    HeldFiles,
    chip_item,
    dragged_over,
    held_files,
    size_text,
    verified_limit,
)
from paive.components._fields import (
    described,
    field_id,
    field_notes,
    unlabelled_text_area,
    verified_accept,
)
from paive.components._forms import form_actions, form_answering
from paive.components._icons import icon
from paive.components._layout import VISUALLY_HIDDEN
from paive.formatting import time_of
from paive.markup import Child, Element, MarkupError, Node, Style, Styles, check_identifier, htmx
from paive.texts import Texts, client_template, is_blank

type Side = Literal["incoming", "outgoing"]


_LOG: Final = htmx.style(
    display="flex",
    flex_direction="column",
    gap="1rem",
    min_height="8rem",
    max_height="32rem",
    padding="1rem",
    overflow_y="auto",
    overscroll_behavior="contain",
    scrollbar_gutter="stable",
    background="var(--pv-surface)",
    border="1px solid var(--pv-border)",
    border_radius="var(--pv-radius-lg)",
    when={":focus-visible": focus_ring(2)},
)
# a message is as wide as its text, up to a share of the log, and its words wrap where they must
_MESSAGE: Final = htmx.style(
    display="grid",
    gap="0.25rem",
    min_width=0,
    max_width="min(520px, 85%)",
)
_SIDES: Final[Mapping[Side, Style]] = {
    "incoming": htmx.style(align_self="flex-start"),
    "outgoing": htmx.style(align_self="flex-end", justify_items="end"),
}
_MESSAGE_META: Final = htmx.style(
    TEXT_STYLES["paragraph-small"],
    display="flex",
    flex_wrap="wrap",
    align_items="baseline",
    gap="0.1rem 0.5rem",
    color="var(--pv-muted)",
    when={" > strong": {"color": "var(--pv-text)", "font-weight": 500}},
)
# no visible edge: the border is transparent, so forced colors still draw the shape of the bubble,
# and the padding takes its width in
_BUBBLE: Final = htmx.style(
    TEXT_STYLES["paragraph-medium"],
    min_width=0,
    max_width="100%",
    padding="calc(0.5rem - 1px) calc(0.75rem - 1px)",
    overflow_wrap="anywhere",
    color="var(--pv-text)",
    border="1px solid transparent",
    border_radius="var(--pv-radius-lg)",
    when={
        " > :first-child": {"margin-top": 0},
        " > :last-child": {"margin-bottom": 0},
        " p": {"margin": "0 0 0.5rem"},
        " :is(ul, ol)": {"padding-inline-start": "1.25rem"},
        # code stands on the surface, as the bubble is a fill of its own; a block of code wraps,
        # so it never scrolls sideways. Over the rules of ``PROSE`` (declared after these): a span
        # by one more element in the selector, a block by its own selector over the class of
        # ``code_block``
        " :not(pre) > code": {
            "padding": "0 0.25rem",
            "background": "var(--pv-surface)",
            "border-radius": "var(--pv-radius-sm)",
        },
        " pre": {
            **TEXT_STYLES["code-small"],
            "line-height": "calc(18 / 12)",
            "padding": "0.5rem 0.75rem",
            "white-space": "pre-wrap",
            "overflow-wrap": "anywhere",
            "background": "var(--pv-surface)",
            "border-radius": "var(--pv-radius-md)",
        },
    },
)
# the caret at the end of a message which is still being written: a border, which forced colors
# keep, after its last text, and generated content, which is not read. It is drawn only while the
# message is pending (``CHAT_PENDING`` on the message, which the client script takes away when
# the stream which placed it ends), on the bubble of a plain text, else on the last paragraph,
# list item, heading or block of code which ends the bubble, three levels deep at most - the
# markdown of a bubble is a container of its blocks, a list in it the third level
_CARET: Final = {
    "content": '""',
    "display": "inline-block",
    "height": "1rem",
    "margin-inline-start": "2px",
    "vertical-align": "-0.1875rem",
    "border-inline-start": "2px solid var(--pv-text)",
}
_WRITING: Final = f":is([data-{CHAT_PENDING}] > *)"
_LAST_BLOCK: Final = ":is(p, li, h1, h2, h3, h4, h5, h6, pre):last-child"
_CARET_TEXT: Final = htmx.style(when={f"{_WRITING}::after": _CARET})
_CARET_BLOCKS: Final = htmx.style(
    when={
        f"{_WRITING}{' > :last-child' * depth} > {_LAST_BLOCK}::after": _CARET for depth in range(3)
    }
)
# a bubble of plain text (a ``str``) keeps the line breaks which were typed; the words which are
# longer than the bubble wrap by the ``overflow-wrap`` of ``_BUBBLE`` (``pre-wrap`` keeps them
# breakable). Markdown nodes lay their own blocks out and keep the normal white-space
_BUBBLE_TEXT: Final = htmx.style(white_space="pre-wrap")
# the corner at the side the message comes from is the small one, so the bubble points at its author
_BUBBLE_SIDES: Final[Mapping[Side, Style]] = {
    "incoming": htmx.style(
        background="var(--pv-surface-2)",
        border_start_start_radius="var(--pv-radius-sm)",
    ),
    "outgoing": htmx.style(
        background="var(--pv-message-own)",
        border_start_end_radius="var(--pv-radius-sm)",
    ),
}
# a status which is not plain (a failure, a warning) takes the colour of its tone and is heavier,
# with the icon of its tone before it, so it is not told by the colour alone
_STATUS: Final = htmx.style(
    TEXT_STYLES["paragraph-small"],
    color="var(--pv-muted)",
    when={" > svg": {"margin-inline-end": "0.25rem"}},
)
# the status of a message with its Retry button
_STATUS_ROW: Final = htmx.style(
    display="flex",
    flex_wrap="wrap",
    align_items="center",
    gap="0.25rem 0.5rem",
)
# a step which waits for the reader: the accent rail and status, and the panel of the question
_WAITING: Final = htmx.style(color="var(--pv-accent-fg)", font_weight=500)
_STEP_APPROVAL: Final = htmx.style(border_inline_start_color="var(--pv-accent)")
# the page fill under the question in the light scheme, the second surface in the dark one, where
# the page is darker than the log (``color-scheme`` is the one of the tokens of ``Branding``)
_APPROVAL_PANEL: Final = htmx.style(
    TEXT_STYLES["paragraph-medium"],
    display="grid",
    gap="0.5rem",
    justify_items="start",
    padding="0.75rem",
    color="var(--pv-text)",
    background="light-dark(var(--pv-bg), var(--pv-surface-2))",
    border_radius="var(--pv-radius-md)",
    when={" > p": {"margin": 0}},
)
_TYPING: Final = htmx.style(
    TEXT_STYLES["paragraph-small"],
    display="inline-flex",
    align_items="center",
    gap="0.5rem",
    color="var(--pv-muted)",
)
_TYPING_DOTS: Final = htmx.style(display="inline-flex", gap="3px")
# a wave runs along the dots, each 0.16s after the one before; under reduced motion it is slower,
# and never stopped. In forced colors the dots take a colour of the system, as a background is lost
_TYPING_DOT: Final = htmx.style(
    width="0.25rem",
    height="0.25rem",
    background="var(--pv-border-strong)",
    border_radius="50%",
    animation=f"{PULSE} 1.2s ease-in-out infinite",
    when={
        ":nth-child(2)": {"animation-delay": "0.16s"},
        ":nth-child(3)": {"animation-delay": "0.32s"},
    },
    media={
        "(prefers-reduced-motion: reduce)": {"animation-duration": "2.4s"},
        "(forced-colors: active)": {"forced-color-adjust": "none", "background": "GrayText"},
    },
)
# a step of the work behind a reply is a compact, muted row with a rail at its start - no bubble,
# no fill; the rail is a border, which forced colors keep, and the row stands 2px from it
_STEP: Final = htmx.style(
    TEXT_STYLES["paragraph-small"],
    min_width=0,
    padding_inline_start="2px",
    color="var(--pv-muted)",
    border_inline_start="2px solid var(--pv-border)",
    overflow_wrap="anywhere",
)
# the row: its chevron or an empty place of one, the title, the description, the status, the time
_STEP_HEAD: Final = htmx.style(
    display="flex",
    flex_wrap="wrap",
    align_items="baseline",
    gap="0.1rem 0.5rem",
    min_width=0,
    min_height="2rem",
    padding="0.25rem 0.5rem",
)
# a row without details has no chevron: its place stays, so the titles of the rows line up - the
# place is 2rem, and the 2px the row stands from its rail, as the row of a chevron has them
_STEP_PLAIN: Final = htmx.style(padding_inline_start="calc(2rem + 2px)")
_STEP_TITLE: Final = htmx.style(font_weight=500, color="var(--pv-text)")
# what the step was given: it wraps, so all of it can be read at any width and zoom
_STEP_DESCRIPTION: Final = htmx.style(flex="1 1 8rem", min_width=0)
# a native marker differs by browser - the chevron is drawn in a place of 1rem, and turns when the
# details open. The focus ring is inside the row, so the rail is never covered by it
_STEP_SUMMARY: Final = htmx.style(
    cursor="pointer",
    list_style="none",
    # only the fill and the ring are rounded: the rail, the border of the whole step, is straight
    border_radius="var(--pv-radius)",
    transition=STATE_MOTION,
    when={
        "::before": {
            "content": '""',
            "flex": "none",
            "width": "0.4rem",
            "height": "0.4rem",
            "margin": "0 0.3rem",
            "border-inline-end": "2px solid currentcolor",
            "border-bottom": "2px solid currentcolor",
            "transform": "rotate(-45deg)",
        },
        ":hover": {"background": "var(--pv-fill-ghost-hover)"},
        ":focus-visible": focus_ring(-2),
    },
)
_STEP_DETAILS: Final = htmx.style(when={"[open] > summary::before": {"transform": "rotate(45deg)"}})
_STEP_BODY: Final = htmx.style(
    display="grid",
    gap="0.4rem",
    min_width=0,
    padding="0.25rem 0 0.25rem 1.75rem",
    when={" > :first-child": {"margin-top": 0}, " > :last-child": {"margin-bottom": 0}},
)
_NOTICE_RULE: Final = {
    "content": '""',
    "flex": "1 1 1rem",
    "border-top": "1px solid var(--pv-border)",
}
# a line across the log between two rules: the rules are borders, which forced colors keep
_NOTICE: Final = htmx.style(
    TEXT_STYLES["paragraph-small"],
    display="flex",
    align_items="center",
    justify_content="center",
    gap="0.5rem",
    margin=0,
    text_align="center",
    overflow_wrap="anywhere",
    when={"::before": _NOTICE_RULE, "::after": _NOTICE_RULE},
)
# the colour is the tone's alone, so no rule of the base can win over it: info is the muted line
_NOTICE_INFO: Final = htmx.style(color="var(--pv-muted)")
# the icon of the tone, the text and the time, after a dot, in the muted plain look
_NOTICE_TEXT: Final = htmx.style(
    display="inline-flex",
    flex_wrap="wrap",
    align_items="center",
    justify_content="center",
    gap="0.25rem",
    min_width=0,
)
_NOTICE_TIME: Final = htmx.style(
    display="inline-flex",
    gap="0.25rem",
    color="var(--pv-muted)",
    font_weight=400,
)
_NOTICE_TONES: Final[Mapping[Tone, Style | None]] = {**TONE_MARKS, "info": _NOTICE_INFO}
# Send and Stop of a composer, in the row of its actions: Stop is shown, and Send hidden, while the
# client script marks them streaming (``CHAT_STREAM``). Both are 40 high and 88 wide, so the row
# does not move when one takes the place of the other
_COMPOSER_BUTTONS: Final = htmx.style(
    display="contents",
    when={
        f":not([data-{CHAT_STREAM}]) > [data-{CHAT_STOP}]": {"display": "none"},
        f"[data-{CHAT_STREAM}] > [type=submit]": {"display": "none"},
        " > button": {"height": "2.5rem", "min-width": "5.5rem"},
    },
)
# the text area of a composer is a field of 40 high which grows to 8 lines, then scrolls
_COMPOSER_AREA: Final[Mapping[str, Mapping[str, str]]] = {
    " textarea": {"min-height": "2.5rem", "max-height": "9.25rem"}
}
# a composer without files: the label across the top, then the text area and, 8 apart, the buttons,
# kept at the bottom of that row while the area grows. The hint and the error of the area (whatever
# the field writes besides its label and area) take the rows below, one each, across the grid, by
# the order they are written in; the error while empty is out of the flow, so it takes no row and
# no gap. The field is the grid's own, as its parts are placed (its element lays no box out of
# its own)
_COMPOSER_ROW: Final = htmx.style(
    display="grid",
    grid_template_columns="minmax(0, 1fr) auto",
    gap="0.25rem 0.5rem",
    max_width="45rem",
    when={
        **_COMPOSER_AREA,
        " > :first-child": {"display": "contents"},
        " > :first-child > label": {"grid-area": "1 / 1 / 2 / -1"},
        " > :first-child > textarea": {"grid-area": "2 / 1"},
        " > :first-child > :not(label, textarea)": {"grid-column": "1 / -1"},
        " > :first-child > [role=alert]:empty": {"position": "absolute"},
        " > :last-child": {"grid-area": "2 / 2", "align-self": "end"},
    },
)

# a composer which takes files: the text area, the files held, their error and the actions, in one
# box the files are dropped on - which shows them being dragged over it. Its gap is the one of a
# form, as between the text area and the actions of a composer without files. The error of the
# files is there from the start, for the script to fill; while it is empty it is out of the flow,
# so it takes no row and no gap of the grid (and stays in the tree of accessibility)
_ATTACHING: Final = htmx.style(
    display="grid",
    gap="0.75rem",
    max_width="45rem",
    border_radius="var(--pv-radius)",
    when={
        **_COMPOSER_AREA,
        **dragged_over({"outline": "2px dashed var(--pv-focus)", "outline-offset": "4px"}),
        " > [role=alert]:empty": {"position": "absolute"},
    },
)
# the attach button is the label of the file input in it, which is hidden: it shows the focus of
# the input
_ATTACH: Final = htmx.style(when={":has(input:focus-visible)": focus_ring(2)})

# every style above, for the application to declare them
STYLES: Final = Styles.of(
    _LOG,
    _MESSAGE,
    _SIDES.values(),
    _MESSAGE_META,
    _BUBBLE,
    _CARET_TEXT,
    _CARET_BLOCKS,
    _BUBBLE_TEXT,
    _BUBBLE_SIDES.values(),
    _STATUS,
    _STATUS_ROW,
    _WAITING,
    _APPROVAL_PANEL,
    _TYPING,
    _TYPING_DOTS,
    _TYPING_DOT,
    _STEP,
    _STEP_HEAD,
    _STEP_PLAIN,
    _STEP_TITLE,
    _STEP_DESCRIPTION,
    _STEP_SUMMARY,
    _STEP_DETAILS,
    _STEP_BODY,
    _STEP_APPROVAL,
    _NOTICE,
    _NOTICE_INFO,
    _NOTICE_TEXT,
    _NOTICE_TIME,
    _COMPOSER_BUTTONS,
    _COMPOSER_ROW,
    _ATTACHING,
    _ATTACH,
)


def chat_log(
    *messages: Child,
    label: str,
    id: str | Target,  # noqa: A002
    live_endpoint: Address | None = None,
) -> Node:
    """The conversation: ``chat_message``, ``chat_step`` and ``chat_notice`` items one under
    another, in a scrolling, named log.

    It is a ``role="log"`` region, which assistive technology reads new messages of politely, and
    focusable, as any region which scrolls has to be. Add messages with htmx into it - the
    ``target`` of ``chat_composer`` and of any request or poll answering with ``chat_message``s,
    swapped ``beforeend``. The client script (by ``CHAT_LOG``) shows the end of the log when it
    first appears and keeps it in view as messages arrive - only while the reader is at the end: one
    who scrolled up to read is left there. Smooth scrolling is left out for
    ``prefers-reduced-motion``. ``id`` is the id of the log, or the ``Target`` which holds it,
    checked by the one rule of ids (``selectable_id``).

    With ``live_endpoint`` the log connects to a server-sent event stream at that address once the
    page is ready, and puts what each message holds at its end - a ``chat_message``, a
    ``chat_step`` or a ``chat_notice``, or several of them. The log is the live region which reads
    them, so nothing else announces them. A finite stream ends with ``STREAM_END`` and the log
    closes it; otherwise the extension connects again when the stream is lost.
    """
    live_address: str | None = None if live_endpoint is None else address_for(live_endpoint, "get")
    return htmx.div(
        *messages,
        id=element_id(id, what="Chat log id"),
        role="log",
        aria_label=accessible_name(label, what="A chat log label"),
        tabindex=0,
        data={CHAT_LOG: ""},
        css=_LOG,
        hx_sse_connect=live_address,
        hx_trigger=ON_READY if live_address is not None else None,
        hx_swap="beforeend" if live_address is not None else None,
        hx_sse_close=STREAM_END if live_address is not None else None,
    )


def _verified_status_text(value: str) -> str:
    if is_blank(value):
        raise ValueError("The text of a status cannot be empty")

    return value


class ChatStatus(State):
    """How a ``chat_message`` or a ``chat_step`` went - the short text after it, and what colours
    it.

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


class ChatPending(State):
    """A ``chat_message`` or ``chat_step`` which is still being produced.

    It is marked ``aria-busy`` and shows the three pulsing dots of ``typing`` with a text in place
    of a status. Once it is done, the item is replaced by its id with a ``ChatStatus`` or none -
    through ``update``, by ``chat_stream``, or by an out-of-band element (``htmx.place``) of a
    stream.

    An item which ``chat_stream`` placed in answer to a ``chat_composer`` and which is still pending
    when that stream ends is ended by the client script: the pending line and ``aria-busy`` go, and
    a status says why - ``Texts.chat_stopped_text`` (warning tone) when the reader pressed Stop,
    ``Texts.chat_interrupted_text`` (error tone) when the stream ended otherwise: lost, failed, or
    finished without the item. Both texts are written, hidden, with the pending line.

    Parameters
    ----------
    text : str | None
        What is shown and read meanwhile; not empty when given. ``None``, the default, is the
        text of the component in ``Texts`` (``typing_text`` of a message,
        ``chat_step_pending_text`` of a step).
    """

    text: Annotated[str | None, Verifier(named_or_none("The text of a pending status"))] = None


def _verified_prompt(value: str) -> str:
    if is_blank(value):
        raise ValueError("The prompt of a chat approval cannot be empty")

    return value


class ChatApproval(State):
    """A ``chat_step`` which waits for the reader to approve or reject what it is about to do.

    The step is written open, with its rail and its status in the accent colour, the status
    saying it waits (``Texts.chat_step_waiting_text`` by default) after a clock icon, and a panel
    holding the ``prompt`` and two small buttons: Reject (secondary), then Approve (primary) - the
    main action last. The step needs an ``id``. The log reads the request as any item added to it;
    the focus does not move to it.

    Each button sends its request; the handler answers with ``update`` of the step by its id - the
    same ``description`` and a ``ChatStatus`` which says who decided, as
    ``ChatStatus(text="Approved", tone="success")``, with the time in ``at``. The panel goes with
    the approval. The client script gives the focus to the summary of the step which took its
    place, so it is not lost with the button; a step without details takes it itself.

    Parameters
    ----------
    prompt : str
        The question, in words: what, how much, to what; not empty.
    approve : Action
        The request of the Approve button.
    reject : Action
        The request of the Reject button.
    approve_label : str | None
        The text of the Approve button; not empty when given. ``None``, the default, is
        ``Texts.chat_step_approve_label``.
    reject_label : str | None
        The text of the Reject button; not empty when given. ``None``, the default, is
        ``Texts.chat_step_reject_label``.
    text : str | None
        The status while the step waits; not empty when given. ``None``, the default, is
        ``Texts.chat_step_waiting_text``.
    """

    prompt: Annotated[str, Verifier(_verified_prompt)]
    approve: Action
    reject: Action
    approve_label: Annotated[
        str | None, Verifier(named_or_none("The approve button of a chat approval"))
    ] = None
    reject_label: Annotated[
        str | None, Verifier(named_or_none("The reject button of a chat approval"))
    ] = None
    text: Annotated[str | None, Verifier(named_or_none("The text of a chat approval"))] = None


def _dots() -> Node:
    return htmx.span(
        htmx.span(css=_TYPING_DOT),
        htmx.span(css=_TYPING_DOT),
        htmx.span(css=_TYPING_DOT),
        aria_hidden=True,
        css=_TYPING_DOTS,
    )


def _status(text: str, tone: Tone, /, *, end: str | None = None) -> Node:
    # the text of a status after the icon of its tone, which the plain one has none of; ``end`` is a
    # text of the end of a pending item, written hidden
    return htmx.span(
        None if tone == "info" else icon(tone, size="small"),
        text,
        hidden=end is not None,
        data=None if end is None else {CHAT_END: end},
        css=styled(_STATUS, TONE_MARKS, tone, "chat status tone"),
    )


def _progress(
    status: ChatStatus | ChatPending | ChatApproval | None, pending_text: str, /
) -> Node | None:
    """What an item says of how it went or goes: the text of its status, the pending line, or
    that it waits for the reader."""
    match status:
        case None:
            return None

        case ChatStatus():
            return _status(status.text, status.tone)

        case ChatApproval():
            return htmx.span(
                icon("clock", size="small"),
                state_of(Texts).chat_step_waiting_text if status.text is None else status.text,
                css=[_STATUS, _WAITING],
            )

        case ChatPending():
            # no role: the log is the live region. The two texts after the line are hidden: the
            # client script shows one of them in its place when the stream which placed the item
            # ends with the item still pending - stopped by the reader, or ended otherwise
            texts: Texts = state_of(Texts)
            return htmx.fragment(
                htmx.span(
                    _dots(),
                    htmx.span(pending_text if status.text is None else status.text),
                    data={CHAT_PENDING_LINE: ""},
                    css=_TYPING,
                ),
                _status(texts.chat_stopped_text, "warning", end=CHAT_STOPPED),
                _status(texts.chat_interrupted_text, "error", end=CHAT_INTERRUPTED),
            )


def _verified_size(value: int | None) -> int | None:
    verified_limit(value, "The size of a chat attachment", 0)
    return value


class ChatAttachment(State):
    """A file a ``chat_message`` carries, shown as a chip under its bubble.

    Parameters
    ----------
    name : str
        The name of the file, as it is shown; not empty. It is text, escaped, and a long one is cut
        short in the chip - the whole name is its tooltip and the name of its button.
    size : int | None
        The size in bytes, ``0`` or more; ``None``, the default, shows none. It is written in
        bytes, kilobytes or megabytes of 1000 with one decimal at most, rounded half up, in the
        words of ``Texts.file_size_bytes_text`` (and ``_kilobytes_text``,
        ``_megabytes_text``) and the marks of the ``Formats`` - the one rule of a size, by which
        the chip of a file the composer holds is written too, so a file shows the same size held
        and sent.
    endpoint : Address | None
        Where the file is saved from, when it can be: a path, or a handler or ``Endpoint``, of a
        route which answers ``GET`` with ``download_response``, by the one rule of a download (see
        ``ui.download_button``) - of this site, or of an origin of the ``DownloadSources`` of the
        context, else a ``MarkupError`` when the message is written. The chip then has a button
        which saves it without leaving the page, so its event streams stay open. ``None``, the
        default, has no button.
    """

    name: Annotated[str, Verifier(named("The name of a chat attachment"))]
    size: Annotated[int | None, Verifier(_verified_size)] = None
    endpoint: Address | None = None


def _attachments(attachments: Sequence[ChatAttachment], content_id: str | None, /) -> Node:
    if not attachments:
        return None

    texts: Texts = state_of(Texts)
    chips: MutableSequence[Node] = []
    for attachment in attachments:
        saved: Node = None
        if attachment.endpoint is not None:
            label: str = texts.chat_attachment_download_label.format(name=attachment.name)
            checked: CheckedDownload = download_address(attachment.endpoint)
            saved = htmx.a(
                icon("download", size="small"),
                href=checked.address,
                download=True,
                aria_label=label,
                title=label,
                data=download_data(checked),
                css=FILE_BUTTON,
            )

        chips.append(
            htmx.li(
                htmx.span(attachment.name, title=attachment.name, css=CHIP_LOOK.name),
                (
                    None
                    if attachment.size is None
                    else htmx.span(size_text(attachment.size), css=FILE_SIZE)
                ),
                saved,
                css=CHIP_LOOK.item,
            )
        )

    return htmx.ul(*chips, id=content_id, css=CHIP_LOOK.files)


@adopts_id
def chat_message(
    content: Child,
    *,
    author: str,
    side: Side = "incoming",
    at: datetime | None = None,
    status: ChatStatus | ChatPending | None = None,
    id: str | Target | None = None,  # noqa: A002
    attachments: Sequence[ChatAttachment] = (),
    retry: Action | None = None,
) -> Node:
    """One message of a ``chat_log``: who wrote it, when, what, and how it went.

    The ``author`` is always written, so who spoke is not told by the side or the color alone;
    ``incoming`` messages sit at the start of the log and ``outgoing`` ones at its end. ``content``
    is any node - ``ui.markdown(...)`` for a message with formatting; long words wrap. A plain
    ``str`` keeps its line breaks and runs of spaces (``white-space: pre-wrap``), as the sender
    typed them; any other node, markdown included, keeps the normal white-space. In the bubble
    code stands on the surface and a block of code wraps, so nothing scrolls sideways. ``at`` is
    shown as a ``time`` and ``status`` is a ``ChatStatus``: a short text after the message - sent,
    failed, edited - with a ``tone`` (``warning``, ``error``, ``success``) which colours it, makes
    it heavier and puts the icon of the tone before it, so a failed message is not told from a
    sent one by the text alone; write the outcome in words as well - the colour is no more than a
    hint. With a ``ChatPending`` the message is ``aria-busy``, a pending line stands where the
    status text would and a caret ends the text of the bubble - the message which is still being
    written; send it again when it is done.

    ``attachments`` are the files the message carries (``ChatAttachment``), a row of chips under
    the bubble: the name, the size and, when the file can be saved, a button which saves it. A
    message with attachments may have no content (``None``, or anything which renders nothing):
    it shows the chips alone, without a bubble.

    With ``retry`` a small Retry button (``Texts.chat_message_retry_label``) follows the status:
    for a message which failed, it sends the request of the ``Action``, whose handler answers with
    ``update`` of the message by its id. The button is named by its text and the content of the
    message (``aria-labelledby``; the chips where there is no bubble), so two of them are told
    apart. The message then needs an ``id``, a ``MarkupError`` otherwise.
    """
    texts: Texts = state_of(Texts)
    pending: bool = isinstance(status, ChatPending)
    message_id: str | None = own_id(id, what="Chat message id")
    # the part which names the Retry button with it: the bubble, or the chips without one
    content_id: str | None = (
        None if retry is None or message_id is None else f"{message_id}-content"
    )
    bubbled: bool = not (attachments and is_empty(content))
    progress: Node | None = _progress(status, texts.typing_text)
    root: Element = htmx.article(
        htmx.div(
            htmx.strong(author),
            time_of(at) if at is not None else None,
            css=_MESSAGE_META,
        ),
        (
            htmx.div(
                content,
                id=content_id,
                css=[
                    _BUBBLE,
                    *picked(_BUBBLE_SIDES, side, "chat message side"),
                    *([_BUBBLE_TEXT] if isinstance(content, str) else []),
                    *(
                        ([_CARET_TEXT] if isinstance(content, str) else [_CARET_BLOCKS])
                        if pending and not is_empty(content)
                        else []
                    ),
                ],
            )
            if bubbled
            else None
        ),
        _attachments(attachments, None if bubbled else content_id),
        (
            progress
            if retry is None or content_id is None
            else htmx.div(
                progress,
                _retry(retry, f"{message_id}-retry", content_id, texts.chat_message_retry_label),
                css=_STATUS_ROW,
            )
        ),
        id=message_id,
        aria_busy=True if pending else None,
        data={CHAT_PENDING: ""} if pending else None,
        css=[_MESSAGE, *picked(_SIDES, side, "chat message side")],
    )
    if retry is not None and message_id is None:
        _refuse_without_id(root, "chat message with retry", "its Retry button is named by it")

    return root


def _retry(action: Action, button_id: str, content_id: str, label: str, /) -> Node:
    # the button reads as its text and then the message: its own content, then the bubble
    sent, written = split_data(action_attributes(action))
    return htmx.button(
        icon("rotate-ccw", size="small"),
        label,
        id=button_id,
        type="button",
        aria_labelledby=f"{button_id} {content_id}",
        css=button_styles("ghost", "small", False),
        data=written,
        **sent,
    )


def _refuse_without_id(element: Element, what: str, why: str, /) -> None:
    # inside a view the refusal is left to the view, which makes the item again with its own id
    # when the item is its root (see ``awaiting_id``)
    refusal: str = f"A {what} needs an id: {why} - give it one, or make it the root of a view"
    if not awaiting_id(element, refusal=refusal):
        raise MarkupError(refusal)


@adopts_id
def chat_step(
    title: str,
    *details: Child,
    description: str | None = None,
    status: ChatStatus | ChatPending | ChatApproval | None = None,
    at: datetime | None = None,
    id: str | Target | None = None,  # noqa: A002
) -> Node:
    """One action taken on the way to a reply: a row of a ``chat_log``, never a bubble.

    For a lookup, a search, a computation, a piece of reasoning - what happened before the answer,
    compact and muted, so it is told from a ``chat_message`` at a glance. It shows the ``title``,
    the ``description`` - muted, a summary of what the step was given, wrapped where it does not
    fit - the ``status`` and, when ``at`` is given, the time. The ``status`` is
    a ``ChatStatus``, as of a message (a failed step is told by its text, its ``tone`` - heavier,
    coloured - and the icon of the tone), a ``ChatPending``: the step is still going,
    ``aria-busy``, with the pending line (``Texts.chat_step_pending_text`` by default), or a
    ``ChatApproval``: the step waits for the reader to approve or reject it, written open with the
    question and the two buttons first in its body; it needs an ``id``, a ``MarkupError``
    otherwise.

    With ``details`` - any nodes: what the step was given, what it returned, a text of reasoning -
    the row is a native ``details`` whose ``summary`` is the row and whose body holds them, shut
    until it is opened; no script is needed. Without them the row is plain and cannot be opened.
    The summary has a chevron, a focus ring and a border at its start, which forced colors keep;
    the dots pulse under ``prefers-reduced-motion`` too. A step which a stream morphs keeps the
    open state the reader left it in, except a step waiting for approval, which is always open.
    """
    texts: Texts = state_of(Texts)
    pending: bool = isinstance(status, ChatPending)
    approval: ChatApproval | None = status if isinstance(status, ChatApproval) else None
    step_id: str | None = own_id(id, what="Chat step id")
    row: Sequence[Child] = [
        htmx.span(accessible_name(title, what="A chat step title"), css=_STEP_TITLE),
        (
            htmx.span(
                accessible_name(description, what="A chat step description"),
                css=_STEP_DESCRIPTION,
            )
            if description is not None
            else None
        ),
        _progress(status, texts.chat_step_pending_text),
        time_of(at) if at is not None else None,
    ]
    marks: Mapping[str, str] | None = (
        {CHAT_PENDING: ""} if pending else {CHAT_APPROVAL: ""} if approval is not None else None
    )
    if not details and approval is None:
        return htmx.div(
            *row,
            id=step_id,
            aria_busy=True if pending else None,
            data=marks,
            css=[_STEP, _STEP_HEAD, _STEP_PLAIN],
        )

    root: Element = htmx.details(
        htmx.summary(*row, css=[_STEP_HEAD, _STEP_SUMMARY]),
        htmx.div(
            None if approval is None else _approval(approval, texts),
            *details,
            css=_STEP_BODY,
        ),
        id=step_id,
        open=approval is not None,
        aria_busy=True if pending else None,
        data=marks,
        css=[_STEP, _STEP_DETAILS, *([] if approval is None else [_STEP_APPROVAL])],
    )
    if approval is not None and step_id is None:
        _refuse_without_id(
            root, "chat step waiting for approval", "the answer to its choice replaces it by it"
        )

    return root


def _approval(approval: ChatApproval, texts: Texts, /) -> Node:
    # the question and its buttons, the main action last
    return htmx.div(
        htmx.p(approval.prompt),
        form_actions(
            button(
                texts.chat_step_reject_label
                if approval.reject_label is None
                else approval.reject_label,
                approval.reject,
                variant="secondary",
                size="small",
                icon="x",
            ),
            button(
                texts.chat_step_approve_label
                if approval.approve_label is None
                else approval.approve_label,
                approval.approve,
                size="small",
                icon="check",
            ),
        ),
        css=_APPROVAL_PANEL,
    )


@adopts_id
def chat_notice(
    text: str,
    *,
    tone: Tone = "info",
    at: datetime | None = None,
    id: str | Target | None = None,  # noqa: A002
) -> Node:
    """One muted line across a ``chat_log``, for what is no message - earlier messages were
    shortened, someone joined.

    It is never a bubble. ``text`` is not empty; ``at`` is shown as a ``time`` after it and a dot,
    in the plain muted look. A ``tone`` other than ``info`` colours the line, makes it heavier and
    puts the icon of the tone before it, as the status of a message is, so say what happened in
    words - the colour is no more than a hint.
    """
    return htmx.p(
        htmx.span(
            None if tone == "info" else icon(tone, size="small"),
            accessible_name(text, what="A chat notice text"),
            (
                htmx.span(htmx.span("·", aria_hidden=True), time_of(at), css=_NOTICE_TIME)
                if at is not None
                else None
            ),
            css=_NOTICE_TEXT,
        ),
        id=own_id(id, what="Chat notice id"),
        css=styled(_NOTICE, _NOTICE_TONES, tone, "chat notice tone"),
    )


_STREAM_FAILED: Final = "paive.chat_stream.failed"


async def chat_stream(items: AsyncIterable[Node], /) -> AsyncGenerator[Node]:
    """The messages of an event stream which grows a reply in a ``chat_log``, from the current
    state of each of its items.

    Answer the request of a ``chat_composer`` with
    ``event_stream_response(ui.chat_stream(reply()))``, where ``reply`` yields a ``chat_message``,
    a ``chat_step`` or a ``chat_notice`` with an ``id`` each time one changes - all of it, as it
    is now. The first time an id is seen the item is sent as it is, and the request puts it where
    it puts its answer: the composer at the end of its ``target``. Each later item of that id is
    morphed over the one in the page (``outerMorph``): it changes in place, and what the reader
    holds in it - the focus, a selection, an opened step - stays. An element which places itself
    (a ``toast``, ``hx-swap-oob``) is passed on as ``update`` passes it. The ids seen are those of
    this call, and a later item is morphed over the element of its id wherever it is in the page:
    make the ids on the server, unique in the page and new for each reply (as with ``uuid4``),
    never from what a user typed.

    It is the answer of one finite request, the composer's: on a stream which reconnects
    (``chat_log(live_endpoint=...)``) a new connection would add the items it knows again, so a
    live feed yields new items only. Send a few changes a second at most - each change sends the
    whole item, so a reply of 20 kB sent in 200 changes is 3.5 MB; a change per paragraph or a
    pause between them is plenty. A reply is one open connection while it streams. When the reader
    presses Stop the request is aborted and ``items`` is cancelled where it waits - on a server
    which reports a closed connection by cancelling the response (ASGI spec below 2.4, as uvicorn
    does today); elsewhere it runs on until it next sends. Its cleanup must not await unshielded,
    as an ``await`` in its ``finally`` is cancelled again.

    An item which is no element with an id - a text, a fragment, an element without ``id`` - is a
    ``MarkupError``, as is a toast inside an item. That, or an exception of ``items``, ends the
    stream: it is recorded by its class only (``paive.chat_stream.failed``, never its message, which
    may quote the content), a ``chat_notice`` of ``Texts.chat_interrupted_text`` in the error tone
    is added to the log, so the failure shows also when no item was pending, and the stream ends
    as a finished one, with ``STREAM_END``, so the client sees no broken stream; the items left
    pending show they were interrupted (see ``ChatPending``). A cancellation is never caught.
    ``items`` is closed however the stream ends.
    """
    seen: MutableSet[str] = set()
    source: AsyncIterator[Node] = aiter(items)
    try:
        while True:
            try:
                message: Node = _streamed(await anext(source), seen)

            except StopAsyncIteration:
                return

            except Exception as exc:
                # the response is under way: only the stream can end. The cause is recorded by its
                # class - never its message, which may quote the content
                ctx.record_error(
                    event=_STREAM_FAILED,
                    attributes={"paive.error.type": type(exc).__name__},
                )
                break

            yield message

        # reached only when the stream failed: the log says so, whether an item was pending or not
        yield chat_notice(state_of(Texts).chat_interrupted_text, tone="error")

    finally:
        await close_source(source)


def _streamed(item: Node, seen: MutableSet[str], /) -> Node:
    # an item as it is the first time its id is seen, after that the partial morphing it in place
    if places_itself(item):
        return item

    if not isinstance(item, Element) or "id" not in item.parts()[1]:
        raise MarkupError(
            "chat_stream takes chat items with an id - a chat_message, chat_step or chat_notice "
            "given one"
        )

    identifier: str = selectable_id(str(item.parts()[1]["id"]), what="The id of a chat item")
    # made for the first one too: the partial refuses a toast inside an item, as the item would be
    # refused once it is placed again. A morph changes the item in place: it never fades
    placed: Node = partial(
        identifier, [item], "outerMorph", f"the chat item {identifier!r}", fade=None
    )
    if identifier in seen:
        return placed

    seen.add(identifier)
    return item


def _verified_files_name(value: str) -> str:
    # the name of the file input: the rule of the name of every control
    return check_identifier(value, what="The name of chat attachments")


def _verified_accept(value: Sequence[str] | None) -> Sequence[str] | None:
    verified_accept(value)
    return value


def _verified_max_size(value: int | None) -> int | None:
    verified_limit(value, "The max_size of chat attachments", 1)
    return value


def _verified_max_files(value: int | None) -> int | None:
    verified_limit(value, "The max_files of chat attachments", 1)
    return value


class ChatAttachments(State):
    """The files a ``chat_composer`` sends with the message - as the files of ``ui.drop_zone``.

    The limits follow the one rule of ``ui.drop_zone``: an ``accept`` which is not a list of
    extensions and types, or a ``max_size`` or ``max_files`` which is not a whole number of one or
    more, is a ``ValidationError`` when this is made, as is a ``name`` which is no name of a
    control. They are a help for the user and never a check: the server checks what it gets.

    Parameters
    ----------
    name : str
        The name of the form field of the files, ``attachments`` by default - by the rule of the
        name of every control: not empty, no whitespace or markup characters.
    accept : Sequence[str] | None
        The extensions and types of the files taken, as for ``ui.drop_zone``; ``None``, the
        default, takes any.
    max_size : int | None
        The size of one file in bytes, above zero; ``None``, the default, is no limit.
    max_files : int | None
        The number of files, one or more; ``None``, the default, is no limit. ``1`` holds one file,
        which a new choice replaces.
    attach_label : str | None
        The name of the button which chooses files; not empty when given. ``None``, the default, is
        ``Texts.chat_composer_attach_label``.
    """

    name: Annotated[str, Verifier(_verified_files_name)] = "attachments"
    accept: Annotated[Sequence[str] | None, Verifier(_verified_accept)] = None
    max_size: Annotated[int | None, Verifier(_verified_max_size)] = None
    max_files: Annotated[int | None, Verifier(_verified_max_files)] = None
    attach_label: Annotated[
        str | None, Verifier(named_or_none("The attach button of a chat composer"))
    ] = None


@names_control
def chat_composer(
    *,
    endpoint: Address,
    target: str | Target,
    name: str = "message",
    label: str | None = None,
    placeholder: str | None = None,
    send_label: str | None = None,
    stop_label: str | None = None,
    hint: str | None = None,
    error: str | None = None,
    id: str | Target | None = None,  # noqa: A002
    attachments: ChatAttachments | None = None,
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

    An answer may be an event stream - ``event_stream_response(ui.chat_stream(...))``, in the one
    request of the form. While it streams, the client script shows a Stop button
    (``stop_label``, ``Texts.chat_composer_stop_label`` by default) in place of Send, and Enter
    sends nothing - what is typed meanwhile stays in the area. Stop aborts the request (the server
    sees the connection close) and the items of the stream still pending show they were stopped
    (see ``ChatPending``). At the end of the stream Send is back, and the focus goes back to the
    area from Stop. A stream which placed no item - it failed or was stopped first, or had nothing
    to say - puts the sent text back, as a refusal does, since nothing of the message was shown.
    An answer which does not stream never shows Stop.

    ``id`` is the id of the text area, left to the field when not given; two composers in one
    page need one each, or their labels and hints point at the same control.

    With ``attachments`` (``ChatAttachments``) the message takes files: the form is sent as
    ``multipart/form-data`` - read it with ``read_multipart`` and a low ``limit``, as its whole
    body is held - and an attach button chooses the files, which the file input
    (``<area id>-attachments``) sends as ``attachments.name``. Without the script it is that file
    input. With it, the composer works as a ``ui.drop_zone``: the files held are chips above the
    actions, each with a button which removes it; files are also dropped anywhere on the composer
    or pasted into the text area - a paste which holds a text of its own is the text's, though it
    holds files too (cells of a spreadsheet come with a picture of them), while a text which is
    only the names of its files, one a line (what a file manager writes), is not; a file which
    breaks a limit is not taken and the reason is said in the error of the input
    (``<area id>-attachments-error``). The files a drop or a paste adds, and those put back, are
    told in a polite status by their names (``Texts.chat_composer_attached_text``). The size of a
    file held is written as the size of a ``ChatAttachment``, by the same steps, words and marks.
    The files are taken out of the composer with the text when the request is built, and put back
    as the text is when the send fails - only into a composer which holds none meanwhile. Enter
    sends a message with files and a blank text. The server decides what it accepts: the names
    and types of the files are those the browser sent, never to be trusted, and their sizes are
    known only once they are read.
    """
    texts: Texts = state_of(Texts)
    label = texts.chat_composer_label if label is None else label
    send_label = accessible_name(
        texts.chat_composer_send_label if send_label is None else send_label,
        what="The send button of a chat composer",
    )
    stop_label = accessible_name(
        texts.chat_composer_stop_label if stop_label is None else stop_label,
        what="The stop button of a chat composer",
    )
    area_id: str = field_id(id, name)
    # an answer of an error status is the composer's error, never a message of the log
    refusal: str = f"target:#{area_id}{ERROR_SUFFIX} swap:innerHTML"
    area: Node = unlabelled_text_area(
        label,
        name=name,
        rows=1,
        autogrow=True,
        id=area_id,
        placeholder=placeholder,
        hint=hint,
        error=error,
        error_slot=True,
    )
    buttons: Node = htmx.div(
        button(send_label, "submit"),
        button(stop_label, variant="secondary", data={CHAT_STOP: ""}),
        css=_COMPOSER_BUTTONS,
    )
    return form_answering(
        (
            htmx.div(area, form_actions(buttons, align="end"), css=_COMPOSER_ROW)
            if attachments is None
            else _attaching(area, buttons, attachments, f"{area_id}-attachments", texts)
        ),
        endpoint=endpoint,
        target=target_selector(target),
        swap="beforeend",
        data={CHAT_COMPOSER: ""},
        statuses={"4xx": refusal, "5xx": refusal},
        multipart=attachments is not None,
    )


def _attaching(
    area: Node, buttons: Node, attachments: ChatAttachments, files_id: str, texts: Texts, /
) -> Node:
    # the composer as the root of a drop zone (client/drop_zone.js): the files are dropped anywhere
    # on it; the chips of the files held come before the actions, so the order of the focus is the
    # order on the screen - the area, the remove buttons, the attach button, Send
    # not blank: the field of ``ChatAttachments`` and the text of ``Texts`` are both checked
    attach_label: str = (
        texts.chat_composer_attach_label
        if attachments.attach_label is None
        else attachments.attach_label
    )
    held: HeldFiles = held_files(
        files_id,
        name=attachments.name,
        accept=attachments.accept,
        max_size=attachments.max_size,
        max_files=attachments.max_files,
        files_css=CHIP_LOOK.files,
        item=chip_item(),
        input_css=VISUALLY_HIDDEN,
        described_by=described(files_id, hint=None, error=None, error_slot=True),
    )
    return htmx.div(
        area,
        held.files,
        field_notes(files_id, hint=None, error=None, error_slot=True),
        # where the files added by a drop or a paste, or put back, are told: there from the start
        # and empty, as a live region added later is not announced reliably
        htmx.span(role="status", data={DROP_ZONE_PART: DROP_ZONE_STATUS}, css=VISUALLY_HIDDEN),
        form_actions(
            # the label of the input, which the input is in: a click on it opens the choice of the
            # files, and the input, hidden, takes the focus and the keys
            htmx.label(
                icon("paperclip"),
                htmx.span(attach_label, css=VISUALLY_HIDDEN),
                held.input,
                title=attach_label,
                css=[*icon_button_styles("ghost", "medium"), _ATTACH],
            ),
            buttons,
            align="between",
        ),
        data={
            **held.data,
            DROP_ZONE_ADDED: client_template(
                texts.chat_composer_attached_text, frozenset({"names"})
            ),
        },
        css=_ATTACHING,
    )


def typing(text: str | None = None) -> Node:
    """A status that the other side is writing - three dots and ``text``, which is what is read.

    The dots pulse, under ``prefers-reduced-motion`` too: dots which stood still would look stuck.
    It has no id of its own: wrap it in an element of yours to take it out of the ``chat_log``
    when the message arrives.
    """
    texts: Texts = state_of(Texts)
    text = texts.typing_text if text is None else text
    return htmx.div(
        _dots(),
        htmx.span(text),
        role="status",
        css=_TYPING,
    )
