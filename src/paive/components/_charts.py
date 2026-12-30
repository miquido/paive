import itertools
import math
from collections.abc import Callable, Mapping, MutableSequence, Sequence
from hashlib import sha256
from typing import Annotated, Final, Literal, NamedTuple

from haiway import State, Verifier

from paive._context import state_of
from paive._hooks import (
    CHART,
    CHART_ACTIVE,
    CHART_CROSS,
    CHART_HEAD,
    CHART_LINES,
    CHART_MARK,
    CHART_MARKS,
    CHART_ROWS,
    CHART_SHARE,
    CHART_STATUS,
    CHART_TIP,
    CHART_VALUE,
    LOADER,
)
from paive.components._base import (
    TEXT_STYLES,
    ButtonSize,
    Target,
    accessible_name,
    adopts_id,
    focus_ring,
    named_or_none,
    optional_name,
    own_id,
)
from paive.components._data import CHEVRON, CHEVRON_OPEN, Column, table
from paive.components._layout import MUTED, VISUALLY_HIDDEN
from paive.components._lists import Orientation
from paive.components._overlays import TOOLTIP_TIP
from paive.formatting import Formats, decimal, percent
from paive.markup import Child, MarkupError, Node, Style, Styles, htmx, svg
from paive.texts import ChartText, Texts, is_blank

# What every chart is: a figure holding the title, the drawing (an SVG named and described for
# assistive technology), its legend and the very data as a table. The drawing is never the only
# carrier of a value. The geometry is plain Python in a fixed coordinate system (``viewBox``); the
# styles are a fixed set of constants - one per palette index - so no chart defines a style.

# the colours of the series, ``--pv-chart-1`` to ``--pv-chart-6`` - so many series, so many slices
_PALETTE: Final = 6
# what a page can carry: points of a line, categories of a bar chart, values of a sparkline
_MAX_POINTS: Final = 2000
_MAX_CATEGORIES: Final = 200
# values of a chart stay far from what makes arithmetic overflow
_LIMIT: Final = 1e15

_WIDTH: Final = 520
_HEIGHT: Final = 300
_TOP: Final = 24
_RIGHT: Final = 16
_BOTTOM: Final = 40
# a character of the 18px text of the drawing, about
_CHAR: Final = 9.9
_CATEGORY_MARGIN: Final = 150
# the most a margin of drawn text takes of the width - longer texts are cut
_TEXT_MARGIN: Final = _WIDTH / 3
# the room a label of a category takes along an axis, in units of the drawing
_LABEL_SPACE: Final = 84
# the baseline of the labels under the plot, from its bottom edge
_LABEL_DROP: Final = 24
_FEW_BARS: Final = 12
# the share of the span of values which the axis adds below, for the labels of negative bars
_LABEL_ROOM: Final = 0.15
# the least two line ends are apart, in units of the drawing, for each to be named - the line
# of the 18px text
_END_SPACE: Final = 24
# the gap between the last point of a line and its name, past the edge of the plot
_END_GAP: Final = 4
_TICKS: Final = 5
# the leaps of a round step: below the fraction, the step of a power of ten times the factor
_STEPS: Final[Sequence[tuple[float, int]]] = ((1.5, 1), (3, 2), (7, 5))
# the gap between bars and between segments, and the radius of the end of a bar
_GAP: Final = 2
_RADIUS: Final = 4
# the thickness of a bar, and the widest a vertical one is
_BAR: Final = 16.0
_BAR_WIDE: Final = 56.0
_FULL: Final = 360.0
_HALF: Final = 180.0

# a series is told by its dashes and the shape of its markers besides its colour
_DASHES: Final[Sequence[str | None]] = (
    None,
    "6 4",
    "2 4",
    "10 3 2 3",
    "4 2",
    "14 4 2 4 2 4",
)
# under forced colors every series is of one colour: how opaque it is tells bars and slices apart,
# alternating strong and faint like the luminance of the palette, and light enough for the dashed
# outline to show on it - the outline, in the dash pattern of the series, is drawn only there; else
# the segments and slices are told apart by a gap between them and by the legend
_OPACITY: Final[Sequence[float]] = (0.7, 0.1, 0.55, 0.2, 0.4, 0.05)
_FORCED: Final = "(forced-colors: active)"


def _color(index: int, /) -> str:
    return f"var(--pv-chart-{index + 1})"


_FIGURE: Final = htmx.style(
    display="grid",
    grid_template_columns="minmax(0, 1fr)",
    gap="0.75rem",
    margin=0,
    min_width=0,
)
# a title, or a name in a legend, with no place to break does not widen the page
_CAPTION: Final = htmx.style(
    {**TEXT_STYLES["paragraph-medium"], "font-weight": 500, "overflow-wrap": "anywhere"}
)
# the line under the title - the period, the unit
_SUBTITLE: Final = htmx.style(
    TEXT_STYLES["paragraph-small"], display="block", color="var(--pv-muted)"
)
_PLOT: Final = htmx.style(
    display="flex", flex_wrap="wrap", align_items="center", gap="1rem 1.5rem", min_width=0
)
# The text of a drawing is 18 units of a viewBox 520 wide, so it is as big on the screen as the
# drawing is scaled: the drawing fills the room it has, up to 520px (18px text), and shrinks with
# its text where the room is narrower - nothing scrolls, nothing starts out of sight. 18 units is
# what keeps the text at 10px on a drawing 300px wide, the least it is set in.
_DRAWING_MAX: Final = "520px"
# the wrapper of a drawing whose values the client script shows takes the focus (the script makes
# it a stop), and while it shows the value of a mark (on hover, a tap, or by the keys) the shapes of
# the other marks fade: a slice is its mark, the bars of a category are in theirs beside their
# values, which stay readable
_MARK: Final = f"[data-{CHART_MARK}]"
_OTHER: Final = f"{_MARK}:not([data-{CHART_ACTIVE}])"
_FADES: Final = f":has({_MARK}[data-{CHART_ACTIVE}])"
_FADE: Final = "opacity var(--pv-duration-fast) var(--pv-ease)"
_SHOWING: Final[Mapping[str, Mapping[str, str | float]]] = {
    ":focus-visible": focus_ring(2),
    f"{_FADES} path{_OTHER}": {"opacity": 0.35},
    f"{_FADES} {_OTHER} > :is(path, rect)": {"opacity": 0.35},
    f" path{_MARK}": {"transition": _FADE},
    f" {_MARK} > :is(path, rect)": {"transition": _FADE},
}
_FRAME: Final = htmx.style(
    position="relative",
    flex="1 1 20rem",
    min_width=0,
    max_width=_DRAWING_MAX,
    border_radius="var(--pv-radius)",
    when=_SHOWING,
)
# the drawing is not mirrored in a page written right to left, so its texts are placed left to right
_BARS: Final = htmx.style(
    display="block", width="100%", max_width=_DRAWING_MAX, height="auto", direction="ltr"
)
_DONUT: Final = htmx.style(
    display="block", flex="none", width="12.5rem", max_width="100%", height="auto"
)
_SPARK: Final = htmx.style(
    display="inline-block", width="6rem", height="1.75rem", vertical_align="middle"
)
_SPARK_SMALL: Final = htmx.style(
    display="inline-block", width="4rem", height="1.25rem", vertical_align="middle"
)
_DONUT_FRAME: Final = htmx.style(
    position="relative",
    flex="none",
    width="12.5rem",
    max_width="100%",
    border_radius="var(--pv-radius)",
    when=_SHOWING,
)
# the tip of the values of a mark or a point: the look of a tooltip, in the metrics of the chart
# tip of the design - more room around, the corner of a control - the first cell of the row of the
# table, then a line for each other cell - the swatch of its series (8px), its head and its value;
# the first line of a mark of one value holds that value.
# A long head wraps within the tip, the value keeps its line. The metrics are a rule of the tip's
# own attribute, which outweighs the single class of the tooltip whatever their order
_TIP: Final = htmx.style(
    when={
        f"[data-{CHART_TIP}]": {"padding": "0.375rem 0.5rem", "border-radius": "var(--pv-radius)"}
    }
)
_TIP_HEAD: Final = htmx.style(display="block")
_TIP_SWATCH: Final = htmx.style(display="block", flex="none", width="0.5rem", height="0.5rem")
_TIP_ROW: Final = htmx.style(
    display="flex",
    align_items="center",
    gap="0.375rem",
    when={
        " > span": {"min-width": 0, "overflow-wrap": "anywhere"},
        " > b": {
            "flex": "none",
            "margin-inline-start": "auto",
            "padding-inline-start": "0.75rem",
            "font-weight": 500,
            "font-variant-numeric": "tabular-nums",
            "white-space": "nowrap",
        },
    },
)


def _overlay(*, below: float, before: float = 0.0) -> Style:
    # the line of an empty chart lies over the drawing, in the middle of its plot: the plot is off
    # the middle of the drawing by what is left below and before it, in units of the drawing - as
    # padding in percents of the width, which scales with the drawing. ``below`` and ``before`` are
    # twice that
    return htmx.style(
        TEXT_STYLES["paragraph-medium"],
        position="absolute",
        inset=0,
        box_sizing="border-box",
        display="flex",
        align_items="center",
        justify_content="center",
        text_align="center",
        pointer_events="none",
        color="var(--pv-muted)",
        padding_bottom=f"{100 * below / _WIDTH:.2f}%",
        padding_inline_start=f"{100 * before / _WIDTH:.2f}%",
    )


# the plot of a vertical drawing is 8 units above the middle of it, one of a horizontal drawing
# 16, and the one with the names of its rows starts 67 units right of the middle - a donut's hole is
# in the middle
_OVERLAY_VERTICAL: Final = _overlay(below=16)
_OVERLAY_ROWS: Final = _overlay(below=32)
_OVERLAY_NAMED_ROWS: Final = _overlay(below=32, before=134)
_OVERLAY_HOLE: Final = htmx.style(
    TEXT_STYLES["paragraph-medium"],
    position="absolute",
    inset=0,
    box_sizing="border-box",
    display="flex",
    align_items="center",
    justify_content="center",
    text_align="center",
    pointer_events="none",
    color="var(--pv-muted)",
    padding="0 3.25rem",
)
# the series of bars or lines, in a row over their plot
_LEGEND_ROW: Final = htmx.style(
    TEXT_STYLES["paragraph-small"],
    display="flex",
    flex_wrap="wrap",
    gap="0.25rem 1rem",
    margin=0,
    padding=0,
    list_style="none",
    overflow_wrap="anywhere",
    when={" > li": {"display": "flex", "align-items": "center", "gap": "0.375rem", "min-width": 0}},
)
# the parts of a donut beside it, a line each
_LEGEND: Final = htmx.style(
    TEXT_STYLES["paragraph-small"],
    display="grid",
    gap="0.5rem",
    margin=0,
    padding=0,
    list_style="none",
    when={
        " > li": {"display": "flex", "align-items": "center", "gap": "0.5rem"},
        " > li > span:nth-child(2)": {
            "flex": "1 1 auto",
            "min-width": 0,
            "overflow-wrap": "anywhere",
        },
        # what follows the name is a value, then a share: right aligned, the share muted
        " > li > span:nth-child(n+3)": {
            "flex": "none",
            "min-width": "2rem",
            "text-align": "right",
            "font-variant-numeric": "tabular-nums",
        },
        " > li > span:nth-child(n+3):last-child": {"color": "var(--pv-muted)"},
    },
)
_LEGEND_MARK: Final = htmx.style(
    display="block", flex="none", width="1.25rem", height="0.625rem", overflow="visible"
)
_LEGEND_BLOCK: Final = htmx.style(display="block", flex="none", width="0.625rem", height="0.625rem")
_DETAILS: Final = htmx.style(
    when={
        # a ghost button of 24px (also the target of WCAG 2.5.8) - the text is 16px tall
        " > summary": {
            **TEXT_STYLES["paragraph-small"],
            "display": "inline-flex",
            "align-items": "center",
            "box-sizing": "border-box",
            "min-block-size": "24px",
            "padding": "0 0.5rem",
            "margin-inline-start": "-0.5rem",
            "border-radius": "var(--pv-radius)",
            "cursor": "pointer",
            "font-weight": 500,
            "color": "var(--pv-text)",
        },
        " > summary::before": {**CHEVRON, "margin-inline-end": "0.5rem"},
        "[open] > summary::before": CHEVRON_OPEN,
        " > summary:hover": {"background": "var(--pv-fill-ghost-hover)"},
        " > summary:focus-visible": focus_ring(2),
        " > div": {"margin-top": "0.5rem"},
        " > p": {"margin-top": "0.5rem"},
    }
)
# the font sizes below are units of the viewBox, scaled with the drawing (see above): no style of
# the type scale fits them
_TICK_TEXT: Final = htmx.style(
    fill="var(--pv-muted)", font_size="18px", font_variant_numeric="tabular-nums"
)
_VALUE_TEXT: Final = htmx.style(
    fill="var(--pv-text)", font_size="18px", font_weight=500, font_variant_numeric="tabular-nums"
)
_CENTER_TEXT: Final = htmx.style(
    fill="var(--pv-text)", font_size="20px", font_weight=500, font_variant_numeric="tabular-nums"
)
_CENTER_SMALL: Final = htmx.style(
    fill="var(--pv-text)", font_size="14px", font_weight=500, font_variant_numeric="tabular-nums"
)
_CENTER_NOTE: Final = htmx.style(fill="var(--pv-muted)", font_size="14px")
# the lines across the plot at the ticks, the zero one too: no axis lines, no ticks
_GRID: Final = htmx.style(
    stroke="var(--pv-border)", stroke_width=1, media={_FORCED: {"stroke": "CanvasText"}}
)
_TRACK: Final = htmx.style(fill="none", stroke="var(--pv-border)", stroke_width=20)
# the band of a category whose bars are all zero, which is drawn nowhere else: unseen, it is what
# the pointer finds and what the tip is placed by
_EMPTY_BAND: Final = htmx.style(fill="none", pointer_events="all")
# the crosshair of a line chart and the markers of the point under it, shown by the client script
_CROSS: Final = htmx.style(display="none", when={f"[data-{CHART_ACTIVE}]": {"display": "inline"}})
_CROSS_LINE: Final = htmx.style(
    stroke="var(--pv-text-tertiary)", stroke_width=1, media={_FORCED: {"stroke": "CanvasText"}}
)
# what stands for the marks of a chart whose data is on the way, or which has none
_PLACEHOLDER: Final = htmx.style(
    fill="var(--pv-surface-2)", media={_FORCED: {"fill": "CanvasText", "fill-opacity": 0.1}}
)
_PLACEHOLDER_RING: Final = htmx.style(
    fill="none",
    stroke="var(--pv-surface-2)",
    stroke_width=20,
    media={_FORCED: {"stroke": "CanvasText", "stroke-opacity": 0.1}},
)

# markers: the colour of the series, a ring of the surface around (drawn below the fill, so the
# marker keeps its size)
_FILLS: Final[Sequence[Style]] = tuple(
    htmx.style(
        fill=_color(index),
        stroke="var(--pv-surface)",
        stroke_width=4,
        paint_order="stroke",
        media={
            _FORCED: {
                "fill": "CanvasText",
                "fill-opacity": _OPACITY[index],
                "stroke": "Canvas",
            }
        },
    )
    for index in range(_PALETTE)
)
# bars, slices and the swatches of the legend: the colour of the series - bars and slices are apart
# by a gap of their geometry, through which whatever is behind the chart shows. Under forced
# colors, where the colours are gone, they get an outline in the dash pattern of the series, so
# none is told by colour alone there
_OUTLINE: Final = 1.5


def _forced_block(index: int, /) -> Mapping[str, str | float]:
    return {
        "fill": "CanvasText",
        "fill-opacity": _OPACITY[index],
        "stroke": "CanvasText",
        "stroke-width": _OUTLINE,
        "stroke-dasharray": _DASHES[index] or "none",
    }


_BLOCKS: Final[Sequence[Style]] = tuple(
    htmx.style(fill=_color(index), media={_FORCED: _forced_block(index)})
    for index in range(_PALETTE)
)
_STROKES: Final[Sequence[Style]] = tuple(
    htmx.style(
        fill="none",
        stroke=_color(index),
        stroke_width=2,
        stroke_linejoin="round",
        media={_FORCED: {"stroke": "CanvasText"}},
    )
    for index in range(_PALETTE)
)
_AREAS: Final[Sequence[Style]] = tuple(
    htmx.style(
        fill=_color(index),
        fill_opacity=0.08,
        stroke="none",
        media={_FORCED: {"fill": "CanvasText", "fill-opacity": 0.1}},
    )
    for index in range(_PALETTE)
)
_SPARK_STROKE: Final = htmx.style(
    fill="none",
    stroke=_color(0),
    stroke_width=2,
    stroke_linejoin="round",
    stroke_linecap="round",
    media={_FORCED: {"stroke": "CanvasText"}},
)
_SPARK_DOT: Final = htmx.style(fill=_color(0), media={_FORCED: {"fill": "CanvasText"}})
# every style above, for the application to declare them
STYLES: Final = Styles.of(
    _FIGURE,
    _CAPTION,
    _SUBTITLE,
    _PLOT,
    _BARS,
    _DONUT,
    _DONUT_FRAME,
    _SPARK,
    _SPARK_SMALL,
    _OVERLAY_VERTICAL,
    _OVERLAY_ROWS,
    _OVERLAY_NAMED_ROWS,
    _OVERLAY_HOLE,
    _FRAME,
    _TIP,
    _TIP_HEAD,
    _TIP_SWATCH,
    _TIP_ROW,
    _CROSS,
    _CROSS_LINE,
    _SPARK_STROKE,
    _SPARK_DOT,
    _LEGEND_ROW,
    _LEGEND,
    _LEGEND_MARK,
    _LEGEND_BLOCK,
    _DETAILS,
    _TICK_TEXT,
    _VALUE_TEXT,
    _CENTER_TEXT,
    _CENTER_SMALL,
    _CENTER_NOTE,
    _GRID,
    _EMPTY_BAND,
    _TRACK,
    _PLACEHOLDER,
    _PLACEHOLDER_RING,
    _FILLS,
    _BLOCKS,
    _STROKES,
    _AREAS,
)


def _finite(value: object, what: str, /) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise MarkupError(f"{what} takes a number, got {type(value).__name__}")

    number: float = float(value)
    if not math.isfinite(number) or abs(number) > _LIMIT:
        raise MarkupError(f"{what} takes a finite number no greater than 1e15 in magnitude")

    return number


def _verified_name(value: str) -> str:
    if is_blank(value):
        raise ValueError("The name of a series cannot be empty")

    return value


def _verified_label(value: str) -> str:
    if is_blank(value):
        raise ValueError("The label of a datum cannot be empty")

    return value


def _verified_value(value: float) -> float:
    try:
        return _finite(value, "The value of a datum")

    except MarkupError as exc:
        raise ValueError(str(exc)) from exc


def _verified_values(value: Sequence[float]) -> Sequence[float]:
    # a str is a sequence of strs - and a bool is a number to Python, not to a chart
    if isinstance(value, str):
        raise ValueError("Values have to be a sequence of numbers, not a text")

    if not value:
        raise ValueError("A series needs at least one value")

    if len(value) > _MAX_POINTS:
        raise ValueError(f"A series holds at most {_MAX_POINTS} values")

    try:
        return tuple(_finite(item, "A value") for item in value)

    except MarkupError as exc:
        raise ValueError(str(exc)) from exc


class Series(State):
    """A named run of values for a chart - one line, or one bar in each group.

    Parameters
    ----------
    name : str
        What the series is, shown in the legend and the table; not empty.
    values : Sequence[float]
        Finite numbers, at least one and at most 2000.
    """

    name: Annotated[str, Verifier(_verified_name)]
    values: Annotated[Sequence[float], Verifier(_verified_values)]


class Datum(State):
    """One labelled value of a ``bar_chart`` or a ``donut_chart`` - a bar, or a part of the ring.

    Parameters
    ----------
    label : str
        What the value is, shown on the axis or in the legend and in the table; not empty.
    value : float
        A finite number, no greater than 1e15 in magnitude.
    """

    label: Annotated[str, Verifier(_verified_label)]
    value: Annotated[float, Verifier(_verified_value)]


class ChartPending(State):
    """A chart whose data is on the way: grey placeholder bars with no values, in place of the data.

    Given as the ``data`` of ``bar_chart`` and ``donut_chart`` and as the ``series`` of
    ``grouped_bar_chart`` and ``line_chart``. The figure is ``aria-busy``, has no table and its
    drawing is described by the text; the ``labels`` the chart takes are written.

    Parameters
    ----------
    labels : Sequence[str]
        The names of the bars to come, for ``bar_chart``, whose names come with its values
        otherwise: a grey bar is drawn for each. None, the default, is a few bars without a name.
        Only for ``bar_chart``: the other charts take ``labels`` of their own or have none, and
        refuse these with a ``MarkupError``.
    text : str | None
        What the chart says while it waits; not empty. ``None`` is ``loading`` of the
        ``ChartText``.
    """

    labels: Sequence[str] = ()
    text: Annotated[str | None, Verifier(named_or_none("The text of a pending chart"))] = None


def _plain(value: float, /) -> str:
    """A number as text without a locale: ``1 234``, ``0.5``, ``-3``."""
    # three decimals, and below one as many as keep three significant digits
    return decimal(
        value,
        places=3
        if abs(value) >= 1 or value == 0
        else min(10, 2 - math.floor(math.log10(abs(value)))),
    )


# the formats of the numbers in the drawing: never those of the context, SVG reads a point and a
# no-space number whatever the page is written in
_DRAWING: Final[Formats] = Formats()


def _n(value: float, /) -> str:
    """A coordinate for path data - two decimals at most, no exponent, no ``-0``, no spaces."""
    return decimal(value, places=2, grouped=False, formats=_DRAWING)


def _percent(fraction: float, /) -> str:
    # the one rule of every percentage is `percent`'s, taken from the fraction itself
    return percent(fraction, places=1)


def _checked_text(text: ChartText, /) -> ChartText:
    if not isinstance(text, ChartText):  # pyright: ignore[reportUnnecessaryIsInstance]
        raise MarkupError("The text of a chart is a ChartText")

    return text


def _checked_title(title: str, /, *, what: str = "A chart title") -> str:
    if not isinstance(title, str):  # pyright: ignore[reportUnnecessaryIsInstance]
        raise MarkupError(f"{what} needs a name, not {type(title).__name__}")

    return accessible_name(title, what=what)


def _checked_labels(labels: Sequence[str], /) -> Sequence[str]:
    if isinstance(labels, str) or any(
        not isinstance(label, str)  # pyright: ignore[reportUnnecessaryIsInstance]
        for label in labels
    ):
        raise MarkupError("Labels have to be a sequence of texts")

    return tuple(accessible_name(label, what="A chart label") for label in labels)


def _checked_series(series: Sequence[Series], /) -> Sequence[Series]:
    if isinstance(series, str) or any(not isinstance(item, Series) for item in series):  # pyright: ignore[reportUnnecessaryIsInstance]
        raise MarkupError("Series have to be a sequence of Series")

    if len(series) > _PALETTE:
        raise MarkupError(f"A chart shows at most {_PALETTE} series, one for each of its colours")

    return tuple(series)


def _checked_pairs(data: Sequence[Datum], /) -> Sequence[tuple[str, float]]:
    # the data of a chart as the pairs it is drawn from
    if isinstance(data, str) or any(not isinstance(item, Datum) for item in data):  # pyright: ignore[reportUnnecessaryIsInstance]
        raise MarkupError("Data is a sequence of Datum")

    return tuple((item.label, item.value) for item in data)


def _id_of(*parts: str) -> str:
    # derived from the texts the ids point to: two charts of one title and description get the same
    # ids, which a page must not repeat - they are given an ``id`` of their own
    digest: str = sha256("\x00".join(parts).encode()).hexdigest()
    return f"pv-chart-{digest[:12]}"


def _truncate(text: str, limit: int, /) -> str:
    if len(text) <= limit:
        return text

    return text[: max(limit - 1, 1)].rstrip() + "…"


class _Axis(NamedTuple):
    """The axis of values: the value ``low`` is at ``start``, ``high`` at ``end``."""

    low: float
    high: float
    start: float
    end: float

    def at(self, value: float, /) -> float:
        return self.start + (self.end - self.start) * (value - self.low) / (self.high - self.low)


def _nice_step(raw: float, /) -> float:
    if raw <= 0:
        raise MarkupError("The values of a chart span too small a range to draw")

    exponent: int = math.floor(math.log10(raw))
    fraction: float = raw / 10**exponent
    nice: int = next((factor for limit, factor in _STEPS if fraction < limit), 10)
    return nice * 10.0**exponent


def _nice_ticks(low: float, high: float, count: int = _TICKS) -> Sequence[float]:
    """Round values - multiples of 1, 2 or 5 times a power of ten - which cover ``low`` to ``high``.

    About ``count`` of them; the first is not above ``low`` and the last not below ``high``.
    """
    if high < low:
        low, high = high, low

    if high == low:
        pad: float = abs(low) * 0.5 or 1.0
        low, high = low - pad, high + pad

    step: float = _nice_step((high - low) / (count - 1))
    decimals: int = max(0, 3 - math.floor(math.log10(step)))
    first: int = math.floor(low / step + 1e-9)
    last: int = math.ceil(high / step - 1e-9)
    return tuple(round(index * step, decimals) + 0.0 for index in range(first, last + 1))


def _tick_margin(ticks: Sequence[float], format: Callable[[float], str], /) -> float:  # noqa: A002
    return min(12 + _CHAR * max(len(format(tick)) for tick in ticks), _TEXT_MARGIN)


def _base_id(title: str, summary: str, ident: str | None, /) -> str:
    # what the ids of the parts of a chart start with
    return ident if ident is not None else _id_of(title, summary)


def _root(
    title: str,
    summary: str,
    width: float,
    height: float,
    css: Style,
    *children: Child,
    ident: str | None,
) -> Node:
    base: str = _base_id(title, summary, ident)
    title_id: str = f"{base}-title"
    summary_id: str = f"{base}-desc"
    return svg.svg(
        svg.title(title, id=title_id),
        svg.desc(summary, id=summary_id),
        *children,
        view_box=(0, 0, width, height),
        role="img",
        aria_labelledby=title_id,
        aria_describedby=summary_id,
        focusable="false",
        css=css,
    )


class _Column(NamedTuple):
    """A column of the values of the data table - and a line of the tip - with the index of the
    series it holds, which its swatch has the colour of, or ``None``."""

    name: str
    series: int | None


def _data_table(
    category_head: str,
    columns: Sequence[_Column],
    rows: Sequence[Sequence[Child]],
    *,
    title: str,
    data_label: str,
) -> Node:
    return htmx.details(
        htmx.summary(accessible_name(data_label, what="The data label of a chart")),
        table(
            [category_head, *(Column(name=column.name, numeric=True) for column in columns)],
            rows,
            label=title,
            row_headers=True,
        ),
        css=_DETAILS,
    )


def _showing(
    drawing: Node,
    /,
    *,
    kind: str,
    title: str,
    base: str,
    columns: Sequence[_Column],
    text: ChartText,
    css: Style,
) -> Node:
    """The drawing in its wrapper, whose values the client script shows on hover, on a tap and by
    the arrow keys: in a tip it fills from a row of the data table - with which it shares the
    ``columns`` - and in a polite live region. The script makes the wrapper one stop of the focus,
    described by the hidden words of the keys; without it the wrapper takes no focus and promises
    no keys, and the drawing, the legend and the table say it all."""
    # the one value of a bar or a slice stands beside its head, where the values of several series
    # have a line each, under it
    single: bool = columns[0].series is None
    return htmx.div(
        drawing,
        htmx.div(
            htmx.span(
                htmx.span(data={CHART_HEAD: ""}), htmx.b(data={CHART_VALUE: ""}), css=_TIP_ROW
            )
            if single
            else htmx.span(data={CHART_HEAD: ""}, css=_TIP_HEAD),
            *(
                htmx.span(
                    _block_mark(column.series, 8, _TIP_SWATCH)
                    if column.series is not None
                    else None,
                    htmx.span(column.name),
                    htmx.b(data={CHART_VALUE: ""}),
                    css=_TIP_ROW,
                )
                for column in (columns[1:] if single else columns)
            ),
            id=f"{base}-tip",
            popover="manual",
            # what it shows is said in the live region below
            aria_hidden=True,
            data={CHART_TIP: ""},
            css=[TOOLTIP_TIP, _TIP],
        ),
        htmx.span(role="status", data={CHART_STATUS: ""}, css=VISUALLY_HIDDEN),
        htmx.span(text.key_hint, id=f"{base}-keys", hidden=True),
        role="group",
        aria_label=title,
        data={CHART: kind},
        css=css,
    )


def _chart_figure(
    title: str, description: str | None, *parts: Child, ident: str | None, pending: bool = False
) -> Node:
    return htmx.figure(
        htmx.figcaption(
            title,
            htmx.span(description, css=_SUBTITLE) if description is not None else None,
            css=_CAPTION,
        ),
        *parts,
        id=ident,
        aria_busy=True if pending else None,
        # a pending chart is the loader itself, not an area which a request refreshes: it is not
        # dimmed
        data={LOADER: ""} if pending else None,
        css=_FIGURE,
    )


def _legend(items: Sequence[Child], css: Style, /) -> Node:
    return htmx.ul(*items, css=css)


def _block_mark(index: int, side: int, css: Style, /) -> Node:
    """The mark of a series of bars or slices in the legend (10px) and the tip (8px): a square of
    the same fill, of corners 2px round."""
    return svg.svg(
        svg.rect(x=0, y=0, width=side, height=side, rx=2, css=_BLOCKS[index]),
        view_box=(0, 0, side, side),
        aria_hidden=True,
        focusable="false",
        css=css,
    )


def _swatch_item(index: int, name: str, *notes: str) -> Node:
    return htmx.li(
        _block_mark(index, 10, _LEGEND_BLOCK),
        htmx.span(name),
        *(htmx.span(note) for note in notes),
    )


def _plot(*parts: Child) -> Node:
    return htmx.div(*parts, css=_PLOT)


def _band_labels(
    labels: Sequence[str],
    band: float,
    center: Callable[[int], tuple[float, float]],
    *,
    anchor: Literal["start", "middle", "end"],
    limit: int | None = None,
) -> Sequence[Node]:
    """The category labels at ``center(index)``, cut to ``limit`` characters. Without a limit they
    are thinned and cut by the width of a band."""
    step: int = 1 if limit is not None else max(1, math.ceil(_LABEL_SPACE / band))
    chars: int = limit if limit is not None else max(2, int(band * step / _CHAR))
    shown: MutableSequence[Node] = []
    for index, label in enumerate(labels):
        if index % step:
            continue

        x, y = center(index)
        shown.append(
            svg.text(
                _truncate(label, chars),
                x=round(x, 2),
                y=round(y, 2),
                text_anchor=anchor,
                dominant_baseline="central" if anchor == "end" else None,
                css=_TICK_TEXT,
            )
        )

    return shown


def _point_labels(
    labels: Sequence[str], spacing: float, at: Callable[[int], float], y: float
) -> Sequence[Node]:
    """The labels under the points of a line at ``at(index)``, thinned as the bands are, but for the
    last one, which is always written: one before it gives way where it would be nearer to it than
    the others are to one another. Where the first or the last does not fit centred it starts or
    ends at the edge of the drawing."""
    last: int = len(labels) - 1
    step: int = max(1, math.ceil(_LABEL_SPACE / spacing))
    pitch: float = step * spacing
    chars: int = max(2, int(pitch / _CHAR))

    def written(index: int, /) -> Node:
        # the edge of the drawing which is nearer, and the room up to it
        x: float = at(index)
        edge: float = 0 if x < _WIDTH / 2 else _WIDTH
        room: float = abs(edge - x)
        if index not in (0, last) or _CHAR * min(len(labels[index]), chars) / 2 <= room:
            return svg.text(
                _truncate(labels[index], chars),
                x=round(x, 2),
                y=round(y, 2),
                text_anchor="middle",
                css=_TICK_TEXT,
            )

        return svg.text(
            _truncate(labels[index], min(chars, max(2, int((pitch / 2 + room) / _CHAR)))),
            x=edge,
            y=round(y, 2),
            text_anchor="end" if edge else "start",
            css=_TICK_TEXT,
        )

    return [written(index) for index in (*range(0, last - step + 1, step), last)]


# -- the plane of a drawing with an axis of values


class _Plane(NamedTuple):
    """The plot area - its edges - and the axis of values along one of its sides."""

    vertical: bool
    left: float
    top: float
    right: float
    bottom: float
    axis: _Axis

    def grid(self, value: float, style: Style, /) -> Node:
        """The line across the plot at ``value``."""
        position: float = round(self.axis.at(value), 2)
        if self.vertical:
            return svg.line(
                x1=self.left,
                x2=self.right,
                y1=position,
                y2=position,
                vector_effect="non-scaling-stroke",
                css=style,
            )

        return svg.line(
            x1=position,
            x2=position,
            y1=self.top,
            y2=self.bottom,
            vector_effect="non-scaling-stroke",
            css=style,
        )

    def tick(self, value: float, text: str, /) -> Node:
        """The label of ``value`` on the axis."""
        position: float = round(self.axis.at(value), 2)
        if self.vertical:
            return svg.text(
                text,
                x=round(self.left - 8, 2),
                y=position,
                text_anchor="end",
                dominant_baseline="central",
                css=_TICK_TEXT,
            )

        return svg.text(
            text, x=position, y=self.bottom + _LABEL_DROP, text_anchor="middle", css=_TICK_TEXT
        )

    def bar(
        self,
        low: float,
        high: float,
        across: float,
        thickness: float,
        style: Style,
        /,
        *,
        radius: float,
    ) -> Node:
        """The bar from the value ``low`` to ``high``, placed at ``across`` the axis.

        It is square at the baseline and rounded at its data end by ``radius``, which is held to
        half the thickness and to the length of the bar.
        A segment of a stack, which does not start at zero, is shortened by the gap at its start.
        """
        positive: bool = low >= 0
        start: float = round(self.axis.at(low if positive else high), 2)
        end: float = round(self.axis.at(high if positive else low), 2)
        direction: int = 1 if end > start else -1
        if low != 0 and high != 0 and abs(end - start) > _GAP:
            start += direction * _GAP

        radius = min(radius, abs(end - start), thickness / 2)
        if radius == 0:
            if self.vertical:
                return svg.rect(
                    x=across, y=min(start, end), width=thickness, height=abs(end - start), css=style
                )

            return svg.rect(
                x=min(start, end), y=across, width=abs(end - start), height=thickness, css=style
            )

        # the outline from the baseline along one side, round the data end and back; the sweep of
        # the arcs turns the other way when the axes are swapped
        sweep: int = 1 if (direction > 0) != self.vertical else 0
        reach: float = end - direction * radius
        far: float = across + thickness
        points: Sequence[tuple[float, float]] = (
            (start, across),
            (reach, across),
            (end, across + radius),
            (end, far - radius),
            (reach, far),
            (start, far),
        )

        def at(point: tuple[float, float], /) -> str:
            along, cross = point
            return f"{_n(cross)} {_n(along)}" if self.vertical else f"{_n(along)} {_n(cross)}"

        arc: str = f"A{_n(radius)} {_n(radius)} 0 0 {sweep} "
        return svg.path(
            d=(
                f"M{at(points[0])}L{at(points[1])}{arc}{at(points[2])}"
                f"L{at(points[3])}{arc}{at(points[4])}L{at(points[5])}Z"
            ),
            css=style,
        )

    def label(self, text: str, value: float, middle: float, /) -> Node:
        """The label ``text`` at the end of a bar of ``value``, centered at ``middle`` across."""
        reach: float = round(self.axis.at(value), 2)
        positive: bool = value >= 0
        if self.vertical:
            return svg.text(
                text,
                x=middle,
                y=reach - 6 if positive else reach + 20,
                text_anchor="middle",
                css=_VALUE_TEXT,
            )

        return svg.text(
            text,
            x=reach + 6 if positive else reach - 6,
            y=middle,
            text_anchor="start" if positive else "end",
            dominant_baseline="central",
            css=_VALUE_TEXT,
        )


def _value_axis(
    plane: _Plane,
    ticks: Sequence[float],
    write: Callable[[float], str],
) -> Sequence[Node]:
    """Gridlines at the ticks, the one at zero too, and their labels."""
    drawn: MutableSequence[Node] = []
    if plane.vertical:
        # the labels stand in the margin left of the plot, which is capped (the margin is a whole
        # number of characters wide, which a rounding error must not take one off)
        limit: int = int((plane.left - 12) / _CHAR + 1e-6)

    else:
        # the labels are centered at their ticks: they keep clear of one another and of the edges
        reach: float = min(
            (plane.right - plane.left) / max(len(ticks) - 1, 1),
            2 * plane.left,
            2 * (_WIDTH - plane.right),
        )
        limit = max(int(reach / _CHAR), 1)

    for tick in ticks:
        drawn.append(plane.grid(tick, _GRID))
        drawn.append(plane.tick(tick, _truncate(write(tick), limit)))

    return drawn


# -- bar chart


class _Bar(NamedTuple):
    series: int
    low: float
    high: float


def _pairs_input(data: Sequence[Datum], /) -> tuple[Sequence[str], Sequence[float]]:
    if isinstance(data, str):
        raise MarkupError("Data is a sequence of Datum")

    items: Sequence[Datum] = tuple(data)
    if len(items) > _MAX_CATEGORIES:
        raise MarkupError(f"A bar chart shows at most {_MAX_CATEGORIES} categories")

    pairs: Sequence[tuple[str, float]] = _checked_pairs(items)
    return tuple(label for label, _ in pairs), tuple(value for _, value in pairs)


def _checked_categories(labels: Sequence[str], /) -> Sequence[str]:
    names: Sequence[str] = _checked_labels(labels)
    if len(names) > _MAX_CATEGORIES:
        raise MarkupError(f"A bar chart shows at most {_MAX_CATEGORIES} categories")

    return names


def _grouped_input(
    labels: Sequence[str], series: Sequence[Series] | ChartPending, /
) -> tuple[Sequence[str], Sequence[Series] | ChartPending]:
    names: Sequence[str] = _checked_categories(labels)
    if isinstance(series, ChartPending):
        return names, series

    groups: Sequence[Series] = _checked_series(series)
    if any(len(item.values) != len(names) for item in groups):
        raise MarkupError("Every series needs a value for each label")

    return names, groups


def _intervals(series: Sequence[Series], count: int, *, stacked: bool) -> Sequence[Sequence[_Bar]]:
    """For every category the span of each series: from zero, or stacked - positives upwards and
    negatives downwards, each from zero."""
    categories: MutableSequence[Sequence[_Bar]] = []
    for position in range(count):
        bars: MutableSequence[_Bar] = []
        above: float = 0.0
        below: float = 0.0
        for index, item in enumerate(series):
            value: float = item.values[position]
            if not stacked:
                bars.append(_Bar(index, min(0.0, value), max(0.0, value)))

            elif value >= 0:
                bars.append(_Bar(index, above, above + value))
                above += value

            else:
                bars.append(_Bar(index, below + value, below))
                below += value

        categories.append(bars)

    return categories


def _totals(series: Sequence[Series], count: int, /) -> Sequence[float]:
    """The net sum of every category over the series - what the table and the stacks write."""
    return [sum(item.values[index] for item in series) for index in range(count)]


def _bar_summary(
    categories: Sequence[str],
    series: Sequence[Series],
    write: Callable[[float], str],
    text: ChartText,
) -> str:
    count: str = (
        text.categories.format(count=len(categories)) if len(categories) != 1 else text.one_category
    )
    if len(series) == 1:
        values: Sequence[float] = series[0].values
        high: int = max(range(len(values)), key=lambda index: values[index])
        low: int = min(range(len(values)), key=lambda index: values[index])
        return text.bar_summary.format(
            categories=count,
            high_label=categories[high],
            high=write(values[high]),
            low_label=categories[low],
            low=write(values[low]),
        )

    every: Sequence[float] = [value for item in series for value in item.values]
    return text.bars_summary.format(
        series=len(series),
        names=", ".join(item.name for item in series),
        categories=count,
        low=write(min(every)),
        high=write(max(every)),
    )


class _Bars(NamedTuple):
    """What the groups of a bar chart are drawn from."""

    plane: _Plane
    band: float
    thickness: float
    # the space between bars of a group, which a narrow band shrinks to keep every bar drawn
    gap: float
    stacked: bool
    # the value of every bar is written at its end
    labelled: bool
    # the total of every stack, written above it - ``None`` where none is
    totals: Sequence[float] | None
    series: Sequence[Series]
    write: Callable[[float], str]
    # the most characters of a value written at a bar, which the margin of the drawing holds;
    # ``None`` above vertical bars, whose labels fit their band or are not written
    limit: int | None

    def _written(self, text: str, /) -> str:
        return text if self.limit is None else _truncate(text, self.limit)

    def group(self, index: int, bars: Sequence[_Bar], share: str | None, /) -> Node:
        """The category ``index``: the bars and their labels, a mark of the row ``index`` and, for
        the tip, of the ``share`` of the category."""
        drawn: int = 1 if self.stacked else len(self.series)
        start: float = (
            self.plane.left if self.plane.vertical else self.plane.top
        ) + self.band * index
        offset: float = start + (self.band - self.thickness * drawn - self.gap * (drawn - 1)) / 2
        values: Sequence[float] = [self.series[bar.series].values[index] for bar in bars]
        # a stack is rounded at the end of its outermost segment on each side of zero; bars apart
        # all are
        outermost: Sequence[int] = (
            max((slot for slot, value in enumerate(values) if value > 0), default=-1),
            max((slot for slot, value in enumerate(values) if value < 0), default=-1),
        )
        parts: MutableSequence[Node] = []
        if self.totals is not None:
            # at the positive end of the stack, which is at zero when it has no positive part
            parts.append(
                self.plane.label(
                    self._written(self.write(self.totals[index])),
                    max(bar.high for bar in bars),
                    round(offset + self.thickness / 2, 2),
                )
            )

        for slot, (bar, value) in enumerate(zip(bars, values, strict=True)):
            across: float = round(
                offset + (0 if self.stacked else (self.thickness + self.gap) * slot), 2
            )
            if bar.low != bar.high:
                parts.append(
                    self.plane.bar(
                        bar.low,
                        bar.high,
                        across,
                        self.thickness,
                        _BLOCKS[bar.series],
                        radius=_RADIUS if not self.stacked or slot in outermost else 0,
                    )
                )

            if self.labelled:
                parts.append(
                    self.plane.label(
                        self._written(self.write(value)),
                        value,
                        round(across + self.thickness / 2, 2),
                    )
                )

        if all(bar.low == bar.high for bar in bars):
            plane: _Plane = self.plane
            band: float = round(self.band, 2)
            parts.append(
                svg.rect(
                    x=round(start, 2),
                    y=plane.top,
                    width=band,
                    height=plane.bottom - plane.top,
                    css=_EMPTY_BAND,
                )
                if plane.vertical
                else svg.rect(
                    x=plane.left,
                    y=round(start, 2),
                    width=plane.right - plane.left,
                    height=band,
                    css=_EMPTY_BAND,
                )
            )

        return svg.g(
            *parts,
            data={CHART_MARK: str(index)} | ({} if share is None else {CHART_SHARE: share}),
        )


def _bar_plane(
    *,
    vertical: bool,
    ticks: Sequence[float],
    texts: Sequence[str],
    count: int,
    drawn: int,
    labelled: bool,
    write: Callable[[float], str],
) -> tuple[_Plane, float, float, bool]:
    """The plane, the width of a band, the height of the drawing and whether labels fit."""
    if vertical:
        left: float = _tick_margin(ticks, write)
        band: float = (_WIDTH - left - _RIGHT) / count
        fits: bool = labelled and max(len(text) for text in texts) * _CHAR <= band / drawn
        axis: _Axis = _Axis(ticks[0], ticks[-1], _HEIGHT - _BOTTOM, _TOP)
        return (
            _Plane(True, left, _TOP, _WIDTH - _RIGHT, _HEIGHT - _BOTTOM, axis),
            band,
            _HEIGHT,
            fits,
        )

    right: float = _RIGHT + (
        min(_CHAR * max(len(text) for text in texts), _TEXT_MARGIN - _RIGHT) if labelled else 0
    )
    # the last label of the axis is centered at the end of it
    right = max(right, min(_CHAR * max(len(write(tick)) for tick in ticks) / 2, _TEXT_MARGIN / 2))
    band = _BAR * drawn + _GAP * (drawn - 1) + 18
    height: float = 8 + _BOTTOM + band * count
    axis = _Axis(ticks[0], ticks[-1], _CATEGORY_MARGIN, _WIDTH - right)
    plane: _Plane = _Plane(False, _CATEGORY_MARGIN, 8, _WIDTH - right, height - _BOTTOM, axis)
    return plane, band, height, labelled


def _bar_names(plane: _Plane, band: float, categories: Sequence[str]) -> Sequence[Node]:
    if plane.vertical:
        return _band_labels(
            categories,
            band,
            lambda index: (plane.left + band * (index + 0.5), plane.bottom + _LABEL_DROP),
            anchor="middle",
        )

    return _band_labels(
        categories,
        band,
        lambda index: (plane.left - 8, plane.top + band * (index + 0.5)),
        anchor="end",
        limit=int((_CATEGORY_MARGIN - 12) / _CHAR),
    )


# -- a chart with no data yet, or none at all


class _Loading(NamedTuple):
    """The data is on the way: grey bars, and the ``text`` the drawing is described by."""

    text: str


class _Vacant(NamedTuple):
    """There is no data: the plot stays and the ``text`` stands in it."""

    text: str


# the lengths of the grey bars, as the share of the plot they reach
_PLACEHOLDER_BARS: Final[Sequence[float]] = (0.8, 0.55, 0.7, 0.35, 0.5)


def _blank_chart(
    heading: str,
    description: str | None,
    labels: Sequence[str],
    *,
    vertical: bool,
    state: _Loading | _Vacant,
    ident: str | None,
) -> Node:
    """The plot of a chart without values: the gridlines (no numbers), the ``labels`` of the
    categories when there are any, and the bars or the line of text of the ``state``."""
    named: bool = bool(labels)
    count: int = len(labels) or len(_PLACEHOLDER_BARS)
    if vertical:
        plane: _Plane = _Plane(
            True,
            _RIGHT,
            _TOP,
            _WIDTH - _RIGHT,
            _HEIGHT - _BOTTOM,
            _Axis(0, 1, _HEIGHT - _BOTTOM, _TOP),
        )
        band: float = (_WIDTH - 2 * _RIGHT) / count
        height: float = _HEIGHT
        # many columns, or the points of a line, are stood for by a few bars across the plot
        drawn: int = count if count <= _FEW_BARS else len(_PLACEHOLDER_BARS)
        slot: float = band * count / drawn
        thickness: float = min(_BAR_WIDE, slot * 0.7)

    else:
        left: float = _CATEGORY_MARGIN if named else _RIGHT
        band = _BAR + 18
        height = 8 + _BOTTOM + band * count
        plane = _Plane(
            False, left, 8, _WIDTH - _RIGHT, height - _BOTTOM, _Axis(0, 1, left, _WIDTH - _RIGHT)
        )
        drawn, slot, thickness = count, band, _BAR

    gridlines: Sequence[Node] = [plane.grid(index / (_TICKS - 1), _GRID) for index in range(_TICKS)]
    match state:
        case _Loading():
            start: float = plane.left if vertical else plane.top
            marks: Sequence[Node] = [
                plane.bar(
                    0,
                    _PLACEHOLDER_BARS[index % len(_PLACEHOLDER_BARS)],
                    round(start + slot * index + (slot - thickness) / 2, 2),
                    thickness,
                    _PLACEHOLDER,
                    radius=_RADIUS,
                )
                for index in range(drawn)
            ]
            overlay: Node = None

        case _Vacant():
            marks = ()
            overlay = htmx.div(
                state.text,
                aria_hidden=True,
                css=_OVERLAY_VERTICAL
                if vertical
                else _OVERLAY_NAMED_ROWS
                if named
                else _OVERLAY_ROWS,
            )

    drawing: Node = _root(
        heading,
        state.text,
        _WIDTH,
        height,
        _BARS,
        *gridlines,
        *marks,
        *_bar_names(plane, band, labels),
        ident=ident,
    )
    return _chart_figure(
        heading,
        description,
        _plot(htmx.div(drawing, overlay, css=_FRAME)),
        ident=ident,
        pending=isinstance(state, _Loading),
    )


def _pending_text(pending: ChartPending, words: ChartText, /) -> str:
    if pending.labels:
        # ``bar_chart`` took them out
        raise MarkupError("The labels of a ChartPending are for a bar_chart")

    return words.loading if pending.text is None else pending.text


def _bar_columns(series: Sequence[Series], *, totals: bool, text: ChartText) -> Sequence[_Column]:
    """The value of one series, else every series and, stacked, the total."""
    if len(series) == 1:
        return (_Column(text.value_head, None),)

    return (
        *(_Column(item.name, index) for index, item in enumerate(series)),
        *((_Column(text.total_head, None),) if totals else ()),
    )


def _bar_shares(values: Sequence[float], /) -> Sequence[str] | None:
    """The share of each value in their total - ``None`` where the total is zero."""
    if any(value < 0 for value in values):
        raise MarkupError("A bar chart with show_share takes values which are not negative")

    total: float = sum(values)
    return [_percent(value / total) for value in values] if total > 0 else None


def _bar_table(
    categories: Sequence[str],
    series: Sequence[Series],
    columns: Sequence[_Column],
    *,
    sums: Sequence[float] | None,
    title: str,
    data_label: str,
    write: Callable[[float], str],
    text: ChartText,
) -> Node:
    rows: Sequence[Sequence[Child]] = [
        [
            label,
            *(write(item.values[index]) for item in series),
            *([write(sums[index])] if sums is not None else []),
        ]
        for index, label in enumerate(categories)
    ]
    return _data_table(text.category_head, columns, rows, title=title, data_label=data_label)


def _bar_figure(  # noqa: PLR0913 - the options of both bar charts, read by the two callers
    heading: str,
    description: str | None,
    categories: Sequence[str],
    series: Sequence[Series] | ChartPending,
    *,
    orientation: Orientation,
    stacked: bool,
    summary: str | None,
    format: Callable[[float], str],  # noqa: A002
    data_label: str,
    empty: str,
    text: ChartText,
    ident: str | None,
    shares: Sequence[str] | None = None,
) -> Node:
    if orientation not in ("vertical", "horizontal"):
        raise MarkupError(f"Unknown orientation: {orientation!r}")

    vertical: bool = orientation == "vertical"
    if isinstance(series, ChartPending):
        return _blank_chart(
            heading,
            description,
            categories,
            vertical=vertical,
            state=_Loading(_pending_text(series, text)),
            ident=ident,
        )

    if not categories or not series:
        return _blank_chart(
            heading, description, categories, vertical=vertical, state=_Vacant(empty), ident=ident
        )

    spans: Sequence[Sequence[_Bar]] = _intervals(series, len(categories), stacked=stacked)
    low: float = min(0.0, *(bar.low for group in spans for bar in group))
    high: float = max(0.0, *(bar.high for group in spans for bar in group))
    drawn: int = 1 if stacked else len(series)
    # values are written at the bars, and the totals above the stacks, when there are few of them
    # - a negative value needs room beyond its bar for the text, which the axis keeps
    few: bool = len(categories) * drawn <= _FEW_BARS
    labelled: bool = few and not stacked
    if labelled and low < 0:
        low -= (high - low) * _LABEL_ROOM

    # a stack of several series has a total - in the table always, above the stack where the
    # columns are few
    sums: Sequence[float] | None = (
        _totals(series, len(categories)) if stacked and len(series) > 1 else None
    )
    totals: Sequence[float] | None = sums if few else None
    ticks: Sequence[float] = _nice_ticks(low, high if high > low else 1.0)
    plane, band, height, fits = _bar_plane(
        vertical=vertical,
        ticks=ticks,
        texts=[format(total) for total in totals]
        if totals is not None
        else [format(value) for item in series for value in item.values],
        count=len(categories),
        drawn=drawn,
        labelled=labelled or totals is not None,
        write=format,
    )
    # beside a horizontal bar the labels have the right margin; above a vertical one they fit
    # the band, or are not written
    room: int | None = (
        None if plane.vertical else int((_WIDTH - plane.right - _RIGHT) / _CHAR + 1e-6)
    )
    # the bars of a vertical group take 70% of the band, the gaps among them at most a quarter
    gap: float = min(_GAP, band * 0.7 / (4 * drawn)) if plane.vertical else _GAP
    bars: _Bars = _Bars(
        plane,
        band,
        _BAR if not plane.vertical else min(_BAR_WIDE, (band * 0.7 - gap * (drawn - 1)) / drawn),
        gap,
        stacked,
        labelled and fits,
        totals if fits else None,
        series,
        format,
        room,
    )
    drawn_summary: str = (
        summary if summary is not None else _bar_summary(categories, series, format, text)
    )
    columns: Sequence[_Column] = _bar_columns(series, totals=sums is not None, text=text)
    drawing: Node = _root(
        heading,
        drawn_summary,
        _WIDTH,
        height,
        _BARS,
        *_value_axis(plane, ticks, format),
        *(
            bars.group(index, group, None if shares is None else shares[index])
            for index, group in enumerate(spans)
        ),
        *_bar_names(plane, band, categories),
        ident=ident,
    )
    return _chart_figure(
        heading,
        description,
        _legend([_swatch_item(index, item.name) for index, item in enumerate(series)], _LEGEND_ROW)
        if len(series) > 1
        else None,
        _plot(
            _showing(
                drawing,
                # the tip of a horizontal bar stands beside it, over the end of none of the others
                kind=CHART_MARKS if plane.vertical else CHART_ROWS,
                title=heading,
                base=_base_id(heading, drawn_summary, ident),
                columns=columns if shares is None else (*columns, _Column(text.share_head, None)),
                text=text,
                css=_FRAME,
            )
        ),
        _bar_table(
            categories,
            series,
            columns,
            sums=sums,
            title=heading,
            data_label=data_label,
            write=format,
            text=text,
        ),
        ident=ident,
    )


@adopts_id
def bar_chart(
    title: str,
    *,
    data: Sequence[Datum] | ChartPending,
    description: str | None = None,
    orientation: Orientation = "vertical",
    show_share: bool = False,
    summary: str | None = None,
    format: Callable[[float], str] = _plain,  # noqa: A002
    data_label: str | None = None,
    empty: str | None = None,
    text: ChartText | None = None,
    id: str | Target | None = None,  # noqa: A002
) -> Node:
    """A bar chart of one series as a figure: the drawing and the data as a table.

    ``data`` is a ``Datum`` (label and value) for each bar; for several series of bars - side
    by side or stacked - use ``grouped_bar_chart``. The value axis has round ticks and gridlines,
    always includes zero and draws negative values below (``vertical``) or left of
    (``horizontal``) the baseline. Values are written at the bars when there are few of them.
    Long labels are shortened with an ellipsis in the drawing - the table holds the whole text.
    With the client script the drawing is one stop of the focus, and the bar under the pointer, a
    tapped one, or the one the arrow keys reach (``Home`` and ``End`` too) stays, the others fade,
    and a tip shows its row of the table, which a polite live region says; Escape hides it until
    the pointer reaches another bar or leaves the chart. The words of the keys are ``key_hint`` of
    the ``text``. Without the script the drawing takes no focus.

    ``show_share`` adds the share of the bar in the total to the tip, for values which are parts of
    a whole (counts, amounts - not averages); nothing is added while the total is zero.

    The drawing is named by the ``title`` and described by ``summary`` (what is the highest and
    the lowest, when not given); the table is folded under ``data_label``, so every value is
    available without the drawing. ``format`` writes a value as text. ``description`` is the muted
    line under the title (the period, the unit) - the ``summary`` describes the drawing. Without
    data the plot stays, with its gridlines and no numbers, and the ``empty`` text stands in it.
    While the data is on the way, give a ``ChartPending`` as ``data``: grey bars, no table, over
    the names of the bars where it has their ``labels``.
    The other words - table heads and the generated summary - are ``text``. The
    drawing fills its place up to 520px and shrinks with its text where the place is narrower
    (18px text at 520px, 10px at 300px); nothing scrolls.

    ``id`` is the id of the figure - what a ``Target`` of it points at; the ids of the drawing's
    name and description are made from it (``<id>-title``, ``<id>-desc``). Without it the figure
    has no id and they come from the title and the summary - so a page which shows the same chart
    twice gives each an ``id``.
    More than 200 categories, a label which is empty, values which are not finite numbers and a
    negative one with ``show_share`` are a ``MarkupError``; ``text`` is a ``ChartText``,
    ``Texts.chart`` of the context when not given.
    """
    heading: str = _checked_title(title)
    texts: Texts = state_of(Texts)
    words: ChartText = _checked_text(texts.chart if text is None else text)
    data_label = texts.bar_chart_data_label if data_label is None else data_label
    empty = texts.bar_chart_empty if empty is None else empty
    ident: str | None = own_id(id, what="Chart id")
    if isinstance(data, ChartPending):
        categories: Sequence[str] = _checked_categories(data.labels)
        groups: Sequence[Series] | ChartPending = data.updating(labels=())
        shares: Sequence[str] | None = None

    else:
        categories, values = _pairs_input(data)
        groups = (Series(name=heading, values=values),) if values else ()
        shares = _bar_shares(values) if show_share else None

    return _bar_figure(
        heading,
        optional_name(description, what="A chart description"),
        categories,
        groups,
        orientation=orientation,
        stacked=False,
        summary=summary,
        format=format,
        data_label=data_label,
        empty=empty,
        text=words,
        ident=ident,
        shares=shares,
    )


@adopts_id
def grouped_bar_chart(
    title: str,
    *,
    labels: Sequence[str],
    series: Sequence[Series] | ChartPending,
    description: str | None = None,
    stacked: bool = False,
    orientation: Orientation = "vertical",
    summary: str | None = None,
    format: Callable[[float], str] = _plain,  # noqa: A002
    data_label: str | None = None,
    empty: str | None = None,
    text: ChartText | None = None,
    id: str | Target | None = None,  # noqa: A002
) -> Node:
    """A bar chart of several ``Series`` over the category ``labels``, side by side or ``stacked``.

    Each series has a value for each label and its own colour, named in the legend; a gap lies
    between the bars and the segments, which shows what is behind the chart. Stacked, the positives
    go up from zero and the negatives down from zero, apart; the table then has a total column, and
    the net total of each stack is written above it - written by ``format``, where the values are
    written at the bars of a ``bar_chart``: when there are few columns. Everything else - axis,
    labels, ``description``, ``summary``, ``format``, ``data_label``, ``empty``, ``text``, ``id``, a
    ``ChartPending`` as the ``series``, the size of the text - is as for ``bar_chart``.
    More than 6 series or 200 categories and series which do not match the labels are a
    ``MarkupError``.
    """
    heading: str = _checked_title(title)
    texts: Texts = state_of(Texts)
    words: ChartText = _checked_text(texts.chart if text is None else text)
    data_label = texts.grouped_bar_chart_data_label if data_label is None else data_label
    empty = texts.grouped_bar_chart_empty if empty is None else empty
    ident: str | None = own_id(id, what="Chart id")
    categories, groups = _grouped_input(labels, series)
    return _bar_figure(
        heading,
        optional_name(description, what="A chart description"),
        categories,
        groups,
        orientation=orientation,
        stacked=stacked,
        summary=summary,
        format=format,
        data_label=data_label,
        empty=empty,
        text=words,
        ident=ident,
    )


# -- line chart

# the shapes of markers: the points of a polygon around the center, in units of the drawing
_SHAPES: Final[Sequence[Sequence[tuple[float, float]]]] = (
    (),
    (),
    ((0, -4.5), (4.2, 3), (-4.2, 3)),
    ((0, -4.5), (4.5, 0), (0, 4.5), (-4.5, 0)),
    ((0, 4.5), (4.2, -3), (-4.2, -3)),
    (
        (-1.5, -4.5),
        (1.5, -4.5),
        (1.5, -1.5),
        (4.5, -1.5),
        (4.5, 1.5),
        (1.5, 1.5),
        (1.5, 4.5),
        (-1.5, 4.5),
        (-1.5, 1.5),
        (-4.5, 1.5),
        (-4.5, -1.5),
        (-1.5, -1.5),
    ),
)


def _marker(shape: int, x: float, y: float, style: Style, /) -> Node:
    """The marker of a series: a circle, square, triangle, diamond, inverted triangle or plus."""
    x, y = round(x, 2), round(y, 2)
    index: int = shape % _PALETTE
    if index == 0:
        return svg.circle(cx=x, cy=y, r=4, css=style)

    if index == 1:
        return svg.rect(x=round(x - 4, 2), y=round(y - 4, 2), width=8, height=8, css=style)

    return svg.polygon(
        points=[(round(x + dx, 2), round(y + dy, 2)) for dx, dy in _SHAPES[index]], css=style
    )


def _line_mark(index: int, /) -> Node:
    """The mark of a series in the legend: a stretch of its line, with its marker."""
    return svg.svg(
        svg.line(
            x1=0,
            y1=5,
            x2=20,
            y2=5,
            stroke_dasharray=_DASHES[index],
            vector_effect="non-scaling-stroke",
            css=_STROKES[index],
        ),
        _marker(index, 10, 5, _FILLS[index]),
        view_box=(0, 0, 20, 10),
        aria_hidden=True,
        focusable="false",
        css=_LEGEND_MARK,
    )


def _path(points: Sequence[tuple[float, float]], /) -> str:
    return "M" + "L".join(f"{_n(x)} {_n(y)}" for x, y in points)


def _line_group(
    index: int,
    points: Sequence[tuple[float, float]],
    *,
    floor: float | None,
    marked: Sequence[int],
) -> Node:
    """A series: the area below when ``floor`` is given, the line - a polyline, whose points the
    client script reads, even of one point, which draws nothing - and the ``marked`` points."""
    parts: MutableSequence[Node] = []
    if floor is not None and len(points) > 1:
        parts.append(
            svg.path(
                d=f"{_path(points)}L{_n(points[-1][0])} {_n(floor)}"
                f"L{_n(points[0][0])} {_n(floor)}Z",
                css=_AREAS[index],
            )
        )

    parts.append(
        svg.polyline(
            points=[(round(x, 2), round(y, 2)) for x, y in points],
            stroke_dasharray=_DASHES[index],
            vector_effect="non-scaling-stroke",
            css=_STROKES[index],
        )
    )
    parts.extend(_marker(index, *points[position], _FILLS[index]) for position in marked)
    return svg.g(*parts)


def _marked(count: int, markers: bool | None, /) -> Sequence[int]:
    """The points drawn with a marker: every one, the first and the last (``None``), or none - but
    a single point, which is no line, always."""
    match markers:
        case True:
            return range(count)

        case None:
            return sorted({0, count - 1})

        case False:
            return (0,) if count == 1 else ()


@adopts_id
def line_chart(
    title: str,
    *,
    labels: Sequence[str],
    series: Sequence[Series] | ChartPending,
    description: str | None = None,
    area: bool = False,
    markers: bool | None = None,
    summary: str | None = None,
    format: Callable[[float], str] = _plain,  # noqa: A002
    data_label: str | None = None,
    empty: str | None = None,
    text: ChartText | None = None,
    id: str | Target | None = None,  # noqa: A002
) -> Node:
    """A line chart as a figure: the drawing, a legend, and the data as a table.

    One line for each ``Series``, a value for each of the ``labels`` (evenly spaced). Series are
    told apart by colour, by a dash pattern and by the shape of their markers, so colour is never
    the only carrier; the legend, an HTML list over the drawing, shows the same marks.
    ``markers`` are drawn at the first and the last point when not given, at every point with
    ``True`` and at none with ``False`` (a single point always has one). The client script draws a
    crosshair, with a marker of each line, at the point nearest to the pointer or reached by the
    arrow keys, and a tip with the values of every series there, above the plot, as for
    ``bar_chart``. ``area``
    fills below the lines, from zero. Strokes keep their width when the drawing scales.
    Each line is also named at its end, in the margin right of the plot, when the ends are far
    enough apart for the names not to touch - else the legend alone names them. ``description`` is
    the muted line under the title; a ``ChartPending`` as the ``series`` is as for ``bar_chart``.

    ``summary`` describes the drawing (the span of the values, when not given), the table under
    ``data_label`` holds every value, ``format`` writes a value as text, and without data the
    ``empty`` text stands in the plot. The other words - table heads and the generated summary - are
    ``text``; ``id`` and the size of the text are as for ``bar_chart``. More than 6 series or 2000
    points, series which do not match the labels and values which are not finite numbers are a
    ``MarkupError``.
    """
    heading: str = _checked_title(title)
    texts: Texts = state_of(Texts)
    words: ChartText = _checked_text(texts.chart if text is None else text)
    data_label = texts.line_chart_data_label if data_label is None else data_label
    empty = texts.line_chart_empty if empty is None else empty
    ident: str | None = own_id(id, what="Chart id")
    subtitle: str | None = optional_name(description, what="A chart description")
    names: Sequence[str] = _checked_labels(labels)
    if len(names) > _MAX_POINTS:
        raise MarkupError(f"A line chart shows at most {_MAX_POINTS} points")

    if isinstance(series, ChartPending):
        return _blank_chart(
            heading,
            subtitle,
            names,
            vertical=True,
            state=_Loading(_pending_text(series, words)),
            ident=ident,
        )

    lines: Sequence[Series] = _checked_series(series)
    if any(len(item.values) != len(names) for item in lines):
        raise MarkupError("Every series needs a value for each label")

    if not names or not lines:
        return _blank_chart(
            heading, subtitle, names, vertical=True, state=_Vacant(empty), ident=ident
        )

    count: int = len(names)
    every: Sequence[float] = [value for item in lines for value in item.values]
    low: float = min(every)
    high: float = max(every)
    ticks: Sequence[float] = _nice_ticks(
        min(low, 0.0) if area else low, max(high, 0.0) if area else high
    )
    left: float = _tick_margin(ticks, format)
    axis: _Axis = _Axis(ticks[0], ticks[-1], _HEIGHT - _BOTTOM, _TOP)
    # a line is named at its end when no two ends are so close that the names would touch
    ends: Sequence[float] = sorted(axis.at(item.values[-1]) for item in lines)
    named: bool = all(after - before >= _END_SPACE for before, after in itertools.pairwise(ends))
    room: float = (
        min(_CHAR * max(len(item.name) for item in lines), _TEXT_MARGIN - _RIGHT) if named else 0
    )
    right: float = _WIDTH - _RIGHT - (room + _END_GAP if named else 0)
    plane: _Plane = _Plane(True, left, _TOP, right, _HEIGHT - _BOTTOM, axis)
    # the points are inset a little, so a marker at the edge is not cut
    first: float = left + 8
    spread: float = right - 8 - first
    spacing: float = spread / (count - 1) if count > 1 else spread

    def at(index: int, /) -> float:
        return first + spacing * index if count > 1 else first + spread / 2

    marked: Sequence[int] = _marked(count, markers)
    floor: float | None = axis.at(max(axis.low, min(0.0, axis.high))) if area else None
    groups: Sequence[Node] = [
        _line_group(
            index,
            [(at(position), axis.at(value)) for position, value in enumerate(item.values)],
            floor=floor,
            marked=marked,
        )
        for index, item in enumerate(lines)
    ]
    # the crosshair and the markers of the point the client script shows, which it moves there
    cross: Node = svg.g(
        svg.line(
            x1=0,
            y1=_TOP,
            x2=0,
            y2=_HEIGHT - _BOTTOM,
            stroke_dasharray="2 2",
            vector_effect="non-scaling-stroke",
            css=_CROSS_LINE,
        ),
        *(_marker(index, 0, 0, _FILLS[index]) for index in range(len(lines))),
        data={CHART_CROSS: ""},
        css=_CROSS,
    )
    drawn_summary: str = (
        summary
        if summary is not None
        else words.line_summary.format(
            series=len(lines),
            names=", ".join(item.name for item in lines),
            points=count,
            first=names[0],
            last=names[-1],
            low=format(min(every)),
            high=format(max(every)),
        )
    )
    drawing: Node = _root(
        heading,
        drawn_summary,
        _WIDTH,
        _HEIGHT,
        _BARS,
        *_value_axis(plane, ticks, format),
        *groups,
        cross,
        *(
            svg.text(
                _truncate(item.name, int(room / _CHAR + 1e-6)),
                x=round(right + _END_GAP, 2),
                y=round(axis.at(item.values[-1]), 2),
                dominant_baseline="central",
                css=_VALUE_TEXT,
            )
            for item in lines
            if named
        ),
        *_point_labels(names, spacing, at, plane.bottom + _LABEL_DROP),
        ident=ident,
    )
    columns: Sequence[_Column] = [_Column(item.name, index) for index, item in enumerate(lines)]
    return _chart_figure(
        heading,
        subtitle,
        _legend(
            [htmx.li(_line_mark(index), htmx.span(item.name)) for index, item in enumerate(lines)],
            _LEGEND_ROW,
        ),
        _plot(
            _showing(
                drawing,
                kind=CHART_LINES,
                title=heading,
                base=_base_id(heading, drawn_summary, ident),
                columns=columns,
                text=words,
                css=_FRAME,
            )
        ),
        _data_table(
            words.category_head,
            columns,
            [
                [label, *(format(item.values[index]) for item in lines)]
                for index, label in enumerate(names)
            ],
            title=heading,
            data_label=data_label,
        ),
        ident=ident,
    )


# -- donut chart

# the ring is 20 thick, of outer radius 72; between two slices lies a gap of 1.5 units - 2px where
# the drawing is shown 200px wide (below) - as wide at the hole as at the rim
_CENTER: Final = 76.0
_OUTER: Final = 72.0
_INNER: Final = 52.0
_SEAM: Final = 1.5


def _donut_angles(values: Sequence[float], /) -> Sequence[float]:
    """The angle of each slice in degrees, adding up to 360 - all zero when the total is."""
    total: float = sum(values)
    if total <= 0:
        return [0.0 for _ in values]

    angles: MutableSequence[float] = []
    before: float = 0.0
    running: float = 0.0
    for index, value in enumerate(values):
        running += value
        edge: float = _FULL if index == len(values) - 1 else _FULL * running / total
        angles.append(edge - before)
        before = edge

    return angles


def _point_on_circle(radius: float, degrees: float, /) -> tuple[float, float]:
    radians: float = math.radians(degrees)
    return (
        round(_CENTER + radius * math.sin(radians), 2),
        round(_CENTER - radius * math.cos(radians), 2),
    )


def _on_circle(radius: float, degrees: float, /) -> str:
    x, y = _point_on_circle(radius, degrees)
    return f"{_n(x)} {_n(y)}"


def _within_seams(start: float, sweep: float, radius: float, /) -> tuple[float, float]:
    """Where the arc of a slice at ``radius`` starts and how far it sweeps: each edge is half a seam
    off the radius of the slice's edge, parallel to it - an arc narrower than the seams is none,
    at the middle of the slice."""
    inset: float = math.degrees(math.asin(_SEAM / 2 / radius))
    span: float = max(sweep - 2 * inset, 0.0)
    return start + (sweep - span) / 2, span


def _slice(start: float, sweep: float, /) -> str:
    """The path of a slice of the ring, from the angle ``start`` (from the top, clockwise) - a whole
    ring when it is all of it, else apart from the slices beside it by the seams."""
    outer: str = f"{_n(_OUTER)} {_n(_OUTER)}"
    inner: str = f"{_n(_INNER)} {_n(_INNER)}"
    if sweep >= _FULL - 1e-6:
        # one arc cannot draw a whole circle: two halves, the hole in the opposite direction
        return (
            f"M{_on_circle(_OUTER, 0)}A{outer} 0 1 1 {_on_circle(_OUTER, _HALF)}"
            f"A{outer} 0 1 1 {_on_circle(_OUTER, 0)}Z"
            f"M{_on_circle(_INNER, 0)}A{inner} 0 1 0 {_on_circle(_INNER, _HALF)}"
            f"A{inner} 0 1 0 {_on_circle(_INNER, 0)}Z"
        )

    rim, rim_span = _within_seams(start, sweep, _OUTER)
    hole, hole_span = _within_seams(start, sweep, _INNER)
    return (
        f"M{_on_circle(_OUTER, rim)}"
        f"A{outer} 0 {int(rim_span > _HALF)} 1 {_on_circle(_OUTER, rim + rim_span)}"
        f"L{_on_circle(_INNER, hole + hole_span)}"
        f"A{inner} 0 {int(hole_span > _HALF)} 0 {_on_circle(_INNER, hole)}Z"
    )


# the drawing is shown 12.5rem wide, 200px, so its 152 units are 1.3px each: the small text of the
# hole, 14 units, is 18px - as big as the text of the other charts at their widest.
# The longest text of the hole, which is about 104 units wide
_CENTER_LONG: Final = 6
_CENTER_MAX: Final = 12


def _donut_shapes(angles: Sequence[float], center: str, note: str | None) -> Sequence[Node]:
    shapes: MutableSequence[Node] = []
    if not any(angles):
        shapes.append(
            svg.circle(
                cx=_CENTER,
                cy=_CENTER,
                r=(_OUTER + _INNER) / 2,
                css=_TRACK,
            )
        )

    start: float = 0.0
    for index, sweep in enumerate(angles):
        # a slice is a mark of its row of the table, which a part too small to draw has not
        if sweep > 0:
            shapes.append(
                svg.path(
                    d=_slice(start, sweep),
                    vector_effect="non-scaling-stroke",
                    data={CHART_MARK: str(index)},
                    css=_BLOCKS[index],
                )
            )

        start += sweep

    if center:
        shapes.append(
            svg.text(
                _truncate(center, _CENTER_MAX),
                x=_CENTER,
                y=_CENTER if note is None else _CENTER - 9,
                text_anchor="middle",
                dominant_baseline="central",
                css=_CENTER_TEXT if len(center) <= _CENTER_LONG else _CENTER_SMALL,
            )
        )

    if note is not None:
        shapes.append(
            svg.text(
                _truncate(note, _CENTER_MAX),
                x=_CENTER,
                y=_CENTER + 15,
                text_anchor="middle",
                dominant_baseline="central",
                css=_CENTER_NOTE,
            )
        )

    return shapes


def _blank_donut(
    heading: str, description: str | None, state: _Loading | _Vacant, *, ident: str | None
) -> Node:
    """A grey ring: the data is on the way, or there is none - then its text stands in the hole."""
    drawing: Node = _root(
        heading,
        state.text,
        152,
        152,
        _DONUT,
        svg.circle(cx=_CENTER, cy=_CENTER, r=(_OUTER + _INNER) / 2, css=_PLACEHOLDER_RING),
        ident=ident,
    )
    match state:
        case _Loading():
            return _chart_figure(
                heading,
                description,
                _plot(htmx.div(drawing, css=_DONUT_FRAME)),
                ident=ident,
                pending=True,
            )

        case _Vacant():
            return _chart_figure(
                heading,
                description,
                _plot(
                    htmx.div(
                        drawing,
                        htmx.div(state.text, aria_hidden=True, css=_OVERLAY_HOLE),
                        css=_DONUT_FRAME,
                    )
                ),
                ident=ident,
            )


@adopts_id
def donut_chart(
    title: str,
    *,
    data: Sequence[Datum] | ChartPending,
    description: str | None = None,
    center: str | None = None,
    center_description: str | None = None,
    summary: str | None = None,
    format: Callable[[float], str] = _plain,  # noqa: A002
    data_label: str | None = None,
    empty: str | None = None,
    text: ChartText | None = None,
    id: str | Target | None = None,  # noqa: A002
) -> Node:
    """A donut chart as a figure: the ring, a legend with the share of each part, and a table.

    ``data`` is a ``Datum`` for each part, with values which are not negative, at most 6 - group the
    rest as one part. The slices start at the top and run clockwise, each in its colour, a 2px gap
    between them, which shows what is behind the chart; the legend, so no part is told by colour
    alone, writes the swatch, the name, the value and the percentage of every part, also of those
    too small to see; when every value is zero the ring is empty. The slice under the pointer, or
    reached by the keys, stays while the others fade, with a tip of its value and share, as for
    ``bar_chart``.

    The hole holds the ``center`` text - short, up to 12 characters. Without it the hole shows the
    total, written by ``format`` (the shares of the parts add up to 100%, which says nothing); an
    empty ``center`` leaves the hole empty. ``center_description`` is a second, muted line under
    it, cut at 12 characters too - with an empty ``center`` it is a ``MarkupError``.
    ``description`` is the muted line under the title. The percentages are rounded to one decimal
    each, so the texts shown may add up to a little more or less than 100%.

    ``summary`` describes the ring (the total and the largest part, when not given), the table
    under ``data_label`` holds every value, ``format`` writes a value as text, and without data
    the ``empty`` text is shown. The other words - table heads and the generated summary - are
    ``text``; ``id`` is as for ``bar_chart``. Without data the ring is grey, the ``empty`` text
    stands in its hole and there is no legend or table; a ``ChartPending`` as ``data`` draws the
    same ring, ``aria-busy``, as for ``bar_chart``. Negative or non-finite values and more than 6
    parts are a ``MarkupError``.
    """
    heading: str = _checked_title(title)
    texts: Texts = state_of(Texts)
    words: ChartText = _checked_text(texts.chart if text is None else text)
    data_label = texts.donut_chart_data_label if data_label is None else data_label
    empty = texts.donut_chart_empty if empty is None else empty
    ident: str | None = own_id(id, what="Chart id")
    subtitle: str | None = optional_name(description, what="A chart description")
    if center == "" and center_description is not None:
        raise MarkupError("A donut chart with an empty center has no room for a center_description")

    note: str | None = optional_name(center_description, what="A donut center_description")
    if isinstance(data, ChartPending):
        return _blank_donut(heading, subtitle, _Loading(_pending_text(data, words)), ident=ident)

    if isinstance(data, str):
        raise MarkupError("Data is a sequence of Datum")

    pairs: Sequence[tuple[str, float]] = _checked_pairs(tuple(data))
    if len(pairs) > _PALETTE:
        raise MarkupError(
            f"A donut chart shows at most {_PALETTE} parts, one for each of its colours"
        )

    if any(value < 0 for _, value in pairs):
        raise MarkupError("A donut chart takes values which are not negative")

    if not pairs:
        return _blank_donut(heading, subtitle, _Vacant(empty), ident=ident)

    values: Sequence[float] = [value for _, value in pairs]
    total: float = sum(values)
    shares: Sequence[float] = [value / total if total > 0 else 0.0 for value in values]
    largest: int = max(range(len(pairs)), key=lambda index: values[index])
    drawn_summary: str = (
        summary
        if summary is not None
        else (
            words.donut_summary.format(
                parts=len(pairs),
                total=format(total),
                label=pairs[largest][0],
                share=_percent(shares[largest]),
            )
            if total > 0
            else words.donut_zero_summary.format(parts=len(pairs), total=format(total))
        )
    )
    columns: Sequence[_Column] = (
        _Column(words.value_head, None),
        _Column(words.share_head, None),
    )
    drawing: Node = _root(
        heading,
        drawn_summary,
        152,
        152,
        _DONUT,
        *_donut_shapes(_donut_angles(values), format(total) if center is None else center, note),
        ident=ident,
    )
    return _chart_figure(
        heading,
        subtitle,
        _plot(
            _showing(
                drawing,
                kind=CHART_MARKS,
                title=heading,
                base=_base_id(heading, drawn_summary, ident),
                columns=columns,
                text=words,
                css=_DONUT_FRAME,
            ),
            _legend(
                [
                    _swatch_item(index, label, format(value), _percent(share))
                    for index, ((label, value), share) in enumerate(zip(pairs, shares, strict=True))
                ],
                _LEGEND,
            ),
        ),
        _data_table(
            words.category_head,
            columns,
            [
                [label, format(value), _percent(share)]
                for (label, value), share in zip(pairs, shares, strict=True)
            ],
            title=heading,
            data_label=data_label,
        ),
        ident=ident,
    )


# -- sparkline


# the size of the drawing in units, and its style
_SPARK_SIZES: Final[Mapping[ButtonSize, tuple[int, int, Style]]] = {
    "small": (64, 20, _SPARK_SMALL),
    "medium": (96, 28, _SPARK),
}


def sparkline(
    *values: float,
    label: str,
    size: ButtonSize = "medium",
    format: Callable[[float], str] = _plain,  # noqa: A002
    empty: str | None = None,
    text: ChartText | None = None,
) -> Node:
    """A small line of the ``values`` for the flow of a text - no axes, no table.

    ``size`` is ``medium``, 96 by 28px - beside a number in a tile - or ``small``, 64 by 20px, in
    a line of text.

    It is an image for assistive technology, named by ``label`` and the first, last, lowest and
    highest value (the ``sparkline`` template of ``text``): a trend at a glance, not the place to
    read values from - show them next to it, or draw a ``line_chart`` for them. ``format`` writes
    a value as text. Without values the ``empty`` text is shown, ``None`` being
    ``sparkline_empty`` of ``Texts``. Values which are not finite numbers, or more than 2000, are
    a ``MarkupError``.
    """
    name: str = _checked_title(label, what="A sparkline label")
    words: ChartText = _checked_text(state_of(Texts).chart if text is None else text)
    numbers: Sequence[float] = [_finite(value, "A value") for value in values]
    if not numbers:
        return htmx.span(state_of(Texts).sparkline_empty if empty is None else empty, css=MUTED)

    if len(numbers) > _MAX_POINTS:
        raise MarkupError(f"A sparkline shows at most {_MAX_POINTS} values")

    width, height, look = _SPARK_SIZES[size]
    low: float = min(numbers)
    high: float = max(numbers)
    # the line keeps 2 units from the sides and 3 from the top and the bottom, for its stroke and
    # the last point
    points: Sequence[tuple[float, float]] = (
        [(2.0, height / 2), (width - 4.0, height / 2)]
        if len(numbers) == 1 or high == low
        else [
            (
                2 + (width - 6) * index / (len(numbers) - 1),
                height - 3 - (height - 6) * (value - low) / (high - low),
            )
            for index, value in enumerate(numbers)
        ]
    )
    described: str = words.sparkline.format(
        label=name,
        count=len(numbers),
        first=format(numbers[0]),
        last=format(numbers[-1]),
        low=format(low),
        high=format(high),
    )
    last_x, last_y = points[-1]
    return svg.svg(
        svg.path(d=_path(points), vector_effect="non-scaling-stroke", css=_SPARK_STROKE),
        svg.circle(cx=round(last_x, 2), cy=round(last_y, 2), r=3, css=_SPARK_DOT),
        view_box=(0, 0, width, height),
        role="img",
        aria_label=described,
        focusable="false",
        css=look,
    )
