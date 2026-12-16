import pytest
from haiway import ValidationError, ctx

from paive.components import Action, Target
from paive.components._base import ANCHORED_PANEL
from paive.components._overlays import (
    _DIALOG,
    _MODAL_FADE,
    _SHEETS,
    DIALOG_LOAD,
    POPOVER,
    STYLES,
    TOOLTIP,
    TOOLTIP_TIP,
    confirm_dialog,
    dialog_body,
    open_dialog,
    popover,
    sheet,
    tooltip,
)
from paive.markup import MarkupError, render
from paive.texts import Texts
from tests._client import client_source
from tests._helpers import compact, contrast, scheme_values

HOSTILE = '"><script>alert(1)</script>'
TARGET = Target(id="panel")


def _delete() -> Action:
    return Action(endpoint="/delete", method="delete", target="#list")


def test_a_sheet_is_a_dialog_with_a_body_to_load_into() -> None:
    html = render(sheet("content", id=TARGET, title="Filters"))
    assert '<dialog id="panel" aria-labelledby="panel-title"' in html
    assert '<h2 id="panel-title">Filters</h2>' in html
    assert 'command="close" commandfor="panel"' in html
    assert f'<div id="{dialog_body(TARGET).id}" class="' in html
    assert ">content</div>" in html


def test_every_side_of_a_sheet_has_a_style_of_its_own() -> None:
    classes = {
        side: render(sheet(id=TARGET, title="T", side=side)) for side in ("end", "start", "bottom")
    }
    assert len(set(classes.values())) == 3
    sheets = compact(STYLES)
    assert "margin-inline:auto 0" in sheets
    assert "margin-inline:0 auto" in sheets
    assert "max-height:85dvh" in sheets


def test_a_sheet_refuses_an_unknown_side_and_heading() -> None:
    with pytest.raises(MarkupError):
        sheet(id=TARGET, title="T", side="top")  # pyright: ignore[reportArgumentType]

    with pytest.raises(MarkupError):
        sheet(id=TARGET, title="T", heading_level=1)  # pyright: ignore[reportArgumentType]


def test_a_sheet_escapes_its_title() -> None:
    assert HOSTILE not in render(sheet(id=TARGET, title=HOSTILE))


def test_a_confirm_dialog_is_an_alert_dialog_described_by_its_message() -> None:
    html = render(
        confirm_dialog(
            id=TARGET, title="Delete?", message="This cannot be undone.", action=_delete()
        )
    )
    assert (
        'role="alertdialog" aria-labelledby="panel-title" aria-describedby="panel-message"' in html
    )
    assert '<div id="panel-message"' in html
    assert ">This cannot be undone.</div>" in html


def test_the_confirm_button_sends_the_action_and_closes_the_dialog() -> None:
    html = render(
        confirm_dialog(id=TARGET, title="T", message="m", action=_delete(), confirm_label="Yes")
    )
    button = html[
        html.index('<button type="button" command="close" commandfor="panel" hx-delete') :
    ]
    button = button[: button.index("</button>")]
    assert 'hx-delete="/delete"' in button
    assert 'hx-target="#list"' in button
    assert 'hx-sync="this:drop"' in button
    assert button.endswith(">Yes")


def test_the_focus_starts_on_cancel_for_a_danger_and_on_confirm_otherwise() -> None:
    danger = render(confirm_dialog(id=TARGET, title="T", message="m", action=_delete()))
    assert danger.count("autofocus") == 1
    assert danger.index("autofocus") < danger.index("Cancel")
    subtle = render(
        confirm_dialog(id=TARGET, title="T", message="m", action=_delete(), variant="subtle-danger")
    )
    assert subtle.count("autofocus") == 1
    assert subtle.index("autofocus") < subtle.index("Cancel")

    safe = render(
        confirm_dialog(id=TARGET, title="T", message="m", action=_delete(), variant="primary")
    )
    assert safe.count("autofocus") == 1
    assert safe.index("autofocus") > safe.index("Cancel")


def test_a_confirm_dialog_disables_nothing_and_asks_once() -> None:
    sent = Action(endpoint="/d", method="post", target="#x")
    assert "hx-disable" not in render(
        confirm_dialog(id=TARGET, title="T", message="m", action=sent)
    )
    with pytest.raises(MarkupError, match="disables nothing"):
        confirm_dialog(id=TARGET, title="T", message="m", action=sent.updating(disable="this"))

    with pytest.raises(MarkupError):
        confirm_dialog(id=TARGET, title="T", message="m", action=sent.updating(confirm="Sure?"))

    with pytest.raises(MarkupError, match="places nothing by itself"):
        confirm_dialog(
            id=TARGET,
            title="T",
            message="m",
            action=Action(endpoint="/d", method="post", swap="outerHTML"),
        )


def test_a_confirm_dialog_without_a_target_asks_for_no_swap() -> None:
    html = render(
        confirm_dialog(
            id=TARGET, title="T", message="m", action=Action(endpoint="/d", method="post")
        )
    )
    assert 'hx-post="/d"' in html
    assert 'hx-swap="none"' in html
    assert "hx-target" not in html


def test_a_confirm_dialog_can_remove_its_target_by_the_delete_swap() -> None:
    html = render(
        confirm_dialog(
            id=TARGET,
            title="T",
            message="m",
            action=Action(endpoint="/d", method="delete", target="#row", swap="delete"),
        )
    )
    assert 'hx-delete="/d" hx-target="#row" hx-swap="delete"' in html


def test_a_confirm_dialog_escapes_its_texts() -> None:
    html = render(
        confirm_dialog(
            id=TARGET,
            title=HOSTILE,
            message=HOSTILE,
            action=_delete(),
            confirm_label=HOSTILE,
            cancel_label=HOSTILE,
        )
    )
    assert HOSTILE not in html


def test_a_popover_is_a_non_modal_dialog_invoked_by_its_button() -> None:
    html = render(popover("Info", "text", id="info", title="Details"))
    assert (
        'id="info-button" aria-haspopup="dialog" aria-expanded="false" popovertarget="info" '
        'popovertargetaction="toggle"' in html
    )
    assert 'id="info" role="dialog" aria-labelledby="info-title" popover="auto"' in html
    assert f'data-{POPOVER}="start"' in html
    assert '<p id="info-title"' in html


def test_a_popover_without_a_title_is_named_by_its_button() -> None:
    html = render(popover("Info", "text", id="info", align="end"))
    assert 'aria-labelledby="info-button"' in html
    assert "info-title" not in html
    assert f'data-{POPOVER}="end"' in html
    sheet_css = compact(STYLES)
    assert "position-area:block-end span-inline-end" in sheet_css
    assert "position-area:block-end span-inline-start" in sheet_css


def test_a_popover_refuses_what_it_cannot_name() -> None:
    with pytest.raises(MarkupError):
        popover("Info", id="")

    with pytest.raises(MarkupError):
        popover("Info", id="a b")

    with pytest.raises(MarkupError):
        popover("Info", id="i", align="top")  # pyright: ignore[reportArgumentType]


def test_a_popover_escapes_its_texts() -> None:
    assert HOSTILE not in render(popover(HOSTILE, HOSTILE, id="i", title=HOSTILE))


def test_a_tooltip_describes_its_button() -> None:
    html = render(tooltip("Help", "Shown on hover", id="tip"))
    assert 'aria-describedby="tip"' in html
    assert 'id="tip"' in html
    assert 'role="tooltip"' in html
    assert ">Shown on hover</span>" in html
    assert f'data-{TOOLTIP}="top"' in html


def test_a_tooltip_is_a_manual_popover_the_script_shows() -> None:
    html = render(tooltip("Help", "Shown on hover", id="tip"))
    assert 'popover="manual"' in html
    sheets = compact(STYLES)
    # shown by script only: no rule of the style shows it
    assert '[role="tooltip"]{visibility' not in sheets
    assert "max-width:min(15rem" in sheets
    assert "::before" not in sheets


def test_a_tooltip_names_its_side_for_the_script() -> None:
    assert f'data-{TOOLTIP}="top"' in render(tooltip("a", "b", id="t"))
    assert f'data-{TOOLTIP}="bottom"' in render(tooltip("a", "b", id="t", placement="bottom"))


def test_a_tooltip_button_can_send_a_request() -> None:
    html = render(
        tooltip("Go", "t", id="t", action=Action(endpoint="/go", method="post", target="#x"))
    )
    assert 'hx-post="/go"' in html
    assert 'hx-sync="this:drop"' in html
    assert "hx-post" not in render(tooltip("Go", "t", id="t"))


def test_a_tooltip_refuses_what_it_cannot_name() -> None:
    with pytest.raises(MarkupError):
        tooltip("a", "b", id="")

    with pytest.raises(MarkupError):
        tooltip("a", "b", id="t", placement="left")  # pyright: ignore[reportArgumentType]


def test_the_tooltip_placements_come_from_their_literal() -> None:
    from typing import get_args

    from paive.components import _overlays

    assert tuple(_overlays._TOOLTIP_PLACEMENTS) == get_args(  # pyright: ignore[reportPrivateUsage]
        _overlays.TooltipPlacement.__value__
    )


def test_a_tooltip_escapes_its_texts() -> None:
    assert HOSTILE not in render(tooltip(HOSTILE, HOSTILE, id="t"))


def test_a_target_of_a_sheet_has_to_be_an_identifier() -> None:
    with pytest.raises(ValidationError):
        Target(id="a b")


def test_the_tooltip_hooks_are_the_ones_the_client_script_reads() -> None:
    script = client_source()
    assert "showPopover()" in script
    assert "hidePopover()" in script
    # Escape hides a tooltip and is not passed on to a dialog or a popover around it
    assert 'event.key !== "Escape"' in script
    assert "event.stopPropagation()" in script
    assert "pointerover" in script
    assert "pointerout" in script
    assert "focusout" in script


def test_the_popover_hook_is_the_one_the_client_script_reads() -> None:
    script = client_source()
    # the invoker of a panel is found by either way of invoking it, the placement is shared
    assert '[popovertarget="${id}"]' in script
    assert 'commandfor="${id}"' in script
    assert script.count("const place = ") == 1
    assert script.count("const fits = ") == 1


def test_a_dialog_id_is_a_text_or_a_target_and_one_rule_checks_it() -> None:
    assert render(sheet(id="panel", title="T")) == render(sheet(id=TARGET, title="T"))
    assert dialog_body("panel") == dialog_body(TARGET) == Target(id="panel-body")
    assert render(popover("Info", id=Target(id="info"))) == render(popover("Info", id="info"))
    assert render(tooltip("a", "b", id=Target(id="t"))) == render(tooltip("a", "b", id="t"))
    for bad in ("1st", "a.b", "a b", ""):
        with pytest.raises(MarkupError):
            sheet(id=bad, title="T")

        with pytest.raises(MarkupError):
            popover("Info", id=bad)

        with pytest.raises(MarkupError):
            tooltip("a", "b", id=bad)

        with pytest.raises(MarkupError):
            dialog_body(bad)


def test_the_buttons_of_a_dialog_are_named_by_labels() -> None:
    html = render(sheet(id=TARGET, title="T", close_label="Zamknij"))
    assert 'aria-label="Zamknij"' in html
    html = render(
        confirm_dialog(
            id=TARGET,
            title="T",
            message="m",
            action=_delete(),
            confirm_label="Tak",
            cancel_label="Nie",
        )
    )
    assert ">Tak</button>" in html
    assert ">Nie</button>" in html
    with pytest.raises(TypeError):
        sheet(id=TARGET, title="T", close="x")  # pyright: ignore[reportCallIssue]


def test_the_heading_of_a_dialog_is_at_its_heading_level() -> None:
    assert '<h4 id="panel-title">T</h4>' in render(sheet(id=TARGET, title="T", heading_level=4))
    html = render(
        confirm_dialog(id=TARGET, title="T", message="m", action=_delete(), heading_level=5)
    )
    assert '<h5 id="panel-title">T</h5>' in html


def test_a_loading_dialog_button_is_marked_for_the_script_which_empties_the_body() -> None:
    plain = render(open_dialog("Open", target=TARGET))
    loading = render(
        open_dialog(
            "Open",
            target=TARGET,
            load_endpoint="/x",
        )
    )
    assert f"data-{DIALOG_LOAD}" not in plain
    assert f"data-{DIALOG_LOAD}" in loading
    assert "replaceChildren(..." in client_source()


def test_the_close_button_of_a_dialog_is_a_small_ghost_icon_button_named_by_its_label() -> None:
    html = render(sheet(id=TARGET, title="T", close_label="Zamknij"))
    button = html.split("<button")[1].split("</button>")[0]
    assert 'aria-label="Zamknij"' in button
    assert 'title="Zamknij"' in button
    assert "<svg" in button
    assert ">Zamknij<" not in button


def test_a_dialog_is_a_panel_of_the_surface_with_an_edge_and_a_shadow() -> None:
    css = _DIALOG.css.replace(": ", ":")
    for declaration in (
        "background:var(--pv-surface)",
        "border:1px solid var(--pv-border)",
        "max-height:calc(100dvh - 2rem)",
        "border-radius:var(--pv-radius-lg)",
        "padding:1.5rem",
        "min-width:min(25rem, calc(100vw - 2rem))",
        "max-width:min(35rem, calc(100vw - 2rem))",
        "box-shadow:var(--pv-shadow)",
    ):
        assert declaration in css, declaration
    assert "background:var(--pv-backdrop)" in css
    assert "rgba(" not in css
    for side in _SHEETS.values():
        assert "border:1px solid var(--pv-border)" in side.css.replace(": ", ":")


def test_a_sheet_is_from_23_75_to_30_rem_wide_and_divides_its_header_from_its_body() -> None:
    for side in ("end", "start"):
        css = _SHEETS[side].css.replace(": ", ":")
        assert "min-width:min(23.75rem, 100vw)" in css
        assert "max-width:min(30rem, 100vw)" in css
        assert "height:100%" in css
        assert "padding:0" in css
        assert "flex-direction:column" in css
    sheets = compact(STYLES)
    assert "border-bottom:1px solid var(--pv-border)" in sheets
    assert "overflow-y:auto" in sheets


def test_a_confirm_dialog_cancels_with_a_secondary_button_and_has_a_close_button() -> None:
    html = render(confirm_dialog(id=TARGET, title="T", message="m", action=_delete()))
    assert html.count("<button") == 3
    head = html.split("</header>")[0]
    assert 'command="close" commandfor="panel" aria-label="Close" title="Close"' in head
    assert "<svg" in head


@pytest.mark.asyncio
async def test_the_close_button_of_a_confirm_dialog_is_named_by_the_texts() -> None:
    async with ctx.scope("test", Texts(dialog_close_label="Zamknij")):
        html = render(confirm_dialog(id=TARGET, title="T", message="m", action=_delete()))
    assert 'aria-label="Zamknij"' in html


def test_the_close_button_of_a_confirm_dialog_is_named_by_its_keyword() -> None:
    html = render(
        confirm_dialog(id=TARGET, title="T", message="m", action=_delete(), close_label="Zamknij")
    )
    assert 'command="close" commandfor="panel" aria-label="Zamknij" title="Zamknij"' in html
    with pytest.raises(MarkupError):
        confirm_dialog(id=TARGET, title="T", message="m", action=_delete(), close_label=" ")


def test_the_confirm_button_has_an_icon_when_asked_and_none_otherwise() -> None:
    plain = render(confirm_dialog(id=TARGET, title="T", message="m", action=_delete()))
    with_icon = render(
        confirm_dialog(id=TARGET, title="T", message="m", action=_delete(), confirm_icon="trash")
    )
    confirm = with_icon.split("<button")[-1]
    assert confirm.index("<svg") < confirm.index("Confirm")
    assert 'aria-hidden="true"' in confirm
    assert plain.count("<svg") == 1
    assert with_icon.count("<svg") == 2
    with pytest.raises(MarkupError):
        confirm_dialog(
            id=TARGET,
            title="T",
            message="m",
            action=_delete(),
            confirm_icon="nope",  # pyright: ignore[reportArgumentType]
        )


def test_dialogs_sheets_popovers_and_tooltips_fade_in_and_out_by_opacity_only() -> None:
    sheets = compact(STYLES)
    assert "transform" not in sheets
    # the dialog and the sheet fade in from nothing, and their backdrop with them
    assert f"@starting-style{{.{_MODAL_FADE.name}[open]{{opacity:0}}}}" in sheets
    assert f"@starting-style{{.{_MODAL_FADE.name}[open]::backdrop{{opacity:0}}}}" in sheets
    # closed they are transparent, and display waits for the fade: Chromium fades out
    css = _MODAL_FADE.css.replace(": ", ":")
    assert "opacity:0;transition:opacity var(--pv-duration) var(--pv-ease-exit)" in css
    assert "display var(--pv-duration) allow-discrete" in css
    assert "overlay var(--pv-duration) allow-discrete" in css
    assert "[open]{opacity:1;transition:opacity var(--pv-duration) var(--pv-ease-enter)" in css
    # the panel of a popover, a menu and a list, and the tip of a tooltip, are popovers
    for style in (ANCHORED_PANEL, TOOLTIP_TIP):
        css = style.css.replace(": ", ":")
        assert "opacity:0" in css
        assert (
            ":popover-open{opacity:1;transition:opacity var(--pv-duration) var(--pv-ease-enter)"
            in css
        )
        assert f"@starting-style{{.{style.name}:popover-open{{opacity:0}}}}" in sheets
    assert "var(--pv-ease-exit)" in ANCHORED_PANEL.css


def test_a_dialog_and_a_sheet_carry_the_modal_fade() -> None:
    assert _MODAL_FADE.name in render(sheet(id=TARGET, title="T"))
    confirmed = confirm_dialog(id=TARGET, title="T", message="m", action=_delete())
    assert _MODAL_FADE.name in render(confirmed)


def test_a_popover_panel_carries_the_fade() -> None:
    html = render(popover("Open", "x", id="p"))
    assert ANCHORED_PANEL.name in html


def test_a_popover_has_the_padding_of_the_design() -> None:
    assert "padding:0.75rem}" in compact(STYLES)
    assert "padding:0.75rem 1rem" not in compact(STYLES)


def test_a_tooltip_is_inverted_small_and_has_no_arrow() -> None:
    css = TOOLTIP_TIP.css.replace(": ", ":")
    for declaration in (
        "background:var(--pv-text)",
        "color:var(--pv-surface)",
        "font-size:0.75rem",
        "padding:0.25rem 0.5rem",
        "border-radius:var(--pv-radius-sm)",
        "max-width:min(15rem, calc(100vw - 1rem))",
    ):
        assert declaration in css, declaration


@pytest.mark.parametrize("scheme", [0, 1], ids=["light", "dark"])
def test_the_text_of_a_tooltip_is_readable_on_its_inverted_ground(scheme: int) -> None:
    colors = scheme_values(scheme)
    assert contrast(colors["--pv-surface"], colors["--pv-text"]) >= 4.5
