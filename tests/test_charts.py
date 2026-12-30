import itertools
import math
import re
from collections.abc import Mapping, MutableSequence, Sequence

import pytest
from haiway import ValidationError

from paive import Branding
from paive._assets import _main_css  # pyright: ignore[reportPrivateUsage]
from paive.branding import TOKENS
from paive.components import STYLES, ChartText, Datum, Orientation, Series, Target, _charts, ui  # pyright: ignore[reportPrivateUsage]
from paive.components._base import CHEVRON_DOWN, CHEVRON_END
from paive.components._charts import (
    _donut_angles,  # pyright: ignore[reportPrivateUsage]
    _nice_ticks,  # pyright: ignore[reportPrivateUsage]
)
from paive.markup import MarkupError, Styles, render
from tests._helpers import compact

HOSTILE = '"><script>alert(1)</script>'


def _tags(markup: str, tag: str) -> Sequence[Mapping[str, str]]:
    return [
        dict(re.findall(r'([A-Za-z0-9-]+)="([^"]*)"', attributes))
        for attributes in re.findall(rf"<{tag}\b([^>]*)>", markup)
    ]


def _texts(markup: str, tag: str) -> Sequence[str]:
    return re.findall(rf"<{tag}\b[^>]*>([^<]*)</{tag}>", markup)


def _heads(markup: str) -> Sequence[str]:
    return re.findall(r'<th scope="col"[^>]*>([^<]*)</th>', markup)


def _legend(markup: str) -> str:
    return markup[markup.index("<ul") :].split("</ul>", maxsplit=1)[0]


def _drawing(markup: str) -> str:
    """The chart up to the end of its drawing, without the legend, whose marks are drawings too."""
    return re.sub(r"<ul\b.*?</ul>", "", markup).split("</svg>", maxsplit=1)[0]


def _cells(markup: str) -> Sequence[Sequence[str]]:
    rows = [
        re.findall(r'<(?:td|th scope="row")(?=[ >])[^>]*>([^<]*)</t[dh]>', row)
        for row in re.findall(r"<tr>.*?</tr>", markup)
    ]
    return [row for row in rows if row]


def _sales() -> str:
    return render(
        ui.bar_chart(
            "Sales",
            data=[
                Datum(label="North", value=3),
                Datum(label="South", value=5.5),
                Datum(label="West", value=0),
            ],
        )
    )


def test_a_chart_is_a_figure_with_a_caption_the_drawing_and_the_data() -> None:
    html = _sales()
    assert html.startswith("<figure")
    assert _texts(html, "figcaption") == ["Sales"]
    assert "<details" in html
    assert _texts(html, "summary") == ["Show data"]
    assert html.index("<figcaption") < html.index("<svg") < html.index("<details")
    assert html.index("<svg") < html.index("<table") and html.index("</svg>") < html.index("<table")


def test_the_drawing_is_an_image_named_and_described_by_its_own_elements() -> None:
    html = _sales()
    (drawing,) = _tags(html, "svg")
    assert drawing["role"] == "img"
    assert drawing["focusable"] == "false"
    assert drawing["viewBox"] == "0 0 520 300"
    (title,) = _tags(html, "title")[:1]
    (desc,) = _tags(html, "desc")
    assert drawing["aria-labelledby"] == title["id"]
    assert drawing["aria-describedby"] == desc["id"]
    assert title["id"] != desc["id"]
    assert _texts(html, "title")[0] == "Sales"
    assert _texts(html, "desc") == [
        "Bar chart of 3 categories. Highest: South, 5.5. Lowest: West, 0."
    ]


def test_the_summary_replaces_the_generated_text() -> None:
    html = render(ui.bar_chart("Sales", data=[Datum(label="A", value=1)], summary="Mostly A"))
    assert _texts(html, "desc") == ["Mostly A"]


def test_the_data_label_and_the_empty_text_are_the_callers() -> None:
    assert _texts(
        render(ui.bar_chart("T", data=[Datum(label="A", value=1)], data_label="Dane")), "summary"
    ) == ["Dane"]
    html = render(ui.bar_chart("T", data=[], empty="Brak danych"))
    assert "Brak danych" in html
    assert "<details" not in html
    assert _texts(html, "figcaption") == ["T"]


def test_the_first_column_of_the_data_table_names_each_row() -> None:
    html = render(ui.bar_chart("T", data=[Datum(label="A", value=1), Datum(label="B", value=2)]))
    assert re.findall(r'<th scope="row"[^>]*>([^<]*)</th>', html) == ["A", "B"]
    grouped = render(
        ui.grouped_bar_chart("T", labels=["A", "B"], series=[Series(name="s", values=[1, 2])])
    )
    assert re.findall(r'<th scope="row"[^>]*>([^<]*)</th>', grouped) == ["A", "B"]


def test_a_range_too_small_to_draw_is_a_markup_error() -> None:
    with pytest.raises(MarkupError):
        ui.bar_chart("T", data=[Datum(label="a", value=5e-324)])
    with pytest.raises(MarkupError):
        _charts._nice_step(0.0)  # pyright: ignore[reportPrivateUsage]


def test_the_table_holds_every_value_as_the_format_writes_it() -> None:
    html = render(
        ui.bar_chart("T", data=[Datum(label="A", value=1234567), Datum(label="B", value=0.5)])
    )
    assert _cells(html) == [["A", "1 234 567"], ["B", "0.5"]]
    assert "$1 234 567" in render(
        ui.bar_chart(
            "T", data=[Datum(label="A", value=1234567)], format=lambda value: f"${_spaced(value)}"
        )
    )


def _spaced(value: float) -> str:
    return f"{value:,.0f}".replace(",", " ")


def test_the_empty_state_of_every_chart_is_a_text_and_not_an_error() -> None:
    assert "None here" in render(ui.bar_chart("T", data=[], empty="None here"))
    assert "None here" in render(ui.line_chart("T", labels=[], series=[], empty="None here"))
    assert "None here" in render(ui.line_chart("T", labels=["a"], series=[], empty="None here"))
    assert "None here" in render(ui.donut_chart("T", data=[], empty="None here"))
    assert "None here" in render(ui.sparkline(label="L", empty="None here"))


# -- ticks


@pytest.mark.parametrize(
    ("low", "high", "expected"),
    [
        (0, 100, [0, 20, 40, 60, 80, 100]),
        (0, 10, [0, 2, 4, 6, 8, 10]),
        (0, 5, [0, 1, 2, 3, 4, 5]),
        (0, 7, [0, 2, 4, 6, 8]),
        (0, 1, [0, 0.2, 0.4, 0.6, 0.8, 1]),
        (0, 0.3, [0, 0.1, 0.2, 0.3]),
        (-3, 5, [-4, -2, 0, 2, 4, 6]),
        (0, 1_000_000, [0, 200_000, 400_000, 600_000, 800_000, 1_000_000]),
        (3, 3, [1, 2, 3, 4, 5]),
        (0, 0, [-1, -0.5, 0, 0.5, 1]),
    ],
)
def test_ticks_are_round_and_cover_the_values(
    low: float, high: float, expected: Sequence[float]
) -> None:
    ticks = _nice_ticks(low, high)
    assert list(ticks) == expected
    assert ticks[0] <= low and ticks[-1] >= high


@pytest.mark.parametrize(
    ("low", "high"), [(0, 0.7), (-1234, 98765), (0.001, 0.0034), (5, 5.0001), (-1e12, 3e12)]
)
def test_ticks_are_even_steps_of_one_two_or_five_times_a_power_of_ten(
    low: float, high: float
) -> None:
    ticks = _nice_ticks(low, high)
    step = ticks[1] - ticks[0]
    assert ticks[0] <= low and ticks[-1] >= high
    assert len(ticks) <= 12
    mantissa = step / 10 ** math.floor(math.log10(step))
    assert round(mantissa, 6) in {1, 2, 5, 10}
    assert all(math.isclose(b - a, step, rel_tol=1e-6) for a, b in itertools.pairwise(ticks))
    assert all(round(tick, 9) == tick for tick in ticks)  # no 0.30000000000000004


# -- bars


def _number(value: float) -> str:
    return f"{value:.2f}"


def _rects(html: str) -> Sequence[Mapping[str, str]]:
    # the bars of the drawing - not the swatches of the legend, which follow it - as boxes: a bar
    # which is rounded at its end is a path, the one of a segment which is not is a rect; the unseen
    # band of a category with no bar is none
    boxes: MutableSequence[Mapping[str, str]] = []
    drawing = _drawing(html)
    for tag in re.finditer(r"<(rect|path)\b([^>]*)>", drawing):
        attributes = dict(re.findall(r'([A-Za-z0-9-]+)="([^"]*)"', tag.group(2)))
        if attributes.get("class") == _charts._EMPTY_BAND.name:  # pyright: ignore[reportPrivateUsage]
            continue

        if tag.group(1) == "rect":
            boxes.append(attributes)
            continue

        numbers = [
            float(number)
            for command in re.findall(r"[MLA][^MLAZ]*", attributes["d"])
            for number in (command[1:].split()[-2:] if command[0] == "A" else command[1:].split())
        ]
        xs, ys = numbers[0::2], numbers[1::2]
        boxes.append(
            {
                "x": _number(min(xs)),
                "y": _number(min(ys)),
                "width": _number(max(xs) - min(xs)),
                "height": _number(max(ys) - min(ys)),
                "class": attributes["class"],
            }
        )

    return boxes


def test_a_bar_is_as_high_as_its_value_from_the_baseline() -> None:
    html = render(ui.bar_chart("T", data=[Datum(label="A", value=2), Datum(label="B", value=4)]))
    first, second = _rects(html)
    assert float(second["height"]) == pytest.approx(2 * float(first["height"]), abs=0.02)
    # both stand on the same line
    assert float(first["y"]) + float(first["height"]) == pytest.approx(
        float(second["y"]) + float(second["height"]), abs=0.02
    )


def test_negative_values_go_below_the_zero_baseline() -> None:
    html = render(ui.bar_chart("T", data=[Datum(label="A", value=4), Datum(label="B", value=-2)]))
    up, down = _rects(html)
    baseline = float(up["y"]) + float(up["height"])
    assert float(down["y"]) == pytest.approx(baseline, abs=0.02)
    assert float(down["height"]) == pytest.approx(float(up["height"]) / 2, abs=0.02)
    ticks = _texts(html, "text")
    assert "0" in ticks
    assert any(tick.startswith("-") for tick in ticks)
    # the axis leaves room under the lowest bar for its label, inside the drawing
    assert float(down["y"]) + float(down["height"]) < 270 - 10


def test_a_bar_is_rounded_at_its_data_end_only_and_a_stack_at_its_top() -> None:
    single = render(ui.bar_chart("T", data=[Datum(label="A", value=2)]))
    (bar,) = _tags(_drawing(single), "path")
    # a path with two arcs of radius 4: the data end; the baseline end is straight
    assert bar["d"].count("A4 4 0 0 1 ") == 2
    stack = render(
        ui.grouped_bar_chart(
            "T",
            labels=["x"],
            series=[Series(name="a", values=[3]), Series(name="b", values=[2])],
            stacked=True,
        )
    )
    drawing = _drawing(stack)
    assert len(_tags(drawing, "rect")) == 1  # the lower segment is square
    assert len(_tags(drawing, "path")) == 1  # the top one is rounded


def test_bars_are_16_thick_in_rows_of_34_and_gridlines_include_zero_without_a_baseline() -> None:
    html = render(
        ui.bar_chart(
            "T",
            data=[Datum(label="A", value=4), Datum(label="B", value=2)],
            orientation="horizontal",
        )
    )
    first, second = _rects(html)
    assert float(first["height"]) == 16
    assert float(second["y"]) - float(first["y"]) == 34
    lines = _tags(_drawing(html), "line")
    assert len({line["class"] for line in lines}) == 1  # all gridlines alike, none a baseline
    assert len(lines) == 5  # one for each tick 0 to 4, zero's too


def test_horizontal_bars_grow_to_the_right_and_negative_ones_to_the_left() -> None:
    html = render(
        ui.bar_chart(
            "T",
            data=[Datum(label="A", value=4), Datum(label="B", value=-2)],
            orientation="horizontal",
        )
    )
    right, left = _rects(html)
    zero = float(right["x"])
    assert float(left["x"]) + float(left["width"]) == pytest.approx(zero, abs=0.02)
    assert float(right["height"]) == float(left["height"])
    assert float(left["y"]) > float(right["y"])
    assert _tags(html, "svg")[0]["viewBox"].split()[3] != "240"  # tall as the categories need


def test_series_are_grouped_side_by_side_by_colour_with_a_legend() -> None:
    html = render(
        ui.grouped_bar_chart(
            "T",
            labels=["Q1", "Q2"],
            series=[Series(name="2024", values=[1, 2]), Series(name="2025", values=[3, 4])],
        )
    )
    first, second, third, _fourth = _rects(html)
    assert first["class"] != second["class"]
    assert first["class"] == third["class"]
    # side by side with a gap of 2 between
    assert float(second["x"]) == pytest.approx(
        float(first["x"]) + float(first["width"]) + 2, abs=0.02
    )
    assert re.findall(r"<span>([^<]*)</span>", html.split("<ul")[1].split("</ul>")[0]) == [
        "2024",
        "2025",
    ]
    assert _cells(html) == [["Q1", "1", "3"], ["Q2", "2", "4"]]
    assert '<th scope="col" data-numeric="" class=' in html


def test_stacked_series_add_up_and_the_table_gets_the_total() -> None:
    html = render(
        ui.grouped_bar_chart(
            "T",
            labels=["x", "y"],
            series=[Series(name="a", values=[1, 2]), Series(name="b", values=[2, 3])],
            stacked=True,
        )
    )
    rects = _rects(html)
    assert len(rects) == 4
    low_a, low_b, high_a, high_b = rects
    # b sits on a, in the same column
    assert low_a["x"] == low_b["x"]
    # with a gap of 2 between the segments
    assert float(low_b["y"]) + float(low_b["height"]) == pytest.approx(
        float(low_a["y"]) - 2, abs=0.02
    )
    assert float(high_b["y"]) + float(high_b["height"]) == pytest.approx(
        float(high_a["y"]) - 2, abs=0.02
    )
    # the axis reaches the largest sum, 5
    assert "5" in _texts(html, "text")
    assert _cells(html) == [["x", "1", "2", "3"], ["y", "2", "3", "5"]]
    assert "Total" in _heads(html)


def test_stacked_negatives_go_down_apart_from_the_positives() -> None:
    html = render(
        ui.grouped_bar_chart(
            "T",
            labels=["x"],
            series=[
                Series(name="a", values=[3]),
                Series(name="b", values=[-2]),
                Series(name="c", values=[1]),
            ],
            stacked=True,
        )
    )
    a, b, c = _rects(html)
    zero = float(a["y"]) + float(a["height"])
    assert float(b["y"]) == pytest.approx(zero, abs=0.02)  # below the baseline, from zero
    # on a, with the gap
    assert float(c["y"]) + float(c["height"]) == pytest.approx(float(a["y"]) - 2, abs=0.02)


def test_long_labels_are_cut_in_the_drawing_and_whole_in_the_table() -> None:
    long = "A very long category name which cannot fit"
    html = render(
        ui.bar_chart(
            "T",
            data=[Datum(label=long, value=1), Datum(label="B", value=2)],
            orientation="horizontal",
        )
    )
    shown = _texts(html, "text")
    assert any(text.endswith("…") and long.startswith(text[:-1]) for text in shown)
    assert long not in shown
    # the marks have no titles of their own: the tip of the client script gives way to none
    assert _texts(html, "title") == ["T"]
    assert _cells(html)[0][0] == long


def test_values_are_written_at_the_bars_only_when_there_are_few() -> None:
    few = render(
        ui.bar_chart("T", data=[Datum(label=str(index), value=index + 1) for index in range(4)])
    )
    many = render(
        ui.bar_chart("T", data=[Datum(label=str(index), value=index + 1) for index in range(30)])
    )
    assert {"1", "2", "3", "4"} <= {text for text in _texts(few, "text") if text}
    assert len(_tags(few, "text")) > 4 + 4  # ticks, categories and four values
    assert [tag for tag in _tags(many, "text") if tag.get("text-anchor") == "start"] == []
    assert len(_texts(many, "text")) < 30 * 2  # categories are thinned


def test_all_zero_values_have_an_axis_and_no_bars() -> None:
    html = render(ui.bar_chart("T", data=[Datum(label="A", value=0), Datum(label="B", value=0)]))
    assert _rects(html) == []
    assert "<line" in html


def test_a_hostile_text_is_escaped_everywhere() -> None:
    html = render(
        ui.grouped_bar_chart(
            HOSTILE,
            labels=[HOSTILE, "y"],
            series=[Series(name=HOSTILE, values=[1, 2]), Series(name="b", values=[1, 2])],
            summary=HOSTILE,
            id="chart-1",
        )
    )
    assert "<script>" not in html
    assert "&lt;script&gt;" in html
    for chart in (
        ui.line_chart(HOSTILE, labels=[HOSTILE], series=[Series(name=HOSTILE, values=[1])]),
        ui.donut_chart(HOSTILE, data=[Datum(label=HOSTILE, value=1)], center=HOSTILE),
        ui.sparkline(1, 2, label=HOSTILE),
    ):
        assert "<script>" not in render(chart)


def test_an_unknown_orientation_is_refused() -> None:
    with pytest.raises(MarkupError, match="orientation"):
        ui.bar_chart("T", data=[Datum(label="A", value=1)], orientation="diagonal")


# -- lines


def _outline(points: str) -> tuple[int, int]:
    # how many corners, and which one is the highest - tells a triangle from an inverted one
    corners = [float(pair.split(",")[1]) for pair in points.split()]
    return len(corners), corners.index(min(corners))


def _series(count: int, points: int = 3) -> Sequence[Series]:
    return [
        Series(name=f"s{index}", values=[index + step for step in range(points)])
        for index in range(count)
    ]


def _points(polyline: Mapping[str, str], /) -> Sequence[tuple[float, float]]:
    return [
        (float(x), float(y)) for x, y in (point.split(",") for point in polyline["points"].split())
    ]


def test_a_line_chart_draws_one_polyline_for_each_series() -> None:
    html = render(ui.line_chart("T", labels=["a", "b", "c"], series=_series(2)))
    assert _tags(html, "path") == []
    lines = _tags(html, "polyline")
    assert len(lines) == 2
    for line in lines:
        assert len(_points(line)) == 3
        assert line["vector-effect"] == "non-scaling-stroke"

    # the points of every series are at the same places along the axis, one for each label
    assert [x for x, _ in _points(lines[0])] == [x for x, _ in _points(lines[1])]

    assert _cells(html) == [["a", "0", "1"], ["b", "1", "2"], ["c", "2", "3"]]
    assert _texts(html, "desc") == [
        "Line chart of 2 series (s0, s1) over 3 points, from a to c; values from 0 to 3."
    ]


def test_series_differ_by_dashes_and_marker_shapes_and_not_by_colour_alone() -> None:
    labels = ["a", "b"]
    html = render(ui.line_chart("T", labels=labels, series=_series(6, 2)))
    drawing = _drawing(html)
    groups = [group.split("</g>")[0] for group in drawing.split("<g>")[1:]]
    assert len(groups) == 6
    marks = []
    for group in groups:
        dash = _tags(group, "polyline")[0].get("stroke-dasharray")
        shapes = tuple(tag for tag in ("circle", "rect", "polygon") if f"<{tag} " in group)
        points = [_outline(tag["points"]) for tag in _tags(group, "polygon")]
        marks.append((dash, shapes, tuple(points)))

    assert len(set(marks)) == 6
    assert len({dash for dash, _, _ in marks}) == 6
    assert len({(shapes, points) for _, shapes, points in marks}) == 6


def test_the_legend_repeats_the_dashes_and_markers_of_the_drawing() -> None:
    html = render(ui.line_chart("T", labels=["a", "b"], series=_series(3, 2)))
    legend = _legend(html)
    assert re.findall(r"<span>([^<]*)</span>", legend) == ["s0", "s1", "s2"]
    marks = legend.split("<li>")[1:]
    assert len(marks) == 3
    assert "stroke-dasharray" not in marks[0]
    assert 'stroke-dasharray="6 4"' in marks[1]
    assert 'stroke-dasharray="2 4"' in marks[2]
    assert "<circle" in marks[0] and "<rect" in marks[1] and "<polygon" in marks[2]
    assert all('aria-hidden="true"' in mark for mark in marks)


def _cross(markup: str, /) -> str:
    """The crosshair of a line chart, with the markers the client script moves to a point."""
    return markup.split("data-chart-cross")[1].split("</g>", maxsplit=1)[0]


def _marked(markup: str, /) -> Sequence[tuple[float, float]]:
    """The centres of the circles drawn at points of the line, apart from the crosshair."""
    drawing = _drawing(markup).split("data-chart-cross")[0]
    return [(float(tag["cx"]), float(tag["cy"])) for tag in _tags(drawing, "circle")]


def test_markers_are_at_the_ends_of_a_line_unless_told() -> None:
    labels = [str(n) for n in range(40)]
    ends = render(ui.line_chart("T", labels=labels, series=_series(1, 40)))
    points = _points(_tags(ends, "polyline")[0])
    assert _marked(ends) == [points[0], points[-1]]
    every = render(ui.line_chart("T", labels=labels, series=_series(1, 40), markers=True))
    assert _marked(every) == list(points)
    hovered = render(ui.line_chart("T", labels=labels, series=_series(1, 40), markers=False))
    assert _marked(hovered) == []
    # in every case the point under the crosshair has its marker, moved there by the script
    for html in (ends, every, hovered):
        assert len(_tags(_cross(html), "circle")) == 1


def test_the_crosshair_holds_a_line_across_the_plot_and_a_marker_of_each_series() -> None:
    html = render(ui.line_chart("T", labels=["a", "b"], series=_series(3, 2)))
    cross = _cross(html)
    (line,) = _tags(cross, "line")
    assert (line["x1"], line["x2"], line["y1"], line["y2"]) == ("0", "0", "24", "260")
    assert line["stroke-dasharray"] == "2 2"
    # the marker of each series, in its shape, at the origin until the script moves it
    assert len(_tags(cross, "circle")) == len(_tags(cross, "rect")) == 1
    assert len(_tags(cross, "polygon")) == 1
    assert _tags(cross, "circle")[0]["cx"] == "0"
    # hidden until the script marks it active
    group = re.search(r"<g data-chart-cross=\"\" class=\"([^\"]+)\"", html)
    assert group
    assert re.search(rf"\.{group.group(1)}\{{display:none\}}", _sheet())
    assert re.search(rf"\.{group.group(1)}\[data-chart-active\]\{{display:inline\}}", _sheet())


def test_a_single_point_is_a_marker_as_a_line_of_one_point_is_nothing() -> None:
    html = render(
        ui.line_chart("T", labels=["a"], series=[Series(name="s", values=[3])], markers=False)
    )
    assert _tags(_drawing(html), "path") == []
    # the polyline of one point draws nothing, and is there for the script to read
    assert len(_points(_tags(html, "polyline")[0])) == 1
    assert len(_marked(html)) == 1


def test_an_area_is_filled_down_to_zero_and_the_axis_includes_it() -> None:
    html = render(
        ui.line_chart("T", labels=["a", "b"], series=[Series(name="s", values=[10, 20])], area=True)
    )
    (area,) = _tags(html, "path")
    (line,) = _tags(html, "polyline")
    assert area["d"].endswith("Z")
    assert "stroke-dasharray" not in area
    drawn = "M" + "L".join(f"{x:g} {y:g}" for x, y in _points(line))
    assert area["d"].startswith(drawn)
    assert "0" in _texts(html, "text")
    plain = render(
        ui.line_chart("T", labels=["a", "b"], series=[Series(name="s", values=[10, 20])])
    )
    assert "0" not in _texts(plain, "text")
    assert _tags(plain, "path") == []


def test_a_flat_series_and_negatives_have_an_axis() -> None:
    flat = render(ui.line_chart("T", labels=["a", "b"], series=[Series(name="s", values=[5, 5])]))
    assert "NaN" not in flat and "inf" not in flat
    negative = render(
        ui.line_chart("T", labels=["a", "b"], series=[Series(name="s", values=[-4, 3])])
    )
    assert "0" in _texts(negative, "text")
    assert any(text.startswith("-") for text in _texts(negative, "text"))


def test_the_points_of_a_line_are_compact() -> None:
    labels = [str(n) for n in range(2000)]
    html = render(
        ui.line_chart(
            "T", labels=labels, series=[Series(name="s", values=[n * 0.37 for n in range(2000)])]
        )
    )
    assert len(html) < 200_000
    assert len(_tags(html, "polyline")) == 1


# -- donut


def test_the_angles_of_a_donut_add_up_to_a_full_turn() -> None:
    for values in ([1, 1, 1], [3, 1], [0.1, 0.2, 0.7], [1e-9, 1], [5], [0, 4, 0, 1]):
        angles = _donut_angles(values)
        assert len(angles) == len(values)
        assert sum(angles) == pytest.approx(360, abs=1e-9)
        assert all(angle >= 0 for angle in angles)

    assert _donut_angles([1, 1]) == [180, 180]
    assert _donut_angles([0, 0]) == [0, 0]


def test_a_donut_draws_a_slice_for_every_part_with_a_value() -> None:
    html = render(
        ui.donut_chart(
            "T",
            data=[Datum(label="a", value=1), Datum(label="b", value=0), Datum(label="c", value=3)],
            center="4",
        )
    )
    paths = _tags(html, "path")
    assert len(paths) == 2
    assert all(path["d"].startswith("M") and path["d"].endswith("Z") for path in paths)
    quarter, rest = paths
    assert " 0 0 1 " in quarter["d"]  # a quarter is a small arc
    assert " 0 1 1 " in rest["d"]  # three quarters is a large one
    # no share is written on a slice: the legend has them. The centre is the text given
    assert _texts(html, "text") == ["4"]
    assert "4" in _drawing(html)


def test_a_whole_ring_is_two_arcs_and_its_hole_the_opposite_way() -> None:
    html = render(ui.donut_chart("T", data=[Datum(label="a", value=5)]))
    (path,) = _tags(html, "path")
    assert path["d"].count("A") == 4
    assert path["d"].count("M") == 2


def test_the_legend_and_the_table_give_every_part_with_its_percentage() -> None:
    html = render(
        ui.donut_chart(
            "T",
            data=[Datum(label="a", value=1), Datum(label="b", value=0), Datum(label="c", value=3)],
        )
    )
    legend = html.split("<ul")[1].split("</ul>")[0]
    assert re.findall(r"<span>([^<]*)</span>", legend) == [
        "a",
        "1",
        "25%",
        "b",
        "0",
        "0%",
        "c",
        "3",
        "75%",
    ]
    assert _cells(html) == [["a", "1", "25%"], ["b", "0", "0%"], ["c", "3", "75%"]]
    assert _texts(html, "desc") == ["Donut chart of 3 parts, total 4. Largest: c, 75%."]


def _ends(path: str, /) -> tuple[complex, complex, complex, complex]:
    """The corners of a slice: where its rim starts and ends, where its hole ends and starts."""
    numbers = [float(number) for number in re.findall(r"-?\d+(?:\.\d+)?", path)]
    # M x y A rx ry 0 large 1 x y L x y A rx ry 0 large 0 x y Z
    return (
        complex(numbers[0], numbers[1]),
        complex(numbers[7], numbers[8]),
        complex(numbers[9], numbers[10]),
        complex(numbers[16], numbers[17]),
    )


def test_slices_are_apart_by_a_real_gap_as_wide_at_the_hole_as_at_the_rim() -> None:
    html = render(
        ui.donut_chart(
            "T",
            data=[Datum(label="a", value=1), Datum(label="b", value=2), Datum(label="c", value=3)],
        )
    )
    slices = [_ends(path["d"]) for path in _tags(html, "path")]
    assert len(slices) == 3
    # nothing is painted in the gap - whatever is behind the chart shows through it
    for index, (_, rim_end, hole_end, _) in enumerate(slices):
        rim_start, _, _, hole_start = slices[(index + 1) % 3]
        assert abs(rim_start - rim_end) == pytest.approx(1.5, abs=0.03)
        assert abs(hole_start - hole_end) == pytest.approx(1.5, abs=0.03)
    # the ring is 20 thick, of outer radius 72, around the middle of the drawing
    rim_start, _, _, hole_start = slices[0]
    assert abs(rim_start - complex(76, 76)) == pytest.approx(72, abs=0.02)
    assert abs(hole_start - complex(76, 76)) == pytest.approx(52, abs=0.02)


def test_a_slice_narrower_than_the_gaps_is_still_a_mark_but_draws_nothing() -> None:
    html = render(
        ui.donut_chart("T", data=[Datum(label="a", value=1), Datum(label="b", value=2000)])
    )
    tiny, _ = (_ends(path["d"]) for path in _tags(html, "path"))
    rim_start, rim_end, hole_end, hole_start = tiny
    assert rim_start == rim_end
    assert hole_start == hole_end
    assert 'data-chart-mark="0"' in html
    # a whole ring has no gap
    (whole,) = _tags(render(ui.donut_chart("T", data=[Datum(label="a", value=1)])), "path")
    assert whole["d"].count("M") == 2


def test_slices_are_outlined_by_pattern_under_forced_colors_only() -> None:
    html = render(
        ui.donut_chart(
            "T",
            data=[Datum(label="a", value=1), Datum(label="b", value=1), Datum(label="c", value=1)],
        )
    )
    sheet = _sheet()
    dashes = []
    for path in _tags(html, "path"):
        assert path["vector-effect"] == "non-scaling-stroke"
        rule = re.search(rf"\.{path['class']}\{{([^}}]*)\}}", sheet)
        assert rule
        assert "stroke" not in rule.group(1)
        forced = re.search(
            rf"@media \(forced-colors: ?active\)\{{\.{path['class']}\{{([^}}]*)\}}", sheet
        )
        assert forced
        dashes.append(re.search(r"stroke-dasharray:([^;}]*)", forced.group(1)))

    assert all(dashes)
    assert len({dash.group(1) for dash in dashes if dash}) == 3


def test_a_donut_of_nothing_is_an_empty_ring_and_not_an_error() -> None:
    html = render(ui.donut_chart("T", data=[Datum(label="a", value=0), Datum(label="b", value=0)]))
    assert _tags(html, "path") == []
    assert len(_tags(html, "circle")) == 1  # the track
    assert "NaN" not in html
    assert _cells(html) == [["a", "0", "0%"], ["b", "0", "0%"]]
    assert "All values are zero" in _texts(html, "desc")[0]


def test_a_donut_refuses_negative_values_and_more_parts_than_colours() -> None:
    with pytest.raises(MarkupError, match="negative"):
        ui.donut_chart("T", data=[Datum(label="a", value=-1), Datum(label="b", value=2)])

    with pytest.raises(MarkupError, match="at most 6"):
        ui.donut_chart("T", data=[Datum(label=str(index), value=1) for index in range(7)])

    assert render(
        ui.donut_chart("T", data=[Datum(label=str(index), value=1) for index in range(6)])
    )


# -- sparkline


def test_a_sparkline_is_an_image_named_by_its_label_and_what_the_values_do() -> None:
    html = render(ui.sparkline(3, 1, 4, 1, 5, label="Visits"))
    (drawing,) = _tags(html, "svg")
    assert drawing["role"] == "img"
    assert drawing["aria-label"] == "Visits: 5 values, first 3, last 5, lowest 1, highest 5"
    assert "<table" not in html and "<figure" not in html
    (path,) = _tags(html, "path")
    assert path["d"].startswith("M2 ") and path["d"].count("L") == 4
    assert path["vector-effect"] == "non-scaling-stroke"
    # the last point is a dot of 6px, on the end of the line
    (dot,) = _tags(html, "circle")
    assert dot["r"] == "3"
    assert path["d"].endswith(f"L{dot['cx']} {dot['cy']}")
    assert drawing["viewBox"] == "0 0 96 28"


def test_a_sparkline_refuses_a_list_or_a_text_passed_positionally() -> None:
    for given in ([1, 2], "123", (1, 2)):
        with pytest.raises(MarkupError):
            ui.sparkline(given, label="L")


def test_a_sparkline_of_one_value_or_a_flat_one_is_a_straight_line() -> None:
    for values in ([2], [2, 2, 2]):
        (path,) = _tags(render(ui.sparkline(*values, label="L")), "path")
        assert path["d"] == "M2 14L92 14"


# -- refusals and caps


def test_a_series_is_checked_where_it_is_made() -> None:
    for values in ([], [math.nan], [math.inf], [True], "123", [1e16], [None]):
        with pytest.raises(ValidationError):
            Series(name="s", values=values)

    with pytest.raises(ValidationError):
        Series(name=" ", values=[1])

    with pytest.raises(ValidationError):
        Series(name="s", values=[0] * 2001)

    assert Series(name="s", values=[1, 2.5]).values == (1, 2.5)


def test_charts_refuse_what_does_not_fit_together() -> None:
    with pytest.raises(MarkupError, match="value for each label"):
        ui.line_chart("T", labels=["a", "b"], series=_series(1, 3))

    with pytest.raises(MarkupError, match="value for each label"):
        ui.grouped_bar_chart("T", labels=["a", "b"], series=_series(1, 3))

    with pytest.raises(MarkupError, match="Datum"):
        ui.bar_chart("T", data=_series(1, 3))

    with pytest.raises(TypeError):
        ui.bar_chart("T", data=[Datum(label="a", value=1)], labels=["a"])  # pyright: ignore[reportCallIssue]

    with pytest.raises(MarkupError, match="title"):
        ui.bar_chart(" ", data=[Datum(label="a", value=1)])

    with pytest.raises(MarkupError, match="label"):
        ui.sparkline(1, label="")


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf, True, "3", None, 1e16])
def test_values_which_are_not_finite_numbers_are_refused(bad: object) -> None:
    if bad != "3":  # a text of a number is read as the number
        with pytest.raises(ValidationError):
            Datum(label="a", value=bad)

    with pytest.raises(MarkupError):
        ui.sparkline(1, bad, label="L")


def test_a_datum_needs_a_label() -> None:
    with pytest.raises(ValidationError):
        Datum(label=" ", value=1)


@pytest.mark.parametrize("bad", [[("a", 1)], ["ab"], [Series(name="a", values=[1])], "ab"])
def test_data_is_a_sequence_of_datum(bad: object) -> None:
    with pytest.raises(MarkupError):
        ui.bar_chart("T", data=bad)

    with pytest.raises(MarkupError):
        ui.donut_chart("T", data=bad)


def test_the_title_is_the_only_positional_argument_of_a_chart() -> None:
    with pytest.raises(TypeError):
        ui.bar_chart("T", [Datum(label="a", value=1)])  # pyright: ignore[reportCallIssue]

    with pytest.raises(TypeError):
        ui.line_chart("T", ["a"], _series(1, 1))  # pyright: ignore[reportCallIssue]


def _inside(markup: str, width: float = 520) -> None:
    # every coordinate along the width, and the text itself at about 6.6 units a character
    for attributes in _tags(markup, "line") + _tags(markup, "rect"):
        for name in ("x", "x1", "x2"):
            if name in attributes:
                assert 0 <= float(attributes[name]) <= width
        if "width" in attributes:
            assert float(attributes["width"]) >= 0
            assert float(attributes["x"]) + float(attributes["width"]) <= width + 0.01

    for path in re.findall(r' d="([^"]*)"', markup):
        for x in re.findall(r"[ML] ?(-?[0-9.]+)[ ,]", path):
            assert 0 <= float(x) <= width

    for match in re.finditer(r"<text\b([^>]*)>([^<]*)</text>", markup):
        attributes = dict(re.findall(r'([A-Za-z0-9-]+)="([^"]*)"', match.group(1)))
        if "x" not in attributes:
            continue

        x, reach = float(attributes["x"]), len(match.group(2)) * 6.6
        anchor = attributes.get("text-anchor", "start")
        low, high = {"end": (x - reach, x), "middle": (x - reach / 2, x + reach / 2)}.get(
            anchor, (x, x + reach)
        )
        assert low >= -0.01 and high <= width + 0.01, match.group(0)


LONG = "x" * 60


@pytest.mark.parametrize("orientation", ["vertical", "horizontal"])
@pytest.mark.parametrize("count", [3, 20])
def test_long_value_texts_do_not_push_a_bar_chart_out_of_its_drawing(
    orientation: str, count: int
) -> None:
    html = render(
        ui.bar_chart(
            "T",
            data=[Datum(label=f"c{index}", value=index + 1) for index in range(count)],
            orientation=orientation,  # pyright: ignore[reportArgumentType]
            format=lambda value: LONG,
        )
    )
    _inside(html)
    assert "…" in html
    # the table keeps the whole text
    assert LONG in html


def test_long_value_texts_do_not_push_grouped_bars_and_lines_out_of_their_drawing() -> None:
    for orientation in ("vertical", "horizontal"):
        _inside(
            render(
                ui.grouped_bar_chart(
                    "T",
                    labels=["a", "b"],
                    series=_series(1, 2),
                    orientation=orientation,  # pyright: ignore[reportArgumentType]
                    format=lambda value: LONG,
                )
            )
        )

    html = render(
        ui.line_chart("T", labels=["a", "b", "c"], series=_series(1, 3), format=lambda v: LONG)
    )
    _inside(html)
    assert LONG in html


def test_a_chart_id_is_the_id_of_the_figure_and_the_inner_ids_derive_from_it() -> None:
    data = [Datum(label="a", value=1)]
    charts = {
        "bar": ui.bar_chart("T", data=data, id="sales"),
        "grouped": ui.grouped_bar_chart("T", labels=["a"], series=_series(1, 1), id="sales"),
        "line": ui.line_chart("T", labels=["a"], series=_series(1, 1), id="sales"),
        "donut": ui.donut_chart("T", data=data, id="sales"),
        "empty": ui.bar_chart("T", data=[], id="sales"),
    }
    for kind, node in charts.items():
        html = render(node)
        assert _tags(html, "figure")[0].get("id") == "sales", kind
        assert html.count('id="sales"') == 1, kind

    assert 'id="sales-title"' in render(charts["bar"])
    assert "id=" not in render(ui.bar_chart("T", data=[])).split(">", 1)[0]


def test_a_donut_writes_percentages_by_the_one_rule_of_percentages() -> None:
    html = render(
        ui.donut_chart("T", data=[Datum(label="a", value=1225), Datum(label="b", value=8775)])
    )
    assert "12.3%" in html
    assert "12.2%" not in html
    # a share on the edge of a rounding is taken from the fraction, not a float of it times 100
    edge = render(
        ui.donut_chart("T", data=[Datum(label="a", value=247), Datum(label="b", value=1753)])
    )
    assert "12.4%" in edge


def test_a_chart_may_be_targeted_by_its_id() -> None:
    node = ui.bar_chart("T", data=[Datum(label="a", value=1)], id=Target(id="sales"))
    assert _tags(render(node), "figure")[0]["id"] == "sales"


def test_the_id_of_a_chart_is_checked_by_the_one_rule_of_ids() -> None:
    data = [Datum(label="a", value=1)]
    assert "sales-title" in render(ui.bar_chart("T", data=data, id="sales"))
    for bad in ("1a", "a.b", "a b"):
        with pytest.raises(MarkupError):
            ui.bar_chart("T", data=data, id=bad)


def test_series_beyond_the_palette_and_data_beyond_the_page_are_refused() -> None:
    with pytest.raises(MarkupError, match="at most 6 series"):
        ui.line_chart("T", labels=["a"], series=_series(7, 1))

    with pytest.raises(MarkupError, match="at most 6 series"):
        ui.grouped_bar_chart("T", labels=["a"], series=_series(7, 1))

    assert render(ui.line_chart("T", labels=["a"], series=_series(6, 1)))
    with pytest.raises(MarkupError, match="at most 2000"):
        ui.line_chart("T", labels=[str(n) for n in range(2001)], series=_series(1, 2000))

    with pytest.raises(MarkupError, match="at most 200"):
        ui.bar_chart("T", data=[Datum(label=str(n), value=1) for n in range(201)])

    assert render(ui.bar_chart("T", data=[Datum(label=str(n), value=n) for n in range(200)]))
    with pytest.raises(MarkupError, match="at most 2000"):
        ui.sparkline(*[1] * 2001, label="L")


def test_a_series_is_not_a_pair_and_a_pair_is_not_a_series() -> None:
    with pytest.raises(MarkupError):
        ui.line_chart("T", labels=["a"], series=[Datum(label="a", value=1)])


# -- styles


def _sheet() -> str:
    return _main_css((), Styles()).text


def test_the_palette_tokens_and_every_style_of_the_charts_are_in_the_stylesheet() -> None:
    sheet = _sheet()
    for index in range(1, 7):
        assert f"--pv-chart-{index}:" in sheet
        assert TOKENS[f"--pv-chart-{index}"][1]

    dark = Branding().stylesheet().split("@media")[1]
    assert "--pv-chart-1:" in dark
    for style in _charts.STYLES.styles:
        assert f".{style.name}" in sheet

    assert set(_charts.STYLES.styles) <= set(STYLES.styles)


def test_the_series_use_the_palette_through_a_fixed_set_of_styles() -> None:
    sheet = _sheet()
    html = render(ui.line_chart("T", labels=["a", "b"], series=_series(3, 2)))
    for index in (1, 2, 3):
        assert any(
            f"stroke:var(--pv-chart-{index})" in rule
            for rule in re.findall(r"\.pv-[0-9a-f]+\{[^}]*\}", sheet)
        )

    rendered = render(ui.line_chart("T", labels=["a", "b"], series=_series(3, 2)))
    assert html == rendered  # nothing is defined by the call: the output is the same every time


def test_forced_colors_keep_the_series_apart_by_more_than_colour() -> None:
    sheet = _sheet()
    assert "@media (forced-colors: active){" in sheet or "@media (forced-colors: active) {" in sheet
    html = render(ui.line_chart("T", labels=["a", "b"], series=_series(2, 2)))
    classes = {tag["class"] for tag in _tags(html, "polyline")}
    assert len(classes) == 2
    for name in classes:
        forced = re.search(
            rf"@media \(forced-colors: active\)\s*\{{\s*\.{name}\{{([^}}]*)\}}", sheet
        )
        assert forced
        assert "CanvasText" in forced.group(1)

    assert all("stroke-dasharray" in tag for tag in _tags(html, "polyline")[1:])


def test_small_values_keep_their_digits_in_the_table_and_on_the_axis() -> None:
    html = render(
        ui.bar_chart(
            "T",
            data=[
                Datum(label="a", value=0.0004),
                Datum(label="b", value=0.0034),
                Datum(label="c", value=0.001),
            ],
        )
    )
    assert [row[1] for row in _cells(html)] == ["0.0004", "0.0034", "0.001"]
    ticks = re.findall(r'text-anchor="end"[^>]*>([^<]*)</text>', html)
    assert len(set(ticks)) == len(ticks) >= 3


def test_more_pairs_than_series_can_hold_are_a_markup_error() -> None:
    with pytest.raises(MarkupError, match="at most 200"):
        ui.bar_chart("T", data=[Datum(label=str(n), value=1) for n in range(2001)])


@pytest.mark.parametrize("count", [1, 2, 5, 12, 13, 24, 31, 100])
@pytest.mark.parametrize("name", ["{}", "Week {}", "December the {}"])
def test_the_ends_of_a_line_are_labelled_within_it_and_no_label_covers_another(
    count: int, name: str
) -> None:
    labels = [name.format(index) for index in range(count)]
    html = render(ui.line_chart("T", labels=labels, series=_series(1, count)))
    written = [
        (float(tag["x"]), tag["text-anchor"], text)
        for tag, text in zip(
            _tags(_drawing(html), "text"), _texts(_drawing(html), "text"), strict=True
        )
        if tag.get("y") == "284"
    ]
    assert labels[-1].startswith(written[-1][2].rstrip("…"))
    edges = [
        (x - width, x)
        if anchor == "end"
        else (x, x + width)
        if anchor == "start"
        else (x - width / 2, x + width / 2)
        for x, anchor, text in written
        for width in (len(text) * _charts._CHAR,)  # pyright: ignore[reportPrivateUsage]
    ]
    assert labels[0].startswith(written[0][2].rstrip("…"))
    assert edges[0][0] >= -0.01
    assert edges[-1][1] <= 520 + 0.01
    assert all(left[1] <= right[0] + 0.01 for left, right in itertools.pairwise(edges))


# -- words, ids, sizes, outlines


def test_chart_text_defaults_to_the_english_words() -> None:
    html = render(
        ui.grouped_bar_chart(
            "T",
            labels=["x"],
            series=[Series(name="a", values=[1]), Series(name="b", values=[2])],
            stacked=True,
        )
    )
    assert _heads(html) == ["Category", "a", "b", "Total"]
    assert ui.donut_chart("T", data=[Datum(label="a", value=1)])
    assert _heads(render(ui.donut_chart("T", data=[Datum(label="a", value=1)]))) == [
        "Category",
        "Value",
        "Share",
    ]


def test_every_visible_word_of_every_chart_is_the_callers() -> None:
    text = ChartText(
        category_head="Kategoria",
        value_head="Wartość",
        total_head="Razem",
        share_head="Udział",
        categories="{count} kategorii",
        one_category="1 kategoria",
        bar_summary="Słupki: {categories}; max {high_label} {high}; min {low_label} {low}.",
        bars_summary="Słupki {series} ({names}), {categories}, {low}-{high}.",
        line_summary="Linie {series} ({names}), {points}, {first}-{last}, {low}-{high}.",
        donut_summary="Kółko {parts}, {total}, {label} {share}.",
        donut_zero_summary="Kółko {parts} zer {total}.",
        sparkline="{label}: {count}, {first}, {last}, {low}, {high}",
    )
    bar = render(
        ui.bar_chart("T", data=[Datum(label="A", value=1), Datum(label="B", value=3)], text=text)
    )
    assert _heads(bar) == ["Kategoria", "Wartość"]
    assert _texts(bar, "desc") == ["Słupki: 2 kategorii; max B 3; min A 1."]
    assert _texts(render(ui.bar_chart("T", data=[Datum(label="A", value=1)], text=text)), "desc")[
        0
    ].startswith("Słupki: 1 kategoria;")
    grouped = render(
        ui.grouped_bar_chart(
            "T",
            labels=["x"],
            series=[Series(name="a", values=[1]), Series(name="b", values=[2])],
            stacked=True,
            text=text,
        )
    )
    assert _heads(grouped)[-1] == "Razem"
    assert _texts(grouped, "desc") == ["Słupki 2 (a, b), 1 kategoria, 1-2."]
    line = render(
        ui.line_chart("T", labels=["p", "q"], series=[Series(name="a", values=[1, 2])], text=text)
    )
    assert _texts(line, "desc") == ["Linie 1 (a), 2, p-q, 1-2."]
    donut = render(
        ui.donut_chart("T", data=[Datum(label="a", value=1), Datum(label="b", value=3)], text=text)
    )
    assert _heads(donut) == ["Kategoria", "Wartość", "Udział"]
    assert _texts(donut, "desc") == ["Kółko 2, 4, b 75%."]
    assert _texts(
        render(ui.donut_chart("T", data=[Datum(label="a", value=0)], text=text)), "desc"
    ) == ["Kółko 1 zer 0."]
    spark = render(ui.sparkline(1, 3, label="L", text=text))
    assert 'aria-label="L: 2, 1, 3, 1, 3"' in spark


@pytest.mark.parametrize(
    "field",
    [
        "categories",
        "one_category",
        "bar_summary",
        "bars_summary",
        "line_summary",
        "donut_summary",
        "donut_zero_summary",
        "sparkline",
    ],
)
@pytest.mark.parametrize(
    "template", ["{nope}", "{0}", "{", "{count[0]}", "{count.real}", "{count!r}"]
)
def test_a_template_with_an_unknown_placeholder_is_refused(field: str, template: str) -> None:
    with pytest.raises(ValidationError, match=field):
        ChartText(**{field: template})


def test_a_known_placeholder_with_a_format_spec_is_refused() -> None:
    with pytest.raises(ValidationError, match="sparkline"):
        ChartText(sparkline="{label:>5}")

    with pytest.raises(ValidationError, match="donut_summary"):
        ChartText(donut_summary="{total} {parts!r}")


def test_literal_braces_are_written_with_doubling() -> None:
    html = render(
        ui.donut_chart(
            "T",
            data=[Datum(label="a", value=1)],
            text=ChartText(donut_summary="{{{parts}}} {total}"),
        )
    )
    assert _texts(html, "desc") == ["{1} 1"]


def test_the_heads_of_the_table_are_not_empty() -> None:
    with pytest.raises(ValidationError, match="category_head"):
        ChartText(category_head=" ")


def test_the_text_has_to_be_a_chart_text() -> None:
    with pytest.raises(MarkupError, match="ChartText"):
        ui.line_chart("T", labels=["a"], series=_series(1, 1), text="Category")


def test_ids_come_from_the_id_given_and_repeated_charts_do_not_clash() -> None:
    first = render(ui.bar_chart("T", data=[Datum(label="A", value=1)], id="sales"))
    second = render(ui.bar_chart("T", data=[Datum(label="A", value=1)], id="costs"))
    (drawing,) = _tags(first, "svg")
    assert drawing["aria-labelledby"] == "sales-title"
    assert drawing["aria-describedby"] == "sales-desc"
    assert 'id="sales-title"' in first and 'id="sales-desc"' in first
    assert 'id="costs-title"' in second
    for chart in (
        ui.line_chart("T", labels=["a"], series=_series(1, 1), id="line"),
        ui.donut_chart("T", data=[Datum(label="a", value=1)], id="ring"),
    ):
        assert "-title" in render(chart)


def test_without_an_id_the_ids_are_derived_from_the_texts() -> None:
    assert _sales() == _sales()
    other = render(
        ui.bar_chart(
            "Other",
            data=[
                Datum(label="North", value=3),
                Datum(label="South", value=5.5),
                Datum(label="West", value=0),
            ],
        )
    )
    assert _tags(_sales(), "title")[0]["id"] != _tags(other, "title")[0]["id"]


@pytest.mark.parametrize("bad", ["", "a b", 'a"b'])
def test_an_id_with_whitespace_or_markup_is_refused(bad: str) -> None:
    with pytest.raises(MarkupError):
        ui.bar_chart("T", data=[Datum(label="A", value=1)], id=bad)


def _rule_of(markup: str, sheet: str, /) -> str:
    match = re.search(rf"\.{_tags(_drawing(markup), 'svg')[0]['class']}\{{([^}}]*)\}}", sheet)
    assert match
    return match.group(1)


def test_the_drawing_scales_to_its_place_and_nothing_scrolls() -> None:
    sheet = _sheet()
    for chart in (
        ui.bar_chart("T", data=[Datum(label="A", value=1)]),
        ui.grouped_bar_chart("T", labels=["a"], series=_series(1, 1)),
        ui.line_chart("T", labels=["a"], series=_series(1, 1)),
        ui.donut_chart("T", data=[Datum(label="A", value=1)]),
    ):
        html = render(chart)
        # the drawing comes before the table of the data, which is a region of its own
        drawing = html.split("<details")[0]
        # no region to scroll: the one stop of the keyboard is the group whose values the keys
        # read, which the client script makes one
        assert 'role="group" aria-label="T"' in drawing
        assert 'role="region"' not in drawing
        assert "viewBox" in _tags(_drawing(html), "svg")[0]
        rule = _rule_of(html, sheet)
        assert "min-width" not in rule
        assert "height:auto" in rule
        assert "max-width:520px" in rule or "max-width:100%" in rule

    for chart in (
        ui.bar_chart("T", data=[Datum(label="A", value=1)]),
        ui.line_chart("T", labels=["a"], series=_series(1, 1)),
    ):
        assert "width:100%" in _rule_of(render(chart), sheet)

    # the text is 18 units of a drawing 520 wide: 18px at its widest, smaller with the drawing
    assert "max-width:520px" in _rule_of(
        render(ui.bar_chart("T", data=[Datum(label="A", value=1)])), sheet
    )


def test_the_text_of_a_drawing_stays_readable_on_a_narrow_place() -> None:
    sheet = _sheet()
    for chart in (
        ui.bar_chart("T", data=[Datum(label="A", value=-1), Datum(label="B", value=3)]),
        ui.bar_chart("T", data=[Datum(label="A", value=2)], orientation="horizontal"),
        ui.grouped_bar_chart("T", labels=["a", "b"], series=_series(1, 2), stacked=True),
        ui.line_chart("T", labels=["a", "b"], series=_series(1, 2)),
    ):
        html = render(chart)
        width = float(_tags(_drawing(html), "svg")[0]["viewBox"].split()[2])
        classes = {tag["class"] for tag in _tags(_drawing(html), "text")}
        assert classes
        for name in classes:
            rule = re.search(rf"\.{name}\{{([^}}]*)\}}", sheet)
            assert rule
            size = re.search(r"font-size:([\d.]+)px", rule.group(1))
            assert size
            # the drawing takes the width of its place: at 300px the text is at least 10px
            assert float(size.group(1)) / width * 300 >= 10

    # the ring is shown at a fixed size, 12.5rem of 16px: its text is as big as the others' at 520px
    for center in ("12", "a long text"):
        html = render(ui.donut_chart("T", data=[Datum(label="A", value=1)], center=center))
        width = float(_tags(html, "svg")[0]["viewBox"].split()[2])
        (name,) = {tag["class"] for tag in _tags(_drawing(html), "text")}
        rule = _rule_of(html.replace(name, _tags(html, "svg")[0]["class"], 1), sheet)
        shown = float(re.search(r"width:([\d.]+)rem", rule).group(1)) * 16  # pyright: ignore[reportOptionalMemberAccess]
        text = re.search(rf"\.{name}\{{[^}}]*font-size:([\d.]+)px", sheet)
        assert text
        assert float(text.group(1)) / width * shown >= 18


def test_every_series_has_a_pattern_under_forced_colors_and_the_swatch_of_the_legend_shows_it() -> (
    None
):
    sheet = _sheet()
    html = render(
        ui.grouped_bar_chart(
            "T", labels=["x"], series=[Series(name=str(n), values=[n + 1]) for n in range(6)]
        )
    )
    # the swatches are the squares of 10 units, one in the fill of each series
    legend = _tags(_legend(html), "rect")
    assert [(tag["width"], tag["height"], tag["rx"]) for tag in legend] == [("10", "10", "2")] * 6
    patterns = []
    for name in (tag["class"] for tag in legend):
        rule = re.search(rf"\.{name}\{{([^}}]*)\}}", sheet)
        assert rule
        # no outline outside forced colors: the gap of the surface and the legend tell series apart
        assert "stroke" not in rule.group(1)
        forced = re.search(rf"@media \(forced-colors: ?active\)\{{\.{name}\{{([^}}]*)\}}", sheet)
        assert forced
        found = re.search(r"stroke-dasharray:([^;}]*)", forced.group(1))
        assert found
        patterns.append(found.group(1))

    assert len(set(patterns)) == 6


def test_no_share_is_written_on_a_slice() -> None:
    html = render(
        ui.donut_chart("T", data=[Datum(label="a", value=8), Datum(label="b", value=92)], center="")
    )
    assert _texts(html, "text") == []


def test_the_hole_of_a_donut_holds_the_total_unless_told_otherwise() -> None:
    assert (
        _texts(
            render(
                ui.donut_chart(
                    "T", data=[Datum(label="a", value=1234), Datum(label="b", value=1000)]
                )
            ),
            "text",
        )[-1]
        == "2 234"
    )
    assert (
        _texts(
            render(
                ui.donut_chart(
                    "T", data=[Datum(label="a", value=1)], format=lambda v: f"{v:.0f} kg"
                )
            ),
            "text",
        )[-1]
        == "1 kg"
    )
    assert _texts(render(ui.donut_chart("T", data=[Datum(label="a", value=0)])), "text") == ["0"]
    assert not _texts(
        render(
            ui.donut_chart(
                "T", data=[Datum(label="a", value=1), Datum(label="b", value=1)], center=""
            )
        ),
        "text",
    )
    long = render(
        ui.donut_chart("T", data=[Datum(label="a", value=1)], center="a very long centre text")
    )
    assert "a very long…" in long


def test_numbers_are_written_by_the_decimal_of_formatting() -> None:
    assert _cells(render(ui.bar_chart("T", data=[Datum(label="A", value=1234567.891)]))) == [
        ["A", "1 234 567.891"]
    ]
    assert _cells(render(ui.bar_chart("T", data=[Datum(label="A", value=-0.0)]))) == [["A", "0"]]


def test_the_data_toggle_of_a_chart_is_a_target_of_at_least_24px() -> None:
    assert "min-block-size:24px" in compact(_charts.STYLES)


def test_a_tick_label_as_wide_as_its_margin_is_written_whole() -> None:
    # the margin is made to fit the longest label; a rounding error must not cut it to "0…"
    html = render(ui.bar_chart("B", data=[Datum(label="a", value=1)]))
    for tick in ("0.2", "0.4", "0.6", "0.8"):
        assert f">{tick}</text>" in html
    assert "…" not in html


@pytest.mark.parametrize("orientation", ["vertical", "horizontal"])
@pytest.mark.parametrize("stacked", [False, True])
def test_every_bar_has_a_positive_size_however_narrow_its_band(
    orientation: str, stacked: bool
) -> None:
    html = render(
        ui.grouped_bar_chart(
            "T",
            labels=[f"l{index}" for index in range(60)],
            series=[
                Series(name=f"s{slot}", values=[1.0 + (index + slot) % 3 for index in range(60)])
                for slot in range(6)
            ],
            stacked=stacked,
            orientation=orientation,
        )
    )
    drawing = _drawing(html)
    rects = _tags(drawing, "rect")
    paths = _tags(drawing, "path")
    assert rects or paths
    for rect in rects:
        for name in ("width", "height"):
            assert 0 < float(rect[name]) < math.inf
    for path in paths:
        radii = [float(radius) for radius in re.findall(r"A(-?[\d.]+) ", path["d"])]
        assert radii
        assert all(0 < radius < math.inf for radius in radii)
        numbers = [float(number) for number in re.findall(r"-?\d+(?:\.\d+)?", path["d"])]
        # the box of the outline holds the arcs: no radius above half of either side
        coordinates = [
            float(number)
            for command in re.findall(r"[ML][^MLAZ]*", path["d"])
            for number in command[1:].split()
        ]
        assert all(math.isfinite(number) for number in numbers)
        xs, ys = coordinates[0::2], coordinates[1::2]
        assert max(xs) > min(xs)
        assert max(ys) > min(ys)
        assert max(radii) <= min(max(xs) - min(xs), max(ys) - min(ys)) / 2 + 0.01


# -- description, sizes, totals, names at the ends, pending and empty charts

DATA = [Datum(label="a", value=3), Datum(label="b", value=5)]


def _stacked(values: Sequence[Sequence[float]], **options: object) -> str:
    return render(
        ui.grouped_bar_chart(
            "T",
            labels=[f"c{index}" for index in range(len(values[0]))],
            series=[Series(name=f"s{index}", values=row) for index, row in enumerate(values)],
            stacked=True,
            **options,  # pyright: ignore[reportArgumentType]
        )
    )


def test_a_description_is_the_muted_line_in_the_caption_and_the_summary_stays_the_drawings() -> (
    None
):
    charts = {
        "bar": ui.bar_chart("T", data=DATA, description="This week", summary="Mostly b"),
        "grouped": ui.grouped_bar_chart(
            "T", labels=["a"], series=_series(1, 1), description="This week", summary="Mostly b"
        ),
        "line": ui.line_chart(
            "T", labels=["a"], series=_series(1, 1), description="This week", summary="Mostly b"
        ),
        "donut": ui.donut_chart("T", data=DATA, description="This week", summary="Mostly b"),
    }
    for kind, node in charts.items():
        html = render(node)
        caption = re.search(r"<figcaption[^>]*>(.*?)</figcaption>", html)
        assert caption, kind
        assert re.fullmatch(r'T<span class="[^"]+">This week</span>', caption.group(1)), kind
        assert _texts(html, "desc") == ["Mostly b"], kind

    assert "<span" not in re.search(r"<figcaption.*?</figcaption>", _sales())[0]  # pyright: ignore[reportOptionalSubscript]


def test_a_blank_description_is_refused() -> None:
    with pytest.raises(MarkupError, match="description"):
        ui.bar_chart("T", data=DATA, description=" ")

    with pytest.raises(MarkupError, match="description"):
        ui.donut_chart("T", data=DATA, center_description="")


def test_a_small_sparkline_is_64_by_20_and_keeps_its_line_inside() -> None:
    medium = render(ui.sparkline(1, 3, 2, label="L"))
    small = render(ui.sparkline(1, 3, 2, label="L", size="small"))
    assert 'viewBox="0 0 96 28"' in medium
    assert 'viewBox="0 0 64 20"' in small
    assert medium != small
    for html, width, height in ((medium, 96, 28), (small, 64, 20)):
        path = _tags(html, "path")[0]["d"]
        points = [tuple(map(float, point.split())) for point in path[1:].split("L")]
        assert all(2 <= x <= width - 4 and 3 <= y <= height - 3 for x, y in points), html
        dot = _tags(html, "circle")[0]
        assert (float(dot["cx"]), float(dot["cy"])) == points[-1]

    flat = _tags(render(ui.sparkline(5, 5, label="L", size="small")), "path")[0]["d"]
    assert flat == "M2 10L60 10"
    sheet = _sheet()
    assert all(f".{style.name}" in sheet for style in (_charts._SPARK, _charts._SPARK_SMALL))  # pyright: ignore[reportPrivateUsage]


def test_the_net_total_is_written_above_each_stack_where_the_columns_are_few() -> None:
    html = _stacked([[1, 2], [2, 3]])
    drawing = _drawing(html)
    assert _texts(drawing, "text")[-4:] == ["3", "5", "c0", "c1"]
    assert [row[-1] for row in _cells(html)] == ["3", "5"]  # the table's total column agrees
    totals = [tag for tag in _tags(drawing, "text") if tag.get("y") != "284"][-2:]
    _, top_of_first, _, top_of_second = _rects(html)
    assert float(totals[0]["y"]) == pytest.approx(float(top_of_first["y"]) - 6, abs=0.02)
    assert float(totals[1]["y"]) == pytest.approx(float(top_of_second["y"]) - 6, abs=0.02)

    wide = _stacked([[1] * 13, [2] * 13])
    assert all(
        tag["text-anchor"] == "end" or tag["y"] == "284"  # a tick, or a label of a category
        for tag in _tags(_drawing(wide), "text")
    )


def test_a_total_is_the_net_sum_at_the_positive_end_and_follows_the_format() -> None:
    html = _stacked([[3], [-2], [1]], format=lambda value: f"<{value:g}>")
    drawing = _drawing(html)
    assert "&lt;2&gt;" in _texts(drawing, "text")
    _, _, top = _rects(html)  # the one which is on the other positive
    total = next(
        tag
        for tag in _tags(drawing, "text")
        if tag["text-anchor"] == "middle" and tag["y"] != "284"
    )
    assert float(total["y"]) == pytest.approx(float(top["y"]) - 6, abs=0.02)

    nothing_above = _stacked([[-2], [-1]])
    assert "-3" in _texts(_drawing(nothing_above), "text")


def test_totals_are_for_stacks_of_several_series_only() -> None:
    assert "3" not in _texts(_drawing(_stacked([[3, 4]])), "text")[-2:]
    side_by_side = render(
        ui.grouped_bar_chart(
            "T", labels=["a"], series=[Series(name="s", values=[1]), *_series(1, 1)]
        )
    )
    assert _texts(_drawing(side_by_side), "text")[-3:-1] == ["1", "0"]


def test_a_donut_writes_a_second_muted_line_under_the_value_of_its_hole() -> None:
    html = render(ui.donut_chart("T", data=DATA, center="8", center_description="tasks"))
    texts = _texts(_drawing(html), "text")
    assert texts == ["8", "tasks"]
    value, note = _tags(html, "text")
    assert float(value["y"]) < 76 < float(note["y"])
    assert value["class"] != note["class"]
    assert _tags(render(ui.donut_chart("T", data=DATA)), "text")[0]["y"] == "76"
    cut = render(ui.donut_chart("T", data=DATA, center_description="x" * 30))
    assert _texts(_drawing(cut), "text")[-1] == "x" * 11 + "…"
    assert _texts(_drawing(cut), "text")[0] == "8"  # the total, still in the hole


def test_a_donut_without_a_center_has_no_room_for_a_description_of_it() -> None:
    with pytest.raises(MarkupError, match="center"):
        ui.donut_chart("T", data=DATA, center="", center_description="tasks")

    assert _texts(_drawing(render(ui.donut_chart("T", data=DATA, center=""))), "text") == []


def _pending() -> Mapping[str, str]:
    return {
        "bar": render(ui.bar_chart("T", data=_charts.ChartPending())),
        "horizontal": render(
            ui.bar_chart("T", data=_charts.ChartPending(), orientation="horizontal")
        ),
        "grouped": render(
            ui.grouped_bar_chart("T", labels=["a"], series=_charts.ChartPending(), stacked=True)
        ),
        "line": render(ui.line_chart("T", labels=["a", "b"], series=_charts.ChartPending())),
        "donut": render(ui.donut_chart("T", data=_charts.ChartPending())),
    }


def test_a_pending_chart_is_busy_grey_and_has_no_values_legend_or_table() -> None:
    for kind, html in _pending().items():
        assert _tags(html, "figure")[0]["aria-busy"] == "true", kind
        assert "<details" not in html and "<table" not in html and "<ul" not in html, kind
        assert _texts(html, "desc") == ["Loading"], kind
        assert _texts(html, "figcaption") == ["T"], kind
        # the figure is the loader itself: neither its title nor its placeholders are dimmed
        assert html.count("data-loader") == 1, kind
        assert "data-loader" in html.split(">", maxsplit=1)[0], kind

    assert "data-loader" not in render(ui.bar_chart("T", data=[]))
    for kind, bars in (("bar", 5), ("horizontal", 5), ("grouped", 1), ("line", 2)):
        html = _pending()[kind]
        assert (len(_rects(html)), len(_tags(html, "line"))) == (bars, 5), kind
        assert len({tag["class"] for tag in _rects(html)}) == 1, kind

    assert len(_tags(_pending()["donut"], "circle")) == 1


def test_a_pending_chart_writes_the_labels_it_was_given_with_a_bar_for_each() -> None:
    pending = _pending()
    assert _texts(pending["grouped"], "text") == ["a"]
    assert _texts(pending["line"], "text") == ["a", "b"]
    # the labels of a bar chart come with its values, or with what stands for them
    assert _texts(pending["bar"], "text") == _texts(pending["horizontal"], "text") == []

    for orientation in ("vertical", "horizontal"):
        html = render(
            ui.grouped_bar_chart(
                "T",
                labels=["a", "b", "c"],
                series=_charts.ChartPending(),
                orientation=orientation,
            )
        )
        assert _texts(html, "text") == ["a", "b", "c"]
        assert len(_rects(html)) == 3


@pytest.mark.parametrize("orientation", ["vertical", "horizontal"])
def test_a_pending_bar_chart_writes_the_labels_of_its_bars(orientation: Orientation) -> None:
    pending = _charts.ChartPending(labels=["a", "b", "c"])
    html = render(ui.bar_chart("T", data=pending, orientation=orientation))
    # the names and no number of an axis, whose scale is not known yet
    assert _texts(html, "text") == ["a", "b", "c"]
    assert len(_rects(html)) == 3
    assert _texts(html, "desc") == ["Loading"]
    assert "<table" not in html


def test_the_labels_of_a_pending_chart_are_checked_and_for_a_bar_chart_alone() -> None:
    pending = _charts.ChartPending(labels=["a"])
    for other in (
        lambda: ui.grouped_bar_chart("T", labels=["a"], series=pending),
        lambda: ui.line_chart("T", labels=["a"], series=pending),
        lambda: ui.donut_chart("T", data=pending),
    ):
        with pytest.raises(MarkupError, match="for a bar_chart"):
            other()

    with pytest.raises(MarkupError, match="chart label"):
        ui.bar_chart("T", data=_charts.ChartPending(labels=[" "]))

    with pytest.raises(MarkupError, match="at most 200"):
        ui.bar_chart("T", data=_charts.ChartPending(labels=["a"] * 201))


def test_the_bars_of_a_pending_chart_are_fixed_and_round_only_at_their_ends() -> None:
    horizontal = _rects(_pending()["horizontal"])
    assert len(horizontal) == 5
    assert {float(rect["height"]) for rect in horizontal} == {16.0}
    assert len({rect["width"] for rect in horizontal}) > 1
    assert "A4 4" in _tags(_pending()["horizontal"], "path")[0]["d"]
    assert len(_tags(_pending()["bar"], "line")) == 5  # the gridlines, without numbers


@pytest.mark.asyncio
async def test_the_text_of_a_pending_chart_is_its_own_or_the_word_of_the_chart_text() -> None:
    own = render(ui.bar_chart("T", data=_charts.ChartPending(text="Fetching")))
    assert _texts(own, "desc") == ["Fetching"]
    words = ChartText(loading="Wczytywanie")
    given = render(ui.donut_chart("T", data=_charts.ChartPending(), text=words))
    assert _texts(given, "desc") == ["Wczytywanie"]
    assert _texts(
        render(ui.line_chart("T", labels=[], series=_charts.ChartPending(text="Soon"), text=words)),
        "desc",
    ) == ["Soon"]
    with pytest.raises(ValidationError):
        _charts.ChartPending(text=" ")

    with pytest.raises(ValidationError, match="loading"):
        ChartText(loading="")


def test_a_chart_without_data_keeps_its_plot_and_says_the_empty_text_in_it() -> None:
    bare = render(ui.bar_chart("T", data=[], empty="None here"))
    assert len(_tags(bare, "line")) == 5
    assert _texts(_drawing(bare), "text") == []
    assert re.search(r'<div aria-hidden="true" class="[^"]+">None here</div>', bare)
    assert "<details" not in bare
    assert "aria-busy" not in bare
    assert _texts(bare, "desc") == ["None here"]

    named = render(ui.grouped_bar_chart("T", labels=["a", "b"], series=[], empty="None here"))
    assert _texts(_drawing(named), "text") == ["a", "b"]
    assert "None here" in named

    line = render(ui.line_chart("T", labels=["a", "b", "c"], series=[], empty="None here"))
    assert _texts(_drawing(line), "text") == ["a", "b", "c"]

    rows = render(
        ui.grouped_bar_chart(
            "T", labels=["a", "b"], series=[], orientation="horizontal", empty="None here"
        )
    )
    assert _texts(_drawing(rows), "text") == ["a", "b"]
    assert len(_tags(rows, "line")) == 5
    assert re.search(r'<div aria-hidden="true" class="([^"]+)">None here', rows)
    assert (
        re.search(r'<div aria-hidden="true" class="([^"]+)">None here', bare)[1]
        != (  # pyright: ignore[reportOptionalSubscript]
            re.search(r'<div aria-hidden="true" class="([^"]+)">None here', rows)[1]  # pyright: ignore[reportOptionalSubscript]
        )
    )


def test_an_empty_donut_is_a_grey_ring_with_the_text_in_its_hole() -> None:
    html = render(ui.donut_chart("T", data=[], empty="None here"))
    assert len(_tags(html, "circle")) == 1
    assert re.search(r'<div aria-hidden="true" class="[^"]+">None here</div>', html)
    assert "<details" not in html and "<ul" not in html


def test_the_data_table_summary_has_a_chevron_which_turns_when_it_opens() -> None:
    sheet = _sheet()
    details = _charts._DETAILS.name  # pyright: ignore[reportPrivateUsage]
    assert re.search(rf"\.{details} > summary::before\{{[^}}]*{re.escape(CHEVRON_END)}", sheet)
    opened = rf"\.{details}\[open\] > summary::before\{{[^}}]*{re.escape(CHEVRON_DOWN)}"
    assert re.search(opened, sheet)


def test_a_line_is_named_at_its_end_when_the_ends_are_far_apart() -> None:
    far = render(
        ui.line_chart(
            "T",
            labels=["a", "b"],
            series=[Series(name="top", values=[1, 10]), Series(name="bottom", values=[1, 2])],
        )
    )
    drawing = _drawing(far)
    names = [tag for tag in _tags(drawing, "text") if tag.get("dominant-baseline") == "central"]
    ticks = [tag for tag in names if tag.get("text-anchor") == "end"]
    ends = [tag for tag in names if tag.get("text-anchor") != "end"]
    assert ticks
    assert [text for text in _texts(drawing, "text") if text in ("top", "bottom")] == [
        "top",
        "bottom",
    ]
    assert len(ends) == 2
    # the name stands past the plot, which leaves room for it
    last = max(float(tag["cx"]) for tag in _tags(drawing, "circle"))
    assert all(float(tag["x"]) > last for tag in ends)
    assert max(float(edge) for edge in re.findall(r'x2="([^"]*)"', drawing)) < 504 - 9.9 * 6
    assert _legend(far).count("<span>top</span>") == 1  # the legend names them too


def test_a_line_is_not_named_where_the_ends_touch_and_the_legend_stays() -> None:
    near = render(
        ui.line_chart(
            "T",
            labels=["a", "b"],
            series=[Series(name="top", values=[1, 10]), Series(name="bottom", values=[1, 9.9])],
        )
    )
    assert "top" not in _texts(_drawing(near), "text")
    assert _legend(near).count("<span>top</span>") == 1
    assert max(float(edge) for edge in re.findall(r'x2="([^"]*)"', _drawing(near))) == 504


def test_the_names_at_the_ends_are_cut_to_the_margin() -> None:
    long = "x" * 80
    html = render(
        ui.line_chart(
            "T",
            labels=["a", "b"],
            series=[Series(name=long, values=[1, 10]), Series(name="y", values=[1, 2])],
        )
    )
    shown = [text for text in _texts(_drawing(html), "text") if text.startswith("x")]
    assert len(shown) == 1
    assert shown[0].endswith("…")
    assert 5 < len(shown[0]) < 20
    assert long in _legend(html)  # the legend holds it whole


# -- the values shown on hover and by the keys


def _wrapper(markup: str, /) -> Mapping[str, str]:
    """The attributes of the element which holds the drawing."""
    (attributes,) = re.findall(r"<div ([^>]*)><svg", markup)
    return dict(re.findall(r'([A-Za-z0-9-]+)="([^"]*)"', attributes))


def _tip(markup: str, /) -> str:
    return markup.split("data-chart-tip")[1].split("</div>", maxsplit=1)[0]


def _tip_lines(markup: str, /) -> Sequence[tuple[bool, str]]:
    """Each line of the values of the tip: whether it has a swatch, and its name - none for the
    value which stands beside the head."""
    return [
        ("<svg" in line, re.findall(r"<span(?: data-chart-head=\"\")?>([^<]*)</span>", line)[0])
        for line in _tip(markup).split("</b>")[:-1]
    ]


def _charts_of_every_kind() -> Mapping[str, str]:
    return {
        "bar": _sales(),
        "grouped": render(
            ui.grouped_bar_chart("T", labels=["a", "b"], series=_series(2, 2), stacked=True)
        ),
        "line": render(ui.line_chart("T", labels=["a", "b"], series=_series(2, 2))),
        "donut": render(
            ui.donut_chart("T", data=[Datum(label="A", value=1), Datum(label="B", value=2)])
        ),
    }


def test_the_drawing_is_a_named_group_with_the_words_of_the_keys_for_the_script() -> None:
    for kind, html in _charts_of_every_kind().items():
        wrapper = _wrapper(html)
        assert wrapper["role"] == "group"
        assert wrapper["aria-label"] == ("Sales" if kind == "bar" else "T")
        assert wrapper["data-chart"] == ("lines" if kind == "line" else "marks")
        # without the script no key moves anything: the wrapper takes no focus and promises no
        # keys - the script makes it a stop of the focus, described by the one hidden element
        # among its children
        assert "tabindex" not in wrapper, kind
        assert "aria-describedby" not in wrapper, kind
        hint = re.search(r'<span id="pv-chart-[0-9a-f]{12}-keys" hidden>([^<]*)</span>', html)
        assert hint
        assert hint.group(1) == "Arrow keys move between the values."
        assert html.split("data-chart=")[1].count(" hidden>") == 1
        # the polite live region the script says the values in, which only assistive technology
        # reads
        assert html.count('role="status" data-chart-status=""') == 1
        # the tip is a manual popover of the script, hidden from assistive technology, which hears
        # the live region
        tip = re.search(r"<div ([^>]*data-chart-tip[^>]*)>", html)
        assert tip
        assert 'popover="manual"' in tip.group(1) and 'aria-hidden="true"' in tip.group(1)
        assert re.search(r'id="pv-chart-[0-9a-f]{12}-tip"', tip.group(1))


def test_the_words_of_the_keys_are_the_chart_text() -> None:
    html = render(
        ui.bar_chart("T", data=[Datum(label="a", value=1)], text=ChartText(key_hint="Strzałki."))
    )
    assert "<span id=" in html and " hidden>Strzałki.</span>" in html


def test_the_ids_of_the_tip_and_the_hint_follow_the_id_of_the_chart() -> None:
    html = render(ui.bar_chart("T", data=[Datum(label="a", value=1)], id="sales"))
    assert '<span id="sales-keys" hidden>' in html
    assert 'id="sales-tip"' in html


def test_a_chart_without_values_has_nothing_to_show_and_takes_no_focus() -> None:
    blank = (
        *_pending().values(),
        render(ui.bar_chart("T", data=[])),
        render(ui.line_chart("T", labels=[], series=[])),
        render(ui.donut_chart("T", data=[])),
    )
    for html in blank:
        assert "tabindex" not in html.split("<details")[0]
        assert "data-chart" not in html


def test_every_bar_group_is_a_mark_of_its_row_without_a_title() -> None:
    html = render(ui.grouped_bar_chart("T", labels=["a", "b", "c"], series=_series(2)))
    assert re.findall(r'<g data-chart-mark="(\d+)"', html) == ["0", "1", "2"]
    assert _texts(html, "title") == ["T"]
    # one mark for each row of the table, in its order
    assert [row[0] for row in _cells(html)] == ["a", "b", "c"]


def test_a_slice_is_a_mark_of_its_row_and_a_part_too_small_to_draw_is_none() -> None:
    html = render(
        ui.donut_chart(
            "T",
            data=[
                Datum(label="A", value=1),
                Datum(label="B", value=0),
                Datum(label="C", value=3),
            ],
        )
    )
    assert re.findall(r'<path [^>]*data-chart-mark="(\d+)"', html) == ["0", "2"]
    assert _texts(html, "title") == ["T"]
    # the drawing is in a wrapper of its own, apart from the legend
    assert html.index("data-chart=") < html.index("<svg") < html.index("<ul")
    assert "</div><ul" in html


def test_the_tip_has_a_line_for_each_column_of_the_table() -> None:
    charts = _charts_of_every_kind()
    for html in charts.values():
        # a head, filled from the first cell of the row, and a value for each other cell
        assert _tip(html).count('data-chart-head=""') == 1
        assert _tip(html).count('data-chart-value=""') == len(_heads(html)) - 1

    # a series has the swatch of its colour, a value of no series - the total, the share - none; the
    # one value of a bar or a slice stands beside the head
    assert _tip_lines(charts["bar"]) == [(False, "")]
    assert _tip_lines(charts["grouped"]) == [(True, "s0"), (True, "s1"), (False, "Total")]
    assert _tip_lines(charts["line"]) == [(True, "s0"), (True, "s1")]
    assert _tip_lines(charts["donut"]) == [(False, ""), (False, "Share")]


def _shares(*values: float, show_share: bool = True) -> Sequence[str]:
    data = [Datum(label=f"c{n}", value=value) for n, value in enumerate(values)]
    html = render(ui.bar_chart("T", data=data, show_share=show_share))
    shares = re.findall(r'data-chart-share="([^"]*)"', html)
    # the tip has the line of the share where the bars hold one
    assert _tip_lines(html) == [(False, ""), *([(False, "Share")] if shares else [])]
    return shares


def test_a_bar_chart_shows_the_share_of_the_total_only_when_asked_for() -> None:
    assert _shares(1, 0, 3) == ["25%", "0%", "75%"]
    assert _shares(1, 0, 3, show_share=False) == []
    assert _shares(1, -1, 3, show_share=False) == []
    assert _shares(0, 0) == []  # no total to be a part of


def test_shares_of_negative_values_are_refused_as_a_donut_refuses_them() -> None:
    with pytest.raises(MarkupError, match="not negative"):
        _shares(1, -1, 3)


def test_a_bar_chart_without_values_takes_show_share() -> None:
    for data in ([], _charts.ChartPending()):
        assert "data-chart" not in render(ui.bar_chart("T", data=data, show_share=True))


@pytest.mark.parametrize(("orientation", "kind"), [("vertical", "marks"), ("horizontal", "rows")])
def test_the_script_is_told_which_way_the_bars_grow(orientation: str, kind: str) -> None:
    html = render(ui.bar_chart("T", data=DATA, orientation=orientation))
    assert _wrapper(html)["data-chart"] == kind


def test_the_tip_has_the_look_of_a_tooltip_in_the_metrics_of_the_chart_tip() -> None:
    sheet = _sheet()
    tip = re.search(r'data-chart-tip="" class="([^"]+)"', _sales())
    assert tip
    tooltip, own = tip.group(1).split()
    assert tooltip == _charts.TOOLTIP_TIP.name
    assert "background:var(--pv-text)" in _rule_of_class(tooltip, sheet)
    # padding 6 8 and a radius of 6, in a rule which outweighs the one class of the tooltip
    metrics = re.search(rf"\.{own}\[data-chart-tip\]\{{([^}}]*)\}}", sheet)
    assert metrics
    assert "padding:0.375rem 0.5rem" in metrics.group(1)
    assert "border-radius:var(--pv-radius)" in metrics.group(1)
    assert TOKENS["--pv-radius"][0] == "6px"
    # the swatch of a series is 8px, of corners 2px round
    grouped = render(ui.grouped_bar_chart("T", labels=["a"], series=_series(2, 1)))
    swatches = _tags(_tip(grouped), "rect")
    assert [(tag["width"], tag["height"], tag["rx"]) for tag in swatches] == [("8", "8", "2")] * 2
    (svg_tag, *_) = _tags(_tip(grouped), "svg")
    assert svg_tag["viewBox"] == "0 0 8 8"
    swatch = _rule_of_class(svg_tag["class"], sheet)
    assert "width:0.5rem" in swatch and "height:0.5rem" in swatch


def test_a_long_name_wraps_within_the_tip_and_its_value_keeps_its_line() -> None:
    name = "Revenue from subscriptions renewed yearly"
    assert len(name) >= 40
    html = render(
        ui.grouped_bar_chart(
            "T", labels=["a"], series=[Series(name=name, values=[1]), Series(name="b", values=[2])]
        )
    )
    assert name in _tip(html)
    sheet = _sheet()
    row = _charts._TIP_ROW.name  # pyright: ignore[reportPrivateUsage]
    assert "white-space" not in _rule_of_class(row, sheet)
    assert re.search(rf"\.{row} > span\{{min-width:0;overflow-wrap:anywhere\}}", sheet)
    value = re.search(rf"\.{row} > b\{{([^}}]*)\}}", sheet)
    assert value
    assert "white-space:nowrap" in value.group(1) and "flex:none" in value.group(1)


def test_a_category_whose_bars_are_all_zero_has_an_unseen_band_to_be_shown_by() -> None:
    band = _charts._EMPTY_BAND.name  # pyright: ignore[reportPrivateUsage]
    vertical = _sales()
    horizontal = render(
        ui.grouped_bar_chart(
            "T",
            labels=["a", "b"],
            series=[Series(name="s", values=[1, 0]), Series(name="t", values=[2, 0])],
            orientation="horizontal",
            stacked=True,
        )
    )
    for html, empty in ((vertical, "2"), (horizontal, "1")):
        groups = dict(re.findall(r'<g data-chart-mark="(\d+)"[^>]*>(.*?)</g>', html))
        # only the empty category has it - a rect of the band, which the tip is placed above
        assert [mark for mark, inside in groups.items() if band in inside] == [empty]
        assert re.search(rf'<rect [^>]*class="{band}"', groups[empty])
    # found by the pointer though nothing is drawn, whatever fades the shapes of the other marks
    assert re.search(rf"\.{band}\{{fill:none;pointer-events:all\}}", _sheet())


def _rule_of_class(name: str, sheet: str, /) -> str:
    match = re.search(rf"\.{name}\{{([^}}]*)\}}", sheet)
    assert match
    return match.group(1)


def test_the_other_marks_fade_while_one_is_shown_and_the_wrapper_shows_its_focus() -> None:
    sheet = _sheet()
    for html in _charts_of_every_kind().values():
        name = _wrapper(html)["class"]
        # a slice, which is its mark, and the bars within a mark - but not the values beside them
        shown = rf"\.{name}:has\(\[data-chart-mark\]\[data-chart-active\]\) "
        other = r"\[data-chart-mark\]:not\(\[data-chart-active\]\)"
        assert re.search(rf"{shown}path{other}\{{opacity:0?\.35\}}", sheet)
        assert re.search(rf"{shown}{other} > :is\(path, ?rect\)\{{opacity:0?\.35\}}", sheet)
        assert not re.search(rf"{shown}{other}\{{", sheet)
        assert re.search(rf"\.{name}:focus-visible\{{outline:2px solid var\(--pv-focus\)", sheet)
        # the fading follows the motion tokens, which are 0s where less motion is asked for
        for shape in (
            r"path\[data-chart-mark\]",
            r"\[data-chart-mark\] > :is\(path, ?rect\)",
        ):
            assert re.search(rf"\.{name} {shape}\{{transition:opacity var\(--pv-", sheet)
