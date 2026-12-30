from collections.abc import Callable, Mapping, MutableSequence, MutableSet, Sequence, Set
from math import inf, isfinite
from typing import Annotated, Final, NamedTuple, cast

from haiway import State, Verifier

from paive._context import state_of
from paive._hooks import KEEP_OPEN, TOOLTIP, TOOLTIP_TOP
from paive._routing import Address, address_for
from paive.components._base import (
    CHEVRON_DOWN,
    CHEVRON_END,
    KEY_TEXT,
    MARK_ACCENT,
    NARROW,
    PANEL_FILL,
    PANEL_GROUND,
    STATE_MOTION,
    TEXT_STYLES,
    TONE_COLORS,
    TONE_ICONS,
    TONE_TEXT,
    Action,
    Target,
    Tone,
    accessible_name,
    adopts_id,
    focus_ring,
    morphed_stream,
    named,
    own_id,
    picked,
    refuse_live_without_id,
)
from paive.components._buttons import action_attributes, split_data
from paive.components._icons import IconName, icon
from paive.components._layout import MUTED, VISUALLY_HIDDEN
from paive.components._overlays import TOOLTIP_TIP
from paive.formatting import duration as format_duration
from paive.markup import Child, Element, HxAttributes, MarkupError, Node, Style, Styles, htmx, svg
from paive.texts import Texts, checked_text

# how many levels of nesting move the name to the right - deeper ones sit at the last indent, the
# ``aria-level`` of a row stays the true one
_MAX_INDENT: Final = 12
# on a narrow screen a level moves the name a quarter of what it does elsewhere, and the name stops
# moving at the fourth: the name column is a few rems wide there, and a deep name would keep none
# of it
_NARROW_INDENT: Final = 0.25
_NARROW_MAX_INDENT: Final = 4
# the number of marks on the scale, the first and the last are always shown
_SCALE_MARKS: Final = 5
# the board's widths where there is room: the name and the duration grow to them last, and the
# track keeps a floor of its own, so it never collapses in a narrow container
_COLUMNS: Final = "minmax(5rem, 18.75rem) minmax(8rem, 1fr) minmax(3.5rem, 9rem)"
_NARROW_COLUMNS: Final = "minmax(3rem, 10rem) minmax(6rem, 1fr) minmax(3rem, 4.5rem)"
_TICK_WIDTH: Final = 2
# the bar is 12px in the 32px row: its place and height on the track, which is as high as the row
_BAR_TOP: Final = "31.25%"
_BAR_HEIGHT: Final = "37.5%"
# the open end of a running span fades out over its last 24px: the bar is drawn whole again for the
# body, and for each step of 3px up to the end of the bar, each cut by a clip of its own box (an SVG
# of the markup has no gradient, and a mask of an SVG element is not drawn by WebKit). The steps
# lie one over another, from the start of the bar to the end of their own step: the edge of a step
# ends on the steps under it, so two edges never meet at a fractional pixel, which would show a
# seam. A step adds 1 / (step + 2) of opacity, so the pile at the place of step n is
# 1 - (n + 1) / (_FADE_STEPS + 1) of the colour. A bar shorter than the fade keeps the start of it:
# the tick, drawn whole
_FADE_STEPS: Final = 8
_FADE_STEP: Final = 3
_OPEN_BODY: Final = htmx.style(clip_path=f"inset(0 {_FADE_STEPS * _FADE_STEP}px 0 0)")
_OPEN_END: Final[Sequence[Style]] = tuple(
    htmx.style(
        clip_path=f"inset(0 {(_FADE_STEPS - 1 - step) * _FADE_STEP}px 0 0)",
        opacity=round(1 / (step + 2), 2),
    )
    for step in range(_FADE_STEPS)
)
# the row buttons of one waterfall: the last request wins
_SYNC_ROWS: Final = "closest ol:replace"

# the three columns of a row and of the scale over them: the name, the track, the duration
_GRID: Final = htmx.style(
    display="grid",
    grid_template_columns=_COLUMNS,
    align_items="center",
    column_gap="1rem",
    media={NARROW: {"grid-template-columns": _NARROW_COLUMNS}},
)
_LIST: Final = htmx.style(
    TEXT_STYLES["paragraph-medium"], list_style="none", margin=0, padding=0, color="var(--pv-text)"
)
# the span being examined stays visible in the list: a tint and a bar at the start edge
_SELECTED: Final = htmx.style(
    background="var(--pv-accent-soft)",
    border_radius="var(--pv-radius-sm)",
    box_shadow=f"inset 3px 0 0 {MARK_ACCENT}",
)
_ROW: Final = htmx.style(
    box_sizing="border-box",
    height="2rem",
    padding="0 0.5rem",
    border_radius="var(--pv-radius-sm)",
)
# a pressed row is quieter than a pressed ghost button: 6% in the light scheme, a third of the way
# from the fill under the pointer to the one of the button
_PRESSED: Final = (
    "color-mix(in srgb, var(--pv-fill-ghost-hover), var(--pv-fill-ghost-pressed) calc(100% / 3))"
)
# an openable row is a ``details``: its summary is the row, a chevron stands in the place which a
# plain row keeps free, so every name starts at the same place
_DETAILS: Final = htmx.style(
    when={
        " > summary": {"cursor": "pointer", "list-style": "none", "transition": STATE_MOTION},
        " > summary:hover": {"background": "var(--pv-fill-ghost-hover)"},
        " > summary:active": {"background": _PRESSED},
        " > summary:focus-visible": {**focus_ring(-2)},
        " > summary > :first-child::before": {
            "color": "var(--pv-muted)",
            "border-inline-end": "2px solid currentcolor",
            "border-bottom": "2px solid currentcolor",
            "transform": CHEVRON_END,
        },
        "[open] > summary > :first-child::before": {"transform": CHEVRON_DOWN},
    }
)
# the row which sends an action is one button: the whole row is its target
_BUTTON: Final = htmx.style(
    box_sizing="border-box",
    width="100%",
    margin=0,
    font="inherit",
    color="inherit",
    text_align="start",
    background="transparent",
    border=0,
    cursor="pointer",
    transition=STATE_MOTION,
    when={
        ":hover": {"background": "var(--pv-fill-ghost-hover)"},
        ":active": {"background": _PRESSED},
        ":focus-visible": {**focus_ring(-2)},
    },
)
_NAME: Final = htmx.style(
    display="flex",
    align_items="baseline",
    gap="0.5rem",
    min_width=0,
    when={
        "::before": {
            "content": '""',
            "flex": "none",
            "align-self": "center",
            "box-sizing": "border-box",
            "width": "0.5rem",
            "height": "0.5rem",
            # the place of an icon of 1rem, 0.25rem before the name
            "margin-inline": "0.25rem 0",
        }
    },
)
_INDENTS: Final[Mapping[int, Style]] = {
    level: htmx.style(
        padding_inline_start=f"{level}rem",
        media={
            NARROW: {
                "padding-inline-start": f"{min(level, _NARROW_MAX_INDENT) * _NARROW_INDENT:g}rem"
            }
        },
    )
    for level in range(1, _MAX_INDENT + 1)
}
_TRUNCATED: Final = htmx.style(
    min_width=0, overflow="hidden", text_overflow="ellipsis", white_space="nowrap"
)
_LABEL: Final = htmx.style(font_weight=500)
_DURATION: Final = htmx.style(
    position="relative",
    text_align="end",
    white_space="nowrap",
    font_variant_numeric="tabular-nums",
)
# a running span's duration has room for its word: on a narrow screen the word goes under the time
# and the separator is dropped
_RUNNING_DURATION: Final = htmx.style(media={NARROW: {"line-height": "1rem"}})
_RUNNING_WORD: Final = htmx.style(media={NARROW: {"display": "block"}})
_RUNNING_SEPARATOR: Final = htmx.style(media={NARROW: {"display": "none"}})
# the description of a row: a tone's icon (14px) and the text, which is cut with an ellipsis. Under
# ``NARROW`` the row has no room for the text: with inline details it is written again at the head
# of them (``_DETAILS_DESCRIPTION``) and goes here, without, it stays for assistive technology only.
# The icon stays, so a warning or an error is not told by the colour of its bar alone
_MOVED: Final[Mapping[str, str | int | float]] = {"display": "none"}
_SPOKEN: Final[Mapping[str, str | int | float]] = {
    "position": "absolute",
    "width": "1px",
    "height": "1px",
    "margin": "-1px",
    "padding": 0,
    "border": 0,
    "overflow": "hidden",
    "clip-path": "inset(50%)",
    "white-space": "nowrap",
}


def _description_box(leaves: Mapping[str, str | int | float] | None, /) -> Style:
    return htmx.style(
        display="flex",
        align_items="center",
        gap="0.25rem",
        min_width=0,
        media=None if leaves is None else {NARROW: leaves},
    )


_ROW_DESCRIPTION: Final = _description_box(None)
_MOVED_TEXT: Final = htmx.style(media={NARROW: _MOVED})
_SPOKEN_TEXT: Final = htmx.style(media={NARROW: _SPOKEN})


class _Leaving(NamedTuple):
    # what leaves the row under ``NARROW``: the text beside an icon, or - with no icon - the whole
    # box of the description, as a box which stayed would still take the gap of the name. The box
    # has its own display, so the rule of the narrow screen sits in the same style, after it
    text: Style
    box: Style


_MOVING: Final = _Leaving(_MOVED_TEXT, _description_box(_MOVED))
_SPEAKING: Final = _Leaving(_SPOKEN_TEXT, _description_box(_SPOKEN))
_DETAILS_DESCRIPTION: Final = htmx.style(
    display="none",
    align_items="center",
    gap="0.25rem",
    margin="0 0 0.5rem",
    media={NARROW: {"display": "flex"}},
)
# the icon is centred on a line of text which it holds itself, an empty one: that line is what the
# row aligns with the name, not the bottom of the icon
_DESCRIPTION_ICON: Final = htmx.style(
    display="flex",
    flex="none",
    align_items="center",
    when={
        "::before": {"content": '"\N{ZERO WIDTH SPACE}"'},
        " > svg": {"width": "0.875rem", "height": "0.875rem"},
    },
)
# what the events of a span add to its details, and its tip: a line each
_EVENTS: Final = htmx.style(
    margin_block_start="0.75rem",
    when={":first-child": {"margin-block-start": 0}},
)
_EVENTS_TITLE: Final = htmx.style(margin="0 0 0.25rem", font_weight=500, color="var(--pv-muted)")
_EVENTS_LIST: Final = htmx.style(margin=0, padding=0, list_style="none")
_TIP_LINE: Final = htmx.style(display="block")
# the axis runs from the left to the right whatever the direction of the text. The track is as high
# as its row (a percentage would not resolve in a grid of auto height), so the gridlines at a
# quarter, a half and three quarters run through the whole row
_TRACK: Final = htmx.style(
    display="block",
    direction="ltr",
    width="100%",
    height="2rem",
    overflow="visible",
    color=MARK_ACCENT,
    background_image=", ".join(["linear-gradient(var(--pv-border), var(--pv-border))"] * 3),
    background_size="1px 100%",
    background_repeat="no-repeat",
    background_position="25% 0, 50% 0, 75% 0",
)
_SCALE: Final = htmx.style(
    TEXT_STYLES["paragraph-small"],
    padding_inline="0.5rem",
    padding_block_end="0.5rem",
    font_variant_numeric="tabular-nums",
    color="var(--pv-muted)",
)
# an event on the track, over the bar: a line in the colour of the surface
_EVENT: Final = htmx.style(color="var(--pv-surface)")
_MARKS: Final = htmx.style(display="flex", justify_content="space-between", direction="ltr")


# a mark takes no room, so the marks stand at the very quarters of the track, where the gridlines
# are, and the text runs over from there: the first starts at the start of the track, the last ends
# at its end, the others are centred on their gridlines
_MARK_FIRST: Final = htmx.style(
    display="flex", justify_content="flex-start", width=0, white_space="nowrap"
)
_MARK_LAST: Final = htmx.style(
    display="flex", justify_content="flex-end", width=0, white_space="nowrap"
)
# an inner mark has a box for its text, which its margins take back; on a track of up to 16rem,
# where the texts would touch, the box is empty and hides it - the track is narrow in a narrow
# container, which no query of the screen tells
_MARK_ROOM: Final = "clamp(0px, (100% - 16rem) * 999, 12rem)"
_MARK_INNER: Final = htmx.style(
    display="flex",
    flex="none",
    justify_content="center",
    width=_MARK_ROOM,
    margin_inline=f"calc({_MARK_ROOM} * -0.5)",
    overflow="hidden",
    white_space="nowrap",
    media={NARROW: {"display": "none"}},
)
_CONTENT: Final = htmx.style(
    # code and values in the details stand off their fill in the dark scheme
    {PANEL_GROUND: "light-dark(var(--pv-bg), var(--pv-surface))"},
    margin_block="0 0.25rem",
    margin_inline="3.75rem 0.5rem",
    padding="0.75rem 1rem",
    background=PANEL_FILL,
    border_radius="var(--pv-radius-md)",
)
_MORE: Final = htmx.style(margin_block="0.5rem 0")

STYLES: Final = Styles.of(
    MUTED,
    VISUALLY_HIDDEN,
    _GRID,
    _LIST,
    _SELECTED,
    _ROW,
    _BUTTON,
    _DETAILS,
    _NAME,
    _INDENTS.values(),
    _TRUNCATED,
    _LABEL,
    _DURATION,
    _RUNNING_DURATION,
    _RUNNING_WORD,
    _RUNNING_SEPARATOR,
    _ROW_DESCRIPTION,
    _MOVING,
    _SPEAKING,
    _DETAILS_DESCRIPTION,
    _DESCRIPTION_ICON,
    _EVENTS,
    _EVENTS_TITLE,
    _EVENTS_LIST,
    _TIP_LINE,
    _TRACK,
    _OPEN_BODY,
    _OPEN_END,
    _EVENT,
    _SCALE,
    _MARKS,
    _MARK_FIRST,
    _MARK_INNER,
    _MARK_LAST,
    _CONTENT,
    _MORE,
)


def _finite_moment(value: float) -> float:
    # a span start and an event are moments of the one axis
    if not isfinite(value):
        raise ValueError(f"A waterfall moment has to be finite, got {value!r}")

    return value


def _finite_length(value: float, /, *, what: str) -> float:
    if not isfinite(value) or value < 0:
        raise ValueError(f"{what} has to be finite and not negative")

    return value


def _finite_elapsed(value: float) -> float:
    return _finite_length(value, what="The elapsed time of a running waterfall span")


def _finite_duration(value: float | WaterfallRunning) -> float | WaterfallRunning:
    # a running span checked its elapsed time when it was made
    if isinstance(value, WaterfallRunning):
        return value

    return _finite_length(value, what="A waterfall span duration")


def _key(value: str | None) -> str | None:
    if value is not None and KEY_TEXT.fullmatch(value) is None:
        raise ValueError(
            "A waterfall span key is 1 to 32 letters, digits, underscores or hyphens, "
            f"not {value!r}"
        )

    return value


class WaterfallRunning(State):
    """The duration of a ``WaterfallSpan`` which has not ended yet.

    Parameters
    ----------
    elapsed : float
        How long it has been running, in seconds; finite, not negative. The span is drawn from its
        ``start`` to ``start + elapsed`` with an open end, and its duration is written as still
        running.
    """

    elapsed: Annotated[float, Verifier(_finite_elapsed)]


class WaterfallMark(State):
    """One event of a ``WaterfallSpan``: a named moment, drawn as a tick on its bar.

    Parameters
    ----------
    label : str
        The name of the event, not empty.
    at : float
        The moment in seconds from the same origin as the ``start`` of the spans. Finite; one
        outside the span (clock skew) is drawn at the nearer end of it.
    """

    label: Annotated[str, Verifier(named("A waterfall mark label"))]
    at: Annotated[float, Verifier(_finite_moment)]


class WaterfallSpan(State):
    """One span of a ``waterfall``: a named stretch of time, with the spans it contains.

    Parameters
    ----------
    label : str
        The name of the span, not empty.
    start : float
        Seconds from an origin the spans of one waterfall share - any, it need not be zero. Finite.
    duration : float | WaterfallRunning
        How long it lasts, in seconds; finite, not negative. A span which ends before it starts
        (clock skew) is for the application to bring to ``0`` with ``max(0, ...)``. A
        ``WaterfallRunning`` is a span which has not ended: it reaches ``start + elapsed`` with an
        open end - square, fading out over its last 24px - and its duration is followed by
        a muted word (``Texts.waterfall_running``); it says the ``running_text`` of the waterfall
        to assistive technology - its start and that it is still running, not how long it has run.
    key : str | None
        What identifies the span within the waterfall: 1 to 32 letters, digits, underscores or
        hyphens, each key given once. It names the span for ``current`` and gives the control of
        its row the id ``<waterfall id>-<key>``, so after ``update(...)`` replaced the waterfall
        the focus goes back to the same row; the row itself (its ``li``) gets the id
        ``<waterfall id>_row-<key>``, which a live waterfall matches its rows by. Needed for a row
        with an ``Action`` where the focus matters, for ``current``, and for the rows of a live
        waterfall.
    tone : Tone
        Colours the bar (``success``, ``warning``, ``error``); ``info``, the default, is the plain
        look. The tone is also said to assistive technology, after the start and the duration of
        the row, in the words of ``Texts`` (``waterfall_success_text``, ``waterfall_warning_text``,
        ``waterfall_error_text``; ``info`` says nothing). A ``warning`` or ``error`` row also
        draws an icon before its ``description`` (the icon alone when there is none) and writes the
        description in the readable colour of the tone, so it is not colour alone.
    description : str | None
        A muted text after the label - a service, a status. Under 640px the row has no room for
        it: a row with inline details writes it again as the first line of them, shown only
        there; any other row keeps it for assistive technology only.
    detail : Child | Action
        What the row leads to, one or the other. A node: the row opens to show it (a native
        ``details``). An ``Action``: the row is a button which sends it - the whole row is the
        target, reachable by keyboard, and the handler answers with the details (``update(...)``
        placing them in a panel). Nothing: a plain row.
    marks : Sequence[WaterfallMark]
        The events of the span (of a trace), drawn as thin ticks on its bar. They are also said
        to assistive technology after the row (``Texts.waterfall_events_spoken_text``), shown as a
        tip while the row is hovered or focused, and listed under ``Texts.waterfall_events_text``
        at the end of its details - a row with marks and no ``detail`` opens to show only that
        list. A row with an ``Action`` lists them in the tip only.
    children : Sequence[WaterfallSpan]
        The spans inside this one: the nesting is the tree, and sets the depth of each. Siblings
        are shown in the order of their ``start``.
    """

    label: Annotated[str, Verifier(named("A waterfall span label"))]
    start: Annotated[float, Verifier(_finite_moment)]
    duration: Annotated[float | WaterfallRunning, Verifier(_finite_duration)]
    key: Annotated[str | None, Verifier(_key)] = None
    tone: Tone = "info"
    description: str | None = None
    detail: Child | Action = None
    marks: Sequence[WaterfallMark] = ()
    children: Sequence[WaterfallSpan] = ()


class _Row(NamedTuple):
    span: WaterfallSpan
    depth: int


class _Walk(NamedTuple):
    rows: Sequence[_Row]
    total: int
    low: float
    high: float
    keys: Set[str]


def _reach(span: WaterfallSpan, /) -> float:
    # how far a span reaches from its start: its duration, or how long it has been running
    duration: float | WaterfallRunning = span.duration
    return duration.elapsed if isinstance(duration, WaterfallRunning) else duration


def _by_start(spans: Sequence[WaterfallSpan], /) -> Sequence[WaterfallSpan]:
    return sorted(spans, key=lambda span: span.start)


def _walk(spans: Sequence[WaterfallSpan], limit: int | None, /) -> _Walk:
    # depth first, siblings by start, with a stack: a tree of any depth is walked. The range and
    # the keys are of every span, the ones left out of the rows too
    rows: MutableSequence[_Row] = []
    stack: MutableSequence[_Row] = [_Row(span, 0) for span in reversed(_by_start(spans))]
    keys: MutableSet[str] = set()
    total: int = 0
    low: float = inf
    high: float = -inf
    while stack:
        span, depth = stack.pop()
        total += 1
        low = min(low, span.start)
        high = max(high, span.start + _reach(span))
        if span.key is not None:
            if span.key in keys:
                raise MarkupError(f"The waterfall span key {span.key!r} is used twice")

            keys.add(span.key)

        children: Sequence[WaterfallSpan] = span.children
        if limit is None or len(rows) < limit:
            rows.append(_Row(span, depth))
            children = _by_start(children)

        stack.extend(_Row(child, depth + 1) for child in reversed(children))

    return _Walk(rows, total, low, high, keys)


def _percent(value: float, /) -> str:
    # a share of the range, to the thousandth of a percent (the most a length of an SVG takes) -
    # no coarser step; kept within the track
    return f"{min(max(value, 0.0), 100.0):.3f}".rstrip("0").rstrip(".") + "%"


def _scale(length: float, format: Callable[[float], str], /) -> Node:  # noqa: A002
    points: Sequence[float] = (
        [0.0]
        if length == 0
        else [length * index / (_SCALE_MARKS - 1) for index in range(_SCALE_MARKS)]
    )
    return htmx.div(
        htmx.span(),
        htmx.div(
            [
                htmx.span(
                    format(mark),
                    css=_MARK_FIRST
                    if index == 0
                    else _MARK_LAST
                    if index == len(points) - 1
                    else _MARK_INNER,
                )
                for index, mark in enumerate(points)
            ],
            css=_MARKS,
        ),
        htmx.span(),
        aria_hidden=True,
        css=[_GRID, _SCALE],
    )


def _track(span: WaterfallSpan, reach: float, running: bool, low: float, length: float, /) -> Node:
    begin: float = (span.start - low) / length * 100 if length > 0 else 0.0
    extent: float = reach / length * 100 if length > 0 else 0.0
    end: float = span.start + reach
    # the bar: whole, or the body and the steps of its open end; none for a span of no length
    parts: Sequence[Style | None] = (
        () if extent == 0 else (_OPEN_BODY, *_OPEN_END) if running else (None,)
    )
    return svg.svg(
        # every span starts with a tick, a running one too: a bar shorter than its fade is nearly
        # clipped away, the tick keeps its start whole - one of no length yet is the tick alone.
        # Its corners are as high as those of the bar, for the bar to start round
        svg.rect(
            x=_percent(begin),
            y=_BAR_TOP,
            width=_TICK_WIDTH,
            height=_BAR_HEIGHT,
            rx=_TICK_WIDTH / 2,
            ry=2,
            fill="currentColor",
        ),
        *(
            svg.rect(
                x=_percent(begin),
                y=_BAR_TOP,
                width=_percent(extent),
                height=_BAR_HEIGHT,
                rx=2,
                fill="currentColor",
                css=part,
            )
            for part in parts
        ),
        *(
            svg.rect(
                # an event outside its span is drawn at the nearer end of it
                x=_percent((min(max(mark.at, span.start), end) - low) / length * 100)
                if length > 0
                else "0%",
                y=_BAR_TOP,
                width=_TICK_WIDTH,
                height=_BAR_HEIGHT,
                fill="currentColor",
                css=_EVENT,
            )
            for mark in span.marks
        ),
        aria_hidden=True,
        focusable="false",
        css=[_TRACK, *picked(TONE_COLORS, span.tone, "waterfall tone")],
    )


def _description(span: WaterfallSpan, outer: Style, leaving: _Leaving | None, /) -> Node | None:
    # a warning or an error has its icon before the text, both in the readable colour of the tone;
    # the others are the muted text alone
    name: IconName | None = TONE_ICONS.get(span.tone)
    if name is None and span.description is None:
        return None

    return htmx.span(
        htmx.span(icon(name), css=_DESCRIPTION_ICON) if name is not None else None,
        htmx.span(
            span.description,
            title=span.description,
            css=[_TRUNCATED, leaving.text]
            if leaving is not None and name is not None
            else [_TRUNCATED],
        )
        if span.description is not None
        else None,
        css=[
            outer if leaving is None or name is not None else leaving.box,
            *(picked(TONE_TEXT, span.tone, "waterfall tone") if name else [MUTED]),
        ],
    )


def _offset(seconds: float, format: Callable[[float], str], /) -> str:  # noqa: A002
    # an event before the axis starts (clock skew) is written with a minus: a format takes no
    # negative time
    return format(seconds) if seconds >= 0 else f"-{format(-seconds)}"


class _Words(NamedTuple):
    # the texts of a waterfall, resolved once for all its rows
    span: str
    running: str
    running_word: str
    events: str
    events_spoken: str
    mark: str
    tones: Mapping[Tone, str | None]


def _row(
    row: _Row,
    low: float,
    length: float,
    format: Callable[[float], str],  # noqa: A002
    words: _Words,
    list_id: str | None,
    current: str | None,
    /,
) -> Node:
    span, depth = row
    running: bool = isinstance(span.duration, WaterfallRunning)
    reach: float = _reach(span)
    elapsed: str = format(reach)
    detail: Child | Action = span.detail
    marks: Sequence[str] = [
        words.mark.format(label=mark.label, time=_offset(mark.at - low, format))
        for mark in span.marks
    ]
    # a row with a node or events opens to show them; an ``Action`` row is a button, it has no
    # details of its own
    openable: bool = not isinstance(detail, Action) and (detail is not None or bool(marks))
    cells: Sequence[Node] = [
        htmx.span(
            htmx.span(span.label, title=span.label, css=[_TRUNCATED, _LABEL]),
            _description(span, _ROW_DESCRIPTION, _MOVING if openable else _SPEAKING),
            css=[_NAME, *([_INDENTS[min(depth, _MAX_INDENT)]] if depth > 0 else [])],
        ),
        _track(span, reach, running, low, length),
        htmx.span(
            # a span still running: its duration so far, then the word for it
            htmx.span(
                elapsed,
                htmx.span(
                    htmx.span(" · ", css=_RUNNING_SEPARATOR),
                    words.running_word,
                    css=[MUTED, _RUNNING_WORD],
                )
                if running
                else None,
                aria_hidden=True,
            ),
            htmx.span(
                ", ".join(
                    [
                        # a running span says no duration: its text stays the same from one message
                        # of a live waterfall to the next
                        words.running.format(start=format(span.start - low))
                        if running
                        else words.span.format(start=format(span.start - low), duration=elapsed),
                        *([tone_text] if (tone_text := words.tones[span.tone]) else []),
                        *([words.events_spoken.format(events="; ".join(marks))] if marks else []),
                    ]
                ),
                css=VISUALLY_HIDDEN,
            ),
            css=[_DURATION, *([_RUNNING_DURATION] if running else [])],
        ),
        # the events on hover and focus of the row: a tooltip of the client script, which is not
        # read (the row says them)
        htmx.span(
            [htmx.span(line, css=_TIP_LINE) for line in marks],
            role="tooltip",
            popover="manual",
            aria_hidden=True,
            css=TOOLTIP_TIP,
        )
        if marks
        else None,
    ]
    tip: Mapping[str, str] = {TOOLTIP: TOOLTIP_TOP} if marks else {}
    selected: bool = current is not None and span.key == current
    css: Sequence[Style] = [_SELECTED] if selected else []
    # the control of the row has an id of its own, so the focus returns to it after a swap
    control_id: str | None = (
        f"{list_id}-{span.key}" if list_id is not None and span.key is not None else None
    )
    # the row has one too, which a morph matches it by: the ``_`` right after the id of the
    # waterfall keeps it apart from the id of every control, which has a ``-`` there
    row_id: str | None = (
        f"{list_id}_row-{span.key}" if list_id is not None and span.key is not None else None
    )
    if isinstance(detail, Action):
        sent, written = split_data(action_attributes(detail))
        # the last row examined wins over one still on its way
        sent = cast(HxAttributes, {**sent, "hx_sync": _SYNC_ROWS})
        return htmx.li(
            htmx.button(
                *cells,
                id=control_id,
                type="button",
                aria_current="true" if selected else None,
                data={**(written or {}), **tip} or None,
                css=[_GRID, _ROW, _BUTTON],
                **sent,
            ),
            id=row_id,
            aria_level=depth + 1,
            css=css,
        )

    if not openable:
        return htmx.li(
            htmx.div(*cells, css=[_GRID, _ROW]),
            id=row_id,
            aria_level=depth + 1,
            aria_current="true" if selected else None,
            css=css,
        )

    return htmx.li(
        htmx.details(
            htmx.summary(*cells, id=control_id, data=tip or None, css=[_GRID, _ROW]),
            htmx.div(
                _description(span, _DETAILS_DESCRIPTION, None),
                detail,
                htmx.div(
                    htmx.p(words.events, css=_EVENTS_TITLE),
                    htmx.ul([htmx.li(line) for line in marks], css=_EVENTS_LIST),
                    css=_EVENTS,
                )
                if marks
                else None,
                css=_CONTENT,
            ),
            css=_DETAILS,
        ),
        id=row_id,
        aria_level=depth + 1,
        aria_current="true" if selected else None,
        css=css,
    )


@adopts_id
def waterfall(
    *spans: WaterfallSpan,
    label: str,
    current: str | None = None,
    max_spans: int | None = 500,
    format: Callable[[float], str] = format_duration,  # noqa: A002
    span_text: str | None = None,
    running_text: str | None = None,
    more: str | None = None,
    id: str | Target | None = None,  # noqa: A002
    live_endpoint: Address | None = None,
) -> Node:
    """Spans of time as bars on one shared axis, nested as a tree - a trace, a build, a plan.

    Each row is a span: its name (indented by its depth) and ``description``, a bar placed by its
    ``start`` and ``duration`` on a track, and the duration as text. The tree is the nesting of
    ``WaterfallSpan``; rows are shown depth first, siblings in the order of their ``start``. The
    axis runs from the earliest start to the latest end of every span - also of those cut by
    ``max_spans`` - labelled from 0 to the total over the track. It runs left to right also in a
    right-to-left page. A span of no duration, or all of them, is drawn as a tick only. Below
    640px the middle marks of the scale go, the track gets narrower and the ``description`` leaves
    the row (see ``WaterfallSpan``). The bar is drawn in ``currentColor``; the ``tone`` of a span is
    also said to assistive technology, in the words of ``Texts``, and a warning or an error draws
    an icon before the ``description`` in the readable colour of the tone, so say the outcome in
    the ``description`` too. The label and the description of a row are cut with an ellipsis when
    they do not fit; each carries its full text as a ``title``.

    What a row leads to is its ``detail``: a node opens inline (a native ``details``); an
    ``Action`` makes the row a button which sends it, so the handler answers with the span's
    details (``update(...)`` placing them in a panel) and the waterfall again with ``current`` set
    to the key of the span, which stays highlighted. Rows sending an action are synced with
    ``replace``: of several clicks the last one wins. Give the spans a ``key`` and the waterfall an
    ``id`` (a view gives it one): the control of a row then has the id ``<id>-<key>``, and the
    focus returns to it after the answer replaced the waterfall.

    It fits the spans of a trace (OpenTelemetry): the status ``ERROR`` is the ``error`` tone,
    ``UNSET`` and ``OK`` the default - also said in the ``description``; the events are ``marks``
    (``WaterfallMark``), shown as a tip on the row and listed in its details.
    Pass the times as offsets from the start of the trace in seconds,
    ``(span_start_ns - trace_start_ns) / 1e9``, not as epoch seconds: a float holds nanoseconds
    of an epoch time no more. A span whose parent is not in the data is a top-level span here.
    Thousands of spans are fast to write; ``max_spans`` bounds the page.

    A span which has not ended has a ``WaterfallRunning`` duration: it is drawn to where it has
    reached, with an open end, and the axis runs to that end. With ``live_endpoint`` the waterfall
    itself connects to a server-sent event stream at that address once the page is ready (its
    element carries the connection, so there is no wrapper); each message is the waterfall again -
    the very same ``ui.waterfall(...)`` call, with the same ``id`` and the same ``live_endpoint`` -
    which is morphed onto it in place, so the element stays, and the rows (matched by their ids,
    ``<id>_row-<key>``: give the spans keys) keep what a morph keeps of them: the focus, and a
    ``details`` the reader opened stays open, though the message has it closed - only in a row with
    an id, the rows of spans without a key are matched by position and close. A message must carry
    ``live_endpoint`` too: one without it would take the connection attributes off the root, and
    htmx closes the connection of an element which loses them. A finite stream ends with
    ``STREAM_END`` and the waterfall closes it. Each message is the whole waterfall - some 330 to
    400 kB for 500 spans - so keep ``max_spans`` modest for a live trace.

    The list is an ``ol`` named ``label``, each row an ``li`` with its ``aria-level``. The bars are
    hidden from assistive technology; each row says ``span_text`` instead, beside the duration - a
    running row says ``running_text``, and the events of a span follow. Traversal is iterative, so a
    tree of any depth is shown (the name stops moving right at the twelfth level; the
    ``aria-level`` stays true).

    Parameters
    ----------
    *spans : WaterfallSpan
        The top-level spans.
    label : str
        Names the list for assistive technology, not empty.
    current : str | None
        The key of the span being examined: its row is highlighted and ``aria-current="true"`` -
        on the button of a row with an ``Action``, on the row otherwise. A key which no span has,
        or any key when no span has one, is refused; so is the key of a span which ``max_spans``
        leaves out of the rows.
    max_spans : int | None
        How many rows are written at most, from the first; ``None`` writes them all. When some are
        left out the ``more`` text follows the list. At least 1.
    format : Callable[[float], str]
        Writes seconds as text - the durations and the scale. ``formatting.duration`` by default.
    span_text : str | None
        What each row says to assistive technology, in place of its bar and the visible duration;
        ``{start}`` (from the start of the axis) and ``{duration}`` are the only placeholders
        allowed, and both are required. ``None`` is the text of ``Texts``. A running row says
        ``running_text`` instead.
    running_text : str | None
        What the row of a span which is still running says to assistive technology in place of
        ``span_text``; ``{start}`` is the only placeholder allowed, and it is required - how long
        the span has run is not said, so the text of a focused row does not change with each
        message of a live waterfall. ``None`` is the text of ``Texts``.
    more : str | None
        The note which follows when rows are left out; ``{shown}`` and ``{total}`` are the only
        placeholders allowed. ``None`` is the text of ``Texts``.
    id : str | Target | None
        The identifier of the element, checked by the one rule of ids. Required with
        ``live_endpoint``, except as the root of a view, which gives it its own.
    live_endpoint : Address | None
        Where the stream of the waterfall is, an address - a path, or a handler or ``Endpoint``
        resolved through the ``routing()`` middleware.

    Raises
    ------
    MarkupError
        When ``label`` is blank, ``max_spans`` is below 1 or not an integer, a text uses another
        placeholder (or leaves a required one out), a span key is used twice, ``current`` names no
        span or a span beyond the ``max_spans`` rows shown, the range of the spans is not finite,
        or ``live_endpoint`` is given without ``id``. A span itself is checked when it is made: a
        value or a tone which is not allowed is a ``ValidationError`` there.
    """
    list_label: str = accessible_name(label, what="A waterfall label")
    list_id: str | None = own_id(id, what="Waterfall id")
    # the type says an int, the caller may not
    given = cast("object", max_spans)
    if given is not None and (isinstance(given, bool) or not isinstance(given, int) or given < 1):
        raise MarkupError(f"A waterfall shows at least 1 span, got {max_spans!r}")

    texts: Texts = state_of(Texts)
    # the visible duration is hidden from assistive technology: this text is where it is read
    row_text: str = checked_text(
        accessible_name(span_text, what="The span text of a waterfall")
        if span_text is not None
        else texts.waterfall_span_text,
        frozenset({"start", "duration"}),
        required=frozenset({"start", "duration"}),
    )
    running_row_text: str = checked_text(
        accessible_name(running_text, what="The running text of a waterfall")
        if running_text is not None
        else texts.waterfall_running_text,
        frozenset({"start"}),
        required=frozenset({"start"}),
    )
    words: _Words = _Words(
        span=row_text,
        running=running_row_text,
        running_word=texts.waterfall_running,
        events=texts.waterfall_events_text,
        events_spoken=texts.waterfall_events_spoken_text,
        mark=texts.waterfall_mark_text,
        # the tone said in words: the plain one says nothing
        tones={
            "info": None,
            "success": texts.waterfall_success_text,
            "warning": texts.waterfall_warning_text,
            "error": texts.waterfall_error_text,
        },
    )
    more_text: str = checked_text(
        more if more is not None else texts.waterfall_more, frozenset({"shown", "total"})
    )

    walked: _Walk = _walk(spans, max_spans)
    if current is not None and current not in walked.keys:
        raise MarkupError(
            f"The current span {current!r} is not the key of a span of the waterfall"
            if walked.keys
            else "A current span needs the spans to have keys"
        )

    if current is not None and all(row.span.key != current for row in walked.rows):
        raise MarkupError(
            f"The current span {current!r} is beyond the {max_spans} rows of the waterfall shown"
        )

    length: float = walked.high - walked.low if walked.rows else 0.0
    if not isfinite(length):
        raise MarkupError("The spans of a waterfall reach further than a float holds")

    live_address: str | None = None if live_endpoint is None else address_for(live_endpoint, "get")
    root: Element = htmx.div(
        _scale(length, format) if walked.rows else None,
        htmx.ol(
            [
                _row(
                    row,
                    walked.low,
                    length,
                    format,
                    words,
                    list_id,
                    current,
                )
                for row in walked.rows
            ],
            role="list",
            aria_label=list_label,
            css=_LIST,
        ),
        (
            htmx.p(more_text.format(shown=len(walked.rows), total=walked.total), css=[MUTED, _MORE])
            if walked.total > len(walked.rows)
            else None
        ),
        id=list_id,
        # a row the reader opened stays open through the messages, which have it closed
        data={KEEP_OPEN: ""} if live_address is not None else None,
        **morphed_stream(live_address),
    )
    # inside a view the id comes with the second call, which the view makes with its own when the
    # waterfall is its root; the view refuses a waterfall which is not
    if live_address is not None and list_id is None:
        refuse_live_without_id(root, what="waterfall")

    return root
