import re
from collections.abc import Callable, Sequence

import pytest
from haiway import ValidationError

from paive import on_changed
from paive.components import STYLES, Refresh, ui
from paive.components import _layout as layout
from paive.markup import MarkupError, Node, htmx, render
from tests._helpers import compact

HOSTILE = '"><script>alert(1)</script>'


def _classes(html: str) -> Sequence[str]:
    match = re.search(r'class="([^"]*)"', html)
    assert match is not None
    return match.group(1).split()


def _rule(name: str) -> str:
    sheet = compact(STYLES)
    return next(line for line in sheet.splitlines() if f".{name}" in line)


def test_a_vstack_is_a_flex_column_with_a_gap_and_an_alignment() -> None:
    html = render(ui.vstack("a", "b", gap="large", align="end"))
    assert html.startswith("<div ")
    assert _classes(html) == [
        layout._VSTACK.name,
        layout._GAPS["large"].name,
        layout._ALIGNS["end"].name,
    ]
    assert "flex-direction:column" in _rule(layout._VSTACK.name)
    assert "calc(var(--pv-gap) * 1.5)" in _rule(layout._GAPS["large"].name)
    assert "align-items:end" in _rule(layout._ALIGNS["end"].name)


def test_an_hstack_is_a_flex_row_which_does_not_wrap_or_collapse_by_default() -> None:
    html = render(ui.hstack("a", "b"))
    assert _classes(html) == [
        layout._HSTACK.name,
        layout._GAPS["medium"].name,
        layout._ALIGNS["center"].name,
        layout._JUSTIFIES["start"].name,
    ]
    assert "flex-direction:row" in _rule(layout._HSTACK.name)
    assert "min-width:0" in compact(STYLES)


def test_an_hstack_wraps_justifies_and_collapses_on_request() -> None:
    html = render(ui.hstack("a", justify="between", wrap=True, collapse="narrow"))
    classes = _classes(html)
    assert layout._JUSTIFIES["between"].name in classes
    assert layout._WRAP.name in classes
    collapse = layout._COLLAPSES["narrow"]
    assert collapse is not None
    assert collapse.name in classes
    rule = _rule(collapse.name)
    assert "@media (max-width:639.98px)" in rule
    assert "flex-direction:column" in rule


def test_the_collapse_is_declared_after_the_alignments_it_overrides() -> None:
    names = [style.name for style in STYLES.styles]
    collapse = layout._COLLAPSES["narrow"]
    assert collapse is not None
    assert names.index(collapse.name) > max(names.index(s.name) for s in layout._ALIGNS.values())


def test_a_flow_wraps() -> None:
    html = render(ui.flow("a", "b", justify="center"))
    assert _classes(html) == [
        layout._FLOW.name,
        layout._GAPS["small"].name,
        layout._ALIGNS["center"].name,
        layout._JUSTIFIES["center"].name,
    ]
    assert "flex-wrap:wrap" in _rule(layout._FLOW.name)


_SIZES = [("small", "10rem"), ("medium", "16rem"), ("large", "24rem")]


@pytest.mark.parametrize(("size", "rem"), _SIZES)
def test_a_grid_fits_as_many_columns_as_the_minimum_allows(size: str, rem: str) -> None:
    html = render(ui.grid("a", min=size, gap="none"))  # pyright: ignore[reportArgumentType]
    style = layout._GRID_MINIMA[size]  # pyright: ignore[reportArgumentType]
    assert _classes(html) == [layout._GRID.name, layout._GAPS["none"].name, style.name]
    assert f"repeat(auto-fit, minmax(min({rem}, 100%), 1fr))" in _rule(style.name)


def test_even_columns_stack_on_a_narrow_screen() -> None:
    style = layout._COLUMNS_LAYOUTS["even"]
    assert style is not None
    rule = _rule(style.name)
    assert "repeat(2, minmax(0, 1fr))" in rule
    narrow = f".{style.name}{{grid-template-columns:minmax(0, 1fr)}}"
    assert f"@media (max-width:1099.98px){{{narrow}}}" in rule


def test_a_spacer_takes_the_free_space_and_is_hidden_from_assistive_technology() -> None:
    html = render(ui.spacer())
    assert 'aria-hidden="true"' in html
    assert layout._SPACER.name in _classes(html)
    assert "flex:1 1 0" in _rule(layout._SPACER.name)


@pytest.mark.parametrize("primitive", [ui.vstack, ui.hstack, ui.flow, ui.grid])
@pytest.mark.parametrize("element", ["div", "section", "ul", "ol", "nav", "header", "footer"])
def test_a_stack_is_the_element_asked_for(primitive: Callable[..., Node], element: str) -> None:
    html = render(primitive(htmx.li("a"), element=element))
    assert html.startswith(f"<{element} ")
    assert html.endswith(f"</{element}>")
    assert (layout._LIST_RESET.name in _classes(html)) is (element in ("ul", "ol"))
    # a list without bullets keeps its semantics in Safari by the role
    assert ('role="list"' in html) is (element in ("ul", "ol"))


def test_a_label_names_the_element_and_a_div_becomes_a_group() -> None:
    div = render(ui.vstack("a", label=HOSTILE))
    assert 'role="group"' in div
    assert "<script>" not in div
    section = render(ui.hstack("a", element="section", label="Tools"))
    assert 'aria-label="Tools"' in section
    assert "role=" not in section
    unlabelled = render(ui.flow("a"))
    assert "aria-label" not in unlabelled
    assert "role=" not in unlabelled


@pytest.mark.parametrize("primitive", [ui.vstack, ui.hstack, ui.flow, ui.grid])
@pytest.mark.parametrize("option", ["gap", "element"])
def test_the_stacks_refuse_an_unknown_option(primitive: Callable[..., Node], option: str) -> None:
    with pytest.raises(MarkupError):
        primitive("a", **{option: "huge"})


def test_the_stacks_refuse_what_the_literals_do_not_name() -> None:
    with pytest.raises(MarkupError):
        ui.vstack("a", align="middle")  # pyright: ignore[reportArgumentType]
    with pytest.raises(MarkupError):
        ui.hstack("a", justify="left")  # pyright: ignore[reportArgumentType]
    with pytest.raises(MarkupError):
        ui.hstack("a", collapse="always")  # pyright: ignore[reportArgumentType]
    with pytest.raises(MarkupError):
        ui.flow("a", align="middle")  # pyright: ignore[reportArgumentType]
    with pytest.raises(MarkupError):
        ui.grid("a", min="huge")  # pyright: ignore[reportArgumentType]


def test_every_layout_style_is_declared() -> None:
    declared = {style.name for style in STYLES.styles}
    for style in (
        layout._VSTACK,
        layout._HSTACK,
        layout._FLOW,
        layout._GRID,
        layout._WRAP,
        layout._LIST_RESET,
        layout._SPACER,
        *layout._GAPS.values(),
        *layout._ALIGNS.values(),
        *layout._JUSTIFIES.values(),
        *layout._GRID_MINIMA.values(),
    ):
        assert style.name in declared


def test_a_scroll_area_has_a_surface_a_border_and_room_inside() -> None:
    rule = _rule(_classes(render(ui.scroll_area("x", label="L")))[0])
    for part in (
        "background:var(--pv-surface)",
        "border:1px solid var(--pv-border)",
        "padding:",
        "scrollbar-gutter:stable",
    ):
        assert part in rule


def test_a_stat_takes_its_label_by_position_and_its_value_by_keyword() -> None:
    html = render(ui.stat("runs", value="12"))
    assert "<span>runs</span><strong>12</strong>" in html
    with pytest.raises(TypeError):
        ui.stat("12", "runs")  # pyright: ignore[reportCallIssue]


def test_a_header_or_a_footer_keeps_its_landmark_role_with_a_label() -> None:
    for element in ("header", "footer"):
        html = render(ui.vstack("a", element=element, label="Tools"))
        assert "role=" not in html
        assert 'aria-label="Tools"' in html


def test_a_region_is_a_live_div_with_its_id_named_only_when_given_a_label() -> None:
    html = render(ui.region("x", id="found"))
    assert html == '<div id="found" aria-live="polite">x</div>'
    named = render(ui.region(id="found", label="Results", live="assertive"))
    assert 'role="region"' in named
    assert 'aria-label="Results"' in named
    assert 'aria-live="assertive"' in named
    silent = render(ui.region(id="found", live="off"))
    assert "aria-live" not in silent
    assert "role=" not in silent


def test_a_region_checks_its_id_and_its_live_mode() -> None:
    with pytest.raises(MarkupError):
        ui.region(id="a b")

    with pytest.raises(MarkupError, match="live"):
        ui.region(id="found", live="loud")  # pyright: ignore[reportArgumentType]


def test_a_region_with_a_refresh_asks_for_itself_when_its_key_changes() -> None:
    html = render(
        ui.region("x", id="found", live="off", refresh=Refresh(endpoint="/found?q=a", on="tasks"))
    )

    assert html == (
        '<div id="found" hx-get="/found?q=a" hx-trigger="tasks:changed from:document" '
        'hx-sync="this:replace">x</div>'
    )
    # the trigger is the one ``on_changed`` writes: one name for the event, written once
    assert f'hx-trigger="{on_changed("tasks")}"' in html
    # no swap of its own: the answer is an ``update``, which places the region by its id
    assert "hx-swap" not in html


def test_a_region_without_a_refresh_sends_nothing() -> None:
    assert "hx-" not in render(ui.region("x", id="found"))


def test_the_containers_write_their_own_id() -> None:
    for build in (ui.card, ui.vstack, ui.hstack, ui.flow, ui.grid, ui.columns, ui.stats):
        assert 'id="box"' in render(build(id="box"))
        assert "id=" not in render(build())


@pytest.mark.parametrize("key", ["", "tasks, users", "a b", "a,b", "a\tb", " tasks"])
def test_a_refresh_of_a_key_which_is_no_part_of_a_trigger_is_refused(key: str) -> None:
    with pytest.raises(ValidationError):
        Refresh(endpoint="/found", on=key)
