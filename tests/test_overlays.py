import pytest
from haiway import ValidationError

from paive.components import Action, Target
from paive.components._overlays import (
    DIALOG_LOAD,
    POPOVER,
    STYLES,
    TOOLTIP,
    confirm_dialog,
    dialog_body,
    open_dialog,
    popover,
    sheet,
    tooltip,
)
from paive.markup import MarkupError, render
from tests._client import client_source

HOSTILE = '"><script>alert(1)</script>'
TARGET = Target(id="panel")


def _delete() -> Action:
    return Action(endpoint="/delete", method="delete", target="#list")


def test_a_sheet_is_a_dialog_with_a_body_to_load_into() -> None:
    html = render(sheet("content", id=TARGET, title="Filters"))
    assert '<dialog id="panel" aria-labelledby="panel-title"' in html
    assert '<h2 id="panel-title">Filters</h2>' in html
    assert 'command="close" commandfor="panel"' in html
    assert f'<div id="{dialog_body(TARGET).id}">content</div>' in html


def test_every_side_of_a_sheet_has_a_style_of_its_own() -> None:
    classes = {
        side: render(sheet(id=TARGET, title="T", side=side)) for side in ("end", "start", "bottom")
    }
    assert len(set(classes.values())) == 3
    sheets = STYLES.stylesheet().replace(": ", ":")
    assert "margin-inline:auto 0" in sheets
    assert "margin-inline:0 auto" in sheets
    assert "max-height:85vh" in sheets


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
    sheet_css = STYLES.stylesheet().replace(": ", ":")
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
    sheets = STYLES.stylesheet().replace(": ", ":")
    # shown by script only: no rule of the style shows it
    assert '[role="tooltip"]{visibility' not in sheets
    assert "max-width:min(20rem" in sheets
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
    assert f"[data-{TOOLTIP}]" in script
    assert "showPopover()" in script
    assert "hidePopover()" in script
    # Escape hides a tooltip and is not passed on to a dialog or a popover around it
    assert 'event.key !== "Escape"' in script
    assert "event.stopPropagation()" in script
    assert "event.keyCode === IME_KEY_CODE" in script
    assert "pointerover" in script
    assert "pointerout" in script
    assert "focusout" in script


def test_the_popover_hook_is_the_one_the_client_script_reads() -> None:
    script = client_source()
    assert f"[data-{POPOVER}]" in script
    assert "panel.dataset.popover" in script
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
    assert ">Zamknij</button>" in html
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
            load=Action(endpoint="/x", method="get", target=dialog_body(TARGET)),
        )
    )
    assert f"data-{DIALOG_LOAD}" not in plain
    assert f"data-{DIALOG_LOAD}" in loading
    script = client_source()
    assert f"data-{DIALOG_LOAD}" in script
    assert "replaceChildren(..." in script
