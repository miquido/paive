import math
from collections.abc import Callable, Mapping, MutableSequence, Sequence, Set
from hashlib import sha256
from string import Formatter
from typing import Annotated, Final, Literal, NamedTuple

from haiway import State, Verifier

from paive.components._base import Target, element_id
from paive.components._data import Column, table
from paive.components._layout import MUTED
from paive.formatting import decimal
from paive.markup import Child, MarkupError, Node, Style, Styles, htmx, svg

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

_WIDTH: Final = 640
_HEIGHT: Final = 300
_TOP: Final = 20
_RIGHT: Final = 14
_BOTTOM: Final = 30
# a character of the 12px text of the drawing, about
_CHAR: Final = 6.6
_CATEGORY_MARGIN: Final = 124
# the room a label of a category takes along an axis, in units of the drawing
_LABEL_SPACE: Final = 56
_FEW_BARS: Final = 12
# the share of the span of values which the axis adds below, for the labels of negative bars
_LABEL_ROOM: Final = 0.15
_FEW_POINTS: Final = 12
_TICKS: Final = 5
_PAIR: Final = 2
# the leaps of a round step: below the fraction, the step of a power of ten times the factor
_STEPS: Final[Sequence[tuple[float, int]]] = ((1.5, 1), (3, 2), (7, 5))
_FULL: Final = 360.0
_HALF: Final = 180.0

# a series is told by its dashes and the shape of its markers besides its colour
_DASHES: Final[Sequence[str | None]] = (
    None,
    "8 4",
    "2 4",
    "10 3 2 3",
    "4 2",
    "14 4 2 4 2 4",
)
# under forced colors every series is of one colour: how opaque it is tells bars and slices apart,
# alternating strong and faint like the luminance of the palette, and light enough for the dashed
# outline to show on it
_OPACITY: Final[Sequence[float]] = (0.7, 0.1, 0.55, 0.2, 0.4, 0.05)
_FORCED: Final = "(forced-colors: active)"


def _color(index: int, /) -> str:
    return f"var(--pv-chart-{index + 1})"


_FIGURE: Final = htmx.style(display="grid", gap="0.75rem", margin=0, min_width=0)
_CAPTION: Final = htmx.style(font_weight=600)
_PLOT: Final = htmx.style(
    display="flex", flex_wrap="wrap", align_items="center", gap="1rem 1.5rem", min_width=0
)
# The text of a drawing is 12 units of a viewBox 640 wide, so it is as big on the screen as the
# drawing is scaled. The drawing is never narrower than 590px and never wider than 700px: its text
# is 12 * 590 / 640 = 11.1px to 12 * 700 / 640 = 13.1px at any screen from 320 to 1440px, close to
# the body text (a drawing scaled to the width of a phone would have 6.5px, one filling a desktop
# 18px). Where the room is narrower than 590px the drawing keeps its size and the region around it
# scrolls sideways - a focusable, labelled region, so the keyboard reaches what is out of sight.
_DRAWING_MIN: Final = "590px"
_DRAWING_MAX: Final = "700px"
_REGION: Final = htmx.style(
    position="relative",
    flex="1 1 20rem",
    min_width=0,
    max_width=_DRAWING_MAX,
    overflow_x="auto",
    when={":focus-visible": {"outline": "2px solid var(--pv-accent)", "outline-offset": "2px"}},
)
_BARS: Final = htmx.style(
    display="block",
    width="100%",
    min_width=_DRAWING_MIN,
    max_width=_DRAWING_MAX,
    height="auto",
)
_DONUT: Final = htmx.style(
    display="block", flex="none", width="14rem", max_width="100%", height="auto"
)
_SPARK: Final = htmx.style(
    display="inline-block", width="6rem", height="1.5rem", vertical_align="middle"
)
_LEGEND: Final = htmx.style(
    display="grid",
    gap="0.35rem",
    margin=0,
    padding=0,
    list_style="none",
    font_size="0.875rem",
    when={
        " > li": {"display": "flex", "align-items": "center", "gap": "0.5rem"},
        " > li > span:last-child": {
            "color": "var(--pv-muted)",
            "font-variant-numeric": "tabular-nums",
        },
    },
)
_LEGEND_MARK: Final = htmx.style(
    display="block", flex="none", width="1.75rem", height="0.75rem", overflow="visible"
)
_DETAILS: Final = htmx.style(
    when={
        # a target of at least 24px (WCAG 2.5.8) - the text alone is 20px tall
        " > summary": {
            "cursor": "pointer",
            "min-block-size": "24px",
            "font-size": "0.875rem",
            "color": "var(--pv-muted)",
        },
        " > div": {"margin-top": "0.5rem"},
        " > p": {"margin-top": "0.5rem"},
    }
)
_TICK_TEXT: Final = htmx.style(
    fill="var(--pv-muted)", font_size="12px", font_variant_numeric="tabular-nums"
)
_VALUE_TEXT: Final = htmx.style(
    fill="var(--pv-text)", font_size="12px", font_variant_numeric="tabular-nums"
)
_CENTER_TEXT: Final = htmx.style(
    fill="var(--pv-text)", font_size="20px", font_weight=600, font_variant_numeric="tabular-nums"
)
_CENTER_SMALL: Final = htmx.style(
    fill="var(--pv-text)", font_size="14px", font_weight=600, font_variant_numeric="tabular-nums"
)
# the share written on a slice: the surface around the letters keeps them readable on any colour
_SLICE_TEXT: Final = htmx.style(
    fill="var(--pv-text)",
    stroke="var(--pv-surface)",
    stroke_width=3,
    stroke_linejoin="round",
    paint_order="stroke",
    font_size="12px",
    font_weight=600,
    font_variant_numeric="tabular-nums",
    media={_FORCED: {"fill": "CanvasText", "stroke": "Canvas"}},
)
_GRID: Final = htmx.style(stroke="var(--pv-border)", stroke_width=1)
_BASELINE: Final = htmx.style(
    stroke="var(--pv-border-strong)",
    stroke_width=1,
    media={_FORCED: {"stroke": "CanvasText"}},
)
_TRACK: Final = htmx.style(fill="none", stroke="var(--pv-border)", stroke_width=34)

# markers: the colour of the series, a thin gap of the surface around
_FILLS: Final[Sequence[Style]] = tuple(
    htmx.style(
        fill=_color(index),
        stroke="var(--pv-surface)",
        stroke_width=1,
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
# bars, slices and the swatches of the legend: the colour of the series, and an outline of the
# colour of the text in the dash pattern of the series - so no series is told by colour alone, in
# grayscale or under forced colors, where the pattern survives
_OUTLINE: Final = 1.5
_BLOCKS: Final[Sequence[Style]] = tuple(
    htmx.style(
        fill=_color(index),
        stroke="var(--pv-text)",
        stroke_width=_OUTLINE,
        stroke_dasharray=_DASHES[index] or "none",
        media={
            _FORCED: {
                "fill": "CanvasText",
                "fill-opacity": _OPACITY[index],
                "stroke": "CanvasText",
            }
        },
    )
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
        fill_opacity=0.15,
        stroke="none",
        media={_FORCED: {"fill": "CanvasText", "fill-opacity": 0.1}},
    )
    for index in range(_PALETTE)
)
_SPARK_STROKE: Final = htmx.style(
    fill="none",
    stroke=_color(0),
    stroke_width=1.5,
    stroke_linejoin="round",
    media={_FORCED: {"stroke": "CanvasText"}},
)
# every style above, for the application to declare them
STYLES: Final = Styles.of(
    _FIGURE,
    _CAPTION,
    _PLOT,
    _BARS,
    _DONUT,
    _SPARK,
    _REGION,
    _SPARK_STROKE,
    _LEGEND,
    _LEGEND_MARK,
    _DETAILS,
    _TICK_TEXT,
    _VALUE_TEXT,
    _CENTER_TEXT,
    _CENTER_SMALL,
    _SLICE_TEXT,
    _GRID,
    _BASELINE,
    _TRACK,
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
    if not value.strip():
        raise ValueError("The name of a series cannot be empty")

    return value


def _verified_label(value: str) -> str:
    if not value.strip():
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


def _plain(value: float, /) -> str:
    """A number as text without a locale: ``1 234``, ``0.5``, ``-3``."""
    # three decimals, and below one as many as keep three significant digits
    return decimal(
        value,
        places=3
        if abs(value) >= 1 or value == 0
        else min(10, 2 - math.floor(math.log10(abs(value)))),
    )


def _n(value: float, /) -> str:
    """A coordinate for path data - two decimals at most, no exponent, no ``-0``, no spaces."""
    return decimal(value, places=2).replace(" ", "")


def _percent(value: float, /) -> str:
    return f"{_n(round(value, 1))}%"


class ChartText(State):
    """The words of the charts which are not their data - to be written in the language of the page.

    Every field has an English default. The ``*_summary`` and ``sparkline`` fields are templates
    for the description of a drawing, formatted with the placeholders named below and no others
    (``{{`` and ``}}`` are literal braces); a chart refuses a template which uses another one.
    The values in the placeholders are written by the ``format`` of the chart.

    Parameters
    ----------
    category_head, value_head, total_head, share_head : str
        The heads of the columns of the table under a chart.
    categories : str
        The number of categories - ``{count}``.
    one_category : str
        The same for one category, with no placeholder.
    bar_summary : str
        A bar chart of one series - ``{categories}`` (the text of the number of them),
        ``{high_label}``, ``{high}``, ``{low_label}``, ``{low}``.
    bars_summary : str
        A bar chart of several series - ``{series}`` (their number), ``{names}``,
        ``{categories}``, ``{low}``, ``{high}``.
    line_summary : str
        A line chart - ``{series}``, ``{names}``, ``{points}``, ``{first}`` and ``{last}`` (the
        first and the last label), ``{low}``, ``{high}``.
    donut_summary : str
        A donut chart - ``{parts}``, ``{total}``, ``{label}`` and ``{share}`` of the largest part.
    donut_zero_summary : str
        A donut chart of zeros - ``{parts}``, ``{total}``.
    sparkline : str
        The accessible name of a sparkline - ``{label}``, ``{count}``, ``{first}``, ``{last}``,
        ``{low}``, ``{high}``.
    """

    category_head: str = "Category"
    value_head: str = "Value"
    total_head: str = "Total"
    share_head: str = "Share"
    categories: str = "{count} categories"
    one_category: str = "1 category"
    bar_summary: str = (
        "Bar chart of {categories}. Highest: {high_label}, {high}. Lowest: {low_label}, {low}."
    )
    bars_summary: str = (
        "Bar chart of {series} series ({names}) in {categories}, values from {low} to {high}."
    )
    line_summary: str = (
        "Line chart of {series} series ({names}) over {points} points, from {first} to {last}; "
        "values from {low} to {high}."
    )
    donut_summary: str = "Donut chart of {parts} parts, total {total}. Largest: {label}, {share}."
    donut_zero_summary: str = "Donut chart of {parts} parts, total {total}. All values are zero."
    sparkline: str = (
        "{label}: {count} values, first {first}, last {last}, lowest {low}, highest {high}"
    )


# the placeholders each template of a ChartText may use
_PLACEHOLDERS: Final[Mapping[str, Set[str]]] = {
    "categories": frozenset({"count"}),
    "one_category": frozenset(),
    "bar_summary": frozenset({"categories", "high_label", "high", "low_label", "low"}),
    "bars_summary": frozenset({"series", "names", "categories", "low", "high"}),
    "line_summary": frozenset({"series", "names", "points", "first", "last", "low", "high"}),
    "donut_summary": frozenset({"parts", "total", "label", "share"}),
    "donut_zero_summary": frozenset({"parts", "total"}),
    "sparkline": frozenset({"label", "count", "first", "last", "low", "high"}),
}


def _checked_text(text: ChartText, /) -> ChartText:
    if not isinstance(text, ChartText):  # pyright: ignore[reportUnnecessaryIsInstance]
        raise MarkupError("The text of a chart is a ChartText")

    for name in ("category_head", "value_head", "total_head", "share_head"):
        if not getattr(text, name).strip():
            raise MarkupError(f"The {name} of a chart text is not empty")

    for name, allowed in _PLACEHOLDERS.items():
        template: str = getattr(text, name)
        names: str = ", ".join(f"{{{item}}}" for item in sorted(allowed)) or "no placeholder"
        try:
            parsed = tuple(Formatter().parse(template))

        except ValueError as exc:
            raise MarkupError(f"The chart text {name} {template!r} cannot be formatted") from exc

        # only plain names - not "{count[0]}", "{count.real}", "{count!r}" or "{count:>5}"
        if any(
            field is not None and (field not in allowed or spec or conversion)
            for _, field, spec, conversion in parsed
        ):
            raise MarkupError(f"The chart text {name} {template!r} can only use {names}")

    return text


def _checked_title(title: str, /, *, what: str = "title") -> str:
    if not isinstance(title, str) or not title.strip():  # pyright: ignore[reportUnnecessaryIsInstance]
        raise MarkupError(f"A chart needs a {what}")

    return title


def _checked_labels(labels: Sequence[str], /) -> Sequence[str]:
    if isinstance(labels, str) or any(
        not isinstance(label, str) or not label.strip()  # pyright: ignore[reportUnnecessaryIsInstance]
        for label in labels
    ):
        raise MarkupError("Labels have to be a sequence of texts which are not empty")

    return tuple(labels)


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


def _checked_id(value: str | Target | None, /) -> str | None:
    if value is None:
        return None

    return element_id(value, what="Chart id")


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
    return 12 + _CHAR * max(len(format(tick)) for tick in ticks)


def _root(
    title: str,
    summary: str,
    width: float,
    height: float,
    css: Style,
    *children: Child,
    ident: str | None,
) -> Node:
    base: str = ident if ident is not None else _id_of(title, summary)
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


def _data_table(
    head: Sequence[str | Column],
    rows: Sequence[Sequence[Child]],
    *,
    title: str,
    data_label: str,
) -> Node:
    return htmx.details(htmx.summary(data_label), table(head, rows, label=title), css=_DETAILS)


def _region(title: str, drawing: Node, /) -> Node:
    # where the room is narrower than the drawing, it scrolls here: reached by keyboard, and named
    return htmx.div(drawing, role="region", aria_label=title, tabindex=0, css=_REGION)


def _chart_figure(title: str, *parts: Child) -> Node:
    return htmx.figure(htmx.figcaption(title, css=_CAPTION), *parts, css=_FIGURE)


def _legend(items: Sequence[Child], /) -> Node:
    return htmx.ul(*items, css=_LEGEND)


def _block_mark(index: int, /) -> Node:
    """The mark of a series of bars or slices in the legend: the same fill and dashed outline."""
    return svg.svg(
        svg.rect(
            x=1, y=1, width=26, height=10, vector_effect="non-scaling-stroke", css=_BLOCKS[index]
        ),
        view_box=(0, 0, 28, 12),
        aria_hidden=True,
        focusable="false",
        css=_LEGEND_MARK,
    )


def _swatch_item(index: int, name: str, note: str | None = None) -> Node:
    return htmx.li(
        _block_mark(index),
        htmx.span(name),
        htmx.span(note) if note else None,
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
                x=round(self.left - 6, 2),
                y=position,
                text_anchor="end",
                dominant_baseline="central",
                css=_TICK_TEXT,
            )

        return svg.text(text, x=position, y=self.bottom + 16, text_anchor="middle", css=_TICK_TEXT)

    def rect(
        self, low: float, high: float, across: float, thickness: float, style: Style, /
    ) -> Node:
        """The bar from the value ``low`` to ``high``, placed at ``across`` the axis."""
        near: float = round(self.axis.at(low), 2)
        far: float = round(self.axis.at(high), 2)
        if self.vertical:
            return svg.rect(
                x=across, y=far, width=thickness, height=round(near - far, 2), css=style
            )

        return svg.rect(x=near, y=across, width=round(far - near, 2), height=thickness, css=style)

    def label(self, text: str, value: float, middle: float, /) -> Node:
        """The label ``text`` at the end of a bar of ``value``, centered at ``middle`` across."""
        reach: float = round(self.axis.at(value), 2)
        positive: bool = value >= 0
        if self.vertical:
            return svg.text(
                text,
                x=middle,
                y=reach - 5 if positive else reach + 14,
                text_anchor="middle",
                css=_VALUE_TEXT,
            )

        return svg.text(
            text,
            x=reach + 5 if positive else reach - 5,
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
    """Gridlines at the ticks - not at zero, which has its baseline - and their labels."""
    drawn: MutableSequence[Node] = []
    for tick in ticks:
        if tick != 0:
            drawn.append(plane.grid(tick, _GRID))

        drawn.append(plane.tick(tick, write(tick)))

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


def _grouped_input(
    labels: Sequence[str], series: Sequence[Series], /
) -> tuple[Sequence[str], Sequence[Series]]:
    names: Sequence[str] = _checked_labels(labels)
    groups: Sequence[Series] = _checked_series(series)
    if len(names) > _MAX_CATEGORIES:
        raise MarkupError(f"A bar chart shows at most {_MAX_CATEGORIES} categories")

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
    stacked: bool
    labelled: bool
    categories: Sequence[str]
    series: Sequence[Series]
    write: Callable[[float], str]

    def group(self, index: int, bars: Sequence[_Bar], /) -> Node:
        """The category ``index``: a title with every value, the bars and their labels."""
        drawn: int = 1 if self.stacked else len(self.series)
        start: float = (
            self.plane.left if self.plane.vertical else self.plane.top
        ) + self.band * index
        offset: float = start + (self.band - self.thickness * drawn) / 2
        values: Sequence[float] = [self.series[bar.series].values[index] for bar in bars]
        parts: MutableSequence[Node] = [
            svg.title(
                f"{self.categories[index]}: "
                + "; ".join(
                    f"{self.series[bar.series].name} {self.write(value)}"
                    if len(self.series) > 1
                    else self.write(value)
                    for bar, value in zip(bars, values, strict=True)
                )
            )
        ]
        for slot, (bar, value) in enumerate(zip(bars, values, strict=True)):
            across: float = round(offset + (0 if self.stacked else self.thickness * slot), 2)
            if bar.low != bar.high:
                parts.append(
                    self.plane.rect(bar.low, bar.high, across, self.thickness, _BLOCKS[bar.series])
                )

            if self.labelled:
                parts.append(
                    self.plane.label(
                        self.write(value), value, round(across + self.thickness / 2, 2)
                    )
                )

        return svg.g(*parts)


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

    right: float = _RIGHT + (_CHAR * max(len(text) for text in texts) if labelled else 0)
    band = max(26.0, 12.0 * drawn + 14)
    height: float = 8 + _BOTTOM + band * count
    axis = _Axis(ticks[0], ticks[-1], _CATEGORY_MARGIN, _WIDTH - right)
    plane: _Plane = _Plane(False, _CATEGORY_MARGIN, 8, _WIDTH - right, height - _BOTTOM, axis)
    return plane, band, height, labelled


def _bar_names(plane: _Plane, band: float, categories: Sequence[str]) -> Sequence[Node]:
    if plane.vertical:
        return _band_labels(
            categories,
            band,
            lambda index: (plane.left + band * (index + 0.5), plane.bottom + 16),
            anchor="middle",
        )

    return _band_labels(
        categories,
        band,
        lambda index: (plane.left - 8, plane.top + band * (index + 0.5)),
        anchor="end",
        limit=int((_CATEGORY_MARGIN - 12) / _CHAR),
    )


def _bar_table(
    categories: Sequence[str],
    series: Sequence[Series],
    *,
    stacked: bool,
    title: str,
    data_label: str,
    write: Callable[[float], str],
    text: ChartText,
) -> Node:
    totals: bool = stacked and len(series) > 1
    head: MutableSequence[str | Column] = [text.category_head]
    if len(series) == 1:
        head.append(Column(name=text.value_head, numeric=True))

    else:
        head.extend(Column(name=item.name, numeric=True) for item in series)

    if totals:
        head.append(Column(name=text.total_head, numeric=True))

    rows: Sequence[Sequence[Child]] = [
        [
            label,
            *(write(item.values[index]) for item in series),
            *([write(sum(item.values[index] for item in series))] if totals else []),
        ]
        for index, label in enumerate(categories)
    ]
    return _data_table(head, rows, title=title, data_label=data_label)


def _bar_figure(
    heading: str,
    categories: Sequence[str],
    series: Sequence[Series],
    *,
    orientation: Literal["vertical", "horizontal"],
    stacked: bool,
    summary: str | None,
    format: Callable[[float], str],  # noqa: A002
    data_label: str,
    empty: str,
    text: ChartText,
    ident: str | None,
) -> Node:
    if orientation not in ("vertical", "horizontal"):
        raise MarkupError(f"Unknown orientation: {orientation!r}")

    if not categories or not series:
        return _chart_figure(heading, htmx.p(empty, css=MUTED))

    spans: Sequence[Sequence[_Bar]] = _intervals(series, len(categories), stacked=stacked)
    low: float = min(0.0, *(bar.low for group in spans for bar in group))
    high: float = max(0.0, *(bar.high for group in spans for bar in group))
    drawn: int = 1 if stacked else len(series)
    # values are written at the bars when there are few of them - a negative one needs room beyond
    # its bar for the text, which the axis keeps
    few: bool = not stacked and len(categories) * drawn <= _FEW_BARS
    if few and low < 0:
        low -= (high - low) * _LABEL_ROOM

    ticks: Sequence[float] = _nice_ticks(low, high if high > low else 1.0)
    plane, band, height, labelled = _bar_plane(
        vertical=orientation == "vertical",
        ticks=ticks,
        texts=[format(value) for item in series for value in item.values],
        count=len(categories),
        drawn=drawn,
        labelled=few,
        write=format,
    )
    bars: _Bars = _Bars(
        plane, band, min(band * 0.7 / drawn, 40.0), stacked, labelled, categories, series, format
    )
    description: str = (
        summary if summary is not None else _bar_summary(categories, series, format, text)
    )
    drawing: Node = _root(
        heading,
        description,
        _WIDTH,
        height,
        _BARS,
        *_value_axis(plane, ticks, format),
        *(bars.group(index, group) for index, group in enumerate(spans)),
        plane.grid(0, _BASELINE),
        *_bar_names(plane, band, categories),
        ident=ident,
    )
    return _chart_figure(
        heading,
        _plot(
            _region(heading, drawing),
            _legend([_swatch_item(index, item.name) for index, item in enumerate(series)])
            if len(series) > 1
            else None,
        ),
        _bar_table(
            categories,
            series,
            stacked=stacked,
            title=heading,
            data_label=data_label,
            write=format,
            text=text,
        ),
    )


def bar_chart(
    title: str,
    *,
    data: Sequence[Datum],
    orientation: Literal["vertical", "horizontal"] = "vertical",
    summary: str | None = None,
    format: Callable[[float], str] = _plain,  # noqa: A002
    data_label: str = "Show data",
    empty: str = "No data to show.",
    text: ChartText = ChartText(),  # noqa: B008
    id: str | Target | None = None,  # noqa: A002
) -> Node:
    """A bar chart of one series as a figure: the drawing and the data as a table.

    ``data`` is a ``Datum`` (label and value) for each bar; for several series of bars - side
    by side or stacked - use ``grouped_bar_chart``. The value axis has round ticks and gridlines,
    always includes zero and draws negative values below (``vertical``) or left of
    (``horizontal``) the baseline. Values are written at the bars when there are few of them.
    Long labels are shortened with an ellipsis in the drawing - the table and the title of each
    bar hold the whole text.

    The drawing is named by the ``title`` and described by ``summary`` (what is the highest and
    the lowest, when not given); the table is folded under ``data_label``, so every value is
    available without the drawing. ``format`` writes a value as text. Without data the ``empty``
    text is shown. The other words - table heads and the generated summary - are ``text``. The
    drawing keeps the size of its text (about 11 to 13px): in a narrower place it scrolls
    sideways, in a region named by the title.

    The ids of the drawing's name and description are made from ``id``; without it they come from
    the title and the summary - so a page which shows the same chart twice gives each an ``id``.
    More than 200 categories, a label which is empty, a template of ``text`` with a placeholder it
    does not know, and values which are not finite numbers are a ``MarkupError``.
    """
    heading: str = _checked_title(title)
    words: ChartText = _checked_text(text)
    ident: str | None = _checked_id(id)
    categories, values = _pairs_input(data)
    return _bar_figure(
        heading,
        categories,
        (Series(name=heading, values=values),) if values else (),
        orientation=orientation,
        stacked=False,
        summary=summary,
        format=format,
        data_label=data_label,
        empty=empty,
        text=words,
        ident=ident,
    )


def grouped_bar_chart(
    title: str,
    *,
    labels: Sequence[str],
    series: Sequence[Series],
    stacked: bool = False,
    orientation: Literal["vertical", "horizontal"] = "vertical",
    summary: str | None = None,
    format: Callable[[float], str] = _plain,  # noqa: A002
    data_label: str = "Show data",
    empty: str = "No data to show.",
    text: ChartText = ChartText(),  # noqa: B008
    id: str | Target | None = None,  # noqa: A002
) -> Node:
    """A bar chart of several ``Series`` over the category ``labels``, side by side or ``stacked``.

    Each series has a value for each label and its own colour and dashed outline, named in the
    legend. Stacked, the positives go up from zero and the negatives down from zero, apart; the
    table then has a total column. Everything else - axis, labels, ``summary``, ``format``,
    ``data_label``, ``empty``, ``text``, ``id``, the size of the text - is as for ``bar_chart``.
    More than 6 series or 200 categories and series which do not match the labels are a
    ``MarkupError``.
    """
    heading: str = _checked_title(title)
    words: ChartText = _checked_text(text)
    ident: str | None = _checked_id(id)
    categories, groups = _grouped_input(labels, series)
    return _bar_figure(
        heading,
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
        return svg.circle(cx=x, cy=y, r=3.5, css=style)

    if index == 1:
        return svg.rect(x=round(x - 3, 2), y=round(y - 3, 2), width=6, height=6, css=style)

    return svg.polygon(
        points=[(round(x + dx, 2), round(y + dy, 2)) for dx, dy in _SHAPES[index]], css=style
    )


def _line_mark(index: int, *, markers: bool) -> Node:
    """The mark of a series in the legend: a stretch of its line, with its marker."""
    return svg.svg(
        svg.line(
            x1=1,
            y1=6,
            x2=27,
            y2=6,
            stroke_dasharray=_DASHES[index],
            vector_effect="non-scaling-stroke",
            css=_STROKES[index],
        ),
        _marker(index, 14, 6, _FILLS[index]) if markers else None,
        view_box=(0, 0, 28, 12),
        aria_hidden=True,
        focusable="false",
        css=_LEGEND_MARK,
    )


def _path(points: Sequence[tuple[float, float]], /) -> str:
    return "M" + "L".join(f"{_n(x)} {_n(y)}" for x, y in points)


def _line_group(
    index: int,
    item: Series,
    points: Sequence[tuple[float, float]],
    *,
    floor: float | None,
    marked: bool,
) -> Node:
    """A series: its name as the title, the area below when ``floor`` is given, the line and
    the markers."""
    parts: MutableSequence[Node] = [svg.title(item.name)]
    if len(points) > 1:
        if floor is not None:
            parts.append(
                svg.path(
                    d=f"{_path(points)}L{_n(points[-1][0])} {_n(floor)}"
                    f"L{_n(points[0][0])} {_n(floor)}Z",
                    css=_AREAS[index],
                )
            )

        parts.append(
            svg.path(
                d=_path(points),
                stroke_dasharray=_DASHES[index],
                vector_effect="non-scaling-stroke",
                css=_STROKES[index],
            )
        )

    if marked:
        parts.extend(_marker(index, x, y, _FILLS[index]) for x, y in points)

    return svg.g(*parts)


def line_chart(
    title: str,
    *,
    labels: Sequence[str],
    series: Sequence[Series],
    area: bool = False,
    markers: bool | None = None,
    summary: str | None = None,
    format: Callable[[float], str] = _plain,  # noqa: A002
    data_label: str = "Show data",
    empty: str = "No data to show.",
    text: ChartText = ChartText(),  # noqa: B008
    id: str | Target | None = None,  # noqa: A002
) -> Node:
    """A line chart as a figure: the drawing, a legend, and the data as a table.

    One line for each ``Series``, a value for each of the ``labels`` (evenly spaced). Series are
    told apart by colour, by a dash pattern and by the shape of their markers, so colour is never
    the only carrier; the legend, an HTML list next to the drawing, shows the same marks. The
    ``markers`` are drawn when not given and there are few points (always for a single one);
    ``area`` fills below the lines, from zero. Strokes keep their width when the drawing scales.

    ``summary`` describes the drawing (the span of the values, when not given), the table under
    ``data_label`` holds every value, ``format`` writes a value as text, and without data the
    ``empty`` text is shown. The other words - table heads and the generated summary - are
    ``text``; ``id`` and the size of the text are as for ``bar_chart``. More than 6 series or 2000
    points, series which do not match the labels and values which are not finite numbers are a
    ``MarkupError``.
    """
    heading: str = _checked_title(title)
    words: ChartText = _checked_text(text)
    ident: str | None = _checked_id(id)
    names: Sequence[str] = _checked_labels(labels)
    lines: Sequence[Series] = _checked_series(series)
    if len(names) > _MAX_POINTS:
        raise MarkupError(f"A line chart shows at most {_MAX_POINTS} points")

    if any(len(item.values) != len(names) for item in lines):
        raise MarkupError("Every series needs a value for each label")

    if not names or not lines:
        return _chart_figure(heading, htmx.p(empty, css=MUTED))

    count: int = len(names)
    every: Sequence[float] = [value for item in lines for value in item.values]
    low: float = min(every)
    high: float = max(every)
    ticks: Sequence[float] = _nice_ticks(
        min(low, 0.0) if area else low, max(high, 0.0) if area else high
    )
    left: float = _tick_margin(ticks, format)
    axis: _Axis = _Axis(ticks[0], ticks[-1], _HEIGHT - _BOTTOM, _TOP)
    plane: _Plane = _Plane(True, left, _TOP, _WIDTH - _RIGHT, _HEIGHT - _BOTTOM, axis)
    # the points are inset a little, so a marker at the edge is not cut
    first: float = left + 8
    spread: float = _WIDTH - _RIGHT - 8 - first
    spacing: float = spread / (count - 1) if count > 1 else spread

    def at(index: int, /) -> float:
        return first + spacing * index if count > 1 else first + spread / 2

    marked: bool = (count <= _FEW_POINTS if markers is None else markers) or count == 1
    floor: float | None = axis.at(max(axis.low, min(0.0, axis.high))) if area else None
    groups: Sequence[Node] = [
        _line_group(
            index,
            item,
            [(at(position), axis.at(value)) for position, value in enumerate(item.values)],
            floor=floor,
            marked=marked,
        )
        for index, item in enumerate(lines)
    ]
    description: str = (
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
        description,
        _WIDTH,
        _HEIGHT,
        _BARS,
        *_value_axis(plane, ticks, format),
        *([plane.grid(0, _BASELINE)] if ticks[0] <= 0 <= ticks[-1] else []),
        *groups,
        *_band_labels(
            names, spacing, lambda index: (at(index), plane.bottom + 16), anchor="middle"
        ),
        ident=ident,
    )
    return _chart_figure(
        heading,
        _plot(
            _region(heading, drawing),
            _legend(
                [
                    htmx.li(_line_mark(index, markers=marked), htmx.span(item.name))
                    for index, item in enumerate(lines)
                ]
            ),
        ),
        _data_table(
            [words.category_head, *(Column(name=item.name, numeric=True) for item in lines)],
            [
                [label, *(format(item.values[index]) for item in lines)]
                for index, label in enumerate(names)
            ],
            title=heading,
            data_label=data_label,
        ),
    )


# -- donut chart

_CENTER: Final = 100.0
_OUTER: Final = 90.0
_INNER: Final = 56.0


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


def _slice(start: float, sweep: float, /) -> str:
    """The path of a slice of the ring, from the angle ``start`` (from the top, clockwise)."""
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

    large: int = 1 if sweep > _HALF else 0
    return (
        f"M{_on_circle(_OUTER, start)}A{outer} 0 {large} 1 {_on_circle(_OUTER, start + sweep)}"
        f"L{_on_circle(_INNER, start + sweep)}A{inner} 0 {large} 0 {_on_circle(_INNER, start)}Z"
    )


# a slice of at least this share of the whole has its percentage written on it
_LABELLED_SHARE: Final = 8.0
# the longest text of the hole, which is about 112 units wide
_CENTER_LONG: Final = 6
_CENTER_MAX: Final = 12


def _donut_shapes(
    pairs: Sequence[tuple[str, float]],
    angles: Sequence[float],
    shares: Sequence[float],
    write: Callable[[float], str],
    center: str,
) -> Sequence[Node]:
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
    labels: MutableSequence[Node] = []
    for index, ((label, value), sweep, share) in enumerate(zip(pairs, angles, shares, strict=True)):
        if sweep > 0:
            shapes.append(
                svg.g(
                    svg.title(f"{label}: {write(value)} ({_percent(share)})"),
                    svg.path(
                        d=_slice(start, sweep),
                        vector_effect="non-scaling-stroke",
                        css=_BLOCKS[index],
                    ),
                )
            )
            if share >= _LABELLED_SHARE:
                x, y = _point_on_circle((_OUTER + _INNER) / 2, start + sweep / 2)
                labels.append(
                    svg.text(
                        _percent(share),
                        x=x,
                        y=y,
                        text_anchor="middle",
                        dominant_baseline="central",
                        css=_SLICE_TEXT,
                    )
                )

        start += sweep

    shapes.extend(labels)
    if center:
        shapes.append(
            svg.text(
                _truncate(center, _CENTER_MAX),
                x=_CENTER,
                y=_CENTER,
                text_anchor="middle",
                dominant_baseline="central",
                css=_CENTER_TEXT if len(center) <= _CENTER_LONG else _CENTER_SMALL,
            )
        )

    return shapes


def donut_chart(
    title: str,
    *,
    data: Sequence[Datum],
    center: str | None = None,
    summary: str | None = None,
    format: Callable[[float], str] = _plain,  # noqa: A002
    data_label: str = "Show data",
    empty: str = "No data to show.",
    text: ChartText = ChartText(),  # noqa: B008
    id: str | Target | None = None,  # noqa: A002
) -> Node:
    """A donut chart as a figure: the ring, a legend with the share of each part, and a table.

    ``data`` is a ``Datum`` for each part, with values which are not negative, at most 6 - group the
    rest as one part. The slices start at the top and run clockwise, each in its colour with an
    outline in a dash pattern of its own, so none is told by colour alone; a slice of 8% or more
    has its percentage written on it. The legend writes the value and the percentage of every
    part, also of those too small to see; when every value is zero the ring is empty.

    The hole holds the ``center`` text - short, up to 12 characters. Without it the hole shows the
    total, written by ``format`` (the percentages of the parts always add up to 100, so that would
    say nothing); an empty ``center`` leaves the hole empty.

    ``summary`` describes the ring (the total and the largest part, when not given), the table
    under ``data_label`` holds every value, ``format`` writes a value as text, and without data
    the ``empty`` text is shown. The other words - table heads and the generated summary - are
    ``text``; ``id`` is as for ``bar_chart``. Negative or non-finite values and more than 6 parts
    are a ``MarkupError``.
    """
    heading: str = _checked_title(title)
    words: ChartText = _checked_text(text)
    ident: str | None = _checked_id(id)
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
        return _chart_figure(heading, htmx.p(empty, css=MUTED))

    values: Sequence[float] = [value for _, value in pairs]
    total: float = sum(values)
    shares: Sequence[float] = [value / total * 100 if total > 0 else 0.0 for value in values]
    largest: int = max(range(len(pairs)), key=lambda index: values[index])
    description: str = (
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
    drawing: Node = _root(
        heading,
        description,
        200,
        200,
        _DONUT,
        *_donut_shapes(
            pairs,
            _donut_angles(values),
            shares,
            format,
            format(total) if center is None else center,
        ),
        ident=ident,
    )
    return _chart_figure(
        heading,
        _plot(
            drawing,
            _legend(
                [
                    _swatch_item(index, label, f"{format(value)} ({_percent(share)})")
                    for index, ((label, value), share) in enumerate(zip(pairs, shares, strict=True))
                ]
            ),
        ),
        _data_table(
            [
                words.category_head,
                Column(name=words.value_head, numeric=True),
                Column(name=words.share_head, numeric=True),
            ],
            [
                [label, format(value), _percent(share)]
                for (label, value), share in zip(pairs, shares, strict=True)
            ],
            title=heading,
            data_label=data_label,
        ),
    )


# -- sparkline


def sparkline(
    values: Sequence[float],
    *,
    label: str,
    format: Callable[[float], str] = _plain,  # noqa: A002
    empty: str = "-",
    text: ChartText = ChartText(),  # noqa: B008
) -> Node:
    """A small line of ``values`` for the flow of a text - no axes, no table.

    It is an image for assistive technology, named by ``label`` and the first, last, lowest and
    highest value (the ``sparkline`` template of ``text``): a trend at a glance, not the place to
    read values from - show them next to it, or draw a ``line_chart`` for them. ``format`` writes
    a value as text. Without values the ``empty`` text is shown. Values which are not finite
    numbers, or more than 2000, are a ``MarkupError``.
    """
    name: str = _checked_title(label, what="label")
    words: ChartText = _checked_text(text)
    if isinstance(values, str):
        raise MarkupError("Values are a sequence of numbers")

    numbers: Sequence[float] = [_finite(value, "A value") for value in values]
    if not numbers:
        return htmx.span(empty, css=MUTED)

    if len(numbers) > _MAX_POINTS:
        raise MarkupError(f"A sparkline shows at most {_MAX_POINTS} values")

    low: float = min(numbers)
    high: float = max(numbers)
    points: Sequence[tuple[float, float]] = (
        [(0.0, 12.0), (100.0, 12.0)]
        if len(numbers) == 1 or high == low
        else [
            (100 * index / (len(numbers) - 1), 22 - 20 * (value - low) / (high - low))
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
    return svg.svg(
        svg.path(d=_path(points), vector_effect="non-scaling-stroke", css=_SPARK_STROKE),
        view_box=(0, 0, 100, 24),
        preserve_aspect_ratio="none",
        role="img",
        aria_label=described,
        focusable="false",
        css=_SPARK,
    )
