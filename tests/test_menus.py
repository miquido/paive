import pytest
from haiway import ValidationError

from paive.components import MENU, STYLES, Action, MenuAction, MenuLink
from paive.components._menus import menu
from paive.markup import MarkupError, render
from tests._client import client_source

HOSTILE = '"><script>alert(1)</script>'


def _edit() -> MenuLink:
    return MenuLink(label="Edit", href="/edit")


def _delete() -> MenuAction:
    return MenuAction(label="Delete", action=Action(endpoint="/delete", method="delete"))


def test_the_button_invokes_the_popover_and_names_the_menu() -> None:
    html = render(menu("Actions", id="more", items=[_edit()]))
    assert 'id="more-button" aria-haspopup="menu" aria-expanded="false"' in html
    assert 'command="toggle-popover" commandfor="more"' in html
    assert 'id="more" role="menu" aria-labelledby="more-button" popover="auto"' in html
    assert f'data-{MENU}="start"' in html
    assert ">Actions</button>" in html


def test_entries_are_menu_items_outside_the_tab_order() -> None:
    html = render(menu("Actions", id="more", items=[_edit(), "separator", _delete()]))
    assert html.count('role="menuitem" tabindex="-1"') == 2
    assert html.count('role="separator"') == 1
    assert '<a href="/edit" role="menuitem"' in html
    assert 'hx-delete="/delete"' in html
    assert 'hx-sync="this:drop"' in html


def test_the_align_is_given_to_the_script_and_the_styles() -> None:
    start = render(menu("a", id="m", items=[_edit()]))
    end = render(menu("a", id="m", items=[_edit()], align="end"))
    assert f'data-{MENU}="end"' in end
    assert start != end
    sheet = STYLES.stylesheet().replace(": ", ":")
    assert "position-area:block-end span-inline-end" in sheet
    assert "position-area:block-end span-inline-start" in sheet
    assert "position-try-fallbacks" in sheet


def test_a_disabled_entry_is_focusable_but_carries_nothing_to_do() -> None:
    html = render(
        menu(
            "a",
            id="m",
            items=[
                MenuLink(label="Link", href="/x", disabled=True),
                MenuAction(label="Act", action=Action(endpoint="/y", method="post"), disabled=True),
            ],
        )
    )
    assert html.count('aria-disabled="true"') == 2
    assert "href=" not in html
    assert "hx-post" not in html


def test_a_dangerous_entry_has_a_style_of_its_own() -> None:
    plain = render(menu("a", id="m", items=[_delete()]))
    danger = render(
        menu("a", id="m", items=[_delete().updating(variant="danger")]),
    )
    assert plain != danger


def test_an_entry_is_an_action_or_a_link_and_a_disabled_one_needs_no_more() -> None:
    # a disabled action keeps its request, which is not emitted
    action = MenuAction(label="x", action=Action(endpoint="/y", method="post"), disabled=True)
    assert action.action.endpoint == "/y"
    assert "hx-post" not in render(menu("a", id="m", items=[action]))
    with pytest.raises((MarkupError, ValidationError, TypeError)):
        MenuAction(label="x")  # pyright: ignore[reportCallIssue]
    with pytest.raises((MarkupError, ValidationError, TypeError)):
        MenuLink(label="x")  # pyright: ignore[reportCallIssue]


def test_menus_refuse_what_cannot_be_wired() -> None:
    with pytest.raises(MarkupError):
        menu("a", id="m", items=[])
    with pytest.raises(MarkupError):
        menu("a", id="m", items=["separator"])
    with pytest.raises(MarkupError):
        menu("a", id="m", items=["separator", _edit()])
    with pytest.raises(MarkupError):
        menu("a", id="m", items=[_edit(), "separator"])
    with pytest.raises(MarkupError):
        menu("a", id="m", items=[_edit(), "separator", "separator", _delete()])
    with pytest.raises(MarkupError):
        menu("a", id="has space", items=[_edit()])
    with pytest.raises(MarkupError):
        menu("a", id="m", items=[_edit()], align="middle")  # pyright: ignore[reportArgumentType]
    with pytest.raises((MarkupError, ValidationError)):
        menu("a", id="m", items=[_edit()], variant="nope")  # pyright: ignore[reportArgumentType]


def test_menus_escape_hostile_text() -> None:
    html = render(
        menu(
            HOSTILE,
            id="m",
            items=[
                MenuLink(label=HOSTILE, href='/"><x'),
                MenuAction(label=HOSTILE, action=Action(endpoint=HOSTILE, method="post")),
            ],
        )
    )
    assert "<script>" not in html


def test_the_menu_hook_is_the_one_the_client_script_reads() -> None:
    script = client_source()
    assert f"[data-{MENU}]" in script
    assert "[role=menuitem]" in script


def test_the_client_script_opens_a_menu_once_and_checks_where_the_browser_placed_it() -> None:
    script = client_source()
    # opening is told by the popover itself, not by aria-expanded, which a second key press
    # arrives before it is updated
    assert ":popover-open" in script
    assert 'getAttribute("commandfor")' in script
    # the placement of the browser is verified, and the script keeps a margin from the edges
    assert "fits(panel, invoker)" in script
    assert "const MARGIN = 8" in script
    assert "settle(menu, invoker" in script


def test_the_client_opens_a_menu_with_arrow_up_on_its_last_enabled_entry() -> None:
    script = client_source()
    assert 'event.key === "ArrowUp"' in script
    assert "lastEntry" in script


def test_a_menu_id_is_a_text_or_a_target_and_one_rule_checks_it() -> None:
    from paive.components import Target

    assert render(menu("a", id=Target(id="m"), items=[_edit()])) == render(
        menu("a", id="m", items=[_edit()])
    )
    for bad in ("1m", "a.b"):
        with pytest.raises(MarkupError):
            menu("a", id=bad, items=[_edit()])

    with pytest.raises(TypeError):
        menu("a", [_edit()], id="m")  # pyright: ignore[reportCallIssue]
