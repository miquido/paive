import math
from collections.abc import Mapping
from typing import Literal

import pytest
from haiway import ctx

from paive import Target
from paive.branding import PULSE, SPIN, asset_text
from paive.components import COPY, COPY_CODE, COPY_FROM, COPY_TEXT, STYLES, VISUALLY_HIDDEN, ui
from paive.components._base import TONE_TEXT
from paive.components._data import code_block
from paive.components._feedback import (
    _GAUGE,  # pyright: ignore[reportPrivateUsage]
    _GAUGE_HEAD,  # pyright: ignore[reportPrivateUsage]
    _METER_BAR,  # pyright: ignore[reportPrivateUsage]
    _SKELETON_LINE,  # pyright: ignore[reportPrivateUsage]
    _SPINNER_RING,  # pyright: ignore[reportPrivateUsage]
    empty_state,
    meter,
    progress,
    skeleton,
    spinner,
)
from paive.components._icons import icon
from paive.markup import MarkupError, render
from paive.texts import Texts

HOSTILE = '"><script>alert(1)</script>'


def test_progress_is_a_native_labelled_bar_with_its_value_text() -> None:
    html = render(progress("Upload", value=0.25))
    assert '<progress value="0.25" max="1.0" aria-label="Upload"' in html
    assert '<span aria-hidden="true">Upload</span><span aria-hidden="true">25%</span>' in html


def test_progress_rounds_the_percentage_half_up_and_follows_the_maximum() -> None:
    assert ">13%<" in render(progress("x", value=1, max=8))
    assert ">100%<" in render(progress("x", value=5, max=5))
    assert ">0%<" in render(progress("x", value=0, max=5))


def test_progress_without_a_value_is_indeterminate_and_shows_no_text() -> None:
    html = render(progress("Working"))
    assert "<progress max=" in html
    assert "value=" not in html
    assert "%" not in html


def test_progress_can_leave_its_value_text_out() -> None:
    html = render(progress("Upload", value=0.5, show_value=False))
    assert "50%" not in html
    assert 'value="0.5"' in html


@pytest.mark.parametrize(
    ("value", "maximum"),
    [(2, 1), (-0.1, 1), (1, 0), (1, -1), (math.nan, 1), (math.inf, math.inf), (0.5, math.nan)],
)
def test_progress_refuses_what_is_not_a_fraction_of_a_maximum(value: float, maximum: float) -> None:
    with pytest.raises(MarkupError):
        progress("x", value=value, max=maximum)


def test_progress_escapes_its_label() -> None:
    html = render(progress(HOSTILE, value=0.5))
    assert "<script>" not in html
    assert "&lt;script&gt;" in html


def test_meter_is_a_native_labelled_gauge() -> None:
    html = render(meter("Disk", value=0.7, low=0.2, high=0.8, optimum=0.1))
    assert (
        '<meter value="0.7" min="0" max="1" low="0.2" high="0.8" optimum="0.1" aria-label="Disk"'
        in html
    )
    assert "</span>70%</span>" in html


@pytest.mark.parametrize(
    ("value", "thresholds", "tone"),
    [
        # no threshold, or a good middle: a value out of it is beside the good region
        (0.9, {}, None),
        (0.5, {"low": 0.2, "high": 0.8}, None),
        (0.8, {"high": 0.8}, None),
        (0.81, {"high": 0.8}, "warning"),
        (0.1, {"low": 0.2}, "warning"),
        # the less the better
        (0.2, {"low": 0.2, "high": 0.8, "optimum": 0}, None),
        (0.8, {"low": 0.2, "high": 0.8, "optimum": 0}, "warning"),
        (0.9, {"low": 0.2, "high": 0.8, "optimum": 0}, "error"),
        # the more the better
        (0.8, {"low": 0.2, "high": 0.8, "optimum": 1}, None),
        (0.2, {"low": 0.2, "high": 0.8, "optimum": 1}, "warning"),
        (0.1, {"low": 0.2, "high": 0.8, "optimum": 1}, "error"),
    ],
)
def test_a_meter_tells_a_bad_region_by_an_icon_and_a_word_said_once(
    value: float, thresholds: Mapping[str, float], tone: Literal["warning", "error"] | None
) -> None:
    html = render(meter("Disk", value=value, **thresholds))
    shown = f"{value:.0%}"
    if tone is None:
        assert f'<span aria-hidden="true">{shown}</span>' in html
        assert f'aria-valuetext="{shown}"' in html
        return

    word = {"warning": "warning", "error": "critical"}[tone]
    assert f'aria-valuetext="{shown}, {word}"' in html
    assert html.count(word) == 1
    # the icon is in the part hidden from assistive technology, in the readable colour of the tone
    style = TONE_TEXT[tone]
    assert style is not None
    head = html.split('<span aria-hidden="true">')[2]
    assert f'{style.name}">{render(icon(tone, size="small"))}</span>{shown}</span>' in head


@pytest.mark.asyncio
async def test_the_words_of_a_meter_are_those_of_the_texts() -> None:
    async with ctx.scope("test", Texts(meter_warning_text="ostrzeżenie")):
        assert 'aria-valuetext="90%, ostrzeżenie"' in render(meter("Dysk", value=0.9, high=0.8))


def test_meter_without_thresholds_writes_none() -> None:
    html = render(meter("Score", value=3, min=0, max=10))
    assert "low=" not in html
    assert "high=" not in html
    assert "optimum=" not in html
    assert 'max="10"' in html


@pytest.mark.parametrize(
    "arguments",
    [
        {"value": 2},
        {"value": -1},
        {"value": 0.5, "min": 1, "max": 1},
        {"value": 0.5, "min": 2, "max": 1},
        {"value": 0.5, "low": -1},
        {"value": 0.5, "high": 2},
        {"value": 0.5, "optimum": 2},
        {"value": 0.5, "low": 0.8, "high": 0.2},
        {"value": math.nan},
        {"value": 0.5, "high": math.inf},
    ],
)
def test_meter_refuses_a_range_or_value_which_does_not_fit(arguments: Mapping[str, float]) -> None:
    with pytest.raises(MarkupError):
        meter("x", **arguments)


def test_meter_escapes_its_label() -> None:
    assert "<script>" not in render(meter(HOSTILE, value=0.5))


def test_spinner_is_a_status_with_a_hidden_ring_and_its_text() -> None:
    html = render(spinner())
    assert html.startswith('<span role="status"')
    assert '<span aria-hidden="true"' in html
    assert "<span>Loading…</span>" in html
    assert "<span>Chargement</span>" in render(spinner("Chargement"))
    assert "<script>" not in render(spinner(HOSTILE))


def test_the_loaders_keep_moving_for_reduced_motion_and_the_skeleton_does_not_pulse() -> None:
    sheet = STYLES.stylesheet()
    for name in (SPIN, PULSE):
        assert f"{name} " in sheet
        assert f"@keyframes {name} " in asset_text("paive", "base.css")
    # a ring which stood still would look stuck
    assert "prefers-reduced-motion" not in _SPINNER_RING.css
    reduced = _SKELETON_LINE.css.split("@media (prefers-reduced-motion: reduce){")[1]
    assert "animation:none" in reduced


def test_the_ring_of_a_spinner_is_marked_as_a_loader() -> None:
    assert render(spinner()).count(' data-loader=""') == 1


def test_empty_state_has_a_heading_of_the_given_level_and_actions() -> None:
    html = render(
        empty_state("Add one.", title="Nothing yet", heading_level=4, actions=ui.button("Add"))
    )
    assert html.startswith("<div")
    assert "<h4>Nothing yet</h4>" in html
    assert "Add one." in html
    assert ">Add</button>" in html


def test_empty_state_without_children_or_action_is_the_heading_alone() -> None:
    html = render(empty_state(title="Nothing"))
    assert html.count("<div") == 1
    assert "<h3>Nothing</h3>" in html


def test_empty_state_shows_the_tile_of_its_icon_above_the_title_only_when_given() -> None:
    plain = render(empty_state(title="Nothing"))
    assert "<svg" not in plain
    html = render(empty_state(title="Nothing", icon="folder"))
    tile = html[html.index("<span") : html.index("</span>")]
    # a decoration: the tile is hidden from assistive technology and comes before the title
    assert 'aria-hidden="true"' in tile
    assert tile.count("<svg") == 1
    assert html.index("<svg") < html.index("<h3>")
    with pytest.raises(MarkupError):
        empty_state(title="x", icon="nope")  # pyright: ignore[reportArgumentType]


def test_a_message_has_the_icon_of_its_tone() -> None:
    for tone in ("info", "success", "warning", "error"):
        html = render(ui.message("text", tone=tone))  # pyright: ignore[reportArgumentType]
        assert html.count("<svg") == 1
        assert 'aria-hidden="true"' in html
        assert "<span>text</span>" in html


def test_a_progress_with_a_value_draws_its_own_track_and_one_without_keeps_the_browsers() -> None:
    with_value = render(progress("x", value=0.5))
    indeterminate = render(progress("x"))
    assert with_value.count("class=") == 3
    assert with_value != indeterminate
    sheet = STYLES.stylesheet().replace(": ", ":")
    for pseudo in ("::-webkit-progress-bar", "::-webkit-progress-value", "::-moz-progress-bar"):
        assert pseudo in sheet
    # forced colours replace a background: the track and the fill have colours of the system there
    assert "@media (forced-colors:active)" in sheet
    assert (
        "forced-color-adjust:none;color:Highlight;background:Canvas;outline:1px solid CanvasText"
        in sheet
    )


def test_a_meter_draws_the_track_of_a_progress_bar_filled_by_its_tone() -> None:
    assert _METER_BAR.name in render(meter("Disk", value=0.7, high=0.8))
    css = _METER_BAR.css.replace(": ", ":")
    mark = "calc(var(--pv-radius-sm) / 2)"
    for declaration in ("appearance:none", "height:0.25rem", "background:var(--pv-border)"):
        assert declaration in css
    assert (
        f"::-webkit-meter-bar{{background:var(--pv-border);border:0;border-radius:{mark}}}" in css
    )
    for part, token in (
        ("optimum-value", "ok"),
        ("suboptimum-value", "warn"),
        ("even-less-good-value", "bad"),
    ):
        assert f"::-webkit-meter-{part}{{background:var(--pv-{token});border-radius:{mark}}}" in css
    # forced colours drop the track, which an outline shows
    assert "@media (forced-colors:active)" in css
    assert "outline:1px solid CanvasText" in css
    # Firefox tones its fill only through pseudo-classes: its own fill stays
    assert "-moz-meter" not in css


def test_the_label_of_a_gauge_is_muted_and_its_value_in_the_text_colour_6px_above_the_bar() -> None:
    assert "gap:0.375rem" in _GAUGE.css.replace(": ", ":")
    head = _GAUGE_HEAD.css.replace(": ", ":")
    assert "color:var(--pv-muted)" in head
    assert ":first-child{font-weight:500}" in head
    assert ":last-child{color:var(--pv-text);font-variant-numeric:tabular-nums}" in head


def test_empty_state_refuses_a_heading_out_of_range_and_escapes() -> None:
    with pytest.raises(MarkupError):
        empty_state(title="x", heading_level=1)  # pyright: ignore[reportArgumentType]
    assert "<script>" not in render(empty_state(HOSTILE, title=HOSTILE))


def test_skeleton_is_a_status_with_hidden_blocks_and_a_hidden_label() -> None:
    html = render(skeleton(4, "Please wait"))
    assert html.startswith('<div role="status"')
    assert html.count('aria-hidden="true"') == 4
    assert "Please wait</span>" in html
    assert html.index("Please wait") < html.index('aria-hidden="true"')
    assert VISUALLY_HIDDEN.name in html


@pytest.mark.parametrize("lines", [0, -1, 51])
def test_skeleton_refuses_a_count_of_lines_out_of_range(lines: int) -> None:
    with pytest.raises(MarkupError):
        skeleton(lines)


def test_visually_hidden_clips_instead_of_hiding() -> None:
    css = VISUALLY_HIDDEN.css
    assert "clip-path:inset(50%)" in css
    assert "display:none" not in css
    assert VISUALLY_HIDDEN.name in STYLES.stylesheet()


def test_the_new_names_are_in_the_namespace() -> None:
    for name in ("progress", "meter", "spinner", "empty_state", "skeleton"):
        assert callable(getattr(ui, name))


def test_a_code_block_without_copy_is_the_pre_alone() -> None:
    html = render(code_block("x = 1"))
    assert html.startswith("<pre")
    assert "button" not in html


def test_a_code_block_with_copy_has_a_button_and_an_empty_status() -> None:
    html = render(code_block("x = 1", copy=True, copy_label="Copy", copied_label="Skopiowano"))
    assert html.startswith("<div")
    assert f'<button type="button" data-{COPY_CODE}="Skopiowano"' in html
    assert ">Copy</button>" in html
    # the live region is there from the start and empty
    assert '<span role="status"></span>' in html
    # the text is in the element before the row of the button
    assert html.index("<pre") < html.index("<button")


def test_a_code_block_with_copy_keeps_its_label_and_escapes() -> None:
    html = render(
        code_block(HOSTILE, label="Payload", copy=True, copy_label=HOSTILE, copied_label=HOSTILE)
    )
    assert 'role="region" aria-label="Payload"' in html
    assert "<script>" not in html


@pytest.mark.parametrize(("copy", "copied"), [("", "Copied"), ("  ", "Copied"), ("Copy", " ")])
def test_a_copy_button_needs_both_texts(copy: str, copied: str) -> None:
    with pytest.raises(MarkupError):
        code_block("x", copy=True, copy_label=copy, copied_label=copied)


def test_a_spinner_and_a_skeleton_keep_the_space_of_a_message_below_them() -> None:
    from paive.components._feedback import (
        _SKELETON,  # pyright: ignore[reportPrivateUsage]
        _SPINNER,  # pyright: ignore[reportPrivateUsage]
    )

    for style in (_SPINNER, _SKELETON):
        assert "margin:0 0 0.75rem" in style.css.replace(": ", ":")


def test_a_spinner_is_a_row_of_its_own() -> None:
    from paive.components._feedback import _SPINNER  # pyright: ignore[reportPrivateUsage]

    declarations = _SPINNER.css.replace(": ", ":")
    assert "display:flex" in declarations
    assert "inline-flex" not in declarations


def test_the_blocks_of_a_skeleton_have_the_shape_of_the_design() -> None:
    css = _SKELETON_LINE.css.replace(": ", ":")
    assert "background:var(--pv-fill)" in css
    assert "border-radius:var(--pv-radius-sm)" in css
    assert "height:0.75rem" in css
    # the first line is a title
    assert ":first-child{height:1rem}" in css
    # a block is seen in forced colors by a border, and does not pulse under reduced motion
    assert "border:1px solid GrayText" in css
    assert "(prefers-reduced-motion:reduce){" in css


def test_the_value_of_a_meter_is_written_by_decimal() -> None:
    html = render(meter("Disk", value=1234.5, max=5000))
    assert "1 234.5" in html
    assert "0.1" in render(meter("m", value=0.1))


def test_progress_takes_its_label_by_position_and_the_rest_by_keyword() -> None:
    assert 'value="0.5"' in render(ui.progress("Upload", value=0.5))
    assert 'max="10"' in render(ui.progress("Upload", value=5, max=10))
    assert "value=" not in render(ui.progress("Upload"))
    with pytest.raises(TypeError):
        ui.progress("Upload", 0.5)  # pyright: ignore[reportCallIssue]


def test_empty_state_takes_its_children_by_position_and_the_title_by_keyword() -> None:
    html = render(ui.empty_state("Nothing here.", title="Empty", heading_level=4, actions="Add"))
    assert "<h4>Empty</h4>" in html
    assert "Nothing here." in html
    with pytest.raises(TypeError):
        ui.empty_state("Empty")  # pyright: ignore[reportCallIssue]

    with pytest.raises(TypeError):
        ui.empty_state(title="T", heading=4)  # pyright: ignore[reportCallIssue]


def test_the_copy_button_of_a_code_block_is_switched_by_copy_and_named_by_copy_label() -> None:
    html = render(code_block("x", copy=True, copy_label="Kopiuj", copied_label="Skopiowano"))
    assert ">Kopiuj</button>" in html
    assert "<svg" in html
    assert "Skopiowano" in html
    assert "<button" not in render(code_block("x"))
    # the texts alone do not make a button: they are refused, not ignored
    for given in ({"copy_label": "Kopiuj"}, {"copied_label": "Skopiowano"}):
        with pytest.raises(MarkupError, match="is given, but it is shown only with copy=True"):
            code_block("x", **given)
    # no texts given: the ones of Texts
    plain = render(code_block("x", copy=True))
    assert ">Copy</button>" in plain
    assert 'data-copy-code="Copied"' in plain


def test_the_stubs_are_documented() -> None:
    for function in (ui.badge, ui.loading, ui.stat, ui.stats):
        assert function.__doc__ is not None
        assert len(function.__doc__) > 80


def test_meter_takes_its_label_by_position_and_the_rest_by_keyword() -> None:
    assert "<meter" in render(ui.meter("Disk", value=0.4))
    with pytest.raises(TypeError):
        ui.meter("Disk", 0.4)  # pyright: ignore[reportCallIssue]


def test_meter_writes_a_percentage_for_a_fraction_and_the_number_otherwise() -> None:
    assert '<span aria-hidden="true">31%</span>' in render(meter("L", value=0.3076923077))
    assert '<span aria-hidden="true">1 234.5</span>' in render(
        meter("L", value=1234.5, min=0, max=2000)
    )
    assert '<span aria-hidden="true">0.308</span>' in render(
        meter("L", value=0.3076923077, min=0, max=2)
    )
    assert '">0.3076923077<' not in render(meter("L", value=0.3076923077))
    assert '<span aria-hidden="true">7 of 10</span>' in render(
        meter("L", value=7, min=0, max=10, format=lambda value: f"{value:g} of 10")
    )


def test_progress_and_meter_write_the_same_percentage_for_the_same_fraction() -> None:
    assert '<span aria-hidden="true">13%</span>' in render(meter("L", value=0.125))
    assert '<span aria-hidden="true">13%</span>' in render(progress("L", value=0.125))


def test_progress_and_meter_give_assistive_technology_the_text_which_is_shown() -> None:
    assert 'aria-valuetext="13%"' in render(progress("L", value=0.125))
    assert 'aria-valuetext="13%"' in render(meter("L", value=0.125))
    assert 'aria-valuetext="1 234.5"' in render(meter("L", value=1234.5, max=2000))
    assert 'aria-valuetext="7 of 10"' in render(
        meter("L", value=7, max=10, format=lambda value: f"{value:g} of 10")
    )
    # nothing is shown, so nothing is said
    assert "aria-valuetext" not in render(progress("L", value=0.5, show_value=False))
    assert "aria-valuetext" not in render(progress("L"))


def test_a_copy_button_with_a_text_carries_it_and_what_is_announced() -> None:
    html = render(ui.copy_button(value='a "b" <c>', label="Kopiuj", copied_label="Skopiowano"))
    assert html.startswith("<span")
    assert f'data-{COPY}="Skopiowano"' in html
    assert f'data-{COPY_TEXT}="a &quot;b&quot; &lt;c&gt;"' in html
    assert f"data-{COPY_FROM}" not in html
    assert "Kopiuj</button>" in html
    assert "<svg" in html
    # the live region is there from the start and empty, a sibling of the button in one row
    assert 'role="status"' in html
    assert html.index("<button") < html.index('role="status"')
    assert render(ui.copy_button(value="x", label="A")) != render(ui.copy_button(value="x"))


def test_a_copy_button_with_a_target_names_the_element_by_its_id() -> None:
    html = render(ui.copy_button(value=Target(id="key")))
    assert f'data-{COPY_FROM}="key"' in html
    assert f"data-{COPY_TEXT}" not in html
    assert render(ui.copy_button(value="key")) != html


def test_a_copy_button_takes_the_words_of_the_texts_and_its_own_id() -> None:
    plain = render(ui.copy_button(value="x"))
    assert "Copy</button>" in plain
    assert f'data-{COPY}="Copied"' in plain
    assert "id=" not in plain
    assert 'id="copy-id"' in render(ui.copy_button(value="x", id="copy-id"))
    assert 'id="copy-id"' in render(ui.copy_button(value="x", id=Target(id="copy-id")))


def test_a_copy_button_refuses_what_it_cannot_copy_or_say() -> None:
    for bad in (
        lambda: ui.copy_button(value=""),
        lambda: ui.copy_button(value="x", label=" "),
        lambda: ui.copy_button(value="x", copied_label=""),
        lambda: ui.copy_button(value="x", id="1a"),
    ):
        with pytest.raises(MarkupError):
            bad()


def test_the_copy_buttons_share_one_row_of_a_button_and_its_status() -> None:
    plain = render(ui.copy_button(value="x"))
    block = render(code_block("x", copy=True))
    for html in (plain, block):
        assert '<span role="status"></span></span>' in html
        assert html.index("<button") < html.index('role="status"')
    assert plain.split(">")[0] in block


def test_a_copy_value_shows_the_value_and_a_button_which_copies_it() -> None:
    html = render(ui.copy_value('r_8"<c>', label="Copy run ID", copied_label="Skopiowano"))
    assert html.startswith("<span")
    assert f'data-{COPY}="Skopiowano"' in html
    assert f'data-{COPY_TEXT}="r_8&quot;&lt;c&gt;"' in html
    assert f"data-{COPY_FROM}" not in html
    assert 'aria-label="Copy run ID"' in html
    assert ">r_8&quot;&lt;c&gt;</span>" in html
    assert "<svg" in html
    # the one row of the copy buttons: an empty live region after the button
    assert '<span role="status"></span></span>' in html
    assert html.index("<button") < html.index('role="status"')
    assert html.index("r_8") < html.index("<button")


def test_a_copy_value_names_its_button_by_the_text_and_takes_its_own_id() -> None:
    plain = render(ui.copy_value("r_1"))
    assert 'aria-label="Copy r_1"' in plain
    assert f'data-{COPY}="Copied"' in plain
    assert "id=" not in plain
    assert 'id="run-id"' in render(ui.copy_value("r_1", id="run-id"))
    assert 'id="run-id"' in render(ui.copy_value("r_1", id=Target(id="run-id")))


def test_a_copy_value_refuses_what_it_cannot_copy_or_say() -> None:
    for bad in (
        lambda: ui.copy_value(""),
        lambda: ui.copy_value("x", label=" "),
        lambda: ui.copy_value("x", copied_label=""),
        lambda: ui.copy_value("x", id="1a"),
    ):
        with pytest.raises(MarkupError):
            bad()
