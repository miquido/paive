import json
from collections.abc import Mapping, MutableMapping
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

from paive.components import Datum, Series, ui
from paive.formatting import decimal, moment, number, percent, time_of
from paive.markup import render

BASELINE = Path(__file__).with_name("formatting_baseline.json")


def samples() -> Mapping[str, str]:
    """What every formatting function and each component using them writes, with the defaults."""
    aware = datetime(2026, 3, 29, 1, 30, tzinfo=timezone(timedelta(hours=-5)))
    naive = datetime(2026, 1, 31, 8, 5, 59)
    values = (0, 0.0005, 0.25, -0.0, -3, 12, 999.5, 1234.5678, 1234567, -9876543.21, 1e15)
    written: MutableMapping[str, str] = {}
    for value in values:
        written[f"number {value!r}"] = number(int(value))
        written[f"decimal {value!r}"] = decimal(value)
        written[f"decimal 0 {value!r}"] = decimal(value, places=0)
        written[f"decimal 6 {value!r}"] = decimal(value, places=6)
    for fraction in (0, 0.004, 0.125, 0.5, 0.995, 1, 1.5, -0.2):
        written[f"percent {fraction!r}"] = percent(fraction)
    for at in (naive, aware, datetime(2026, 12, 31, 23, 59, tzinfo=UTC)):
        written[f"moment {at.isoformat()}"] = moment(at)
        written[f"time_of {at.isoformat()}"] = render(time_of(at))
    written["progress"] = render(ui.progress("Upload", value=0.125))
    written["progress max"] = render(ui.progress("Upload", value=3, max=7))
    written["meter fraction"] = render(ui.meter("Disk", value=0.375))
    written["meter range"] = render(ui.meter("Load", value=1234.5678, min=0, max=5000))
    written["chat"] = render(ui.chat_message("Hi", author="Ann", at=naive))
    written["chat aware"] = render(ui.chat_message("Hi", author="Ann", at=aware, side="outgoing"))
    data = (
        Datum(label="a", value=1234.5),
        Datum(label="b", value=0.0123),
        Datum(label="c", value=7),
    )
    series = (
        Series(name="x", values=(1.25, 1234.5, 3.14159, 0.001, -7.5)),
        Series(name="y", values=(2, 4, 6, 1e6, 8)),
    )
    labels = ("a", "b", "c", "d", "e")
    written["bar"] = render(ui.bar_chart("Bars", data=data))
    written["bar horizontal"] = render(ui.bar_chart("Bars", data=data, orientation="horizontal"))
    written["grouped"] = render(ui.grouped_bar_chart("G", labels=labels, series=series))
    written["stacked"] = render(
        ui.grouped_bar_chart("G", labels=labels, series=series, stacked=True)
    )
    written["line"] = render(ui.line_chart("L", labels=labels, series=series))
    written["area"] = render(ui.line_chart("L", labels=labels, series=series, area=True))
    written["donut"] = render(ui.donut_chart("D", data=data))
    return written


def test_defaults_write_what_they_always_did() -> None:
    assert samples() == json.loads(BASELINE.read_text(encoding="utf-8"))
