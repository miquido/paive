import re
from collections.abc import Callable, Mapping

import pytest

from paive import FieldMessage
from paive.branding import asset_text
from paive.components import ERROR_SUMMARY, STYLES, Target
from paive.components import _forms as forms
from paive.components import _layout as layout
from paive.components import _overlays as overlays
from paive.components._base import ERROR_PAINT, HEADINGS
from paive.components._forms import (
    _ACTIONS,
    error_summary,
    fieldset,
    form,
    form_actions,
    unsaved_status,
)
from paive.markup import MarkupError, Style, render
from tests._helpers import compact, contrast, scheme_values
from tests._mixes import resolved

FORM_ENCODING = "application/x-www-form-urlencoded"
HOSTILE = '"><script>alert(1)</script>'


def test_a_form_sends_multipart_for_files() -> None:
    html = render(form(endpoint="up", multipart=True))
    assert 'enctype="multipart/form-data"' in html
    assert 'hx-encoding="multipart/form-data"' in html
    plain = render(form(endpoint="up"))
    assert "enctype" not in plain
    assert f'hx-encoding="{FORM_ENCODING}"' in plain


def test_every_request_of_an_action_is_urlencoded_inside_a_multipart_form() -> None:
    from paive.components import Action, MenuAction, ui

    action = Action(endpoint="x", method="post")
    assert Action(endpoint="x", method="get").attributes()["hx_encoding"] == FORM_ENCODING
    for node in (
        ui.button("b", action),
        ui.menu("m", MenuAction(label="i", action=action), id="m"),
        ui.search("Find", name="q", endpoint="s", target="#r"),
    ):
        assert f'hx-encoding="{FORM_ENCODING}"' in render(node)

    # the form's own submit is the one which is multipart
    assert 'hx-encoding="multipart/form-data"' in render(form(endpoint="up", multipart=True))
    assert FORM_ENCODING not in render(form(endpoint="up", multipart=True))


def test_htmx_reads_the_encoding_of_an_element_before_the_enctype_of_its_form() -> None:
    # paive sends the requests of controls as urlencoded by ``hx-encoding`` on the control, also in
    # a multipart form: that holds while htmx reads the attribute of the element before the
    # ``enctype`` of the form. An upgrade which changes it breaks every ``read_form`` endpoint
    source = asset_text("paive", "htmx.min.js")
    precedence = re.search(
        r'"multipart/form-data"!==\(this\.#\w+\(\w+,"hx-encoding"\)\?\?\w+\?\.enctype\)',
        source,
    )
    assert precedence, (
        "htmx no longer reads hx-encoding of the element before the enctype of its form: "
        "Action requests inside a multipart form would be sent as multipart"
    )


def test_a_form_checks_natively_unless_it_is_told_not_to() -> None:
    assert "novalidate" not in render(form(endpoint="x"))
    assert "novalidate" in render(form(endpoint="x", native_validation=False))
    # what the docstring says of htmx 4 is read from the vendored build
    htmx_source = asset_text("paive", "htmx.min.js")
    assert "noValidate" in htmx_source
    assert "formNoValidate" in htmx_source


def test_a_fieldset_is_named_by_its_legend() -> None:
    html = render(fieldset(HOSTILE, "x", id="grp", hint="h"))
    assert "<fieldset" in html
    assert 'id="grp"' in html
    assert 'aria-describedby="grp-hint"' in html
    assert html.index("<legend>") < html.index('id="grp-hint"')
    # an error replaces the hint
    failed = render(fieldset("L", "x", id="grp", hint="h", error="e"))
    assert 'aria-describedby="grp-error"' in failed
    assert 'id="grp-hint"' not in failed
    assert "<script>" not in html
    bare = render(fieldset("L", "x"))
    assert "aria-describedby" not in bare
    assert "id=" not in bare


def test_a_fieldset_refuses_notes_it_cannot_connect() -> None:
    for given in ({"hint": "h"}, {"error": "e"}):
        with pytest.raises(MarkupError, match="id"):
            fieldset("L", **given)

    with pytest.raises(MarkupError):
        fieldset("L", id='a"b')


def test_form_actions_align_the_buttons() -> None:
    names = {render(form_actions("x", align=align)) for align in ("start", "end", "between")}
    assert len(names) == 3
    assert _ACTIONS.name in render(form_actions("x"))
    with pytest.raises(MarkupError, match="alignment"):
        form_actions("x", align="center")  # pyright: ignore[reportArgumentType]


def test_a_sticky_row_of_buttons_has_the_sticky_style_besides_its_alignment() -> None:
    sticky = render(form_actions("x", align="end", sticky=True))
    plain = render(form_actions("x", align="end"))
    assert forms._ACTIONS_STICKY.name in sticky  # pyright: ignore[reportPrivateUsage]
    assert forms._ACTIONS_STICKY.name not in plain  # pyright: ignore[reportPrivateUsage]
    # the same row, aligned as it is, with the sticky style after the others
    sticky_name = forms._ACTIONS_STICKY.name  # pyright: ignore[reportPrivateUsage]
    assert sticky.replace(f" {sticky_name}", "") == plain
    sheet = compact(STYLES)
    assert "position:sticky;bottom:calc(-1 * var(--pvi-scroll-inset, 0px))" in sheet
    assert "border-top:1px solid var(--pv-border)" in sheet


def _declared(css: str, selector: str) -> Mapping[str, str]:
    # the declarations of the rule of the class of ``css`` followed by ``selector``
    found = re.search(r"\.pv-[0-9a-f]+" + re.escape(selector) + r"\{([^}]*)\}", css)
    assert found is not None, selector
    return dict(part.split(":", 1) for part in found.group(1).split(";"))


@pytest.mark.parametrize(
    ("padded", "told", "scrolls"),
    [
        (layout._CARD, layout._CARD, None),  # pyright: ignore[reportPrivateUsage]
        (layout._SCROLL_AREA, layout._SCROLL_AREA, layout._SCROLL_AREA),  # pyright: ignore[reportPrivateUsage]
        (overlays._DIALOG, overlays._DIALOG_BODY, overlays._DIALOG),  # pyright: ignore[reportPrivateUsage]
        (overlays._SHEET_BODY, overlays._SHEET_BODY, overlays._SHEET_BODY),  # pyright: ignore[reportPrivateUsage]
    ],
)
def test_a_container_tells_its_last_form_its_padding_for_a_sticky_row_to_reach_across(
    padded: Style, told: Style, scrolls: Style | None
) -> None:
    # the row lies flush with the edges: it reaches across the padding of the container, and is
    # pinned past the end padding of what scrolls, within which browsers keep a sticky element
    block, _, inline = _declared(padded.css, "")["padding"].partition(" ")
    bleed = _declared(told.css, " > form:last-child")
    assert bleed["--pvi-bleed-inline"] == (inline or block)
    assert bleed["--pvi-bleed-end"] == block
    if scrolls is not None:
        assert _declared(scrolls.css, "")["--pvi-scroll-inset"] == block


def test_the_main_of_a_page_tells_its_last_form_its_padding() -> None:
    base = asset_text("paive", "base.css")
    assert "padding: var(--pv-gap) var(--pvi-main-inline) var(--pvi-main-end);" in base
    assert (
        "body > main > form:last-child {\n  --pvi-bleed-inline: var(--pvi-main-inline);\n"
        "  --pvi-bleed-end: var(--pvi-main-end);\n}"
    ) in base


def test_an_unsaved_status_is_an_empty_live_region_with_the_template_of_its_mark() -> None:
    html = render(unsaved_status())
    # never hidden: a live region which enters the page with its first text is often not read out
    assert html.startswith('<p role="status" data-unsaved="Unsaved changes: {count}"')
    # the text is written by the script into the span; the mark is copied from the template
    assert "<span></span><template><span data-unsaved-changed" in html
    assert ">unsaved change</span></span></template></p>" in html
    assert "data-unsaved-form" not in html


def test_an_unsaved_status_names_the_form_it_counts_by_its_id() -> None:
    html = render(unsaved_status(form=Target(id="settings")))
    assert 'data-unsaved-form="settings"' in html


def test_the_texts_of_an_unsaved_status_are_its_own_or_the_ones_of_the_context() -> None:
    html = render(unsaved_status("{count} not saved, {{really}}", changed_text="changed"))
    # the client fills "{count}"; literal braces are single braces for it
    assert 'data-unsaved="{count} not saved, {really}"' in html
    assert ">changed</span>" in html
    assert 'data-unsaved="Not saved"' in render(unsaved_status("Not saved"))


@pytest.mark.parametrize(
    "call",
    [
        lambda: unsaved_status(" "),
        lambda: unsaved_status(changed_text=""),
        lambda: unsaved_status("{total} changes"),
        lambda: unsaved_status("{count:>3}"),
    ],
)
def test_an_unsaved_status_refuses_a_blank_text_and_another_placeholder(
    call: Callable[[], object],
) -> None:
    with pytest.raises(MarkupError):
        call()


def test_the_unsaved_status_shows_a_dot_before_its_text_in_the_warning_colour() -> None:
    sheet = compact(STYLES)
    status = forms._UNSAVED.name  # pyright: ignore[reportPrivateUsage]
    mark = forms._UNSAVED_MARK.name  # pyright: ignore[reportPrivateUsage]
    assert f".{status}::before{{" in sheet
    # empty, it shows nothing and takes no room, yet stays in the page for assistive technology
    assert f".{status}:has(> span:empty){{position:absolute;padding:0}}" in sheet
    assert f".{status}:has(> span:empty)::before{{display:none}}" in sheet
    assert "[hidden]" not in forms._UNSAVED.css  # pyright: ignore[reportPrivateUsage]
    assert "border:3px solid var(--pv-warn)" in sheet
    assert f".{mark}{{" in sheet


def test_an_error_summary_links_each_error_to_its_control() -> None:
    html = render(
        error_summary(
            FieldMessage(field="name", message="Enter a name"),
            FieldMessage(field="tags", message=HOSTILE),
            ids={"tags": "pick-tags"},
        )
    )
    assert 'tabindex="-1"' in html
    assert "autofocus" in html
    assert 'aria-labelledby="pv-error-summary-title"' in html
    assert '<h2 id="pv-error-summary-title">There is a problem</h2>' in html
    assert '<a href="#pv-name">Enter a name</a>' in html
    assert 'href="#pick-tags"' in html
    assert f"data-{ERROR_SUMMARY}" in html
    assert "<script>" not in html


def test_an_error_summary_takes_a_target_as_the_id_of_a_control() -> None:
    html = render(
        error_summary(
            FieldMessage(field="tags", message="Bad"), ids={"tags": Target(id="pick-tags")}
        )
    )
    assert 'href="#pick-tags"' in html


def test_an_error_summary_is_worded_and_levelled_by_its_caller() -> None:
    for level in HEADINGS:
        html = render(
            error_summary(FieldMessage(field="a", message="b"), title="Oops", heading_level=level)
        )
        assert f'<h{level} id="pv-error-summary-title">Oops</h{level}>' in html

    with pytest.raises(MarkupError):
        error_summary(FieldMessage(field="a", message="b"), heading_level=1)  # pyright: ignore[reportArgumentType]


def test_an_error_summary_without_errors_renders_nothing() -> None:
    assert error_summary() is None
    assert render(error_summary()) == ""


def test_an_error_summary_refuses_an_item_which_is_not_a_field_message() -> None:
    with pytest.raises(MarkupError, match="FieldMessage"):
        error_summary({"a": "b"})  # pyright: ignore[reportArgumentType]

    with pytest.raises(MarkupError, match="FieldMessage"):
        error_summary(("a", "b"))  # pyright: ignore[reportArgumentType]


def test_an_error_summary_links_in_the_order_given() -> None:
    html = render(
        error_summary(
            FieldMessage(field="b", message="second"), FieldMessage(field="a", message="first")
        )
    )
    assert html.index("second") < html.index("first")


def test_an_error_summary_refuses_an_id_unsafe_in_a_link() -> None:
    with pytest.raises(MarkupError):
        error_summary(FieldMessage(field="a", message="b"), ids={"a": 'x" onclick="y'})

    # a name which is no id derives one, as the fields do
    assert 'href="#pv-a-b"' in render(error_summary(FieldMessage(field="a b", message="b")))


def test_every_style_of_the_forms_is_declared() -> None:
    declared = {style.name for style in STYLES.styles}
    assert {style.name for style in forms.STYLES.styles} <= declared


def test_an_error_summary_is_focused_not_an_alert() -> None:
    # the focus announces it, and an alert would say it a second time
    html = render(error_summary(FieldMessage(field="a", message="b")))
    assert "autofocus" in html
    assert 'role="alert"' not in html


def test_a_form_takes_the_methods_of_its_literal() -> None:
    from typing import get_args

    from paive.components._forms import _FORM_METHODS, FormMethod  # pyright: ignore[reportPrivateUsage]

    assert tuple(_FORM_METHODS) == get_args(FormMethod.__value__)
    assert "get" not in _FORM_METHODS
    with pytest.raises(MarkupError):
        form(endpoint="x", method="get")  # pyright: ignore[reportArgumentType]


def test_a_form_with_a_file_input_needs_multipart() -> None:
    from paive.components import ui
    from paive.markup import htmx

    upload = ui.file_field("File", name="f")
    with pytest.raises(MarkupError, match="multipart=True"):
        form(upload, endpoint="/up")

    # at any depth, through fragments and iterables
    with pytest.raises(MarkupError, match="multipart"):
        form(htmx.div(htmx.fragment(htmx.p("x"), [htmx.span(upload)])), endpoint="/up")

    with pytest.raises(MarkupError):
        form(htmx.input(type="file", name="f"), endpoint="/up", multipart=False)

    html = render(form(upload, endpoint="/up", multipart=True))
    assert 'enctype="multipart/form-data"' in html
    assert 'hx-encoding="multipart/form-data"' in html


def test_a_form_without_a_file_input_needs_no_multipart() -> None:
    from paive.components import ui

    assert "enctype" not in render(form(ui.field("A", name="a"), endpoint="/x"))
    assert "enctype" not in render(form(ui.hidden(name="a", value="b"), endpoint="/x"))


def test_the_id_of_a_fieldset_is_checked_by_the_one_rule_of_ids() -> None:
    assert 'id="grp"' in render(fieldset("L", id="grp"))
    for bad in ("1a", "a.b", "a b"):
        with pytest.raises(MarkupError):
            fieldset("L", id=bad)


def test_a_form_takes_its_own_id_as_a_text_or_a_target() -> None:
    from paive.components import Target

    assert render(form(endpoint="/x", id="f")) == render(form(endpoint="/x", id=Target(id="f")))
    assert render(form(endpoint="/x", id="f")).startswith('<form id="f"')
    for bad in ("1a", "a.b", "a b"):
        with pytest.raises(MarkupError):
            form(endpoint="/x", id=bad)

    with pytest.raises(TypeError):
        form(endpoint="/x", identity=Target(id="f"))  # pyright: ignore[reportCallIssue]


def _rule(style: Style, suffix: str, /) -> str:
    # the declarations of the rule of ``style`` whose selector ends the class with ``suffix``
    return style.css.split(f".{style.name}{suffix}{{", 1)[1].split("}", 1)[0].replace(": ", ":")


def test_the_fields_of_a_form_are_a_rem_apart() -> None:
    assert "gap:1rem" in forms._FORM.css.replace(": ", ":")  # pyright: ignore[reportPrivateUsage]


def test_the_selects_of_filters_are_filter_buttons_applied_once_a_value_is_chosen() -> None:
    style = forms._FILTERS  # pyright: ignore[reportPrivateUsage]
    css = style.css.replace(": ", ":")
    assert "gap:0.5rem" in css
    # applied: an edge of the accent and the value in the accent, on the surface
    assert _rule(style, " select") == (
        "color:var(--pv-accent-fg);font-weight:500;background:var(--pv-surface);"
        "border-color:var(--filter-on)"
    )
    assert "border-color:var(--filter-on-hover)" in _rule(style, " select:hover")
    assert _rule(style, " select:active") == "border-color:var(--filter-on-pressed)"
    # not applied: its empty option is the chosen one, and the edge is grey
    blank = ' select:enabled:has(> option[value=""]:checked)'
    assert "border-color:var(--filter-edge)" in _rule(style, blank)
    assert _rule(style, f"{blank}:hover") == "border-color:var(--filter-edge-hover)"
    assert _rule(style, f"{blank}:active") == "border-color:var(--filter-edge-pressed)"
    assert _rule(style, " select:focus-visible") == (
        "outline:2px solid var(--pv-focus);outline-offset:2px;box-shadow:none"
    )
    assert "color:var(--pv-text-disabled)" in _rule(style, " select:disabled")
    for step in ("--filter-edge:", "--filter-edge-hover:", "--filter-on:", "--filter-on-hover:"):
        assert re.search(rf"{step}(?:light-dark\()?color-mix\(in srgb, ", css), step
    # on the dark surface the edge of an applied filter is the readable accent itself, 3:1
    assert "var(--pv-surface)), var(--pv-accent-fg));--filter-on-hover:" in css


def test_an_error_summary_is_the_soft_ground_of_an_error_with_the_error_icon() -> None:
    css = forms._ERROR_SUMMARY.css.replace(": ", ":")
    assert "background:var(--pv-bad-soft)" in css
    assert f"color:{ERROR_PAINT.text}" in css
    assert "border-radius:var(--pv-radius)" in css
    assert "padding:0.75rem 1rem" in css
    assert "border:" not in css
    # the title and the links are paragraphs of the type scale, the title at weight 600
    assert "font-size:0.875rem;line-height:calc(20 / 14);font-weight:400" in css
    assert "font-weight:600" in css
    # the icon of a field error, 1rem, before the title
    icon = next(rule for rule in forms._ERROR_SUMMARY.rules if rule.suffix == "::before")
    assert dict(icon.declarations)["width"] == "1rem"


@pytest.mark.parametrize("scheme", [0, 1], ids=["light", "dark"])
def test_the_text_of_an_error_summary_is_readable_on_its_ground(scheme: int) -> None:
    colors = scheme_values(scheme)
    css = forms._ERROR_SUMMARY.css
    fill = re.search(r"background: ?(var\(--pv-bad-soft\))", css)
    text = re.search(r"[{;]color: ?(var\(--pv-bad-soft-text\))", css)
    assert fill is not None
    assert text is not None
    ground = resolved(fill.group(1), colors, colors["--pv-surface"])
    assert contrast(resolved(text.group(1), colors, ground), ground) >= 4.5
