from collections.abc import Callable, Mapping, Sequence
from math import isfinite
from typing import Final

from paive._context import state_of
from paive._routing import Address, address_for
from paive.branding import PULSE, SPIN
from paive.components._base import (
    HEADINGS,
    TONES,
    Heading,
    Target,
    Tone,
    accessible_name,
    adopts_id,
    is_empty,
    own_id,
    styled,
    tone_role,
)
from paive.components._layout import MUTED, VISUALLY_HIDDEN
from paive.formatting import decimal, percent
from paive.markup import Child, MarkupError, Node, Style, Styles, htmx
from paive.texts import Texts

_MESSAGE: Final = htmx.style(
    padding="0.5rem 0.75rem",
    margin="0 0 0.75rem",
    font_size="0.9rem",
    border="1px solid var(--pv-border)",
    border_radius="var(--pv-radius)",
)
_MESSAGE_TONES: Final[Mapping[Tone, Style | None]] = {
    tone: htmx.style(color=paint.color, border_color=paint.color) if paint else None
    for tone, (_, paint) in TONES.items()
}
_BADGE: Final = htmx.style(
    display="inline-block",
    padding="0.1rem 0.5rem",
    font_size="0.75rem",
    font_weight=500,
    color="var(--pv-muted)",
    background="var(--pv-surface-2)",
    border_radius="999px",
)
_BADGE_TONES: Final[Mapping[Tone, Style | None]] = {
    tone: htmx.style(color=paint.color, background=paint.soft) if paint else None
    for tone, (_, paint) in TONES.items()
}

# the most lines a skeleton draws - a placeholder, not a page
_MAX_SKELETON_LINES: Final = 50
# a bar with its label and its value above it
_GAUGE: Final = htmx.style(display="grid", gap="0.25rem", font_size="0.9rem")
_GAUGE_HEAD: Final = htmx.style(
    display="flex",
    justify_content="space-between",
    gap="0.75rem",
    when={
        " > span:last-child": {"color": "var(--pv-muted)", "font-variant-numeric": "tabular-nums"}
    },
)
_GAUGE_BAR: Final = htmx.style(width="100%", height="0.6rem", accent_color="var(--pv-accent-fg)")
# the ring is drawn by its borders, the one coloured part turns; with less motion it stands still
# the space below is that of a message and of a paragraph - what follows does not touch it
# a row of its own (``flex``, not ``inline-flex``), so two spinners do not run together on a line
_SPINNER: Final = htmx.style(
    display="flex",
    align_items="center",
    gap="0.5rem",
    margin="0 0 0.75rem",
    color="var(--pv-muted)",
    font_size="0.9rem",
)
_SPINNER_RING: Final = htmx.style(
    flex="none",
    width="1rem",
    height="1rem",
    border="2px solid var(--pv-border-strong)",
    border_top_color="var(--pv-accent-fg)",
    border_radius="50%",
    animation=f"{SPIN} 0.8s linear infinite",
    media={
        "(prefers-reduced-motion: reduce)": {"animation": "none"},
        "(forced-colors: active)": {"border-color": "GrayText", "border-top-color": "Highlight"},
    },
)
_EMPTY: Final = htmx.style(
    display="grid",
    justify_items="center",
    gap="0.5rem",
    padding="2rem 1rem",
    text_align="center",
    color="var(--pv-muted)",
    when={
        " > :is(h2, h3, h4, h5, h6)": {
            "margin": 0,
            "font-size": "1.05rem",
            "color": "var(--pv-text)",
        },
        " > div": {"max-width": "36rem"},
    },
)
_SKELETON: Final = htmx.style(display="grid", gap="0.5rem", margin="0 0 0.75rem")
# the blocks give way to a border where forced colors drop their background. The bars are
# --pv-border-strong: decorative, but they have to be seen. Against --pv-bg and --pv-surface it is
# 3.30 and 3.54 in light (#808996 on #f6f7f9, #ffffff) and 3.83 and 3.5 in dark (#6b7480 on #13161a,
# #1b1f24) at full opacity - the pulse peak, and what stands still under reduced motion; the
# --pv-surface-2 it replaces was 1.05 and 1.12 in light, 1.22 and 1.12 in dark, and --pv-border
# would be no better than 1.27 to 1.6
_SKELETON_LINE: Final = htmx.style(
    height="0.9rem",
    background="var(--pv-border-strong)",
    border_radius="var(--pv-radius)",
    animation=f"{PULSE} 1.4s ease-in-out infinite",
    when={":last-child": {"width": "60%"}},
    media={
        "(prefers-reduced-motion: reduce)": {"animation": "none"},
        "(forced-colors: active)": {"border": "1px solid GrayText"},
    },
)

# every style above, for the application to declare them
STYLES: Final = Styles.of(
    _MESSAGE,
    (style for style in _MESSAGE_TONES.values() if style is not None),
    _BADGE,
    (style for style in _BADGE_TONES.values() if style is not None),
    _GAUGE,
    _GAUGE_HEAD,
    _GAUGE_BAR,
    _SPINNER,
    _SPINNER_RING,
    _EMPTY,
    _SKELETON,
    _SKELETON_LINE,
)


@adopts_id
def message(
    text: Child,
    *,
    tone: Tone = "info",
    id: str | Target | None = None,  # noqa: A002
) -> Node:
    """A notice, announced by assistive technology: errors and warnings as alerts. The ``id`` is
    the identifier of the notice (``str | Target | None``)."""
    return htmx.p(
        text,
        id=own_id(id, what="Message id"),
        css=styled(_MESSAGE, _MESSAGE_TONES, tone, "tone"),
        role=tone_role(tone),
    )


def badge(text: Child, *, tone: Tone = "info") -> Node:
    """A short status label: ``text`` in a small rounded chip, coloured by ``tone``.

    Parameters
    ----------
    text : Child
        What the label says. The colour is no more than a hint - say it in words too.
    tone : Tone
        ``info`` (the plain look), ``success``, ``warning`` or ``error``. It carries no role: a
        badge is part of the content around it, not a notice - use ``message`` for one.
    """
    return htmx.span(text, css=styled(_BADGE, _BADGE_TONES, tone, "tone"))


def loading(label: str | None = None) -> Node:
    """The placeholder of a fragment which loads when it appears: a muted ``status`` line.

    Parameters
    ----------
    label : str | None
        What it says, in the language of the page - the text of ``Texts`` when not given. It is a
        ``role="status"``, read by assistive technology as it appears - a fragment swapped in with
        it may not be announced, as for ``spinner``.
    """
    texts: Texts = state_of(Texts)
    label = accessible_name(texts.loading_label if label is None else label, what="A loading label")
    return htmx.p(label, role="status", css=MUTED)


@adopts_id
def lazy(
    *placeholder: Child,
    endpoint: Address,
    id: str | Target | None = None,  # noqa: A002
) -> Node:
    """Content which is fetched once, as soon as it is in the page, for what is slow to make.

    The element asks ``endpoint`` (``GET``) right after it appears - with the page, or with the
    answer which brought it - and shows the ``placeholder`` until the answer comes, a ``loading``
    notice (the text of ``Texts``) when none is given or what is given renders nothing; it is
    marked busy meanwhile. It fetches on ``load``, so on a guarded page it asks before the page is
    released, as a ``LazyTab`` does.

    The answer replaces the element, placeholder and all: answer with the content alone
    (``fragment_response``). An answer of ``update`` places its changes by their own ids instead
    (and replaces this element when one of them has its ``id``); a plain answer takes the place of
    the element, ``id`` and all. Do not answer with this element again: it would ask again, without
    end.

    Parameters
    ----------
    *placeholder : Child
        What shows until the answer comes.
    endpoint : Address
        An endpoint (``GET``) which answers with the content: an address - a path, or a handler or
        ``Endpoint`` resolved through the ``routing()`` middleware.
    id : str | Target | None
        The identifier of the element, which an answer of ``update`` can name - gone once a plain
        answer has taken its place.
    """
    return htmx.div(
        *([loading()] if is_empty(placeholder) else placeholder),
        id=own_id(id, what="Lazy id"),
        hx_get=address_for(endpoint, "get"),
        hx_trigger="load",
        hx_swap="outerHTML",
    )


def _number(value: float, /, *, what: str) -> float:
    # NaN and the infinities compare false with everything and are no HTML numbers
    if not isfinite(value):
        raise MarkupError(f"{what} has to be a finite number, got {value!r}")

    return value


def progress(
    label: str,
    *,
    value: float | None = None,
    max: float = 1.0,  # noqa: A002
    show_value: bool = True,
) -> Node:
    """A bar of how far something has got - indeterminate when there is no ``value``.

    The native ``progress`` element, named by ``label`` (``aria-label``: it has no id to be
    labelled by). ``value`` runs from 0 to ``max``, which is above 0; a value outside of it is
    refused. With ``show_value`` the percentage (``percent``) is written beside the label - hidden
    from assistive technology, which is given the same text as the value text of the element. An
    indeterminate bar has no value to show.
    """
    label = accessible_name(label, what="A progress label")
    maximum: float = _number(max, what="The maximum of a progress")
    if maximum <= 0:
        raise MarkupError(f"The maximum of a progress has to be above 0, got {max!r}")

    if value is not None:
        current: float = _number(value, what="The value of a progress")
        if not 0 <= current <= maximum:
            raise MarkupError(f"The value of a progress is between 0 and {max!r}, got {value!r}")

    # what is shown is what is read: the visible text is hidden from assistive technology, so the
    # bar carries it as its value text
    shown: str | None = percent(value / maximum) if show_value and value is not None else None
    return htmx.div(
        htmx.div(
            htmx.span(label, aria_hidden=True),
            htmx.span(shown, aria_hidden=True) if shown is not None else None,
            css=_GAUGE_HEAD,
        ),
        htmx.progress(
            value=value,
            max=maximum,
            aria_label=label,
            aria_valuetext=shown,
            css=_GAUGE_BAR,
        ),
        css=_GAUGE,
    )


def _default_format(lowest: float, highest: float, /) -> Callable[[float], str]:
    # a fraction is read as a percentage, any other range as the number it is
    if lowest == 0 and highest == 1:
        return percent

    return lambda value: decimal(value, places=3)


def meter(
    label: str,
    *,
    value: float,
    min: float = 0,  # noqa: A002
    max: float = 1,  # noqa: A002
    low: float | None = None,
    high: float | None = None,
    optimum: float | None = None,
    format: Callable[[float], str] | None = None,  # noqa: A002
) -> Node:
    """A gauge of a measure within a known range - disk used, a score - not of progress.

    The native ``meter`` element, named by ``label`` (``aria-label``) with its value written
    beside it, hidden from assistive technology which is given the same text as the value text of
    the element. ``low``, ``high``
    and ``optimum`` are as in HTML - the browser colours the bar by where the value falls. A range
    which is empty or reversed, a value or a threshold outside of it, or ``low`` above ``high`` is
    refused.

    The value written beside the label is ``format(value)``. Without a ``format`` it is a
    percentage (``31%``) for the range 0 to 1, whatever the value was computed as, and the number
    otherwise (``decimal``: spaces between thousands, up to 3 decimals) - never the raw float.
    """
    label = accessible_name(label, what="A meter label")
    lowest: float = _number(min, what="The minimum of a meter")
    highest: float = _number(max, what="The maximum of a meter")
    if lowest >= highest:
        raise MarkupError(f"A meter needs a minimum below its maximum, got {min!r} and {max!r}")

    named: Sequence[tuple[str, float | None]] = (
        ("value", value),
        ("low", low),
        ("high", high),
        ("optimum", optimum),
    )
    for name, given in named:
        if (
            given is not None
            and not lowest <= _number(given, what=f"The {name} of a meter") <= highest
        ):
            raise MarkupError(
                f"The {name} of a meter is between {min!r} and {max!r}, got {given!r}"
            )

    if low is not None and high is not None and low > high:
        raise MarkupError(f"The low of a meter is not above its high, got {low!r} and {high!r}")

    write: Callable[[float], str] = (
        format if format is not None else _default_format(lowest, highest)
    )
    # what is shown is what is read: the visible text is hidden from assistive technology
    shown: str = write(value)
    return htmx.div(
        htmx.div(
            htmx.span(label, aria_hidden=True),
            htmx.span(shown, aria_hidden=True),
            css=_GAUGE_HEAD,
        ),
        htmx.meter(
            value=value,
            min=lowest,
            max=highest,
            low=low,
            high=high,
            optimum=optimum,
            aria_label=label,
            aria_valuetext=shown,
            css=_GAUGE_BAR,
        ),
        css=_GAUGE,
    )


def spinner(label: str | None = None) -> Node:
    """A turning ring with its ``label`` beside it, a status for assistive technology.

    The ring is decoration, the label is the content. With ``prefers-reduced-motion`` it stands
    still. Like ``loading``, it is read as a status when it is on the page before its text is
    known to the reader - a fragment swapped in with it may not be announced.
    """
    texts: Texts = state_of(Texts)
    label = accessible_name(texts.spinner_label if label is None else label, what="A spinner label")
    return htmx.span(
        htmx.span(aria_hidden=True, css=_SPINNER_RING),
        htmx.span(label),
        role="status",
        css=_SPINNER,
    )


@adopts_id
def empty_state(
    *children: Child,
    title: str,
    heading_level: Heading = 3,
    actions: Child = None,
    id: str | Target | None = None,  # noqa: A002
) -> Node:
    """What a list or a panel shows when it has nothing - what is missing, and what to do about it.

    The ``title`` is a heading of the level ``heading_level``, for the outline of the page to have
    no gap; the ``children`` explain, and the ``actions`` (buttons or links) are what to do.
    The ``id`` is the identifier of the element
    (``str | Target | None``).
    """
    return htmx.div(
        HEADINGS[heading_level](accessible_name(title, what="An empty state title")),
        htmx.div(*children) if children else None,
        htmx.div(actions) if actions is not None else None,
        id=own_id(id, what="Empty state id"),
        css=_EMPTY,
    )


def skeleton(lines: int = 3, label: str | None = None) -> Node:
    """Grey blocks standing for text which is on its way - a status, so it is not silent.

    The blocks are hidden from assistive technology and ``label`` is read in their place, visually
    hidden. The last block is shorter. With ``prefers-reduced-motion`` they do not pulse.
    """
    texts: Texts = state_of(Texts)
    label = accessible_name(
        texts.skeleton_label if label is None else label, what="A skeleton label"
    )
    if not 1 <= lines <= _MAX_SKELETON_LINES:
        raise MarkupError(f"A skeleton has 1 to {_MAX_SKELETON_LINES} lines, got {lines!r}")

    return htmx.div(
        htmx.span(label, css=VISUALLY_HIDDEN),
        [htmx.div(aria_hidden=True, css=_SKELETON_LINE) for _ in range(lines)],
        role="status",
        css=_SKELETON,
    )
