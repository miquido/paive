import re
from collections.abc import Sequence

import pytest
from haiway import ValidationError, ctx

from paive._hooks import SCROLL_CUE
from paive.components import (
    LOAD_MORE,
    SHOW,
    STYLES,
    TABS,
    Crumb,
    IconName,
    LazyTab,
    NavTab,
    Tab,
    Target,
    ui,
)
from paive.components._base import MARK_ACCENT, NEUTRAL_EDGE
from paive.components._buttons import _BUTTON_BLOCK, _BUTTON_VARIANTS
from paive.components._layout import button_group, scroll_area
from paive.components._navigation import breadcrumbs, load_more, tabs
from paive.formatting import Formats
from paive.markup import MarkupError, render
from tests._client import client_source
from tests._helpers import compact

HOSTILE = '"><script>alert(1)</script>'


def _items() -> Sequence[Tab | LazyTab]:
    return [
        Tab(key="one", label="One", content="first"),
        Tab(key="two", label="Two", content="second"),
        LazyTab(key="three", label="Three", endpoint="/three"),
    ]


def test_tabs_wire_each_tab_to_its_panel() -> None:
    html = render(tabs(*_items(), label="Sections", id="sec"))
    assert 'role="tablist" aria-label="Sections"' in html
    for key in ("one", "two", "three"):
        assert f'id="sec-tab-{key}"' in html
        assert f'aria-controls="sec-panel-{key}"' in html
        assert f'id="sec-panel-{key}" aria-labelledby="sec-tab-{key}"' in html
    assert html.count('role="tabpanel"') == 3
    assert html.count('role="tab"') == 3
    assert f"data-{TABS}" in html


def test_the_first_tab_is_selected_by_default_and_is_the_only_one_in_the_tab_order() -> None:
    html = render(tabs(*_items(), label="x", id="sec"))
    assert html.count('aria-selected="true"') == 1
    assert 'aria-selected="true" tabindex="0"' in html
    assert html.count('tabindex="-1"') == 2
    # only the selected panel is shown - without the script too
    assert html.count(" hidden") == 2
    assert 'id="sec-panel-one" aria-labelledby="sec-tab-one" tabindex="0" class="' in html


def test_the_current_key_picks_the_tab_and_the_panel_to_show() -> None:
    html = render(tabs(*_items(), label="x", id="sec", current="two"))
    assert 'id="sec-tab-two" aria-controls="sec-panel-two" aria-selected="true"' in html
    assert 'id="sec-panel-two" aria-labelledby="sec-tab-two" tabindex="0" class="' in html
    assert 'id="sec-panel-one" aria-labelledby="sec-tab-one" tabindex="0" hidden' in html


def test_a_lazy_panel_loads_when_shown_or_at_once_when_selected() -> None:
    lazy = render(tabs(*_items(), label="x", id="sec"))
    assert f'hx-get="/three" hx-trigger="{SHOW} once"' in lazy
    assert 'role="status"' in lazy
    assert "Loading…" in lazy
    selected = render(tabs(*_items(), label="x", id="sec", current="three"))
    assert 'hx-get="/three" hx-trigger="load"' in selected
    assert "hx-get" not in render(tabs(*_items()[:2], label="x", id="sec"))


def test_a_lazy_panel_shows_its_content_as_the_placeholder_and_the_loading_text_is_given() -> None:
    items = [
        LazyTab(key="a", label="A", endpoint="/a", placeholder="wait"),
        LazyTab(key="b", label="B", endpoint="/b"),
    ]
    html = render(tabs(*items, label="x", id="sec", loading="Ładowanie"))
    assert "wait" in html
    assert "Ładowanie" in html
    assert "Loading" not in html


def test_tabs_refuse_what_cannot_be_wired() -> None:
    with pytest.raises(MarkupError):
        tabs(label="x", id="sec")
    with pytest.raises(MarkupError):
        tabs(*_items(), Tab(key="one", label="Again", content=None), label="x", id="sec")
    with pytest.raises(MarkupError):
        tabs(*_items(), label="x", id="sec", current="missing")
    with pytest.raises(MarkupError):
        tabs(*_items(), label="x", id="has space")
    with pytest.raises(MarkupError):
        tabs(*_items(), label="x", id="")


def test_a_tab_key_is_an_identifier() -> None:
    for key in ("", "a b", HOSTILE):
        with pytest.raises((ValueError, ValidationError)):
            Tab(key=key, label="x", content=None)


def test_tabs_escape_hostile_text() -> None:
    html = render(tabs(Tab(key="a", label=HOSTILE, content=HOSTILE), label=HOSTILE, id="sec"))
    assert "<script>" not in html


def test_the_tab_hook_is_the_one_the_client_script_reads() -> None:
    assert SHOW == "pv:show"


def _counted(count: int | None, icon: IconName | None = None) -> Sequence[str]:
    # one tab of each kind which can have a count
    return [
        render(
            tabs(Tab(key="a", label="Open", content="x", count=count, icon=icon), label="T", id="t")
        ),
        render(
            tabs(
                LazyTab(key="a", label="Open", endpoint="/a", count=count, icon=icon),
                label="T",
                id="t",
            )
        ),
        render(
            ui.nav_tabs(
                NavTab(label="Open", endpoint="/a", count=count, icon=icon),
                current="/a",
                target=Target(id="p"),
                label="T",
            )
        ),
    ]


def test_the_count_of_a_tab_is_a_badge_after_its_label_and_a_space() -> None:
    for html in _counted(12):
        assert re.search(
            r'<span data-label="Open" class="[^"]+">Open</span> <span class="[^"]+">12</span>', html
        )
        # the hidden copy which reserves the selected width is of the label, not of the tab
        assert html.count("data-label") == 1
        assert re.search(r"<button[^>]*data-label", html) is None


def test_a_count_follows_the_icon_and_the_label_in_one_row() -> None:
    for html in _counted(3, icon="home"):
        assert re.search(
            r'<span class="[^"]+"><svg .*?</svg><span data-label="Open" class="[^"]+">Open</span> '
            r'<span class="[^"]+">3</span></span></button>',
            html,
        )


def test_a_count_of_zero_is_shown() -> None:
    for html in _counted(0):
        assert ">0</span>" in html


@pytest.mark.asyncio
async def test_a_count_is_written_in_the_formats_of_the_context() -> None:
    async with ctx.scope("counts", Formats(decimal_mark=",", group_mark=".")):
        for html in _counted(12345):
            assert ">12.345</span>" in html


def test_a_tab_without_a_count_holds_its_label_alone() -> None:
    for html in _counted(None):
        assert re.search(r'<button[^>]* data-label="Open" class="[^"]+">Open</button>', html)


def test_a_negative_count_is_refused() -> None:
    with pytest.raises(ValidationError, match="cannot be negative"):
        Tab(key="a", label="A", content="x", count=-1)

    with pytest.raises(ValidationError, match="cannot be negative"):
        LazyTab(key="a", label="A", endpoint="/a", count=-1)

    with pytest.raises(ValidationError, match="cannot be negative"):
        NavTab(label="A", endpoint="/a", count=-1)


def test_breadcrumbs_mark_the_current_page_and_link_the_path() -> None:
    html = render(
        breadcrumbs(
            Crumb(label="Home", href="/"),
            Crumb(label="Docs", href="/docs"),
            Crumb(label="Page", href=None),
        )
    )
    assert html.startswith('<nav aria-label="Breadcrumb"><ol')
    assert html.count("<li") == 3
    assert html.count("<a ") == 2
    assert '<span aria-current="page">Page</span>' in html
    assert html.count('aria-current="page"') == 1
    assert 'aria-label="Ścieżka"' in render(
        breadcrumbs(Crumb(label="A", href=None), label="Ścieżka")
    )


def test_the_address_of_the_current_page_is_not_a_link() -> None:
    html = render(breadcrumbs(Crumb(label="Home", href="/"), Crumb(label="Page", href="/page")))
    assert html.count("<a ") == 1
    assert "/page" not in html


def test_breadcrumbs_refuse_a_missing_address_or_no_items() -> None:
    with pytest.raises(MarkupError):
        breadcrumbs()
    with pytest.raises(MarkupError):
        breadcrumbs(Crumb(label="Home", href=None), Crumb(label="Page", href=None))


def test_breadcrumbs_escape_hostile_text() -> None:
    html = render(
        breadcrumbs(
            Crumb(label=HOSTILE, href='/"><x'), Crumb(label=HOSTILE, href=None), label=HOSTILE
        )
    )
    assert "<script>" not in html


def test_the_separator_of_the_crumbs_is_hidden_from_assistive_technology() -> None:
    sheet = STYLES.stylesheet()
    assert 'content:"/" / ""' in sheet.replace("content: ", "content:")


def test_load_more_is_a_button_loading_by_click_and_by_scrolling() -> None:
    html = render(load_more(endpoint="/items?after=3"))
    assert html.startswith("<div><button")
    assert 'hx-get="/items?after=3"' in html
    assert 'hx-trigger="click, intersect once"' in html
    assert 'hx-swap="outerHTML"' in html
    assert 'hx-sync="this:drop"' in html
    assert f"data-{LOAD_MORE}" in html
    assert ">Load more</button>" in html


def test_load_more_without_auto_loads_on_click_only() -> None:
    html = render(load_more(endpoint="/x", label="Więcej", auto=False))
    assert 'hx-trigger="click"' in html
    assert "intersect" not in html
    assert ">Więcej</button>" in html


def test_a_scroll_area_is_a_named_focusable_region() -> None:
    html = render(scroll_area("x", label="Log"))
    assert 'role="region" aria-label="Log" tabindex="0"' in html
    sheet = STYLES.stylesheet()
    for declaration in ("overscroll-behavior:contain", "scrollbar-gutter:stable", "max-height"):
        assert declaration in sheet.replace(": ", ":")


def test_a_scroll_area_refuses_an_unknown_height() -> None:
    with pytest.raises(MarkupError):
        scroll_area("x", label="Log", height="huge")  # pyright: ignore[reportArgumentType]


def test_a_button_group_is_a_named_group() -> None:
    html = render(button_group("a", "b", label=HOSTILE))
    assert 'role="group"' in html
    assert "<script>" not in html


def test_every_component_is_in_the_namespace() -> None:
    for name in ("tabs", "menu", "breadcrumbs", "load_more", "scroll_area", "button_group"):
        assert callable(getattr(ui, name))


def test_a_tab_has_content_and_a_lazy_tab_has_an_address_and_never_both() -> None:
    with pytest.raises((TypeError, ValidationError)):
        Tab(key="a", label="A")  # pyright: ignore[reportCallIssue]
    with pytest.raises((TypeError, ValidationError)):
        LazyTab(key="a", label="A")  # pyright: ignore[reportCallIssue]
    html = render(tabs(Tab(key="a", label="A", content="body"), label="x", id="t"))
    assert "hx-get" not in html
    assert "body" in html


def test_load_more_is_wrapped_in_the_element_the_list_allows_and_replaces_it() -> None:
    div = render(load_more(endpoint="/x"))
    assert div.startswith("<div><button")
    assert 'hx-target="closest div"' in div
    item = render(load_more(endpoint="/x", container="li"))
    assert item.startswith("<li><button")
    assert 'hx-target="closest li"' in item
    row = render(load_more(endpoint="/x", container="tr", columns=3))
    assert row.startswith('<tr><td colspan="3"><button')
    assert 'hx-target="closest tr"' in row
    for html in (div, item, row):
        assert 'hx-swap="outerHTML"' in html


def test_load_more_refuses_an_unknown_wrapper_and_no_columns() -> None:
    with pytest.raises(MarkupError):
        load_more(endpoint="/x", container="span")  # pyright: ignore[reportArgumentType]
    with pytest.raises(MarkupError):
        load_more(endpoint="/x", container="tr", columns=0)


def test_the_client_script_reveals_the_tab_of_a_control_in_a_hidden_panel() -> None:
    script = client_source()
    assert "[role=tabpanel][hidden]" in script


def test_nav_tabs_take_nav_tab_items_and_the_target_as_a_text_or_a_target() -> None:
    from paive.components import NavTab, Target

    items = [NavTab(label="A", endpoint="/a"), NavTab(label="B", endpoint="/b")]
    html = render(ui.nav_tabs(*items, current="/b", target=Target(id="p"), label="T"))
    with pytest.raises(AttributeError):
        ui.nav_tabs(*items, current="/b", target="p", label="T")  # pyright: ignore[reportArgumentType]

    assert 'hx-get="/a"' in html
    assert 'id="p-tab-1" aria-current="true"' in html
    with pytest.raises(MarkupError):
        ui.nav_tabs(*items, current="/x", target=Target(id="p"), label="T")

    with pytest.raises(ValidationError):
        Target(id="a b")


def test_nav_tabs_push_the_address_of_a_tab_only_when_it_has_a_push_url() -> None:
    from paive.components import NavTab, Target

    items = [
        NavTab(label="A", endpoint="/a"),
        NavTab(label="B", endpoint="/b", push_url="/page?tab=b"),
    ]
    html = render(ui.nav_tabs(*items, current="/a", target=Target(id="p"), label="T"))
    assert html.count("hx-push-url") == 1
    assert 'hx-push-url="/page?tab=b"' in html

    # current is matched by the address of the page as well as by the endpoint
    by_page = render(ui.nav_tabs(*items, current="/page?tab=b", target=Target(id="p"), label="T"))
    assert 'id="p-tab-1" aria-current="true"' in by_page
    assert by_page.count("aria-current") == 1
    with pytest.raises(MarkupError):
        ui.nav_tabs(*items, current="/page?tab=c", target=Target(id="p"), label="T")


def test_a_crumb_needs_an_address_unless_it_is_the_last() -> None:
    assert Crumb(label="Page").href is None
    html = render(breadcrumbs(Crumb(label="Home", href="/"), Crumb(label="Page")))
    assert html.count("<a ") == 1


def test_the_id_of_tabs_is_a_text_or_a_target_checked_by_the_one_rule() -> None:
    from paive.components import Target

    items = [Tab(key="a", label="A", content="x")]
    assert render(tabs(*items, label="T", id=Target(id="t"))) == render(
        tabs(*items, label="T", id="t")
    )
    for bad in ("1a", "a.b", "a b"):
        with pytest.raises(MarkupError):
            tabs(*items, label="T", id=bad)

    with pytest.raises(ValidationError):
        Tab(key="a.b", label="A", content="x")


def test_the_buttons_of_the_pagination_are_named_by_labels() -> None:
    from paive.components import Paging

    html = render(
        ui.pagination(
            Paging(total=25, per_page=10, number=2),
            endpoint="items",
            target="#l",
            previous_label="Wstecz",
            next_label="Dalej",
        )
    )
    assert ">Wstecz<" in html
    assert ">Dalej<" in html
    with pytest.raises(TypeError):
        ui.pagination(Paging(total=25, per_page=10), endpoint="i", target="#l", previous="x")  # pyright: ignore[reportCallIssue]


def test_the_buttons_of_the_pagination_have_ids_derived_from_the_target() -> None:
    from paive.components import Paging

    def shown(number: int, target: str | Target) -> str:
        paging = Paging(total=30, per_page=10, number=number)
        return render(ui.pagination(paging, endpoint="items", target=target))

    middle = shown(2, Target(id="list"))
    assert middle.count('id="list-previous"') == 1
    assert middle.count('id="list-next"') == 1
    # a selector of an id says the same; the disabled button of the end keeps its id, so the page
    # which replaces the one used has the same two
    assert shown(1, "#list").count('id="list-previous"') == 1
    assert '<button id="list-next" type="button" disabled' in shown(3, "#list")
    # another selector names no id to derive them from
    for target in (".list", "#a b", "closest div"):
        assert " id=" not in shown(2, target)


def test_two_paginations_of_one_target_share_ids_and_the_page_refuses_them() -> None:
    from paive.components import Paging
    from paive.markup import htmx

    paging = Paging(total=30, per_page=10, number=2)
    both = htmx.fragment(
        ui.pagination(paging, endpoint="items", target=Target(id="list")),
        ui.pagination(paging, endpoint="items", target=Target(id="list")),
    )
    # the ids are derived from the target, so a second pagination of it repeats them: an own id,
    # or a selector which is not an id, is the way to have two
    with pytest.raises(MarkupError, match="list-previous"):
        render(both)

    other = htmx.fragment(
        ui.pagination(paging, endpoint="items", target=Target(id="list")),
        ui.pagination(paging, endpoint="items", target="closest div"),
    )
    assert render(other).count('id="list-next"') == 1


def test_two_paginations_of_one_target_render_with_ids_of_their_own() -> None:
    from paive.components import Paging
    from paive.markup import htmx

    paging = Paging(total=30, per_page=10, number=2)
    html = render(
        htmx.fragment(
            ui.pagination(paging, endpoint="items", target=Target(id="list"), id="pages-above"),
            ui.pagination(paging, endpoint="items", target="#list", id=Target(id="pages-below")),
        )
    )
    for own in ("pages-above", "pages-below"):
        assert html.count(f'id="{own}"') == 1
        assert html.count(f'id="{own}-previous"') == 1
        assert html.count(f'id="{own}-next"') == 1

    assert html.count('hx-target="#list"') == 4
    assert 'id="list-' not in html
    assert '<nav id="pages-above" aria-label="Pagination"' in html


def test_the_own_id_of_a_pagination_names_its_buttons_whatever_the_target_is() -> None:
    from paive.components import Paging

    paging = Paging(total=30, per_page=10, number=1)
    html = render(ui.pagination(paging, endpoint="items", target=".list", id="pager"))
    assert '<button id="pager-previous" type="button" disabled' in html
    assert 'id="pager-next"' in html
    with pytest.raises(MarkupError, match="Pagination id"):
        ui.pagination(paging, endpoint="items", target="#list", id="a b")


def test_the_stubs_of_paging_are_documented() -> None:
    from paive.components import Paging

    for member in (Paging.__init__, Paging.count, Paging.previous, Paging.next):
        assert member.__doc__ is not None
        assert len(member.__doc__) > 60


def test_pagination_and_load_more_take_their_endpoint_by_keyword() -> None:
    from paive.components import Paging

    with pytest.raises(TypeError):
        ui.pagination(Paging(total=25, per_page=10), "items", target="#l")  # pyright: ignore[reportCallIssue]

    with pytest.raises(TypeError):
        ui.load_more("items")  # pyright: ignore[reportCallIssue]

    assert 'hx-get="items"' in render(ui.load_more(endpoint="items"))


def test_a_tab_has_its_indicator_states_and_the_ring_inside() -> None:
    sheet = compact(STYLES)
    assert "padding:0.5rem 0.75rem;" in sheet
    assert "border-bottom:2px solid transparent" in sheet
    # hover and pressed darken the indicator, the selected tab keeps the accent after them
    assert (f":hover{{color:var(--pv-text);border-bottom-color:{NEUTRAL_EDGE}}}") in sheet
    assert ":active{border-bottom-color:var(--pv-border-strong)}" in sheet
    assert ":focus-visible{outline:2px solid var(--pv-focus);outline-offset:-2px}" in sheet
    selected = f"{{color:var(--pv-text);border-bottom-color:{MARK_ACCENT};font-weight:500}}"
    assert f'[aria-selected="true"]{selected}' in sheet
    assert f'[aria-current="true"]{selected}' in sheet
    assert sheet.index(":active{") < sheet.index('[aria-selected="true"]')


def test_a_tab_reserves_the_width_of_its_label_in_the_selected_weight() -> None:
    html = render(tabs(*_items(), label="L", id="t"))
    assert html.count('data-label="One"') == 1
    assert 'data-label="Two"' in html
    nav = render(
        ui.nav_tabs(
            NavTab(label="Alpha", endpoint="/a"),
            current="/a",
            target=Target(id="panel"),
            label="N",
        )
    )
    assert 'data-label="Alpha"' in nav
    sheet = compact(STYLES)
    assert 'content:attr(data-label) / ""' in sheet
    assert "visibility:hidden;font-weight:500" in sheet


def test_the_separator_of_the_crumbs_is_disabled_grey_and_the_links_underline_on_hover() -> None:
    sheet = compact(STYLES)
    # 6px on each side: its own margin from the item before it, the gap of the list after it
    separator = 'content:"/" / "";margin-inline-start:0.375rem;color:var(--pv-text-disabled)'
    assert f"::after{{{separator}}}" in sheet
    assert "gap:0.375rem;padding:0;margin:0;list-style:none" in sheet
    assert " > a{color:var(--pv-muted);text-decoration:none}" in sheet
    assert " > a:hover{text-decoration:underline}" in sheet


def test_the_pagination_buttons_have_chevrons_outside_the_labels() -> None:
    from paive.components import Paging

    html = render(ui.pagination(Paging(total=30, per_page=10, number=2), endpoint="i", target="#l"))
    left, right = "15,5 8,12 15,19", "9,5 16,12 9,19"
    assert html.index(left) < html.index(">Previous<") < html.index(">Next<")
    assert html.index(">Next<") < html.index(right)
    assert html.count("<svg") == 2
    # the end of the pages is a disabled button, with its chevron still
    first = render(ui.pagination(Paging(total=30, per_page=10), endpoint="i", target="#l"))
    assert first.count("<svg") == 2
    assert "disabled" in first


def test_the_status_of_the_pagination_is_small_muted_tabular_text() -> None:
    sheet = compact(STYLES)
    assert (
        "font-size:0.75rem;line-height:calc(16 / 12);font-weight:400;"
        "color:var(--pv-muted);font-variant-numeric:tabular-nums" in sheet
    )


def test_load_more_is_a_full_width_secondary_button() -> None:
    html = render(load_more(endpoint="/more"))
    assert _BUTTON_BLOCK.name in html
    assert _BUTTON_VARIANTS["secondary"].name in html
    assert _BUTTON_VARIANTS["ghost"].name not in html


def _path(count: int, **kwargs: object) -> str:
    crumbs = [Crumb(label=f"L{index}", href=f"/l{index}") for index in range(count - 1)]
    return render(breadcrumbs(*crumbs, Crumb(label="Here"), **kwargs))  # pyright: ignore[reportArgumentType]


def test_up_to_four_crumbs_are_all_shown_with_or_without_an_id() -> None:
    four = _path(4)
    assert four.count("<li") == 4
    assert "menu" not in four
    assert "<button" not in four
    assert "id=" not in four
    named = _path(4, id="bc")
    assert named == four.replace("<nav ", '<nav id="bc" ', 1)


def test_over_four_crumbs_the_middle_ones_fold_into_a_menu_of_links() -> None:
    html = _path(6, id="bc")
    # the first, the menu, the one before the current page and the page
    assert html.count("<li") == 4
    assert html.index(">L0</a>") < html.index('id="bc-more-button"') < html.index('id="bc-more"')
    assert html.index('id="bc-more"') < html.index(">L4</a>") < html.index(">Here</span>")
    menu_html = html[html.index('id="bc-more" role="menu"') : html.index(">L4</a>")]
    # the folded ones keep their order, as the entries of the menu
    assert (
        menu_html.index('href="/l1"')
        < menu_html.index('href="/l2"')
        < menu_html.index('href="/l3"')
    )
    assert menu_html.count('role="menuitem"') == 3
    assert html.count('href="/l1"') == 1
    assert 'href="/l0"' in html
    assert 'href="/l4"' in html
    assert '<span aria-current="page">Here</span>' in html


def test_five_crumbs_fold_the_two_between_the_first_and_the_last_two() -> None:
    html = _path(5, id="bc")
    assert html.count('role="menuitem"') == 2
    assert 'role="menuitem" tabindex="-1" class="' in html
    assert ">L1</a>" in html
    assert ">L2</a>" in html
    assert ">L3</a>" in html
    # L1 and L2 are in the menu, L3 and the page are shown
    assert html.index(">L2</a>") < html.index(">L3</a>")
    assert html.count("<li") == 4


def test_the_menu_of_the_folded_crumbs_has_ids_derived_from_the_one_of_the_breadcrumbs() -> None:
    html = _path(5, id=Target(id="trail"))
    assert html.startswith('<nav id="trail" aria-label="Breadcrumb">')
    assert 'id="trail-more-button"' in html
    assert 'commandfor="trail-more"' in html
    assert 'id="trail-more" role="menu" aria-labelledby="trail-more-button"' in html


def test_over_four_crumbs_without_an_id_are_all_shown() -> None:
    html = _path(6)
    assert "<nav " in html
    assert ' id="' not in html
    assert 'role="menu"' not in html
    assert html.count("<li") == 6
    for number in range(5):
        assert f">L{number}</a>" in html
    assert ">Here</span>" in html

    with pytest.raises(MarkupError, match="Breadcrumbs id"):
        _path(5, id="a b")

    with pytest.raises(MarkupError, match="Breadcrumbs id"):
        _path(2, id="a b")


def test_the_button_of_the_folded_crumbs_is_a_named_small_ghost_icon_button() -> None:
    html = _path(5, id="bc")
    assert 'aria-label="Show hidden levels" title="Show hidden levels"' in html
    assert html.count("<svg") == 1
    assert 'aria-hidden="true"' in html
    named = _path(5, id="bc", more_label="Pokaż ukryte")
    assert 'aria-label="Pokaż ukryte" title="Pokaż ukryte"' in named
    with pytest.raises(MarkupError, match="more button"):
        _path(5, id="bc", more_label=" ")

    sheet = compact(STYLES)
    assert "padding:0;min-width:1.5rem;min-height:1.5rem;border-color:transparent" in sheet
    assert _BUTTON_VARIANTS["ghost"].name in html


def test_the_text_of_the_more_button_is_a_field_of_texts() -> None:
    from haiway import ctx

    from paive.texts import Texts

    async def render_with() -> str:
        async with ctx.scope("t", Texts(breadcrumbs_more_label="Więcej")):
            return _path(5, id="bc")

    import asyncio

    assert 'aria-label="Więcej"' in asyncio.run(render_with())


def test_a_tab_has_no_icon_unless_one_is_given() -> None:
    plain = render(tabs(*_items(), label="L", id="t"))
    assert "<svg" not in plain
    assert "<span" not in plain
    assert ">One</button>" in plain


def test_each_kind_of_tab_writes_its_icon_before_the_label() -> None:
    html = render(
        tabs(
            Tab(key="a", label="Alpha", content="x", icon="search"),
            LazyTab(key="b", label="Beta", endpoint="/b", icon="more"),
            label="L",
            id="t",
        )
    )
    assert html.count("<svg") == 2
    for label in ("Alpha", "Beta"):
        assert html.index("<svg", html.index(f'data-label="{label}"')) < html.index(
            f"{label}</span>"
        )

    nav = render(
        ui.nav_tabs(
            NavTab(label="Gamma", endpoint="/g", icon="search"),
            NavTab(label="Delta", endpoint="/d"),
            current="/g",
            target=Target(id="p"),
            label="N",
        )
    )
    assert nav.count("<svg") == 1
    assert nav.index("<svg") < nav.index("Gamma</span>")
    assert ">Delta</button>" in nav


def test_the_icon_of_a_tab_is_decorative_and_1rem() -> None:
    html = render(tabs(Tab(key="a", label="A", content="x", icon="search"), label="L", id="t"))
    assert 'aria-hidden="true"' in html
    assert 'role="img"' not in html
    sheet = compact(STYLES)
    assert "width:1rem;height:1rem" in sheet
    # the icon and the label are a row with the gap of a tab
    assert "display:inline-flex;align-items:center;gap:0.5rem" in sheet


def test_the_icon_of_a_tab_is_the_icon_colour_and_the_text_colour_under_the_pointer_or_chosen() -> (
    None
):
    sheet = compact(STYLES)
    assert " svg{color:var(--pv-icon)}" in sheet
    for state in (":hover", '[aria-current="true"]', '[aria-selected="true"]'):
        assert f"{state} svg{{color:var(--pv-text)}}" in sheet


def test_a_tab_with_an_icon_still_reserves_the_width_of_its_bold_label_and_the_icon() -> None:
    html = render(tabs(Tab(key="a", label="Alpha", content="x", icon="search"), label="L", id="t"))
    assert 'data-label="Alpha"' in html
    sheet = compact(STYLES)
    assert 'content:attr(data-label) / ""' in sheet
    # the hidden copy is as wide as the icon (1rem) and the gap (0.5rem) before it, too
    assert "::after{padding-inline-start:1.5rem}" in sheet


def test_an_unknown_icon_of_a_tab_is_refused() -> None:
    with pytest.raises(ValidationError):
        Tab(key="a", label="A", content=None, icon="nope")  # pyright: ignore[reportArgumentType]


def test_a_small_tab_is_26_pixels_high_with_12_pixel_text() -> None:
    from paive.components._navigation import _TAB, _TAB_SIZES

    small = _TAB_SIZES["small"]
    assert small is not None
    assert _TAB_SIZES["medium"] is None
    # 4px above and below the label and the 2px indicator, in the line of 16px
    assert "padding:0.25rem 0.5rem" in small.css
    assert "font-size:0.75rem" in small.css
    assert "line-height:calc(16 / 12)" in small.css
    assert "padding:0.5rem 0.75rem" in _TAB.css
    assert "font-size:0.875rem" in _TAB.css


def test_a_tab_has_the_style_of_its_size_and_size_is_a_keyword() -> None:
    items = [NavTab(label="A", endpoint="/a", icon="home"), NavTab(label="B", endpoint="/b")]
    target = Target(id="p")
    medium = render(ui.nav_tabs(*items, current="/a", target=target, label="T"))
    small = render(ui.nav_tabs(*items, current="/a", target=target, label="T", size="small"))
    assert small != medium
    assert medium == render(
        ui.nav_tabs(*items, current="/a", target=target, label="T", size="medium")
    )
    in_page = render(tabs(*_items(), label="x", id="sec"))
    assert in_page != render(tabs(*_items(), label="x", id="sec", size="small"))
    with pytest.raises(TypeError):
        ui.tabs(*_items(), "x", "sec", None, None, "small")  # pyright: ignore[reportCallIssue]
    with pytest.raises(MarkupError):
        tabs(*_items(), label="x", id="sec", size="large")  # pyright: ignore[reportArgumentType]


def test_a_list_of_tabs_stays_on_one_line_and_scrolls() -> None:
    lists = (
        ui.tabs(*_items(), label="Order", id="order"),
        ui.nav_tabs(NavTab(label="One", endpoint="/one"), target=Target(id="panel"), label="Order"),
    )
    for written in lists:
        assert f"data-{SCROLL_CUE}" in render(written)
    css = STYLES.stylesheet()
    assert re.search(r"\{[^}]*overflow-x:auto;[^}]*scroll-padding-inline:1\.5rem", css)
