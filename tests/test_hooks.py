import re
from collections.abc import Mapping

import pytest

from paive import _events, _hooks, components
from paive.branding import ENTER, PULSE, SPIN, TOAST_FADE, TOKENS, asset_text
from tools.client_hooks import EVENTS, TARGET, generated

# the names the components and the branding export - a change of one breaks the applications
# which use it, so each is pinned
PUBLIC: Mapping[str, str] = {
    "CHAT_COMPOSER": "chat-composer",
    "CHAT_LOG": "chat-log",
    "COMBOBOX": "combobox",
    "COPY": "copy",
    "COPY_CODE": "copy-code",
    "COPY_FROM": "copy-from",
    "COPY_TEXT": "copy-text",
    "DROP_ZONE": "drop-zone",
    "EDIT_CANCEL": "edit-cancel",
    "EDIT_FORM": "edit-form",
    "ERROR_SUMMARY": "error-summary",
    "FORM_RESET": "reset-on-success",
    "GRAPH": "graph",
    "JSON_EDITOR": "json-editor",
    "JSON_FORMAT": "json-format",
    "JSON_INVALID": "json-invalid",
    "LOAD_MORE": "load-more",
    "MENU": "menu",
    "POPOVER": "popover",
    "QUERY_PARAM": "query",
    "SEARCH": "live-search",
    "SELECTION": "selection",
    "SELECTION_SCOPE": "selection-scope",
    "SLIDER_OUTPUT": "slider-output",
    "TABS": "tabs",
    "TIMELINE": "timeline",
    "TOAST": "toast",
    "TOAST_DISMISS": "dismiss-toast",
    "TOOLTIP": "tooltip",
}


def test_the_client_hooks_are_up_to_date() -> None:
    assert TARGET.read_text(encoding="utf-8") == generated(), (
        "client/hooks.js is out of date - run `make assets`"
    )


def test_the_client_hooks_hold_every_name_and_the_events_of_the_script() -> None:
    script = TARGET.read_text(encoding="utf-8")
    for name, value in vars(_hooks).items():
        if name.isupper():
            assert f'export const {name} = "{value}";' in script, name

    for name in EVENTS:
        assert f'export const {name} = "{getattr(_events, name)}";' in script, name


@pytest.mark.parametrize(("name", "value"), PUBLIC.items())
def test_the_public_hooks_keep_their_names(name: str, value: str) -> None:
    assert getattr(_hooks, name) == value
    assert getattr(components, name) == value


def test_the_animations_are_the_ones_of_the_hooks() -> None:
    assert TOAST_FADE == _hooks.TOAST_FADE == "pv-toast-fade"
    assert SPIN == _hooks.SPIN == "pv-spin"
    assert PULSE == _hooks.PULSE == "pv-pulse"
    assert ENTER == _hooks.ENTER == "pv-enter"


def test_the_easings_the_client_reads_are_tokens() -> None:
    assert {_hooks.EASE_ENTER, _hooks.EASE_EXIT} <= set(TOKENS)


def test_every_data_attribute_base_css_selects_is_a_hook() -> None:
    selected = set(re.findall(r"\[data-([a-z0-9-]+)", asset_text("paive", "base.css")))
    hooks = {value for name, value in vars(_hooks).items() if name.isupper()}
    assert len(selected) >= 5  # not vacuous: the skip link, menu, side, scroll cue, graph layer
    assert selected <= hooks, sorted(selected - hooks)


def test_the_events_the_client_script_reads_keep_their_names() -> None:
    assert (_events.READY, _events.RELEASE, _events.SHOW) == ("pv:ready", "pv:release", "pv:show")


def test_the_generator_refuses_a_name_both_modules_define(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(_hooks, "READY", "x", raising=False)
    with pytest.raises(SystemExit, match="both"):
        generated()


def test_the_generator_refuses_an_event_which_is_gone(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delattr(_events, "SHOW")
    with pytest.raises(SystemExit, match="lacks"):
        generated()


def test_the_values_the_client_compares_are_the_members_of_the_literals_of_the_components() -> None:
    from typing import get_args

    from paive.components import _base, _combobox, _overlays

    assert set(get_args(_combobox._Kind.__value__)) == {  # pyright: ignore[reportPrivateUsage]
        _hooks.COMBOBOX_SELECT,
        _hooks.COMBOBOX_MULTIPLE,
        _hooks.COMBOBOX_INPUT_KIND,
    }
    assert set(get_args(_overlays.TooltipPlacement.__value__)) == {
        _hooks.TOOLTIP_TOP,
        _hooks.TOOLTIP_BOTTOM,
    }
    assert set(get_args(_base.Anchor.__value__)) == {_hooks.ANCHOR_START, _hooks.ANCHOR_END}


def test_the_width_of_the_side_drawer_has_one_owner_which_the_client_reads() -> None:
    from paive.components import _base

    assert _base.MEDIUM == _hooks.SIDE_DRAWER
    # the side's script reads the width from hooks.js and writes none of its own
    script = (TARGET.parent / "side.js").read_text(encoding="utf-8")
    code = "\n".join(line for line in script.splitlines() if not line.lstrip().startswith("//"))
    assert "SIDE_DRAWER" in code
    assert not re.search(r"\d\s*px|-width", code)
