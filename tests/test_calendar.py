import json
import re
from collections.abc import Mapping, Sequence
from datetime import UTC, date, datetime, tzinfo
from typing import Any, Literal, Self

import pytest
from haiway import ValidationError, ctx

from paive import Formats, Texts, ui
from paive._moments import today
from paive.components import STYLES, CalendarText, Target
from paive.markup import MarkupError, render
from tests.test_texts_defaults import TODAY

WEEK = ("Mo", "Tu", "We", "Th", "Fr", "Sa", "Su")
BUTTON = re.compile(r"<button[^>]*popovertarget[^>]*>")


def calendar_field(**options: Any) -> str:
    return render(ui.date_field("Due", name="due", picker="calendar", **options))


def input_of(html: str, /) -> str:
    found = re.search(r"<input[^>]*>", html)
    assert found is not None
    return found[0]


def button_of(html: str, /) -> str:
    found = BUTTON.search(html)
    assert found is not None
    return found[0]


def panel_of(html: str, /) -> str:
    found = re.search(r"<div[^>]*role=\"dialog\"[^>]*>", html)
    assert found is not None
    return found[0]


def heads_of(html: str, /) -> Sequence[tuple[str, str]]:
    # the short text of each head, hidden from assistive technology, and the name it is told by
    return re.findall(
        r"<th scope=\"col\"><span aria-hidden=\"true\">([^<]+)</span>"
        r"<span[^>]*>([^<]+)</span></th>",
        html,
    )


def clock_at(moment: datetime, /) -> type[datetime]:
    class Clock(datetime):
        @classmethod
        def now(cls, tz: tzinfo | None = None) -> Self:
            return cls.fromtimestamp(moment.timestamp(), tz)

    return Clock


def test_the_native_picker_is_the_default_and_writes_the_plain_field() -> None:
    plain = render(ui.date_field("Due", name="due", min=date(2026, 1, 1)))
    assert plain == render(ui.date_field("Due", name="due", min=date(2026, 1, 1), picker="native"))
    for absent in ("<button", "calendar", "popover", "<table"):
        assert absent not in plain


def test_the_input_of_a_calendar_is_the_one_of_the_plain_field() -> None:
    values: Mapping[str, Any] = {
        "value": date(2026, 3, 10),
        "min": date(2026, 3, 1),
        "max": date(2026, 3, 31),
        "step": 7,
        "required": True,
        "hint": "h",
        "validate_endpoint": "/check",
    }
    html = calendar_field(**values)
    written = input_of(html)
    assert written == input_of(render(ui.date_field("Due", name="due", **values)))
    for attribute in (
        'type="date"',
        'value="2026-03-10"',
        'min="2026-03-01"',
        'max="2026-03-31"',
        'step="7"',
        "required",
    ):
        assert attribute in written

    assert 'id="pv-due-field"' in html
    assert 'id="pv-due-hint"' in html


def test_the_button_is_hidden_and_opens_the_panel_named_as_it_is() -> None:
    html = calendar_field()
    button = button_of(html)
    for written in (
        'type="button"',
        " hidden",
        'id="pv-due-calendar-button"',
        'popovertarget="pv-due-calendar"',
        'aria-label="Choose Due"',
        'title="Choose Due"',
        'aria-haspopup="dialog"',
        'aria-expanded="false"',
    ):
        assert written in button

    assert "disabled" not in button
    panel = panel_of(html)
    for written in (
        'id="pv-due-calendar"',
        'popover="auto"',
        'aria-modal="true"',
        'aria-label="Choose Due"',
        'data-calendar="pv-due"',
        'data-popover="end"',
        'data-calendar-heading="{month} {year}"',
    ):
        assert written in panel

    assert re.search(
        r"<div[^>]*id=\"pv-due-calendar-heading\"[^>]*aria-live=\"polite\"[^>]*></div>", html
    )
    assert re.search(
        r"<table[^>]*role=\"grid\"[^>]*aria-labelledby=\"pv-due-calendar-heading\"", html
    )
    # the days are the script's
    assert "<tbody></tbody>" in html
    steps = re.findall(r"<button[^>]*data-calendar-step=\"(-?\d+)\"[^>]*>", html)
    assert steps == ["-12", "-1", "1", "12"]
    assert re.findall(r"aria-label=\"((?:Previous|Next)[^\"]*)\"", html) == [
        "Previous year",
        "Previous month",
        "Next month",
        "Next year",
    ]


@pytest.mark.parametrize("control", ["when", Target(id="when")])
def test_the_ids_derive_from_the_id_of_the_control(control: str | Target) -> None:
    html = calendar_field(id=control)
    assert set(re.findall(r" id=\"([^\"]+)\"", html)) == {
        "when",
        "when-calendar",
        "when-calendar-button",
        "when-calendar-heading",
    }
    assert 'data-calendar="when"' in html


@pytest.mark.parametrize("closed", ["readonly", "disabled"])
def test_the_button_of_a_field_which_takes_no_date_is_disabled(closed: str) -> None:
    html = calendar_field(**{closed: True})
    assert f" {closed}" in input_of(html)
    assert " disabled" in button_of(html)


@pytest.mark.parametrize("picker", ["", "none", None, True])
def test_an_unknown_picker_is_refused(picker: Any) -> None:
    with pytest.raises(MarkupError, match="Unknown date picker"):
        ui.date_field("Due", name="due", picker=picker)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("week_start", "first", "counted"),
    [("monday", 0, 1), ("friday", 4, 5), ("saturday", 5, 6), ("sunday", 6, 0)],
)
async def test_the_week_begins_where_the_formats_say(
    week_start: Literal["monday", "friday", "saturday", "sunday"], first: int, counted: int
) -> None:
    async with ctx.scope("test", Formats(week_start=week_start)):
        html = calendar_field()

    assert [short for short, _ in heads_of(html)] == [*WEEK[first:], *WEEK[:first]]
    # as the script counts them, from Sunday
    assert f'data-calendar-week-start="{counted}"' in html


def test_a_week_begins_on_monday_by_default_and_on_no_other_day() -> None:
    assert Formats().week_start == "monday"
    assert Formats().updating(week_start="sunday").week_start == "sunday"
    with pytest.raises(ValidationError, match="week_start"):
        Formats(week_start="tuesday")


@pytest.mark.asyncio
async def test_the_words_are_those_of_the_texts_of_the_context() -> None:
    text = CalendarText(
        open_label="{label}: wybierz",
        previous_year_label="Rok wstecz",
        month_heading="{year}, {month}",
        months=[f'M"{index}' for index in range(12)],
        weekdays=[f"Dzień {index}" for index in range(7)],
        weekdays_short=[f"D{index}" for index in range(7)],
    )
    async with ctx.scope("test", Texts(calendar=text)):
        html = calendar_field()

    assert 'aria-label="Due: wybierz"' in button_of(html)
    assert 'aria-label="Due: wybierz"' in panel_of(html)
    assert 'aria-label="Rok wstecz"' in html
    assert 'data-calendar-heading="{year}, {month}"' in html
    assert heads_of(html) == [(f"D{index}", f"Dzień {index}") for index in range(7)]
    months = re.search(r"data-calendar-months=\"([^\"]*)\"", html)
    assert months is not None
    assert json.loads(months[1].replace("&quot;", '"').replace("&#34;", '"')) == [*text.months]


@pytest.mark.asyncio
async def test_today_is_the_day_of_the_server_in_the_zone_of_the_formats(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # 14 hours ahead of UTC it is the next day already, 11 behind still the day before
    monkeypatch.setattr(
        "paive._moments.datetime", clock_at(datetime(2026, 12, 31, 10, 30, tzinfo=UTC))
    )
    assert today() == date(2026, 12, 31)
    assert TODAY.findall(calendar_field()) == ["2026-12-31"]
    for zone, day in (("Pacific/Kiritimati", "2027-01-01"), ("Pacific/Pago_Pago", "2026-12-30")):
        assert today(formats=Formats(time_zone=zone)).isoformat() == day
        async with ctx.scope("test", Formats(time_zone=zone)):
            assert TODAY.findall(calendar_field()) == [day]


def test_the_picker_of_the_browser_is_hidden_only_while_the_button_is_shown() -> None:
    css = STYLES.stylesheet()
    picker = "input::-webkit-calendar-picker-indicator"
    assert f" > {picker}{{display:none}}" in css
    assert f":has(> [hidden]) > {picker}{{display:revert}}" in css
