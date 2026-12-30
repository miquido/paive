import re
from typing import cast, get_args

import pytest

from paive.components import _buttons, _icons
from paive.components._base import Action, Size
from paive.components._buttons import button, download_button, icon_button, link_button
from paive.components._icons import ICON_NAMES, IconName, icon
from paive.markup import MarkupError, Styles, render
from tests._helpers import styles_of

HOSTILE = '"><script>alert(1)</script>'


def test_the_names_of_the_type_are_the_icons_drawn() -> None:
    assert set(get_args(IconName.__value__)) == set(_icons._SHAPES)  # pyright: ignore[reportPrivateUsage]
    assert tuple(ICON_NAMES) == get_args(IconName.__value__)
    assert len(set(ICON_NAMES)) == len(ICON_NAMES)


@pytest.mark.parametrize("name", ICON_NAMES)
def test_every_icon_is_valid_svg_on_a_24_grid_drawn_by_stroke(name: IconName) -> None:
    html = render(icon(name))
    assert html.startswith('<svg viewBox="0 0 24 24" width="24" height="24" fill="none"')
    assert 'stroke="currentColor" stroke-width="2" stroke-linecap="round"' in html
    assert 'stroke-linejoin="round"' in html
    assert html.endswith("</svg>")
    assert re.search(r"<(path|line|polyline|polygon|circle|ellipse|rect)\b", html)
    # nothing leaves the grid by more than the stroke would be cut at - every number of the
    # geometry is on the 24 by 24 canvas
    for number in re.findall(r'(?:points|d|x1|x2|y1|y2|cx|cy|rx|ry)="([^"]+)"', html):
        for value in re.findall(r"-?\d+(?:\.\d+)?", number):
            assert 0 <= float(value) <= 24


def test_an_icon_is_decoration_unless_it_has_a_label() -> None:
    html = render(icon("check"))
    assert 'aria-hidden="true"' in html
    assert 'focusable="false"' in html
    assert "role=" not in html
    assert "aria-label" not in html


def test_an_icon_with_a_label_is_an_image_named_so() -> None:
    html = render(icon("check", label="Done"))
    assert 'role="img"' in html
    assert 'aria-label="Done"' in html
    assert "aria-hidden" not in html


def test_the_label_is_escaped() -> None:
    html = render(icon("check", label=HOSTILE))
    assert "<script>" not in html


def test_an_unknown_icon_or_size_and_an_empty_label_are_refused() -> None:
    with pytest.raises(MarkupError, match="Unknown icon"):
        icon(cast(IconName, "nope"))

    with pytest.raises(MarkupError, match="size"):
        icon("check", size=cast(Size, "huge"))

    with pytest.raises(MarkupError, match="size"):
        icon("check", label="x", size=cast(Size, "huge"))

    with pytest.raises(MarkupError, match="label"):
        icon("check", label="  ")


def test_sizes_are_styles_of_the_icon() -> None:
    assert render(icon("check", size="small")) != render(icon("check", size="large"))
    assert render(icon("check")) == render(icon("check", size="medium"))


def test_sliders_draw_the_shapes_of_settings() -> None:
    assert _icons._SHAPES["sliders"] is _icons._SHAPES["settings"]  # pyright: ignore[reportPrivateUsage]
    assert render(icon("sliders")) == render(icon("settings"))


def test_the_sizes_are_fixed_in_rem() -> None:
    sheet = _icons.STYLES.stylesheet()
    for size in ("1rem", "1.25rem", "1.5rem"):
        assert f"width:{size};height:{size}" in sheet
    assert "em" not in sheet.replace("rem", "")


@pytest.mark.parametrize("name", ["key-round", "tag"])
def test_the_dot_of_an_icon_is_filled(name: IconName) -> None:
    assert '<circle cx="' in render(icon(name))
    assert 'r="0.5" fill="currentColor"' in render(icon(name))


def test_the_decorative_icons_are_built_once() -> None:
    assert icon("check") is icon("check")


@pytest.mark.parametrize("module", [_icons, _buttons], ids=["icons", "buttons"])
def test_every_style_of_the_module_is_declared(module: object) -> None:
    declared = cast(Styles, vars(module)["STYLES"]).styles
    assert {style.name for style in styles_of(module)} <= {style.name for style in declared}


def test_a_button_shows_its_icon_before_its_label() -> None:
    html = render(button("Save", icon="check"))
    assert html.index("<svg") < html.index("Save")
    assert 'aria-hidden="true"' in html


def test_a_button_without_an_icon_has_none() -> None:
    assert "<svg" not in render(button("Save"))


def test_a_download_button_shows_the_download_icon_unless_told_otherwise() -> None:
    html = render(download_button("Get", endpoint="/f"))
    assert html.index("<svg") < html.index("Get")
    assert "<svg" not in render(download_button("Get", endpoint="/f", icon=None))
    assert html != render(download_button("Get", endpoint="/f", icon="home"))


def test_a_link_button_shows_its_icon() -> None:
    html = render(link_button("Home", href="/", icon="home"))
    assert html.startswith('<a href="/"')
    assert html.index("<svg") < html.index("Home")


def test_an_icon_button_is_named_by_its_label_twice() -> None:
    html = render(icon_button("trash", "Delete item", id="del"))
    assert 'aria-label="Delete item"' in html
    assert 'title="Delete item"' in html
    assert 'type="button"' in html
    assert 'id="del"' in html
    assert "<svg" in html


def test_an_icon_button_sends_requests_as_a_button_does() -> None:
    request = Action(endpoint="items/1", method="delete")
    html = render(icon_button("trash", "Delete", request))
    assert 'hx-delete="items/1"' in html
    assert 'hx-sync="this:drop"' in html
    assert "disabled" not in html
    assert 'type="submit"' in render(icon_button("send", "Send", "submit"))


def test_an_icon_button_takes_data_and_disabled() -> None:
    html = render(icon_button("x", "Close", data={"action": "close"}, disabled=True))
    assert 'data-action="close"' in html
    assert " disabled" in html


def test_the_three_buttons_take_the_same_id_and_data() -> None:
    kept = {"id": "b", "data": {"k": "v"}}
    for html in (
        render(button("x", **kept)),
        render(icon_button("x", "x", **kept)),
        render(link_button("x", href="/", **kept)),
        render(download_button("x", endpoint="/", **kept)),
    ):
        assert 'id="b"' in html
        assert 'data-k="v"' in html

    with pytest.raises(MarkupError):
        link_button("x", href="/", id="has space")

    with pytest.raises(MarkupError):
        download_button("x", endpoint="/", id="has space")


def test_an_icon_button_refuses_an_empty_label_and_unknown_icon_or_variant() -> None:
    with pytest.raises(MarkupError, match="needs a name"):
        icon_button("x", " ")

    with pytest.raises(MarkupError, match="Unknown icon"):
        icon_button(cast(IconName, "nope"), "x")

    with pytest.raises(MarkupError, match="variant"):
        icon_button("x", "x", variant=cast(_buttons.Variant, "nope"))


def test_an_icon_button_is_a_target_of_at_least_24_pixels() -> None:
    sheet = _buttons.STYLES.stylesheet().replace(": ", ":")
    assert "{padding:0;width:2rem;flex:none}" in sheet
    assert "{width:1.5rem;min-width:24px}" in sheet
    assert "height:1.5rem;min-height:24px" in sheet
