import re

import pytest

from paive.components._base import STATE_MOTION
from paive.components._lists import (
    _ROW_CURRENT,
    _ROW_LINK,
    STYLES,
    NavItem,
    NavSection,
    list_row,
    list_view,
    nav_list,
    steps,
)
from paive.markup import MarkupError, render
from tests._helpers import compact

HOSTILE = '"><script>alert(1)</script>'


def _sheet() -> str:
    return compact(STYLES)


def test_a_list_view_is_a_list_with_the_role_and_a_name() -> None:
    html = render(list_view(list_row("a"), label="People"))
    assert html.startswith('<ul role="list" aria-label="People" class=')
    assert "aria-label" not in render(list_view(list_row("a")))


def test_a_list_view_is_divided_and_inset_on_request() -> None:
    plain = render(list_view(divided=False))
    divided = render(list_view())
    inset = render(list_view(inset=True))
    assert len(set(re.findall(r'class="([^"]*)"', plain)[0].split())) == 1
    assert len(divided.split("class=")[1].split('"')[1].split()) == 2
    assert len(inset.split("class=")[1].split('"')[1].split()) == 3
    sheet = _sheet()
    assert "li + li{border-top:1px solid var(--pv-border)}" in sheet
    assert "border-radius:var(--pv-radius)" in sheet


def test_a_row_without_a_link_has_no_anchor() -> None:
    html = render(list_row("Title", description="Sub", leading="L", trailing="T"))
    assert "<a " not in html
    assert html.index(">L<") < html.index("Title") < html.index("Sub") < html.index(">T<")


def test_a_row_with_a_link_is_stretched_over_the_row_and_keeps_the_trailing_above() -> None:
    html = render(list_row("Title", href="/p/1", trailing="T"))
    assert '<a href="/p/1" data-side-label="" class=' in html
    sheet = _sheet()
    assert '::after{content:"";position:absolute;inset:0}' in sheet
    assert "position:relative" in sheet
    assert "z-index:1" in sheet
    assert "min-height:3rem" in sheet


def test_the_current_row_marks_the_link_and_a_border() -> None:
    html = render(list_row("Title", href="/p/1", current=True))
    assert 'aria-current="page"' in html
    assert "aria-current" not in render(list_row("Title", href="/p/1"))
    sheet = _sheet()
    row = _ROW_CURRENT.css.replace(": ", ":")
    assert "border-inline-start:3px solid light-dark(var(--pv-accent), var(--pv-accent-fg))" in row
    # the tint stays under the pointer, over the grey of a row which leads somewhere
    tinted = f".{_ROW_CURRENT.name}:is(:hover, :active){{background:var(--pv-accent-soft)}}"
    assert tinted in sheet
    assert sheet.index(f".{_ROW_LINK.name}:active{{") < sheet.index(tinted)


def test_a_current_row_needs_a_link() -> None:
    with pytest.raises(MarkupError, match="href"):
        list_row("Title", current=True)


def test_a_row_escapes_its_content() -> None:
    assert "<script>" not in render(list_row(HOSTILE, description=HOSTILE, href="/x"))


def test_a_nav_list_is_a_named_nav_of_links_with_the_current_one_marked() -> None:
    html = render(
        nav_list(
            NavItem(label="Home", href="/", icon="*", badge="3"),
            NavItem(label="About", href="/about"),
            label="Main",
            current="/",
        )
    )
    assert html.startswith('<nav aria-label="Main" class=')
    assert '<ul role="list">' in html
    assert html.count('aria-current="page"') == 1
    assert '<a href="/" aria-current="page" data-side-item="">' in html
    assert 'aria-hidden="true"' in html
    assert ">3</span>" in html


def test_a_nav_list_and_a_row_mark_what_a_collapsed_side_hides() -> None:
    # the item keeps what comes before its label: the icon of a link, the leading content of a row
    html = render(
        nav_list(
            NavItem(label="Home", href="/", icon="*", badge="3"),
            NavSection(title="Admin", items=[NavItem(label="Users", href="/u")]),
            label="Main",
            id="nav",
        )
    )
    assert re.search(
        r'<a href="/" data-side-item=""><span aria-hidden="true" class="pv-\w+">\*</span>'
        r'<span data-side-label="">Home</span><span class="pv-\w+ pv-\w+">3</span></a>',
        html,
    )
    assert '<span id="nav-section-1" data-side-title="" class=' in html
    assert html.count("data-side-item") == html.count("data-side-label") == 2
    row = render(list_row("Title", description="Sub", leading="L", trailing="T"))
    assert row.startswith('<li data-side-item="" class=')
    assert row.index(">L<") < row.index('<span data-side-label="" class=') < row.index("Sub")


def test_the_sections_of_a_nav_list_are_lists_named_by_their_titles() -> None:
    html = render(
        nav_list(
            NavItem(label="Home", href="/"),
            NavSection(title="Admin", items=[NavItem(label="Users", href="/u")]),
            NavSection(title="Docs", items=[NavItem(label="API", href="/a")]),
            label="Main",
            id="nav",
        )
    )
    assert '<span id="nav-section-0"' not in html
    assert '<span id="nav-section-1"' in html
    assert '<ul role="list" aria-labelledby="nav-section-1">' in html
    assert '<ul role="list" aria-labelledby="nav-section-2">' in html
    ids = re.findall(r'id="([^"]*)"', html)
    assert len(ids) == len(set(ids))
    assert "<h2" not in html


def test_a_nav_list_with_sections_needs_an_id() -> None:
    with pytest.raises(MarkupError, match="needs an id"):
        nav_list(NavSection(title="A", items=[]), label="Main")

    assert nav_list(NavItem(label="A", href="/"), label="Main") is not None


def test_a_nav_list_refuses_an_id_a_selector_cannot_use() -> None:
    with pytest.raises(MarkupError):
        nav_list(NavItem(label="A", href="/"), label="Main", id="a b")


def test_a_nav_list_marks_the_current_item_even_in_a_section() -> None:
    html = render(
        nav_list(
            NavItem(label="A", href="/a"),
            NavSection(title="S", items=[NavItem(label="B", href="/b")]),
            label="Main",
            id="n",
            current="/b",
        )
    )
    assert html.count('aria-current="page"') == 1
    assert '<a href="/b" aria-current="page" data-side-item="">' in html


def test_a_nav_list_without_a_current_marks_none() -> None:
    assert "aria-current" not in render(nav_list(NavItem(label="A", href="/a"), label="Main"))


def test_a_nav_list_refuses_a_current_which_is_not_one_item() -> None:
    with pytest.raises(MarkupError, match="0 navigation items"):
        nav_list(NavItem(label="A", href="/a"), label="Main", current="/z")

    with pytest.raises(MarkupError, match="2 navigation items"):
        nav_list(
            NavItem(label="A", href="/a"),
            NavSection(title="S", items=[NavItem(label="B", href="/a")]),
            label="Main",
            id="n",
            current="/a",
        )


def test_a_nav_list_has_two_orientations_and_refuses_others() -> None:
    items = [NavItem(label="A", href="/")]
    vertical = render(nav_list(*items, label="M"))
    horizontal = render(nav_list(*items, label="M", orientation="horizontal"))
    assert vertical != horizontal
    assert "flex-wrap:wrap" in _sheet()
    with pytest.raises(MarkupError, match="orientation"):
        nav_list(*items, label="M", orientation="diagonal")  # pyright: ignore[reportArgumentType]


def test_a_nav_list_escapes_its_labels() -> None:
    html = render(nav_list(NavItem(label=HOSTILE, href="/x"), label=HOSTILE))
    assert "<script>" not in html


def test_steps_mark_done_current_and_upcoming() -> None:
    html = render(steps("Account", "Plan", "Pay", current=1))
    assert html.startswith('<ol role="list" aria-label="Progress"')
    assert html.count('aria-current="step"') == 1
    assert html.count(" (completed)") == 1
    assert html.index("Account") < html.index("(completed)") < html.index("Plan")
    assert html.index('aria-current="step"') < html.index("Pay")


def test_steps_take_the_texts_and_show_a_check_mark_not_colour_alone() -> None:
    html = render(steps("A", "B", current=1, label="Postęp", done_text="ukończono"))
    assert 'aria-label="Postęp"' in html
    assert "(ukończono)" in html
    sheet = _sheet()
    assert "counter(step)" in sheet
    assert "✓" in sheet


def test_steps_refuse_an_index_out_of_range_and_no_steps() -> None:
    for current in (-1, 3):
        with pytest.raises(MarkupError, match="current step"):
            steps("A", "B", current=current)

    # a type checker refuses these; at run time they are a MarkupError too
    for given in (True, "end"):
        with pytest.raises(MarkupError, match="current step"):
            steps("A", "B", current=given)  # pyright: ignore[reportArgumentType]

    with pytest.raises(MarkupError, match="at least one"):
        steps(current=0)


def test_a_finished_process_has_every_step_done() -> None:
    html = render(steps("A", "B", current="finished"))
    assert "aria-current" not in html
    assert html.count(" (completed)") == 2


def test_steps_refuse_a_bool_and_the_index_past_the_last() -> None:
    for current in (True, False, 2):
        with pytest.raises(MarkupError, match="'finished'"):
            steps("A", "B", current=current)


def test_steps_escape_their_labels() -> None:
    assert "<script>" not in render(steps(HOSTILE, current=0, label=HOSTILE, done_text=HOSTILE))


def test_a_nav_item_is_a_32px_row_with_the_ghost_hover_and_the_ring_inside() -> None:
    sheet = _sheet()
    assert "padding:0.5rem;color:var(--pv-text);text-decoration:none" in sheet
    assert "border-radius:var(--pv-radius)" in sheet
    assert " a svg{color:var(--pv-icon)}" in sheet
    assert " a:hover{background:var(--pv-fill-ghost-hover)}" in sheet
    assert " a:focus-visible{outline:2px solid var(--pv-focus);outline-offset:-2px}" in sheet


def test_the_current_nav_item_is_a_bold_accent_fill_without_a_bar() -> None:
    sheet = _sheet()
    assert (
        ' a[aria-current="page"]{font-weight:600;color:var(--pv-accent-fg);'
        "background:var(--pv-accent-soft)}"
    ) in sheet
    assert "border-bottom:3px" not in sheet


def test_the_title_of_a_nav_group_is_small_tertiary_text() -> None:
    sheet = _sheet()
    assert (
        "font-size:0.75rem;line-height:calc(16 / 12);font-weight:500;display:block;"
        "padding:1rem 0.5rem 0.25rem;color:var(--pv-text-tertiary)"
    ) in sheet
    assert "text-transform" not in sheet


def test_a_row_is_hovered_by_the_ghost_fill_and_its_text_follows_the_scale() -> None:
    sheet = _sheet()
    assert ":hover{background:var(--pv-fill-ghost-hover)}" in sheet
    assert "font-size:0.85rem" not in sheet
    assert "font-size:0.8rem" not in sheet


def test_the_badge_of_a_link_is_one_box_a_text_in_a_quiet_tag_an_element_as_it_is() -> None:
    from paive.components import _lists as lists
    from paive.components import ui

    place = lists._NAV_BADGE.name  # pyright: ignore[reportPrivateUsage]
    look = lists._NAV_BADGE_TEXT.name  # pyright: ignore[reportPrivateUsage]
    assert "background" not in lists._NAV_BADGE.css  # pyright: ignore[reportPrivateUsage]
    assert "background" in lists._NAV_BADGE_TEXT.css  # pyright: ignore[reportPrivateUsage]
    for given in ("3", 3):
        html = render(nav_list(NavItem(label="Home", href="/", badge=given), label="Main"))
        assert f'<span class="{place} {look}">3</span>' in html
    for given in (ui.badge("new"), ui.tag("new")):
        html = render(nav_list(NavItem(label="Home", href="/", badge=given), label="Main"))
        assert f'<span class="{place}">{render(given)}</span>' in html
        assert look not in html


def test_a_nav_item_and_a_linked_row_press_in_the_ghost_fill_and_change_by_the_state_motion() -> (
    None
):
    sheet = _sheet()
    assert f"transition:{STATE_MOTION}" in sheet
    assert sheet.count(":active{background:var(--pv-fill-ghost-pressed)}") == 2
