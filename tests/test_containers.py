import pytest

from paive import FieldMessage
from paive.components import _containers as containers
from paive.components._base import CHEVRON_DOWN
from paive.components._containers import (
    STYLES,
    AccordionItem,
    accordion,
    disclosure,
    header_bar,
    section,
    split_view,
    toolbar,
)
from paive.markup import MarkupError, render
from tests._helpers import compact

HOSTILE = '"><script>alert(1)</script>'


def _sheet() -> str:
    return compact(STYLES)


def test_a_section_with_an_id_is_named_by_its_title() -> None:
    html = render(section("body", title="Members", id="members", description="Who is in"))
    assert html.startswith('<section id="members" aria-labelledby="members-title"')
    assert '<h2 id="members-title">Members</h2>' in html
    assert "Who is in</p>" in html
    assert html.endswith("body</section>")


def test_a_section_without_an_id_is_a_plain_section_with_a_heading_of_its_level() -> None:
    html = render(section(title="Members", heading_level=3, actions=toolbar("x", label="Actions")))
    assert html.startswith("<section class=")
    assert "aria-labelledby" not in html
    assert "<h3>Members</h3>" in html
    assert 'role="group" aria-label="Actions"' in html


def test_a_section_refuses_an_id_a_selector_cannot_use_and_a_heading_out_of_range() -> None:
    with pytest.raises(MarkupError):
        section(title="T", id="a b")

    with pytest.raises(MarkupError, match="Heading level"):
        section(title="T", heading_level=1)  # pyright: ignore[reportArgumentType]


def test_a_section_escapes_its_title() -> None:
    assert "<script>" not in render(section(title=HOSTILE))


def test_a_disclosure_is_a_native_details_with_a_summary() -> None:
    html = render(disclosure("More", "text", open=True, name="faq"))
    assert html.startswith('<details open name="faq" class=')
    assert "<summary>More</summary>text</details>" in html
    closed = render(disclosure("More", "text"))
    assert "open" not in closed.split(">")[0]
    assert "name=" not in closed


def test_a_disclosure_draws_a_chevron_which_turns_and_does_not_animate() -> None:
    sheet = _sheet()
    assert f"[open] > summary::before{{transform:{CHEVRON_DOWN}}}" in sheet
    assert "list-style:none" in sheet
    assert "outline:2px solid var(--pv-focus)" in sheet
    assert "transition" not in sheet


def test_a_disclosure_refuses_a_group_name_with_markup() -> None:
    with pytest.raises(MarkupError):
        disclosure("a", name='a"b')


def test_an_accordion_is_disclosures_of_one_group() -> None:
    html = render(
        accordion(
            AccordionItem(title="One", content="1", open=True),
            AccordionItem(title="Two", content="2"),
            name="faq",
        )
    )
    assert html.count("<details") == 2
    assert html.count('name="faq"') == 2
    assert html.count(" open ") == 1


def test_an_accordion_wraps_the_titles_in_headings_on_request() -> None:
    items = [AccordionItem(title="One", content="1")]
    assert "<summary><h3>One</h3></summary>" in render(accordion(*items, heading_level=3))
    assert "<summary>One</summary>" in render(accordion(*items))


def test_an_exclusive_accordion_refuses_two_open_items() -> None:
    items = [
        AccordionItem(title="One", content="1", open=True),
        AccordionItem(title="Two", content="2", open=True),
    ]
    with pytest.raises(MarkupError, match="Only one"):
        accordion(*items, name="faq")

    assert render(accordion(*items)).count(" open ") == 2


def test_the_items_of_an_accordion_are_divided() -> None:
    assert "details + details{border-top:1px solid var(--pv-border)}" in _sheet()


def test_a_toolbar_is_a_named_group_not_a_toolbar_role() -> None:
    html = render(toolbar("a", "b", label="Tools", actions="c"))
    assert 'role="group" aria-label="Tools"' in html
    assert 'role="toolbar"' not in html
    assert html.index("a") < html.index("c")
    assert "margin-inline-start:auto" in _sheet()
    assert "margin-inline-start" not in render(toolbar("a", label="Tools"))


def test_a_header_bar_has_a_title_a_description_and_the_slots() -> None:
    html = render(header_bar("Orders", description="All", leading="back", actions="new"))
    assert html.startswith("<header ")
    assert "<h1>Orders</h1>" in html
    assert "All</p>" in html
    assert html.index("back") < html.index("<h1>") < html.index("new")
    assert "<h2>Orders</h2>" in render(header_bar("Orders", heading_level=2))


def test_a_header_bar_refuses_a_heading_out_of_range() -> None:
    with pytest.raises(MarkupError, match="Heading level"):
        header_bar("T", heading_level=7)  # pyright: ignore[reportArgumentType]


def test_a_sticky_header_bar_has_the_sticky_style() -> None:
    plain = render(header_bar("T"))
    sticky = render(header_bar("T", sticky=True))
    assert containers._HEADER_BAR_STICKY.name in sticky  # pyright: ignore[reportPrivateUsage]
    assert containers._HEADER_BAR_STICKY.name not in plain  # pyright: ignore[reportPrivateUsage]
    assert "position:sticky" in _sheet()


def test_a_split_view_puts_the_side_first_at_the_start_and_last_at_the_end() -> None:
    start = render(split_view("SIDE", "MAIN", label="Filters"))
    end = render(split_view("SIDE", "MAIN", label="Filters", position="end"))
    assert '<aside aria-label="Filters"' in start
    assert start.index("SIDE") < start.index("MAIN")
    assert end.index("MAIN") < end.index("SIDE")


def test_a_split_view_has_a_width_and_stacks_on_narrow_screens() -> None:
    sheet = _sheet()
    assert "grid-template-columns:24rem minmax(0, 1fr)" in sheet
    assert "grid-template-columns:minmax(0, 1fr) 14rem" in sheet
    assert "@media (max-width:899.98px)" in sheet
    narrow = render(split_view("s", label="L"))
    never = render(split_view("s", label="L", collapse="never"))
    assert narrow != never
    assert render(split_view("s", label="L", width="large")) != narrow


def test_a_split_view_refuses_unknown_options() -> None:
    with pytest.raises(MarkupError, match="width"):
        split_view("s", label="L", width="huge")  # pyright: ignore[reportArgumentType]

    with pytest.raises(MarkupError, match="position"):
        split_view("s", label="L", position="top")  # pyright: ignore[reportArgumentType]

    with pytest.raises(MarkupError, match="collapse"):
        split_view("s", label="L", collapse="x")  # pyright: ignore[reportArgumentType]


def test_the_page_widths_are_wider_than_the_base() -> None:
    assert containers.PAGE_WIDTHS["normal"] is None
    assert "max-width:96rem" in _sheet()
    assert "max-width:none" in _sheet()


def test_section_takes_its_children_by_position_and_the_rest_by_keyword() -> None:
    from paive.components import ui
    from paive.markup import render

    html = render(ui.section("body", title="T", heading_level=3, description="d", id="s"))
    assert '<h3 id="s-title">T</h3>' in html
    assert "body" in html
    with pytest.raises(TypeError):
        ui.section("T", "body")  # pyright: ignore[reportCallIssue]


def test_every_component_which_writes_a_heading_takes_a_heading_level() -> None:
    from paive.components import ui
    from paive.markup import render

    assert "<h5>T</h5>" in render(ui.card(title="T", heading_level=5))
    assert "<h5>T</h5>" in render(ui.empty_state(title="T", heading_level=5))
    assert "<h5>T</h5>" in render(ui.header_bar("T", heading_level=5))
    html = render(ui.accordion(containers.AccordionItem(title="T", content="c"), heading_level=4))
    assert "<h4>T</h4>" in html
    assert '<h4 id="pv-error-summary-title">' in render(
        ui.error_summary(FieldMessage(field="a", message="m"), heading_level=4)
    )
