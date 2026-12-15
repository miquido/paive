from collections.abc import Callable, Mapping, MutableSequence, Sequence
from datetime import date, datetime
from typing import Annotated, Final

from haiway import State, Verifier

from paive._events import ON_READY, STREAM_END
from paive._hooks import (
    TIMELINE,
    TIMELINE_DAY,
    TIMELINE_DAY_HEADING,
    TIMELINE_DAY_LABEL,
    TIMELINE_HEADING_LEVEL,
    TIMELINE_STATUS,
    TIMELINE_TITLE,
)
from paive._moments import local_moment
from paive._routing import Address, address_for
from paive.components._base import (
    HEADINGS,
    TEXT_STYLES,
    TONES,
    Heading,
    Target,
    Tone,
    accessible_name,
    adopts_id,
    named,
    own_id,
    picked,
)
from paive.components._icons import IconName, icon
from paive.components._layout import MUTED, VISUALLY_HIDDEN
from paive.components._navigation import load_more
from paive.formatting import day, time_of
from paive.markup import Child, Node, Style, Styles, htmx

_ICON_SIZE: Final = "1.5rem"
_DOT_SIZE: Final = "0.5rem"

# a vertical line at the centre of the markers, behind them; the list is the positioning context
# of it. The day headings are written by the server and by the client script alike, so they carry
# no class of their own - the list styles them through ``[data-day-heading]``, and a class name
# need not be known to the script
_TIMELINE: Final = htmx.style(
    position="relative",
    list_style="none",
    margin=0,
    padding=0,
    when={
        "::before": {
            "content": '""',
            "position": "absolute",
            "inset-block": 0,
            "inset-inline-start": f"calc({_ICON_SIZE} / 2 - 0.5px)",
            "width": "1px",
            "background": "var(--pv-border)",
        },
        f" > [data-{TIMELINE_DAY_HEADING}]": {
            "position": "relative",
            "padding-inline-start": "2.5rem",
            "padding-block": "0.25rem 0.5rem",
        },
        f" > [data-{TIMELINE_DAY_HEADING}] > *": {
            **TEXT_STYLES["paragraph-small"],
            "margin": 0,
            "font-weight": 600,
            "letter-spacing": "0.04em",
            "text-transform": "uppercase",
            "color": "var(--pv-muted)",
        },
        # the button which loads older entries lines up with the entries
        f" > li:not([data-{TIMELINE_DAY}]):not([data-{TIMELINE_DAY_HEADING}])": {
            "position": "relative",
            "padding-inline-start": "2.5rem",
        },
    },
)
_ENTRY: Final = htmx.style(
    position="relative",
    padding_inline_start="2.5rem",
    padding_block_end="1.25rem",
    min_height=_ICON_SIZE,
)
_MARKER: Final = htmx.style(
    position="absolute",
    z_index=1,
    inset_inline_start=0,
    inset_block_start="0.1rem",
    display="flex",
    align_items="center",
    justify_content="center",
    box_sizing="border-box",
    width=_ICON_SIZE,
    height=_ICON_SIZE,
    color="var(--pv-muted)",
    background="var(--pv-surface)",
    border="2px solid var(--pv-border-strong)",
    border_radius="50%",
)
# no icon: a small dot, centred on the line like the icon marker
_MARKER_DOT: Final = htmx.style(
    inset_inline_start=f"calc(({_ICON_SIZE} - {_DOT_SIZE}) / 2)",
    inset_block_start="0.375rem",
    width=_DOT_SIZE,
    height=_DOT_SIZE,
    # the dot is the colour of the marker: the Neutral/200 of the design, the colour of the tone
    # when it has one (the tone styles come after this one)
    color="color-mix(in srgb, var(--pv-border), var(--pv-border-strong))",
    background="currentcolor",
    border=0,
)
_MARKER_TONES: Final[Mapping[Tone, Style | None]] = {
    tone: htmx.style(color=paint.color, border_color=paint.color) if paint else None
    for tone, (_, paint) in TONES.items()
}
_BODY: Final = htmx.style(display="grid", gap="0.125rem", min_width=0, overflow_wrap="anywhere")
_HEAD: Final = htmx.style(
    display="flex",
    flex_wrap="wrap",
    align_items="baseline",
    column_gap="0.75rem",
    row_gap="0",
)
_TITLE: Final = htmx.style({**TEXT_STYLES["paragraph-medium"], "font-weight": 600})
_META: Final = htmx.style(TEXT_STYLES["paragraph-small"], color="var(--pv-muted)")
_CONTENT: Final = htmx.style(margin_block_start="0.25rem")

STYLES: Final = Styles.of(
    MUTED,
    VISUALLY_HIDDEN,
    _TIMELINE,
    _ENTRY,
    _MARKER,
    _MARKER_DOT,
    (style for style in _MARKER_TONES.values() if style is not None),
    _BODY,
    _HEAD,
    _TITLE,
    _META,
    _CONTENT,
)


class TimelineEntry(State):
    """One entry of a ``timeline``: what happened, when, and by whom.

    Parameters
    ----------
    title : str
        What happened, not empty.
    at : datetime
        When. A datetime without a time zone is UTC; the entry is shown (and grouped by day) in the
        ``time_zone`` of the ``Formats`` in the context.
    description : str | None
        A muted line under the title.
    actor : str | None
        Who did it, before the time.
    icon : IconName | None
        A mark in the marker of the entry - a dot when left out.
    tone : Tone
        Colours the marker (``success``, ``warning``, ``error``); ``info``, the default, is the
        plain look. The colour is no more than a hint - say the outcome in the title.
    content : Child
        Extra detail under the description - any node.
    """

    title: Annotated[str, Verifier(named("A timeline entry title"))]
    at: datetime
    description: str | None = None
    actor: str | None = None
    icon: IconName | None = None
    tone: Tone = "info"
    content: Child = None


def _day_of(entry: TimelineEntry) -> date:
    return local_moment(entry.at).date()


def _entry(entry: TimelineEntry, local_day: date) -> Node:
    marker: Node = htmx.span(
        icon(entry.icon) if entry.icon is not None else None,
        aria_hidden=True,
        css=[
            _MARKER,
            *([] if entry.icon is not None else [_MARKER_DOT]),
            *picked(_MARKER_TONES, entry.tone, "timeline tone"),
        ],
    )
    return htmx.li(
        marker,
        htmx.div(
            htmx.div(
                htmx.span(entry.title, data={TIMELINE_TITLE: ""}, css=_TITLE),
                htmx.span(entry.actor, css=_META) if entry.actor is not None else None,
                htmx.span(time_of(entry.at), css=_META),
                css=_HEAD,
            ),
            htmx.span(entry.description, css=MUTED) if entry.description is not None else None,
            htmx.div(entry.content, css=_CONTENT) if entry.content is not None else None,
            css=_BODY,
        ),
        data={TIMELINE_DAY: local_day.isoformat(), TIMELINE_DAY_LABEL: day(local_day)},
        css=_ENTRY,
    )


def _heading(local_day: date, heading: Callable[..., Node]) -> Node:
    return htmx.li(
        heading(day(local_day)),
        data={TIMELINE_DAY_HEADING: local_day.isoformat()},
    )


def _entries(
    entries: Sequence[TimelineEntry],
    more_endpoint: Address | None,
    heading: Callable[..., Node] | None,
) -> Sequence[Node]:
    nodes: MutableSequence[Node] = []
    previous: date | None = None
    for entry in entries:
        local_day: date = _day_of(entry)
        if heading is not None and local_day != previous:
            nodes.append(_heading(local_day, heading))

        previous = local_day
        nodes.append(_entry(entry, local_day))

    if more_endpoint is not None:
        nodes.append(load_more(endpoint=more_endpoint, container="li"))

    return nodes


def timeline_entries(*entries: TimelineEntry, more_endpoint: Address | None = None) -> Node:
    """The entries of a ``timeline`` alone - what a request for older ones answers, and what each
    message of a live stream is.

    Parameters
    ----------
    *entries : TimelineEntry
        The entries, newest first. They carry their day, no heading: the client script puts the
        day headings of the list in place when they are swapped in.
    more_endpoint : Address | None
        Where the next, older entries are, an address - a path, or a handler or ``Endpoint``
        resolved through the ``routing()`` middleware. A ``load_more`` follows the entries; leave
        it out at the end of the list and in a live message.
    """
    return htmx.fragment(*_entries(entries, more_endpoint, None))


@adopts_id
def timeline(
    *entries: TimelineEntry,
    label: str,
    id: str | Target | None = None,  # noqa: A002
    heading_level: Heading = 3,
    more_endpoint: Address | None = None,
    live_endpoint: Address | None = None,
) -> Node:
    """A list of dated entries, newest first, grouped by day, with older ones paged in and new ones
    streamed.

    It is an ``ol`` named ``label``. Each day opens with a heading of the level ``heading_level``
    (an ``li`` holding it) before the first of its entries; the days are those of the ``time_zone``
    of the ``Formats`` in the context, written by ``formatting.day``. Pass the entries newest
    first: a heading is written wherever the day changes from the entry before. The marker of an
    entry shows its ``icon`` or a dot, coloured by its ``tone``, on a line.

    With ``more_endpoint`` the list ends in a ``load_more`` which loads older entries by click and
    by scrolling; the address answers with ``timeline_entries(..., more_endpoint=...)`` (with no
    ``more_endpoint`` at the end). The client script (by ``TIMELINE``) puts the day headings right
    after any swap into the list: a day which goes on gets no second heading, and a new entry at
    the top of a day already shown moves the heading up to it.

    With ``live_endpoint`` the list connects to a server-sent event stream at that address once the
    page is ready, and puts what each message holds - ``timeline_entries(entry)`` - at the top. Do
    not use an ``aria-live`` list for it: that would read the older entries which ``more_endpoint``
    pages in too. Instead a visually hidden ``status`` beside the list gets the title of the newest
    entry as the client script sees one arrive from the stream, which assistive technology reads
    politely. A finite stream ends with ``STREAM_END`` and the list closes it. With
    ``live_endpoint`` the list is wrapped in a ``div`` holding the status.

    ``id`` is the identifier of the list (``str | Target | None``), checked by the one rule of ids.
    """
    list_label: str = accessible_name(label, what="A timeline label")
    list_id: str | None = own_id(id, what="Timeline id")
    # a level which is no heading is refused here, also for a list without entries
    heading: Callable[..., Node] = HEADINGS[heading_level]

    live_address: str | None = None if live_endpoint is None else address_for(live_endpoint, "get")
    items = htmx.ol(
        *_entries(entries, more_endpoint, heading),
        id=list_id,
        role="list",
        aria_label=list_label,
        data={TIMELINE: "", TIMELINE_HEADING_LEVEL: str(heading_level)},
        css=_TIMELINE,
        hx_sse_connect=live_address,
        hx_trigger=ON_READY if live_address is not None else None,
        hx_swap="afterbegin" if live_address is not None else None,
        hx_sse_close=STREAM_END if live_address is not None else None,
    )
    if live_address is None:
        return items

    return htmx.div(
        items,
        htmx.div(role="status", data={TIMELINE_STATUS: ""}, css=VISUALLY_HIDDEN),
    )
