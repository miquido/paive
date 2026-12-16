import re
from collections.abc import Iterable, Mapping, MutableMapping, MutableSequence, Sequence, Set
from functools import lru_cache
from itertools import pairwise
from types import UnionType
from typing import (
    Annotated,
    Final,
    Literal,
    NamedTuple,
    TypeAliasType,
    TypedDict,
    Union,
    get_args,
    get_origin,
    get_type_hints,
)

from haiway import State, Verifier

from paive._hooks import FADE
from paive.markup._errors import MarkupError
from paive.markup._urls import check_url
from paive.markup._values import (
    MAX_GRAMMAR_LENGTH,
    check_header,
    check_length,
    check_text,
)

__all__ = (
    "HISTORY_SWITCHES",
    "SWAP_STYLES",
    "FetchConfig",
    "HtmxSettings",
    "Intersection",
    "Location",
    "Poll",
    "PushUrl",
    "Redirect",
    "ReplaceUrl",
    "ScrollTo",
    "Swap",
    "SwapStyle",
    "Trigger",
    "check_confirm",
    "check_event",
    "check_headers_json",
    "check_history_url",
    "check_hx_config",
    "check_scroll_targets",
    "check_select_oob",
    "check_selector",
    "check_settings",
    "check_status",
    "check_swap",
    "check_sync",
    "check_trigger",
)

type SwapStyle = Literal[
    "innerHTML",
    "outerHTML",
    "outerSync",
    "innerMorph",
    "outerMorph",
    "textContent",
    "before",
    "beforebegin",
    "prepend",
    "afterbegin",
    "append",
    "beforeend",
    "after",
    "afterend",
    "delete",
    "none",
]
SWAP_STYLES: Final[Set[str]] = frozenset(get_args(SwapStyle.__value__))

_MAX_MILLISECONDS: Final = 3_600_000
# as htmx reads an interval: a number, with ms, s or m after it
_TIME: Final = re.compile(r"(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)(?:ms|s|m)?")
# htmx reads the interval of polling as a key, where a dot nests: whole numbers only
_POLL: Final = re.compile(r"([0-9]+)(ms|s|m)?")
_POLL_UNITS: Final[Mapping[str, int]] = {"ms": 1, "s": 1_000, "m": 60_000}
_MIN_POLL_MILLISECONDS: Final = 100
_THRESHOLD: Final = re.compile(r"1(?:\.0+)?|0(?:\.[0-9]+)?|\.[0-9]+")
_MARGIN: Final = re.compile(r"[0-9a-z% .\-]+")
# a word, with the value of a modifier after a colon: bare, or quoted when it holds spaces
_TRIGGER_TOKEN: Final = r"""[^\s"':]+(?::(?:"[^"]*"|'[^']*'|[^\s"']*))?"""
_TRIGGER_TOKENS: Final = re.compile(_TRIGGER_TOKEN)
_QUOTED_CHARACTER: Final = re.compile(r"[\s,()]")
# what can keep a comma of a trigger from being a cut: a quote, a bracket, a tag opened or closed
_CUT_CHANGERS: Final = re.compile(r"""["'\[\]()<]|/>""")
_TRIGGER_PART: Final = re.compile(rf"{_TRIGGER_TOKEN}(?: {_TRIGGER_TOKEN})*")
_EVENT: Final = re.compile(r"[A-Za-z][A-Za-z0-9:._\-]*")
# no brackets - those open filter expressions, which htmx evaluates as code
_SELECTOR: Final = re.compile(r"[A-Za-z0-9_.#:>+~*\-=\"' (),]+")
# a CSS selector as an attribute holds it. Brackets are fine here, they only open a filter in a
# trigger - and what is not here, such as braces and semicolons, is no part of a selector
_ATTRIBUTE_SELECTOR: Final = re.compile(r"""[\w.#:>+~*\-="' ()\[\],\\@/|^$!]+""")
_SELECTOR_WORD: Final = re.compile(r"[A-Za-z0-9_.#:>+~*\-]+")
_SWAP_EDGES: Final = frozenset({"top", "bottom"})
_SWAP_EDGE_MODIFIERS: Final = ("scroll", "show")
# how the value of a modifier is written and checked
type _SwapArgument = Literal["flag", "time", "edge", "word"]
type _TriggerArgument = Literal["bare", "time", "selector", "margin", "threshold"]
# the modifiers of ``hx-swap`` in the order they are written: the field of ``Swap``, the name htmx
# reads and what its value is. Writing and checking both follow this one table
_SWAP_MODIFIERS: Final[Sequence[tuple[str, str, _SwapArgument]]] = (
    ("swap_delay", "swap", "time"),
    ("settle_delay", "settle", "time"),
    ("scroll", "scroll", "edge"),
    ("show", "show", "edge"),
    ("target", "target", "word"),
    ("transition", "transition", "flag"),
    ("ignore_title", "ignoreTitle", "flag"),
    ("strip", "strip", "flag"),
    ("focus_scroll", "focusScroll", "flag"),
    ("swap_empty", "swapEmpty", "flag"),
    # paive's own: htmx keeps it in the swap it parsed, the page script reads it
    ("fade", FADE, "time"),
)
# what is checked: the table above, and the selector which comes with an edge of ``ScrollTo``
_SWAP_ARGUMENTS: Final[Mapping[str, _SwapArgument]] = {
    **{name: argument for _, name, argument in _SWAP_MODIFIERS},
    **{f"{name}Target": "word" for _, name, argument in _SWAP_MODIFIERS if argument == "edge"},
}
# the same for ``hx-trigger``: a bare modifier is a flag, the others take a value after a colon
_TRIGGER_MODIFIERS: Final[Sequence[tuple[str, str, _TriggerArgument]]] = (
    ("changed", "changed", "bare"),
    ("once", "once", "bare"),
    ("prevent", "prevent", "bare"),
    ("stop", "stop", "bare"),
    ("consume", "consume", "bare"),
    ("halt", "halt", "bare"),
    ("capture", "capture", "bare"),
    ("passive", "passive", "bare"),
    ("delay", "delay", "time"),
    ("throttle", "throttle", "time"),
    ("from_", "from", "selector"),
    ("target", "target", "selector"),
)
# the options of an intersection observer, the fields of ``Intersection``: they mean something only
# for the events which use one, and are written after the modifiers above
_INTERSECTION_MODIFIERS: Final[Sequence[tuple[str, str, _TriggerArgument]]] = (
    ("root", "root", "selector"),
    ("root_margin", "rootMargin", "margin"),
    ("threshold", "threshold", "threshold"),
)
_TRIGGER_FLAGS: Final = frozenset(
    name for _, name, argument in _TRIGGER_MODIFIERS if argument == "bare"
)
_TRIGGER_ARGUMENTS: Final[Mapping[str, _TriggerArgument]] = {
    name: argument
    for _, name, argument in (*_TRIGGER_MODIFIERS, *_INTERSECTION_MODIFIERS)
    if argument != "bare"
}
_INTERSECT_OPTIONS: Final = frozenset(name for _, name, _ in _INTERSECTION_MODIFIERS)
# htmx runs what follows either prefix as code, in any attribute value it reads as such
_CODE_PREFIXES: Final = ("js:", "javascript:")
_STATUS_MODIFIERS: Final = frozenset({"swap", "target", "select", "push", "replace", "transition"})


def is_code(value: str, /) -> bool:
    """Whether htmx would run the value as code - by its prefix, however it is spelled."""
    return value.lstrip().lower().startswith(_CODE_PREFIXES)


def check_selector(value: str, /, *, what: str = "Selector") -> str:
    """Accept a CSS selector, in the extended form of htmx, which holds no code."""
    check_length(value, MAX_GRAMMAR_LENGTH, what=what)
    check_text(value, what=what)
    if not value or is_code(value):
        raise MarkupError(f"{what} is empty or holds code")

    if "\n" in value or "\r" in value or "\t" in value:
        raise MarkupError(f"{what} contains whitespace other than spaces")

    if _ATTRIBUTE_SELECTOR.fullmatch(value) is None:
        raise MarkupError(f"{what} {value!r} contains characters which are not allowed")

    return value


_SYNC_STRATEGIES: Final = frozenset(
    {"drop", "abort", "replace", "queue", "queue first", "queue last", "queue all"}
)


def check_select_oob(value: str, /, *, what: str = "Selection") -> str:
    """Accept the value of ``hx-select-oob``: ``selector[:swapStyle]``, separated by commas.

    htmx cuts the text at commas and each part at its first colon, so the selector of a part holds
    no colon - no pseudo-class - and what follows one is a swap style.
    """
    check_length(value, MAX_GRAMMAR_LENGTH, what=what)
    for part in value.split(","):
        selector, separator, style = part.partition(":")
        check_selector(selector.strip(), what=what)
        if separator and style not in SWAP_STYLES:
            raise MarkupError(f"{what} takes a swap style after a colon, not {style!r}")

    return value


def check_sync(value: str, /, *, what: str = "Sync") -> str:
    """Accept the value of ``hx-sync``: ``[selector:]strategy`` with a strategy htmx knows.

    htmx takes what follows the last colon as the strategy, the whole text when it holds none.
    """
    check_length(value, MAX_GRAMMAR_LENGTH, what=what)
    check_text(value, what=what)
    selector, separator, strategy = value.rpartition(":")
    if strategy not in _SYNC_STRATEGIES:
        raise MarkupError(
            f"{what} takes one of {', '.join(sorted(_SYNC_STRATEGIES))} as the strategy, "
            f"not {strategy!r}"
        )

    if separator:
        check_selector(selector, what=what)

    return value


def check_event(value: str, /, *, what: str = "Event") -> str:
    """Accept the name of an event, which is safe to write into a header."""
    if _EVENT.fullmatch(value) is None:
        raise MarkupError(f"{what} {value!r} is not a valid event name")

    return value


def check_confirm(value: str, /) -> str:
    """Accept a confirmation message - never a ``js:`` expression.

    Parameters
    ----------
    value : str
        The message to show before a request is made.

    Returns
    -------
    str
        The message, accepted.

    Raises
    ------
    MarkupError
        When the message is too long, is not plain text or is code.
    """
    check_length(value, MAX_GRAMMAR_LENGTH, what="Confirmation")
    check_text(value, what="Confirmation")
    if is_code(value):
        raise MarkupError("Confirmation must not be code")

    return value


def _split_modifier(token: str) -> tuple[str, str]:
    name, separator, value = token.partition(":")
    if not separator or not value:
        raise MarkupError(f"Modifier {token!r} has no value")

    return name, value


def _is_swap_argument(kind: _SwapArgument, argument: str, /) -> bool:
    if kind == "flag":
        return argument in {"true", "false"}

    if kind == "time":
        return _TIME.fullmatch(argument) is not None

    if kind == "edge":
        return argument in _SWAP_EDGES

    # a selector, never text which htmx runs as code
    return _SELECTOR_WORD.fullmatch(argument) is not None and not is_code(argument)


def check_scroll_targets(names: Iterable[str], /) -> None:
    """Refuse a ``scrollTarget`` or ``showTarget`` without the ``scroll`` or ``show`` it is for.

    ``names`` are the modifiers of one swap. htmx reads the selector only together with its edge,
    so alone it does nothing. The text of ``hx-swap`` is held to it; a ``Swap`` cannot break it, as
    a ``ScrollTo`` is the edge and its selector as one value.
    """
    given: Set[str] = frozenset(names)
    for edge in _SWAP_EDGE_MODIFIERS:
        if f"{edge}Target" in given and edge not in given:
            raise MarkupError(f"Swap modifier {edge}Target needs {edge} in the same swap")


# the swaps and triggers of a page are few and written on many elements: each text is checked
# once. Only what passed is remembered - a refusal raises, which the cache does not keep
@lru_cache(maxsize=1024)
def check_swap(value: str, /) -> str:
    """Accept the text of ``hx-swap``: a style followed by modifiers."""
    check_length(value, MAX_GRAMMAR_LENGTH, what="Swap")
    check_text(value, what="Swap")
    style, *modifiers = value.split(" ")
    if style not in SWAP_STYLES:
        raise MarkupError(f"Swap style {style!r} is not known")

    names: MutableSequence[str] = []
    for modifier in modifiers:
        name, argument = _split_modifier(modifier)
        kind = _SWAP_ARGUMENTS.get(name)
        if kind is None:
            raise MarkupError(f"Swap modifier {name!r} is not known")

        if not _is_swap_argument(kind, argument):
            raise MarkupError(f"Swap modifier {modifier!r} is not valid")

        names.append(name)

    check_scroll_targets(names)
    return value


def _unquoted(argument: str, /) -> str:
    if len(argument) >= 2 and argument[0] == argument[-1] and argument[0] in "\"'":  # noqa: PLR2004
        return argument[1:-1]

    return argument


def _check_trigger_modifier(modifier: str) -> None:
    if modifier in _TRIGGER_FLAGS:
        return

    name, argument = _split_modifier(modifier)
    kind = _TRIGGER_ARGUMENTS.get(name)
    if kind is None:
        raise MarkupError(f"Trigger modifier {name!r} is not known")

    if kind == "time":
        valid: bool = _TIME.fullmatch(argument) is not None

    elif kind == "selector":
        valid = _SELECTOR.fullmatch(_unquoted(argument)) is not None and not is_code(argument)

    elif kind == "margin":
        valid = _MARGIN.fullmatch(_unquoted(argument)) is not None

    else:
        valid = _THRESHOLD.fullmatch(argument) is not None

    if not valid:
        raise MarkupError(f"Trigger modifier {modifier!r} is not valid")


def _is_poll_interval(value: str, /) -> bool:
    matched = _POLL.fullmatch(value)
    if matched is None:
        return False

    amount, unit = matched.groups()
    milliseconds: int = int(amount) * _POLL_UNITS[unit or "ms"]
    return _MIN_POLL_MILLISECONDS <= milliseconds <= _MAX_MILLISECONDS


def _check_no_code(part: str, /) -> None:
    check_text(part, what="Trigger")
    lowered: str = part.lower()
    if (
        "[" in part
        or "]" in part
        or "{" in part
        or any(prefix in lowered for prefix in _CODE_PREFIXES)
    ):
        raise MarkupError("Trigger must not hold filter expressions or code")


def _check_intersect_options(event: str, options: Iterable[str], /) -> None:
    # ``options`` are the modifiers of one trigger, by the names htmx reads. A ``Trigger`` cannot
    # break the rule, as an ``Intersection`` is the event and its options as one value
    given: Sequence[str] = sorted(_INTERSECT_OPTIONS.intersection(options))
    if given and event not in _INTERSECT_EVENTS:
        raise MarkupError(
            f"Trigger options {', '.join(given)} only apply to the events "
            f"{', '.join(sorted(_INTERSECT_EVENTS))}, not {event!r}"
        )


def _check_trigger_part(part: str) -> None:
    _check_no_code(part)

    # words separated by single spaces, a selector which holds spaces is quoted: from:"form input"
    if _TRIGGER_PART.fullmatch(part) is None:
        raise MarkupError(f"Trigger {part!r} is empty or not made of words and modifiers")

    tokens: Sequence[str] = _TRIGGER_TOKENS.findall(part)

    head, *modifiers = tokens
    if head == "every":
        if not modifiers or not _is_poll_interval(modifiers[0]):
            raise MarkupError(
                "Polling needs a whole interval of at least 100ms, such as 'every 2s'"
            )

        modifiers = modifiers[1:]

    elif _EVENT.fullmatch(head) is None:
        raise MarkupError(f"Event name {head!r} is not valid")

    for modifier in modifiers:
        _check_trigger_modifier(modifier)

    _check_intersect_options(head, (modifier.partition(":")[0] for modifier in modifiers))


def _split_triggers(value: str, /) -> Sequence[str]:
    # a trigger is cut where htmx cuts it, by the expression of its `split` helper:
    # ,(?![^\[]*\])(?![^(]*\))(?![^<]*\/>)(?=(?:[^"']|"[^"]*"|'[^']*')*$)
    # - at a comma after which the nearer bracket is no `]`, the nearer parenthesis no `)`, no
    # `/>` comes before a `<`, and the quotes pair up when read from there. Each condition is on
    # the text after the comma, which one scan from the end reads in linear time - the expression
    # itself takes quadratic time. Tracking what is open from the start would differ on
    # unbalanced text: htmx cuts `a"b,c` and does not cut `click, keyup)`
    if _CUT_CHANGERS.search(value) is None:
        return value.split(",")  # nothing after a comma can keep it from being a cut

    square_closes: bool = False
    parenthesis_closes: bool = False
    tag_closes: bool = False
    next_quote: MutableMapping[str, int] = {}
    # whether the quotes of the text from each position on pair up
    paired: MutableSequence[bool] = [True] * (len(value) + 1)
    cuts: MutableSequence[int] = []
    for index in range(len(value) - 1, -1, -1):
        char: str = value[index]
        if (
            char == ","
            and not square_closes
            and not parenthesis_closes
            and not tag_closes
            and paired[index + 1]
        ):
            cuts.append(index)

        if char in "\"'":
            closing: int | None = next_quote.get(char)
            paired[index] = closing is not None and paired[closing + 1]
            next_quote[char] = index

        else:
            paired[index] = paired[index + 1]

        if char in "[]":
            square_closes = char == "]"

        elif char in "()":
            parenthesis_closes = char == ")"

        elif char == "<" or value.startswith("/>", index):
            tag_closes = char == "/"

    bounds: Sequence[int] = [-1, *reversed(cuts), len(value)]
    return [value[start + 1 : end] for start, end in pairwise(bounds)]


@lru_cache(maxsize=1024)
def check_trigger(value: str, /) -> str:
    """Accept the text of ``hx-trigger``: events with modifiers, never filters or code."""
    check_length(value, MAX_GRAMMAR_LENGTH, what="Trigger")
    parts: Sequence[str] = [part.strip() for part in _split_triggers(value)]
    for part in parts:
        _check_trigger_part(part)

    return value


def check_status(value: str, /) -> str:
    """Accept the value of ``hx-status:*``: ``swap``, ``target``, ``push`` and other settings."""
    check_length(value, MAX_GRAMMAR_LENGTH, what="Status")
    check_text(value, what="Status")
    if not value:
        raise MarkupError("Status is empty")

    for setting in value.split(" "):
        name, argument = _split_modifier(setting)
        if name not in _STATUS_MODIFIERS:
            raise MarkupError(f"Status setting {name!r} is not known")

        if name == "swap":
            valid: bool = argument in SWAP_STYLES

        elif name in {"push", "replace"}:
            # htmx parses the settings as options, where a comma starts the next one
            valid = argument in HISTORY_SWITCHES or (
                "," not in argument and _is_history_url(argument)
            )

        elif name == "transition":
            valid = argument in {"true", "false"}

        else:
            valid = _SELECTOR_WORD.fullmatch(argument) is not None and not is_code(argument)

        if not valid:
            raise MarkupError(f"Status setting {setting!r} is not valid")

    return value


def _is_history_url(value: str, /) -> bool:
    try:
        check_history_url(value, what="Status")

    except MarkupError:
        return False

    return True


class _Rule(NamedTuple):
    """What a setting takes: ``bool`` and ``int`` as types, and the texts it may be."""

    flag: bool
    number: bool
    texts: Set[str]


def _config_rule(hint: object, /) -> _Rule:
    # a hint is ``bool``, ``int``, a ``Literal``, a type alias of one or a union of them
    if isinstance(hint, TypeAliasType):
        hint = hint.__value__

    hints: Sequence[object] = get_args(hint) if get_origin(hint) in {Union, UnionType} else (hint,)
    texts: MutableSequence[str] = []
    for part in hints:
        if get_origin(part) is Literal:
            texts.extend(get_args(part))

    return _Rule(flag=bool in hints, number=int in hints, texts=frozenset(texts))


def _check_config(
    value: Mapping[str, object],
    allowed: Mapping[str, _Rule],
    /,
    *,
    what: str,
) -> Mapping[str, object]:
    if not isinstance(value, Mapping):  # pyright: ignore[reportUnnecessaryIsInstance]
        raise MarkupError(f"{what} takes a mapping")

    for key, setting in value.items():
        rule = allowed.get(key) if isinstance(key, str) else None  # pyright: ignore[reportUnnecessaryIsInstance]
        if rule is None:
            raise MarkupError(f"{what} does not take {key!r}")

        valid: bool = (
            (rule.flag and isinstance(setting, bool))
            or (
                rule.number
                and isinstance(setting, int)
                and not isinstance(setting, bool)
                and 0 <= setting <= _MAX_MILLISECONDS
            )
            or (isinstance(setting, str) and setting in rule.texts)
        )
        if not valid:
            raise MarkupError(f"{what} has an invalid value for {key!r}")

    return value


def check_hx_config(value: Mapping[str, object], /) -> Mapping[str, object]:
    """Accept the settings of ``hx-config``: fetch options, never the request itself."""
    return _check_config(value, _FETCH_CONFIG, what="hx-config")


def check_settings(value: Mapping[str, object], /) -> Mapping[str, object]:
    """Accept the settings of htmx as a whole, the ones which are safe to set."""
    return _check_config(value, _SETTINGS, what="htmx config")


def check_headers_json(value: Mapping[str, object], /) -> Mapping[str, object]:
    """Accept headers which htmx adds to its requests: names and values of a header."""
    for name, header in value.items():
        if not isinstance(name, str) or not isinstance(header, str):  # pyright: ignore[reportUnnecessaryIsInstance]
            raise MarkupError("hx-headers takes text for names and values")

        check_header(name, header)

    return value


class FetchConfig(TypedDict, total=False):
    """Options of ``hx-config``, the ones of ``fetch`` which are safe to set per element."""

    cache: Literal["default", "no-store", "reload", "no-cache", "force-cache", "only-if-cached"]
    credentials: Literal["omit", "same-origin", "include"]
    keepalive: bool
    priority: Literal["high", "low", "auto"]
    redirect: Literal["follow", "error", "manual"]
    referrerPolicy: Literal[
        "",
        "no-referrer",
        "no-referrer-when-downgrade",
        "origin",
        "origin-when-cross-origin",
        "same-origin",
        "strict-origin",
        "strict-origin-when-cross-origin",
        "unsafe-url",
    ]
    timeout: int


class HtmxSettings(TypedDict, total=False):
    """The settings of htmx which are safe to set, see ``HtmxLoading``.

    ``history`` is ``True``, ``False`` or ``"reload"``, which pushes addresses as ``True`` does
    and restores a page by loading it whole. The times are in milliseconds.
    """

    defaultSettleDelay: int
    defaultSwap: SwapStyle
    defaultTimeout: int
    defaultFocusScroll: bool
    history: bool | Literal["reload"]
    implicitInheritance: bool
    includeIndicatorCSS: bool
    logAll: bool
    transitions: bool


# derived from ``FetchConfig`` and ``HtmxSettings`` as ``SWAP_STYLES`` is from ``SwapStyle``: what
# they declare is what is accepted
_FETCH_CONFIG: Final[Mapping[str, _Rule]] = {
    key: _config_rule(hint) for key, hint in get_type_hints(FetchConfig).items()
}
_SETTINGS: Final[Mapping[str, _Rule]] = {
    key: _config_rule(hint) for key, hint in get_type_hints(HtmxSettings).items()
}


def _quoted(value: str, /) -> str:
    # a value which holds whitespace, a comma or a parenthesis is quoted - htmx would end the
    # modifier at the space and split the trigger at the comma - with the quote it does not hold
    if _QUOTED_CHARACTER.search(value) is None:
        return value

    if '"' not in value:
        return f'"{value}"'

    if "'" not in value:
        return f"'{value}'"

    raise MarkupError("A value cannot hold both kinds of quotes")


def _verified_scroll_target(value: str) -> str:
    # checked when made, as the swap modifier it becomes is
    if _SELECTOR_WORD.fullmatch(value) is None or is_code(value):
        raise MarkupError(f"Scroll target {value!r} is not a selector of one word")

    return value


class ScrollTo(State):
    """Scroll or show an element other than the target of a swap.

    Parameters
    ----------
    edge : Literal["top", "bottom"]
        Which edge of the element is scrolled to.
    target : str
        Selector of the element to scroll instead of the target of the swap.
    """

    edge: Literal["top", "bottom"]
    target: Annotated[str, Verifier(_verified_scroll_target)]


def _swap_verifier(name: str, argument: _SwapArgument, /) -> Verifier[str | None]:
    def verify(value: str | None) -> str | None:
        if value is None:
            return None

        # as one modifier of the text is checked - and as long as the text may be
        check_length(value, MAX_GRAMMAR_LENGTH, what=f"Swap {name}")
        if not _is_swap_argument(argument, value):
            raise MarkupError(f"Swap modifier {name}:{value} is not valid")

        return value

    return Verifier(verify)


# the fields which hold text a modifier is made of, each verified as the modifier is
_SWAP_VERIFIERS: Final[Mapping[str, Verifier[str | None]]] = {
    field: _swap_verifier(name, argument)
    for field, name, argument in _SWAP_MODIFIERS
    if argument in {"time", "word"}
}


class Swap(State):
    """Value of ``hx-swap``: the swap style with its modifiers.

    Parameters
    ----------
    style : SwapStyle
        How the response is placed relative to the target.
    swap_delay, settle_delay : str | None
        Delays such as ``100ms`` or ``1s`` before the swap and between the swap and settling.
    transition : bool | None
        Use the View Transitions API - ``None`` leaves it to the htmx config.
    ignore_title : bool | None
        Do not update the page title from the response.
    scroll, show : Literal["top", "bottom"] | ScrollTo | None
        Scroll the target after the swap, or into the viewport - a ``ScrollTo`` does it to another
        element than the target.
    strip : bool | None
        Remove the outer wrapper of the response before swapping.
    focus_scroll : bool | None
        Scroll to the focused element.
    swap_empty : bool | None
        Run the main swap even when nothing is left after out of band content.
    target : str | None
        Retarget the swap.
    fade : str | None
        How long the content placed fades in, or an element a ``delete`` takes out fades out
        before it leaves, such as ``200ms`` - written as ``pvFade:200ms``, which the page script of
        paive reads. Nothing moves under ``prefers-reduced-motion: reduce``, nor for a morph.

    Notes
    -----
    A flag left ``None`` is not written, so htmx decides it; ``False`` is written as ``:false``.

    Every way of making one checks it, so a value which exists is a valid one: ``text`` only
    writes it. That is the constructor, ``updating``, ``copy.replace``, ``validate``,
    ``from_mapping`` and ``from_json``.
    """

    style: SwapStyle = "innerHTML"
    swap_delay: Annotated[str | None, _SWAP_VERIFIERS["swap_delay"]] = None
    settle_delay: Annotated[str | None, _SWAP_VERIFIERS["settle_delay"]] = None
    transition: bool | None = None
    ignore_title: bool | None = None
    scroll: Literal["top", "bottom"] | ScrollTo | None = None
    show: Literal["top", "bottom"] | ScrollTo | None = None
    strip: bool | None = None
    focus_scroll: bool | None = None
    swap_empty: bool | None = None
    target: Annotated[str | None, _SWAP_VERIFIERS["target"]] = None
    fade: Annotated[str | None, _SWAP_VERIFIERS["fade"]] = None

    def text(self) -> str:
        """Render the swap as the text of the attribute.

        Returns
        -------
        str
            The swap style followed by its modifiers, such as ``innerHTML swap:100ms``.
        """
        parts: MutableSequence[str] = [self.style]
        for field, name, _ in _SWAP_MODIFIERS:
            value: object = getattr(self, field)
            if value is None:
                continue

            if isinstance(value, ScrollTo):
                # the selector is written only together with its edge - htmx reads it only with
                # what it belongs to, which is why the two are one value
                parts.append(f"{name}:{value.edge}")
                parts.append(f"{name}Target:{value.target}")

            elif isinstance(value, bool):
                parts.append(f"{name}:{'true' if value else 'false'}")

            else:
                parts.append(f"{name}:{value}")

        return " ".join(parts)


def _verified_event(value: str | Intersection) -> str | Intersection:
    # an intersection names one of its own events; polling is its own value, and what is not a
    # name of an event is no event
    if isinstance(value, Intersection):
        return value

    if _EVENT.fullmatch(value) is None or value == "every":
        raise MarkupError(f"Event name {value!r} is not valid")

    _check_no_code(value)
    return value


def _trigger_verifier(name: str, /) -> Verifier[str | None]:
    def verify(value: str | None) -> str | None:
        if value is None:
            return None

        # written as the modifier it becomes, which is checked as it is in the text of a trigger
        modifier: str = f"{name}:{_quoted(value)}"
        check_length(modifier, MAX_GRAMMAR_LENGTH, what="Trigger")
        _check_no_code(modifier)
        if _TRIGGER_TOKENS.fullmatch(modifier) is None:
            raise MarkupError(f"Trigger modifier {modifier!r} is not valid")

        _check_trigger_modifier(modifier)
        return value

    return Verifier(verify)


_TRIGGER_VERIFIERS: Final[Mapping[str, Verifier[str | None]]] = {
    field: _trigger_verifier(name)
    for field, name, argument in (*_TRIGGER_MODIFIERS, *_INTERSECTION_MODIFIERS)
    if argument != "bare"
}


def _modifiers_text(value: State, modifiers: Sequence[tuple[str, str, _TriggerArgument]], /) -> str:
    parts: MutableSequence[str] = []
    for field, name, argument in modifiers:
        given: object = getattr(value, field)
        if argument == "bare":
            if given:
                parts.append(name)

        elif given is not None:
            parts.append(f"{name}:{_quoted(str(given))}")

    return " ".join(parts)


class Intersection(State):
    """The event of a trigger which observes the element entering the viewport, with its options.

    Parameters
    ----------
    event : Literal["intersect", "revealed"]
        ``intersect`` fires each time the element comes to intersect its root, ``revealed`` only
        the first time.
    root : str | None
        Selector of the element whose box the intersection is measured against, the viewport when
        not given.
    root_margin : str | None
        Margin around the root, such as ``10px``.
    threshold : str | None
        How much of the element has to be visible, between ``0`` and ``1``.

    Notes
    -----
    The options of an intersection observer mean something only for these two events, which is
    why they are one value: ``htmx.trigger(Intersection(event="revealed", threshold="0.5"))``.
    """

    event: Literal["intersect", "revealed"]
    root: Annotated[str | None, _TRIGGER_VERIFIERS["root"]] = None
    root_margin: Annotated[str | None, _TRIGGER_VERIFIERS["root_margin"]] = None
    threshold: Annotated[str | None, _TRIGGER_VERIFIERS["threshold"]] = None


# the events which use an intersection observer, as ``Intersection`` declares them
_INTERSECT_EVENTS: Final[Set[str]] = frozenset(get_args(get_type_hints(Intersection)["event"]))


class Trigger(State):
    """One trigger of ``hx-trigger``: an event with modifiers.

    Parameters
    ----------
    event : str | Intersection
        Name of the event, such as ``click`` or ``pv:ready``, or an ``Intersection`` - the
        ``intersect`` or ``revealed`` event with the options of its observer.
    once, changed, prevent, stop, consume, halt, capture, passive : bool
        Flag modifiers.
    delay, throttle : str | None
        Debounce or throttle time such as ``500ms``.
    from_ : str | None
        Selector of the element to listen on, ``document``, ``window``, ``body``...
    target : str | None
        Fire only when the event target matches the selector.
    """

    event: Annotated[str | Intersection, Verifier(_verified_event)]
    once: bool = False
    changed: bool = False
    prevent: bool = False
    stop: bool = False
    consume: bool = False
    halt: bool = False
    capture: bool = False
    passive: bool = False
    delay: Annotated[str | None, _TRIGGER_VERIFIERS["delay"]] = None
    throttle: Annotated[str | None, _TRIGGER_VERIFIERS["throttle"]] = None
    from_: Annotated[str | None, _TRIGGER_VERIFIERS["from_"]] = None
    target: Annotated[str | None, _TRIGGER_VERIFIERS["target"]] = None

    def text(self) -> str:
        """Render the trigger as the text of the attribute.

        Returns
        -------
        str
            The event followed by its modifiers, such as ``click once delay:500ms``, and the
            options of an ``Intersection`` last, such as ``revealed once threshold:0.5``.
        """
        match self.event:
            case Intersection() as intersection:
                event: str = intersection.event
                options: str = _modifiers_text(intersection, _INTERSECTION_MODIFIERS)

            case str() as event:
                options = ""

        parts: Sequence[str] = (event, _modifiers_text(self, _TRIGGER_MODIFIERS), options)
        return " ".join(part for part in parts if part)


def _verified_interval(value: str) -> str:
    if not _is_poll_interval(value):
        raise MarkupError("Polling needs a whole interval of at least 100ms, such as 'every 2s'")

    return value


class Poll(State):
    """One trigger of ``hx-trigger`` which polls at an interval, without modifiers.

    Parameters
    ----------
    every : str
        Polling interval such as ``2s``, a whole number from 100ms to 60m.
    """

    every: Annotated[str, Verifier(_verified_interval)]

    def text(self) -> str:
        """Render the poll as the text of the attribute.

        Returns
        -------
        str
            ``every`` followed by the interval, such as ``every 2s``.
        """
        return f"every {self.every}"


def _verified_navigation(value: str) -> str:
    # an address may lead to another site, never to code
    return check_url(value, "resource", what="Navigation")


class Redirect(State):
    """Navigation of a response which sends the browser to an address, with a full page load.

    Parameters
    ----------
    url : str
        Address to go to, checked as any address of a resource when made.
    """

    url: Annotated[str, Verifier(_verified_navigation)]


class Location(State):
    """Navigation of a response to an address without a full page load.

    Parameters
    ----------
    url : str
        Address to go to, checked as any address of a resource when made.
    """

    url: Annotated[str, Verifier(_verified_navigation)]


# what htmx reads as a switch in the history values, not as an address
HISTORY_SWITCHES: Final = ("true", "false")


def check_history_url(value: str, /, *, what: str = "History URL") -> str:
    """Accept an address for the history: relative to this site only.

    The browser refuses to push an address of another origin. The one rule of
    ``hx-push-url``, ``hx-replace-url``, the ``push`` and ``replace`` of ``hx-status`` and
    the history states of a response.
    """
    return check_url(value, "local", what=what)


def _verified_history_url(value: str) -> str:
    # htmx reads these two as switches, not as addresses
    if value in HISTORY_SWITCHES:
        raise MarkupError(f"History URL {value!r} is read by htmx as a switch, not an address")

    return check_history_url(value)


class PushUrl(State):
    """History change of a response which pushes an address as a new entry.

    Parameters
    ----------
    url : str
        Address to show, relative to this site - checked when made, as the browser refuses to push
        an address of another origin.
    """

    url: Annotated[str, Verifier(_verified_history_url)]


class ReplaceUrl(State):
    """History change of a response which replaces the current entry with an address.

    Parameters
    ----------
    url : str
        Address to show, relative to this site - checked when made, as the browser refuses to push
        an address of another origin.
    """

    url: Annotated[str, Verifier(_verified_history_url)]


def triggers_text(triggers: Sequence[Trigger | Poll], /) -> str:
    """Render triggers as the text of the attribute.

    Parameters
    ----------
    triggers : Sequence[Trigger | Poll]
        The triggers of one element.

    Returns
    -------
    str
        The text of each trigger, separated by commas.
    """
    return ", ".join(trigger.text() for trigger in triggers)
