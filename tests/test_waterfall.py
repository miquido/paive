import re
import time
from collections.abc import Sequence
from copy import replace

import pytest
from haiway import ValidationError, ctx

from paive import Action
from paive.components import STYLES, Target, WaterfallSpan, ui
from paive.formatting import Formats
from paive.markup import MarkupError, htmx, render
from paive.texts import Texts

HOSTILE = '"><script>alert(1)</script>'


def _span(
    label: str = "span", start: float = 0, duration: float = 1, **more: object
) -> WaterfallSpan:
    return WaterfallSpan(label=label, start=start, duration=duration, **more)  # pyright: ignore[reportArgumentType]


def _labels(html: str) -> Sequence[str]:
    pattern = r'<span class="pv-[0-9a-f]+(?: pv-[0-9a-f]+)*">([^<]+)</span></span><svg'
    return re.findall(pattern, html)


def _levels(html: str) -> Sequence[int]:
    return [int(level) for level in re.findall(r'<li aria-level="(\d+)"', html)]


def _rects(html: str) -> Sequence[tuple[str, str]]:
    return re.findall(r'<rect x="([^"]+)" y="0" width="([^"]+)" height="100%"', html)


def test_a_waterfall_is_a_named_list_of_rows() -> None:
    html = render(ui.waterfall(_span("a"), _span("b", 1), label="Trace", id="trace"))
    assert html.startswith('<div id="trace">')
    assert '<ol role="list" aria-label="Trace"' in html
    assert html.count("<li ") == 2
    assert _labels(html) == ["a", "b"]
    assert "<details" not in html


def test_the_tree_is_the_nesting_and_the_depth_comes_from_it() -> None:
    tree = _span(
        "root",
        0,
        10,
        children=[
            _span("late", 5, 1, children=[_span("deep", 5, 1)]),
            _span("early", 1, 1),
        ],
    )
    html = render(ui.waterfall(tree, _span("next", 20), label="T"))
    assert _labels(html) == ["root", "early", "late", "deep", "next"]
    assert _levels(html) == [1, 2, 2, 3, 1]


def test_siblings_are_sorted_by_start_and_equal_starts_keep_their_order() -> None:
    html = render(
        ui.waterfall(_span("c", 2), _span("a", 1), _span("b1", 1), _span("b2", 1), label="T")
    )
    assert _labels(html) == ["a", "b1", "b2", "c"]


def test_the_range_is_from_the_first_start_to_the_last_end_and_percents_are_exact() -> None:
    html = render(ui.waterfall(_span("a", 100, 10), _span("b", 105, 5, tone="error"), label="T"))
    # the range is 10 to 15 seconds from 100
    assert _rects(html) == [("0%", "2"), ("0%", "100%"), ("50%", "2"), ("50%", "50%")]
    assert '<svg aria-hidden="true" focusable="false"' in html
    assert "viewBox" not in html
    assert 'fill="currentColor"' in html


def test_a_percent_is_not_rounded_to_a_coarse_step() -> None:
    html = render(ui.waterfall(_span("a", 0, 3), _span("b", 1, 1), label="T"))
    assert ("33.333%", "33.333%") in _rects(html)


def test_the_range_counts_the_spans_which_are_cut() -> None:
    html = render(
        ui.waterfall(_span("a", 0, 1), _span("b", 1, 1), _span("z", 3, 1), label="T", max_spans=2)
    )
    assert _labels(html) == ["a", "b"]
    # the axis reaches 4 seconds, the one which is cut ends there
    assert ("0%", "25%") in _rects(html)
    assert ("25%", "25%") in _rects(html)
    assert "4.00 s" in html


def test_the_cap_cuts_rows_in_order_and_the_note_says_how_many() -> None:
    spans = [_span(f"s{index}", index) for index in range(5)]
    html = render(ui.waterfall(*spans, label="T", max_spans=3))
    assert _labels(html) == ["s0", "s1", "s2"]
    assert "Showing the first 3 of 5 spans." in html


def test_the_cap_counts_nested_spans_in_the_order_of_the_rows() -> None:
    tree = _span("p", 0, 5, children=[_span("c1", 1), _span("c2", 2)])
    html = render(ui.waterfall(tree, _span("q", 6), label="T", max_spans=2))
    assert _labels(html) == ["p", "c1"]
    assert "Showing the first 2 of 4 spans." in html


def test_no_note_when_nothing_is_cut() -> None:
    html = render(ui.waterfall(_span("a"), _span("b"), label="T", max_spans=2))
    assert "Showing" not in html
    assert "Showing" not in render(ui.waterfall(_span("a"), label="T", max_spans=None))


def test_without_a_cap_every_row_is_written() -> None:
    spans = [_span(f"s{index}", index) for index in range(600)]
    assert len(_labels(render(ui.waterfall(*spans, label="T", max_spans=None)))) == 600
    assert len(_labels(render(ui.waterfall(*spans, label="T")))) == 500


def test_a_zero_range_draws_the_tick_only() -> None:
    html = render(ui.waterfall(_span("a", 3, 0), _span("b", 3, 0), label="T"))
    assert _rects(html) == [("0%", "2"), ("0%", "2")]
    assert html.count("0.0 ms") >= 2
    # one mark on the scale, not five
    assert html.count("<span>0.0 ms</span>") == 1


def test_an_instant_in_a_range_is_a_tick_and_the_end_is_kept_within_the_track() -> None:
    html = render(ui.waterfall(_span("a", 0, 10), _span("b", 10, 0), label="T"))
    assert ("100%", "2") in _rects(html)
    assert len(_rects(html)) == 3


def test_a_waterfall_without_spans_is_an_empty_list() -> None:
    html = render(ui.waterfall(label="T"))
    assert '<ol role="list" aria-label="T"' in html
    assert "<li" not in html
    assert "aria-hidden" not in html


def test_the_scale_has_five_marks_and_hides_the_middle_ones_on_narrow_screens() -> None:
    html = render(ui.waterfall(_span("a", 0, 4), label="T"))
    scale = html.split("<ol")[0]
    assert re.findall(r"<span[^>]*>([^<]+)</span>", scale) == [
        "0.0 ms",
        "1.00 s",
        "2.00 s",
        "3.00 s",
        "4.00 s",
    ]
    assert scale.startswith('<div><div aria-hidden="true"')
    sheet = STYLES.stylesheet()
    assert "@media (max-width: 600px)" in sheet
    assert "minmax(0, 1fr) minmax(0, 1fr) 4rem" in sheet
    assert scale.count("<span class=") == 3


def test_a_row_with_a_node_is_a_details_with_the_row_as_its_summary() -> None:
    html = render(ui.waterfall(_span("a", detail=htmx.p("Body")), _span("b"), label="T"))
    assert html.count("<details") == 1
    assert re.search(r"<details[^>]*><summary[^>]*><span[^>]*><span[^>]*>a</span>", html)
    assert "</summary><div" in html
    assert "<p>Body</p>" in html
    assert "<button" not in html


def test_the_description_follows_the_label() -> None:
    html = render(ui.waterfall(_span("a", description="db"), label="T"))
    assert ">a</span><span" in html
    assert ">db</span>" in html


def test_the_tone_is_a_class_which_sets_the_colour() -> None:
    plain = render(ui.waterfall(_span("a"), label="T"))
    failed = render(ui.waterfall(_span("a", tone="error"), label="T"))
    assert plain != failed
    sheet = STYLES.stylesheet()
    assert "color:var(--pv-bad)" in sheet
    assert "color:var(--pv-accent)" in sheet
    assert "style=" not in failed


def test_a_row_says_its_start_and_duration_for_assistive_technology() -> None:
    html = render(ui.waterfall(_span("a", 10, 1), _span("b", 11.5, 0.25), label="T"))
    assert "starts at +1.50 s, lasts 250 ms" in html
    assert 'aria-hidden="true">250 ms</span>' in html


def test_the_depth_indent_stops_at_twelve_levels_but_the_level_stays_true() -> None:
    node = _span("leaf", 0)
    for index in range(20):
        node = _span(f"n{index}", 0, children=[node])

    html = render(ui.waterfall(node, label="T"))
    assert _levels(html) == list(range(1, 22))
    classes = re.findall(r'<span class="(pv-[0-9a-f]+) (pv-[0-9a-f]+)"><span', html)
    assert len({second for _, second in classes}) == 12


def test_a_tree_of_thousands_of_levels_is_written_without_recursion() -> None:
    node = _span("leaf", 0)
    for index in range(3000):
        node = _span(f"n{index}", index, 1, children=[node])

    html = render(ui.waterfall(node, label="T", max_spans=None))
    assert len(_levels(html)) == 3001
    assert _levels(html)[-1] == 3001
    capped = render(ui.waterfall(node, label="T"))
    assert len(_levels(capped)) == 500
    assert "Showing the first 500 of 3001 spans." in capped


def test_the_format_writes_the_durations_and_the_scale() -> None:
    html = render(ui.waterfall(_span("a", 0, 2), label="T", format=lambda seconds: f"<{seconds}>"))
    assert "&lt;2.0&gt;" in html
    assert "&lt;0.5&gt;" in html


@pytest.mark.asyncio
async def test_the_default_format_follows_the_formats_of_the_context() -> None:
    async with ctx.scope("t", Formats(decimal_mark=",")):
        html = render(ui.waterfall(_span("a", 0, 1.5), label="T"))

    assert "1,50 s" in html


def test_the_texts_are_given_or_come_from_texts() -> None:
    html = render(
        ui.waterfall(
            _span("a"),
            _span("b", 1),
            label="T",
            max_spans=1,
            span_text="od {start} przez {duration}",
            more="{shown}/{total}",
        )
    )
    assert "od 0.0 ms przez 1.00 s" in html
    assert "<p" in html and ">1/2</p>" in html


@pytest.mark.asyncio
async def test_the_texts_of_the_context_are_the_default() -> None:
    texts = Texts(waterfall_span_text="{start} - {duration}", waterfall_more="{total} razem")
    async with ctx.scope("t", texts):
        html = render(ui.waterfall(_span("a"), _span("b", 1), label="T", max_spans=1))

    assert "0.0 ms - 1.00 s" in html
    assert "2 razem" in html


def test_the_texts_refuse_other_placeholders() -> None:
    for call in (
        lambda: ui.waterfall(_span(), label="T", span_text="{count}"),
        lambda: ui.waterfall(_span(), label="T", span_text="{start!r}"),
        lambda: ui.waterfall(_span(), label="T", more="{start}"),
        lambda: ui.waterfall(_span(), label="T", more="{shown:>3}"),
    ):
        with pytest.raises(MarkupError):
            call()

    for field, template in (
        ("waterfall_span_text", "{count}"),
        ("waterfall_span_text", " "),
        ("waterfall_more", "{count}"),
        ("waterfall_more", "{total!r}"),
    ):
        with pytest.raises(ValidationError, match=field):
            Texts(**{field: template})


@pytest.mark.parametrize("label", ["", " ", "\n"])
def test_a_blank_label_is_refused(label: str) -> None:
    with pytest.raises(MarkupError, match="name"):
        ui.waterfall(_span(), label=label)

    with pytest.raises(ValidationError, match="label"):
        _span(label)


@pytest.mark.parametrize("duration", [-0.1, float("nan"), float("inf"), float("-inf")])
def test_a_negative_or_not_finite_duration_is_refused(duration: float) -> None:
    with pytest.raises(ValidationError, match="duration"):
        _span(duration=duration)


@pytest.mark.parametrize("start", [float("nan"), float("inf"), float("-inf")])
def test_a_start_which_is_not_finite_is_refused(start: float) -> None:
    with pytest.raises(ValidationError, match="start"):
        _span(start=start)


@pytest.mark.parametrize("limit", [0, -1, True, 1.5])
def test_a_cap_below_one_or_not_an_integer_is_refused(limit: object) -> None:
    with pytest.raises(MarkupError, match="at least 1"):
        ui.waterfall(_span(), label="T", max_spans=limit)  # pyright: ignore[reportArgumentType]


def test_a_range_beyond_a_float_is_refused() -> None:
    with pytest.raises(MarkupError, match="float"):
        ui.waterfall(_span(start=-1e308), _span(start=1e308), label="T")


def test_an_unknown_tone_and_a_bad_id_are_refused() -> None:
    with pytest.raises(ValidationError, match="tone"):
        _span(tone="loud")

    with pytest.raises(MarkupError):
        ui.waterfall(_span(), label="T", id="not valid")

    assert 'id="w"' in render(ui.waterfall(_span(), label="T", id=Target(id="w")))


def test_hostile_text_is_escaped() -> None:
    html = render(
        ui.waterfall(_span(HOSTILE, description=HOSTILE, detail=htmx.p(HOSTILE)), label=HOSTILE)
    )
    assert "<script>" not in html
    assert "&lt;script&gt;" in html


def test_the_styles_are_in_the_stylesheet_and_use_tokens() -> None:
    sheet = STYLES.stylesheet()
    assert "tabular-nums" in sheet
    assert "direction:ltr" in sheet
    assert "var(--pv-surface-2)" in sheet
    assert "transition" not in render(ui.waterfall(_span(), label="T"))


def test_a_row_with_an_action_is_one_button_which_sends_it() -> None:
    action = Action(endpoint="/spans/a", method="get", busy=Target(id="panel"))
    html = render(ui.waterfall(_span("a", detail=action), _span("b"), label="T"))
    assert html.count("<button") == 1
    assert re.search(r'<button type="button"[^>]*hx-get="/spans/a"', html)
    assert 'hx-sync="this:drop"' in html
    assert "<details" not in html
    # the name, the track and the duration are the content of the button
    assert re.search(r"<button[^>]*><span[^>]*><span[^>]*>a</span></span><svg", html)
    assert "</span></button>" in html


def test_an_action_keeps_its_confirm_and_method() -> None:
    action = Action(endpoint="/spans/a", method="post", confirm="Sure?")
    html = render(ui.waterfall(_span("a", detail=action), label="T"))
    assert 'hx-post="/spans/a"' in html
    assert "Sure?" in html


def test_the_selected_span_is_current_and_highlighted() -> None:
    action = Action(endpoint="/spans/a", method="get")
    html = render(
        ui.waterfall(
            _span("a", detail=action, selected=True),
            _span("b", detail=htmx.p("x"), selected=True),
            _span("c", selected=True),
            _span("d"),
            label="T",
        )
    )
    assert html.count('<li aria-level="1" aria-current="true"') == 3
    assert html.count('<li aria-level="1" class') == 1
    # the button says it as well, where it is the thing focused
    assert re.search(r'<button type="button" aria-current="true"', html)
    assert "var(--pv-accent-soft)" in STYLES.stylesheet()


def test_marks_are_ticks_on_the_bar_placed_in_percent() -> None:
    html = render(ui.waterfall(_span("a", 10, 4, marks=[10, 11, 14]), _span("b", 14, 0), label="T"))
    assert ("0%", "1") in _rects(html)
    assert ("25%", "1") in _rects(html)
    # the last mark is the end of the range, kept within the track
    assert ("100%", "1") in _rects(html)
    assert render(ui.waterfall(_span("a", marks=[]), label="T")).count("<rect") == 2


@pytest.mark.parametrize("mark", [-0.1, 1.1, float("nan"), float("inf")])
def test_a_mark_outside_the_span_or_not_finite_is_refused(mark: float) -> None:
    with pytest.raises(ValueError, match="mark"):
        _span("a", 0, 1, marks=[mark])


def test_the_marks_are_checked_again_when_a_span_is_replaced() -> None:
    span = _span("a", 0, 1, marks=[0.5])
    with pytest.raises(ValueError, match="mark"):
        replace(span, duration=0.1)


def test_a_span_takes_a_node_or_an_action_as_its_detail() -> None:
    assert _span(detail=None).detail is None
    assert _span(detail="text").detail == "text"
    action = Action(endpoint="/x", method="get")
    assert _span(detail=action).detail == action


def test_five_thousand_spans_are_written_fast() -> None:
    spans = [_span(f"s{index}", index * 0.001, 0.01, tone="error") for index in range(5000)]
    began = time.perf_counter()
    html = render(ui.waterfall(*spans, label="T", max_spans=None))
    elapsed = time.perf_counter() - began
    assert html.count("<li ") == 5000
    assert elapsed < 5


def test_a_mark_at_the_end_computed_with_float_error_is_within_the_span() -> None:
    assert tuple(_span("a", 0.7, 0.1, marks=[0.8]).marks) == (0.8,)
    assert _span("a", 1e6, 0.1, marks=[1e6 + 0.1]).duration == 0.1
    with pytest.raises(ValueError, match="mark"):
        _span("a", 0.7, 0.1, marks=[0.81])


def test_replacing_and_updating_keep_the_types_and_check_the_marks() -> None:
    action = Action(endpoint="/x", method="get")
    span = _span("a", 0, 1, detail=action, marks=[0.5], children=[_span("b")])
    for changed in (replace(span, selected=True), span.updating(selected=True)):
        assert changed.selected
        assert changed.detail == action
        assert isinstance(changed.children[0], WaterfallSpan)
        assert tuple(changed.marks) == (0.5,)

    with pytest.raises(ValueError, match="mark"):
        replace(span, duration=0.1)
    with pytest.raises(ValueError, match="mark"):
        span.updating(start=2)
