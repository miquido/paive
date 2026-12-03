import re
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta, timezone

import pytest
from haiway import ValidationError, ctx

from paive import STREAM_END
from paive.components import STYLES, TIMELINE, Target, TimelineEntry, ui
from paive.formatting import Formats
from paive.markup import MarkupError, htmx, render
from paive.pages import ON_READY
from tests._client import client_source

HOSTILE = '"><script>alert(1)</script>'

NOON = datetime(2026, 1, 31, 12, 0, tzinfo=UTC)


def _entry(title: str = "Deployed", at: datetime = NOON, **more: object) -> TimelineEntry:
    return TimelineEntry(title=title, at=at, **more)  # pyright: ignore[reportArgumentType]


def _headings(html: str) -> Sequence[str]:
    return re.findall(r"<li data-day-heading=\"[^\"]*\"><h\d>([^<]*)</h\d></li>", html)


def test_a_timeline_is_a_named_ordered_list_of_entries() -> None:
    html = render(ui.timeline(_entry("First"), _entry("Second"), label="Activity", id="feed"))
    assert html.startswith('<ol id="feed" role="list" aria-label="Activity"')
    assert f"data-{TIMELINE}" in html
    assert 'data-heading-level="3"' in html
    assert html.count("<li data-day=") == 2
    assert html.endswith("</ol>")
    assert "hx-sse" not in html


def test_an_entry_shows_its_title_time_actor_description_content_icon_and_tone() -> None:
    entry = _entry(
        "Deployed",
        description="To production",
        actor="Ada",
        icon="check",
        tone="success",
        content=htmx.p("More detail"),
    )
    html = render(ui.timeline(entry, label="Activity"))
    assert ">Deployed</span>" in html
    assert ">Ada</span>" in html
    assert ">To production</span>" in html
    assert "<p>More detail</p>" in html
    assert '<time datetime="2026-01-31T12:00:00+00:00">2026-01-31 12:00 UTC</time>' in html
    assert "<svg" in html
    assert 'aria-hidden="true"' in html
    assert 'data-day="2026-01-31" data-day-label="2026-01-31"' in html


def test_an_entry_without_an_icon_is_a_dot_and_one_without_the_rest_writes_none_of_it() -> None:
    plain = render(ui.timeline(_entry(), label="Activity"))
    assert "<svg" not in plain
    assert "<p>" not in plain
    with_icon = render(ui.timeline(_entry(icon="check"), label="Activity"))
    assert plain != with_icon


def test_the_tone_of_an_entry_colours_its_marker() -> None:
    sheet = STYLES.stylesheet()
    assert "var(--pv-ok)" in sheet
    plain = render(ui.timeline(_entry(), label="A"))
    toned = render(ui.timeline(_entry(tone="error"), label="A"))
    info = render(ui.timeline(_entry(tone="info"), label="A"))
    assert plain == info
    assert plain != toned


def test_a_day_has_one_heading_before_its_first_entry() -> None:
    html = render(
        ui.timeline(
            _entry("c", NOON + timedelta(days=1, hours=1)),
            _entry("b", NOON + timedelta(days=1)),
            _entry("a", NOON),
            label="Activity",
        )
    )
    assert _headings(html) == ["2026-02-01", "2026-01-31"]
    assert html.index("<h3>2026-02-01</h3>") < html.index(">c</span>")
    assert html.index(">c</span>") < html.index(">b</span>") < html.index("<h3>2026-01-31</h3>")
    assert html.index("<h3>2026-01-31</h3>") < html.index(">a</span>")
    assert html.count("<h3>") == 2


def test_the_heading_level_is_the_one_given() -> None:
    html = render(ui.timeline(_entry(), label="A", heading_level=5))
    assert "<h5>2026-01-31</h5>" in html
    assert 'data-heading-level="5"' in html
    with pytest.raises(MarkupError):
        ui.timeline(label="A", heading_level=1)  # pyright: ignore[reportArgumentType]

    with pytest.raises(MarkupError):
        ui.timeline(_entry(), label="A", heading_level=7)  # pyright: ignore[reportArgumentType]


def test_an_empty_timeline_is_an_empty_list() -> None:
    html = render(ui.timeline(label="A"))
    assert "<li" not in html
    assert "<ol" in html


@pytest.mark.asyncio
async def test_the_day_is_the_one_of_the_time_zone_of_the_formats_across_midnight() -> None:
    # 23:30 UTC is 00:30 of the next day in Warsaw (winter time, UTC+1)
    late = datetime(2026, 1, 31, 23, 30, tzinfo=UTC)
    html = render(ui.timeline(_entry("late", late), _entry("early", NOON), label="A"))
    assert _headings(html) == ["2026-01-31"]
    assert 'data-day="2026-01-31"' in html

    warsaw = Formats(time_zone="Europe/Warsaw", date_order="dmy", date_mark=".")
    async with ctx.scope("test", warsaw):
        html = render(ui.timeline(_entry("late", late), _entry("early", NOON), label="A"))
        assert _headings(html) == ["01.02.2026", "31.01.2026"]
        assert 'data-day="2026-02-01" data-day-label="01.02.2026"' in html
        assert 'data-day="2026-01-31" data-day-label="31.01.2026"' in html
        # the machine readable moment stays UTC
        assert 'datetime="2026-01-31T23:30:00+00:00"' in html
        assert "01.02.2026 00:30" in html


def test_a_datetime_without_a_time_zone_is_utc_and_an_offset_is_converted() -> None:
    naive = render(ui.timeline(_entry(at=datetime(2026, 1, 31, 23, 30)), label="A"))
    assert 'data-day="2026-01-31"' in naive
    assert 'datetime="2026-01-31T23:30:00+00:00"' in naive
    ahead = datetime(2026, 2, 1, 0, 30, tzinfo=timezone(timedelta(hours=2)))
    assert 'data-day="2026-01-31"' in render(ui.timeline(_entry(at=ahead), label="A"))


def test_entries_alone_write_no_day_heading() -> None:
    html = render(ui.timeline_entries(_entry("a"), _entry("b", NOON - timedelta(days=2))))
    assert html.startswith("<li data-day=")
    assert html.count("<li data-day=") == 2
    assert "data-day-heading" not in html
    assert "<ol" not in html
    assert "load-more" not in html


def test_entries_end_in_a_load_more_li_when_there_are_older_ones() -> None:
    html = render(ui.timeline_entries(_entry(), more_endpoint="/activity?after=10"))
    assert html.endswith("</button></li>")
    assert 'hx-get="/activity?after=10"' in html
    assert 'hx-target="closest li"' in html
    assert html.index("data-day=") < html.index("data-load-more")


def test_a_timeline_with_more_ends_in_a_load_more_li() -> None:
    html = render(ui.timeline(_entry(), label="A", more_endpoint="/older"))
    assert html.endswith("</button></li></ol>")
    assert 'hx-get="/older"' in html
    assert 'hx-swap="outerHTML"' in html


def test_a_live_timeline_connects_when_the_page_is_ready_and_adds_on_top() -> None:
    html = render(ui.timeline(_entry(), label="A", id="feed", live_endpoint="/events"))
    assert html.startswith("<div><ol")
    assert 'hx-sse:connect="/events"' in html
    assert f'hx-trigger="{ON_READY}"' in html
    assert 'hx-swap="afterbegin"' in html
    assert f'hx-sse:close="{STREAM_END}"' in html


def test_the_live_announcement_is_a_hidden_polite_status_and_the_list_is_no_live_region() -> None:
    html = render(ui.timeline(_entry(), label="A", live_endpoint="/events"))
    assert html.count('role="status"') == 1
    assert "data-timeline-status" in html
    assert "aria-live" not in html
    assert "aria-relevant" not in html
    assert html.index("</ol>") < html.index('role="status"')
    assert html.endswith("></div></div>")
    # no status and no wrapper without a stream
    plain = render(ui.timeline(_entry(), label="A", more_endpoint="/older"))
    assert "status" not in plain
    assert plain.startswith("<ol")


def test_the_hooks_are_the_ones_the_client_script_reads() -> None:
    script = client_source()
    assert f"[data-{TIMELINE}]" in script
    assert f"[data-{TIMELINE}-title]" in script
    assert f"[data-{TIMELINE}-status]" in script
    hooks = ("[data-day]", "[data-day-heading]", "dataset.dayHeading", "dataset.dayLabel")
    for name in (*hooks, "dataset.headingLevel"):
        assert name in script
    assert TIMELINE == "timeline"
    assert f"data-{TIMELINE}-title" in render(ui.timeline(_entry(), label="A"))


def test_a_timeline_refuses_a_blank_label_a_bad_id_and_a_blank_title() -> None:
    for label in ("", "  "):
        with pytest.raises(MarkupError):
            ui.timeline(label=label)

    with pytest.raises(MarkupError):
        ui.timeline(label="A", id="a b")

    assert 'id="feed"' in render(ui.timeline(label="A", id=Target(id="feed")))
    for title in ("", "   "):
        with pytest.raises((ValidationError, ValueError)):
            TimelineEntry(title=title, at=NOON)


def test_an_unknown_tone_or_icon_is_refused() -> None:
    with pytest.raises((ValidationError, MarkupError)):
        _entry(tone="loud")

    with pytest.raises((ValidationError, MarkupError)):
        _entry(icon="nope")


def test_hostile_text_is_escaped() -> None:
    entry = _entry(HOSTILE, description=HOSTILE, actor=HOSTILE)
    html = render(ui.timeline(entry, label=HOSTILE, more_endpoint="/o?a=1"))
    assert "<script>" not in html
    assert "&lt;script&gt;" in html
    assert "<script>" not in render(ui.timeline_entries(entry))


def test_the_styles_are_in_the_stylesheet_and_use_tokens() -> None:
    sheet = STYLES.stylesheet()
    assert "[data-day-heading]" in sheet
    assert "var(--pv-border)" in sheet
