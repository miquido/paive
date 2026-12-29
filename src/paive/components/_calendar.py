import json
from collections.abc import Mapping
from typing import Final

from paive._context import state_of
from paive._hooks import (
    CALENDAR,
    CALENDAR_DAY,
    CALENDAR_HEADING,
    CALENDAR_MONTHS,
    CALENDAR_OUTSIDE,
    CALENDAR_STEP,
    CALENDAR_TODAY,
    CALENDAR_WEEK_START,
    MIRRORED,
    POPOVER,
)
from paive._moments import today
from paive.components._base import (
    ANCHOR_AREAS,
    ANCHORED_PANEL,
    STATE_MOTION,
    TEXT_STYLES,
    focus_ring,
)
from paive.components._buttons import icon_button_styles
from paive.components._icons import IconName, icon
from paive.components._layout import VISUALLY_HIDDEN
from paive.formatting import Formats
from paive.markup import Child, Node, Style, Styles, htmx
from paive.texts import CalendarText, Texts, client_template

_DAYS: Final = 7
# where the week starts in the names of the days, which begin with Monday
_FIRST_DAYS: Final[Mapping[str, int]] = {"monday": 0, "friday": 4, "saturday": 5, "sunday": 6}

# the panel is the shared anchored one, as wide as its seven columns. Its button is in the box of
# the input, 1.5rem and at least 24px high in 2rem: the margin puts the panel at the edge of the box
_PANEL: Final = htmx.style(
    padding="0.75rem",
    margin_block="calc((2rem - max(1.5rem, 24px)) / 2)",
)
_HEAD: Final = htmx.style(display="flex", align_items="center", margin_bottom="0.5rem")
_HEADING: Final = htmx.style(
    {**TEXT_STYLES["label-medium"], "font-weight": 500},
    flex="1",
    text_align="center",
)
# two chevrons as one icon: the second over the empty side of the first
_DOUBLE: Final = htmx.style(
    display="inline-flex", when={" > :last-child": {"margin-inline-start": "-0.7rem"}}
)
_DAY: Final = f" td[data-{CALENDAR_DAY}]"
_CHOSEN: Final = f'{_DAY}[aria-selected="true"]'
_REFUSED: Final = f'{_DAY}[aria-disabled="true"]'
_TODAY: Final = f"{_DAY}[aria-current]"
# the days are cells which take the focus, not buttons in cells. Today has an edge, the chosen day
# the fill of the accent (with a gap in the edge when it is today); a day which cannot be picked is
# struck out, not only paler than the muted days of the months beside. The forced-colors mode drops
# the fills and the edges: there the chosen day and the refused ones opt out of it and take the
# system colours, as does the focus ring, in the one of the text, which the fill of the chosen day
# is not; the days of the months beside are smaller and slanted, and ``base.css`` marks what is
# ``aria-current``
_GRID: Final = htmx.style(
    {
        **TEXT_STYLES["label-medium"],
        "--day-on": "var(--pv-accent)",
        "--day-on-hover": "var(--pv-accent-hover)",
        "--day-on-text": "var(--pv-accent-text)",
        "--day-over": "var(--pv-accent-soft)",
        "--day-over-text": "var(--pv-accent-fg)",
        "--day-off": "var(--pv-text-disabled)",
        "--day-focus": "var(--pv-focus)",
        "--day-outside-size": "1em",
        "--day-outside-style": "normal",
    },
    margin="-2px",
    border_collapse="separate",
    border_spacing="2px",
    font_variant_numeric="tabular-nums",
    text_align="center",
    user_select="none",
    when={
        " :is(th, td)": {
            "position": "relative",
            "box-sizing": "border-box",
            "width": "max(2rem, 24px)",
            "height": "max(2rem, 24px)",
            "padding": "0",
        },
        " th": {
            **TEXT_STYLES["paragraph-small"],
            "height": "1.5rem",
            "font-weight": 500,
            "color": "var(--pv-muted)",
        },
        _DAY: {
            "cursor": "pointer",
            "border-radius": "var(--pv-radius)",
            "transition": STATE_MOTION,
        },
        f"{_DAY}[data-{CALENDAR_OUTSIDE}]": {
            "color": "var(--pv-muted)",
            "font-size": "var(--day-outside-size)",
            "font-style": "var(--day-outside-style)",
        },
        f'{_DAY}:not([aria-disabled="true"]):hover': {"background": "var(--pv-fill-ghost-hover)"},
        _TODAY: {"font-weight": 600, "box-shadow": "inset 0 0 0 1px var(--pv-accent-fg)"},
        _CHOSEN: {
            "forced-color-adjust": "none",
            "color": "var(--day-on-text)",
            "background": "var(--day-on)",
        },
        f"{_CHOSEN}:hover": {"background": "var(--day-on-hover)"},
        f"{_CHOSEN}[aria-current]": {
            "box-shadow": "inset 0 0 0 1px var(--day-on), inset 0 0 0 2px var(--day-on-text)"
        },
        _REFUSED: {
            "forced-color-adjust": "none",
            "color": "var(--day-off)",
            "text-decoration": "line-through",
            "cursor": "not-allowed",
        },
        # a value which the field does not take
        f"{_CHOSEN}{_REFUSED.removeprefix(_DAY)}": {
            "color": "var(--day-over-text)",
            "background": "var(--day-over)",
        },
        f"{_DAY}:focus-visible": focus_ring(1, color="var(--day-focus)"),
    },
    media={
        "(forced-colors: active)": {
            "--day-on": "Highlight",
            "--day-on-hover": "Highlight",
            "--day-on-text": "HighlightText",
            "--day-over": "Highlight",
            "--day-over-text": "HighlightText",
            "--day-off": "GrayText",
            "--day-focus": "CanvasText",
            "--day-outside-size": "0.85em",
            "--day-outside-style": "italic",
        }
    },
)

# every style above, for the application to declare them
STYLES: Final = Styles.of(
    ANCHORED_PANEL,
    ANCHOR_AREAS.values(),
    VISUALLY_HIDDEN,
    _PANEL,
    _HEAD,
    _HEADING,
    _DOUBLE,
    _GRID,
)


def _step(name: IconName, label: str, months: int, /) -> Node:
    # a button which moves the shown month: one chevron for a month, two for a year
    drawn: Node = icon(name, size="small")
    return htmx.button(
        drawn if abs(months) == 1 else htmx.span(drawn, drawn, css=_DOUBLE),
        type="button",
        aria_label=label,
        title=label,
        data={CALENDAR_STEP: str(months)},
        css=icon_button_styles("ghost", "small"),
    )


def calendar_ids(control_id: str, /) -> tuple[str, str, str]:
    """The ids ``calendar`` writes for ``control_id``: of its panel, heading and button."""
    panel: str = f"{control_id}-calendar"
    return panel, f"{panel}-heading", f"{panel}-button"


def calendar(control_id: str, label: str, /, *, css: Style, disabled: bool) -> Child:
    """The button of the calendar of the date input ``control_id``, hidden, and its panel.

    ``label`` is the label of the field, ``css`` places the button in the box of the input. The
    client script shows the button and draws the days (``client/calendar.js``).
    """
    texts: CalendarText = state_of(Texts).calendar
    first: int = _FIRST_DAYS[state_of(Formats).week_start]
    panel_id, heading_id, button_id = calendar_ids(control_id)
    name: str = texts.open_label.format(label=label)
    return (
        htmx.button(
            icon("calendar", size="small"),
            type="button",
            id=button_id,
            hidden=True,
            disabled=disabled,
            aria_label=name,
            title=name,
            aria_haspopup="dialog",
            aria_expanded=False,
            popovertarget=panel_id,
            css=[*icon_button_styles("ghost", "small"), css],
        ),
        htmx.div(
            htmx.div(
                _step("chevron-left", texts.previous_year_label, -12),
                _step("chevron-left", texts.previous_month_label, -1),
                htmx.div(id=heading_id, aria_live="polite", css=_HEADING),
                _step("chevron-right", texts.next_month_label, 1),
                _step("chevron-right", texts.next_year_label, 12),
                data={MIRRORED: ""},
                css=_HEAD,
            ),
            htmx.table(
                htmx.thead(
                    htmx.tr(
                        [
                            htmx.th(
                                htmx.span(texts.weekdays_short[day], aria_hidden=True),
                                htmx.span(texts.weekdays[day], css=VISUALLY_HIDDEN),
                                scope="col",
                            )
                            for day in ((first + index) % _DAYS for index in range(_DAYS))
                        ]
                    )
                ),
                htmx.tbody(),
                role="grid",
                aria_labelledby=heading_id,
                css=_GRID,
            ),
            id=panel_id,
            role="dialog",
            aria_modal=True,
            aria_label=name,
            popover="auto",
            data={
                POPOVER: "end",
                CALENDAR: control_id,
                CALENDAR_TODAY: today().isoformat(),
                CALENDAR_MONTHS: json.dumps([*texts.months], ensure_ascii=False),
                CALENDAR_HEADING: client_template(texts.month_heading, {"month", "year"}),
                # as the script counts the days of a week, Sunday being 0
                CALENDAR_WEEK_START: str((first + 1) % _DAYS),
            },
            css=[ANCHORED_PANEL, ANCHOR_AREAS["end"], _PANEL],
        ),
    )
