from collections.abc import (
    AsyncGenerator,
    AsyncIterable,
    AsyncIterator,
    Iterable,
    Iterator,
    Mapping,
    MutableSequence,
    MutableSet,
    Sequence,
)
from datetime import datetime
from typing import Annotated, Final, Literal

from haiway import State, Verifier, ctx

from paive._context import state_of
from paive._events import ON_READY, STREAM_END
from paive._hooks import (
    CHAT_APPROVAL,
    CHAT_COMPOSER,
    CHAT_EARLIER,
    CHAT_EARLIER_FAILED,
    CHAT_END,
    CHAT_FILLED,
    CHAT_INTERRUPTED,
    CHAT_LOG,
    CHAT_NEW,
    CHAT_NOT_RECEIVED,
    CHAT_NOT_SENT,
    CHAT_OWN,
    CHAT_PENDING,
    CHAT_PENDING_LINE,
    CHAT_RETRY,
    CHAT_STOP,
    CHAT_STOPPED,
    CHAT_STREAM,
    DROP_ZONE_ADDED,
    DROP_ZONE_PART,
    DROP_ZONE_STATUS,
    DROP_ZONE_TOO_LARGE_WORD,
    DROP_ZONE_TOO_MANY_WORD,
    DROP_ZONE_WRONG_TYPE_WORD,
    ERROR_SUFFIX,
    GLINT_SPARK,
    GLINT_STAR,
    HINT_SUFFIX,
    TYPING_WAVE,
)
from paive._moments import local_moment, today
from paive._routing import Address, address_for
from paive._streams import close_source
from paive._zones import utc_of
from paive.components._base import (
    CHEVRON_DOWN,
    CHEVRON_END,
    STATE_MOTION,
    SYNC_DROP,
    TEXT_STYLES,
    TONES,
    Action,
    Target,
    Tone,
    Variant,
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
    download_link,
    icon_button_styles,
    split_data,
)
from paive.components._drop_zone import (
    CHIP,
    CHIP_NAME,
    CHIPS,
    FILE_BUTTON,
    FILE_SIZE,
    HeldFiles,
    chip_item,
    dragged_over,
    held_files,
    refused_chip,
    refused_files,
    size_text,
    verified_limit,
)
from paive.components._fields import (
    FIELD_BARS,
    FIELD_FOCUS_TRANSITION,
    FIELD_LABEL_WHAT,
    FIELD_TRANSITION,
    described,
    error_note,
    field_id,
    hint_id,
    verified_accept,
)
from paive.components._forms import form_actions, form_answering
from paive.components._icons import IconName, drawn, icon
from paive.components._layout import VISUALLY_HIDDEN
from paive.components._markdown import markdown
from paive.formatting import day, time_of_day
from paive.markup import (
    Child,
    Element,
    Fragment,
    MarkupError,
    Node,
    Style,
    Styles,
    check_identifier,
    htmx,
    svg,
)
from paive.texts import Texts, client_template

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
# the content of a message whose markdown is still to come: an element, though nothing is in it
_NO_MARKDOWN: Final = markdown("")
# a message is as wide as its text, up to a share of the log, and its words wrap where they must;
# its column is never wider than the message, so the name of a long file is cut short
_MESSAGE: Final = htmx.style(
    display="grid",
    grid_template_columns="minmax(0, 1fr)",
    gap="0.25rem",
    min_width=0,
    max_width="min(520px, 85%)",
    # a part at the end of its column is as wide as its words, however long, without a limit
    when={" > *": {"max-width": "100%"}},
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
# a status which is not plain (a failure, a warning) takes the colour of its tone and is heavier
# (500, a step above the text around it), with the icon of its tone before it, so it is not told by
# the colour alone; a notice of a tone is coloured and weighted alike
_TONED: Final[Mapping[Tone, Style | None]] = {
    tone: htmx.style(color=paint.color, font_weight=500) if paint else None
    for tone, (_, paint) in TONES.items()
}
_STATUS: Final = htmx.style(
    TEXT_STYLES["paragraph-small"],
    color="var(--pv-muted)",
    when={" > svg": {"width": "0.875rem", "height": "0.875rem", "margin-inline-end": "0.25rem"}},
)
# the status of a message with its Retry button
_STATUS_ROW: Final = htmx.style(
    display="flex",
    flex_wrap="wrap",
    align_items="center",
    gap="0.25rem 0.5rem",
)
# the accent of a mark on the log: the lighter one in the dark scheme, where the fill of the accent
# is too dim to be seen
_ACCENT_MARK: Final = "light-dark(var(--pv-accent), var(--pv-accent-fg))"
# a step which waits for the reader: the accent rail and status, and the panel of the question
_WAITING: Final = htmx.style(color="var(--pv-accent-fg)", font_weight=500)
_STEP_APPROVAL: Final = htmx.style(border_inline_start_color=_ACCENT_MARK)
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
# a wave runs along the dots, each fading from 30% to full and back, 0.16s after the one before;
# under reduced motion it is slower and softer (from 60%), and never stopped - ``TYPING_WAVE`` reads
# the low point from ``--typing-low``. In forced colors the dots take a colour of the system, as a
# background is lost
_TYPING_DOT: Final = htmx.style(
    width="0.25rem",
    height="0.25rem",
    background="var(--pv-border-strong)",
    border_radius="50%",
    animation=f"{TYPING_WAVE} 1.2s ease-in-out infinite",
    when={
        ":nth-child(2)": {"animation-delay": "0.16s"},
        ":nth-child(3)": {"animation-delay": "0.32s"},
    },
    media={
        "(prefers-reduced-motion: reduce)": {"animation-duration": "2.4s", "--typing-low": "0.6"},
        "(forced-colors: active)": {"forced-color-adjust": "none", "background": "GrayText"},
    },
)
# a step of the work behind a reply is a compact, muted row with a rail at its start - no bubble,
# no fill; the rail is a border, which forced colors keep, and the row stands 2px from it. A full
# log does not squeeze it: its least height would let it, and the lines of its words fall out of it
_STEP: Final = htmx.style(
    TEXT_STYLES["paragraph-small"],
    flex="none",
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
            "transform": CHEVRON_END,
        },
        ":hover": {"background": "var(--pv-fill-ghost-hover)"},
        ":focus-visible": focus_ring(-2),
    },
)
_STEP_DETAILS: Final = htmx.style(when={"[open] > summary::before": {"transform": CHEVRON_DOWN}})
# what a step was given and returned: code in it is small, in the full colour of a text
_STEP_BODY: Final = htmx.style(
    display="grid",
    gap="0.4rem",
    min_width=0,
    padding="0.25rem 0 0.25rem 1.75rem",
    when={
        " > :first-child": {"margin-top": 0},
        " > :last-child": {"margin-bottom": 0},
        " pre": {
            **TEXT_STYLES["code-small"],
            "line-height": "calc(18 / 12)",
            "color": "var(--pv-text)",
        },
    },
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
    gap="0.75rem",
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
    when={" > svg": {"width": "0.875rem", "height": "0.875rem"}},
)
_NOTICE_TIME: Final = htmx.style(
    display="inline-flex",
    gap="0.25rem",
    color="var(--pv-muted)",
    font_weight=400,
)
_NOTICE_TONES: Final[Mapping[Tone, Style | None]] = {**_TONED, "info": _NOTICE_INFO}
# the empty state of a log: centred in it, shown only while nothing follows it - the log has no
# item (the button of new messages stands before it while it is hidden). Each time it appears its
# star glints: it grows past its size and settles, while two small sparks flash beside it, 0.2s and
# 0.5s later; all of it in times of ``--pv-duration-slow`` (1.4s is 2.8 times its 0.5s), which is 0s
# under reduced motion, so the star just stands there
_EMPTY: Final = htmx.style(
    display="flex",
    flex_direction="column",
    align_items="center",
    gap="0.25rem",
    margin="auto",
    text_align="center",
    when={":not(:last-child)": {"display": "none"}},
)
_GLINT_TIME: Final = "calc(var(--pv-duration-slow) * 2.8)"
_GLINT: Final = htmx.style(
    position="relative",
    display="grid",
    place_items="center",
    width="1.5rem",
    height="1.5rem",
    color=_ACCENT_MARK,
    when={" > svg": {"animation": f"{GLINT_STAR} {_GLINT_TIME} ease-out"}},
)
# a spark is a star of four points cut out of a square of the light accent; it is shown only while
# it flashes
_SPARK: Final = htmx.style(
    position="absolute",
    opacity=0,
    background="color-mix(in srgb, var(--pv-accent) 55%, var(--pv-surface))",
    clip_path="polygon(50% 0, 61% 39%, 100% 50%, 61% 61%, 50% 100%, 39% 61%, 0 50%, 39% 39%)",
    animation=f"{GLINT_SPARK} {_GLINT_TIME} ease-out calc(var(--pv-duration-slow) * 0.4) both",
)
_SPARK_LATE: Final = htmx.style(
    width="0.5rem",
    height="0.5rem",
    bottom="-0.375rem",
    inset_inline_start="-0.75rem",
    animation_delay="var(--pv-duration-slow)",
)
_SPARK_EARLY: Final = htmx.style(
    width="0.625rem", height="0.625rem", top="-0.5rem", inset_inline_end="-0.625rem"
)
_EMPTY_TITLE: Final = htmx.style(
    {**TEXT_STYLES["heading-small"], "font-weight": 500},
    margin="0.25rem 0 0",
    color="var(--pv-text)",
)
_EMPTY_DESCRIPTION: Final = htmx.style(
    TEXT_STYLES["paragraph-medium"], margin=0, color="var(--pv-muted)"
)
# the first item of a log while earlier messages are left to load: the typing dots and the words,
# centred - or, once a load failed (``CHAT_EARLIER_FAILED``, until the next one begins), the words
# which say so in their place
_EARLIER_FAILED: Final = f"[data-{CHAT_EARLIER}={CHAT_EARLIER_FAILED}]"
_EARLIER: Final = htmx.style(
    display="flex",
    justify_content="center",
    flex="none",
    when={
        f"{_EARLIER_FAILED} > :first-child": {"display": "none"},
        f":not({_EARLIER_FAILED}) > :last-child": {"display": "none"},
    },
)
# the button of new messages: it floats over the messages 1rem above the bottom of the log - the
# padding of the log, which a sticky box keeps off by itself - centred, on the surface with an edge
# (no shadow); it stands after the items, as the client script keeps it there, so it takes a place
# of its own only at their end. The fill under the pointer and pressed
# lies over the surface
_NEW: Final = htmx.style(
    {**TEXT_STYLES["paragraph-small"], "font-weight": 500},
    position="sticky",
    bottom=0,
    z_index=1,
    align_self="center",
    display="inline-flex",
    flex="none",
    align_items="center",
    gap="0.25rem",
    box_sizing="border-box",
    height="1.5rem",
    min_height="24px",
    padding="0 calc(0.5rem - 1px)",
    font_family="inherit",
    color="var(--pv-text)",
    white_space="nowrap",
    cursor="pointer",
    background_color="var(--pv-surface)",
    border="1px solid var(--pv-border)",
    border_radius="var(--pv-radius)",
    transition=STATE_MOTION,
    when={
        "[hidden]": {"display": "none"},
        ":hover": {"background-image": "linear-gradient(var(--pv-fill-ghost-hover) 0 0)"},
        ":active": {"background-image": "linear-gradient(var(--pv-fill-ghost-pressed) 0 0)"},
        ":focus-visible": focus_ring(2),
    },
)
# a conversation which takes no message: a bar of the page fill with a lock and the reason, as wide
# and as high as the field of a composer; the edge is transparent, which forced colors draw
_CLOSED: Final = htmx.style(
    TEXT_STYLES["paragraph-medium"],
    display="flex",
    align_items="center",
    gap="0.5rem",
    box_sizing="border-box",
    max_width="45rem",
    min_height="2.5rem",
    margin=0,
    padding="calc(0.5rem - 1px) calc(0.75rem - 1px)",
    color="var(--pv-muted)",
    background="var(--pv-bg)",
    border="1px solid transparent",
    border_radius="var(--pv-radius)",
)
# a composer: one row of the field and the buttons, at most 720 wide, and under it the errors, the
# hint and the keys while the field holds something (``CHAT_FILLED``, which the client script
# writes on the form); the hints are not shown while an error is, which is written before them for
# that. An error while empty is out of the flow, so it takes no row and no gap (and stays in the
# tree of accessibility). A composer which takes files is the root of a drop zone, which shows the
# files dragged over it. Its column is never wider than the composer, so the name of a long file is
# cut short. The keys are "<area id>-keys", as the hint is "<area id>-hint"
_KEYS_SUFFIX: Final = "-keys"
_COMPOSER: Final = htmx.style(
    display="grid",
    grid_template_columns="minmax(0, 1fr)",
    gap="0.25rem",
    max_width="45rem",
    border_radius="var(--pv-radius)",
    when={
        **dragged_over({"outline": "2px dashed var(--pv-focus)", "outline-offset": "4px"}),
        " > [role=alert]:empty": {"position": "absolute"},
        f' > [role=alert]:not(:empty) ~ [id$="{HINT_SUFFIX}"]': {"display": "none"},
        f' > [role=alert]:not(:empty) ~ [id$="{_KEYS_SUFFIX}"]': {"display": "none"},
    },
)
_HINT: Final = htmx.style(TEXT_STYLES["paragraph-small"], color="var(--pv-muted)")
_HINT_AT_REST: Final = htmx.style(when={f":is([data-{CHAT_FILLED}] *)": {"display": "none"}})
_HINT_FILLED: Final = htmx.style(when={f":not([data-{CHAT_FILLED}] *)": {"display": "none"}})
# the field and the buttons 8 apart, the buttons kept at the bottom of the row as the field grows
_COMPOSER_ROW: Final = htmx.style(display="flex", align_items="flex-end", gap="0.5rem")
# the field: a box of 40 high at least, filled, with no visible edge (the edge is transparent, which
# forced colors draw), holding the files above the line of its text. Its focus and its error are
# the bars of a field box at its bottom, by the text area in it; the outline of the focus is
# transparent, drawn only in forced colors
_COMPOSER_BOX: Final = htmx.style(
    FIELD_BARS,
    display="flex",
    flex="1 1 auto",
    flex_direction="column",
    justify_content="center",
    gap="0.375rem",
    box_sizing="border-box",
    min_width=0,
    min_height="2.5rem",
    padding="calc(0.5rem - 1px) calc(0.75rem - 1px)",
    background_color="var(--pv-surface-2)",
    border="1px solid transparent",
    border_radius="var(--pv-radius)",
    transition=FIELD_TRANSITION,
    when={
        ":hover": {"background-color": "var(--pv-fill-hover)"},
        ':has(textarea[aria-invalid="true"])': {"--bar-error": "100%"},
        ":has(textarea:focus-visible)": {
            "outline": "2px solid transparent",
            "outline-offset": "-2px",
            "--bar-focus": "100%",
            "transition": FIELD_FOCUS_TRANSITION,
        },
    },
)
# the field of a composer which takes files: the attach button 4 from its start, and the files
# lined up with the text after it
_COMPOSER_BOX_FILES: Final = htmx.style(
    padding_inline_start="calc(0.25rem - 1px)", when={" > ul": {"margin-inline-start": "0.5rem"}}
)
# the line of the text: the attach button, 8 before the text, at the bottom of the line
_COMPOSER_LINE: Final = htmx.style(
    display="flex", align_items="flex-end", gap="0.5rem", min_width=0
)
# the text area of a composer: no box of its own, 14/20, which grows with its text to 8 lines and
# then scrolls; the field shows its focus
_COMPOSER_TEXT: Final = htmx.style(
    TEXT_STYLES["paragraph-medium"],
    flex="1 1 auto",
    min_width=0,
    min_height="1.25rem",
    max_height="10rem",
    margin=0,
    padding=0,
    field_sizing="content",
    font_family="inherit",
    color="var(--pv-text)",
    background="transparent",
    border="none",
    outline="none",
    resize="none",
    when={"::placeholder": {"color": "var(--pv-muted)", "opacity": 1}},
)
# the attach button is the label of the file input in it, which is hidden: it shows the focus of
# the input, and is quiet while the input takes no files (a message with files is being sent)
_ATTACH: Final = htmx.style(
    margin_bottom="-2px",
    when={
        ":has(input:focus-visible)": focus_ring(2),
        ":has(input:disabled)": {
            "color": "var(--pv-text-disabled)",
            "background": "transparent",
            "cursor": "not-allowed",
        },
    },
)
# Send and Stop of a composer: Stop is shown, and Send hidden, while the client script marks them
# streaming (``CHAT_STREAM``). Both are 40 high and 88 wide, so the row does not move when one takes
# the place of the other. Send is never disabled: it is quiet (secondary) while the field is empty,
# and takes the look of the primary button while it holds a text or files (``CHAT_FILLED``)
_FILLED_SEND: Final = f":is([data-{CHAT_FILLED}] *) > [type=submit]"
_COMPOSER_BUTTONS: Final = htmx.style(
    display="contents",
    when={
        f":not([data-{CHAT_STREAM}]) > [data-{CHAT_STOP}]": {"display": "none"},
        f"[data-{CHAT_STREAM}] > [type=submit]": {"display": "none"},
        " > button": {"flex": "none", "height": "2.5rem", "min-width": "5.5rem"},
        _FILLED_SEND: {"color": "var(--pv-accent-text)", "background": "var(--pv-accent)"},
        f"{_FILLED_SEND}:not([disabled]):hover": {"background": "var(--pv-accent-hover)"},
        f"{_FILLED_SEND}:not([disabled]):active": {
            "background": "color-mix(in srgb, var(--pv-accent-hover), black 23%)"
        },
    },
)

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
    # after the bases of a status and of a notice, which they change
    (style for style in _TONED.values() if style is not None),
    _NOTICE_TEXT,
    _NOTICE_TIME,
    _EMPTY,
    _GLINT,
    _SPARK,
    _SPARK_LATE,
    _SPARK_EARLY,
    _EMPTY_TITLE,
    _EMPTY_DESCRIPTION,
    _EARLIER,
    _NEW,
    _CLOSED,
    _COMPOSER,
    _HINT,
    _HINT_AT_REST,
    _HINT_FILLED,
    _COMPOSER_ROW,
    _COMPOSER_BOX,
    _COMPOSER_BOX_FILES,
    _COMPOSER_LINE,
    _COMPOSER_TEXT,
    _ATTACH,
    _COMPOSER_BUTTONS,
)


class ChatEmpty(State):
    """What an empty ``chat_log`` shows: a spark, a title and one muted line, centred.

    Parameters
    ----------
    title : str
        Who or what the conversation is with - the name of an agent, a team; not empty.
    description : str | None
        One line of what it can help with, or how to start; not empty when given. ``None``, the
        default, shows none.
    """

    title: Annotated[str, Verifier(named("The title of an empty chat"))]
    description: Annotated[
        str | None, Verifier(named_or_none("The description of an empty chat"))
    ] = None


# the star of four points of an empty log and the square of Stop: smaller than the icons of
# ``ui.icon``, drawn for the chat alone
_STAR_MARK: Final = drawn(
    svg.path(d="M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9z"), size="large"
)
_STOP_MARK: Final = drawn(svg.rect(x=7, y=7, width=10, height=10, rx=1.5), size="small")


def _empty(empty: ChatEmpty, /) -> Node:
    # the spark is decoration: the title says who the conversation is with
    return htmx.div(
        htmx.span(
            _STAR_MARK,
            htmx.span(css=[_SPARK, _SPARK_EARLY]),
            htmx.span(css=[_SPARK, _SPARK_LATE]),
            aria_hidden=True,
            css=_GLINT,
        ),
        htmx.p(empty.title, css=_EMPTY_TITLE),
        None if empty.description is None else htmx.p(empty.description, css=_EMPTY_DESCRIPTION),
        css=_EMPTY,
    )


def chat_log(
    *messages: Child,
    label: str,
    id: str | Target,  # noqa: A002
    live_endpoint: Address | None = None,
    empty: ChatEmpty | None = None,
) -> Node:
    """The conversation: ``chat_message``, ``chat_step`` and ``chat_notice`` items one under
    another, in a scrolling, named log.

    It is a ``role="log"`` region, which assistive technology reads new messages of politely, and
    focusable, as any region which scrolls has to be. Add messages with htmx into it - the
    ``target`` of ``chat_composer`` and of any request or poll answering with ``chat_message``s,
    swapped ``beforeend``. The client script (by ``CHAT_LOG``) shows the end of the log when it
    first appears and keeps it in view as messages arrive - only while the reader is at the end: one
    who scrolled up to read is left there, and a small button floating at the bottom of the log
    says how many messages arrived meanwhile (``Texts.chat_log_new_text``, ``New messages:
    {count}``) - the messages added at its end (``beforeend``), not those which change in place;
    the log does not read the button out as one of its messages. It goes to the end, which also
    hides it. A message the reader sends with a ``chat_composer`` takes the log to its end
    first, so it and its answer are followed. Smooth scrolling is left out for
    ``prefers-reduced-motion``. ``id`` is the id of the log, or the ``Target`` which holds it,
    checked by the one rule of ids (``selectable_id``).

    With ``empty`` (``ChatEmpty``) the log shows a spark, the title and the description, centred,
    while it holds no item - by its style alone, so it goes as the first message arrives and comes
    back when the last one is taken out. The spark glints each time the state appears, for a time
    of the motion tokens, so never under ``prefers-reduced-motion``.

    A first item ``chat_earlier`` loads the earlier messages of the conversation when the reader
    scrolls up to it; the log does not read them out as they go in.

    With ``live_endpoint`` the log connects to a server-sent event stream at that address once the
    page is ready, and puts what each message holds at its end - a ``chat_message``, a
    ``chat_step`` or a ``chat_notice``, or several of them. The log is the live region which reads
    them, so nothing else announces them. A finite stream ends with ``STREAM_END`` and the log
    closes it; otherwise the extension connects again when the stream is lost.
    """
    live_address: str | None = None if live_endpoint is None else address_for(live_endpoint, "get")
    return htmx.div(
        # filled and shown by the client script, which puts it after the items while it shows and
        # back before them when it hides - the empty state shows while nothing follows it. It is no
        # message: the log does not read it out as it shows and counts (``aria-live`` off)
        htmx.button(
            icon("arrow-down", size="small"),
            htmx.span(),
            type="button",
            hidden=True,
            aria_live="off",
            data={
                CHAT_NEW: client_template(
                    state_of(Texts).chat_log_new_text, frozenset({"count"}), required={"count"}
                )
            },
            css=_NEW,
        ),
        None if empty is None else _empty(empty),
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


def chat_earlier(*, endpoint: Address, loading: str | None = None) -> Node:
    """The first item of a ``chat_log`` while the conversation has earlier messages to show.

    It shows the typing dots and ``loading`` (``Texts.chat_earlier_loading`` by default, "Loading
    earlier messages") and asks ``endpoint`` for those messages as soon as it is scrolled
    into view; the answer takes its place (``outerHTML``): the earlier messages, first another
    ``chat_earlier`` while more remain. ``endpoint`` is an address - a path, or a handler or
    ``Endpoint`` resolved through the ``routing()`` middleware - answered for ``GET`` with a
    fragment. The client script marks the log ``aria-busy`` meanwhile and keeps the messages the
    reader sees where they are, as the earlier ones go in above them. A load which fails - no
    answer, or an error which swaps nothing in its place (the toast of ``refusal``) - is said by
    ``Texts.chat_earlier_failed`` in place of the dots and ``loading``, and asked again the next
    time the item is scrolled into view.
    """
    return htmx.div(
        htmx.span(
            _dots(),
            htmx.span(
                state_of(Texts).chat_earlier_loading
                if loading is None
                else accessible_name(loading, what="The loading text of chat_earlier")
            ),
            css=_TYPING,
        ),
        htmx.span(state_of(Texts).chat_earlier_failed, css=_TYPING),
        data={CHAT_EARLIER: ""},
        css=_EARLIER,
        hx_get=address_for(endpoint, "get"),
        # each time it comes into view, so a load which failed is tried again; one at a time
        hx_trigger="intersect",
        hx_sync=SYNC_DROP,
        hx_swap="outerHTML",
    )


@adopts_id
def chat_closed(text: str, *, id: str | Target | None = None) -> Node:  # noqa: A002
    """The bar in place of a ``chat_composer`` of a conversation which takes no message.

    A lock and ``text``, the reason in words - closed, or not permitted; not empty. It is read only:
    no field and no button, and no disabled one, so the reason is text which is read and has the
    contrast of text.
    """
    return htmx.p(
        icon("lock", size="small"),
        accessible_name(text, what="A chat closed text"),
        id=own_id(id, what="Chat closed id"),
        css=_CLOSED,
    )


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

    text: Annotated[str, Verifier(named("The text of a status"))]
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
    the approval. While the request of one button runs the other sends nothing, but a page sends
    what it likes: the handlers refuse a decision on a step which was decided already. The client
    script gives the focus to the summary of the step which took its place, so it is not lost with
    the button; a step without details takes it itself.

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

    prompt: Annotated[str, Verifier(named("The prompt of a chat approval"))]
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
        css=styled(_STATUS, _TONED, tone, "chat status tone"),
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


def _attachments(attachments: Sequence[ChatAttachment], /) -> Node:
    if not attachments:
        return None

    texts: Texts = state_of(Texts)
    chips: MutableSequence[Node] = []
    for attachment in attachments:
        saved: Node = None
        if attachment.endpoint is not None:
            label: str = texts.chat_attachment_download_label.format(name=attachment.name)
            saved = download_link(
                icon("download", size="small"),
                endpoint=attachment.endpoint,
                name=label,
                css=FILE_BUTTON,
            )

        chips.append(
            htmx.li(
                icon("file", size="small"),
                htmx.span(attachment.name, title=attachment.name, css=CHIP_NAME),
                (
                    None
                    if attachment.size is None
                    else htmx.span(size_text(attachment.size), css=FILE_SIZE)
                ),
                saved,
                css=CHIP,
            )
        )

    return htmx.ul(*chips, css=CHIPS)


def _time(at: datetime, /) -> Node:
    # the time of day of an item of today, on the clock of the ``Formats``, after its date else; the
    # moment in full, in UTC, is its ``datetime``, as ``time_of`` writes it
    local: datetime = local_moment(at)
    clock: str = time_of_day(local.time())
    return htmx.time(
        clock if local.date() == today() else f"{day(local)} {clock}",
        datetime=utc_of(at).isoformat(timespec="seconds"),
    )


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
    written; send it again when it is done. Without content, ``ui.markdown("")`` included, a message
    with a status has no bubble, only the line or the text of the status.

    The time of an item of today is its time of day (``14:01``), of any other day its date and time
    (``2026-12-12 14:01``), by the time zone and the conventions of the ``Formats``; the zone is
    not written, and the moment in full is in the ``datetime`` of the ``time``. What today is is
    decided as the item is written: one still shown on the next day keeps its text until the page
    is loaded again.

    ``attachments`` are the files the message carries (``ChatAttachment``), a row of chips under
    the bubble: the name, the size and, when the file can be saved, a button which saves it. A
    message with attachments may have no content (``None``, or anything which renders nothing):
    it shows the chips alone, without a bubble.

    With ``retry`` a small Retry button (``Texts.chat_message_retry_label``) follows the status:
    for a message which failed, it sends the request of the ``Action``, whose handler answers with
    ``update`` of the message by its id. The button is named by its text and the start of the
    message - its first words, about 40 characters, cut with an ellipsis; the names of its files
    where it has no bubble - so two of them are told apart. The message then needs an ``id``, and
    a status which is not ``ChatPending`` (a message still being written has not failed), a
    ``MarkupError`` otherwise.
    """
    texts: Texts = state_of(Texts)
    pending: bool = isinstance(status, ChatPending)
    if pending and retry is not None:
        raise MarkupError(
            "A pending chat message cannot have retry: it is still being written, so it has not"
            " failed - send it again with its status once it is done"
        )

    message_id: str | None = own_id(id, what="Chat message id")
    empty: bool = is_empty(content) or content == _NO_MARKDOWN
    bubbled: bool = not empty or (status is None and not attachments)
    progress: Node | None = _progress(status, texts.typing_text)
    root: Element = htmx.article(
        htmx.div(
            htmx.strong(author),
            _time(at) if at is not None else None,
            css=_MESSAGE_META,
        ),
        (
            htmx.div(
                content,
                css=[
                    _BUBBLE,
                    *picked(_BUBBLE_SIDES, side, "chat message side"),
                    *([_BUBBLE_TEXT] if isinstance(content, str) else []),
                    *(
                        ([_CARET_TEXT] if isinstance(content, str) else [_CARET_BLOCKS])
                        if pending and not empty
                        else []
                    ),
                ],
            )
            if bubbled
            else None
        ),
        _attachments(attachments),
        (
            progress
            if retry is None or message_id is None
            else htmx.div(
                progress,
                _retry(
                    retry,
                    message_id,
                    texts.chat_message_retry_label,
                    _start(
                        _words(content)
                        if bubbled
                        else (word for item in attachments for word in item.name.split())
                    ),
                ),
                css=_STATUS_ROW,
            )
        ),
        id=message_id,
        aria_busy=True if pending else None,
        data={
            **({CHAT_OWN: ""} if side == "outgoing" else {}),
            **({CHAT_PENDING: ""} if pending else {}),
        },
        css=[_MESSAGE, *picked(_SIDES, side, "chat message side")],
    )
    if retry is not None and message_id is None:
        _refuse_without_id(root, "chat message with retry", "its Retry button is named by it")

    return root


# the characters of the start of a message which name its Retry button with the text of the button
_RETRY_START: Final = 40


def _words(content: Child, /) -> Iterator[str]:
    # the words a reader sees in ``content``, in order: what is hidden, scripts, styles, templates,
    # comments and trusted markup (of ``htmx.unsafe``, inside the library) are left out
    match content:
        case str():
            yield from content.split()

        case int():
            yield str(content)

        case Fragment():
            yield from _words(content.children)

        case Element():
            tag, attributes, children = content.parts()
            if (
                tag not in ("script", "style", "template")
                and attributes.get("hidden") is not True
                and attributes.get("aria-hidden") not in (True, "true")
            ):
                yield from _words(children)

        case Sequence():
            for child in content:
                yield from _words(child)

        case _:  # nothing, a comment or trusted markup
            return


def _start(words: Iterable[str], /) -> str:
    # the first words, to ``_RETRY_START`` characters: a longer text is cut after its last whole
    # word in them (or inside a word longer than them), and ends in an ellipsis
    text: str = ""
    for word in words:
        joined: str = f"{text} {word}" if text else word
        if len(joined) > _RETRY_START:
            return f"{text or word[:_RETRY_START]}…"

        text = joined

    return text


def _retry(action: Action, message_id: str, label: str, start: str, /) -> Node:
    # the button shows its text and is named by it and the start of its message, which follows the
    # text as the words of two elements named together would
    sent, written = split_data(action_attributes(action, data={CHAT_RETRY: message_id}))
    return htmx.button(
        icon("rotate-ccw", size="small"),
        label,
        type="button",
        aria_label=f"{label} {start}" if start else None,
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
    fit - the ``status`` and, when ``at`` is given, the time, as of a message. The ``status`` is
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
        _time(at) if at is not None else None,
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


# the requests of the two buttons of an approval are synchronized on the step: one decision is
# sent, the other button is dropped while it runs
_DECIDING: Final = f"closest [data-{CHAT_APPROVAL}]:drop"


def _decision(label: str, action: Action, variant: Variant, icon_name: IconName, /) -> Node:
    attributes = action_attributes(action)
    attributes["hx_sync"] = _DECIDING
    sent, written = split_data(attributes)
    return htmx.button(
        icon(icon_name, size="small"),
        label,
        type="button",
        css=button_styles(variant, "small", False),
        data=written,
        **sent,
    )


def _approval(approval: ChatApproval, texts: Texts, /) -> Node:
    # the question and its buttons, the main action last
    return htmx.div(
        htmx.p(approval.prompt),
        form_actions(
            _decision(
                texts.chat_step_reject_label
                if approval.reject_label is None
                else approval.reject_label,
                approval.reject,
                "secondary",
                "x",
            ),
            _decision(
                texts.chat_step_approve_label
                if approval.approve_label is None
                else approval.approve_label,
                approval.approve,
                "primary",
                "check",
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
    as of a message, in the plain muted look. A ``tone`` other than ``info`` colours the line, makes
    it heavier and puts the icon of the tone before it, as the status of a message is, so say what
    happened in words - the colour is no more than a hint.
    """
    return htmx.p(
        htmx.span(
            None if tone == "info" else icon(tone, size="small"),
            accessible_name(text, what="A chat notice text"),
            (
                htmx.span(htmx.span("·", aria_hidden=True), _time(at), css=_NOTICE_TIME)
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
        f"#{identifier}", [item], "outerMorph", f"the chat item {identifier!r}", fade=None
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
    autofocus: bool = False,
    send_label: str | None = None,
    stop_label: str | None = None,
    hint: str | None = None,
    error: str | None = None,
    id: str | Target | None = None,  # noqa: A002
    attachments: ChatAttachments | None = None,
) -> Node:
    """The form which sends a message: one row of a field and a ``Send`` button.

    The ``endpoint`` is an address - a path, or a handler or ``Endpoint`` resolved through the
    ``routing()`` middleware.

    The field is a growing text area (to eight lines, then it scrolls) in a filled box with the bar
    of a field at its bottom for the focus and an error; the ``label`` names it and is not shown,
    the ``placeholder`` says what to write. Send stands outside the field, 40 high and 88 wide,
    and is never disabled: it is quiet (secondary) while the field is empty and turns primary while
    it holds a text or files (the client script marks the form by ``CHAT_FILLED``). A blank text
    with no files is not sent: the client script cancels it before any request, whether by Send
    or by Enter. Under the field the ``hint`` is shown at rest - what the field takes - and, while
    the field holds a text or files, ``Texts.chat_composer_keys_text`` ("Enter sends, Shift+Enter
    adds a line") in its place; the area is described by both. An error replaces them.
    With ``autofocus`` the text area takes the focus when its page opens (the browser) or when the
    composer is swapped in (the client script), as the ``autofocus`` of a ``field`` does; it is
    off by default, as a field which takes the focus of itself makes a screen reader start at it
    instead of at the top of the page.

    The message is posted to ``endpoint`` as ``name`` and the answer - the new ``chat_message``s -
    is put at the end of ``target`` - a CSS selector such as ``"#chat"``, or the ``Target`` of the
    ``chat_log``. The client script (by ``CHAT_COMPOSER``) clears the text area as soon as the
    request is built, so the next message is typed while the answer is on its way and the first one
    is not sent again with it; the focus stays in the area. The form is not a ``reset`` one: the
    text is not cleared by the answer. The client script also sends on Enter and lets Shift+Enter
    write a new line, except while an input method is composing a character.

    The server refuses what it does not accept. A refusal is answered with a ``4xx`` status and the
    text of the error as the body, for instance
    ``fragment_response(htmx.fragment("Write a message first."), status_code=422)``. The body of
    any answer of a ``4xx`` or ``5xx`` status is put into the error of the text area
    (``hx-status:4xx`` and ``hx-status:5xx``, ``innerHTML``)
    - never into ``target``, so nothing is added to the log, and never over the text area, so the
    text typed stays. The composer always writes that element, empty
    (``<area id>-error``, a ``role="alert"`` the area is described by), and ``error`` is its text
    from the start, with ``aria-invalid``.
    The client script marks the area ``aria-invalid`` after such an answer and, after a ``2xx``,
    empties the element and removes the mark; the focus stays in the area. A send which got no
    answer at all (the connection failed, or the request timed out) says so there:
    ``Texts.chat_composer_not_sent_text`` ("Not sent. Check the connection and try again."), with
    the mark. One whose answer began and broke off, which the server may have taken, says
    ``Texts.chat_composer_not_received_text`` ("The answer was not received. Check whether the
    message was sent."). A failed send (any answer but a ``2xx``, one which broke off, or none)
    gives the message back whole, its text with the caret at its end and its files, only into a
    composer which is still empty: once anything was typed or attached meanwhile, that is left
    alone and neither the old text nor the old files come back. An out-of-band element of a refusal
    is processed as in any answer, so a ``toast`` can come with it, as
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
    to say - gives the message back, as a refusal does, since nothing of it was shown. A stream
    which broke off before any message arrived, or after only the reader's own (``outgoing``) one,
    says ``Texts.chat_composer_not_received_text``; in the second case the composer stays empty, as
    the message is in the log. ``event_stream_response`` ends a stream with ``STREAM_END``: one
    which ends without it, and was not stopped, cancelled or replaced, is taken for a broken one.
    An answer which does not stream never shows Stop.

    ``id`` is the id of the text area, left to the field when not given; two composers in one
    page need one each, or their labels and hints point at the same control. A conversation
    which takes no message shows a ``chat_closed`` in place of the composer.

    With ``attachments`` (``ChatAttachments``) the message takes files: the form is sent as
    ``multipart/form-data`` - read it with ``read_multipart`` and a low ``limit``, as its whole
    body is held - and an attach button inside the field, before the text, chooses the files, which
    the file input (``<area id>-attachments``) sends as ``attachments.name``. Without the script it
    is that file input. With it, the composer works as a ``ui.drop_zone``: the files held are chips
    inside the field above the text, each with a button which removes it; files are also dropped
    anywhere on the composer or pasted into the text area - a paste which holds a text of its own
    is the text's, though it holds files too (cells of a spreadsheet come with a picture of them),
    while a text which is only the names of its files, one a line (what a file manager writes), is
    not. A file which breaks a limit is not taken: it shows as a chip with the edge of an error and
    a word of the cause (``Texts.chat_composer_wrong_type``, ``chat_composer_too_large``,
    ``chat_composer_too_many``) until it is dismissed, and the reason is said in full in the error
    of the input (``<area id>-attachments-error``) under the field. The files a drop or a paste
    adds, and those put back, are told in a polite status by their names
    (``Texts.chat_composer_attached_text``). The size of a file held is written as the size of a
    ``ChatAttachment``, by the same steps, words and marks.

    While the message and its files are sent, the chips stay, each saying it is uploading
    (``Texts.drop_zone_uploading``) over a bar which shows how much of the message was sent, then,
    until the answer comes, that it is processed (``Texts.drop_zone_processing``), and their button
    cancels the whole message (``Texts.drop_zone_cancel_label``): the request is aborted and the
    message is given back. Meanwhile the composer takes no other file. Once the answer comes the
    files leave the composer. After a send which failed or placed nothing they are held again with
    the text put back, never without it. Enter sends a message with files and a blank text. The
    server decides what it accepts: the names and types of the files are those the browser sent,
    never to be trusted, and their sizes are known only once they are read.
    """
    texts: Texts = state_of(Texts)
    send_label = accessible_name(
        texts.chat_composer_send_label if send_label is None else send_label,
        what="The send button of a chat composer",
    )
    stop_label = accessible_name(
        texts.chat_composer_stop_label if stop_label is None else stop_label,
        what="The stop button of a chat composer",
    )
    area_id: str = field_id(id, name)
    keys_id: str = f"{area_id}{_KEYS_SUFFIX}"
    hint_shown: str | None = hint_id(area_id, hint=hint, error=error)
    # an answer of an error status is the composer's error, never a message of the log
    refusal: str = f"target:#{area_id}{ERROR_SUFFIX} swap:innerHTML"
    # the label names the area and is not shown: the placeholder and the place say what it is
    text: Sequence[Node] = (
        htmx.label(
            accessible_name(
                texts.chat_composer_label if label is None else label, what=FIELD_LABEL_WHAT
            ),
            for_=area_id,
            css=VISUALLY_HIDDEN,
        ),
        htmx.textarea(
            id=area_id,
            name=name,
            rows=1,
            placeholder=placeholder,
            autofocus=autofocus,
            aria_describedby=" ".join(
                note for note in (hint_shown, keys_id, f"{area_id}{ERROR_SUFFIX}") if note
            ),
            aria_invalid=True if error else None,
            css=_COMPOSER_TEXT,
        ),
    )
    buttons: Node = htmx.div(
        button(send_label, "submit", variant="secondary", icon="send"),
        htmx.button(
            _STOP_MARK,
            stop_label,
            type="button",
            css=button_styles("secondary", "medium", False),
            data={CHAT_STOP: ""},
        ),
        css=_COMPOSER_BUTTONS,
    )
    # the errors before the hints, which they hide while they say something
    notes: Node = htmx.fragment(
        error_note(area_id, error=error, error_slot=True),
        htmx.span(hint, id=hint_shown, css=[_HINT, _HINT_AT_REST]) if hint_shown else None,
        htmx.span(texts.chat_composer_keys_text, id=keys_id, css=[_HINT, _HINT_FILLED]),
    )
    return form_answering(
        (
            htmx.div(
                htmx.div(
                    htmx.div(htmx.div(*text, css=_COMPOSER_LINE), css=_COMPOSER_BOX),
                    buttons,
                    css=_COMPOSER_ROW,
                ),
                notes,
                css=_COMPOSER,
            )
            if attachments is None
            else _attaching(text, buttons, notes, attachments, f"{area_id}-attachments", texts)
        ),
        endpoint=endpoint,
        target=target_selector(target),
        swap="beforeend",
        data={
            CHAT_COMPOSER: "",
            CHAT_NOT_SENT: texts.chat_composer_not_sent_text,
            CHAT_NOT_RECEIVED: texts.chat_composer_not_received_text,
        },
        statuses={"4xx": refusal, "5xx": refusal},
        multipart=attachments is not None,
    )


def _attaching(
    text: Sequence[Node],
    buttons: Node,
    notes: Node,
    attachments: ChatAttachments,
    files_id: str,
    texts: Texts,
    /,
) -> Node:
    # the composer as the root of a drop zone (client/drop_zone.js): the files are dropped anywhere
    # on it. In the field the chips of the files held and refused come first, then the attach
    # button and the text, so the order of the focus is the order on the screen - the remove
    # buttons, the attach button, the area, Send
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
        files_css=CHIPS,
        item=chip_item(),
        input_css=VISUALLY_HIDDEN,
        described_by=described(files_id, hint=None, error=None, error_slot=True),
    )
    return htmx.div(
        htmx.div(
            htmx.div(
                held.files,
                refused_files(files_id, files_css=CHIPS, item=refused_chip()),
                htmx.div(
                    # the label of the input, which the input is in: a click on it opens the
                    # choice of the files, and the input, hidden, takes the focus and the keys
                    htmx.label(
                        icon("paperclip", size="small"),
                        htmx.span(attach_label, css=VISUALLY_HIDDEN),
                        held.input,
                        title=attach_label,
                        css=[*icon_button_styles("ghost", "small"), _ATTACH],
                    ),
                    *text,
                    css=_COMPOSER_LINE,
                ),
                css=[_COMPOSER_BOX, _COMPOSER_BOX_FILES],
            ),
            buttons,
            css=_COMPOSER_ROW,
        ),
        error_note(files_id, error=None, error_slot=True),
        notes,
        # where the files added by a drop or a paste, or put back, are told: there from the start
        # and empty, as a live region added later is not announced reliably
        htmx.span(role="status", data={DROP_ZONE_PART: DROP_ZONE_STATUS}, css=VISUALLY_HIDDEN),
        data={
            **held.data,
            DROP_ZONE_ADDED: client_template(
                texts.chat_composer_attached_text, frozenset({"names"})
            ),
            DROP_ZONE_WRONG_TYPE_WORD: texts.chat_composer_wrong_type,
            DROP_ZONE_TOO_LARGE_WORD: texts.chat_composer_too_large,
            DROP_ZONE_TOO_MANY_WORD: texts.chat_composer_too_many,
        },
        css=_COMPOSER,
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
