import inspect
import re
from collections.abc import (
    Callable,
    Generator,
    Iterable,
    Iterator,
    Mapping,
    MutableMapping,
    MutableSequence,
    Sequence,
)
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from typing import (
    Annotated,
    Any,
    Final,
    Literal,
    NamedTuple,
    Self,
    TypeGuard,
    assert_never,
    cast,
    overload,
)
from urllib.parse import urlsplit

from haiway import State, Verifier, Verifying

from paive._events import ON_READY, STREAM_END
from paive._hooks import BUSY, SIDE_DRAWER
from paive._routing import (
    Address,
    Endpoint,
    Handler,
    Resolved,
    checked_method,
    checked_shown,
    resolve,
)
from paive.markup import (
    Child,
    Element,
    Fragment,
    HxAttributes,
    MarkupError,
    Node,
    Poll,
    Style,
    Styles,
    Swap,
    SwapStyle,
    Trigger,
    check_identifier,
    htmx,
)
from paive.texts import is_blank

type Method = Literal["get", "post", "put", "patch", "delete"]
type Variant = Literal["primary", "secondary", "ghost", "danger", "subtle-danger"]
type Size = Literal["small", "medium", "large"]
type ButtonSize = Literal["small", "medium"]
type Tone = Literal["info", "success", "warning", "error"]
type BadgeTone = Literal["accent"] | Tone
type Heading = Literal[2, 3, 4, 5, 6]
type Anchor = Literal["start", "end"]
type TextStyle = Literal[
    "heading-large",
    "heading-medium",
    "heading-small",
    "paragraph-medium",
    "label-medium",
    "paragraph-small",
    "code-small",
    "code-medium",
]

# the type scale of the design: the size, the line height and the weight of each text style. Sizes
# are in rem (16px at the default root); a line height is a unitless ratio ``calc(line / size)``, so
# a text set larger than its style (a heading of another size) keeps its proportion instead of
# overlapping. ``base.css`` writes h1-h3 and the body by the same values (tests compare them); its
# h4-h6 are the body size at a heavier weight and are not a style here
TEXT_STYLES: Final[Mapping[TextStyle, Mapping[str, str | int]]] = {
    "heading-large": {"font-size": "1.5rem", "line-height": "calc(32 / 24)", "font-weight": 500},
    "heading-medium": {"font-size": "1.25rem", "line-height": "calc(28 / 20)", "font-weight": 500},
    "heading-small": {"font-size": "1rem", "line-height": "calc(24 / 16)", "font-weight": 500},
    "paragraph-medium": {
        "font-size": "0.875rem",
        "line-height": "calc(20 / 14)",
        "font-weight": 400,
    },
    # the weight is the one of its place: 500 on a button
    "label-medium": {"font-size": "0.875rem", "line-height": "calc(16 / 14)"},
    "paragraph-small": {"font-size": "0.75rem", "line-height": "calc(16 / 12)", "font-weight": 400},
    "code-small": {
        "font-family": "var(--pv-mono)",
        "font-size": "0.75rem",
        "line-height": "calc(16 / 12)",
    },
    "code-medium": {
        "font-family": "var(--pv-mono)",
        "font-size": "0.8125rem",
        "line-height": "calc(20 / 13)",
    },
}

# a short piece of code in running text: a span of code of ``markdown`` and ``ui.code``
INLINE_CODE: Final[Mapping[str, str | int]] = {
    **TEXT_STYLES["code-medium"],
    "padding": "0 0.25rem",
    "background": "var(--pv-surface-2)",
    "border-radius": "var(--pv-radius-sm)",
}

# the fade of everything shown over the page: opacity only - the panels are placed by the browser or
# the client script, never moved by a transform. What is shown is at opacity 1 and fades in from
# ``@starting-style``; what is closed is at 0 and the ``display`` and ``overlay`` of the closing
# element wait for the fade (``allow-discrete``), so where the browser supports it (Chromium) it
# fades out, and where it does not it closes at once. The tokens hold the durations at 0s under
# reduced motion
_DISCRETE: Final = (
    "display var(--pv-duration) allow-discrete, overlay var(--pv-duration) allow-discrete"
)
_FADE_IN: Final = f"opacity var(--pv-duration) var(--pv-ease-enter), {_DISCRETE}"
FADE_OUT: Final = f"opacity var(--pv-duration) var(--pv-ease-exit), {_DISCRETE}"
SHOWN: Final[Mapping[str, str | int]] = {"opacity": 1, "transition": _FADE_IN}
HIDDEN: Final[Mapping[str, str | int]] = {"opacity": 0}
OPEN_POPOVER: Final[Mapping[str, Mapping[str, str | int]]] = {":popover-open": SHOWN}
FROM_HIDDEN_POPOVER: Final[Mapping[str, Mapping[str, str | int]]] = {":popover-open": HIDDEN}
# the popover of a menu or a ``popover`` is placed by the browser next to its invoker (its implicit
# anchor, as the invoker names it by ``commandfor`` or ``popovertarget``), flipping to the other
# side where it would not fit. A browser which does not know ``position-area`` ignores the
# declaration, and the client script places the panel by script. It fades like everything shown over
# the page
ANCHORED_PANEL: Final = htmx.style(
    max_width="min(24rem, calc(100vw - 1rem))",
    max_height="min(24rem, calc(100dvh - 1rem))",
    overflow="auto",
    margin=0,
    color="var(--pv-text)",
    background="var(--pv-surface)",
    border="1px solid var(--pv-border)",
    border_radius="var(--pv-radius-md)",
    box_shadow="var(--pv-shadow)",
    position_try_fallbacks="flip-block, flip-inline",
    opacity=0,
    transition=FADE_OUT,
    when=OPEN_POPOVER,
    starting=FROM_HIDDEN_POPOVER,
)

# the widths the layout changes at, the one set every component and base.css use (a test compares
# base.css): under ``NARROW`` a phone, where rows stack; under ``MEDIUM`` the side column is a
# drawer (``SIDE_DRAWER`` of ``_hooks``, which the client script reads too); under ``WIDE`` a grid
# of two columns becomes one. Each upper bound ends .02px under the next lower bound, so no width
# falls between two rules
NARROW: Final = "(max-width: 639.98px)"
MEDIUM: Final = SIDE_DRAWER
WIDE: Final = "(max-width: 1099.98px)"
# the change of the colours of a state - hover, press, selection - which every control which
# changes colour transitions by: paint only, never layout, so nothing reflows; the tokens hold it
# at 0s under reduced motion
STATE_MOTION: Final = ", ".join(
    f"{prop} var(--pv-duration-fast) var(--pv-ease)"
    for prop in ("background-color", "color", "border-color", "box-shadow", "outline-color")
)
# one turn of a spinner and of the ring of a busy button
SPINNER: Final = "0.8s linear infinite"
# the corner of a small mark: the track of a bar, the box of a check, half the small radius
MARK_RADIUS: Final = "calc(var(--pv-radius-sm) / 2)"
# ``start`` extends the panel from the start edge of the invoker towards the end of the line,
# ``end`` the other way
ANCHOR_AREAS: Final[Mapping[Anchor, Style]] = {
    "start": htmx.style(position_area="block-end span-inline-end"),
    "end": htmx.style(position_area="block-end span-inline-start"),
}


def focus_ring(offset: int, /, *, color: str = "var(--pv-focus)") -> Mapping[str, str]:
    """The declarations of the focus outline: 2px of ``color``, ``offset`` pixels from the box."""
    return {"outline": f"2px solid {color}", "outline-offset": f"{offset}px"}


# the heading elements by level - the title of a card or a dialog sits at the level of its place in
# the page, so the outline of headings has no gap; the page's own title is the h1
class _Headings(dict[Heading, Callable[..., Node]]):
    # a level out of range is a mistake of the caller, named as one instead of a bare ``KeyError``
    def __missing__(self, level: Heading) -> Callable[..., Node]:
        raise MarkupError(
            f"Heading level {level!r} is not one of {', '.join(str(key) for key in self)}"
        )


HEADINGS: Final[Mapping[Heading, Callable[..., Node]]] = _Headings(
    {
        2: htmx.h2,
        3: htmx.h3,
        4: htmx.h4,
        5: htmx.h5,
        6: htmx.h6,
    }
)

# a key which is written into an id as it is: short, and only what an id may hold - the rule of the
# keys of a view and of the nodes of a graph
KEY_TEXT: Final = re.compile(r"[A-Za-z0-9_-]{1,32}")


# Neutral/200 of the design - the edge of a control at rest, between the decorative border and the
# strong one - which the palette has no token for
NEUTRAL_EDGE: Final = "color-mix(in srgb, var(--pv-border), var(--pv-border-strong) 25%)"


# the accent of a mark which is no text - a ticked box, a slider, the bar of a progress, the line
# under a tab: the accent itself in the light scheme, the readable accent in the dark one
MARK_ACCENT: Final = "light-dark(var(--pv-accent), var(--pv-accent-fg))"

# the fill of what is read or explored within a page - code, JSON, a value to copy, the details of a
# waterfall row, the canvas of a graph: the grey of the page in the light scheme, a step lighter
# than a card in the dark one
PANEL_FILL: Final = "light-dark(var(--pv-bg), var(--pv-surface-2))"
# what holds code, JSON or a value to copy on a fill of its own, such as a chat bubble, gives them
# their ground by this property
PANEL_GROUND: Final = "--pvi-panel"
PANEL_BACKGROUND: Final = f"var({PANEL_GROUND}, {PANEL_FILL})"


class TonePaint(NamedTuple):
    """The colour of a tone, the tint under a text of that colour and the text for the tint.

    A text of ``color`` is readable on the surface, the page and its own ``soft`` tint, not on the
    second surface or ``--pv-accent-soft``. A ``text`` is readable on all of them, and so is the
    text to write on a tint or in a selected row.
    """

    color: str
    soft: str
    text: str


class ToneLook(NamedTuple):
    """What a tone is: how it is announced and its paint, ``None`` for the base look."""

    role: Literal["alert", "status"]
    paint: TonePaint | None


# the paint of each tone, whose ``text`` is the one readable text on a tint: the badge, the message,
# the avatar pairs, the strings of JSON, the error summary and the subtle-danger button read it
SUCCESS_PAINT: Final = TonePaint("var(--pv-ok)", "var(--pv-ok-soft)", "var(--pv-ok-soft-text)")
WARNING_PAINT: Final = TonePaint(
    "var(--pv-warn)",
    "var(--pv-warn-soft)",
    # drawn toward the page text: darker in light, lighter in dark
    "color-mix(in srgb, var(--pv-warn) 70%, var(--pv-text))",
)
ERROR_PAINT: Final = TonePaint("var(--pv-bad)", "var(--pv-bad-soft)", "var(--pv-bad-soft-text)")
TONES: Final[Mapping[Tone, ToneLook]] = {
    "info": ToneLook("status", None),
    "success": ToneLook("status", SUCCESS_PAINT),
    "warning": ToneLook("alert", WARNING_PAINT),
    "error": ToneLook("alert", ERROR_PAINT),
}
# the looks a tone gives over the base look of several components, ``None`` for the base look. An
# equal style is declared once, where the first of them stands: declared by a module, a look would
# stand before the base look of a module which comes after it. So ``STYLES`` below alone declares
# them, and ``components`` declares it after the styles of every module
# a text of the tone on its tint: the tag, the message, the badge, two pairs of the avatar
TONE_TINTS: Final[Mapping[Tone, Style | None]] = {
    tone: htmx.style(color=paint.text, background=paint.soft) if paint else None
    for tone, (_, paint) in TONES.items()
}
# the accent as a tint, no tone: a badge, an avatar
ACCENT_TINT: Final = htmx.style(color="var(--pv-accent-fg)", background="var(--pv-accent-soft)")
# the colour of the tone: the icon of a toast, the bar of a waterfall
TONE_COLORS: Final[Mapping[Tone, Style | None]] = {
    tone: htmx.style(color=paint.color) if paint else None for tone, (_, paint) in TONES.items()
}
# the colour of the tone, bolder: the markers of a diff
TONE_MARKS: Final[Mapping[Tone, Style | None]] = {
    tone: htmx.style(color=paint.color, font_weight=600) if paint else None
    for tone, (_, paint) in TONES.items()
}
# a text or an icon of the tone in its readable colour: a text, the description of a waterfall row,
# the icon of a meter
TONE_TEXT: Final[Mapping[Tone, Style | None]] = {
    tone: htmx.style(color=paint.text) if paint else None for tone, (_, paint) in TONES.items()
}
# the icon of a tone which is told by one: the others say nothing to act on
TONE_ICONS: Final[Mapping[Tone, Literal["warning", "error"]]] = {
    "warning": "warning",
    "error": "error",
}
# the turn of the chevron of what opens in place, drawn by the borders at its end and its bottom: to
# the end while it is closed, down while it is open. ``base.css`` turns the sign in a right-to-left
# text, where the end is on the left
CHEVRON_END: Final = "rotate(calc(var(--chevron-sign, 1) * -45deg))"
CHEVRON_DOWN: Final = "rotate(calc(var(--chevron-sign, 1) * 45deg))"
STYLES: Final = Styles.of(
    ACCENT_TINT,
    (
        style
        for looks in (TONE_TINTS, TONE_COLORS, TONE_MARKS, TONE_TEXT)
        for style in looks.values()
        if style is not None
    ),
)

# what a request does to the activated control: it is dropped while another one runs, never
# disabled - a disabled control loses the focus
SYNC_DROP: Final = "this:drop"
# a newer request replaces the running one, whose answer would be stale
SYNC_REPLACE: Final = "this:replace"


def picked[Key: str](
    variants: Mapping[Key, Style | None], key: Key, what: str, /
) -> Sequence[Style]:
    # a value outside of the literal is an error of markup, like any other
    if key not in variants:
        raise MarkupError(f"Unknown {what}: {key!r}")

    style: Style | None = variants[key]
    return [] if style is None else [style]


def styled[Key: str](
    base: Style,
    variants: Mapping[Key, Style | None],
    key: Key,
    what: str,
    /,
) -> Sequence[Style]:
    """The ``base`` style and the one of ``variants`` chosen by ``key``; ``what`` is for errors."""
    return [base, *picked(variants, key, what)]


def tone_role(tone: Tone) -> Literal["alert", "status"]:
    """The ARIA role announcing ``tone``: errors and warnings are alerts, the rest status."""
    if tone not in TONES:
        raise MarkupError(f"Unknown tone: {tone!r}")

    return TONES[tone].role


# what `#id` selects as written - other characters of an identifier would need escaping
_SELECTABLE: Final = re.compile(r"[A-Za-z_][A-Za-z0-9_-]*")
_UNSELECTABLE: Final = re.compile(r"[^A-Za-z0-9_-]")
_SELECTABLE_PART: Final = re.compile(r"[A-Za-z0-9_-]+")


def selectable_id(value: str, /, *, what: str = "Id") -> str:
    """The one rule for the id of an element a request points at: letters, digits, ``-`` and ``_``.

    It is the rule of ``Target`` and of every field, so an id which a field accepts is one a
    selector can use. Anything else is a ``MarkupError``.
    """
    check_identifier(value, what=what)
    if _SELECTABLE.fullmatch(value) is None:
        raise MarkupError(
            f"{what} {value!r} has to start with a letter or '_' and hold only letters, digits, "
            "'-' and '_'"
        )

    return value


def selectable_key(value: str, /, *, what: str = "Key") -> str:
    """The rule of ``selectable_id`` for a key which is only a part of an id (``<id>-tab-<key>``).

    Letters, digits, ``-`` and ``_``, in any order - the prefix of the id gives it a valid start.
    Anything else is a ``MarkupError``.
    """
    check_identifier(value, what=what)
    if _SELECTABLE_PART.fullmatch(value) is None:
        raise MarkupError(f"{what} {value!r} has to hold only letters, digits, '-' and '_'")

    return value


def selectable_part(text: str, /) -> str:
    """``text`` with every character outside letters, digits, ``-`` and ``_`` written as ``-``."""
    return _UNSELECTABLE.sub("-", text)


def _verified_identifier(value: str) -> str:
    try:
        return selectable_id(value, what="Target id")

    except MarkupError as exc:
        raise ValueError(f"Invalid target id: {exc}") from exc


class Target(State):
    """An element which receives a response - its id and the selector pointing at it in one value.

    Define it once and give it to the element as ``id`` and to the request as ``target``, so
    renaming it cannot leave one side behind.

    Parameters
    ----------
    id : str
        Identifier of the element - no whitespace or markup characters.
    """

    id: Annotated[str, Verifier(_verified_identifier)]

    @property
    def selector(self) -> str:
        """The selector which points at the element: ``#`` and its ``id``.

        What ``target`` of an ``Action`` and ``hx-target`` are written as, so a request and the
        element which receives its answer always name the same id.
        """
        return f"#{self.id}"


def element_id(value: str | Target, /, *, what: str = "Id") -> str:
    """The id of the element a component writes, as the one rule ``selectable_id`` allows it.

    A component which wires itself by its own id takes it as a text or as the ``Target`` the
    requests point at; both come out as the same text, so the rule holds for either.
    """
    return selectable_id(value.id if isinstance(value, Target) else value, what=what)


def own_id(value: str | Target | None, /, *, what: str) -> str | None:
    """``element_id`` of an id which may be left out: checked only when given."""
    return None if value is None else element_id(value, what=what)


def accessible_name(value: str, /, *, what: str, hint: str | None = None) -> str:
    """The text a component writes as the accessible name of an element, refused when blank.

    An empty ``aria-label``, an empty ``<label>`` or a heading without text leaves the element
    unnamed for assistive technology, so every name is a ``MarkupError`` when it is empty or only
    whitespace. ``hint`` is added to the message where there is a way out, such as leaving an
    optional name out.
    """
    if is_blank(value):
        suffix: str = "" if hint is None else f" - {hint}"
        raise MarkupError(f"{what} needs a name, not an empty text{suffix}")

    return value


def optional_name(value: str | None, /, *, what: str, hint: str | None = None) -> str | None:
    """``accessible_name`` of a name which may be left out: checked only when given."""
    return None if value is None else accessible_name(value, what=what, hint=hint)


def named(what: str, /) -> Verifying[str]:
    """The verifier of a ``State`` field which is an accessible name: not empty or only whitespace.

    The blank item cannot be built, so no component which writes it has to check it again. Raises
    ``ValueError`` (a ``ValidationError`` of the ``State``), with ``what`` in the message.
    """

    def verify(value: str) -> str:
        if is_blank(value):
            raise ValueError(f"{what} needs a name, not an empty text")

        return value

    return verify


def named_or_none(what: str, /) -> Verifying[str | None]:
    """``named`` of a name which may be left out: checked only when given."""
    check: Verifying[str] = named(what)

    def verify(value: str | None) -> str | None:
        return None if value is None else check(value)

    return verify


def named_child(what: str, /) -> Verifying[Child]:
    """``named`` of a ``Child`` field: a plain text is checked, a ``Node`` is not looked into."""
    check: Verifying[str] = named(what)

    def verify(value: Child) -> Child:
        return check(value) if isinstance(value, str) else value

    return verify


def plain_name(value: Child, /, *, what: str) -> Child:
    """A name given as a ``Child``: a plain text is checked as ``accessible_name`` does it.

    A ``Node`` is not looked into - only a text which is blank is refused.
    """
    return accessible_name(value, what=what) if isinstance(value, str) else value


_OOB: Final = "hx-swap-oob"


def places_itself(node: object, /) -> TypeGuard[Element]:
    """Whether ``node`` is an element placed out of band (``hx-swap-oob``, as a toast is), which an
    answer passes on as it is: it has to stay at the top level (internal)."""
    return isinstance(node, Element) and _OOB in node.parts()[1]


def partial(
    selector: str,
    nodes: Sequence[Node],
    swap: Literal["outerHTML", "outerMorph", "beforeend", "afterbegin", "delete"],
    where: str,
    /,
    *,
    fade: str | None,
) -> Node:
    """The partial which places ``nodes`` at the element of ``selector`` (none for ``delete``);
    ``where`` names them in the error, ``fade`` is the time the page script fades the change for,
    none when ``None`` (internal, for ``update`` and ``chat_stream``).

    htmx swaps an element placed out of band inside a partial where it stands, so a toast in it
    would never reach the toast region: that is a ``MarkupError``.
    """
    if _holds_oob(nodes):
        raise MarkupError(
            f"An element placed out of band (a toast) is in {where}: "
            "pass it to update as a change of its own, or to chat_stream as an item of its own"
        )

    return htmx.place(selector, *nodes, swap=swap if fade is None else htmx.swap(swap, fade=fade))


def _holds_oob(nodes: Iterable[Node], /) -> bool:
    pending: MutableSequence[Node] = [*nodes]
    while pending:
        node = pending.pop()
        if isinstance(node, Element):
            if _OOB in node.parts()[1]:
                return True

            pending.extend(node.parts()[2])

        elif isinstance(node, Fragment):
            pending.extend(node.children)

    return False


def is_empty(content: Child, /) -> bool:
    """Whether ``content`` renders nothing a reader would see: ``None``, a blank text, a fragment
    or a sequence of such."""
    match content:
        case None:
            return True

        case str():
            return is_blank(content)

        case Fragment():
            return all(is_empty(child) for child in content.children)

        case Sequence():
            return all(is_empty(child) for child in content)

        case _:
            return False


def refuse_unused(name: str, given: object, used: bool, /, *, needs: str) -> None:
    """Refuse a text ``name`` given without the setting ``needs`` which makes it shown.

    A text override of a part which is not written would be silently ignored, hiding a mistake of
    the caller, so it is a ``MarkupError``. ``given`` is the value as passed (``None`` when not
    given), ``used`` whether the part it belongs to is written.
    """
    if given is not None and not used:
        raise MarkupError(f"{name} is given, but it is shown only with {needs}")


@overload
def target_selector(target: str | Target, /) -> str: ...


@overload
def target_selector(target: None, /) -> None: ...


@overload
def target_selector(target: str | Target | None, /) -> str | None: ...


def target_selector(target: str | Target | None, /) -> str | None:
    return target.selector if isinstance(target, Target) else target


def _method_named(name: str, /) -> Method:
    # the methods a route takes which a request of htmx can be sent with
    match name:
        case "get" | "post" | "put" | "patch" | "delete":
            return name

        case _:
            raise MarkupError(f"The method {name!r} of the route cannot be sent by htmx")


class Requested(State):
    # the address and the method an ``Action`` sends its request with, once found (internal)
    address: str
    method: Method


class Action(State):
    """What an element asks the server for.

    One value for every element which sends a request, so the options which only a request
    needs exist only together with its endpoint. It is what a ``button``, a ``segmented`` control
    or a sortable ``Column`` carries, and what ``Action.attributes`` turns into the ``hx_*``
    attributes of the element.

    Where the answer goes is the business of the handler: answer with ``update(...)``, which
    places each view by its id, and give the action neither ``target`` nor ``swap``. ``target``
    and ``swap`` are the lower level, for an answer which is one fragment placed in one element.

    Parameters
    ----------
    endpoint : Address
        Where the request goes: an address as text, relative to the page so it works under any
        mount point, or the route handler itself (``Action(endpoint=greet)``), or an ``Endpoint``
        for a route with path parameters. A handler is resolved to the address of its route when
        the attributes are written, from the current request, which needs the ``routing()``
        middleware.
    method : Method | None
        The HTTP method of the request. Always given for an address as text, as nothing is a
        sensible default for a request which may change data. For a handler or an ``Endpoint`` it
        is the one method of its route (``HEAD`` apart) when not given - a route with more
        methods, or a class based endpoint, asks for it; a method the route does not take is
        refused.
    target : str | Target | None
        Selector (or ``Target``) of the element which receives the response, the element itself
        when not given.
    swap : SwapStyle | Swap | None
        How the response is placed, ``innerHTML`` when not given.
    confirm : str | None
        Ask the user to confirm first, with this text.
    include : str | None
        Selector of more elements whose values are sent.
    disable : str | None
        What is disabled while the request runs - a selector, ``this``, or ``None`` for nothing.
        Left out, nothing is disabled. A disabled control loses the focus, so ask for it only where
        that does not matter.
    push_url : bool | str | None
        Put the request address (or the given one) in the browser history. An address of this
        site, relative or root-relative: an absolute URL is refused, and so is ``True`` for a
        declared ``endpoint`` which is no screen, as a reload would not show the page - give the
        address of the screen, ``address(...)``.
    trigger : str | Trigger | Poll | None
        What sends the request, the natural event of the element when not given.
    busy : Target | None
        The element which is marked busy (``aria-busy``) while the request runs, in place of the
        target of the request - for an answer which places its parts by itself (``update``) and
        has no target. Without it, the target is marked, or the element sending the request
        where there is none. It may be given together with a ``target``: the region which is busy
        need not be the one a component places its answer in.

    Notes
    -----
    The attributes do not coordinate requests: ``button`` and ``form`` add ``hx-sync`` so a repeated
    request is dropped while one runs, ``nav_tabs``, ``filters``, ``search``, ``segmented`` and
    ``switch`` so the newest replaces the running one.
    """

    endpoint: Address
    method: Method | None = None
    target: str | Target | None = None
    swap: SwapStyle | Swap | None = None
    confirm: str | None = None
    include: str | None = None
    disable: str | None = None
    push_url: bool | str | None = None
    trigger: str | Trigger | Poll | None = None
    busy: Target | None = None

    @overload
    def __init__(
        self,
        *,
        endpoint: str,
        method: Method,
        target: str | Target | None = None,
        swap: SwapStyle | Swap | None = None,
        confirm: str | None = None,
        include: str | None = None,
        disable: str | None = None,
        push_url: bool | str | None = None,
        trigger: str | Trigger | Poll | None = None,
        busy: Target | None = None,
    ) -> None: ...

    @overload
    def __init__(
        self,
        *,
        endpoint: Handler | Endpoint,
        method: Method | None = None,
        target: str | Target | None = None,
        swap: SwapStyle | Swap | None = None,
        confirm: str | None = None,
        include: str | None = None,
        disable: str | None = None,
        push_url: bool | str | None = None,
        trigger: str | Trigger | Poll | None = None,
        busy: Target | None = None,
    ) -> None: ...

    def __init__(
        self,
        *,
        endpoint: Address,
        method: Method | None = None,
        target: str | Target | None = None,
        swap: SwapStyle | Swap | None = None,
        confirm: str | None = None,
        include: str | None = None,
        disable: str | None = None,
        push_url: bool | str | None = None,
        trigger: str | Trigger | Poll | None = None,
        busy: Target | None = None,
    ) -> None:
        """Make the value from its fields, by keyword.

        Raises
        ------
        ValidationError
            When a field breaks its rule, as for any ``State``.
        MarkupError
            When ``endpoint`` is a text and no ``method`` is given.
        """
        # the fields are verified one by one - how they stand to each other is checked here
        if method is None and isinstance(endpoint, str):
            raise MarkupError(
                f"The request to {endpoint!r} needs a method: it is inferred only for a "
                "handler or an Endpoint, from its route"
            )

        super().__init__(
            endpoint=endpoint,
            method=method,
            target=target,
            swap=swap,
            confirm=confirm,
            include=include,
            disable=disable,
            push_url=push_url,
            trigger=trigger,
            busy=busy,
        )

    def updating(self, **values: Any) -> Self:
        """A copy with the given fields replaced, made as any other ``Action``.

        Raises
        ------
        MarkupError
            When the result is a text address without a method.
        """
        # through the constructor, so the rules between the fields hold for the copy; the fields
        # are read as they are, as the values nested in them are not to be turned into mappings
        fields: Mapping[str, Any] = {
            field.name: getattr(self, field.name) for field in type(self).__FIELDS__
        }
        return type(self)(**{**fields, **values})

    def __replace__(self, **values: Any) -> Self:
        return self.updating(**values)

    def attributes(self) -> ActionAttributes:
        """The attributes of an element sending this request: ``hx_*``, and ``data`` for ``busy``.

        The key of the endpoint is the one of its method (``hx_get``, ``hx_post``...); the options
        which are not given are ``None``, which the element leaves out. Coordination of requests
        (``hx_sync``) is not part of it - the control adds what suits it. The encoding is always
        ``application/x-www-form-urlencoded`` (``hx_encoding``), also inside a
        ``form(multipart=True)``.

        Returns
        -------
        ActionAttributes
            Attributes to spread into an element: ``htmx.button(..., **action.attributes())``.
            An element which has a ``data`` of its own merges it with the one given here.
        """
        return attributes_of(self, requested(self))


def requested(action: Action, /) -> Requested:
    """The address and the method of the request of ``action`` (internal).

    A handler or an ``Endpoint`` is resolved here, from the routes of the application serving the
    current request (see ``address``); a text is taken as it is.

    Raises
    ------
    MarkupError
        When the handler cannot be resolved, its route takes none of the given method, or the
        method is not given and the route does not tell exactly one.
    """
    if isinstance(action.endpoint, str):
        # the construction asked for the method of a text
        return Requested(address=action.endpoint, method=cast(Method, action.method))

    resolved: Resolved = resolve(action.endpoint)
    methods: Sequence[str] | None = resolved.methods
    if action.method is not None:
        checked_method(action.endpoint, resolved, action.method)
        return Requested(address=resolved.address, method=action.method)

    if methods is None:
        raise MarkupError(
            f"The route {resolved.address!r} does not tell its methods (a class based "
            "endpoint), so the method has to be given"
        )

    if len(methods) != 1:
        raise MarkupError(
            f"The route {resolved.address!r} takes {', '.join(methods) or 'no method'}, so "
            "the method has to be given"
        )

    return Requested(address=resolved.address, method=_method_named(methods[0]))


def relative_hint(current: Address, hrefs: Sequence[Address], /) -> str:
    """What to add to the refusal of a ``current`` no item leads to (internal).

    A handler resolves to a root-absolute address, which a relative text address never equals: when
    a handler is involved and a text address is relative, this says so - else it is empty.
    """
    texts: Sequence[str] = [href for href in hrefs if isinstance(href, str)]
    relative: bool = any(
        (parts := urlsplit(text)).scheme == "" and not parts.netloc and not text.startswith("/")
        for text in texts
    )
    if not relative or (isinstance(current, str) and len(texts) == len(hrefs)):
        return ""

    return (
        ". Relative text addresses never match a handler; pass the handler, or the root-absolute "
        "address"
    )


class ActionAttributes(HxAttributes, total=False):
    """What ``Action.attributes`` gives: the ``hx_*`` attributes, and ``data`` where it has any."""

    data: Mapping[str, str]


def attributes_of(action: Action, sent: Requested, /) -> ActionAttributes:
    """The attributes of ``action.attributes()``, for a request already found by ``requested``."""
    endpoint, method = sent.address, sent.method
    if action.push_url is True:
        checked_shown(action.endpoint)

    # one case for each method, so the key of the endpoint is one the type checker knows
    attributes: ActionAttributes = {}
    match method:
        case "get":
            attributes["hx_get"] = endpoint

        case "post":
            attributes["hx_post"] = endpoint

        case "put":
            attributes["hx_put"] = endpoint

        case "patch":
            attributes["hx_patch"] = endpoint

        case "delete":
            attributes["hx_delete"] = endpoint

        case _:
            assert_never(method)

    attributes["hx_target"] = target_selector(action.target)
    attributes["hx_swap"] = action.swap
    attributes["hx_confirm"] = action.confirm
    attributes["hx_include"] = action.include
    attributes["hx_disable"] = action.disable
    attributes["hx_push_url"] = action.push_url
    attributes["hx_trigger"] = action.trigger
    # the values are sent as a plain form, whatever the form around the control sends its own
    # submit as: a ``multipart`` form would make this request multipart too, which the
    # endpoints reading a form (``read_form``) refuse
    attributes["hx_encoding"] = "application/x-www-form-urlencoded"
    if action.busy is not None:
        attributes["data"] = {BUSY: action.busy.id}

    return attributes


# What a view learns of the components its function called, by the identity of the element each
# returned - the record keeps the element alive, so the identity stays its own. ``None`` outside
# of a view, where nothing is recorded at all.
class Provenance(NamedTuple):
    """How a component made an element: ``again`` makes it with another id, ``control`` its name
    where its ``id`` names its control and not the element (internal)."""

    element: Element
    again: Callable[[Target], Node] | None = None
    control: str | None = None
    needs_id: str | None = None


_Provenances = MutableMapping[int, Provenance]
_PROVENANCES: ContextVar[_Provenances | None] = ContextVar("paive_view_provenances", default=None)
_NESTING_DEPTH: Final = 8


@contextmanager
def recording_provenance() -> Generator[_Provenances]:
    """What the components called inside are recorded in, for ``provenance_of`` (internal)."""
    records: _Provenances = {}
    token = _PROVENANCES.set(records)
    try:
        yield records

    finally:
        _PROVENANCES.reset(token)


def awaiting_id(element: Element, /, *, refusal: str) -> bool:
    """Leave the refusal of a missing id to the view being made, if there is one (internal).

    A component called without an id inside a view is made again with the id of the view when it is
    the root of it, so it cannot refuse the missing id the first time. It records ``refusal`` for
    ``element`` instead: the view raises it unless the element is its root and is made again with
    its id. Returns ``False`` outside of a view, where the component refuses the missing id itself.
    """
    records: _Provenances | None = _PROVENANCES.get()
    if records is None:
        return False

    records[id(element)] = Provenance(element=element, needs_id=refusal)
    return True


def morphed_stream(address: str | None, /) -> HxAttributes:
    """The attributes of an element which a stream at ``address`` morphs in place (internal).

    Once the page is ready it connects to the stream, each message is the element again, and
    ``STREAM_END`` closes it. Nothing for ``None``, an element which is not live.
    """
    if address is None:
        return {}

    return {
        "hx_sse_connect": address,
        "hx_trigger": ON_READY,
        "hx_swap": "outerMorph",
        "hx_sse_close": STREAM_END,
    }


def refuse_live_without_id(element: Element, /, *, what: str) -> None:
    """Refuse a live ``what`` (a component, named in the message) which has no id (internal).

    Inside a view the refusal is left to the view, which makes the component again with its own
    id when it is the root (see ``awaiting_id``).
    """
    refusal: str = (
        f"A {what} with a live_endpoint needs an id: each message of the stream is the {what} "
        "again, put in place by that id - give it one, or make it the root of a view"
    )
    if not awaiting_id(element, refusal=refusal):
        raise MarkupError(refusal)


def provenance_of(records: _Provenances, element: Element, /) -> Provenance | None:
    """What is recorded of how ``element`` was made, by the very element (internal)."""
    found = records.get(id(element))
    return found if found is not None and found.element is element else None


def _used_up(value: object, depth: int = 0, /) -> bool:
    # a one-shot iterator, anywhere in what a component was given: a second call would find it empty
    if isinstance(value, Iterator) and not isinstance(value, Sequence):
        return True

    if depth >= _NESTING_DEPTH or isinstance(value, str | bytes):
        return False

    if isinstance(value, Mapping):
        return any(
            _used_up(item, depth + 1) for item in cast("Mapping[object, object]", value).values()
        )

    if isinstance(value, Sequence):
        return any(_used_up(item, depth + 1) for item in cast("Sequence[object]", value))

    return False


def adopts_id[**P, R](function: Callable[P, R], /) -> Callable[P, R]:
    """Let a view give its id to the component its function returns, whole (internal).

    A component with an optional ``id`` which is called without one inside a view is recorded as
    the call which can be made again with an id: the view makes its root again with its own id, so
    everything derived from the id (``<id>-title``, ``aria-labelledby``) is written for it, and no
    function of the application runs twice. A call is not recorded when an argument holds a
    one-shot iterator at any depth. A component without an optional ``id`` is returned as it is.
    """
    signature = inspect.signature(function)
    parameter = signature.parameters.get("id")
    if parameter is None or parameter.default is not None:
        return function

    names: Sequence[str] = [
        name
        for name, item in signature.parameters.items()
        if item.kind is inspect.Parameter.POSITIONAL_OR_KEYWORD
    ]
    position: int | None = names.index("id") if "id" in names else None

    @wraps(function)
    def adopting(*args: P.args, **kwargs: P.kwargs) -> R:
        built: R = function(*args, **kwargs)
        records: _Provenances | None = _PROVENANCES.get()
        if records is None or not isinstance(built, Element):
            return built

        given: bool = kwargs.get("id") is not None or (
            position is not None and len(args) > position and args[position] is not None
        )
        if not given and not _used_up((args, kwargs)):

            def again(target: Target, /) -> Node:
                # bound only now: most calls are never made again
                rebound = inspect.BoundArguments(
                    signature, {**signature.bind(*args, **kwargs).arguments, "id": target}
                )
                return cast(Node, function(*rebound.args, **rebound.kwargs))

            recorded: Provenance | None = provenance_of(records, built)
            records[id(built)] = Provenance(
                element=built,
                again=again,
                needs_id=None if recorded is None else recorded.needs_id,
            )

        return built

    return adopting


def names_control[**P, R](function: Callable[P, R], /) -> Callable[P, R]:
    """Mark a component whose ``id`` names its control, not its root element (internal).

    A field, a choice, an editor: the element it returns is a wrapper around the control which the
    ``id`` names, so it cannot be the root of a view, which gives its id to the root.
    """

    @wraps(function)
    def marking(*args: P.args, **kwargs: P.kwargs) -> R:
        built: R = function(*args, **kwargs)
        records: _Provenances | None = _PROVENANCES.get()
        if records is not None and isinstance(built, Element):
            records[id(built)] = Provenance(element=built, control=function.__name__)

        return built

    return marking
