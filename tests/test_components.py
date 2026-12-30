import inspect
import re
from collections.abc import Iterable, Mapping, MutableSet, Sequence, Set
from typing import TypeAliasType, get_args, get_origin, get_type_hints

import pytest
from haiway import State, ValidationError, ctx

from paive._hooks import SPIN
from paive.components import (
    LIST,
    MONO,
    MUTED,
    STYLES,
    Action,
    Column,
    Datum,
    NavTab,
    Option,
    Row,
    Target,
)
from paive.components import _buttons as components_buttons
from paive.components._base import (
    ACCENT_TINT,
    HEADINGS,
    NARROW,
    SPINNER,
    STATE_MOTION,
    TONE_TINTS,
    focus_ring,
)
from paive.components._buttons import (
    _BUTTON,
    _BUTTON_BLOCK,
    _BUTTON_SIZES,
    _BUTTON_VARIANTS,
    _ICON_BUTTON,
    _ICON_BUTTON_SIZES,
    button,
    copy_button,
    icon_button,
    icon_button_styles,
    link_button,
)
from paive.components._data import _BULK, _NUMERIC, code_block, table
from paive.components._feedback import (
    _BADGE,
    _MESSAGE,
    badge,
    lazy,
    loading,
    message,
    skeleton,
)
from paive.components._fields import _SWITCH, checkbox, field, number_field, select, text_area
from paive.components._forms import _FORM, filters, form
from paive.components._icons import _ICON_SIZES
from paive.components._inputs import _SEGMENT
from paive.components._layout import card, columns, stat, stats
from paive.components._navigation import nav_tabs
from paive.components._text import _TAG
from paive.markup import Child, MarkupError, Style, htmx, render
from paive.pages import page_head
from paive.texts import Texts
from tests._helpers import contrast, scheme_values
from tests._mixes import resolved

HOSTILE = '"><script>alert(1)</script>'


def _name(style: Style | None) -> str:
    assert style is not None
    return style.name


def test_button_sends_request_to_endpoint() -> None:
    html = render(
        button("Save", Action(endpoint="items/1", method="put", target="#out", swap="outerHTML"))
    )
    assert 'hx-put="items/1"' in html
    assert 'hx-target="#out"' in html
    assert 'hx-swap="outerHTML"' in html
    # never disabled - a disabled button loses the focus; repeats are dropped instead
    assert "hx-disable" not in html
    assert 'hx-sync="this:drop"' in html
    assert 'type="button"' in html
    assert _BUTTON.name in html


def test_plain_button_has_no_request() -> None:
    html = render(button("Open", variant="ghost", size="small", data={"action": "open"}))
    assert "hx-" not in html
    assert 'type="button"' in html
    assert 'data-action="open"' in html
    assert _name(_BUTTON_VARIANTS["ghost"]) in html
    assert _name(_BUTTON_SIZES["small"]) in html


def _hex(color: str, /) -> tuple[int, int, int]:
    return (int(color[1:3], 16), int(color[3:5], 16), int(color[5:7], 16))


def _mixed(first: str, second: str, share: int, /) -> str:
    # ``color-mix(in srgb, first, second share%)`` of two opaque colours
    one, two = _hex(first), _hex(second)
    return "#" + "".join(
        f"{round(a * (100 - share) / 100 + b * share / 100):02x}"
        for a, b in zip(one, two, strict=True)
    )


def _color_of(value: str, colors: Mapping[str, str], /) -> str:
    # a ``var(--token)``, ``black``, a ``#rrggbb`` or one ``color-mix(in srgb, A, B N%)`` /
    # ``(A N%, B)`` of those, as ``#rrggbb``
    value = value.strip()
    if value == "black":
        return "#000000"

    if re.fullmatch(r"#[0-9a-f]{6}", value):
        return value

    if (token := re.fullmatch(r"var\((--[\w-]+)\)", value)) is not None:
        return colors[token.group(1)]

    if (toward := re.fullmatch(r"color-mix\(in srgb, (.+) (\d+)%, (.+)\)", value)) is not None:
        first, share, second = toward.groups()
        return _mixed(_color_of(second, colors), _color_of(first, colors), int(share))

    found = re.fullmatch(r"color-mix\(in srgb, (.+), (.+?) (\d+)%\)", value)
    assert found is not None, value
    first, second, share = found.groups()
    return _mixed(_color_of(first, colors), _color_of(second, colors), int(share))


# what every rule of the pointer of a button starts with: neither disabled nor aria-disabled
ENABLED = ':not([disabled]):not([aria-disabled="true"])'


def _rule(style: Style, suffix: str, property_: str, /) -> str:
    # what ``style`` gives ``property_`` in the state ``suffix`` (``""`` outside of any state)
    for rule in style.rules:
        if rule.suffix == suffix and rule.condition is None:
            return dict(rule.declarations)[property_]

    raise AssertionError((suffix, property_))


@pytest.mark.parametrize("scheme", [0, 1], ids=["light", "dark"])
def test_the_text_of_a_button_with_a_fill_is_readable_on_it(scheme: int) -> None:
    # the danger button has the fill of its own, --pv-bad-fill, with the white of the button on it
    colors = scheme_values(scheme)
    base = _BUTTON.css.replace(": ", ":")
    danger = _BUTTON_VARIANTS["danger"].css.replace(": ", ":")
    assert ";color:var(--pv-accent-text);" in base
    assert "background:var(--pv-accent);" in base
    assert danger.split("}")[0].endswith("{background:var(--pv-bad-fill)")
    for fill in ("--pv-accent", "--pv-bad-fill"):
        assert contrast(colors["--pv-accent-text"], colors[fill]) >= 4.5, fill

    # and on every fill the pointer and a press bring
    for variant in ("primary", "danger"):
        for state in (f"{ENABLED}:hover", f"{ENABLED}:active"):
            fill = _color_of(_rule(_BUTTON_VARIANTS[variant], state, "background"), colors)
            assert contrast(colors["--pv-accent-text"], fill) >= 4.5, (variant, state)


@pytest.mark.parametrize("scheme", [0, 1], ids=["light", "dark"])
def test_the_subtle_danger_button_is_the_tokens_of_the_design_and_readable_on_its_fills(
    scheme: int,
) -> None:
    from pathlib import Path

    colors = scheme_values(scheme)
    style = _BUTTON_VARIANTS["subtle-danger"]
    # every colour is a token, none a literal
    assert _rule(style, "", "color") == "var(--pv-bad-soft-text)"
    assert _rule(style, "", "background") == "var(--pv-bad-soft)"
    assert _rule(style, f"{ENABLED}:hover", "background") == "var(--pv-bad-soft-hover)"
    assert _rule(style, f"{ENABLED}:active", "color") == "var(--pv-bad-soft-text-pressed)"
    assert _rule(style, f"{ENABLED}:active", "background") == "var(--pv-bad-soft-pressed)"
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b|light-dark", style.css)
    assert not re.search(
        r"#[0-9a-fA-F]{6}\b|light-dark", Path(components_buttons.__file__).read_text()
    )
    # the values decoded from the design file: text, then the fill of rest, hover and pressed
    assert tuple(
        colors[token]
        for token in (
            "--pv-bad-soft-text",
            "--pv-bad-soft",
            "--pv-bad-soft-hover",
            "--pv-bad-soft-text-pressed",
            "--pv-bad-soft-pressed",
        )
    ) == (
        ("#9b2219", "#fef3f2", "#fee4e2", "#80231c", "#ffcdc9")
        if scheme == 0
        else ("#ffcdc9", "#460d09", "#80231c", "#fee4e2", "#9b2219")
    )
    for text, ground in (
        ("--pv-bad-soft-text", "--pv-bad-soft"),
        ("--pv-bad-soft-text", "--pv-bad-soft-hover"),
        ("--pv-bad-soft-text-pressed", "--pv-bad-soft-pressed"),
    ):
        assert contrast(colors[text], colors[ground]) >= 4.5, (text, ground)


def test_the_subtle_danger_button_is_a_tint_with_the_ring_of_a_danger_button() -> None:
    style = _BUTTON_VARIANTS["subtle-danger"]
    assert _rule(style, "", "background") == "var(--pv-bad-soft)"
    assert "var(--pv-focus-danger)" in _rule(style, ":focus-visible", "outline")
    flat = "[disabled]{color:var(--pv-text-disabled);background:var(--pv-fill-disabled)}"
    assert flat in style.css.replace(": ", ":")
    assert "filter" not in style.css
    assert _name(style) in render(button("Delete", variant="subtle-danger"))
    assert _name(style) in render(icon_button("trash", "Delete", variant="subtle-danger"))
    assert _name(style) in render(link_button("Delete", href="/x", variant="subtle-danger"))
    assert _name(style) in STYLES.stylesheet()
    with pytest.raises(MarkupError, match="variant"):
        button("Delete", variant="loud")  # pyright: ignore[reportArgumentType]


def test_every_button_changes_colour_by_the_motion_of_a_state() -> None:
    # the base style carries it, so every variant, size and the icon button of them has it
    assert _rule(_BUTTON, "", "transition") == STATE_MOTION
    for style in (*_BUTTON_VARIANTS.values(), _ICON_BUTTON):
        assert "transition" not in style.css
    assert _BUTTON.name in render(icon_button("trash", "Delete"))
    assert "0.1s" not in _BUTTON.css


def test_the_darker_states_of_the_fills_are_mixes_with_black_and_no_filter() -> None:
    primary = _BUTTON_VARIANTS["primary"]
    assert _rule(primary, f"{ENABLED}:active", "background") == (
        "color-mix(in srgb, var(--pv-accent-hover), black 23%)"
    )
    danger = _BUTTON_VARIANTS["danger"]
    assert _rule(danger, f"{ENABLED}:hover", "background") == (
        "color-mix(in srgb, var(--pv-bad-fill), black 17%)"
    )
    assert _rule(danger, f"{ENABLED}:active", "background") == (
        "color-mix(in srgb, var(--pv-bad-fill), black 31%)"
    )
    for style in (_BUTTON, *_BUTTON_VARIANTS.values()):
        assert "filter" not in style.css


def test_only_the_primary_button_fills_with_the_hover_token_under_the_pointer() -> None:
    assert "filter" not in _BUTTON.css
    primary = _BUTTON_VARIANTS["primary"]
    assert _rule(primary, f"{ENABLED}:hover", "background") == "var(--pv-accent-hover)"
    for variant in ("secondary", "ghost", "danger", "subtle-danger"):
        assert "--pv-accent-hover" not in _BUTTON_VARIANTS[variant].css


def test_the_secondary_button_is_a_fill_and_the_ghost_one_has_none_at_rest() -> None:
    secondary = _BUTTON_VARIANTS["secondary"].css.replace(": ", ":")
    assert "{color:var(--pv-text);background:var(--pv-fill)" in secondary
    assert f"{ENABLED}:hover{{background:var(--pv-fill-hover)}}" in secondary
    assert f"{ENABLED}:active{{background:var(--pv-fill-pressed)}}" in secondary
    ghost = _BUTTON_VARIANTS["ghost"].css.replace(": ", ":")
    assert "{color:var(--pv-text);background:transparent}" in ghost
    # no border at rest: the edge is the transparent one of every button
    assert "--pv-border" not in ghost
    assert f"{ENABLED}:hover{{background:var(--pv-fill-ghost-hover)}}" in ghost
    assert f"{ENABLED}:active{{background:var(--pv-fill-ghost-pressed)}}" in ghost
    # the fill is the shape and the hover, so neither lightens by a filter
    assert "filter" not in secondary
    assert "filter" not in ghost


def test_a_disabled_button_is_flat_and_does_not_answer_to_the_pointer() -> None:
    # a button is disabled by the attribute or by aria-disabled, the look is the same
    for attribute in ("[disabled]", '[aria-disabled="true"]'):
        flat = f"{attribute}{{color:var(--pv-text-disabled);background:var(--pv-fill-disabled)}}"
        for variant in ("primary", "secondary", "danger", "subtle-danger"):
            assert flat in _BUTTON_VARIANTS[variant].css.replace(": ", ":"), (variant, attribute)

        assert f"{attribute}{{color:var(--pv-text-disabled)}}" in _BUTTON_VARIANTS[
            "ghost"
        ].css.replace(": ", ":")
        assert f"{attribute}{{cursor:not-allowed}}" in _BUTTON.css.replace(": ", ":")
    # no dimming of a disabled one, whatever its look
    assert "opacity" not in _BUTTON.css.replace(": ", ":").split("[disabled]{")[1].split("}")[0]
    # the bar of the bulk actions adds no look of its own to a button without a selection
    assert "aria-disabled" not in _BULK.css
    # every rule of the pointer leaves a disabled button alone, whichever way it says so
    for variant in ("primary", "secondary", "ghost", "danger", "subtle-danger"):
        for selector in re.findall(
            r"\.[\w-]+((?::[\w()\[\]=\"-]+)+)\{", _BUTTON_VARIANTS[variant].css
        ):
            if ":hover" in selector or ":active" in selector:
                assert selector.startswith(ENABLED), (
                    variant,
                    selector,
                )


def test_the_focus_ring_of_every_control_is_the_focus_token() -> None:
    assert focus_ring(2) == {"outline": "2px solid var(--pv-focus)", "outline-offset": "2px"}
    for style, custom in ((_SEGMENT, "--seg-focus"), (_SWITCH, "--mark-focus")):
        assert f"{custom}:var(--pv-focus);" in style.css.replace(": ", ":")


def test_the_danger_button_has_the_focus_ring_of_its_own() -> None:
    assert "var(--pv-focus-danger)" in _BUTTON_VARIANTS["danger"].css
    assert ":focus-visible{outline:2px solid var(--pv-focus-danger)" in _BUTTON_VARIANTS[
        "danger"
    ].css.replace(": ", ":")
    assert "var(--pv-focus)" in _BUTTON.css
    # both rules are of the same specificity: the danger ring wins only by coming later
    sheet = STYLES.stylesheet()
    base = sheet.index(f".{_BUTTON.name}:focus-visible")
    danger = sheet.index(f".{_BUTTON_VARIANTS['danger'].name}:focus-visible")
    assert base < danger


def _declared(style: Style, property_: str, /) -> str | None:
    # what a style gives ``property_`` outside of any condition: a token or a mix of them
    found = re.search(rf"[{{;]{property_}:(var\(--[\w-]+\)|color-mix\([^;}}]*)", style.css)
    return None if found is None else found.group(1)


@pytest.mark.parametrize("scheme", [0, 1], ids=["light", "dark"])
@pytest.mark.parametrize(
    ("base", "tones"),
    [(_BADGE, TONE_TINTS), (_TAG, TONE_TINTS), (_BADGE, {"accent": ACCENT_TINT})],
    ids=["badge", "tag", "badge-accent"],
)
def test_the_text_of_a_badge_and_a_tag_is_readable_on_their_tint(
    scheme: int, base: Style, tones: Mapping[str, Style | None]
) -> None:
    colors = scheme_values(scheme)
    # a tint is read over the surface and over the page
    for tone, style in tones.items():
        text = (style and _declared(style, "color")) or _declared(base, "color")
        ground = (style and _declared(style, "background")) or _declared(base, "background")
        assert text is not None
        assert ground is not None
        for under in ("--pv-surface", "--pv-bg"):
            tint = resolved(ground, colors, colors[under])
            assert contrast(resolved(text, colors, tint), tint) >= 4.5, (tone, text, ground, under)


@pytest.mark.parametrize("scheme", [0, 1], ids=["light", "dark"])
def test_the_text_of_a_message_is_readable_on_its_tint(scheme: int) -> None:
    colors = scheme_values(scheme)
    for tone, style in TONE_TINTS.items():
        text = (style and _declared(style, "color")) or _declared(_MESSAGE, "color")
        ground = (style and _declared(style, "background")) or _declared(_MESSAGE, "background")
        assert text is not None
        assert ground is not None
        for under in ("--pv-surface", "--pv-bg"):
            tint = resolved(ground, colors, colors[under])
            assert contrast(resolved(text, colors, tint), tint) >= 4.5, (tone, text, ground, under)


def test_submit_button_has_no_request() -> None:
    html = render(button("Go", "submit"))
    assert 'type="submit"' in html
    assert "hx-" not in html


def test_request_button_carries_its_options() -> None:
    html = render(
        button(
            "Go",
            Action(endpoint="x", method="delete", target="#t", confirm="Sure?", include="#f"),
        )
    )
    assert 'type="button"' in html
    assert 'hx-delete="x"' in html
    assert 'hx-target="#t"' in html
    assert 'hx-confirm="Sure?"' in html
    assert 'hx-include="#f"' in html
    assert "hx-disable" not in html
    assert 'hx-sync="this:drop"' in html


def test_button_confirm_and_escaping() -> None:
    html = render(button(HOSTILE, Action(endpoint="x", method="delete", confirm=HOSTILE)))
    assert "<script>" not in html
    assert "hx-delete" in html
    assert "hx-confirm" in html


def test_button_refuses_unsafe_endpoint() -> None:
    with pytest.raises(MarkupError):
        button("x", Action(endpoint="javascript:alert(1)", method="post"))


def test_link_button_and_others() -> None:
    assert 'href="oauth/x"' in render(link_button("Go", href="oauth/x", block=True))
    assert 'role="alert"' in render(message("bad", tone="error"))
    assert 'role="status"' in render(message("ok", tone="success"))
    assert _name(TONE_TINTS["warning"]) in render(badge("beta", tone="warning"))
    assert _name(ACCENT_TINT) in render(badge("running", tone="accent"))
    assert "<h3>Title</h3>" in render(card(htmx.p("body"), title="Title"))


def test_field_and_form() -> None:
    html = render(
        form(
            field("Name", name="name", required=True, hint=HOSTILE),
            button("Send", "submit"),
            endpoint="send",
            target="#out",
        )
    )
    assert 'hx-post="send"' in html
    assert "hx-disable" not in html
    assert 'hx-sync="this:drop"' in html
    assert "<script>" not in html
    assert '<label for="pv-name"' in html
    assert 'hx-disable="find button"' in render(form(endpoint="x", disable="find button"))


def test_field_connects_its_label_hint_and_error_by_ids() -> None:
    html = render(field("Name", name="name", error="Taken"))
    assert '<label for="pv-name"' in html
    assert 'id="pv-name"' in html
    assert 'aria-describedby="pv-name-error"' in html
    assert 'id="pv-name-error"' in html
    assert 'role="alert"' not in html  # the control is described by it - only live fields alert
    # the notes are outside of the label, so they are not part of the accessible name
    assert html.index("</label>") < html.index("Taken")
    # an error replaces the hint
    assert 'id="pv-name-hint"' not in render(field("Name", name="name", hint="Short", error="T"))
    only_hint = render(field("Name", name="name", hint="Short"))
    assert 'aria-describedby="pv-name-hint"' in only_hint
    assert "pv-name-error" not in only_hint
    bare = render(field("Name", name="name"))
    assert "aria-describedby" not in bare
    assert "-hint" not in bare


def test_the_id_of_a_control_is_given_or_derived_from_its_name() -> None:
    html = render(field("Name", name="name", id="first-name", hint="h"))
    assert '<label for="first-name"' in html
    assert 'id="first-name"' in html
    assert 'name="name"' in html
    assert 'aria-describedby="first-name-hint"' in html
    for build in (
        lambda value: field("N", name="n", id=value),
        lambda value: checkbox("N", name="n", id=value),
        lambda value: select("N", name="n", options=("a",), id=value),
        lambda value: text_area("N", name="n", id=value),
    ):
        with pytest.raises(MarkupError):
            build('a"b')
        with pytest.raises(MarkupError):
            build("a b")


def test_a_derived_id_is_prefixed_and_a_checkbox_group_gets_distinct_ids() -> None:
    assert 'id="pv-tone"' in render(select("Tone", name="tone", options=("a",)))
    assert 'id="pv-note"' in render(text_area("Note", name="note"))
    # the same name twice needs ids of their own, the default is the one of the name
    group = render(
        htmx.div(
            checkbox("A", name="tag", value="a", id="tag-a"),
            checkbox("B", name="tag", value="b", id="tag-b"),
        )
    )
    assert 'id="tag-a"' in group
    assert 'id="tag-b"' in group
    assert 'id="pv-tag"' in render(checkbox("A", name="tag", value="a"))
    # the value of a checkbox may hold what an id cannot - the id does not use it
    assert 'id="pv-n"' in render(checkbox("N", name="n", value="a b"))
    assert 'id="mine"' in render(checkbox("N", name="n", value="a b", id="mine"))


def test_field_error_marks_the_input() -> None:
    html = render(number_field("Port", name="port", step=1, error=HOSTILE))
    assert 'aria-invalid="true"' in html
    assert 'step="1"' in html
    assert "<script>" not in html
    assert "aria-invalid" not in render(field("Port", name="port"))


def test_checkbox_select_and_text_area() -> None:
    checked = render(checkbox("Streaming", name="streaming", checked=True, hint="h"))
    assert 'type="checkbox"' in checked
    assert 'value="true" checked' in checked
    assert "checked" not in render(checkbox("Streaming", name="streaming"))
    assert 'id="pv-streaming"' in checked
    assert 'aria-describedby="pv-streaming-hint"' in checked
    assert 'id="pv-streaming-hint"' in checked
    assert 'aria-describedby="stream-error"' in render(
        checkbox("Streaming", name="streaming", id="stream", error="e")
    )

    optional = render(select("Tone", name="tone", options=("formal", HOSTILE), value="formal"))
    assert '<option value=""></option>' in optional  # nothing chosen is possible
    assert '<option value="formal" selected>formal</option>' in optional
    assert "<script>" not in optional
    assert '<label for="pv-tone"' in optional
    assert '<option value="" selected>Choose</option>' in render(
        select("Tone", name="tone", options=("a",), placeholder="Choose")
    )
    required = render(select("Tone", name="tone", options=("a",), required=True))
    assert '<option value="" selected></option>' in required  # chosen first, or required is moot

    area = render(text_area("Data", name="data", value=HOSTILE, mono=True, error="bad"))
    assert 'spellcheck="false"' in area
    assert "&lt;script&gt;" in area
    assert 'aria-invalid="true"' in area
    assert '<label for="pv-data"' in area
    assert 'aria-describedby="pv-data-error"' in area
    assert "maxlength" not in area
    assert 'maxlength="40"' in render(text_area("Data", name="data", max_length=40))


def test_button_request_options_and_look() -> None:
    html = render(
        button(
            "Go",
            Action(endpoint="x", method="post", include="#f", disable=None, push_url=True),
            block=True,
        )
    )
    assert _BUTTON_BLOCK.name in html
    assert 'hx-include="#f"' in html
    assert "hx-push-url" in html
    assert "hx-disable" not in html
    assert 'hx-disable="#x"' in render(
        button("Go", Action(endpoint="x", method="post", disable="#x"))
    )
    assert 'id="go"' in render(button("Go", Action(endpoint="x", method="post"), id="go"))


def test_pending_requests_show_on_buttons_and_on_the_submit_buttons_of_forms() -> None:
    flight = '[class~="htmx-request"]'
    within = f'{flight} button[type="submit"]'
    ring = {rule.suffix: rule.declarations for rule in _BUTTON.rules}
    submit = {rule.suffix: rule.declarations for rule in _FORM.rules}
    assert flight in ring
    # a form in flight gives its submit buttons the ring of a button's own request - the same
    # declarations, and no dimming
    for part in ("", " > svg", "::before"):
        assert submit[f"{within}{part}"] == ring[f"{flight}{part}"], part

    assert "opacity" not in _FORM.css


def test_the_small_button_keeps_a_target_of_24_pixels() -> None:
    small = _BUTTON_SIZES["small"]
    assert small is not None
    assert "min-height:24px" in small.css.replace(" ", "")


def test_a_button_has_the_height_and_padding_of_its_size_with_or_without_an_icon() -> None:
    # the height is declared, not the sum of a line and a padding, so an icon cannot make it taller
    small = _BUTTON_SIZES["small"]
    assert small is not None
    assert _rule(_BUTTON, "", "height") == "2rem"
    assert _rule(small, "", "height") == "1.5rem"
    assert _rule(_BUTTON, "", "box-sizing") == "border-box"
    # the edge takes 1px of the padding, the width is the label and 12px (8px) on each side
    assert _rule(_BUTTON, "", "padding") == "0 calc(0.75rem - 1px)"
    assert _rule(small, "", "padding") == "0 calc(0.5rem - 1px)"
    assert _rule(_BUTTON, "", "border") == "1px solid transparent"
    assert (_rule(_BUTTON, "", "gap"), _rule(small, "", "gap")) == ("0.5rem", "0.25rem")
    assert _rule(_BUTTON, "", "font-size") == "0.875rem"
    assert _rule(small, "", "font-size") == "0.75rem"
    assert _rule(_BUTTON, "", "font-weight") == _rule(small, "", "font-weight") == "500"
    for style in (_BUTTON, small):
        assert "min-width" not in style.css
    # the icon is the 1rem of the boards in both sizes (the line box of a text is 16px)
    icon = _name(_ICON_SIZES["small"])
    for size in ("small", "medium"):
        for html in (
            render(button("Go", icon="plus", size=size)),
            render(icon_button("plus", "Add", size=size)),
            render(link_button("Go", href="/x", icon="plus", size=size)),
            render(copy_button(value="x", size=size)),
        ):
            assert icon in html, size


def test_an_icon_button_is_a_square_of_the_height_of_a_button() -> None:
    small = _ICON_BUTTON_SIZES["small"]
    assert small is not None
    assert _rule(_ICON_BUTTON, "", "padding") == "0"
    assert _rule(_ICON_BUTTON, "", "width") == "2rem"
    assert _rule(small, "", "width") == "1.5rem"
    # a target of 24px whatever the root size is (WCAG 2.5.8)
    assert _rule(small, "", "min-width") == "24px"
    for size, side in (("medium", "2rem"), ("small", "1.5rem")):
        declared = [
            dict(rule.declarations)
            for style in icon_button_styles("ghost", size)
            for rule in style.rules
            if rule.suffix == "" and rule.condition is None
        ]
        # the last word on each side is the one the browser takes
        height = [rule["height"] for rule in declared if "height" in rule]
        width = [rule["width"] for rule in declared if "width" in rule]
        assert height[-1] == width[-1] == side, size


def test_a_button_in_flight_shows_a_ring_in_place_of_its_icon_and_keeps_its_label() -> None:
    selectors = {
        rule.suffix: dict(rule.declarations) for rule in _BUTTON.rules if rule.condition is None
    }
    busy = '[class~="htmx-request"]'
    assert selectors[busy] == {
        "cursor": "progress",
        "--button-flow": "row",
        "--button-across": "center",
    }
    assert selectors[f"{busy} > svg"] == {"display": "none"}
    ring = selectors[f"{busy}::before"]
    # the ring of 14px takes the place of the icon of 16px, so the width does not jump
    assert (ring["width"], ring["height"], ring["margin"]) == ("0.875rem", "0.875rem", "0.0625rem")
    assert ring["animation"] == "var(--button-spin)"
    assert selectors[""]["--button-spin"] == f"{SPIN} {SPINNER}"
    # it turns with less motion too (a ring which stood still would look stuck), and no button is
    # dimmed or filtered
    assert {rule.condition for rule in _BUTTON.rules} == {None, NARROW}
    assert "opacity" not in _BUTTON.css
    # the label is never hidden, and the button is not disabled by a request
    assert " > span" not in _BUTTON.css
    assert "disabled" not in render(button("Go", Action(endpoint="x", method="post")))


def test_a_button_has_no_literal_font_size() -> None:
    from pathlib import Path

    source = Path(components_buttons.__file__).read_text()
    assert "font_size" not in source
    assert "font-size" not in source


def test_a_reset_button_is_a_native_reset_button() -> None:
    html = render(button("Discard", "reset", variant="ghost"))
    assert 'type="reset"' in html
    assert "hx-" not in html
    assert 'type="submit"' in render(button("Save", "submit"))
    assert 'type="button"' in render(button("Plain"))


def test_table_aligns_numbers_and_marks_the_current_row() -> None:
    html = render(
        table(
            ("Name", Column(name="Count", numeric=True)),
            (("a", 1), Row(cells=(HOSTILE, 2), current=True, data={"row": "b"})),
            label="Things",
        )
    )
    assert '<th scope="col">Name</th>' in html
    assert html.count(_NUMERIC.name) == 3
    # the head of a numeric column is marked too - the table's own th rule would beat its class
    assert html.count("data-numeric") == 1
    assert 'data-numeric=""' in html.split("</th>")[1]
    assert 'aria-current="true" data-row="b"' in html
    assert "aria-selected" not in html
    assert HOSTILE not in html
    assert 'aria-label="Things"' in html
    assert "Nothing here." in render(table(("Name",), (), label="T", empty="Nothing here."))


def test_table_refuses_rows_not_matching_the_columns() -> None:
    with pytest.raises(MarkupError):
        table(("Name", "Count"), (("a",),), label="T")
    with pytest.raises(MarkupError):
        table(("Name",), (("a", 1),), label="T")


def test_row_refuses_a_text_for_cells() -> None:
    with pytest.raises(ValidationError):
        Row(cells="abc")


def test_tabs_mark_the_current_one() -> None:
    items = (NavTab(label="A", endpoint="panel/a"), NavTab(label="B", endpoint="panel/b"))
    html = render(nav_tabs(*items, current="panel/b", target=Target(id="p"), label="T"))
    assert html.startswith("<nav ")
    assert 'aria-label="T"' in html
    assert "role=" not in html
    assert "aria-selected" not in html
    assert html.count("aria-current") == 1
    assert 'aria-current="true" hx-get="panel/b"' in html
    assert html.count('hx-target="#p"') == 2
    # the Target gives each tab a stable id for the focus to return to after the swap
    assert 'id="p-tab-0"' in html
    assert 'id="p-tab-1"' in html


def test_tabs_refuse_an_unknown_current() -> None:
    with pytest.raises(MarkupError):
        nav_tabs(
            NavTab(label="A", endpoint="panel/a"),
            current="panel/z",
            target=Target(id="p"),
            label="T",
        )


def test_unknown_variant_tone_and_size_are_markup_errors() -> None:
    with pytest.raises(MarkupError):
        button("x", variant="nope")  # pyright: ignore[reportArgumentType]
    with pytest.raises(MarkupError):
        button("x", size="huge")  # pyright: ignore[reportArgumentType]
    with pytest.raises(MarkupError):
        message("x", tone="nope")  # pyright: ignore[reportArgumentType]
    with pytest.raises(MarkupError):
        badge("x", tone="nope")  # pyright: ignore[reportArgumentType]
    with pytest.raises(MarkupError):
        columns(htmx.div("a"), layout="nope")  # pyright: ignore[reportArgumentType]


# the script tells the end of the edit of a date (e2e/filters.spec.mjs)
FILTERS_TRIGGER = "submit, change target:select, change target:input:read-only, pv:edit-left"


def test_stats_filters_code_and_columns() -> None:
    assert "<span>runs</span><strong>12</strong>" in render(stats(stat("runs", value="12")))
    found = render(filters(field("Q", name="q"), endpoint="items", target="#items", label="Find"))
    assert 'role="search"' in found
    assert 'hx-get="items"' in found
    assert f'hx-trigger="{FILTERS_TRIGGER}"' in found
    assert "&lt;script&gt;" in render(code_block(HOSTILE))
    assert render(columns(htmx.div("a"), layout="even")).startswith("<div class=")
    assert render(columns(htmx.div("a"), layout="even")) != render(columns(htmx.div("a")))


def test_page_head_writes_the_script_it_is_given_with_its_data() -> None:
    script = htmx.inline_script("run();", data={"login": "/in/"})
    head = render(page_head("T", base="/", script=script))
    assert '<script data-login="/in/">run();</script>' in head
    assert head.index("assets/paive.js") < head.index("run();")
    bare = render(page_head("T", base="/"))
    assert bare.count("<script") == 1
    assert "<style>" not in bare


def test_every_style_of_the_components_is_declared() -> None:
    import re
    from importlib import import_module
    from pkgutil import iter_modules

    from paive import components
    from paive.markup import Style

    declared = {style.name for style in components.STYLES.styles}
    # every style defined in the modules, found by what it is - a new one cannot be forgotten
    defined: MutableSet[str] = set()
    for info in iter_modules(components.__path__):
        for value in vars(import_module(f"{components.__name__}.{info.name}")).values():
            if isinstance(value, Style):
                defined.add(value.name)

            elif isinstance(value, dict):
                defined.update(item.name for item in value.values() if isinstance(item, Style))  # pyright: ignore[reportUnknownVariableType, reportUnknownMemberType]

    assert defined <= declared

    # and every one a component writes into a page is one of them
    html = render(
        htmx.fragment(
            button(
                "a",
                Action(endpoint="x", method="post"),
                variant="danger",
                size="small",
                block=True,
            ),
            link_button("b", href="x"),
            form(
                field("c", name="c", hint="h", error="e"),
                checkbox("d", name="d"),
                select("e", name="e", options=("a",)),
                text_area("f", name="f", mono=True),
                endpoint="x",
            ),
            *(message("m", tone=tone) for tone in ("info", "success", "warning", "error")),
            *(badge("b", tone=tone) for tone in ("info", "success", "warning", "error")),
            card(title="t"),
        )
    )
    used = set(re.findall(r"pv-[0-9a-f]{16}", html))
    assert used and used <= declared


def test_lazy_asks_once_as_it_appears_and_is_replaced_by_the_answer() -> None:
    html = render(lazy(skeleton(2), endpoint="/figures", id="figures"))

    assert html == (
        '<div id="figures" hx-get="/figures" hx-trigger="load" hx-swap="outerHTML">'
        f"{render(skeleton(2))}</div>"
    )


@pytest.mark.asyncio
async def test_lazy_without_a_placeholder_shows_the_loading_notice_of_the_texts() -> None:
    html = render(lazy(endpoint="/figures"))

    assert html == (
        f'<div hx-get="/figures" hx-trigger="load" hx-swap="outerHTML">{render(loading())}</div>'
    )
    async with ctx.scope("t", Texts(loading_label="Wird geladen…")):
        assert "Wird geladen…</p>" in render(lazy(endpoint="/figures"))


@pytest.mark.asyncio
@pytest.mark.parametrize("placeholder", [None, "", "  ", htmx.fragment()])
async def test_lazy_whose_placeholder_renders_nothing_shows_the_loading_notice(
    placeholder: Child,
) -> None:
    assert render(lazy(placeholder, endpoint="/figures")) == render(lazy(endpoint="/figures"))


def test_muted_is_declared_and_loading_uses_it() -> None:
    assert MUTED.name in {style.name for style in STYLES.styles}
    placeholder = render(loading())
    assert placeholder.startswith("<p ")
    assert f'class="{MUTED.name}"' in placeholder
    assert "Loading…</p>" in placeholder
    assert 'role="status"' in placeholder
    assert "Waiting…</p>" in render(loading("Waiting…"))


def test_target_is_an_id_and_its_selector() -> None:
    target = Target(id="notes")
    assert target.selector == "#notes"
    assert render(htmx.div(id=target.id)) == '<div id="notes"></div>'


@pytest.mark.parametrize("identifier", ["a b", "x;y", "", '"x', "a>b"])
def test_target_refuses_an_id_unsafe_in_a_selector(identifier: str) -> None:
    with pytest.raises(ValidationError):
        Target(id=identifier)


def test_components_take_a_target_or_a_selector() -> None:
    target = Target(id="notes")
    items = (NavTab(label="A", endpoint="panel/a"),)

    def request(value: str | Target) -> str:
        return render(button("Go", Action(endpoint="go", method="post", target=value)))

    def a_form(value: str | Target) -> str:
        return render(form(endpoint="go", target=value))

    def a_filters(value: str | Target) -> str:
        return render(filters(endpoint="go", target=value, label="L"))

    for build in (request, a_form, a_filters):
        assert build(target) == build("#notes")
        assert 'hx-target="#notes"' in build(target)
        assert 'hx-target="closest tr"' in build("closest tr")

    # the tabs need the Target: its id gives each tab one of its own
    html = render(nav_tabs(*items, current="panel/a", target=target, label="T"))
    assert 'hx-target="#notes"' in html


def test_field_limits_its_length() -> None:
    assert 'maxlength="40"' in render(field("Name", name="name", max_length=40))
    limited = render(field("Name", name="name", max_length=40))
    assert "<span" not in limited  # no hint of its own
    assert "maxlength" not in render(field("Name", name="name"))


def test_select_refuses_a_value_outside_of_its_options() -> None:
    with pytest.raises(MarkupError):
        select("Tone", name="tone", options=("a", "b"), value="c")

    assert 'value="b" selected' in render(
        select("Tone", name="tone", options=("a", "b"), value="b")
    )


def test_mono_and_list_styles_are_declared() -> None:
    declared = {style.name for style in STYLES.styles}
    assert {MONO.name, LIST.name} <= declared


def test_a_form_asks_to_be_reset_by_the_marker_the_client_script_reads() -> None:
    from paive.components import FORM_RESET

    assert f"data-{FORM_RESET}" in render(form(endpoint="x", reset=True))
    assert "data-" not in render(form(endpoint="x"))


def test_card_and_dialog_titles_take_the_level_of_their_place() -> None:
    assert "<h3>T</h3>" in render(card(title="T"))
    for level in HEADINGS:
        assert f"<h{level}>T</h{level}>" in render(card(title="T", heading_level=level))

    for level in (0, 1, 7):
        with pytest.raises(MarkupError, match="2, 3, 4, 5, 6"):
            card(title="T", heading_level=level)  # pyright: ignore[reportArgumentType]


def test_a_form_sends_with_the_methods_which_have_a_body() -> None:
    for method in ("post", "put", "patch", "delete"):
        assert f"hx-{method}=" in render(form(endpoint="x", method=method))

    for method in ("get", "GET", "query", ""):
        with pytest.raises(MarkupError, match="not"):
            form(endpoint="x", method=method)  # pyright: ignore[reportArgumentType]


def test_a_request_writes_the_attribute_of_its_method_and_never_another() -> None:
    for method in ("get", "post", "put", "patch", "delete"):
        assert next(iter(Action(endpoint="x", method=method).attributes())) == f"hx_{method}"

    # a method which is none of them cannot be made - ``attributes`` has no branch to send it with
    with pytest.raises(ValidationError):
        Action(endpoint="x", method="head")  # pyright: ignore[reportArgumentType]


def test_nav_tabs_replace_a_running_request_with_the_newer_click() -> None:
    html = render(
        nav_tabs(
            NavTab(label="A", endpoint="a"),
            NavTab(label="B", endpoint="b"),
            current="a",
            target=Target(id="p"),
            label="T",
        )
    )
    assert html.count('hx-sync="closest nav:replace"') == 2


def test_a_table_is_always_in_a_named_focusable_scrolling_region() -> None:
    wrapped = render(table(("A",), [("x",)], label="Runs"))
    assert wrapped.startswith("<div")
    assert 'role="region"' in wrapped
    assert 'tabindex="0"' in wrapped
    # the name is on the region alone: on the table too it would be announced twice
    assert wrapped.count('aria-label="Runs"') == 1
    assert wrapped.index('aria-label="Runs"') < wrapped.index("<table")
    with pytest.raises(TypeError):
        table(("A",), [("x",)])  # pyright: ignore[reportCallIssue]

    code = render(code_block("x", label="Payload"))
    assert 'role="region"' in code
    assert 'aria-label="Payload"' in code
    assert 'tabindex="0"' in code
    assert "tabindex" not in render(code_block("x"))
    assert "aria-label" not in render(code_block("x"))


def test_a_required_control_marks_its_label_visibly_and_not_for_assistive_technology() -> None:
    mark = '<span aria-hidden="true" class="'
    for control in (
        field("Name", name="n", required=True),
        select("Tone", name="t", options=("a",), required=True),
        text_area("Notes", name="o", required=True),
    ):
        html = render(control)
        label = html[html.index("<label") : html.index("</label>")]
        assert mark in label
        assert ">*</span>" in label
        assert " required" in html

    for control in (
        field("Name", name="n"),
        select("Tone", name="t", options=("a",)),
        text_area("Notes", name="o"),
    ):
        assert ">*</span>" not in render(control)


@pytest.mark.parametrize("method", ["get", "post", "put", "patch", "delete"])
def test_a_request_writes_its_endpoint_under_the_attribute_of_its_method(method: str) -> None:
    attributes = Action(endpoint="items", method=method, swap="outerHTML").attributes()  # pyright: ignore[reportArgumentType]
    assert attributes[f"hx_{method}"] == "items"  # pyright: ignore[reportTypedDictNotRequiredAccess]
    # the endpoint stays first, as the attributes are written in the order given
    assert next(iter(attributes)) == f"hx_{method}"
    assert render(htmx.div(**attributes)).startswith(
        f'<div hx-{method}="items" hx-swap="outerHTML"'
    )


def test_a_filters_lets_its_newest_request_replace_a_running_one() -> None:
    # an older answer to a filter is stale
    written = render(filters(endpoint="items", target="#items", label="Filters"))
    assert 'hx-sync="this:replace"' in written


def test_a_filters_takes_a_typed_trigger_as_an_action_does() -> None:
    from paive.markup import Poll, Trigger

    typed = render(
        filters(endpoint="i", target="#i", label="F", trigger=Trigger(event="keyup", delay="300ms"))
    )
    assert 'hx-trigger="keyup delay:300ms"' in typed
    assert 'hx-trigger="every 5s"' in render(
        filters(endpoint="i", target="#i", label="F", trigger=Poll(every="5s"))
    )


def test_enter_in_a_search_field_sends_one_request() -> None:
    # Enter fires change and submit, the second would abort the first: the text fields do not
    # trigger on change - the choices which have no Enter do
    written = render(filters(endpoint="items", target="#items", label="Filters"))
    assert f'hx-trigger="{FILTERS_TRIGGER}"' in written
    assert 'hx-trigger="submit"' in render(
        filters(endpoint="i", target="#i", label="F", trigger="submit")
    )


def test_ui_exposes_every_component_as_the_function_of_its_module() -> None:
    from importlib import import_module
    from pkgutil import iter_modules

    from paive import components
    from paive.components import ui

    expected = {
        "accordion",
        "avatar",
        "avatar_group",
        "back_link",
        "badge",
        "bar_chart",
        "breadcrumbs",
        "bulk_actions",
        "button",
        "button_group",
        "card",
        "chat_closed",
        "chat_composer",
        "chat_earlier",
        "chat_log",
        "chat_message",
        "chat_notice",
        "chat_step",
        "chat_stream",
        "checkbox",
        "checkbox_group",
        "checkbox_set",
        "code",
        "code_block",
        "columns",
        "combobox",
        "confirm_dialog",
        "copy_button",
        "copy_value",
        "date_field",
        "datetime_field",
        "dialog",
        "dialog_body",
        "disclosure",
        "divider",
        "donut_chart",
        "download_button",
        "drop_zone",
        "edit_form",
        "editable",
        "empty_state",
        "error_summary",
        "field",
        "field_target",
        "fields_of",
        "fieldset",
        "file_field",
        "filter_button",
        "filters",
        "flow",
        "form",
        "form_actions",
        "graph",
        "grid",
        "grouped_bar_chart",
        "header_bar",
        "heading",
        "hidden",
        "hstack",
        "icon",
        "icon_button",
        "image",
        "json_block",
        "json_editor",
        "json_view",
        "key_values",
        "kbd",
        "lazy",
        "line_chart",
        "link",
        "link_button",
        "list_row",
        "list_view",
        "load_more",
        "loading",
        "logo",
        "markdown",
        "markdown_editor",
        "menu",
        "message",
        "meter",
        "model_form",
        "month_field",
        "multi_select",
        "nav_list",
        "nav_tabs",
        "number_field",
        "open_dialog",
        "pagination",
        "popover",
        "password_field",
        "progress",
        "radio_group",
        "region",
        "scroll_area",
        "search",
        "section",
        "segmented",
        "select",
        "sheet",
        "skeleton",
        "slider",
        "spacer",
        "sparkline",
        "spinner",
        "split_view",
        "stat",
        "stats",
        "steps",
        "suggested",
        "switch",
        "table",
        "table_rows",
        "tabs",
        "tag",
        "text",
        "text_area",
        "text_diff",
        "time_field",
        "timeline",
        "timeline_entries",
        "toast",
        "toast_region",
        "toolbar",
        "tooltip",
        "typing",
        "unsaved_status",
        "value_list",
        "visually_hidden",
        "vstack",
        "waterfall",
        "week_field",
    }
    exposed = {name for name in vars(ui) if not name.startswith("_")}
    assert exposed == expected
    modules = [
        import_module(f"{components.__name__}.{info.name}")
        for info in iter_modules(components.__path__)
        if info.name != "_namespace"
    ]
    for name in expected:
        owners = [module for module in modules if getattr(module, name, None) is getattr(ui, name)]
        assert owners, name

    assert ui.button is button
    assert ui.filters is filters
    assert ui.nav_tabs is nav_tabs
    assert "pv-" in render(ui.card(title="t"))


def test_the_components_do_not_export_the_flat_functions() -> None:
    from paive import components

    flat = {"button", "card", "tabs", "toolbar", "nav_tabs", "filters"}
    assert not flat & set(components.__all__)


def test_styles_of_the_components_hold_the_styles_of_every_module() -> None:
    from importlib import import_module
    from pkgutil import iter_modules

    from paive import components
    from paive.markup import Styles

    declared = {style.name for style in components.STYLES.styles}
    found = 0
    for info in iter_modules(components.__path__):
        own = getattr(import_module(f"{components.__name__}.{info.name}"), "STYLES", None)
        if isinstance(own, Styles):
            found += 1
            assert {style.name for style in own.styles} <= declared, info.name

    assert found == 28


def test_filters_and_nav_tabs_keep_the_behaviour_of_toolbar_and_tabs() -> None:
    from paive import components

    assert not hasattr(components, "tabs")
    assert not hasattr(components, "toolbar")
    html = render(filters(endpoint="items", target=Target(id="rows"), label="F"))
    assert 'role="search"' in html
    assert 'hx-target="#rows"' in html
    assert 'hx-sync="this:replace"' in html
    nav = render(
        nav_tabs(
            NavTab(label="A", endpoint="a"),
            NavTab(label="B", endpoint="b"),
            current="b",
            target=Target(id="p"),
            label="T",
        )
    )
    assert nav.count('aria-current="true"') == 1
    assert 'id="p-tab-1"' in nav


def test_a_disabled_button_is_disabled_and_not_progressing() -> None:
    from paive.components._buttons import _BUTTON  # pyright: ignore[reportPrivateUsage]

    assert " disabled" in render(button("x", disabled=True))
    assert "disabled" not in render(button("x"))
    css = _BUTTON.css.replace(" ", "")
    assert "[disabled]{cursor:not-allowed" in css or "[disabled]{cursor:not-allowed;" in css


def test_the_sync_strategies_are_written_once() -> None:
    from pathlib import Path

    from paive import components
    from paive.components._base import SYNC_DROP, SYNC_REPLACE

    assert (SYNC_DROP, SYNC_REPLACE) == ("this:drop", "this:replace")
    folder = Path(components.__file__).parent
    for path in folder.glob("*.py"):
        if path.name != "_base.py":
            assert '"this:' not in path.read_text(), path.name


def test_a_form_takes_data_attributes_beside_its_reset_marker() -> None:
    from paive.components import FORM_RESET

    html = render(form(endpoint="x", reset=True, data={"mine": ""}))
    assert 'data-mine=""' in html
    assert f"data-{FORM_RESET}" in html
    assert 'data-mine=""' in render(form(endpoint="x", data={"mine": ""}))


def test_the_constructor_of_an_action_repeats_its_fields_exactly() -> None:
    # the constructor is written out for the overloads: it must not drift from them
    parameters = list(inspect.signature(Action.__init__).parameters.values())[1:]
    attributes = Action.__FIELDS__
    names = [attribute.name for attribute in attributes]
    assert [parameter.name for parameter in parameters] == names
    for parameter, attribute in zip(parameters, attributes, strict=True):
        assert parameter.kind is inspect.Parameter.KEYWORD_ONLY, attribute.name
        if attribute.required:
            assert parameter.default is inspect.Parameter.empty, attribute.name

        else:
            assert parameter.default == attribute.default(), attribute.name


def test_an_action_to_a_text_always_names_its_method() -> None:
    with pytest.raises(MarkupError):
        Action(endpoint="go")  # pyright: ignore[reportArgumentType]

    assert 'hx-delete="go"' in render(button("x", Action(endpoint="go", method="delete")))


def test_the_renamed_request_is_gone() -> None:
    from paive import components

    assert not hasattr(components, "Request")
    assert "Action" in components.__all__
    assert "parse_json_field" in components.__all__


def test_the_internal_helpers_are_not_exported() -> None:
    from paive import components

    internal = {"button_styles", "styled", "tone_role", "TONES", "HEADINGS"}
    assert not internal & set(components.__all__)


def _unexported(annotation: object, exported: Set[str], /) -> Sequence[str]:
    # the names a signature uses which the components do not export - the types of paive.markup,
    # haiway and the standard library are known to everyone
    if isinstance(annotation, TypeAliasType):
        known = annotation.__name__ in exported or annotation.__module__.startswith("paive.markup")
        return [] if known else [annotation.__name__]

    if isinstance(annotation, type):
        known = (
            annotation.__module__ in _STDLIB
            or annotation.__module__.startswith(("paive.markup", "haiway"))
            or annotation.__name__ in exported
        )
        return [] if known else [annotation.__name__]

    parts = [
        item
        for part in get_args(annotation)
        for item in (part if isinstance(part, list) else [part])  # pyright: ignore[reportUnknownVariableType]
    ]
    return [name for item in parts for name in _unexported(item, exported)]


_STDLIB = ("builtins", "collections.abc", "typing", "datetime", "types")


def test_every_type_in_a_public_signature_is_exported() -> None:
    from paive import components
    from paive.components import ui

    exported = set(components.__all__)
    missing: MutableSet[str] = set()
    for name, function in vars(ui).items():
        if not name.startswith("_"):
            for parameter, annotation in get_type_hints(function).items():
                found = _unexported(annotation, exported)
                missing.update(f"ui.{name}({parameter}): {n}" for n in found)

    for name in components.__all__:
        value = getattr(components, name)
        if isinstance(value, type) and issubclass(value, State):
            for field_name, annotation in get_type_hints(value).items():
                found = _unexported(annotation, exported)
                missing.update(f"{name}.{field_name}: {n}" for n in found)

    assert not missing, sorted(missing)


_COLLECTIONS = (Sequence, Iterable, Mapping)

# the pairs which are positional collections of their own, not the items of the main content
_POSITIONAL_COLLECTIONS = {
    "table": {"head", "rows"},
    "table_rows": {"head", "rows"},
}


def _holds_a_collection(annotation: object) -> bool:
    if get_origin(annotation) in _COLLECTIONS or annotation in _COLLECTIONS:
        return True

    return any(_holds_a_collection(part) for part in get_args(annotation))


def test_the_items_of_the_main_content_are_positional_arguments_not_a_collection() -> None:
    from paive.components import ui

    collections: MutableSet[str] = set()
    for name, function in vars(ui).items():
        if not name.startswith("_") and callable(function):
            hints = get_type_hints(function)
            for parameter in inspect.signature(function).parameters.values():
                if (
                    parameter.kind
                    in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)
                    and parameter.name not in _POSITIONAL_COLLECTIONS.get(name, set())
                    and _holds_a_collection(hints.get(parameter.name))
                ):
                    collections.add(f"ui.{name}({parameter.name})")

    assert not collections, sorted(collections)


def test_the_id_of_a_button_is_checked_by_the_one_rule_of_ids() -> None:
    from paive.components import ui

    assert 'id="go"' in render(button("x", id="go"))
    assert 'id="go"' in render(ui.icon_button("x", "X", id="go"))
    for bad in ("1a", "a.b", "a b"):
        with pytest.raises(MarkupError):
            button("x", id=bad)

        with pytest.raises(MarkupError):
            ui.icon_button("x", "X", id=bad)

    with pytest.raises(MarkupError):
        ui.heading("T", id="1a")


def test_the_own_id_of_every_component_is_a_text_or_a_target_by_one_rule() -> None:
    from paive.components import ui

    box = Target(id="box")
    items = [Option(value="a")]
    builders = {
        "button": lambda i: ui.button("x", id=i),
        "icon_button": lambda i: ui.icon_button("check", "X", id=i),
        "copy_button": lambda i: ui.copy_button(value="x", id=i),
        "copy_value": lambda i: ui.copy_value("x", id=i),
        "field": lambda i: ui.field("F", name="f", id=i),
        "select": lambda i: ui.select("S", name="s", options=["a"], id=i),
        "text_area": lambda i: ui.text_area("T", name="t", id=i),
        "checkbox": lambda i: ui.checkbox("C", name="c", id=i),
        "checkbox_group": lambda i: ui.checkbox_group("G", name="g", options=items, id=i),
        "checkbox_set": lambda i: ui.checkbox_set("G", name="g", options=items, id=i),
        "radio_group": lambda i: ui.radio_group("R", name="r", options=items, id=i),
        "switch": lambda i: ui.switch("S", name="s", id=i),
        "slider": lambda i: ui.slider("S", name="s", min=0, max=1, id=i),
        "file_field": lambda i: ui.file_field("F", name="f", id=i),
        "drop_zone": lambda i: ui.drop_zone("F", name="f", id=i),
        "fieldset": lambda i: ui.fieldset("L", id=i),
        "json_editor": lambda i: ui.json_editor("J", name="j", id=i),
        "markdown_editor": lambda i: ui.markdown_editor("M", name="m", preview_endpoint="/p", id=i),
        "section": lambda i: ui.section(title="T", id=i),
        "region": lambda i: ui.region(id=i),
        "lazy": lambda i: ui.lazy(endpoint="/x", id=i),
        "disclosure": lambda i: ui.disclosure("S", id=i),
        "card": lambda i: ui.card(id=i),
        "columns": lambda i: ui.columns(id=i),
        "stats": lambda i: ui.stats(id=i),
        "button_group": lambda i: ui.button_group(label="B", id=i),
        "avatar_group": lambda i: ui.avatar_group(ui.avatar("A"), label="G", id=i),
        "scroll_area": lambda i: ui.scroll_area(label="S", id=i),
        "vstack": lambda i: ui.vstack(id=i),
        "waterfall": lambda i: ui.waterfall(label="W", id=i),
        "hstack": lambda i: ui.hstack(id=i),
        "flow": lambda i: ui.flow(id=i),
        "graph": lambda i: ui.graph(label="G", id=i),
        "grid": lambda i: ui.grid(id=i),
        "accordion": lambda i: ui.accordion(id=i),
        "toolbar": lambda i: ui.toolbar(label="T", id=i),
        "header_bar": lambda i: ui.header_bar("T", id=i),
        "split_view": lambda i: ui.split_view("s", label="S", id=i),
        "list_view": lambda i: ui.list_view(id=i),
        "message": lambda i: ui.message("m", id=i),
        "empty_state": lambda i: ui.empty_state(title="E", id=i),
        "heading": lambda i: ui.heading("T", id=i),
        "nav_list": lambda i: ui.nav_list(label="N", id=i),
        "chat_message": lambda i: ui.chat_message("x", author="A", id=i),
        "chat_notice": lambda i: ui.chat_notice("x", id=i),
        "chat_step": lambda i: ui.chat_step("x", id=i),
        "chat_composer": lambda i: ui.chat_composer(endpoint="/c", target="#l", id=i),
        "chat_closed": lambda i: ui.chat_closed("Closed", id=i),
        "bar_chart": lambda i: ui.bar_chart("T", data=[Datum(label="a", value=1)], id=i),
    }
    for name, build in builders.items():
        assert render(build("box")) == render(build(box)), name
        for bad in ("1a", "a.b", "a b"):
            with pytest.raises(MarkupError, match=r"\w"):
                build(bad)


def test_the_looks_of_the_tones_come_after_every_base_look() -> None:
    # a tone changes the colours of its component's base look: declared before it, the base wins
    from paive.components import STYLES, _base

    styles = list(STYLES.styles)
    tones = list(_base.STYLES.styles)
    assert tones
    assert styles[-len(tones) :] == tones
