import re
import time
from collections.abc import MutableSequence, Sequence
from copy import replace

import pytest
from haiway import ValidationError, ctx

from paive import STREAM_END, Action, Node, update, view
from paive._hooks import KEEP_OPEN
from paive.components import STYLES, Target, WaterfallMark, WaterfallRunning, WaterfallSpan, ui
from paive.components._base import MARK_ACCENT, NARROW, PANEL_FILL, PANEL_GROUND
from paive.components._waterfall import (
    _CONTENT,  # pyright: ignore[reportPrivateUsage]
    _DESCRIPTION_ICON,  # pyright: ignore[reportPrivateUsage]
    _INDENTS,  # pyright: ignore[reportPrivateUsage]
    _MARK_FIRST,  # pyright: ignore[reportPrivateUsage]
    _MARK_INNER,  # pyright: ignore[reportPrivateUsage]
    _MARK_LAST,  # pyright: ignore[reportPrivateUsage]
    _MOVED_TEXT,  # pyright: ignore[reportPrivateUsage]
    _MOVING,  # pyright: ignore[reportPrivateUsage]
    _OPEN_BODY,  # pyright: ignore[reportPrivateUsage]
    _OPEN_END,  # pyright: ignore[reportPrivateUsage]
    _SPEAKING,  # pyright: ignore[reportPrivateUsage]
    _SPOKEN_TEXT,  # pyright: ignore[reportPrivateUsage]
)
from paive.formatting import Formats
from paive.markup import MarkupError, htmx, render
from paive.pages import ON_READY
from paive.texts import Texts

HOSTILE = '"><script>alert(1)</script>'


def _span(
    label: str = "span", start: float = 0, duration: float = 1, **more: object
) -> WaterfallSpan:
    return WaterfallSpan(label=label, start=start, duration=duration, **more)  # pyright: ignore[reportArgumentType]


def _marks(*moments: float) -> Sequence[WaterfallMark]:
    return [WaterfallMark(label=f"event {at}", at=at) for at in moments]


def _labels(html: str) -> Sequence[str]:
    pattern = (
        r'<span title="[^"]*" class="pv-[0-9a-f]+(?: pv-[0-9a-f]+)*">([^<]+)</span></span><svg'
    )
    return re.findall(pattern, html)


def _levels(html: str) -> Sequence[int]:
    return [int(level) for level in re.findall(r'<li aria-level="(\d+)"', html)]


def _rects(html: str) -> Sequence[tuple[str, str]]:
    return re.findall(r'<rect x="([^"]+)" y="31.25%" width="([^"]+)" height="37.5%"', html)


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
    html = render(ui.waterfall(_span("a", 100, 10), _span("b", 105, 5, tone="success"), label="T"))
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
    # one mark on the scale, not five
    assert re.findall(r"<span[^>]*>([^<]+)</span>", html.split("<ol")[0]) == ["0"]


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
        "0",
        "1.00 s",
        "2.00 s",
        "3.00 s",
        "4.00 s",
    ]
    assert scale.startswith('<div><div aria-hidden="true"')
    sheet = STYLES.stylesheet()
    assert "@media (max-width: 639.98px)" in sheet
    assert "minmax(3rem, 10rem) minmax(6rem, 1fr) minmax(3rem, 4.5rem)" in sheet
    # each mark stands at its gridline without a width of its own: the first text runs over from its
    # start, the last from its end, and the three between, which are hidden, are centred
    marks = re.findall(r'<span class="([^"]+)">', scale)
    assert marks == [_MARK_FIRST.name, *([_MARK_INNER.name] * 3), _MARK_LAST.name]
    for style, place in (
        (_MARK_FIRST, "flex-start"),
        (_MARK_INNER, "center"),
        (_MARK_LAST, "flex-end"),
    ):
        css = style.css.replace(": ", ":")
        assert f"justify-content:{place}" in css
        assert ("display:none" in css) == (style is _MARK_INNER)


def test_the_icon_of_a_description_stands_on_the_line_of_the_name() -> None:
    # an icon has no baseline of its own but its bottom: an empty line of text beside it gives one
    css = _DESCRIPTION_ICON.css.replace(": ", ":")
    assert '::before{content:"\N{ZERO WIDTH SPACE}"}' in css
    assert "align-items:center" in css


def test_the_details_of_a_row_are_on_the_ground_of_code() -> None:
    css = _CONTENT.css.replace(": ", ":")
    assert f"background:{PANEL_FILL}" in css
    # code in them is a step darker than they are in the dark scheme, where it would have no edge
    assert f"{PANEL_GROUND}:light-dark(var(--pv-bg), var(--pv-surface))" in css


def test_the_columns_keep_the_track_a_floor_at_any_width() -> None:
    sheet = STYLES.stylesheet()
    assert "minmax(5rem, 18.75rem) minmax(8rem, 1fr) minmax(3.5rem, 9rem)" in sheet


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
    # the info bar reads on both schemes: the foreground accent, not the fill accent
    assert "color:var(--pv-accent-fg)" in sheet
    assert "color:var(--pv-accent);" not in sheet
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
    assert "od 0 przez 1.00 s" in html
    assert "<p" in html and ">1/2</p>" in html


@pytest.mark.asyncio
async def test_the_texts_of_the_context_are_the_default() -> None:
    texts = Texts(waterfall_span_text="{start} - {duration}", waterfall_more="{total} razem")
    async with ctx.scope("t", texts):
        html = render(ui.waterfall(_span("a"), _span("b", 1), label="T", max_spans=1))

    assert "0 - 1.00 s" in html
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
    # the gridlines at a quarter, a half and three quarters, the marks in the colour of the surface
    assert "background-position:25% 0, 50% 0, 75% 0" in sheet
    assert "linear-gradient(var(--pv-border), var(--pv-border))" in sheet
    assert "color:var(--pv-surface)" in sheet
    assert "transition" not in render(ui.waterfall(_span(), label="T"))


def test_a_row_with_an_action_is_one_button_which_sends_it() -> None:
    action = Action(endpoint="/spans/a", method="get", busy=Target(id="panel"))
    html = render(ui.waterfall(_span("a", detail=action), _span("b"), label="T"))
    assert html.count("<button") == 1
    assert re.search(r'<button type="button"[^>]*hx-get="/spans/a"', html)
    # the last row examined wins
    assert 'hx-sync="closest ol:replace"' in html
    assert "<details" not in html
    # the name, the track and the duration are the content of the button
    assert re.search(r"<button[^>]*><span[^>]*><span[^>]*>a</span></span><svg", html)
    assert "</span></button>" in html


def test_an_action_keeps_its_confirm_and_method() -> None:
    action = Action(endpoint="/spans/a", method="post", confirm="Sure?")
    html = render(ui.waterfall(_span("a", detail=action), label="T"))
    assert 'hx-post="/spans/a"' in html
    assert "Sure?" in html


def test_marks_are_ticks_on_the_bar_placed_in_percent() -> None:
    html = render(
        ui.waterfall(_span("a", 10, 4, marks=_marks(10, 11, 14)), _span("b", 14, 0), label="T")
    )
    assert ("0%", "2") in _rects(html)
    assert ("25%", "2") in _rects(html)
    # the last mark is the end of the range, kept within the track
    assert ("100%", "2") in _rects(html)
    assert render(ui.waterfall(_span("a", marks=()), label="T")).count("<rect") == 2


def test_a_span_takes_a_node_or_an_action_as_its_detail() -> None:
    assert _span(detail=None).detail is None
    assert _span(detail="text").detail == "text"
    action = Action(endpoint="/x", method="get")
    assert _span(detail=action).detail == action


def test_five_thousand_spans_are_written_fast() -> None:
    spans = [_span(f"s{index}", index * 0.001, 0.01, tone="error") for index in range(5000)]
    began = time.process_time()
    html = render(ui.waterfall(*spans, label="T", max_spans=None))
    elapsed = time.process_time() - began
    assert html.count("<li ") == 5000
    assert elapsed < 5


def test_a_row_control_has_the_id_of_the_waterfall_and_the_key() -> None:
    action = Action(endpoint="/x", method="get")
    html = render(
        ui.waterfall(
            _span("a", key="one", detail=action),
            _span("b", key="two", detail=htmx.p("x")),
            _span("c", key="three"),
            _span("d", detail=action),
            label="T",
            id="w",
        )
    )
    assert re.search(r'<button id="w-one" type="button"', html)
    assert re.search(r'<summary id="w-two"', html)
    assert ' id="w-three"' not in html
    assert html.count(' id="w-') == 2
    # no id on the waterfall, none on a row
    assert " id=" not in render(ui.waterfall(_span("a", key="one", detail=action), label="T"))


def test_a_key_is_a_short_selectable_text_used_once() -> None:
    for key in ("", "a b", "x" * 33, "a.b"):
        with pytest.raises(ValidationError, match="key"):
            _span(key=key)

    assert _span(key="a_B-9").key == "a_B-9"
    with pytest.raises(MarkupError, match="twice"):
        ui.waterfall(_span(key="a"), _span("b", key="b", children=[_span(key="a")]), label="T")

    # also when one of them is left out of the rows
    with pytest.raises(MarkupError, match="twice"):
        ui.waterfall(_span(key="a"), _span("b", 1, key="a"), label="T", max_spans=1)


def test_current_is_marked_once_on_the_button_or_on_the_row() -> None:
    action = Action(endpoint="/x", method="get")
    html = render(
        ui.waterfall(
            _span("a", key="a", detail=action),
            _span("b", 1, key="b", detail=htmx.p("x")),
            _span("c", 2, key="c"),
            label="T",
            current="a",
        )
    )
    assert html.count("aria-current") == 1
    assert re.search(r'<button type="button" aria-current="true"', html)
    sheet = STYLES.stylesheet()
    assert "var(--pv-accent-soft)" in sheet
    assert f"box-shadow:inset 3px 0 0 {MARK_ACCENT}" in sheet
    on_the_row = '<li aria-level="1" aria-current="true"'
    for key, where in (("b", on_the_row), ("c", on_the_row)):
        shown = render(
            ui.waterfall(
                _span("a", key="a", detail=action),
                _span("b", 1, key="b", detail=htmx.p("x")),
                _span("c", 2, key="c"),
                label="T",
                current=key,
            )
        )
        assert shown.count("aria-current") == 1
        assert where in shown


def test_current_needs_a_key_which_a_span_has() -> None:
    with pytest.raises(MarkupError, match="not the key"):
        ui.waterfall(_span(key="a"), label="T", current="b")

    with pytest.raises(MarkupError, match="keys"):
        ui.waterfall(_span(), label="T", current="a")


def test_current_beyond_the_rows_shown_is_refused() -> None:
    spans = (_span(key="a"), _span("b", 1, key="b"))
    with pytest.raises(MarkupError, match="beyond the 1 rows"):
        ui.waterfall(*spans, label="T", current="b", max_spans=1)

    html = render(ui.waterfall(*spans, label="T", current="a", max_spans=1))
    assert html.count("aria-current") == 1


def test_the_tone_is_said_in_words_after_the_start_and_duration() -> None:
    words = {"success": "succeeded", "warning": "with a warning", "error": "failed"}
    for tone, word in words.items():
        html = render(ui.waterfall(_span(tone=tone), label="T"))
        assert f"starts at +0, lasts 1.00 s, {word}</span>" in html

    plain = render(ui.waterfall(_span(tone="info"), label="T"))
    assert "starts at +0, lasts 1.00 s</span>" in plain


@pytest.mark.asyncio
async def test_the_words_of_the_tone_come_from_texts() -> None:
    texts = Texts(waterfall_error_text="nieudany")
    async with ctx.scope("t", texts):
        html = render(ui.waterfall(_span(tone="error"), label="T"))

    assert "lasts 1.00 s, nieudany</span>" in html


def test_a_cut_off_name_has_its_full_text_as_a_title() -> None:
    html = render(ui.waterfall(_span("a long name", description="a long note"), label="T"))
    assert re.search(r'<span title="a long name" class="[^"]+">a long name</span>', html)
    assert re.search(r'<span title="a long note" class="[^"]+">a long note</span>', html)


def test_a_mark_is_any_finite_moment_drawn_within_its_span() -> None:
    html = render(
        ui.waterfall(
            _span("a", 10, 4, marks=_marks(5, 10, 12, 14, 99)), _span("b", 14, 0), label="T"
        )
    )
    # the start tick of the first span, its bar, its five marks, the start tick of the second
    marks = _rects(html)[2:-1]
    assert marks == [("0%", "2"), ("0%", "2"), ("50%", "2"), ("100%", "2"), ("100%", "2")]


@pytest.mark.parametrize("mark", [float("nan"), float("inf"), float("-inf")])
def test_a_mark_which_is_not_finite_is_refused_like_any_field(mark: float) -> None:
    with pytest.raises(ValidationError, match="moment"):
        WaterfallMark(label="event", at=mark)


@pytest.mark.parametrize("label", ["", "  "])
def test_a_mark_needs_a_label(label: str) -> None:
    with pytest.raises(ValidationError, match="mark label"):
        WaterfallMark(label=label, at=1)


def test_replacing_a_span_keeps_what_it_holds() -> None:
    action = Action(endpoint="/x", method="get")
    span = _span("a", 0, 1, detail=action, key="k", marks=_marks(0.5), children=[_span("b")])
    for changed in (replace(span, tone="error"), span.updating(tone="error")):
        assert changed.tone == "error"
        assert changed.detail == action
        assert isinstance(changed.children[0], WaterfallSpan)
        assert tuple(changed.marks) == tuple(_marks(0.5))


def test_the_span_text_needs_both_the_start_and_the_duration() -> None:
    for text in ("{start}", "{duration}", "nothing"):
        with pytest.raises(MarkupError):
            ui.waterfall(_span(), label="T", span_text=text)

    with pytest.raises(ValidationError, match="waterfall_span_text"):
        Texts(waterfall_span_text="{start}")


# -- running spans


def _running(elapsed: float, /) -> WaterfallRunning:
    return WaterfallRunning(elapsed=elapsed)


def _open_end(html: str) -> Sequence[str]:
    # the open end of a running span: the bar drawn again for its body and each step of its fade,
    # each by the class which cuts it to its part
    end = {style.name for style in (_OPEN_BODY, *_OPEN_END)}
    return [name for name in re.findall(r'<rect [^>]*class="([^"]+)"', html) if name in end]


def test_a_running_span_reaches_its_elapsed_time_and_the_range_follows_it() -> None:
    html = render(ui.waterfall(_span("a", 0, 1), _span("b", 2, _running(2)), label="T"))
    # the range is 0 to 4 seconds: the running span ends where it has reached
    assert '<rect x="50%" y="31.25%" width="50%" height="37.5%" rx="2" fill="currentColor"' in html
    assert len(_open_end(html)) == 1 + 8
    assert ">4.00 s</span></div>" in html


def test_a_running_bar_starts_round_and_fades_out_at_its_open_end_after_its_start_tick() -> None:
    html = render(ui.waterfall(_span("a", 0, _running(1)), _span("b", 0, 4), label="T"))
    running, finished = html.split("<li ")[1:]
    # the tick of the start, then the bar once for its body and once for each step of the fade, all
    # over the same box
    assert _rects(running)[0] == ("0%", "2")
    assert set(_rects(running)[1:]) == {("0%", "25%")}
    assert _open_end(running) == [_OPEN_BODY.name, *(style.name for style in _OPEN_END)]
    assert "fill-opacity" not in running
    # round corners of 2px, the tick over the start of the bar has them as high
    for bar in (running, finished):
        corners = re.findall(r'<rect [^>]*width="([^"]+)"[^>]* rx="([^"]+)"(?: ry="([^"]+)")?', bar)
        assert corners[0] == ("2", "1", "2")
        assert {corner[1:] for corner in corners[1:]} == {("2", "")}
        assert len(corners) == bar.count("<rect ")
    assert ' width="2" height="37.5%"' in finished
    assert _open_end(finished) == []


def test_the_fade_lays_steps_of_3px_one_over_another_so_no_two_edges_meet() -> None:
    body = dict(_OPEN_BODY.rules[0].declarations)
    assert body == {"clip-path": "inset(0 24px 0 0)"}
    steps = [dict(style.rules[0].declarations) for style in _OPEN_END]
    # each one from the start of the bar to the end of its own 3px, the last one the whole bar: the
    # edge of a step lies on the steps under it, never on the edge of another
    assert [step["clip-path"] for step in steps] == [
        f"inset(0 {21 - 3 * index}px 0 0)" for index in range(8)
    ]


def test_the_piled_steps_leave_each_place_of_the_fade_ever_fainter() -> None:
    opacities = [float(dict(style.rules[0].declarations)["opacity"]) for style in _OPEN_END]
    unpiled: MutableSequence[float] = []
    # the colour left at the place of step n is what the steps n to the last do not cover
    for index in range(len(opacities)):
        left = 1.0
        for opacity in opacities[index:]:
            left *= 1 - opacity
        unpiled.append(left)

    expected = [(index + 1) / 9 for index in range(8)]
    assert unpiled == pytest.approx(expected, abs=0.02)
    piled = [1 - value for value in unpiled]
    assert piled == sorted(piled, reverse=True)
    assert 0 < piled[-1] < piled[0] < 1


def test_a_running_span_shorter_than_its_fade_keeps_its_start_whole() -> None:
    # 0.5 s of 10 on a track: the bar is far shorter than the 24px of the fade, which clips it away
    html = render(ui.waterfall(_span("a", 0, 10), _span("b", 4, _running(0.0001)), label="T"))
    running = html.split("<li ")[2]
    assert _rects(running)[0] == ("40%", "2")
    assert len(_open_end(running)) == 9


def test_a_running_span_of_no_time_yet_is_the_tick_of_its_start() -> None:
    html = render(ui.waterfall(_span("a", 0, 2), _span("b", 1, _running(0)), label="T"))
    running = html.split("<li ")[2]
    assert _rects(running) == [("50%", "2")]
    assert _open_end(running) == []
    assert "fill-opacity" not in running


def test_a_mark_is_kept_within_the_running_end() -> None:
    html = render(
        ui.waterfall(_span("a", 0, 4), _span("b", 0, _running(2), marks=_marks(1, 3)), label="T")
    )
    # the tick and the bar of the first span, the tick and the nine parts of the running one, then
    # its marks
    assert _rects(html)[12:] == [("25%", "2"), ("50%", "2")]


def test_a_running_span_says_it_is_still_running() -> None:
    html = render(
        ui.waterfall(_span("a", 10, 1), _span("b", 11.5, _running(0.25), tone="error"), label="T")
    )
    assert '<span aria-hidden="true">250 ms' in html
    assert "running</span></span><span" in html
    assert "starts at +1.50 s, still running, failed" in html
    # the finished span says its duration as before
    assert '<span aria-hidden="true">1.00 s</span>' in html
    assert "starts at +0, lasts 1.00 s" in html


@pytest.mark.asyncio
async def test_the_running_text_comes_from_the_texts_of_the_context() -> None:
    async with ctx.scope("t", Texts(waterfall_running_text="od {start}, wciąż trwa")):
        html = render(
            ui.waterfall(_span("a", 0, _running(1)), label="T", span_text="{start} {duration}")
        )

    assert "od 0, wciąż trwa" in html


def test_the_running_text_of_a_call_replaces_the_one_of_the_texts() -> None:
    html = render(
        ui.waterfall(
            _span("a", 0, 2),
            _span("b", 1, _running(1)),
            label="T",
            span_text="from {start} for {duration}",
            running_text="from {start}, on",
        )
    )
    assert "from 1.00 s, on</span>" in html
    assert "from 0 for 2.00 s" in html


def test_a_running_row_says_the_same_from_one_message_to_the_next() -> None:
    def rendered(elapsed: float) -> str:
        return render(ui.waterfall(_span("a", 0, 5), _span("b", 1, _running(elapsed)), label="T"))

    # the visible duration grows, what assistive technology is told of the row does not
    for elapsed, shown in ((0.5, "500 ms"), (2.5, "2.50 s")):
        html = rendered(elapsed)
        assert f'<span aria-hidden="true">{shown}<span class=' in html
        assert '">starts at +1.00 s, still running</span>' in html


def test_the_running_text_needs_the_start_and_no_other_placeholder() -> None:
    for text in ("{duration}", "{start} {duration}", "{start} {total}", " "):
        with pytest.raises(ValidationError, match="waterfall_running_text"):
            Texts(waterfall_running_text=text)


@pytest.mark.parametrize("elapsed", [-0.1, float("nan"), float("inf"), float("-inf")])
def test_a_negative_or_not_finite_elapsed_time_is_refused(elapsed: float) -> None:
    with pytest.raises(ValidationError, match="elapsed"):
        WaterfallRunning(elapsed=elapsed)

    with pytest.raises(ValidationError, match="duration"):
        _span(duration={"elapsed": elapsed})


def test_a_duration_is_a_number_or_running() -> None:
    assert _span(duration=2).duration == 2.0
    assert _span(duration=_running(1)).duration == _running(1)
    assert replace(_span(duration=_running(1)), duration=3).duration == 3.0
    with pytest.raises(ValidationError, match="duration"):
        _span(duration="1")


# -- rows matched by their ids, and live updates


def test_a_row_with_a_key_has_an_id_apart_from_the_one_of_its_control() -> None:
    action = Action(endpoint="/x", method="get")
    html = render(
        ui.waterfall(
            _span("a", key="x", detail=action),
            # its control has the id the row of the first one would have with a ``-row-`` infix
            _span("b", key="row-x", detail=htmx.p("x")),
            _span("c", key="x-row"),
            _span("d"),
            label="T",
            id="w",
        )
    )
    assert re.findall(r'<li id="([^"]+)"', html) == ["w_row-x", "w_row-row-x", "w_row-x-row"]
    ids = re.findall(r' id="([^"]+)"', html)
    assert len(ids) == len(set(ids))
    assert '<button id="w-x"' in html
    assert '<summary id="w-row-x"' in html
    # no id on the waterfall, none on a row
    assert " id=" not in render(ui.waterfall(_span("a", key="x"), label="T"))


def test_a_live_waterfall_carries_the_stream_on_its_root_and_morphs_onto_it() -> None:
    html = render(ui.waterfall(_span("a", key="a"), label="T", id="trace", live_endpoint="/events"))
    root = html[: html.index(">")]
    assert root.startswith('<div id="trace"')
    assert f'data-{KEEP_OPEN}=""' in root
    assert 'hx-sse:connect="/events"' in root
    assert f'hx-trigger="{ON_READY}"' in root
    assert 'hx-swap="outerMorph"' in root
    assert f'hx-sse:close="{STREAM_END}"' in root
    assert html.count("hx-sse:connect") == 1


def test_a_waterfall_which_is_not_live_has_no_stream_and_keeps_nothing_open() -> None:
    root = render(ui.waterfall(_span("a"), label="T", id="trace"))
    assert root.startswith('<div id="trace"><div')
    assert KEEP_OPEN not in root
    assert "hx-" not in root.replace("hx-sync", "")


def test_a_live_waterfall_needs_an_id_to_be_morphed_by() -> None:
    with pytest.raises(MarkupError, match="needs an id"):
        ui.waterfall(_span(), label="T", live_endpoint="/events")


def test_the_message_of_a_stream_is_the_same_call_and_changes_no_attribute_of_the_root() -> None:
    def trace(elapsed: float | None) -> Node:
        return ui.waterfall(
            _span("a", 0, _running(elapsed) if elapsed is not None else 2, key="a"),
            label="T",
            id="trace",
            live_endpoint="/events",
        )

    page, message = render(trace(1)), render(trace(None))
    assert page != message
    assert page[: page.index(">")] == message[: message.index(">")]
    assert '<li id="trace_row-a"' in message


@view()
def _live() -> Node:
    return ui.waterfall(_span(key="a"), label="T", live_endpoint="/events")


@view()
def _nested_live() -> Node:
    return ui.vstack(ui.waterfall(_span(), label="T", live_endpoint="/events"))


@view()
def _nested_live_with_id() -> Node:
    return ui.vstack(ui.waterfall(_span(), label="T", live_endpoint="/events", id="w"))


def test_a_live_waterfall_is_the_root_of_a_view_without_an_id_given() -> None:
    identifier = _live.target().id
    html = render(_live())
    assert html.startswith(f'<div id="{identifier}"')
    assert 'hx-sse:connect="/events"' in html
    assert f'<li id="{identifier}_row-a"' in html
    body = bytes(update(_live()).body).decode()  # pyright: ignore[reportAttributeAccessIssue,reportUnknownMemberType,reportUnknownArgumentType]
    assert body.startswith(f'<hx-partial hx-target="#{identifier}" hx-swap="outerHTML">')
    assert 'hx-swap="outerMorph"' in body


def test_a_live_waterfall_without_an_id_inside_a_view_but_not_its_root_is_refused() -> None:
    with pytest.raises(MarkupError, match="needs an id"):
        _nested_live()


def test_a_live_waterfall_with_an_id_inside_a_view_is_kept() -> None:
    assert '<div id="w" data-keep-open=""' in render(_nested_live_with_id())


@pytest.mark.asyncio
async def test_a_running_span_writes_its_word_after_the_duration() -> None:
    html = render(ui.waterfall(_span("a", 0, _running(0.25)), label="T"))
    assert re.search(
        r'aria-hidden="true">250 ms<span class="[^"]+"><span class="[^"]+"> · </span>'
        r"running</span>",
        html,
    )
    assert "…" not in html.split("<ol")[1]
    async with ctx.scope("t", Texts(waterfall_running="w toku")):
        assert "</span>w toku</span>" in render(ui.waterfall(_span("a", 0, _running(1)), label="T"))

    with pytest.raises(ValidationError, match="waterfall_running"):
        Texts(waterfall_running=" ")


@pytest.mark.parametrize("tone", ["warning", "error"])
def test_a_warning_or_an_error_draws_an_icon_before_its_description(tone: str) -> None:
    html = render(ui.waterfall(_span("a", description="timed out", tone=tone), label="T"))
    # the icon is decoration, the first drawing of the row, and stands before the description
    assert re.search(r'<svg[^>]*aria-hidden="true"', html)
    assert html.index("<svg") < html.index(">timed out<")


def test_a_tone_without_a_description_draws_the_icon_alone() -> None:
    html = render(ui.waterfall(_span("a", tone="error"), label="T"))
    assert html.count("<svg") == 2  # the icon and the track
    assert 'title="None"' not in html


@pytest.mark.parametrize("tone", ["info", "success"])
def test_the_other_tones_have_no_icon(tone: str) -> None:
    html = render(ui.waterfall(_span("a", description="ok", tone=tone), label="T"))
    assert html.count("<svg") == 1


@pytest.mark.parametrize("detail", [None, htmx.p("more")])
def test_on_a_narrow_screen_a_row_keeps_its_tone_icon_and_moves_only_its_text(
    detail: Node | None,
) -> None:
    html = render(
        ui.waterfall(_span("a", description="timed out", tone="error", detail=detail), label="T")
    )
    row = html.split("</summary>")[0] if detail is not None else html
    # the icon and its description: nothing around the icon is hidden on a narrow screen, so an
    # error is not told by the colour of its bar alone
    outer = re.search(r'<span class="([^"]+)"><span class="([^"]+)"><svg', row)
    assert outer
    narrow = {
        style.name
        for style in STYLES.styles
        if any(rule.condition == NARROW for rule in style.rules)
    }
    assert not {*outer.group(1).split(), *outer.group(2).split()} & narrow
    # the text alone goes: into the details, or out of sight but read
    text = re.search(r'<span title="timed out" class="([^"]+)"', row)
    assert text
    moved = _MOVED_TEXT if detail is not None else _SPOKEN_TEXT
    assert moved.name in text.group(1).split()


@pytest.mark.parametrize("detail", [None, htmx.p("more")])
def test_a_description_without_an_icon_leaves_the_row_whole_on_a_narrow_screen(
    detail: Node | None,
) -> None:
    html = render(ui.waterfall(_span("a", description="gateway", detail=detail), label="T"))
    row = html.split("</summary>")[0] if detail is not None else html
    # the box of the description is the one which goes, not only its text: a box which stayed would
    # still take the gap which separates it from the label
    box = re.search(r'<span class="([^"]+)"><span title="gateway" class="([^"]+)"', row)
    assert box
    leaving = _MOVING if detail is not None else _SPEAKING
    assert leaving.box.name in box.group(1).split()
    assert leaving.text.name not in box.group(2).split()


def test_on_a_narrow_screen_a_level_moves_the_name_a_quarter_and_stops_at_the_fourth() -> None:
    indents = {
        level: [rule for rule in style.rules if rule.condition == NARROW]
        for level, style in _INDENTS.items()
    }
    narrow = {
        level: dict(rules[0].declarations)["padding-inline-start"]
        for level, rules in indents.items()
    }
    assert [narrow[level] for level in (1, 2, 3, 4, 5, 12)] == [
        "0.25rem",
        "0.5rem",
        "0.75rem",
        "1rem",
        "1rem",
        "1rem",
    ]


def test_the_description_is_written_again_in_the_details_for_a_narrow_screen() -> None:
    html = render(ui.waterfall(_span("a", description="gateway", detail=htmx.p("more")), label="T"))
    assert html.count(">gateway</span>") == 2
    content = html.split("</summary>")[1]
    assert content.index("gateway") < content.index("more")
    assert "(max-width: 639.98px)" in STYLES.stylesheet()


def test_a_row_without_inline_details_keeps_its_description_for_assistive_technology() -> None:
    plain = render(ui.waterfall(_span("a", description="gateway"), label="T"))
    action = render(
        ui.waterfall(
            _span("a", description="gateway", detail=Action(endpoint="/x", method="get")),
            label="T",
        )
    )
    for html in (plain, action):
        assert html.count(">gateway</span>") == 1


def _events() -> WaterfallSpan:
    return _span(
        "a",
        0,
        2,
        marks=[WaterfallMark(label="retry", at=0.5), WaterfallMark(label="done", at=1.5)],
    )


def test_marks_are_said_to_assistive_technology_after_the_row() -> None:
    html = render(ui.waterfall(_events(), label="T"))
    assert "starts at +0, lasts 2.00 s, Events: retry · 500 ms; done · 1.50 s</span>" in html


def test_marks_are_listed_in_the_tip_of_the_row_and_at_the_end_of_its_details() -> None:
    html = render(ui.waterfall(_events(), label="T"))
    # a row of marks alone opens to the events
    assert "<details" in html
    summary, content = html.split("</summary>")
    assert 'data-tooltip="top"' in summary
    tip = re.search(
        r'<span role="tooltip" popover="manual" aria-hidden="true"[^>]*>(.*?)</span></span>',
        summary,
    )
    assert tip is not None
    assert "retry · 500 ms" in tip.group(1)
    assert "done · 1.50 s" in tip.group(1)
    assert "<p" in content
    assert ">Events</p>" in content
    assert "<li>retry · 500 ms</li><li>done · 1.50 s</li>" in content


def test_the_events_come_after_the_node_of_the_details() -> None:
    html = render(ui.waterfall(_events().updating(detail=htmx.p("node")), label="T"))
    content = html.split("</summary>")[1]
    assert content.index("node") < content.index("Events")


def test_an_action_row_lists_the_marks_in_the_tip_only() -> None:
    action = Action(endpoint="/x", method="get")
    html = render(ui.waterfall(_events().updating(detail=action), label="T"))
    assert "<details" not in html
    assert 'data-tooltip="top"' in html
    assert "<li>retry" not in html
    assert html.count("retry · 500 ms") == 2  # said, and the tip


def test_a_row_without_marks_has_no_tip() -> None:
    html = render(ui.waterfall(_span("a", detail=htmx.p("x")), label="T"))
    assert "tooltip" not in html


@pytest.mark.asyncio
async def test_the_mark_texts_are_words_of_texts() -> None:
    async with ctx.scope(
        "t", Texts(waterfall_events_text="Zdarzenia", waterfall_mark_text="{time}: {label}")
    ):
        html = render(ui.waterfall(_events(), label="T"))
    assert ">Zdarzenia</p>" in html
    assert "<li>500 ms: retry</li>" in html
    for text in ("{label}", "{time}", "{label} {other}", "nothing", " "):
        with pytest.raises(ValidationError, match="waterfall_mark_text"):
            Texts(waterfall_mark_text=text)

    with pytest.raises(ValidationError, match="waterfall_events_text"):
        Texts(waterfall_events_text="")


@pytest.mark.asyncio
async def test_the_spoken_events_of_a_row_are_a_template_of_texts() -> None:
    async with ctx.scope(
        "t",
        Texts(waterfall_events_text="Zdarzenia", waterfall_events_spoken_text="({events})"),
    ):
        html = render(ui.waterfall(_events(), label="T"))
    assert "lasts 2.00 s, (retry · 500 ms; done · 1.50 s)</span>" in html
    assert ">Zdarzenia</p>" in html
    for text in ("Events", "Events: {other}", " "):
        with pytest.raises(ValidationError, match="waterfall_events_spoken_text"):
            Texts(waterfall_events_spoken_text=text)
