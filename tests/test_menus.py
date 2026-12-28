import re

import pytest
from haiway import ValidationError

from paive import ui
from paive.components import MENU, STYLES, Action, MenuAction, MenuLink
from paive.components._base import ANCHORED_PANEL, STATE_MOTION
from paive.components._menus import _MENU, _MENU_DANGER, _MENU_ITEM, menu
from paive.markup import MarkupError, render
from tests._client import client_source
from tests._helpers import compact, contrast, scheme_values
from tests._mixes import resolved

HOSTILE = '"><script>alert(1)</script>'


def _edit() -> MenuLink:
    return MenuLink(label="Edit", href="/edit")


def _delete() -> MenuAction:
    return MenuAction(label="Delete", action=Action(endpoint="/delete", method="delete"))


def test_the_wrapper_of_a_menu_holds_its_button_in_no_line_of_text() -> None:
    # an inline-block box would put the button on the baseline of a line of its own, which makes a
    # table row taller than the button
    css = _MENU.css.replace(": ", ":")
    assert "display:inline-flex" in css
    assert "vertical-align:middle" in css


def test_the_button_invokes_the_popover_and_names_the_menu() -> None:
    html = render(menu("Actions", _edit(), id="more"))
    assert 'id="more-button" aria-haspopup="menu" aria-expanded="false"' in html
    assert 'command="toggle-popover" commandfor="more"' in html
    assert 'id="more" role="menu" aria-labelledby="more-button" popover="auto"' in html
    assert f'data-{MENU}="start"' in html
    assert ">Actions</button>" in html


def test_entries_are_menu_items_outside_the_tab_order() -> None:
    html = render(menu("Actions", _edit(), "separator", _delete(), id="more"))
    assert html.count('role="menuitem" tabindex="-1"') == 2
    assert html.count('role="separator"') == 1
    assert '<a href="/edit" role="menuitem"' in html
    assert 'hx-delete="/delete"' in html
    assert 'hx-sync="this:drop"' in html


def test_the_align_is_given_to_the_script_and_the_styles() -> None:
    start = render(menu("a", _edit(), id="m"))
    end = render(menu("a", _edit(), id="m", align="end"))
    assert f'data-{MENU}="end"' in end
    assert start != end
    sheet = compact(STYLES)
    assert "position-area:block-end span-inline-end" in sheet
    assert "position-area:block-end span-inline-start" in sheet
    assert "position-try-fallbacks" in sheet


def test_a_disabled_entry_is_focusable_but_carries_nothing_to_do() -> None:
    html = render(
        menu(
            "a",
            MenuLink(label="Link", href="/x", disabled=True),
            MenuAction(label="Act", action=Action(endpoint="/y", method="post"), disabled=True),
            id="m",
        )
    )
    assert html.count('aria-disabled="true"') == 2
    assert "href=" not in html
    assert "hx-post" not in html


def test_a_dangerous_entry_has_a_style_of_its_own() -> None:
    plain = render(menu("a", _delete(), id="m"))
    danger = render(
        menu("a", _delete().updating(variant="danger"), id="m"),
    )
    assert plain != danger


def test_an_entry_is_an_action_or_a_link_and_a_disabled_one_needs_no_more() -> None:
    # a disabled action keeps its request, which is not emitted
    action = MenuAction(label="x", action=Action(endpoint="/y", method="post"), disabled=True)
    assert action.action.endpoint == "/y"
    assert "hx-post" not in render(menu("a", action, id="m"))
    with pytest.raises((MarkupError, ValidationError, TypeError)):
        MenuAction(label="x")  # pyright: ignore[reportCallIssue]
    with pytest.raises((MarkupError, ValidationError, TypeError)):
        MenuLink(label="x")  # pyright: ignore[reportCallIssue]


def test_menus_refuse_what_cannot_be_wired() -> None:
    with pytest.raises(MarkupError):
        menu("a", id="m")
    with pytest.raises(MarkupError):
        menu("a", "separator", id="m")
    with pytest.raises(MarkupError):
        menu("a", "separator", _edit(), id="m")
    with pytest.raises(MarkupError):
        menu("a", _edit(), "separator", id="m")
    with pytest.raises(MarkupError):
        menu("a", _edit(), "separator", "separator", _delete(), id="m")
    with pytest.raises(MarkupError):
        menu("a", _edit(), id="has space")
    with pytest.raises(MarkupError):
        menu("a", _edit(), id="m", align="middle")  # pyright: ignore[reportArgumentType]
    with pytest.raises((MarkupError, ValidationError)):
        menu("a", _edit(), id="m", variant="nope")  # pyright: ignore[reportArgumentType]


def test_menus_escape_hostile_text() -> None:
    html = render(
        menu(
            HOSTILE,
            MenuLink(label=HOSTILE, href='/"><x'),
            MenuAction(label=HOSTILE, action=Action(endpoint=HOSTILE, method="post")),
            id="m",
        )
    )
    assert "<script>" not in html


def test_the_menu_hook_is_the_one_the_client_script_reads() -> None:
    script = client_source()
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

    assert render(menu("a", _edit(), id=Target(id="m"))) == render(menu("a", _edit(), id="m"))
    for bad in ("1m", "a.b"):
        with pytest.raises(MarkupError):
            menu("a", _edit(), id=bad)

    with pytest.raises(TypeError):
        menu("a", id="m", items=[_edit()])  # pyright: ignore[reportCallIssue]


def test_an_entry_is_32px_high_and_shows_hover_and_focus_by_the_ghost_fill() -> None:
    sheet = compact(STYLES)
    assert "min-height:2rem;padding:0 0.5rem" in sheet
    assert "border-radius:var(--pv-radius-sm)" in sheet
    assert ":hover{background:var(--pv-fill-ghost-hover);text-decoration:none}" in sheet
    assert ":focus{background:var(--pv-fill-ghost-hover)}" in sheet
    assert ":active{background:var(--pv-fill-ghost-pressed)}" in sheet
    assert f"transition:{STATE_MOTION}" in sheet
    # keyboard focus also draws the ring, inside the entry
    assert ":focus-visible{outline:2px solid var(--pv-focus);outline-offset:-2px}" in sheet
    assert '[aria-disabled="true"]{color:var(--pv-text-disabled);cursor:default}' in sheet
    assert " svg{flex:none;color:var(--pv-icon)}" in sheet


def test_a_danger_entry_is_red_with_a_red_tint_under_the_pointer() -> None:
    plain = render(menu("a", _edit(), "separator", _delete(), id="m"))
    sheet = compact(STYLES)
    assert "color:var(--pv-bad);" in sheet
    assert " svg{color:var(--pv-bad)}" in sheet
    assert ":hover{background:var(--pv-bad-soft)}" in sheet
    assert ":active{background:color-mix(in srgb, var(--pv-bad-soft), var(--pv-bad) 12%)}" in sheet
    assert "--pv-bad-fill" not in sheet.split(f".{_MENU_DANGER.name}")[1].split("}.")[0]
    danger = render(
        menu(
            "a",
            MenuAction(
                label="Drop", action=Action(endpoint="/d", method="delete"), variant="danger"
            ),
            id="m",
        )
    )
    assert _MENU_DANGER.name in danger
    assert _MENU_DANGER.name not in plain


@pytest.mark.parametrize("scheme", [0, 1], ids=["light", "dark"])
def test_the_text_of_a_danger_entry_is_readable_on_its_hover_and_pressed_fills(
    scheme: int,
) -> None:
    colors = scheme_values(scheme)
    assert contrast(colors["--pv-bad"], colors["--pv-bad-soft"]) >= 4.5
    pressed = resolved(
        "color-mix(in srgb, var(--pv-bad-soft), var(--pv-bad) 12%)",
        colors,
        colors["--pv-surface"],
    )
    assert contrast(colors["--pv-bad"], pressed) >= 4.5


def test_the_entries_are_2px_apart_and_a_separator_has_4px_above_and_below() -> None:
    sheet = compact(STYLES)
    assert '[role="menuitem"] + [role="menuitem"]{margin-top:2px}' in sheet
    assert "min-width:10rem;padding:0.25rem" in sheet
    assert "margin:0.25rem 0;background:var(--pv-border)" in sheet


def test_a_shortcut_is_shown_at_the_end_of_the_entry_and_written_as_its_key_shortcut() -> None:
    html = render(
        menu(
            "a",
            MenuLink(label="Open", href="/open", shortcut="Control+O"),
            MenuAction(
                label="Save", action=Action(endpoint="/save", method="post"), shortcut="Control+S"
            ),
            id="m",
        )
    )
    assert html.count("aria-keyshortcuts=") == 2
    assert 'aria-keyshortcuts="Control+O"' in html
    assert 'aria-keyshortcuts="Control+S"' in html
    # after the label, and out of the accessible name: the keys are announced by the attribute
    assert 'Open<span aria-hidden="true"' in html
    assert "<kbd>Control</kbd>+<kbd>O</kbd></span></span></a>" in html
    assert "<kbd>Control</kbd>+<kbd>S</kbd></span></span></button>" in html


@pytest.mark.parametrize("keys", ["Control+O", "Control++", "+", "Control+K Meta+K", "<+b"])
def test_a_shortcut_is_read_as_the_keys_of_kbd_are(keys: str) -> None:
    html = render(menu("a", MenuLink(label="x", href="/x", shortcut=keys), id="m"))
    shown = re.search(r">(<span><kbd>.*</kbd></span>)</span>", render(ui.kbd(keys)))
    assert shown is not None
    assert f">{shown[1]}</span></a>" in html


def test_an_entry_without_a_shortcut_writes_none() -> None:
    html = render(menu("a", _edit(), _delete(), id="m"))
    assert "aria-keyshortcuts" not in html
    assert "aria-hidden" not in html


def test_a_shortcut_is_escaped_and_a_blank_one_is_refused() -> None:
    html = render(menu("a", MenuLink(label="x", href="/x", shortcut=HOSTILE), id="m"))
    assert "<script>" not in html
    for blank in ("", "  "):
        with pytest.raises(ValidationError, match="menu shortcut"):
            MenuLink(label="x", href="/x", shortcut=blank)

        with pytest.raises(ValidationError, match="menu shortcut"):
            MenuAction(label="x", action=Action(endpoint="/x", method="post"), shortcut=blank)


def test_a_disabled_entry_still_shows_its_shortcut() -> None:
    html = render(menu("a", MenuLink(label="x", href="/x", disabled=True, shortcut="Q"), id="m"))
    assert 'aria-keyshortcuts="Q"' in html
    assert "<kbd>Q</kbd></span></span>" in html


def test_the_shortcut_is_12_16_muted_and_pushed_to_the_end() -> None:
    sheet = compact(STYLES)
    assert (
        "font-size:0.75rem;line-height:calc(16 / 12);font-weight:400;margin-inline-start:auto;"
        "padding-inline-start:0.5rem;white-space:nowrap;color:var(--pv-muted)" in sheet
    )


def test_the_keys_of_a_shortcut_are_in_the_font_of_the_hint_and_in_no_box() -> None:
    # ``base.css`` gives ``kbd`` the monospace font
    assert re.search(
        r"color:var\(--pv-muted\)\}\.pv-[0-9a-f]+ > span > kbd\{font:inherit\}", compact(STYLES)
    )


@pytest.mark.parametrize("scheme", [0, 1], ids=["light", "dark"])
def test_the_shortcut_is_readable_on_the_panel_and_on_the_hover_fill(scheme: int) -> None:
    colors = scheme_values(scheme)
    surface = colors["--pv-surface"]
    hover = resolved(colors["--pv-fill-ghost-hover"], colors, surface)
    assert contrast(colors["--pv-muted"], surface) >= 4.5
    assert contrast(colors["--pv-muted"], hover) >= 4.5


def test_an_entry_shows_a_decorative_icon_before_its_label_when_given() -> None:
    html = render(
        menu(
            "a",
            MenuLink(label="Edit", href="/edit", icon="edit"),
            MenuAction(
                label="Delete",
                action=Action(endpoint="/d", method="delete"),
                variant="danger",
                icon="trash",
            ),
            _edit(),
            id="m",
        )
    )
    first, second, third = html.split('role="menuitem"')[1:]
    assert first.index("<svg") < first.index("Edit")
    assert second.index("<svg") < second.index("Delete")
    assert 'aria-hidden="true"' in first.split("</a>")[0]
    assert 'aria-hidden="true"' in second.split("</button>")[0]
    assert "<svg" not in third.split("</a>")[0]
    with pytest.raises(ValidationError):
        MenuLink(label="x", href="/x", icon="nope")  # pyright: ignore[reportArgumentType]


def test_the_list_of_a_menu_fades_with_the_anchored_panel() -> None:
    assert ANCHORED_PANEL.name in render(menu("a", _edit(), id="m"))
    assert ":popover-open{opacity:1" in compact(STYLES)


def test_the_label_of_an_entry_does_not_wrap() -> None:
    assert "white-space:nowrap" in _MENU_ITEM.css
