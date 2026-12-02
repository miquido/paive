from collections.abc import Sequence

import pytest
from haiway import ValidationError

from paive.components import LOAD_MORE, SHOW, STYLES, TABS, Crumb, LazyTab, Tab, Target, ui
from paive.components._layout import button_group, scroll_area
from paive.components._navigation import breadcrumbs, load_more, tabs
from paive.markup import MarkupError, render
from tests._client import client_source

HOSTILE = '"><script>alert(1)</script>'


def _items() -> Sequence[Tab | LazyTab]:
    return [
        Tab(key="one", label="One", content="first"),
        Tab(key="two", label="Two", content="second"),
        LazyTab(key="three", label="Three", endpoint="/three"),
    ]


def test_tabs_wire_each_tab_to_its_panel() -> None:
    html = render(tabs(_items(), label="Sections", id="sec"))
    assert 'role="tablist" aria-label="Sections"' in html
    for key in ("one", "two", "three"):
        assert f'id="sec-tab-{key}"' in html
        assert f'aria-controls="sec-panel-{key}"' in html
        assert f'id="sec-panel-{key}" aria-labelledby="sec-tab-{key}"' in html
    assert html.count('role="tabpanel"') == 3
    assert html.count('role="tab"') == 3
    assert f"data-{TABS}" in html


def test_the_first_tab_is_selected_by_default_and_is_the_only_one_in_the_tab_order() -> None:
    html = render(tabs(_items(), label="x", id="sec"))
    assert html.count('aria-selected="true"') == 1
    assert 'aria-selected="true" tabindex="0"' in html
    assert html.count('tabindex="-1"') == 2
    # only the selected panel is shown - without the script too
    assert html.count(" hidden") == 2
    assert 'id="sec-panel-one" aria-labelledby="sec-tab-one" tabindex="0" class="' in html


def test_the_selected_key_picks_the_tab_and_the_panel_to_show() -> None:
    html = render(tabs(_items(), label="x", id="sec", selected="two"))
    assert 'id="sec-tab-two" aria-controls="sec-panel-two" aria-selected="true"' in html
    assert 'id="sec-panel-two" aria-labelledby="sec-tab-two" tabindex="0" class="' in html
    assert 'id="sec-panel-one" aria-labelledby="sec-tab-one" tabindex="0" hidden' in html


def test_a_lazy_panel_loads_when_shown_or_at_once_when_selected() -> None:
    lazy = render(tabs(_items(), label="x", id="sec"))
    assert f'hx-get="/three" hx-trigger="{SHOW} once"' in lazy
    assert 'role="status"' in lazy
    assert "Loading…" in lazy
    selected = render(tabs(_items(), label="x", id="sec", selected="three"))
    assert 'hx-get="/three" hx-trigger="load"' in selected
    assert "hx-get" not in render(tabs(_items()[:2], label="x", id="sec"))


def test_a_lazy_panel_shows_its_content_as_the_placeholder_and_the_loading_text_is_given() -> None:
    items = [
        LazyTab(key="a", label="A", endpoint="/a", placeholder="wait"),
        LazyTab(key="b", label="B", endpoint="/b"),
    ]
    html = render(tabs(items, label="x", id="sec", loading="Ładowanie"))
    assert "wait" in html
    assert "Ładowanie" in html
    assert "Loading" not in html


def test_tabs_refuse_what_cannot_be_wired() -> None:
    with pytest.raises(MarkupError):
        tabs([], label="x", id="sec")
    with pytest.raises(MarkupError):
        tabs([*_items(), Tab(key="one", label="Again", content=None)], label="x", id="sec")
    with pytest.raises(MarkupError):
        tabs(_items(), label="x", id="sec", selected="missing")
    with pytest.raises(MarkupError):
        tabs(_items(), label="x", id="has space")
    with pytest.raises(MarkupError):
        tabs(_items(), label="x", id="")


def test_a_tab_key_is_an_identifier() -> None:
    for key in ("", "a b", HOSTILE):
        with pytest.raises((ValueError, ValidationError)):
            Tab(key=key, label="x", content=None)


def test_tabs_escape_hostile_text() -> None:
    html = render(tabs([Tab(key="a", label=HOSTILE, content=HOSTILE)], label=HOSTILE, id="sec"))
    assert "<script>" not in html


def test_the_tab_hook_is_the_one_the_client_script_reads() -> None:
    script = client_source()
    assert f"[data-{TABS}]" in script
    assert f'"{SHOW}"' in script
    assert SHOW == "pv:show"


def test_breadcrumbs_mark_the_current_page_and_link_the_path() -> None:
    html = render(
        breadcrumbs(
            [
                Crumb(label="Home", href="/"),
                Crumb(label="Docs", href="/docs"),
                Crumb(label="Page", href=None),
            ]
        )
    )
    assert html.startswith('<nav aria-label="Breadcrumb"><ol')
    assert html.count("<li") == 3
    assert html.count("<a ") == 2
    assert '<span aria-current="page">Page</span>' in html
    assert html.count('aria-current="page"') == 1
    assert 'aria-label="Ścieżka"' in render(
        breadcrumbs([Crumb(label="A", href=None)], label="Ścieżka")
    )


def test_the_address_of_the_current_page_is_not_a_link() -> None:
    html = render(breadcrumbs([Crumb(label="Home", href="/"), Crumb(label="Page", href="/page")]))
    assert html.count("<a ") == 1
    assert "/page" not in html


def test_breadcrumbs_refuse_a_missing_address_or_no_items() -> None:
    with pytest.raises(MarkupError):
        breadcrumbs([])
    with pytest.raises(MarkupError):
        breadcrumbs([Crumb(label="Home", href=None), Crumb(label="Page", href=None)])


def test_breadcrumbs_escape_hostile_text() -> None:
    html = render(
        breadcrumbs(
            [Crumb(label=HOSTILE, href='/"><x'), Crumb(label=HOSTILE, href=None)], label=HOSTILE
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


def test_the_load_more_hook_is_the_one_the_client_script_reads() -> None:
    assert f"[data-{LOAD_MORE}]" in client_source()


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
    html = render(tabs([Tab(key="a", label="A", content="body")], label="x", id="t"))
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
    html = render(ui.nav_tabs(items, current="/b", target=Target(id="p"), label="T"))
    with pytest.raises(AttributeError):
        ui.nav_tabs(items, current="/b", target="p", label="T")  # pyright: ignore[reportArgumentType]

    assert 'hx-get="/a"' in html
    assert 'id="p-tab-1" aria-current="true"' in html
    with pytest.raises(MarkupError):
        ui.nav_tabs(items, current="/x", target=Target(id="p"), label="T")

    with pytest.raises(ValidationError):
        Target(id="a b")


def test_nav_tabs_push_the_address_of_a_tab_only_when_it_has_a_push_url() -> None:
    from paive.components import NavTab, Target

    items = [
        NavTab(label="A", endpoint="/a"),
        NavTab(label="B", endpoint="/b", push_url="/page?tab=b"),
    ]
    html = render(ui.nav_tabs(items, current="/a", target=Target(id="p"), label="T"))
    assert html.count("hx-push-url") == 1
    assert 'hx-push-url="/page?tab=b"' in html

    # current is matched by the address of the page as well as by the endpoint
    by_page = render(ui.nav_tabs(items, current="/page?tab=b", target=Target(id="p"), label="T"))
    assert 'id="p-tab-1" aria-current="true"' in by_page
    assert by_page.count("aria-current") == 1
    with pytest.raises(MarkupError):
        ui.nav_tabs(items, current="/page?tab=c", target=Target(id="p"), label="T")


def test_a_crumb_needs_an_address_unless_it_is_the_last() -> None:
    assert Crumb(label="Page").href is None
    html = render(breadcrumbs([Crumb(label="Home", href="/"), Crumb(label="Page")]))
    assert html.count("<a ") == 1


def test_the_id_of_tabs_is_a_text_or_a_target_checked_by_the_one_rule() -> None:
    from paive.components import Target

    items = [Tab(key="a", label="A", content="x")]
    assert render(tabs(items, label="T", id=Target(id="t"))) == render(
        tabs(items, label="T", id="t")
    )
    for bad in ("1a", "a.b", "a b"):
        with pytest.raises(MarkupError):
            tabs(items, label="T", id=bad)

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
