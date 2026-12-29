from collections.abc import Callable, Mapping, Sequence
from math import isfinite
from typing import Final, Literal

from paive._context import state_of
from paive._hooks import LOADER
from paive._routing import Address, address_for
from paive.branding import PULSE, SPIN
from paive.components import _icons
from paive.components._base import (
    ACCENT_TINT,
    HEADINGS,
    MARK_RADIUS,
    SPINNER,
    TEXT_STYLES,
    TONE_ICONS,
    TONE_TEXT,
    TONE_TINTS,
    BadgeTone,
    Heading,
    Target,
    Tone,
    accessible_name,
    adopts_id,
    is_empty,
    own_id,
    picked,
    styled,
    tone_role,
)
from paive.components._icons import IconName
from paive.components._layout import MUTED, VISUALLY_HIDDEN
from paive.formatting import decimal, percent
from paive.markup import Child, MarkupError, Node, Style, Styles, htmx
from paive.texts import Texts

# the tinted looks: a tone's tint under a text of the tone drawn darker (``TonePaint.text``), info
# on the fill under the muted text - 4.5:1 or more in both schemes, the tests prove it
_MESSAGE: Final = htmx.style(
    TEXT_STYLES["paragraph-medium"],
    display="flex",
    align_items="flex-start",
    gap="0.5rem",
    padding="0.75rem 1rem",
    margin="0 0 0.75rem",
    color="var(--pv-muted)",
    background="var(--pv-fill)",
    border_radius="var(--pv-radius-md)",
)
_MESSAGE_ICON: Final = htmx.style(flex="none", margin_block="0.125rem")
_BADGE: Final = htmx.style(
    TEXT_STYLES["paragraph-small"],
    display="inline-flex",
    align_items="center",
    height="1.25rem",
    padding="0 0.5rem",
    color="var(--pv-muted)",
    background="var(--pv-fill)",
    border_radius="var(--pv-radius-full)",
    white_space="nowrap",
)
# the accent is a tint of its own, not a tone: it says nothing about success or failure
_BADGE_TONES: Final[Mapping[BadgeTone, Style | None]] = {**TONE_TINTS, "accent": ACCENT_TINT}

# the most lines a skeleton draws - a placeholder, not a page
_MAX_SKELETON_LINES: Final = 50
# a bar with its label and its value 6px above it
_GAUGE: Final = htmx.style(display="grid", gap="0.375rem")
_GAUGE_HEAD: Final = htmx.style(
    TEXT_STYLES["paragraph-small"],
    display="flex",
    justify_content="space-between",
    gap="0.75rem",
    color="var(--pv-muted)",
    when={
        " > span:first-child": {"font-weight": 500},
        " > span:last-child": {"color": "var(--pv-text)", "font-variant-numeric": "tabular-nums"},
    },
)
# the icon of a value in a bad region, 14px as the one of a waterfall, before the value
_GAUGE_ICON: Final = htmx.style(
    margin_inline_end="0.25rem",
    when={" > svg": {"width": "0.875rem", "height": "0.875rem"}},
)
# the track of 4px is drawn by the pseudo-elements of the bar, which a browser draws on its own
# until ``appearance`` is taken away: a bar with a value only - one without has no value to draw
# and keeps the look of the browser, its running stripe, in the colour of the accent. The track is
# the background of the element and the fill its colour, so forced colours, where the browser drops
# both, have them in colours of the system, with an outline of how far the track goes
_PROGRESS_BAR: Final = htmx.style(
    appearance="none",
    width="100%",
    height="0.25rem",
    overflow="hidden",
    color="var(--pv-accent-fg)",
    background="var(--pv-border)",
    border=0,
    border_radius=MARK_RADIUS,
    when={
        "::-webkit-progress-bar": {"background": "transparent"},
        "::-webkit-progress-value": {"background": "currentColor", "border-radius": MARK_RADIUS},
        "::-moz-progress-bar": {"background": "currentColor", "border-radius": MARK_RADIUS},
    },
    media={
        "(forced-colors: active)": {
            "forced-color-adjust": "none",
            "color": "Highlight",
            "background": "Canvas",
            "outline": "1px solid CanvasText",
        }
    },
)
_PROGRESS_INDETERMINATE: Final = htmx.style(
    width="100%", height="0.25rem", accent_color="var(--pv-accent-fg)"
)
# the track of the progress bar, filled in the colour of where the value falls (``low``, ``high``,
# ``optimum``). WebKit draws these parts only without ``appearance``; Firefox, whose fill takes a
# tone only through pseudo-classes, keeps its own fill on this track
_METER_BAR: Final = htmx.style(
    appearance="none",
    width="100%",
    height="0.25rem",
    overflow="hidden",
    background="var(--pv-border)",
    border=0,
    border_radius=MARK_RADIUS,
    when={
        "::-webkit-meter-bar": {
            "background": "var(--pv-border)",
            "border": 0,
            "border-radius": MARK_RADIUS,
        },
        "::-webkit-meter-optimum-value": {
            "background": "var(--pv-ok)",
            "border-radius": MARK_RADIUS,
        },
        "::-webkit-meter-suboptimum-value": {
            "background": "var(--pv-warn)",
            "border-radius": MARK_RADIUS,
        },
        "::-webkit-meter-even-less-good-value": {
            "background": "var(--pv-bad)",
            "border-radius": MARK_RADIUS,
        },
    },
    # as of a progress bar; forced colours leave the fill, a part of the browser, its colour
    media={"(forced-colors: active)": {"outline": "1px solid CanvasText"}},
)
# the ring is drawn by its borders, the one coloured part turns, with less motion too: a ring which
# stood still would look stuck
# the space below is that of a message and of a paragraph - what follows does not touch it
# a row of its own (``flex``, not ``inline-flex``), so two spinners do not run together on a line
_SPINNER: Final = htmx.style(
    TEXT_STYLES["paragraph-medium"],
    display="flex",
    align_items="center",
    gap="0.5rem",
    margin="0 0 0.75rem",
    color="var(--pv-muted)",
)
_SPINNER_RING: Final = htmx.style(
    flex="none",
    width="1rem",
    height="1rem",
    border="2px solid var(--pv-border)",
    border_top_color="var(--pv-accent-fg)",
    border_radius="50%",
    animation=f"{SPIN} {SPINNER}",
    media={
        "(forced-colors: active)": {"border-color": "GrayText", "border-top-color": "Highlight"},
    },
)
# a dashed frame of Neutral/200, between the divider and the edge of a control
_EMPTY: Final = htmx.style(
    TEXT_STYLES["paragraph-medium"],
    display="grid",
    justify_items="center",
    gap="0.5rem",
    padding="2.5rem 1.5rem",
    text_align="center",
    color="var(--pv-muted)",
    border="1px dashed color-mix(in srgb, var(--pv-border), var(--pv-border-strong))",
    border_radius="var(--pv-radius-lg)",
    when={
        " > :is(h2, h3, h4, h5, h6)": {
            **TEXT_STYLES["heading-small"],
            "margin": 0,
            "color": "var(--pv-text)",
        },
        " > div": {"max-width": "22.5rem"},
    },
)
_EMPTY_ICON: Final = htmx.style(
    display="flex",
    align_items="center",
    justify_content="center",
    width="2.5rem",
    height="2.5rem",
    color="var(--pv-icon)",
    background="var(--pv-fill)",
    border_radius="var(--pv-radius-md)",
)
_SKELETON: Final = htmx.style(display="grid", gap="0.625rem", margin="0 0 0.75rem")
# the blocks give way to a border where forced colors drop their background. The blocks are the
# faint --pv-fill of the design, about 1.2:1: a placeholder is decorative and hidden from assistive
# technology, and its status carries the meaning
_SKELETON_LINE: Final = htmx.style(
    height="0.75rem",
    background="var(--pv-fill)",
    border_radius="var(--pv-radius-sm)",
    animation=f"{PULSE} 1.4s ease-in-out infinite",
    when={":first-child": {"height": "1rem"}, ":last-child": {"width": "60%"}},
    media={
        "(prefers-reduced-motion: reduce)": {"animation": "none"},
        "(forced-colors: active)": {"border": "1px solid GrayText"},
    },
)

# every style above, for the application to declare them
STYLES: Final = Styles.of(
    _MESSAGE,
    _MESSAGE_ICON,
    _BADGE,
    _GAUGE,
    _GAUGE_HEAD,
    _GAUGE_ICON,
    _PROGRESS_BAR,
    _PROGRESS_INDETERMINATE,
    _METER_BAR,
    _SPINNER,
    _SPINNER_RING,
    _EMPTY,
    _EMPTY_ICON,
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
    role = tone_role(tone)
    # the icon of a tone beside the text, so the tone is not told by colour alone: the names of the
    # tones are names of icons
    return htmx.p(
        htmx.span(_icons.icon(tone, size="small"), css=_MESSAGE_ICON),
        htmx.span(text),
        id=own_id(id, what="Message id"),
        css=styled(_MESSAGE, TONE_TINTS, tone, "tone"),
        role=role,
    )


def badge(text: Child, *, tone: BadgeTone = "info") -> Node:
    """A short status label: ``text`` in a small rounded chip, coloured by ``tone``.

    Parameters
    ----------
    text : Child
        What the label says. The colour is no more than a hint - say it in words too.
    tone : BadgeTone
        ``info`` (the plain look), ``success``, ``warning``, ``error`` or ``accent`` (the accent of
        the page, for what is active - not a verdict). It carries no role: a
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
            css=_PROGRESS_BAR if value is not None else _PROGRESS_INDETERMINATE,
        ),
        css=_GAUGE,
    )


def _default_format(lowest: float, highest: float, /) -> Callable[[float], str]:
    # a fraction is read as a percentage, any other range as the number it is
    if lowest == 0 and highest == 1:
        return percent

    return lambda value: decimal(value, places=3)


def _meter_tone(
    value: float, low: float, high: float, optimum: float, /
) -> Literal["success", "warning", "error"]:
    # the colour the browser gives the bar: the region of the range the optimum is in is the good
    # one, the one beside it a warning, and the far one an error (the gauge regions of HTML)
    if optimum < low:
        return "success" if value <= low else "warning" if value <= high else "error"

    if optimum > high:
        return "success" if value >= high else "warning" if value >= low else "error"

    return "success" if low <= value <= high else "warning"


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
    and ``optimum`` are as in HTML - the browser colours the bar by where the value falls. A value
    beside the good region, or beyond it, is not told by the colour alone: it has the icon of a
    warning or an error before it, and the value text ends with ``meter_warning_text`` or
    ``meter_error_text`` of ``Texts`` (``82%, warning``). A range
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
    texts: Texts = state_of(Texts)
    tone: Literal["success", "warning", "error"] = _meter_tone(
        value,
        lowest if low is None else low,
        highest if high is None else high,
        (lowest + highest) / 2 if optimum is None else optimum,
    )
    word: str | None = {
        "success": None,
        "warning": texts.meter_warning_text,
        "error": texts.meter_error_text,
    }[tone]
    mark: IconName | None = TONE_ICONS.get(tone)
    return htmx.div(
        htmx.div(
            htmx.span(label, aria_hidden=True),
            htmx.span(
                None
                if mark is None
                else htmx.span(
                    _icons.icon(mark, size="small"),
                    css=[_GAUGE_ICON, *picked(TONE_TEXT, tone, "meter tone")],
                ),
                shown,
                aria_hidden=True,
            ),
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
            aria_valuetext=shown if word is None else f"{shown}, {word}",
            css=_METER_BAR,
        ),
        css=_GAUGE,
    )


def spinner(label: str | None = None) -> Node:
    """A turning ring with its ``label`` beside it, a status for assistive technology.

    The ring is decoration, the label is the content. The ring turns under
    ``prefers-reduced-motion`` too: a loader which stood still would look stuck. Like ``loading``,
    it is read as a status when it is on the page before its text is known to the reader - a
    fragment swapped in with it may not be announced.
    """
    texts: Texts = state_of(Texts)
    label = accessible_name(texts.spinner_label if label is None else label, what="A spinner label")
    return htmx.span(
        htmx.span(aria_hidden=True, data={LOADER: ""}, css=_SPINNER_RING),
        htmx.span(label),
        role="status",
        css=_SPINNER,
    )


@adopts_id
def empty_state(
    *children: Child,
    title: str,
    heading_level: Heading = 3,
    icon: IconName | None = None,
    actions: Child = None,
    id: str | Target | None = None,  # noqa: A002
) -> Node:
    """What a list or a panel shows when it has nothing - what is missing, and what to do about it.

    The ``title`` is a heading of the level ``heading_level``, for the outline of the page to have
    no gap; the ``children`` explain, and the ``actions`` (buttons or links) are what to do.
    With an ``icon`` that drawing stands in a tile above the title - decoration, hidden from
    assistive technology; without one there is no tile. The ``id`` is the identifier of the element
    (``str | Target | None``).
    """
    return htmx.div(
        htmx.span(_icons.icon(icon, size="large"), aria_hidden=True, css=_EMPTY_ICON)
        if icon is not None
        else None,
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
