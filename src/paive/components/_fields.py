import re
from collections.abc import Collection, Mapping, Sequence
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from math import floor, gcd, isfinite
from typing import Annotated, Final, Literal

from haiway import State, Verifier

from paive._context import state_of
from paive._events import EDIT_LEFT
from paive._hooks import (
    CHECKBOX_SET,
    CHECKBOX_SET_ALL,
    CHECKBOX_SET_COUNT,
    COUNTER,
    COUNTER_LEFT,
    COUNTER_LIMIT,
    COUNTER_MARK,
    COUNTER_OVER,
    COUNTER_PASSED,
    COUNTER_STATUS,
    COUNTER_TEXT,
    DATETIME,
    ERROR_SUFFIX,
    FIELD_SUFFIX,
    HINT_SUFFIX,
    LISTS,
    PASSWORD_REVEAL,
    SLIDER_OUTPUT,
    VALUE_LIST,
    VALUE_LIST_ADD,
    VALUE_LIST_PART,
    VALUE_LIST_REMOVE,
    VALUE_LIST_ROW,
    VALUE_LIST_ROWS,
    VALUE_LIST_TEMPLATE,
)
from paive._moments import (
    clock_text,
    day_text,
    instant,
    local_moment,
    shown_moment,
    wants_seconds,
    whole_day,
)
from paive._routing import Address
from paive.binding import DATE_PART, TIME_PART, shown_moment_parts, text_length
from paive.components._base import (
    ERROR_PAINT,
    MARK_ACCENT,
    MARK_RADIUS,
    NEUTRAL_EDGE,
    STATE_MOTION,
    TEXT_STYLES,
    Action,
    ActionAttributes,
    Target,
    accessible_name,
    element_id,
    focus_ring,
    named,
    named_or_none,
    names_control,
    picked,
    refuse_unused,
    selectable_id,
    selectable_part,
)
from paive.components._buttons import button_styles, icon_button_styles, live_attributes
from paive.components._calendar import calendar
from paive.components._icons import IconName, icon
from paive.components._layout import VISUALLY_HIDDEN
from paive.formatting import Formats, number
from paive.markup import (
    Child,
    HxAttributes,
    MarkupError,
    Node,
    Style,
    Styles,
    htmx,
)
from paive.texts import Texts, checked_client_text, client_template

type TextType = Literal["text", "password", "email", "search", "url", "tel"]
# every type ``labelled_input`` writes: the text ones of ``field``, and the ones of the typed fields
# and of ``fields_of``. Each single field offers only its own; ``value_list`` takes any of them
type InputType = TextType | Literal["number", "date", "time", "datetime-local", "month", "week"]
type InputMode = Literal["none", "text", "tel", "url", "email", "numeric", "decimal", "search"]
type Layout = Literal["stack", "inline"]

_ACCEPTED: Final = re.compile(r"\.[A-Za-z0-9]+|[a-z]+/(?:[a-z0-9][a-z0-9.+_-]*|\*)")

# what the label of a field is called in the refusal of a blank one - the one text for every field
FIELD_LABEL_WHAT: Final = "A field label"
FIELD: Final = htmx.style(
    display="grid",
    gap="0.25rem",
    # the label (and the value of a slider) of a disabled control is as quiet as the control
    when={
        ":has(> :disabled) :is(label, output)": {"color": "var(--pv-text-disabled)"},
        ":has(> div > input:disabled, > div > select:disabled) > label": {
            "color": "var(--pv-text-disabled)"
        },
    },
)
FIELD_LABEL: Final = htmx.style(
    {**TEXT_STYLES["paragraph-small"], "font-weight": 500}, color="var(--pv-muted)"
)
# the mark of a required field, after its label - the native attribute is the signal for assistive
# technology, so the mark is hidden from it
_REQUIRED_MARK: Final = htmx.style(color="var(--pv-bad)", margin_left="0.15rem")
_FIELD_HINT: Final = htmx.style(TEXT_STYLES["paragraph-small"], color="var(--pv-muted)")
# the line under a control whose characters are counted: the hint or the error, and the counter at
# its end - at its start when it is alone. Over the limit the counter has the colour of an error;
# without the script, which keeps it in step, it would soon be wrong and is not shown
_COUNTER_LINE: Final = htmx.style(display="flex", justify_content="space-between", gap="1rem")
_COUNTER: Final = htmx.style(
    TEXT_STYLES["paragraph-small"],
    flex="none",
    color="var(--pv-muted)",
    font_variant_numeric="tabular-nums",
    when={f"[data-{COUNTER_PASSED}]": {"color": ERROR_PAINT.text, "font-weight": 500}},
    media={"(scripting: none)": {"display": "none"}},
)
# the focus bar grows from the centre in 200ms and hides in 50ms - twice and half the fast duration,
# so both are 0s under reduced motion
_BAR_GROW: Final = "background-size calc(var(--pv-duration-fast) * 2) cubic-bezier(0, 0, 0.2, 1)"
_BAR_HIDE: Final = "background-size calc(var(--pv-duration-fast) / 2) ease-in"
# the transition of a box at rest and of a box which has the focus: the colours of its states, then
# the bar of the focus growing in or hiding
FIELD_TRANSITION: Final = f"{STATE_MOTION}, {_BAR_HIDE}"
FIELD_FOCUS_TRANSITION: Final = f"{STATE_MOTION}, {_BAR_GROW}"
# the bars of a box: 2px at its very bottom, edge to edge, clipped by the corners of the box - the
# error one below the focus one. A state sets how wide each is (``--bar-focus``, ``--bar-error``)
FIELD_BARS: Final[Mapping[str, str]] = {
    "--bar-focus": "0%",
    "--bar-error": "0%",
    "background-image": (
        "linear-gradient(var(--pv-focus), var(--pv-focus)), "
        "linear-gradient(var(--pv-focus-danger), var(--pv-focus-danger))"
    ),
    "background-repeat": "no-repeat",
    "background-position": "50% 100%",
    "background-size": "var(--bar-focus) 2px, var(--bar-error) 2px",
}
# the two lines of a cross in the colour of the text, as thick as the ones of an icon of 1rem, with
# soft edges: a hard stop of a gradient is a row of steps in WebKit
_CROSS: Final = ", ".join(
    f"linear-gradient({angle}, transparent calc(50% - 0.0625rem), currentColor calc(50% - 0.02rem) "
    "calc(50% + 0.02rem), transparent calc(50% + 0.0625rem))"
    for angle in ("45deg", "-45deg")
)
_FIELD_FOCUS: Final[Mapping[str, str]] = {
    "outline": "2px solid transparent",
    "outline-offset": "-2px",
    "--bar-focus": "100%",
    "transition": FIELD_FOCUS_TRANSITION,
}
# the box of a field: a fill and no visible edge - the edge is transparent, which the forced-colors
# mode draws. The focus and an error are a bar at the bottom of the box (``FIELD_BARS``); the
# outline of the focus is transparent, drawn only in the forced-colors mode, which drops the bar.
# The padding takes the edge in, so a one-line box is 2rem high; a select and an input are held at
# that height. The states set ``background-color``, never the shorthand, which would drop the bars.
# WebKit says no ``:focus-visible`` of the fields of a date and a time, whose parts take the focus:
# they show it on any focus, as a text input does
FIELD_INPUT: Final = htmx.style(
    {**TEXT_STYLES["label-medium"], **FIELD_BARS},
    width="100%",
    padding="calc(0.5rem - 1px) calc(0.75rem - 1px)",
    color="var(--pv-text)",
    background_color="var(--pv-surface-2)",
    border="1px solid transparent",
    border_radius="var(--pv-radius)",
    transition=FIELD_TRANSITION,
    # the button which clears a search opts out of the forced colours, which drop its cross
    media={"(forced-colors: active)": {"--field-clear": "ButtonText"}},
    when={
        ":is(input, select)": {"height": "2rem"},
        "::placeholder": {"color": "var(--pv-muted)", "opacity": 1},
        # the empty option of a select is its placeholder; the ones to choose keep their colour in
        # the list which opens
        ':enabled:has(> option[value=""]:checked)': {"color": "var(--pv-muted)"},
        " option:enabled": {"color": "var(--pv-text)"},
        # the button which clears a search, drawn as the icon ``x`` in a target of 24px, for as long
        # as there is a text: Chromium shows its own only under the pointer and in the focus
        "::-webkit-search-cancel-button": {
            "appearance": "none",
            "flex": "none",
            "width": "max(1.5rem, 24px)",
            "height": "max(1.5rem, 24px)",
            "margin": "0 -0.25rem 0 0.25rem",
            "color": "var(--field-clear, var(--pv-icon))",
            "forced-color-adjust": "none",
            "background-color": "transparent",
            "background-image": _CROSS,
            "background-position": "center",
            "background-repeat": "no-repeat",
            "background-size": "0.5rem 0.5rem",
            "cursor": "pointer",
            "opacity": 1,
            "pointer-events": "auto",
        },
        ":is(:disabled, [readonly])::-webkit-search-cancel-button": {"display": "none"},
        # the states below come later than the pointer, of the same weight, so they win over it
        ":hover": {"background-color": "var(--pv-fill-hover)"},
        "[readonly]": {"background-color": "var(--pv-fill-subtle)"},
        ":disabled": {
            "color": "var(--pv-text-disabled)",
            "background-color": "var(--pv-fill-disabled)",
            "cursor": "not-allowed",
            # Chromium fades a disabled select
            "opacity": 1,
        },
        ":disabled::placeholder": {"color": "var(--pv-text-disabled)"},
        '[aria-invalid="true"]': {"--bar-error": "100%"},
        ":focus-visible": _FIELD_FOCUS,
        ':is([type="date"], [type="time"], [type="datetime-local"]):focus': _FIELD_FOCUS,
    },
)
# the 1rem error icon, drawn by gradients in the colour of the text: an element of the icon would be
# lost when a script writes the text of an error. The ``::before`` of the error of a control and of
# an error summary, which add the ``content``
ERROR_ICON: Final[Mapping[str, str]] = {
    "flex": "none",
    "width": "1rem",
    "height": "1rem",
    "background-image": (
        "radial-gradient(circle closest-side, transparent 64%, currentColor 67% 83%, "
        "transparent 86%), linear-gradient(currentColor 0 0), "
        "radial-gradient(circle closest-side, currentColor 60%, transparent 100%)"
    ),
    "background-size": "100% 100%, 8.5% 19%, 10% 10%",
    "background-position": "center, 50% 41%, 50% 70%",
    "background-repeat": "no-repeat",
    # the forced-colors mode drops gradients: the icon opts out, and takes a system colour
    "forced-color-adjust": "none",
    "color": "var(--error-icon, inherit)",
}
ERROR_ICON_FORCED: Final[Mapping[str, Mapping[str, str]]] = {
    "(forced-colors: active)": {"--error-icon": "CanvasText"}
}
# the error of a control, after the error icon; an empty error shows none
FIELD_ERROR: Final = htmx.style(
    TEXT_STYLES["paragraph-small"],
    display="flex",
    align_items="flex-start",
    gap="0.25rem",
    color=ERROR_PAINT.text,
    when={":not(:empty)::before": {"content": '""', **ERROR_ICON}},
    media=ERROR_ICON_FORCED,
)
FIELD_MONOSPACE: Final = htmx.style(TEXT_STYLES["code-medium"])
# disabled, or shown so by a drop zone while its files are on their way
_FILE_DISABLED: Final = ':is(:disabled, [aria-disabled="true"])'
# the native file input drawn as the secondary button of the boards and the name of the file in the
# muted text beside it - the box of a field has no place for a button. The focus is the one of the
# button (``_FILE_FIELD``) or of the box the input stands in (a drop zone)
FILE_INPUT: Final = htmx.style(
    TEXT_STYLES["paragraph-medium"],
    max_width="100%",
    color="var(--pv-muted)",
    when={
        "::file-selector-button": {
            **TEXT_STYLES["label-medium"],
            "font-weight": 500,
            "box-sizing": "border-box",
            "height": "2rem",
            "margin-inline-end": "0.5rem",
            "padding": "0 calc(0.75rem - 1px)",
            "font-family": "inherit",
            "color": "var(--pv-text)",
            "background": "var(--pv-fill)",
            "border": "1px solid transparent",
            "border-radius": "var(--pv-radius)",
            "cursor": "pointer",
        },
        ":hover::file-selector-button": {"background": "var(--pv-fill-hover)"},
        ":active::file-selector-button": {"background": "var(--pv-fill-pressed)"},
        _FILE_DISABLED: {"color": "var(--pv-text-disabled)", "cursor": "not-allowed"},
        f"{_FILE_DISABLED}::file-selector-button": {
            "color": "var(--pv-text-disabled)",
            "background": "var(--pv-fill-disabled)",
            "cursor": "not-allowed",
        },
    },
)
# an input of files clips what stands out of it: its padding is the room of the ring
_FILE_FIELD: Final = htmx.style(
    justify_self="start",
    padding="4px",
    margin="-4px",
    when={
        ":focus-visible": {"outline": "none"},
        ":focus-visible::file-selector-button": focus_ring(2),
    },
)
_TEXT_AREA: Final = htmx.style(min_height="5rem", resize="vertical")
# a text area which grows with its text: the browser sizes it, up to this height
_FIELD_AUTOGROW: Final = htmx.style(field_sizing="content", max_height="24rem")
# a row of a checkbox, a radio or a switch and its text - at least 24px high, a target of WCAG
# 2.5.8. A checkbox and a radio draw a 1rem mark in the middle of their 24px: their margins take
# the room around the mark in, so the mark lines up with the text above and stands 0.5rem from its
# label
_CHOICE: Final = htmx.style(
    TEXT_STYLES["label-medium"],
    display="flex",
    align_items="center",
    gap="0.5rem",
    min_height="max(1.5rem, 24px)",
    color="var(--pv-text)",
    when={
        " > input:not([role=switch])": {"margin": "0 -0.25rem"},
        ":has(> input:disabled)": {"color": "var(--pv-text-disabled)", "cursor": "not-allowed"},
    },
)
# the colours of a checkbox, a radio and a switch, as properties of their own: the edge at rest
# (``--mark-rest``, ``--mark-invalid`` for an invalid one), darkened towards ``--mark-strong`` under
# the pointer and pressed, the mark (``--mark-on``) and the ones it has there, the ground, the check
# on the mark and the colours of a disabled one. The forced-colors mode drops the backgrounds which
# draw them, so there they opt out of the forced colours and set system colours by these properties
_MARK_HOVER: Final = (
    "light-dark(var(--pv-accent-hover), "
    "color-mix(in srgb, var(--pv-accent-fg), var(--pv-text) 25%))"
)
_MARK_PRESSED: Final = (
    "light-dark(color-mix(in srgb, var(--pv-accent-hover), var(--pv-text) 25%), "
    "color-mix(in srgb, var(--pv-accent-fg), var(--pv-text) 45%))"
)
MARK_COLORS: Final[Mapping[str, str]] = {
    "--mark-rest": "var(--pv-border-strong)",
    "--mark-invalid": "var(--pv-bad)",
    "--mark-on": MARK_ACCENT,
    "--mark-on-hover": _MARK_HOVER,
    "--mark-on-pressed": _MARK_PRESSED,
    "--mark-strong": "var(--pv-text)",
    "--mark-ground": "var(--pv-surface)",
    "--mark-check": "var(--pv-surface)",
    "--mark-focus": "var(--pv-focus)",
    "--mark-off": NEUTRAL_EDGE,
    "--mark-off-fill": "var(--pv-border)",
    "--mark-off-check": "var(--pv-text-disabled)",
    "--mark-edge": "var(--mark-rest)",
    "--mark-fill": "var(--mark-on)",
}
MARK_SYSTEM_COLORS: Final[Mapping[str, str]] = {
    "--mark-rest": "ButtonText",
    "--mark-invalid": "ButtonText",
    "--mark-on": "Highlight",
    "--mark-on-hover": "color-mix(in srgb, Highlight, ButtonText 25%)",
    "--mark-on-pressed": "color-mix(in srgb, Highlight, ButtonText 45%)",
    "--mark-strong": "ButtonText",
    "--mark-ground": "Canvas",
    "--mark-check": "HighlightText",
    "--mark-focus": "Highlight",
    "--mark-off": "GrayText",
    "--mark-off-fill": "GrayText",
    "--mark-off-check": "Canvas",
}
_MARK_FORCED: Final[Mapping[str, Mapping[str, str]]] = {
    "(forced-colors: active)": {"forced-color-adjust": "none", **MARK_SYSTEM_COLORS},
}
# what a checkbox and a radio share: the 24px input draws nothing itself, its ``::before`` the 1rem
# box in the middle, which the focus ring goes around; under the pointer and pressed the edge and
# the mark are one and two steps stronger
_MARK_STATES: Final[Mapping[str, Mapping[str, str]]] = {
    "::before": {
        "content": '""',
        "position": "absolute",
        "inset": "calc(50% - 0.5rem)",
        "border": "1px solid var(--mark-edge)",
        "background": "var(--mark-ground)",
        "transition": STATE_MOTION,
    },
    "::after": {
        "position": "absolute",
        "inset": "calc(50% - 0.25rem)",
        "transition": STATE_MOTION,
    },
    ":hover:not(:disabled)": {
        "--mark-edge": "color-mix(in srgb, var(--mark-rest), var(--mark-strong) 48%)",
        "--mark-fill": "var(--mark-on-hover)",
    },
    ":active:not(:disabled)": {
        "--mark-edge": "color-mix(in srgb, var(--mark-rest), var(--mark-strong) 73%)",
        "--mark-fill": "var(--mark-on-pressed)",
    },
    '[aria-invalid="true"]': {"--mark-rest": "var(--mark-invalid)"},
    ":focus-visible::before": focus_ring(2, color="var(--mark-focus)"),
}
_MARK_INPUT: Final[Mapping[str, str | int]] = {
    "appearance": "none",
    "position": "relative",
    "flex-shrink": 0,
    # at least 24px whatever the root size: 1.5rem is less below a 16px root (WCAG 2.5.8)
    "width": "max(1.5rem, 24px)",
    "height": "max(1.5rem, 24px)",
    "margin": 0,
    "background": "none",
    "border": "none",
    # the focus ring goes around the box drawn (``::before``), in forced colours too
    "outline": "none",
    "cursor": "pointer",
}
# the check of a checkbox, cut out of a square by ``clip-path``: the path ``M3.5 7.2l2.3 2.3 4.7-5``
# of the design, 1.6 wide, on the 14px inside of the box
MARK_CHECK: Final = (
    "polygon(31.7% 47.7%, 42.4% 58.4%, 68.2% 31%, 75.5% 37.8%, 42.6% 72.8%, 24.6% 54.8%)"
)
# a checkbox: a 1rem box with a 2px corner; checked, filled with the mark and the check; partly
# checked (``indeterminate``), the edge of the mark and a 0.5rem square
CHECKBOX: Final = htmx.style(
    {**MARK_COLORS, **_MARK_INPUT},
    when={
        **_MARK_STATES,
        "::before": {
            **_MARK_STATES["::before"],
            "border-radius": MARK_RADIUS,
        },
        ":checked::before": {"border-color": "var(--mark-fill)", "background": "var(--mark-fill)"},
        ":checked::after": {
            "content": '""',
            "inset": "calc(50% - 0.5rem)",
            "background": "var(--mark-check)",
            "clip-path": MARK_CHECK,
        },
        ":indeterminate::before": {
            "border-color": "var(--mark-fill)",
            "background": "var(--mark-ground)",
        },
        ":indeterminate::after": {
            "content": '""',
            "inset": "calc(50% - 0.25rem)",
            "border-radius": MARK_RADIUS,
            "background": "var(--mark-fill)",
            "clip-path": "none",
        },
        ":disabled": {
            "cursor": "not-allowed",
            "--mark-edge": "var(--mark-off)",
            "--mark-fill": "var(--mark-off-fill)",
            "--mark-check": "var(--mark-off-check)",
        },
        ":disabled:indeterminate": {"--mark-fill": "var(--mark-off)"},
    },
    media=_MARK_FORCED,
)
# a radio: a 1rem circle; chosen, the edge of the mark and a 0.5rem dot
_RADIO: Final = htmx.style(
    {**MARK_COLORS, **_MARK_INPUT, "border-radius": "50%"},
    when={
        **_MARK_STATES,
        "::before": {**_MARK_STATES["::before"], "border-radius": "50%"},
        ":checked::before": {"border-color": "var(--mark-fill)"},
        ":checked::after": {
            "content": '""',
            "border-radius": "50%",
            "background": "var(--mark-fill)",
        },
        ":disabled": {
            "cursor": "not-allowed",
            "--mark-edge": "var(--mark-off)",
            "--mark-fill": "var(--mark-off)",
        },
    },
    media=_MARK_FORCED,
)
_GROUP: Final = htmx.style(
    display="grid",
    gap="1rem",
    min_width=0,
    margin=0,
    padding=0,
    border="none",
    # the legend is a field label; a hint stands 2px under it, the first row 0.5rem under both - a
    # row of a checkbox or a radio is 24px high around its 16px mark, so the mark is 0.75rem under
    # them, as the options are 0.75rem apart. The error is 0.25rem under the last row, as the error
    # of a field is under its box
    when={
        " > legend": {
            **TEXT_STYLES["paragraph-small"],
            "font-weight": 500,
            "color": "var(--pv-muted)",
            "padding": 0,
            "margin-bottom": "0.5rem",
        },
        f' > legend + [id$="{HINT_SUFFIX}"]': {"margin": "-0.375rem 0 -0.5rem"},
        f' > [id$="{ERROR_SUFFIX}"]': {"margin-top": "-0.75rem"},
    },
)
_CHOICES_STACK: Final = htmx.style(display="grid", gap="0.25rem")
_CHOICES_INLINE: Final = htmx.style(display="flex", flex_wrap="wrap", gap="0.25rem 1.25rem")
# the description of a disabled option is as quiet as its label
_DESCRIPTION_OFF: Final[Mapping[str, Mapping[str, str]]] = {
    ":has(> input:disabled) > span > span + span": {"color": "var(--pv-text-disabled)"},
}
# a row of a choice with a description: the label and the description under it are one column,
# which starts at the top of the 24px box, its first line 0.25rem down - in the middle of the box.
# The description is drawn as a hint, and as far from the next row as a label alone
_CHOICE_DESCRIBED: Final = htmx.style(align_items="flex-start", when=_DESCRIPTION_OFF)
_CHOICE_TEXT: Final = htmx.style(display="grid", gap="2px", padding_block="0.25rem")
# the hint and the error of a checkbox and of a switch stand under the label, which starts 0.5rem
# after the mark, 2px below its text - the row is 0.25rem higher, and the gap takes the rest in
_TOGGLE: Final = htmx.style(
    when={
        " > label": {"padding-block": "0.25rem"},
        " > label > input[type=checkbox]": {"margin-block": "-0.25rem"},
        " > span": {"margin": "-0.375rem 0 0", "padding-inline-start": "1.5rem"},
        ":has(> label > [role=switch]) > span": {"padding-inline-start": "3rem"},
    }
)
# a checkbox set: a tile of a fill (``--pv-fill-ghost-hover``, the quiet fill of the tokens, over
# what is behind it), its legend the row of the head box, the name and the count, its options
# indented under the name. The legend floats: a fieldset draws the legend it renders on its edge,
# outside its padding and its fill, and a floating one is laid out as any child. The edge is
# transparent, drawn only in the forced-colors mode
_SET: Final = htmx.style(
    min_width=0,
    margin=0,
    padding="calc(0.5rem - 1px)",
    background="var(--pv-fill-ghost-hover)",
    border="1px solid transparent",
    border_radius="var(--pv-radius-md)",
)
_SET_LEGEND: Final = htmx.style(float="left", width="100%", margin=0, padding=0)
# the head row and the rows of the options: their boxes are 1rem in their 24px - the margins take
# the rest in, so a row is 2rem high and the target keeps its 24px over the padding. The head box
# is written hidden, for the script to show: without it the box would do nothing. Hidden, it keeps
# its place, so the row does not move when the script shows it
_SET_ROW: Final[Mapping[str, Mapping[str, str]]] = {
    " > input": {"margin": "-0.25rem"},
    ":hover:has(> input:enabled)": {"background": "var(--pv-fill-ghost-hover)"},
    ":has(> input:disabled)": {"cursor": "not-allowed"},
}
_SET_HEAD: Final = htmx.style(
    display="flex",
    align_items="center",
    gap="0.5rem",
    padding="0.5rem",
    border_radius="var(--pv-radius)",
    cursor="pointer",
    when={**_SET_ROW, " > input[hidden]": {"display": "block", "visibility": "hidden"}},
)
_SET_NAME: Final = htmx.style(
    {**TEXT_STYLES["label-medium"], "font-weight": 500}, color="var(--pv-text)"
)
_SET_COUNT: Final = htmx.style(
    TEXT_STYLES["paragraph-small"],
    margin_inline_start="auto",
    color="var(--pv-muted)",
    font_variant_numeric="tabular-nums",
)
# the hint and the error stand under the name of the set, where its options' boxes start
_SET_BODY: Final = htmx.style(
    clear="both",
    display="grid",
    when={" > span": {"padding": "0 0.5rem", "padding-inline-start": "2rem"}},
)
_SET_OPTION: Final = htmx.style(
    TEXT_STYLES["label-medium"],
    display="flex",
    align_items="flex-start",
    gap="0.5rem",
    padding="0.5rem",
    padding_inline_start="2rem",
    border_radius="var(--pv-radius)",
    color="var(--pv-text)",
    cursor="pointer",
    when={
        **_SET_ROW,
        ":has(> input:disabled)": {
            **_SET_ROW[":has(> input:disabled)"],
            "color": "var(--pv-text-disabled)",
        },
        **_DESCRIPTION_OFF,
    },
)
_SET_TEXT: Final = htmx.style(display="grid", gap="2px")
_SET_MONO: Final = htmx.style(TEXT_STYLES["code-small"])
# a switch is a checkbox drawn as a track: a 2.5rem by 1.25rem track (``::before``) in its 24px
# input and a 0.875rem thumb (``::after``), whose place - not the colour alone - tells whether it is
# on. Its colours are those of a checkbox; its motion is that of the duration tokens, which are 0s
# under ``prefers-reduced-motion``
_SWITCH: Final = htmx.style(
    {
        **MARK_COLORS,
        **_MARK_INPUT,
        "width": "2.5rem",
        "border-radius": "var(--pv-radius-full)",
    },
    when={
        "::before": {
            "content": '""',
            "position": "absolute",
            "inset": "calc(50% - 0.625rem) 0",
            "border": "1px solid var(--mark-edge)",
            "border-radius": "var(--pv-radius-full)",
            "background": "var(--mark-ground)",
            "transition": STATE_MOTION,
        },
        "::after": {
            "content": '""',
            "position": "absolute",
            "top": "calc(50% - 0.4375rem)",
            "inset-inline-start": "0.1875rem",
            "width": "0.875rem",
            "height": "0.875rem",
            "border-radius": "50%",
            "background": "var(--mark-edge)",
            "transition": (
                f"{STATE_MOTION}, inset-inline-start var(--pv-duration-fast) var(--pv-ease)"
            ),
        },
        ":hover:not(:disabled)": _MARK_STATES[":hover:not(:disabled)"],
        ":active:not(:disabled)": _MARK_STATES[":active:not(:disabled)"],
        '[aria-invalid="true"]': _MARK_STATES['[aria-invalid="true"]'],
        ":checked::before": {"border-color": "var(--mark-fill)", "background": "var(--mark-fill)"},
        ":checked::after": {
            "inset-inline-start": "calc(100% - 1.0625rem)",
            "background": "var(--mark-check)",
        },
        ":focus-visible::before": focus_ring(2, color="var(--mark-focus)"),
        ":disabled": {
            "cursor": "not-allowed",
            "--mark-edge": "var(--mark-off)",
            "--mark-fill": "var(--mark-off-fill)",
            "--mark-check": "var(--mark-ground)",
        },
    },
    media=_MARK_FORCED,
)
# a select draws no arrow of its own: a chevron stands at its end edge, over the room its padding
# leaves, and lets the pointer through to it. The chevron of a combobox and the icon of a date input
# stand there too
_SELECT_BOX: Final = htmx.style(
    position="relative",
    display="grid",
    when={
        " > select": {"appearance": "none", "padding-inline-end": "2.25rem"},
        ":has(> select:disabled) > span": {"color": "var(--pv-text-disabled)"},
    },
)
SELECT_CHEVRON: Final = htmx.style(
    position="absolute",
    inset_inline_end="0.75rem",
    top="50%",
    display="flex",
    color="var(--pv-icon)",
    pointer_events="none",
    transform="translateY(-50%)",
)
# the button a browser draws in a date input, which opens its own picker
_NATIVE_PICKER: Final = "::-webkit-calendar-picker-indicator"
# the icon of an input of a date or a time, at its end edge. Chromium draws a button of its own
# there: it stays under the icon, which lets the pointer through to it, without its picture. It is a
# stop of the keyboard, whose focus ring is seen. WebKit draws none; Firefox one which cannot be
# taken away, so the icon is not drawn there (the media feature is one only Firefox knows)
_PICKER_ICONS: Final[Mapping[InputType, IconName]] = {
    "date": "calendar",
    "datetime-local": "calendar",
    "month": "calendar",
    "week": "calendar",
    "time": "clock",
}
_PICKER_BOX: Final = htmx.style(
    position="relative",
    display="grid",
    when={
        f" > input{_NATIVE_PICKER}": {"background-image": "none"},
        ":has(> input:disabled) > span": {"color": "var(--pv-text-disabled)"},
    },
)
_PICKER_ICON: Final = htmx.style(
    media={"(min--moz-device-pixel-ratio: 0)": {"visibility": "hidden"}}
)
# an input with a button in its box, at its end edge, over the room its padding leaves while the
# button is shown: the one which reveals a secret, and the one which opens a calendar - the button a
# date input has of its own and the icon over it go while that one is shown
_END_BOX: Final = htmx.style(
    position="relative",
    display="grid",
    when={
        " > input": {"padding-inline-end": "2.25rem"},
        ":has(> [hidden]) > input": {"padding-inline-end": "calc(0.75rem - 1px)"},
        f" > input{_NATIVE_PICKER}": {"display": "none"},
        f":has(> [hidden]) > input{_NATIVE_PICKER}": {"display": "revert"},
        " > span": {"display": "none"},
        ":has(> [hidden]) > span": {"display": "flex"},
    },
)
# the button is written hidden, for the script to show, and hidden by its own style too, as the
# display of a button would show it. The first icon of a toggle is shown while it is not pressed,
# its last one while it is
_END_BUTTON: Final = htmx.style(
    position="absolute",
    inset_inline_end="0.5rem",
    top="50%",
    color="var(--pv-icon)",
    transform="translateY(-50%)",
    when={
        "[hidden]": {"display": "none"},
        '[aria-pressed="false"] > :last-child': {"display": "none"},
        '[aria-pressed="true"] > :first-child': {"display": "none"},
    },
)
# the date and the time of a moment: the time as wide as its text needs, the date the rest. Where
# the two do not fit beside each other the time goes under the date
_MOMENT: Final = htmx.style(
    display="flex",
    flex_wrap="wrap",
    gap="0.5rem",
    when={
        " > div": {"flex": "none", "min-width": "6.875rem"},
        " > div:first-child": {"flex": "1 0 auto"},
    },
)
# room for the seconds, before the icon which WebKit leaves none for
_MOMENT_SECONDS: Final = htmx.style(when={" > div:last-child": {"min-width": "8.25rem"}})
# the label of the two is as quiet as they are, as the one of a single input
_MOMENT_FIELD: Final = htmx.style(
    when={":has(input:disabled) > label": {"color": "var(--pv-text-disabled)"}}
)
_SLIDER_HEAD: Final = htmx.style(
    display="flex", justify_content="space-between", align_items="baseline", gap="0.75rem"
)
# the label of a slider is drawn as a label of a choice, at the weight of a button
_SLIDER_LABEL: Final = htmx.style({**TEXT_STYLES["label-medium"], "font-weight": 500})
# the texts at the ends of the track, on the line under it
_SLIDER_ENDS: Final = htmx.style(
    TEXT_STYLES["paragraph-small"],
    display="flex",
    justify_content="space-between",
    gap="1rem",
    color="var(--pv-muted)",
    when={
        ":is(:disabled ~ *)": {"color": "var(--pv-text-disabled)"},
        " > :last-child": {"text-align": "end"},
    },
)
_SLIDER_VALUE: Final = htmx.style(TEXT_STYLES["code-medium"], font_variant_numeric="tabular-nums")

# a slider: a 4px track filled up to the thumb, a 1.25rem thumb with a 5px ring of the mark. Firefox
# fills the track by itself (``::-moz-range-progress``); Chromium and WebKit draw it by a gradient
# up to ``--slider-value`` (0 to 1), which the client script keeps as the thumb moves - without the
# script the track has no fill. Under the pointer the ring is stronger with a halo of the accent;
# the focus is a ring around the thumb. The forced-colors mode drops the backgrounds which draw
# it, so there it opts out of the forced colours and sets system colours
_SLIDER: Final = htmx.style(
    {
        "--slider-ring": MARK_ACCENT,
        "--slider-ring-hover": _MARK_HOVER,
        "--slider-track": "var(--pv-border)",
        "--slider-thumb": "var(--pv-surface)",
        "--slider-focus": "var(--pv-focus)",
        "--slider-halo": "color-mix(in srgb, var(--pv-accent) 12%, transparent)",
        "--slider-off": NEUTRAL_EDGE,
        "--slider-fill": "var(--slider-ring)",
        "--slider-shadow": "none",
    },
    appearance="none",
    width="100%",
    min_height="max(1.5rem, 24px)",
    margin=0,
    background="none",
    cursor="pointer",
    when={
        "::-webkit-slider-runnable-track": {
            "height": "0.25rem",
            "border-radius": MARK_RADIUS,
            # the fill starts at the start of the track: ``--slider-to`` is ``left`` when rtl
            "background": (
                "linear-gradient(to var(--slider-to, right), "
                "var(--slider-fill) calc(var(--slider-value, 0) * 100%), var(--slider-track) 0)"
            ),
        },
        "::-moz-range-track": {
            "height": "0.25rem",
            "border-radius": MARK_RADIUS,
            "background": "var(--slider-track)",
        },
        "::-moz-range-progress": {
            "height": "0.25rem",
            "border-radius": MARK_RADIUS,
            "background": "var(--slider-fill)",
        },
        "::-webkit-slider-thumb": {
            "appearance": "none",
            "width": "1.25rem",
            "height": "1.25rem",
            "margin-top": "-0.5rem",
            "border": "5px solid var(--slider-ring)",
            "border-radius": "50%",
            "background": "var(--slider-thumb)",
            "box-shadow": "var(--slider-shadow)",
        },
        "::-moz-range-thumb": {
            "width": "1.25rem",
            "height": "1.25rem",
            "border": "5px solid var(--slider-ring)",
            "border-radius": "50%",
            "background": "var(--slider-thumb)",
            "box-shadow": "var(--slider-shadow)",
        },
        ":hover:not(:disabled)": {
            "--slider-ring": "var(--slider-ring-hover)",
            "--slider-shadow": "0 0 0 4px var(--slider-halo)",
        },
        ":focus-visible": {
            "outline": "none",
            "--slider-shadow": "0 0 0 2px var(--slider-thumb), 0 0 0 4px var(--slider-focus)",
        },
        ":disabled": {
            "cursor": "not-allowed",
            "--slider-ring": "var(--slider-off)",
        },
    },
    media={
        "(forced-colors: active)": {
            "forced-color-adjust": "none",
            "--slider-ring": "ButtonText",
            "--slider-ring-hover": "ButtonText",
            "--slider-track": "GrayText",
            "--slider-thumb": "Canvas",
            "--slider-focus": "Highlight",
            "--slider-halo": "Highlight",
            "--slider-off": "GrayText",
        },
    },
)
# a list of values: its rows one under another, each an input and the button which removes it. The
# buttons work only with the script, which shows them: written hidden, and hidden by their own style
# too, as the display of a button would show it
_VALUE_LIST: Final = htmx.style(display="grid", gap="0.5rem")
_VALUE_ROWS: Final = htmx.style(
    display="grid", gap="0.5rem", margin=0, padding=0, list_style="none"
)
_VALUE_ROW: Final = htmx.style(display="flex", align_items="center", gap="0.5rem")
_VALUE_INPUT: Final = htmx.style(flex="1 1 auto", min_width=0)
_VALUE_REMOVE: Final = htmx.style(flex_shrink=0, when={"[hidden]": {"display": "none"}})
_VALUE_ADD: Final = htmx.style(justify_self="start", when={"[hidden]": {"display": "none"}})

# every style above, for the application to declare them
STYLES: Final = Styles.of(
    FIELD,
    FIELD_LABEL,
    _REQUIRED_MARK,
    VISUALLY_HIDDEN,
    _FIELD_HINT,
    _COUNTER_LINE,
    _COUNTER,
    FIELD_INPUT,
    FIELD_MONOSPACE,
    FILE_INPUT,
    _FILE_FIELD,
    _TEXT_AREA,
    _FIELD_AUTOGROW,
    FIELD_ERROR,
    _CHOICE,
    CHECKBOX,
    _RADIO,
    _GROUP,
    _CHOICES_STACK,
    _CHOICES_INLINE,
    _CHOICE_DESCRIBED,
    _CHOICE_TEXT,
    _TOGGLE,
    _SET,
    _SET_LEGEND,
    _SET_HEAD,
    _SET_NAME,
    _SET_COUNT,
    _SET_BODY,
    _SET_OPTION,
    _SET_TEXT,
    _SET_MONO,
    _SWITCH,
    _SELECT_BOX,
    SELECT_CHEVRON,
    _PICKER_BOX,
    _PICKER_ICON,
    _END_BOX,
    _END_BUTTON,
    _MOMENT,
    _MOMENT_SECONDS,
    _MOMENT_FIELD,
    _SLIDER_HEAD,
    _SLIDER_ENDS,
    _SLIDER_LABEL,
    _SLIDER_VALUE,
    _SLIDER,
    _VALUE_LIST,
    _VALUE_ROWS,
    _VALUE_ROW,
    _VALUE_INPUT,
    _VALUE_REMOVE,
    _VALUE_ADD,
)
_CHOICE_LAYOUTS: Final[Mapping[Layout, Style | None]] = {
    "stack": _CHOICES_STACK,
    "inline": _CHOICES_INLINE,
}


def _verified_option_value(value: str) -> str:
    if not value:
        raise ValueError("An option has a value - the empty one is the placeholder of a select")

    return value


# the value and the label of an option, one rule of each for ``Option`` and ``DescribedOption``
_OptionValue = Annotated[str, Verifier(_verified_option_value)]
_OptionLabel = Annotated[str | None, Verifier(named_or_none("An option label"))]


class Option(State):
    """One choice of a ``select``, a ``checkbox_group``, a ``radio_group`` or a ``checkbox_set``.

    Parameters
    ----------
    value : str
        What is sent when it is chosen - not empty, as an empty value is the placeholder of a
        ``select``.
    label : str | None
        What the user reads, the ``value`` when not given.
    disabled : bool
        It is shown, and cannot be chosen.
    """

    value: _OptionValue
    label: _OptionLabel = None
    disabled: bool = False


class DescribedOption(State):
    """An ``Option`` with a line under its label, for the controls which show it.

    Only a ``checkbox_group``, a ``radio_group`` and a ``checkbox_set`` take it; the other controls
    show the label alone and take an ``Option``.

    Parameters
    ----------
    value : str
        What is sent when it is chosen - not empty.
    label : str | None
        What the user reads, the ``value`` when not given.
    disabled : bool
        It is shown, and cannot be chosen.
    description : str
        The line under the label, which describes the option to assistive technology too. Not
        blank.
    """

    value: _OptionValue
    label: _OptionLabel = None
    disabled: bool = False
    description: Annotated[str, Verifier(named("An option description"))]


def _verified_group_options(value: Sequence[str | Option]) -> Sequence[str | Option]:
    if not value:
        raise ValueError("An option group has at least one option")

    return value


class OptionGroup(State):
    """Options of a ``select`` shown together under a ``label``.

    Parameters
    ----------
    label : str
        The name of the group.
    options : Sequence[str | Option]
        Its choices - a text is the ``value`` and the label of one.
    """

    label: Annotated[str, Verifier(named("An option group label"))]
    options: Annotated[Sequence[str | Option], Verifier(_verified_group_options)]


def field_id(id: str | Target | None, name: str) -> str:  # noqa: A002
    """The id of the control of the field ``name`` - the one rule of every field and of the summary.

    An explicit ``id`` is checked by the rule of ``Target``: it starts with a letter or ``_`` and
    holds only letters, digits, ``-`` and ``_``, so ``#id`` selects it as written; anything else is
    a ``MarkupError``. Without one the id is ``pv-<name>``, with every other character of the name
    written as ``-`` (``user.email`` is ``pv-user-email``): derived ids are always selectable. Two
    names which differ only in such characters (``a.b``, ``a-b``) derive the same id, as do the
    same ``name`` twice - give an explicit ``id`` then.
    """
    if id is not None:
        return element_id(id, what="Field id")

    return selectable_id(f"pv-{selectable_part(name)}", what="Field id")


def hint_id(control_id: str, *, hint: str | None, error: str | None) -> str | None:
    """The id of the hint of a control, ``None`` while it shows none: an ``error`` replaces it."""
    return None if error or not hint else f"{control_id}{HINT_SUFFIX}"


def described(
    control_id: str,
    *,
    hint: str | None,
    error: str | None,
    error_slot: bool = False,
    counted: bool = False,
) -> str | None:
    """The value of ``aria-describedby`` of a control with the ``hint`` and the ``error``.

    An ``error`` replaces the hint (see ``hint_id``). With ``error_slot`` the error is named
    also while there is none: its element is written empty (see ``error_note``), for a script to
    fill. ``counted`` names the counter of its characters too.
    """
    ids: Sequence[str | None] = (
        hint_id(control_id, hint=hint, error=error),
        f"{control_id}{ERROR_SUFFIX}" if error or error_slot else None,
        counter_id(control_id) if counted else None,
    )
    return " ".join(note for note in ids if note) or None


def hint_note(control_id: str, *, hint: str | None, error: str | None) -> Child:
    """The hint of a control, by the id ``described`` names: none while there is an ``error``."""
    shown = hint_id(control_id, hint=hint, error=error)
    return htmx.span(hint, id=shown, css=_FIELD_HINT) if shown else None


def error_note(
    control_id: str, *, error: str | None, live: bool = False, error_slot: bool = False
) -> Child:
    """The error of a control, by the id ``described`` names.

    An error is plain text which the control is described by: a screen reader reads it with the
    control, and the error summary - which takes the focus - announces the list. Only an error of a
    field which validates live (``live``) is a ``role="alert"``: it appears while the user is
    elsewhere, and nothing else tells of it. With ``error_slot`` the element of the error is written
    also when there is no error, empty and a ``role="alert"``, where a response is put.
    """
    return (
        htmx.span(
            error,
            id=f"{control_id}{ERROR_SUFFIX}",
            css=FIELD_ERROR,
            role="alert" if live or error_slot else None,
        )
        if error or error_slot
        else None
    )


def field_notes(
    control_id: str,
    *,
    hint: str | None,
    error: str | None,
    live: bool = False,
    error_slot: bool = False,
) -> Child:
    """The hint and the error of a control (see ``hint_note`` and ``error_note``)."""
    return (
        hint_note(control_id, hint=hint, error=error),
        error_note(control_id, error=error, live=live, error_slot=error_slot),
    )


def counter_id(control_id: str, /) -> str:
    """The id of the counter of the characters of a control."""
    return f"{control_id}-count"


def _counted_notes(
    notes: Child, control_id: str, *, value: str | None, counter: int | None
) -> Child:
    # the hint and the error with the counter of the characters beside them. The status which tells
    # of the limit is there from the start and empty: a live region added later is not announced
    # reliably; the counter is no live region, as it changes with every key
    if counter is None:
        return notes

    texts: Texts = state_of(Texts)
    limit: str = number(counter)
    count: int = text_length(value or "")
    return htmx.div(
        notes,
        htmx.span(
            texts.field_counter_text.format(count=number(count), limit=limit),
            id=counter_id(control_id),
            data={
                COUNTER_LIMIT: str(counter),
                COUNTER_TEXT: client_template(
                    texts.field_counter_text, frozenset({"count", "limit"})
                ),
                COUNTER_LEFT: client_template(texts.field_counter_left_text, frozenset({"count"})),
                COUNTER_OVER: client_template(texts.field_counter_over_text, frozenset({"count"})),
                COUNTER_MARK: state_of(Formats).group_mark,
                **({COUNTER_PASSED: ""} if count > counter else {}),
            },
            css=_COUNTER,
        ),
        htmx.span(role="status", data={COUNTER_STATUS: ""}, css=VISUALLY_HIDDEN),
        css=_COUNTER_LINE,
    )


def _counting(control_id: str, counter: int | None, /) -> Mapping[str, str] | None:
    # what the script finds the counter of a control by
    if counter is None:
        return None

    if counter < 1:
        raise MarkupError(f"The counter of a field counts to 1 or more, not to {counter!r}")

    return {COUNTER: counter_id(control_id)}


def field_label(label: str, control_id: str, *, required: bool) -> Node:
    """The label of the control ``control_id``: its name and the mark of a required one."""
    return htmx.label(
        accessible_name(label, what=FIELD_LABEL_WHAT),
        required_mark(required),
        for_=control_id,
        css=FIELD_LABEL,
    )


def verified_accept(accept: Sequence[str] | None, /) -> None:
    """Refuse an ``accept`` of a file input which is not a list of extensions and types."""
    if isinstance(accept, str):
        raise MarkupError("accept is a list of extensions and types, not one text")

    for entry in accept or ():
        if _ACCEPTED.fullmatch(entry) is None:
            raise MarkupError(f"{entry!r} is neither an extension nor a type of files")


def required_mark(required: bool) -> Node | None:
    return htmx.span("*", aria_hidden=True, css=_REQUIRED_MARK) if required else None


def chosen_value(value: str | None, /) -> str | None:
    """The value a single-choice control shows chosen: an empty text is none.

    A refused form echoes what the browser sent, and a select or a radio group left at its
    placeholder sends nothing or ``""`` - which the control writes as no choice, not as an error.
    """
    return None if value == "" else value


def field_target(control_id: str, /) -> Target:
    """The ``Target`` of the wrapper of a field whose control has the id ``control_id``.

    The wrapper of a field with ``validate_endpoint`` has the id ``<control id>-field``. A server
    answering a validation request returns the same field, built the same way, with or without an
    ``error``:

        # the page
        ui.field("Email", name="email", type="email", validate_endpoint="check/email")
        # the endpoint "check/email" answers the same field, echoing what was sent - the control
        # id is ``pv-email``
        ui.field(
            "Email",
            name="email",
            type="email",
            validate_endpoint="check/email",
            value=sent,
            error=message,
        )
    """
    return Target(id=f"{control_id}{FIELD_SUFFIX}")


def live_validation(
    validate_endpoint: Address | None, control_id: str, *, trigger: str = "change"
) -> HxAttributes:
    # the control asks the server once its value is committed (``change``: on leaving a text
    # control, at once for a select) and never while typing, so a screen reader is not
    # interrupted. The answer replaces the whole field, which keeps the id of the control, so
    # htmx puts the focus back. A newer request replaces the running one. A control is no form,
    # so htmx runs no native validation before it
    if validate_endpoint is None:
        return {}

    return live_attributes(
        Action(
            endpoint=validate_endpoint,
            method="post",
            target=field_target(control_id),
            swap="outerHTML",
            trigger=trigger,
        )
    )


def wrapper_id(validate_endpoint: Address | None, control_id: str) -> str | None:
    return field_target(control_id).id if validate_endpoint is not None else None


def _is_number(value: object, /) -> bool:
    # a subclass of a number (an ``IntEnum``) is one; a bool is not
    return isinstance(value, int | float) and not isinstance(value, bool)


def _verified_step(step: int | float | Literal["any"] | None, what: str, /) -> str | None:
    # the step as it is written in an attribute
    if step is None:
        return None

    if step == "any":
        return "any"

    # a text other than "any" (or a bool) is refused here too, not by isfinite
    if not _is_number(step) or not isfinite(step) or step <= 0:
        raise MarkupError(f"The step of {what} is a number above zero, or 'any'")

    return _plain(step)


def _plain(number: float, /) -> str:
    # a number as it is written in an attribute: no exponent, no trailing zeros
    if isinstance(number, int):
        return str(number)

    if number == 0.0:
        return "0"  # also -0.0

    # the shortest text which reads back as the same float, written positionally
    text: str = format(Decimal(repr(number)), "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def _input_box(control: Node, shape: IconName | None, end: Child, /) -> Node:
    # an input with the icon of its type and the button at its end, in the box which places them
    if shape is None and end is None:
        return control

    return htmx.div(
        control,
        None
        if shape is None
        else htmx.span(icon(shape, size="small"), css=[SELECT_CHEVRON, _PICKER_ICON]),
        end,
        css=[
            *([] if shape is None else [_PICKER_BOX]),
            *([] if end is None else [_END_BOX]),
        ],
    )


def labelled_input(  # noqa: PLR0913 - the attributes of an input, each one optional
    label: str,
    *,
    name: str,
    id: str | Target | None = None,  # noqa: A002
    type: InputType = "text",  # noqa: A002
    required: bool = False,
    autocomplete: str | None = None,
    autofocus: bool = False,
    placeholder: str | None = None,
    value: str | None = None,
    hint: str | None = None,
    error: str | None = None,
    step: int | float | str | None = None,
    max_length: int | None = None,
    min_length: int | None = None,
    pattern: str | None = None,
    min: str | None = None,  # noqa: A002
    max: str | None = None,  # noqa: A002
    input_mode: InputMode | None = None,
    readonly: bool = False,
    disabled: bool = False,
    suggestions: Sequence[str] | None = None,
    validate_endpoint: Address | None = None,
    spellcheck: bool | None = None,
    autocapitalize: Literal["off"] | None = None,
    autocorrect: Literal["off"] | None = None,
    end: Child = None,
    counter: int | None = None,
) -> Node:
    # the one writer of a labelled input, with its values as text: the public fields write theirs
    # and check what their control takes; ``fields_of`` gives the text which was submitted, which
    # may be no number or date at all - a refused form shows what was sent. ``end`` is the
    # button (``_END_BUTTON``) which stands in the box of the input, with what it opens
    control_id: str = field_id(id, name)
    suggestions_id: str = f"{control_id}-suggestions"
    control: Node = htmx.input(
        id=control_id,
        name=name,
        type=type,
        required=required,
        autocomplete=autocomplete,
        autofocus=autofocus,
        placeholder=placeholder,
        value=value,
        step=step,
        min=min,
        max=max,
        maxlength=max_length,
        minlength=min_length,
        pattern=pattern,
        inputmode=input_mode,
        readonly=readonly,
        disabled=disabled,
        list=suggestions_id if suggestions else None,
        aria_describedby=described(control_id, hint=hint, error=error, counted=counter is not None),
        aria_invalid=True if error else None,
        data=_counting(control_id, counter),
        css=FIELD_INPUT,
        spellcheck=spellcheck,
        autocapitalize=autocapitalize,
        autocorrect=autocorrect,
        **live_validation(validate_endpoint, control_id),
    )
    return htmx.div(
        htmx.label(
            accessible_name(label, what=FIELD_LABEL_WHAT),
            required_mark(required),
            for_=control_id,
            css=FIELD_LABEL,
        ),
        _input_box(control, _PICKER_ICONS.get(type), end),
        htmx.datalist(
            [htmx.option(value=suggestion) for suggestion in suggestions],
            id=suggestions_id,
        )
        if suggestions
        else None,
        _counted_notes(
            field_notes(control_id, hint=hint, error=error, live=validate_endpoint is not None),
            control_id,
            value=value,
            counter=counter,
        ),
        id=wrapper_id(validate_endpoint, control_id),
        css=FIELD,
    )


@names_control
def field(  # noqa: PLR0913 - the attributes of an input, each one optional
    label: str,
    *,
    name: str,
    id: str | Target | None = None,  # noqa: A002
    type: TextType = "text",  # noqa: A002
    required: bool = False,
    autocomplete: str | None = None,
    autofocus: bool = False,
    placeholder: str | None = None,
    value: str | None = None,
    hint: str | None = None,
    error: str | None = None,
    max_length: int | None = None,
    min_length: int | None = None,
    counter: int | None = None,
    pattern: str | None = None,
    input_mode: InputMode | None = None,
    readonly: bool = False,
    disabled: bool = False,
    suggestions: Sequence[str] | None = None,
    validate_endpoint: Address | None = None,
) -> Node:
    """A labelled input of text - the label, the hint and the error are connected to it by ids.

    The ``id`` of the input is ``id``, or ``pv-<name>`` when not given (see ``field_id``: other
    characters of the name than letters, digits, ``-`` and ``_`` become ``-``) - give an ``id``
    when the same ``name`` appears twice in a page. The ``hint`` and the ``error`` describe the
    input, they are not part of its name. An ``error`` is shown under the input, which is marked
    invalid; it replaces the ``hint``, which is not written while there is an error.
    Every text of it which a user reads (the label, the hint, the error, the placeholder) is
    yours to give, in the language of the page.

    ``type`` is one of the kinds of text; a number, a date or a time has a field of its own
    (``number_field``, ``date_field``, ``time_field``, ``datetime_field``, ``month_field``,
    ``week_field``). ``pattern``, ``min_length`` and ``max_length`` limit what the browser accepts -
    they write no hint, give the ``hint`` from the same constant. ``input_mode`` picks the keyboard
    of a phone. ``suggestions`` are offered by the browser (a ``datalist``) while any text may still
    be typed.

    ``counter`` is the most characters the server takes, shown with the number typed under the input
    (``62 / 280``) and kept in step by the client script. It counts as ``bind_form`` does for a
    ``Length``: UTF-16 code units, as the browser, so an emoji is two or more - and with the
    whitespace around the text, which ``bind_form(strip=True)`` does not count. It only tells: a
    longer text can be typed and is not cut, and the server refuses it. A screen reader hears the
    counter with the input, and once each as the limit nears and as it is passed, when the typing
    pauses.

    ``validate_endpoint`` is the endpoint which checks the value live, once it is committed
    (``change``, never while typing, so a screen reader is not interrupted): an address - a path, or
    a handler or ``Endpoint`` resolved through the ``routing()`` middleware. The field then has the
    id ``<control id>-field``, see ``field_target``, and the endpoint answers the same field, with
    or without an ``error``. htmx sends the control with the form around it, as for any request of a
    control. The answer replaces the whole wrapper (``outerHTML``, which is exact - a morph would
    keep what the browser holds and not what the server says), so the endpoint must echo the
    submitted value as ``value=``, or the field is empty again; the focus is put back by the id. The
    error of such a field is a ``role="alert"`` - the only error which is, see ``field_notes``: the
    answer replaces the whole wrapper, so a live region on the wrapper would be new every time,
    which is not announced reliably, while an alert inserted is. One which stays is announced again
    - the answer to a value the user just committed.

    Raises
    ------
    MarkupError
        When a password is given ``suggestions``, or ``counter`` is below 1.
    """
    # a list of suggestions is not offered for a password: the browser would show a secret
    if suggestions and type == "password":
        raise MarkupError("A 'password' field takes no suggestions")

    return labelled_input(
        label,
        name=name,
        id=id,
        type=type,
        required=required,
        autocomplete=autocomplete,
        autofocus=autofocus,
        placeholder=placeholder,
        value=value,
        hint=hint,
        error=error,
        max_length=max_length,
        min_length=min_length,
        counter=counter,
        pattern=pattern,
        input_mode=input_mode,
        readonly=readonly,
        disabled=disabled,
        suggestions=suggestions,
        validate_endpoint=validate_endpoint,
    )


@names_control
def password_field(  # noqa: PLR0913 - the attributes of an input, each one optional
    label: str,
    *,
    name: str,
    id: str | Target | None = None,  # noqa: A002
    autocomplete: str | None = None,
    autofocus: bool = False,
    placeholder: str | None = None,
    min_length: int | None = None,
    required: bool = False,
    disabled: bool = False,
    hint: str | None = None,
    error: str | None = None,
    reveal_label: str | None = None,
    hide_label: str | None = None,
) -> Node:
    """A labelled password input with a button which reveals what was typed.

    The ``id``, the ``autofocus``, the ``placeholder``, the ``hint`` and the ``error`` are as for
    ``field``. There is no ``value``: a secret is never sent back to the browser, so a refused form
    shows the input empty. ``min_length`` limits what the browser accepts and writes no hint.
    ``autocomplete`` tells the password manager what is asked for (``"current-password"``,
    ``"new-password"``).

    The button stands in the box of the input, at its end, and needs the client script: without it
    the field is a plain password input. It is a toggle (``aria-pressed``) with one name in both
    states, ``reveal_label`` - ``Texts.password_field_reveal_label`` with the ``label`` when not
    given -, and a tooltip which says ``hide_label`` (``Texts.password_field_hide_label``) while the
    text is revealed. The text is hidden again when its form is sent or reset, so the browser sees
    a password input then. While it is revealed it goes to no spell checker.

    ``field(type="password")`` is the input without the button.
    """
    control_id: str = field_id(id, name)
    texts: Texts = state_of(Texts)
    shown: str = accessible_name(
        texts.password_field_reveal_label.format(label=label)
        if reveal_label is None
        else reveal_label,
        what="A reveal button label",
    )
    hidden_again: str = accessible_name(
        texts.password_field_hide_label.format(label=label) if hide_label is None else hide_label,
        what="A hide button label",
    )
    return labelled_input(
        label,
        name=name,
        id=control_id,
        type="password",
        required=required,
        autocomplete=autocomplete,
        autofocus=autofocus,
        placeholder=placeholder,
        min_length=min_length,
        disabled=disabled,
        hint=hint,
        error=error,
        # as text, a secret must not go to a spell checker or be corrected
        spellcheck=False,
        autocapitalize="off",
        autocorrect="off",
        end=htmx.button(
            icon("eye", size="small"),
            icon("eye-off", size="small"),
            type="button",
            hidden=True,
            disabled=disabled,
            aria_label=shown,
            title=shown,
            aria_pressed="false",
            aria_controls=control_id,
            data={PASSWORD_REVEAL: hidden_again},
            css=[*icon_button_styles("ghost", "small"), _END_BUTTON],
        ),
    )


@names_control
def number_field(  # noqa: PLR0913 - the attributes of an input, each one optional
    label: str,
    *,
    name: str,
    id: str | Target | None = None,  # noqa: A002
    required: bool = False,
    autocomplete: str | None = None,
    autofocus: bool = False,
    placeholder: str | None = None,
    value: int | float | None = None,
    hint: str | None = None,
    error: str | None = None,
    step: int | float | Literal["any"] | None = None,
    min: int | float | None = None,  # noqa: A002
    max: int | float | None = None,  # noqa: A002
    readonly: bool = False,
    disabled: bool = False,
    validate_endpoint: Address | None = None,
) -> Node:
    """A labelled input for a number, with the values written for you.

    Everything but the values is the one of ``field``: the ids, the ``hint``, the ``error`` and
    the live check by ``validate_endpoint``. ``value``, ``min`` and ``max`` are written plain, with
    no exponent and no trailing zeros (``0.5``, ``1000000``). Without a ``step`` the browser takes
    whole numbers only (its default step is 1); ``"any"`` accepts fractions. A ``value`` outside
    ``min`` and ``max`` is written as it is - the browser shows it as invalid.

    Raises
    ------
    MarkupError
        When ``min`` is above ``max``, ``value``, ``min`` or ``max`` is not a finite number, or
        ``step`` is neither a number above zero nor ``"any"``.
    """
    written_step: str | None = _verified_step(step, "a number field")
    for given in (value, min, max):
        # an infinity or not-a-number would be written as ``inf`` or ``nan``, which no browser reads
        if given is not None and not (_is_number(given) and isfinite(given)):
            raise MarkupError("The value, the min and the max of a number field are finite numbers")

    _refuse_reversed(min, max, "a number field")
    return labelled_input(
        label,
        name=name,
        id=id,
        type="number",
        required=required,
        autocomplete=autocomplete,
        autofocus=autofocus,
        placeholder=placeholder,
        value=None if value is None else _plain(value),
        hint=hint,
        error=error,
        step=written_step,
        min=None if min is None else _plain(min),
        max=None if max is None else _plain(max),
        readonly=readonly,
        disabled=disabled,
        validate_endpoint=validate_endpoint,
    )


def _verified_span(
    step: int | float | None,
    what: str,
    /,
    *,
    whole: Literal["days", "months", "weeks"] | None = None,
) -> None:
    # the step of a date or a time: a number above zero - of seconds, or a whole number of ``whole``
    if step is None:
        return

    if (
        not _is_number(step)
        or not isfinite(step)
        or step <= 0
        or (whole is not None and step != floor(step))
    ):
        unit: str = "a number of seconds" if whole is None else f"a whole number of {whole}"
        raise MarkupError(f"The step of {what} is {unit} above zero")


def _refuse_reversed[Value: (date, timedelta, float)](
    first: Value | None,
    last: Value | None,
    what: str,
    /,
) -> None:
    if first is not None and last is not None and first > last:
        raise MarkupError(f"The min of {what} exceeds its max")


def _verified_picker(picker: Literal["native", "calendar"], /) -> None:
    if picker not in ("native", "calendar"):
        raise MarkupError(f"Unknown date picker: {picker!r}")


def calendar_of(control_id: str, label: str, /, *, disabled: bool = False) -> Child:
    """The ``end`` of the input of a date which has the calendar of the library (internal)."""
    return calendar(control_id, label, css=_END_BUTTON, disabled=disabled)


@names_control
def date_field(  # noqa: PLR0913 - the attributes of an input, each one optional
    label: str,
    *,
    name: str,
    id: str | Target | None = None,  # noqa: A002
    required: bool = False,
    autocomplete: str | None = None,
    autofocus: bool = False,
    value: date | None = None,
    hint: str | None = None,
    error: str | None = None,
    step: int | None = None,
    min: date | None = None,  # noqa: A002
    max: date | None = None,  # noqa: A002
    picker: Literal["native", "calendar"] = "native",
    readonly: bool = False,
    disabled: bool = False,
    validate_endpoint: Address | None = None,
) -> Node:
    """A labelled input for a date, with the values written for you.

    Everything but the values is the one of ``field``: the ids, the ``hint``, the ``error`` and
    the live check by ``validate_endpoint``. ``value``, ``min`` and ``max`` are written as
    ``2026-01-31`` (a ``datetime`` is written as its date on the wall clock of the ``time_zone`` of
    the ``Formats`` of the context: one with a time zone is converted, one without is UTC, as for
    ``datetime_field``). ``step`` is in days. A ``value`` outside
    ``min`` and ``max`` is written as it is - the browser shows it as invalid.

    ``picker`` is what the days are chosen from: ``"native"``, the picker of the browser, or
    ``"calendar"``, a calendar of the library, which looks and speaks as the page does. The input is
    the same in both, a date typed in it too. The button of the calendar stands in the box of the
    input; Space, F4 and Alt+Down in the input open it as well. Its words are
    ``Texts.calendar``, its first day of a week is ``Formats.week_start``, and the day it marks as
    today is the one of the server in the ``time_zone`` of the ``Formats``, on the page as it was
    written. A day which ``min``, ``max`` or ``step`` refuses cannot be picked. The picker of the
    browser stays the only one without the client script, where the main pointer is a finger, and in
    a browser whose own calendar button cannot be taken away (Firefox).

    Raises
    ------
    MarkupError
        When ``min`` is after ``max``, ``step`` is not a whole number above zero, or ``picker`` is
        an unknown one.
    """
    _verified_picker(picker)
    control_id: str = field_id(id, name)
    _verified_span(step, "a date field", whole="days")
    _refuse_reversed(whole_day(min), whole_day(max), "a date field")
    return labelled_input(
        label,
        name=name,
        id=control_id,
        type="date",
        required=required,
        autocomplete=autocomplete,
        autofocus=autofocus,
        value=day_text(value),
        hint=hint,
        error=error,
        step=step,
        min=day_text(min),
        max=day_text(max),
        readonly=readonly,
        disabled=disabled,
        validate_endpoint=validate_endpoint,
        end=calendar_of(control_id, label, disabled=disabled or readonly)
        if picker == "calendar"
        else None,
    )


@names_control
def time_field(  # noqa: PLR0913 - the attributes of an input, each one optional
    label: str,
    *,
    name: str,
    id: str | Target | None = None,  # noqa: A002
    required: bool = False,
    autocomplete: str | None = None,
    autofocus: bool = False,
    value: time | None = None,
    hint: str | None = None,
    error: str | None = None,
    step: float | None = None,
    min: time | None = None,  # noqa: A002
    max: time | None = None,  # noqa: A002
    readonly: bool = False,
    disabled: bool = False,
    validate_endpoint: Address | None = None,
) -> Node:
    """A labelled input for a time of day, with the values written for you.

    Everything but the values is the one of ``field``. ``value``, ``min`` and ``max`` are written as
    ``HH:MM``, or ``HH:MM:SS`` when ``step`` is below a minute or one of them has seconds; a time
    zone and the fractions of a second are dropped, the input holds a wall clock. ``step`` is in
    seconds. A ``value`` outside ``min`` and ``max`` is written as it is - the browser shows it as
    invalid. A ``min`` after the ``max`` is a range over midnight, which a time input allows (22:00
    to 06:00 for a night shift): it is written as given, and the browser takes the times from
    ``min`` to midnight and from midnight to ``max``.

    Raises
    ------
    MarkupError
        When ``step`` is not a number of seconds above zero.
    """
    _verified_span(step, "a time field")
    seconds: bool = wants_seconds(step, value, min, max)
    return labelled_input(
        label,
        name=name,
        id=id,
        type="time",
        required=required,
        autocomplete=autocomplete,
        autofocus=autofocus,
        value=None if value is None else clock_text(value, seconds=seconds),
        hint=hint,
        error=error,
        step=step,
        min=None if min is None else clock_text(min, seconds=seconds),
        max=None if max is None else clock_text(max, seconds=seconds),
        readonly=readonly,
        disabled=disabled,
        validate_endpoint=validate_endpoint,
    )


_DAY_SECONDS: Final = 86_400


def label_id(control_id: str, /) -> str:
    """The id of the label of a field whose control is a group, which it names."""
    return f"{control_id}-label"


def _moment_steps(step: float | None, low: datetime | None, /) -> tuple[int | None, float | None]:
    # the steps of the date and of the time which a step in seconds from ``low`` (or from midnight)
    # leaves: whole days for the date, and for the time every time of day the step ever reaches - a
    # step of 7 hours reaches each hour, on one day or another
    if step is None or step != floor(step):
        return None, step

    whole: int = int(step)
    start: int = 0 if low is None else low.hour * 3600 + low.minute * 60 + low.second
    return (
        whole // _DAY_SECONDS if whole % _DAY_SECONDS == 0 else None,
        gcd(whole, _DAY_SECONDS, start),
    )


@names_control
def datetime_field(  # noqa: PLR0913 - the attributes of an input, each one optional
    label: str,
    *,
    name: str,
    id: str | Target | None = None,  # noqa: A002
    required: bool = False,
    autocomplete: str | None = None,
    autofocus: bool = False,
    value: datetime | Mapping[str, str | Sequence[str]] | None = None,
    hint: str | None = None,
    error: str | None = None,
    step: float | None = None,
    min: datetime | None = None,  # noqa: A002
    max: datetime | None = None,  # noqa: A002
    picker: Literal["native", "calendar"] = "native",
    readonly: bool = False,
    disabled: bool = False,
    validate_endpoint: Address | None = None,
) -> Node:
    """A labelled field for a moment: a date and a time beside each other, under one label.

    The two inputs send ``<name>-date`` (``2026-01-31``) and ``<name>-time`` (``08:05``), which
    ``bind_form`` reads as the one ``datetime`` ``name`` and refuses, saying what is missing, when
    only one is filled in. They stand in a group with the id ``id``, or ``pv-<name>`` when not
    given, which is what ``ui.error_summary`` links to; the ``label`` names it, the ``hint`` and the
    ``error`` describe it. The inputs have the ids ``<id>-date`` and ``<id>-time`` and names of
    their own, ``Texts.datetime_field_date_label`` and ``Texts.datetime_field_time_label``.

    The inputs have no time zone, so ``value``, ``min`` and ``max`` are written as the wall clock of
    the ``time_zone`` of the ``Formats`` of the context: a datetime without a time zone is UTC (as
    in ``paive.formatting``), one with a time zone is converted. The time has its seconds when
    ``step`` is below a minute or one of them has seconds. ``bind_form`` reads the wall clock back
    in the same zone. A ``value`` may be what was sent, too: the values of the submitted form
    (``read_form``, ``read_form_values``, ``Submitted.values``), of which the field shows its own as
    they were typed, one of the two alone as well. With an ``error``, the one which is missing is
    marked invalid, else both are.

    ``min`` and ``max`` limit the date, and the time only when both are on one day: on any other the
    limit of the time depends on the date chosen, which the server checks (``Bounds`` of
    ``bind_form``). A ``value`` outside them is written as it is - the browser shows it as invalid.
    They are compared as moments, before they are written, so an hour which the clocks repeat does
    not make a range look reversed; one whose wall clock is past an end of the calendar (the last
    hours of the year 9999 in Tokyo, say) is not written, as the input cannot hold it. ``step`` is
    in seconds: one of whole days steps the date as well, any other is counted from ``min``, or from
    midnight without one, not from the ``value``. ``picker`` is what the days are chosen from, as
    for ``date_field``.

    ``autofocus`` gives the focus to the date, ``autocomplete`` is written to both inputs, and
    ``validate_endpoint`` checks the moment live, as for a ``field``, once the reader changed it and
    left both inputs, not on the way from the date to the time.

    Raises
    ------
    MarkupError
        When ``min`` is after ``max`` (as moments), ``step`` is not a number of seconds above zero,
        or ``picker`` is an unknown one.
    """
    _verified_picker(picker)
    _verified_span(step, "a datetime field")
    _refuse_reversed(
        None if min is None else instant(min),
        None if max is None else instant(max),
        "a datetime field",
    )
    match value:
        case None:
            day, clock = None, None

        case datetime():
            shown: datetime = local_moment(value)
            day, clock = shown.date(), shown.time()

        case sent:
            day, clock = shown_moment_parts(sent, name)

    # a bound past an end of the calendar on the wall clock is not written: the input cannot hold it
    low, high = (None if at is None else shown_moment(at) for at in (min, max))
    seconds: bool = wants_seconds(step, clock, low, high)
    # the time has limits of its own only where both bounds are on one day: any other time of that
    # day is out of them. Not where the clocks go back between them, which turns the two around
    limits: tuple[str | None, str | None] = (None, None)
    if low is not None and high is not None and low.date() == high.date() and low <= high:
        limits = clock_text(low.time(), seconds=seconds), clock_text(high.time(), seconds=seconds)

    day_step, clock_step = _moment_steps(step, low if limits == (None, None) else None)
    # the browser counts the steps of an input without a ``min`` from the value it is written with.
    # A step of whole days, which would leave midnight alone, keeps the time of the value
    if limits == (None, None) and isinstance(clock_step, int) and clock_step < _DAY_SECONDS:
        limits = clock_text(time(), seconds=seconds), None

    texts: Texts = state_of(Texts)
    group_id: str = field_id(id, name)
    day_id: str = f"{group_id}{DATE_PART}"

    def part(
        suffix: str,
        kind: Literal["date", "time"],
        named_by: str,
        *,
        shown: str | None,
        invalid: bool,
        step: float | None,
        limits: tuple[str | None, str | None],
        focus: bool = False,
        end: Child = None,
    ) -> Node:
        return _input_box(
            htmx.input(
                id=f"{group_id}{suffix}",
                name=f"{name}{suffix}",
                type=kind,
                required=required,
                autocomplete=autocomplete,
                autofocus=focus,
                value=shown,
                step=step,
                min=limits[0],
                max=limits[1],
                readonly=readonly,
                disabled=disabled,
                aria_label=named_by.format(label=label),
                aria_invalid=True if error and invalid else None,
                # the group says it on the way in only: a link of an error summary leads here
                aria_describedby=described(group_id, hint=None, error=error) if invalid else None,
                css=FIELD_INPUT,
            ),
            _PICKER_ICONS[kind],
            end,
        )

    return htmx.div(
        htmx.label(
            accessible_name(label, what=FIELD_LABEL_WHAT),
            required_mark(required),
            id=label_id(group_id),
            for_=day_id,
            css=FIELD_LABEL,
        ),
        htmx.div(
            part(
                DATE_PART,
                "date",
                texts.datetime_field_date_label,
                shown=None if day is None else day.isoformat(),
                # with an error, the one which is missing is the invalid one, else both are
                invalid=day is None or clock is not None,
                step=day_step,
                limits=(
                    None if low is None else low.date().isoformat(),
                    None if high is None else high.date().isoformat(),
                ),
                focus=autofocus,
                end=calendar_of(day_id, label, disabled=disabled or readonly)
                if picker == "calendar"
                else None,
            ),
            part(
                TIME_PART,
                "time",
                texts.datetime_field_time_label,
                shown=None if clock is None else clock_text(clock, seconds=seconds),
                invalid=clock is None or day is not None,
                step=clock_step,
                limits=limits,
            ),
            id=group_id,
            role="group",
            aria_labelledby=label_id(group_id),
            aria_describedby=described(group_id, hint=hint, error=error),
            data={DATETIME: ""},
            css=[_MOMENT, *([_MOMENT_SECONDS] if seconds else [])],
            **live_validation(validate_endpoint, group_id, trigger=EDIT_LEFT),
        ),
        field_notes(group_id, hint=hint, error=error, live=validate_endpoint is not None),
        id=wrapper_id(validate_endpoint, group_id),
        css=[FIELD, _MOMENT_FIELD],
    )


@names_control
def month_field(  # noqa: PLR0913 - the attributes of an input, each one optional
    label: str,
    *,
    name: str,
    id: str | Target | None = None,  # noqa: A002
    required: bool = False,
    autocomplete: str | None = None,
    autofocus: bool = False,
    value: date | None = None,
    hint: str | None = None,
    error: str | None = None,
    step: int | None = None,
    min: date | None = None,  # noqa: A002
    max: date | None = None,  # noqa: A002
    readonly: bool = False,
    disabled: bool = False,
    validate_endpoint: Address | None = None,
) -> Node:
    """A labelled input for a month, with the values written for you.

    Everything but the values is the one of ``field``. ``value``, ``min`` and ``max`` are dates of
    the month, written as ``2026-03`` - the day is dropped (a ``datetime`` is read on the wall clock
    of the ``time_zone`` of the ``Formats`` of the context, as for ``date_field``). ``step`` is in
    months. A ``value`` outside ``min`` and ``max`` is written as it is - the browser shows it as
    invalid.

    Raises
    ------
    MarkupError
        When the month of ``min`` is after the one of ``max``, or ``step`` is not a whole number
        above zero.
    """
    _verified_span(step, "a month field", whole="months")
    low, high = _month_of(min), _month_of(max)
    _refuse_reversed(low, high, "a month field")
    return labelled_input(
        label,
        name=name,
        id=id,
        type="month",
        required=required,
        autocomplete=autocomplete,
        autofocus=autofocus,
        value=_month_text(_month_of(value)),
        hint=hint,
        error=error,
        step=step,
        min=_month_text(low),
        max=_month_text(high),
        readonly=readonly,
        disabled=disabled,
        validate_endpoint=validate_endpoint,
    )


def _month_of(at: date | None, /) -> date | None:
    # the first day of the month a month field shows, on the wall clock of the formats' zone
    day: date | None = whole_day(at)
    return None if day is None else day.replace(day=1)


def _month_text(month: date | None, /) -> str | None:
    # the year of four digits at least, as ``date.isoformat`` writes it
    return None if month is None else f"{month.year:04d}-{month.month:02d}"


@names_control
def week_field(  # noqa: PLR0913 - the attributes of an input, each one optional
    label: str,
    *,
    name: str,
    id: str | Target | None = None,  # noqa: A002
    required: bool = False,
    autocomplete: str | None = None,
    autofocus: bool = False,
    value: date | None = None,
    hint: str | None = None,
    error: str | None = None,
    step: int | None = None,
    min: date | None = None,  # noqa: A002
    max: date | None = None,  # noqa: A002
    readonly: bool = False,
    disabled: bool = False,
    validate_endpoint: Address | None = None,
) -> Node:
    """A labelled input for a week, with the values written for you.

    Everything but the values is the one of ``field``. ``value``, ``min`` and ``max`` are dates of
    the week, written as the ISO week which holds them, ``2026-W10`` - its year is the ISO one, so
    the 31st of December 2026 and the 1st of January 2027 are both ``2026-W53`` (a ``datetime`` is
    read on the wall clock of the ``time_zone`` of the ``Formats`` of the context, as for
    ``date_field``). ``step`` is in weeks. A ``value`` outside ``min`` and ``max`` is written as it
    is - the browser shows it as invalid.

    Raises
    ------
    MarkupError
        When the week of ``min`` is after the one of ``max``, or ``step`` is not a whole number
        above zero.
    """
    _verified_span(step, "a week field", whole="weeks")
    low, high = _week_of(min), _week_of(max)
    _refuse_reversed(low, high, "a week field")
    return labelled_input(
        label,
        name=name,
        id=id,
        type="week",
        required=required,
        autocomplete=autocomplete,
        autofocus=autofocus,
        value=_week_text(_week_of(value)),
        hint=hint,
        error=error,
        step=step,
        min=_week_text(low),
        max=_week_text(high),
        readonly=readonly,
        disabled=disabled,
        validate_endpoint=validate_endpoint,
    )


def _week_of(at: date | None, /) -> date | None:
    # the Monday of the ISO week a week field shows, on the wall clock of the formats' zone - the
    # first day of the calendar is a Monday, so no week starts before it
    day: date | None = whole_day(at)
    return None if day is None else day - timedelta(days=day.weekday())


def _week_text(week: date | None, /) -> str | None:
    if week is None:
        return None

    year, number, _ = week.isocalendar()
    return f"{year:04d}-W{number:02d}"


@names_control
def checkbox(
    label: str,
    *,
    name: str,
    id: str | Target | None = None,  # noqa: A002
    checked: bool = False,
    value: str = "true",
    required: bool = False,
    disabled: bool = False,
    hint: str | None = None,
    error: str | None = None,
) -> Node:
    """A labelled checkbox - sends ``value`` under ``name`` only while checked.

    ``required`` makes the browser refuse a form with the box unchecked and shows the mark of a
    ``field`` after the label; ``disabled`` is as for a ``field``.

    The ``id`` of the input is ``id``, or ``pv-<name>`` when not given, as for every field - so the
    error summary finds it. Give an ``id`` when the same ``name`` appears twice in a page, as for
    several checkboxes of one name and different values.
    The ``hint`` and the ``error`` describe it.
    """
    return _toggle(
        label,
        name=name,
        id=id,
        checked=checked,
        value=value,
        required=required,
        disabled=disabled,
        hint=hint,
        error=error,
        kind="checkbox",
        attributes={},
    )


@names_control
def switch(
    label: str,
    *,
    name: str,
    id: str | Target | None = None,  # noqa: A002
    checked: bool = False,
    value: str = "true",
    required: bool = False,
    disabled: bool = False,
    action: Action | None = None,
    hint: str | None = None,
    error: str | None = None,
) -> Node:
    """A labelled switch - a checkbox with ``role="switch"``, sending ``value`` under ``name``
    only while on.

    Use it for a setting which applies at once, a ``checkbox`` for a choice sent with a form: with
    an ``action`` a change sends it; the newest request replaces a running one, and ``include`` of
    the action adds more values. A ``GET`` or ``DELETE`` sends the switch alone (``name`` and
    ``value`` while it is on, nothing while it is off); a ``POST``, ``PUT`` or ``PATCH`` sends the
    form around it, which holds the switch the same way, or the switch alone outside of a form. The
    state shows by the place of the thumb as well as by the color, and the motion stops with
    ``prefers-reduced-motion``. The ``id``, ``required`` and ``disabled`` are as for a
    ``checkbox``.
    """
    sent: ActionAttributes = {}
    if action is not None:
        sent = live_attributes(
            action.updating(trigger="change" if action.trigger is None else action.trigger)
        )

    return _toggle(
        label,
        name=name,
        id=id,
        checked=checked,
        value=value,
        required=required,
        disabled=disabled,
        hint=hint,
        error=error,
        kind="switch",
        attributes=sent,
    )


def _toggle(
    label: str,
    *,
    name: str,
    id: str | Target | None,  # noqa: A002
    checked: bool,
    value: str,
    required: bool,
    disabled: bool,
    hint: str | None,
    error: str | None,
    kind: Literal["checkbox", "switch"],
    attributes: ActionAttributes,
) -> Node:
    # what a checkbox and a switch share: a checkbox input in its label, with the notes below
    control_id: str = field_id(id, name)
    return htmx.div(
        htmx.label(
            htmx.input(
                id=control_id,
                name=name,
                type="checkbox",
                role="switch" if kind == "switch" else None,
                value=value,
                checked=checked,
                required=required,
                disabled=disabled,
                aria_describedby=described(control_id, hint=hint, error=error),
                aria_invalid=True if error else None,
                css=_SWITCH if kind == "switch" else CHECKBOX,
                **attributes,
            ),
            htmx.span(accessible_name(label, what=FIELD_LABEL_WHAT), required_mark(required)),
            css=_CHOICE,
        ),
        field_notes(control_id, hint=hint, error=error),
        css=[FIELD, _TOGGLE],
    )


def hidden(*, name: str, value: str) -> Node:
    """A hidden input - sends ``value`` under ``name`` with the form.

    Parameters
    ----------
    name : str
        The name the value is sent under.
    value : str
        What is sent. The user never sees it, but may change it with the developer tools - the
        server checks it like any input.
    """
    return htmx.input(type="hidden", name=name, value=value)


def resolved_options(options: Sequence[str | Option | OptionGroup], /) -> Sequence[Option]:
    # every option of the given ones, groups opened, texts made options - and the checks which hold
    # for all of them
    return _distinct(tuple(option for entry in options for option in _resolved(entry)))


def _distinct[Found: Option | DescribedOption](found: Sequence[Found], /) -> Sequence[Found]:
    # the check of the options of every control: each has a value of its own
    values: Sequence[str] = tuple(option.value for option in found)
    if len(set(values)) != len(values):
        raise MarkupError("Options have values of their own, one of them is given twice")

    return found


def _resolved(entry: str | Option | OptionGroup, /) -> Sequence[Option]:
    if isinstance(entry, OptionGroup):
        return tuple(_option(option) for option in entry.options)

    return (_option(entry),)


def _option(option: str | Option, /) -> Option:
    if isinstance(option, str):
        # a text is no ``Option`` yet, so its emptiness is refused here, as a ``MarkupError``
        if not option:
            raise MarkupError("An option has a value - the empty one is the placeholder")

        return Option(value=option)

    return option


def option_label(option: Option | DescribedOption, /) -> str:
    return option.value if option.label is None else option.label


def _select_option(option: str | Option, /, *, value: str | None) -> Node:
    resolved: Option = _option(option)
    return htmx.option(
        option_label(resolved),
        value=resolved.value,
        selected=resolved.value == value,
        disabled=resolved.disabled,
    )


def select_options(
    options: Sequence[str | Option | OptionGroup], /, *, value: str | None
) -> Sequence[Node]:
    # the options of a ``select`` but its empty one, ``value`` selected, which is an enabled one
    known: Sequence[Option] = resolved_options(options)
    if value is not None and value not in (option.value for option in known if not option.disabled):
        raise MarkupError(f"Select value {value!r} is not one of its enabled options")

    return [
        htmx.optgroup(
            [_select_option(option, value=value) for option in entry.options],
            label=entry.label,
        )
        if isinstance(entry, OptionGroup)
        else _select_option(entry, value=value)
        for entry in options
    ]


@names_control
def select(  # noqa: PLR0913 - the attributes of a select, each one optional
    label: str,
    *,
    name: str,
    options: Sequence[str | Option | OptionGroup],
    id: str | Target | None = None,  # noqa: A002
    value: str | None = None,
    required: bool = False,
    autocomplete: str | None = None,
    autofocus: bool = False,
    placeholder: str | None = None,
    disabled: bool = False,
    hint: str | None = None,
    error: str | None = None,
    validate_endpoint: Address | None = None,
) -> Node:
    """A labelled choice of one of ``options``, ``value`` selected.

    An option is a text, an ``Option`` or an ``OptionGroup`` of them. Without ``required`` an
    empty first option, worded ``placeholder``, allows choosing nothing. A ``value`` which is not
    the value of an enabled option is an error, and so is a repeated option value. The empty
    option is there whenever no value is chosen, so a ``required`` select is invalid until the user
    chooses (with ``placeholder`` as its text, empty when ``None``). An empty ``Option`` value or
    an empty ``OptionGroup`` is refused when it is made.
    The ``id`` of the select is ``id``, or ``pv-<name>`` when not given - give an ``id`` when the
    same ``name`` appears twice in a page. ``autocomplete`` (``"country"``, ``"off"``) and
    ``autofocus`` are written to the select, as ``field`` writes them to its input.
    ``validate_endpoint`` checks the choice live, as for a ``field``.
    """
    value = chosen_value(value)
    choices: Sequence[Node] = select_options(options, value=value)
    control_id: str = field_id(id, name)
    return htmx.div(
        htmx.label(
            accessible_name(label, what=FIELD_LABEL_WHAT),
            required_mark(required),
            for_=control_id,
            css=FIELD_LABEL,
        ),
        htmx.div(
            htmx.select(
                # a select without a chosen value shows the empty option, required or not: the
                # first option is otherwise selected by the browser and ``required`` could never
                # fail. A required select whose first option is empty is the "placeholder label
                # option" of HTML, invalid until another one is chosen
                None
                if value is not None and required
                else htmx.option(placeholder, value="", selected=value is None),
                choices,
                id=control_id,
                name=name,
                required=required,
                autocomplete=autocomplete,
                autofocus=autofocus,
                disabled=disabled,
                aria_describedby=described(control_id, hint=hint, error=error),
                aria_invalid=True if error else None,
                css=FIELD_INPUT,
                **live_validation(validate_endpoint, control_id),
            ),
            htmx.span(icon("chevron-down", size="small"), css=SELECT_CHEVRON),
            css=_SELECT_BOX,
        ),
        field_notes(control_id, hint=hint, error=error, live=validate_endpoint is not None),
        id=wrapper_id(validate_endpoint, control_id),
        css=FIELD,
    )


@names_control
def text_area(  # noqa: PLR0913 - the attributes of a text area, each one optional
    label: str,
    *,
    name: str,
    id: str | Target | None = None,  # noqa: A002
    value: str | None = None,
    rows: int = 4,
    required: bool = False,
    autocomplete: str | None = None,
    autofocus: bool = False,
    mono: bool = False,
    hint: str | None = None,
    error: str | None = None,
    max_length: int | None = None,
    min_length: int | None = None,
    counter: int | None = None,
    placeholder: str | None = None,
    readonly: bool = False,
    disabled: bool = False,
    autogrow: bool = False,
    validate_endpoint: Address | None = None,
) -> Node:
    """A labelled multi-line text input; ``mono`` for code and data such as JSON.

    The ``id`` of the input is ``id``, or ``pv-<name>`` when not given - give an ``id`` when the
    same ``name`` appears twice in a page. ``min_length`` and ``max_length`` limit the text the
    browser accepts - they write no hint, give the ``hint`` from the same constant. ``counter``
    counts the characters typed against the most the server takes, as for a ``field``. With
    ``autogrow`` the area grows with its text, between 4.5rem and 24rem, where the browser
    supports ``field-sizing`` (the others keep ``rows``). ``autocomplete`` (``"street-address"``,
    ``"off"``) and ``autofocus`` are written to the text area, as ``field`` writes them to its
    input. ``validate_endpoint`` checks the text live, as for a ``field``.
    """
    return unlabelled_text_area(
        label,
        name=name,
        id=id,
        value=value,
        rows=rows,
        required=required,
        autocomplete=autocomplete,
        autofocus=autofocus,
        mono=mono,
        hint=hint,
        error=error,
        max_length=max_length,
        min_length=min_length,
        counter=counter,
        placeholder=placeholder,
        readonly=readonly,
        disabled=disabled,
        autogrow=autogrow,
        validate_endpoint=validate_endpoint,
    )


def unlabelled_text_area(  # noqa: PLR0913 - the attributes of a text area, each one optional
    label: str | None,
    *,
    name: str,
    id: str | Target | None = None,  # noqa: A002
    value: str | None = None,
    rows: int = 4,
    required: bool = False,
    autocomplete: str | None = None,
    autofocus: bool = False,
    mono: bool = False,
    hint: str | None = None,
    error: str | None = None,
    max_length: int | None = None,
    min_length: int | None = None,
    counter: int | None = None,
    placeholder: str | None = None,
    readonly: bool = False,
    disabled: bool = False,
    autogrow: bool = False,
    validate_endpoint: Address | None = None,
    error_slot: bool = False,
) -> Node:
    # ``text_area`` itself; ``label=None`` leaves the label out, for a component which writes the
    # ``label`` of the id of the area elsewhere (the Markdown editor, above its tabs);
    # ``error_slot`` keeps the element of the error, and the reference to it, for a response to fill
    # (the chat)
    control_id: str = field_id(id, name)
    return htmx.div(
        (
            None
            if label is None
            else htmx.label(
                accessible_name(label, what=FIELD_LABEL_WHAT),
                required_mark(required),
                for_=control_id,
                css=FIELD_LABEL,
            )
        ),
        htmx.textarea(
            value,
            id=control_id,
            name=name,
            rows=rows,
            required=required,
            autocomplete=autocomplete,
            autofocus=autofocus,
            maxlength=max_length,
            minlength=min_length,
            placeholder=placeholder,
            readonly=readonly,
            disabled=disabled,
            spellcheck=False if mono else None,
            aria_describedby=described(
                control_id,
                hint=hint,
                error=error,
                error_slot=error_slot,
                counted=counter is not None,
            ),
            aria_invalid=True if error else None,
            data=_counting(control_id, counter),
            css=[
                FIELD_INPUT,
                _TEXT_AREA,
                *([FIELD_MONOSPACE] if mono else []),
                *([_FIELD_AUTOGROW] if autogrow else []),
            ],
            **live_validation(validate_endpoint, control_id),
        ),
        _counted_notes(
            field_notes(
                control_id,
                hint=hint,
                error=error,
                live=validate_endpoint is not None,
                error_slot=error_slot,
            ),
            control_id,
            value=value,
            counter=counter,
        ),
        id=wrapper_id(validate_endpoint, control_id),
        css=FIELD,
    )


def field_group(
    legend: str,
    children: Child,
    *,
    group_id: str | None,
    required: bool,
    required_text: str | None = None,
    hint: str | None,
    error: str | None,
) -> Node:
    # ``required_text`` is said by a screen reader in place of the mark, which is hidden from it:
    # for a group whose inputs carry no native ``required`` to announce
    # the legend names the group, and the hint and the error describe it - the screen reader
    # reads them when the focus enters the group
    return htmx.fieldset(
        htmx.legend(
            accessible_name(legend, what="A legend"),
            required_mark(required),
            htmx.span(f" ({required_text})", css=VISUALLY_HIDDEN)
            if required and required_text
            else None,
        ),
        None if group_id is None else hint_note(group_id, hint=hint, error=error),
        children,
        # the error under the rows, as the error of a field is under its box
        None if group_id is None else error_note(group_id, error=error),
        id=group_id,
        aria_describedby=None if group_id is None else described(group_id, hint=hint, error=error),
        css=_GROUP,
    )


def _chosen_options(
    kind: Literal["checkbox", "radio"],
    options: Sequence[str | Option | DescribedOption],
    selected: Collection[str],
) -> Sequence[Option | DescribedOption]:
    # the options of a group, and the checks of the ones selected
    known: Sequence[Option | DescribedOption] = _distinct(
        tuple(
            option if isinstance(option, DescribedOption) else _option(option) for option in options
        )
    )
    if not known:
        raise MarkupError(f"A group of {kind}es needs at least one option")

    unknown: Sequence[str] = tuple(
        value for value in selected if value not in (option.value for option in known)
    )
    if unknown:
        raise MarkupError(f"Selected {unknown[0]!r} is not one of the options")

    disabled: Sequence[str] = tuple(
        option.value for option in known if option.disabled and option.value in selected
    )
    if disabled:
        raise MarkupError(f"Selected {disabled[0]!r} is not one of the enabled options")

    return known


def _choice(
    kind: Literal["checkbox", "radio"],
    option: Option | DescribedOption,
    choice_id: str,
    /,
    *,
    name: str,
    selected: Collection[str],
    native_required: bool,
    error: str | None,
    row: Sequence[Style],
    column: Style,
    label: Style | None,
) -> Node:
    # a row of an option: its input, then its label. With a description the label and the
    # description under it are one column, and name and describe the input by their ids: the text
    # of the row, which names the input it holds, would be both
    text: str = accessible_name(option_label(option), what="An option label")
    description: str | None = option.description if isinstance(option, DescribedOption) else None
    labelled_by: str | None = None if description is None else f"{choice_id}-label"
    described_by: str | None = None if description is None else f"{choice_id}-description"
    return htmx.label(
        htmx.input(
            id=choice_id,
            name=name,
            type=kind,
            value=option.value,
            checked=option.value in selected,
            disabled=option.disabled,
            required=native_required,
            aria_labelledby=labelled_by,
            aria_describedby=described_by,
            aria_invalid=True if error else None,
            css=CHECKBOX if kind == "checkbox" else _RADIO,
        ),
        htmx.span(text, css=label)
        if description is None
        else htmx.span(
            htmx.span(text, id=labelled_by, css=label),
            htmx.span(description, id=described_by, css=_FIELD_HINT),
            css=column,
        ),
        css=row,
    )


def _choice_group(
    kind: Literal["checkbox", "radio"],
    legend: str,
    *,
    name: str,
    options: Sequence[str | Option | DescribedOption],
    selected: Collection[str],
    id: str | Target | None,  # noqa: A002
    required: bool,
    native_required: bool,
    required_text: str | None = None,
    hint: str | None,
    error: str | None,
    layout: Layout,
) -> Node:
    known: Sequence[Option | DescribedOption] = _chosen_options(kind, options, selected)
    group_id: str = field_id(id, name)
    return field_group(
        legend,
        [
            htmx.div(
                [
                    _choice(
                        kind,
                        option,
                        f"{group_id}-{index}",
                        name=name,
                        selected=selected,
                        native_required=native_required,
                        error=error,
                        row=[
                            _CHOICE,
                            *([_CHOICE_DESCRIBED] if isinstance(option, DescribedOption) else []),
                        ],
                        column=_CHOICE_TEXT,
                        label=None,
                    )
                    for index, option in enumerate(known)
                ],
                css=picked(_CHOICE_LAYOUTS, layout, "layout"),
            ),
            # checkboxes send the key of their list, so ``bind_form`` tells none checked from a
            # group which is not in the form; a radio group holds one value, never a list
            hidden(name=LISTS, value=name) if kind == "checkbox" else None,
        ],
        group_id=group_id,
        required=required,
        required_text=None if native_required else required_text,
        hint=hint,
        error=error,
    )


@names_control
def checkbox_group(
    legend: str,
    *,
    name: str,
    options: Sequence[str | Option | DescribedOption],
    values: Collection[str] = (),
    id: str | Target | None = None,  # noqa: A002
    required: bool = False,
    required_text: str | None = None,
    hint: str | None = None,
    error: str | None = None,
    layout: Layout = "stack",
) -> Node:
    """A group of checkboxes sharing ``name`` - a choice of any number of ``options``.

    The ``values`` are the selected ones, each has to be the value of an enabled option. The group
    is a ``fieldset`` named by the ``legend`` with the id ``id``, or ``pv-<name>`` when not given;
    its options have the ids ``<id>-0``, ``<id>-1`` and so on. The ``hint`` and the ``error``
    describe the fieldset. ``required`` writes the mark only: HTML cannot require "at least one"
    of checkboxes, so the server checks it and answers with an ``error``; as the mark is hidden
    from assistive technology, the legend of a required group also says ``required_text`` there,
    ``checkbox_group_required_text`` of ``Texts`` when not given; a ``required_text`` given for a
    group which is not ``required`` is a ``MarkupError``, as nothing would show it. ``layout`` is
    one option under another, or side by side. Beside the boxes a hidden input sends ``name`` under
    the key ``pv-lists``, so ``bind_form`` reads a group with none checked as an empty list - not
    as absent, which would be the default of its field. An option is a text, an ``Option`` or a
    ``DescribedOption``, whose description is a line under its label which describes its box.
    """
    if isinstance(values, str):
        raise MarkupError("The selected values are a collection of texts, not one text")

    refuse_unused("required_text", required_text, required, needs="required=True")

    return _choice_group(
        "checkbox",
        legend,
        name=name,
        options=options,
        selected=values,
        id=id,
        required=required,
        native_required=False,
        required_text=(
            state_of(Texts).checkbox_group_required_text if required_text is None else required_text
        ),
        hint=hint,
        error=error,
        layout=layout,
    )


_COUNTED: Final = frozenset({"checked", "total"})
_COUNT_NEEDS: Final = frozenset({"checked"})


@names_control
def checkbox_set(
    legend: str,
    *,
    name: str,
    options: Sequence[str | Option | DescribedOption],
    values: Collection[str] = (),
    id: str | Target | None = None,  # noqa: A002
    all_label: str | None = None,
    count_text: str | None = None,
    mono: bool = False,
    disabled: bool = False,
    hint: str | None = None,
    error: str | None = None,
) -> Node:
    """A set of checkboxes sharing ``name`` under a head box which checks or clears them all.

    The options, the ``values`` and the ids are as for a ``checkbox_group``, and so is the hidden
    input which sends ``name`` under the key ``pv-lists``: ``bind_form`` reads a set with none
    checked as an empty list. The set is a ``fieldset`` named by the ``legend``, with the id
    ``id`` or ``pv-<name>``; the ``hint`` and the ``error`` describe it. Its legend is a row of the
    head box, the legend and the count of the options checked, ``count_text`` with ``{checked}``
    (which it has to use) and ``{total}``, the options which can be checked - a disabled option
    counts in neither. The head box sends nothing; its name is ``all_label``. ``None`` is
    ``checkbox_set_all_label`` and ``checkbox_set_count_text`` of ``Texts``. ``mono`` writes the
    labels of the options in the monospace font, for keys and names of code. ``disabled`` disables
    the whole set, which then sends nothing - not even the hidden input.

    With the script the head box checks or clears every option which is not disabled, and shows
    whether all of them, some (mixed) or none are checked; the count follows. Without it the head
    box is hidden, keeping its place, and the options are sent as checked.

    Raises
    ------
    MarkupError
        When ``values`` is one text, there is no option, a value is not that of an enabled option,
        or ``all_label`` or ``count_text`` is blank, or ``count_text`` uses another placeholder or
        lacks ``{checked}``.
    """
    if isinstance(values, str):
        raise MarkupError("The selected values are a collection of texts, not one text")

    known: Sequence[Option | DescribedOption] = _chosen_options("checkbox", options, values)
    texts: Texts = state_of(Texts)
    count: str = texts.checkbox_set_count_text if count_text is None else count_text
    count_template: str = checked_client_text(
        accessible_name(count, what="The count of a checkbox set"), _COUNTED, required=_COUNT_NEEDS
    )
    total: int = sum(1 for option in known if not option.disabled)
    checked: int = len(frozenset(values))
    group_id: str = field_id(id, name)
    legend_id: str = f"{group_id}-legend"
    return htmx.fieldset(
        # the legend holds the head box, so it names the fieldset by its text alone (labelledby)
        htmx.legend(
            htmx.label(
                htmx.input(
                    type="checkbox",
                    checked=0 < total == checked,
                    disabled=disabled or total == 0,
                    hidden=True,
                    aria_label=accessible_name(
                        texts.checkbox_set_all_label if all_label is None else all_label,
                        what="The head box of a checkbox set",
                    ),
                    data={CHECKBOX_SET_ALL: ""},
                    css=CHECKBOX,
                ),
                htmx.span(accessible_name(legend, what="A legend"), id=legend_id, css=_SET_NAME),
                htmx.span(
                    count.format(checked=checked, total=total),
                    data={CHECKBOX_SET_COUNT: count_template},
                    css=_SET_COUNT,
                ),
                css=_SET_HEAD,
            ),
            css=_SET_LEGEND,
        ),
        htmx.div(
            hint_note(group_id, hint=hint, error=error),
            [
                _choice(
                    "checkbox",
                    option,
                    f"{group_id}-{index}",
                    name=name,
                    selected=values,
                    native_required=False,
                    error=error,
                    row=[_SET_OPTION],
                    column=_SET_TEXT,
                    label=_SET_MONO if mono else None,
                )
                for index, option in enumerate(known)
            ],
            hidden(name=LISTS, value=name),
            error_note(group_id, error=error),
            css=_SET_BODY,
        ),
        id=group_id,
        disabled=disabled,
        aria_labelledby=legend_id,
        aria_describedby=described(group_id, hint=hint, error=error),
        data={CHECKBOX_SET: ""},
        css=_SET,
    )


@names_control
def radio_group(
    legend: str,
    *,
    name: str,
    options: Sequence[str | Option | DescribedOption],
    value: str | None = None,
    id: str | Target | None = None,  # noqa: A002
    required: bool = False,
    hint: str | None = None,
    error: str | None = None,
    layout: Layout = "stack",
) -> Node:
    """A group of radio buttons sharing ``name`` - a choice of one of ``options``.

    ``value`` is the selected one, none when not given or empty; it has to be the value of an
    enabled option. The group is a ``fieldset`` named by the ``legend``, with options (texts,
    ``Option`` or ``DescribedOption``) and ids as for a ``checkbox_group``.
    ``required`` is the native one: the browser asks for a choice before the form is sent.
    """
    chosen: str | None = chosen_value(value)
    return _choice_group(
        "radio",
        legend,
        name=name,
        options=options,
        selected=() if chosen is None else (chosen,),
        id=id,
        required=required,
        native_required=required,
        hint=hint,
        error=error,
        layout=layout,
    )


# the placeholders of the name of a row of a value list, and the one each name has to use: the
# number keeps the names of the rows apart
_ROW_NAMES: Final = frozenset({"label", "number"})
_ROW_NUMBER: Final = frozenset({"number"})
# the types of a value list which have no placeholder, as the date and time fields have none, and
# those which take a step, as the number field and those do
_DATED: Final = frozenset({"date", "time", "datetime-local", "month", "week"})
_STEPPED: Final = _DATED | {"number"}


def _row_template(template: str, what: str, /) -> str:
    # the name of a row as the client script fills it, checked by the one rule of ``Texts``; the
    # server formats ``template`` itself, which gives the same text
    return checked_client_text(
        accessible_name(template, what=what), _ROW_NAMES, required=_ROW_NUMBER
    )


@names_control
def value_list(  # noqa: PLR0913 - the attributes of an input, each one optional
    label: str,
    *,
    name: str,
    values: Sequence[str] = (),
    type: InputType = "text",  # noqa: A002
    id: str | Target | None = None,  # noqa: A002
    required: bool = False,
    required_text: str | None = None,
    placeholder: str | None = None,
    step: int | float | Literal["any"] | None = None,
    autocomplete: str | None = None,
    hint: str | None = None,
    error: str | None = None,
    add_label: str | None = None,
    remove_label: str | None = None,
    item_text: str | None = None,
) -> Node:
    """An editable list of values - one input for each, sharing ``name``, so the form sends the key
    once for each row, in order (``read_form_values``, a ``Sequence`` field of ``bind_form``).

    The ``values`` are the rows shown, as the inputs show them: texts, in order, a repeated one
    kept; without any there is one empty row, which a form sends as a blank and ``bind_form`` drops.
    Beside the rows a hidden input sends ``name`` under the key ``pv-lists``, which neither a
    removal nor a reset takes: ``bind_form`` reads a list whose every row is removed or blank as an
    empty one - not as absent, which would be the default of its field. The list is a ``fieldset``
    named by the ``label`` with the id ``id``, or ``pv-<name>`` when not given, which is what
    ``ui.error_summary`` links to; the ``hint`` and the ``error`` describe it, and an ``error``
    marks its inputs invalid. ``required`` writes the mark only, as for a ``checkbox_group``: HTML
    cannot require "at least one" value, so the server checks it; the legend of a required list also
    says ``required_text`` to assistive technology, ``value_list_required_text`` of ``Texts`` when
    not given; a ``required_text`` given for a list which is not ``required`` is a ``MarkupError``,
    as nothing would show it. ``type``, ``placeholder``, ``step`` and ``autocomplete`` are those of
    every input of the list.

    With the script each row has a button which removes it, and the button after the list adds an
    empty row from a template in the page, with no request; the focus goes to the new input, and
    after a removal to the row which took the place of the one removed, else the one before it,
    else the add button. A reset of the form brings back the rows the page was written with.
    Without the script the buttons are hidden and the form sends the rows shown. Each input and
    each remove button has a name of its own, ``item_text`` and ``remove_label`` with ``{label}``
    the label and ``{number}`` the place of the row, counted from 1 (``Tags 2``, ``Remove Tags 2``),
    which the script writes again as the rows change. ``add_label`` is the add button; ``None`` is
    ``value_list_add_label``, ``value_list_remove_label`` and ``value_list_item_text`` of
    ``Texts``.

    Raises
    ------
    MarkupError
        When ``values`` is one text, ``step`` is neither a number above zero nor ``"any"`` or is
        given for a ``type`` which takes none (only ``"number"`` and the dates and times do),
        ``placeholder`` is given for a date or time ``type``, ``required_text`` is given without
        ``required``, or an ``item_text`` or a ``remove_label`` is blank, uses another placeholder
        or lacks ``{number}``.
    """
    if isinstance(values, str):
        raise MarkupError("The values of a value list are a sequence of texts, not one text")

    refuse_unused("required_text", required_text, required, needs="required=True")
    written_step: str | None = _verified_step(step, "a value list")
    if written_step is not None and type not in _STEPPED:
        raise MarkupError(f"A value list of type {type!r} takes no step")

    if placeholder is not None and type in _DATED:
        raise MarkupError(f"A value list of type {type!r} takes no placeholder")

    texts: Texts = state_of(Texts)
    item: str = texts.value_list_item_text if item_text is None else item_text
    remove: str = texts.value_list_remove_label if remove_label is None else remove_label
    item_template: str = _row_template(item, "A row of a value list")
    remove_template: str = _row_template(remove, "The remove button of a value list")
    group_id: str = field_id(id, name)

    def row(value: str | None, item_name: str, remove_name: str, *, hidden: bool) -> Node:
        return htmx.li(
            htmx.input(
                name=name,
                type=type,
                value=value,
                placeholder=placeholder,
                step=written_step,
                autocomplete=autocomplete,
                aria_label=item_name,
                aria_invalid=True if error else None,
                css=[FIELD_INPUT, _VALUE_INPUT],
            ),
            htmx.button(
                icon("x", size="small"),
                type="button",
                hidden=hidden,
                aria_label=remove_name,
                title=remove_name,
                data={VALUE_LIST_PART: VALUE_LIST_REMOVE},
                css=[*icon_button_styles("ghost", "small"), _VALUE_REMOVE],
            ),
            data={VALUE_LIST_PART: VALUE_LIST_ROW},
            css=_VALUE_ROW,
        )

    def numbered(template: str, number: int, /) -> str:
        return template.format(label=label, number=number)

    return field_group(
        label,
        htmx.div(
            htmx.ul(
                [
                    row(value, numbered(item, number), numbered(remove, number), hidden=True)
                    for number, value in enumerate(values or [None], start=1)
                ],
                data={VALUE_LIST_PART: VALUE_LIST_ROWS},
                css=_VALUE_ROWS,
            ),
            htmx.button(
                icon("plus"),
                accessible_name(
                    texts.value_list_add_label if add_label is None else add_label,
                    what="The add button of a value list",
                ),
                type="button",
                hidden=True,
                data={VALUE_LIST_PART: VALUE_LIST_ADD},
                css=[*button_styles("secondary", "small", False), _VALUE_ADD],
            ),
            htmx.template(
                row(None, item_template, remove_template, hidden=False),
                data={VALUE_LIST_PART: VALUE_LIST_TEMPLATE},
            ),
            # outside the rows, so neither a removal nor a reset takes it: ``bind_form`` reads the
            # list as cleared when every row is removed or blank, not as absent
            hidden(name=LISTS, value=name),
            data={VALUE_LIST: label},
            css=_VALUE_LIST,
        ),
        group_id=group_id,
        required=required,
        required_text=texts.value_list_required_text if required_text is None else required_text,
        hint=hint,
        error=error,
    )


@names_control
def slider(
    label: str,
    *,
    name: str,
    min: int | float,  # noqa: A002
    max: int | float,  # noqa: A002
    step: int | float | Literal["any"] | None = None,
    value: int | float | None = None,
    id: str | Target | None = None,  # noqa: A002
    min_label: str | None = None,
    max_label: str | None = None,
    disabled: bool = False,
    hint: str | None = None,
    error: str | None = None,
) -> Node:
    """A labelled slider - a range input with its value shown beside the label.

    The ``output`` shows the value and follows the thumb (the client script reads ``SLIDER_OUTPUT``
    from the input); it is no live region, as a slider announces its value itself. ``value`` is
    the middle of the range, rounded to a step, when not given. The ``id`` is as for a ``field``,
    the output has ``<id>-output``.

    ``min_label`` and ``max_label`` say what the ends mean (``Precise``, ``Creative``): they stand
    under the track, each at its end, and describe the slider. On a right-to-left page the ends are
    swapped, as the track is.
    """
    if not (isfinite(min) and isfinite(max)) or min > max:
        raise MarkupError("A slider needs a finite min which is not above its max")

    _verified_step(step, "a slider")

    if value is None:
        value = _middle(min, max, step)

    elif not min <= value <= max:
        raise MarkupError(f"Slider value {value!r} is outside of {min!r} to {max!r}")

    control_id: str = field_id(id, name)
    output_id: str = f"{control_id}-output"
    ends_id: str = f"{control_id}-ends"
    ends: Sequence[str | None] = [
        None if text is None else accessible_name(text, what="An end label of a slider")
        for text in (min_label, max_label)
    ]
    labelled: bool = any(ends)
    notes: str | None = described(control_id, hint=hint, error=error)
    return htmx.div(
        htmx.div(
            htmx.label(
                accessible_name(label, what=FIELD_LABEL_WHAT), for_=control_id, css=_SLIDER_LABEL
            ),
            htmx.output(
                _plain(value), id=output_id, for_=control_id, aria_live="off", css=_SLIDER_VALUE
            ),
            css=_SLIDER_HEAD,
        ),
        htmx.input(
            id=control_id,
            name=name,
            type="range",
            min=min,
            max=max,
            step=step,
            value=_plain(value),
            disabled=disabled,
            aria_describedby=" ".join(filter(None, (ends_id if labelled else None, notes))) or None,
            aria_invalid=True if error else None,
            data={SLIDER_OUTPUT: output_id},
            css=_SLIDER,
        ),
        # the space keeps the two texts apart in the description; a missing one keeps its place
        htmx.div(htmx.span(ends[0]), " ", htmx.span(ends[1]), id=ends_id, css=_SLIDER_ENDS)
        if labelled
        else None,
        field_notes(control_id, hint=hint, error=error),
        css=FIELD,
    )


def _middle(
    low: int | float, high: int | float, step: int | float | Literal["any"] | None
) -> int | float:
    # where the browser puts the thumb of a range without a value: the middle, on a step
    middle: float = low + (high - low) / 2
    if step == "any":
        return middle

    size: float = 1 if step is None else step
    snapped: float = low + floor((middle - low) / size + 0.5) * size
    return snapped - size if snapped > high else snapped


@names_control
def file_field(
    label: str,
    *,
    name: str,
    id: str | Target | None = None,  # noqa: A002
    accept: Sequence[str] | None = None,
    multiple: bool = False,
    required: bool = False,
    disabled: bool = False,
    hint: str | None = None,
    error: str | None = None,
) -> Node:
    """A labelled file input.

    ``accept`` lists what the browser offers: extensions (``".pdf"``) and types (``"image/png"``,
    ``"image/*"``); it is a hint to the user's dialog, never a check - the server checks the file.
    The form which sends it has to be ``form(..., multipart=True)``: nothing here can tell which
    form a field is put in, and a form of another encoding sends only the names of the files.
    """
    verified_accept(accept)

    control_id: str = field_id(id, name)
    return htmx.div(
        field_label(label, control_id, required=required),
        htmx.input(
            id=control_id,
            name=name,
            type="file",
            accept=",".join(accept) if accept else None,
            multiple=multiple,
            required=required,
            disabled=disabled,
            aria_describedby=described(control_id, hint=hint, error=error),
            aria_invalid=True if error else None,
            css=[FILE_INPUT, _FILE_FIELD],
        ),
        field_notes(control_id, hint=hint, error=error),
        css=FIELD,
    )
