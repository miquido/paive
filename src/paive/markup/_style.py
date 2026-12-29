import re
from collections.abc import Iterable, Mapping, MutableMapping, MutableSequence, Sequence
from functools import lru_cache
from hashlib import sha256
from math import isfinite
from typing import Annotated, Final, Self, Unpack, cast

from haiway import State, Verifier

from paive.markup._css_spec import PROPERTIES, UNITLESS, StyleProperties
from paive.markup._errors import MarkupError, make

__all__ = (
    "Rule",
    "Style",
    "Styles",
    "check_declaration",
    "define_style",
)

_IDENT: Final = r"[a-z][a-z0-9-]*"
# what a quoted attribute value may hold: no quotes, backslashes or anything which ends a rule
_QUOTED: Final = r"[A-Za-z0-9 _.:/#-]*"
# ``[disabled]``, ``[aria-expanded="true"]``, ``[type=checkbox]`` - unquoted values are identifiers
_ATTRIBUTE: Final = rf"\[{_IDENT}(?:[~|^$*]?=(?:[a-z_][a-z0-9_-]*|\"{_QUOTED}\"|'{_QUOTED}'))?\]"
# ``:hover``, ``:nth-child(2n+1)``
_PSEUDO: Final = rf"(?::nth-(?:last-)?(?:child|of-type)\([a-z0-9+\- ]+\)|:{_IDENT})"
_COMBINATOR: Final = r"(?: ?[>+~] ?| )"
# what the functional pseudo-classes take: compounds of tags, states and attributes, one level deep
_INNER_COMPOUND: Final = (
    rf"(?:(?:{_IDENT}|\*)(?:{_ATTRIBUTE}|{_PSEUDO})*|(?:{_ATTRIBUTE}|{_PSEUDO})+)"
)
_INNER_COMPLEX: Final = rf"{_INNER_COMPOUND}(?:{_COMBINATOR}{_INNER_COMPOUND})*"
_RELATIVE: Final = rf"(?:[>+~] ?)?{_INNER_COMPLEX}"
_FUNCTIONAL: Final = (
    rf"(?::(?:not|is|where)\({_INNER_COMPLEX}(?:, ?{_INNER_COMPLEX})*\)"
    rf"|:has\({_RELATIVE}(?:, ?{_RELATIVE})*\))"
)
_SIMPLE: Final = rf"(?:{_ATTRIBUTE}|{_FUNCTIONAL}|{_PSEUDO})"
_COMPOUND: Final = rf"(?:(?:{_IDENT}|\*){_SIMPLE}*|{_SIMPLE}+)"
# the vendor pseudo-elements which draw the parts of a range, a progress bar and a meter, and the
# buttons of the picker of a date input and of the clearing of a search, which no standard one
# reaches yet - a closed list, as written, so no other name with a leading ``-`` passes
_VENDOR_PSEUDO_ELEMENT: Final = (
    r"-webkit-slider-thumb|-webkit-slider-runnable-track"
    r"|-moz-range-thumb|-moz-range-track|-moz-range-progress"
    r"|-webkit-progress-bar|-webkit-progress-value|-moz-progress-bar"
    r"|-webkit-meter-bar|-webkit-meter-optimum-value|-webkit-meter-suboptimum-value"
    r"|-webkit-meter-even-less-good-value"
    r"|-webkit-calendar-picker-indicator|-webkit-search-cancel-button"
)
# what may follow the class in a selector - states, attributes and descendants of it, and a
# pseudo-element at the very end. The grammar is closed, so nothing opens a block, ends the rule
# or leaves a bracket open for the next rule. Classes and ids are refused - styles are classes
# named by a hash, which no selector could know
_SUFFIX: Final = re.compile(
    rf"{_SIMPLE}*(?:{_COMBINATOR}{_COMPOUND})*(?:::(?:{_IDENT}|{_VENDOR_PSEUDO_ELEMENT}))?"
)
_CUSTOM_PROPERTY: Final = re.compile(r"--[a-z][a-z0-9]*(?:-[a-z0-9]+)*")
_CONDITION: Final = re.compile(r"[A-Za-z0-9 ():,.\-<>=/]+")
_FORBIDDEN_VALUE: Final = re.compile(r"[{};<>\\@\x00-\x1f\x7f]|/\*|\*/")
# these load or run something: the stylesheet is declarations and nothing else
_FORBIDDEN_CALLS: Final = ("url(", "image(", "image-set(", "expression(", "src(", "element(")
_MAX_VALUE: Final = 512
_MAX_DECLARATIONS: Final = 128
_MAX_RULES: Final = 32
_MAX_SUFFIX: Final = 200
_MAX_CONDITION: Final = 200

type Declarations = Mapping[str, str | int | float]


def _balanced(text: str, /) -> bool:
    # read as CSS reads it: a bracket within a string is text, so `(")"` leaves `(` open -
    # backslashes are refused, a string ends at its next quote
    closing: Mapping[str, str] = {")": "(", "]": "["}
    opened: MutableSequence[str] = []
    quote: str | None = None
    for char in text:
        if quote is not None:
            if char == quote:
                quote = None

        elif char in "\"'":
            quote = char

        elif char in "([":
            opened.append(char)

        elif char in closing:
            if not opened or opened.pop() != closing[char]:
                return False

    return quote is None and not opened


def check_declaration(name: str, value: object, /) -> tuple[str, str]:
    """Check a CSS declaration and give it as written.

    A declaration which could end itself, open a block, load something or leave a quote or
    bracket open for what follows is refused, and so is a property which CSS does not have and a
    number given to a property which needs a unit.

    Parameters
    ----------
    name : str
        Property, such as ``background-color`` or a custom ``--size``.
    value : object
        Text, or a number - for custom properties, unitless properties such as ``opacity``, and
        ``0``.

    Returns
    -------
    tuple[str, str]
        The property and its value.

    Raises
    ------
    MarkupError
        When the name or the value is not allowed.
    """
    if not isinstance(name, str):  # pyright: ignore[reportUnnecessaryIsInstance]
        raise MarkupError(f"Style property {name!r} is not valid")

    # as the string itself - a subclass could compare, or hash, as anything it likes
    name = str.__str__(name)
    custom: bool = name.startswith("--")
    if custom and _CUSTOM_PROPERTY.fullmatch(name) is None:
        raise MarkupError(f"Style property {name!r} is not valid")

    if not custom and name not in PROPERTIES:
        raise MarkupError(f"Style property {name!r} is not a CSS property")

    text: str = (
        str.__str__(value).strip()
        if isinstance(value, str)
        else _number_text(name, value, unitless=custom or name in UNITLESS)
    )
    squeezed: str = text.lower().replace(" ", "")
    if (
        not text
        or len(text) > _MAX_VALUE
        or _FORBIDDEN_VALUE.search(text) is not None
        or any(call in squeezed for call in _FORBIDDEN_CALLS)
        or not _balanced(text)
    ):
        raise MarkupError(f"Style property {name!r} has a value which is not allowed")

    return name, text


def _number_text(name: str, value: object, /, *, unitless: bool) -> str:
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise MarkupError(f"Style property {name!r} takes text or a number")

    # as the number itself - a subclass could compare, or write itself, as anything it likes
    number: int | float = (
        float.__float__(value) if isinstance(value, float) else int.__index__(value)
    )
    if isinstance(number, float) and not isfinite(number):
        raise MarkupError(f"Style property {name!r} takes a finite number")

    if not unitless and number != 0:
        raise MarkupError(f"Style property {name!r} needs a unit - give it as text, like '1rem'")

    try:
        return repr(number)

    except ValueError:  # too many digits for the interpreter to write the number
        raise MarkupError(f"Style property {name!r} has a number out of range") from None


def _verified_declarations(value: Sequence[tuple[str, str]]) -> Sequence[tuple[str, str]]:
    if not value or len(value) > _MAX_DECLARATIONS:
        raise MarkupError("A rule takes between one and 128 declarations")

    return tuple(check_declaration(name, text) for name, text in value)


def _verified_suffix(value: str) -> str:
    # as the string itself - a subclass could write itself as anything it likes, after it is checked
    text: str = str.__str__(value)
    if len(text) > _MAX_SUFFIX or _SUFFIX.fullmatch(text) is None:
        raise MarkupError(f"Style selector {text!r} is not valid")

    return text


def _verified_condition(value: str | None) -> str | None:
    if value is None:
        return None

    text: str = str.__str__(value)
    if (
        not text.strip()
        or len(text) > _MAX_CONDITION
        or _CONDITION.fullmatch(text) is None
        or not _balanced(text)
        or any(call in text.lower().replace(" ", "") for call in _FORBIDDEN_CALLS)
    ):
        raise MarkupError(f"Media condition {text!r} is not valid")

    return text


class Rule(State):
    """Declarations which apply to a class in a state, possibly under a media condition.

    Parameters
    ----------
    declarations : Sequence[tuple[str, str]]
        Properties and values, in the order they are written.
    suffix : str
        What follows the class in the selector: ``":hover"``, ``"[disabled]"``, ``" > p"``.
    condition : str | None
        Media condition, such as ``"(max-width: 900px)"``. ``None`` for a rule which always applies.
    starting : bool
        Whether the rule gives the values an element starts its transitions from when it is first
        shown, written inside ``@starting-style``.
    """

    declarations: Annotated[Sequence[tuple[str, str]], Verifier(_verified_declarations)]
    suffix: Annotated[str, Verifier(_verified_suffix)] = ""
    condition: Annotated[str | None, Verifier(_verified_condition)] = None
    starting: bool = False

    def written(self, name: str, /) -> str:
        """The rule as CSS for a class.

        Parameters
        ----------
        name : str
            The name of the class, without the dot.

        Returns
        -------
        str
            ``.name<suffix>{prop:value;...}``, wrapped in ``@starting-style`` for a starting rule
            and then in ``@media`` when the rule has a condition.
        """
        body: str = ";".join(f"{prop}:{value}" for prop, value in self.declarations)
        rule: str = f".{name}{self.suffix}{{{body}}}"
        if self.starting:
            rule = f"@starting-style{{{rule}}}"

        return f"@media {self.condition}{{{rule}}}" if self.condition is not None else rule


def _verified_rules(value: Sequence[Rule]) -> Sequence[Rule]:
    if not value or len(value) > _MAX_RULES:
        raise MarkupError("A style takes between one and 32 rules")

    if not all(isinstance(rule, Rule) for rule in value):  # pyright: ignore[reportUnnecessaryIsInstance]
        raise MarkupError("A style is made of rules")

    return tuple(value)


@lru_cache(maxsize=4096)
def _style_name(style: Style, /) -> str:
    # asked for by every element which carries the style, so hashed once per style
    content: str = "\n".join(rule.written("") for rule in style.rules)
    return "pv-" + sha256(content.encode()).hexdigest()[:16]


@lru_cache(maxsize=4096)
def _style_css(style: Style, /) -> str:
    name: str = style.name
    return "".join(rule.written(name) for rule in style.rules)


class Style(State):
    """A set of rules for one class, named by what it holds so that equal styles are one.

    Made by ``htmx.style`` and given to an element as ``css=``. Built directly it is held to the
    same checks.

    Parameters
    ----------
    rules : Sequence[Rule]
        The rules, in the order they are written.
    """

    rules: Annotated[Sequence[Rule], Verifier(_verified_rules)]

    @property
    def name(self) -> str:
        """The class which carries the style, derived from its content."""
        return _style_name(self)

    @property
    def css(self) -> str:
        """The style as CSS - every rule of it written for the class of ``name``.

        Returns
        -------
        str
            The rules one after another, derived from the content and cached per style.
        """
        return _style_css(self)

    def __str__(self) -> str:
        return self.name


def define_style(
    declarations: Declarations | None = None,
    /,
    *,
    when: Mapping[str, Declarations] | None = None,
    media: Mapping[str, Declarations] | None = None,
    starting: Mapping[str, Declarations] | None = None,
    **properties: Unpack[StyleProperties],
) -> Style:
    """Define a style.

    Parameters
    ----------
    declarations : Mapping[str, str | int | float] | None
        Properties which cannot be written as keywords, such as custom properties
        (``{"--size": "2rem"}``). Names as in CSS.
    when : Mapping[str, Mapping[str, str | int | float]] | None
        Declarations by what follows the class in the selector: ``":hover"``, ``"[disabled]"``,
        ``" > :last-child"``, ``":not([open])"``, ``"::before"``, and of the vendor
        pseudo-elements only those of a range, a progress bar, a meter, a date input and a search
        (``"::-webkit-slider-thumb"``, ``"::-webkit-slider-runnable-track"``,
        ``"::-moz-range-thumb"``, ``"::-moz-range-track"``, ``"::-moz-range-progress"``,
        ``"::-webkit-progress-bar"``, ``"::-webkit-progress-value"``, ``"::-moz-progress-bar"``,
        ``"::-webkit-meter-bar"``, ``"::-webkit-meter-optimum-value"``,
        ``"::-webkit-meter-suboptimum-value"``, ``"::-webkit-meter-even-less-good-value"``,
        ``"::-webkit-calendar-picker-indicator"``, ``"::-webkit-search-cancel-button"``).
        Names as in CSS.
    media : Mapping[str, Mapping[str, str | int | float]] | None
        Declarations by media condition, such as ``"(max-width: 900px)"``. Names as in CSS.
    starting : Mapping[str, Mapping[str, str | int | float]] | None
        The values a newly shown element starts its transitions from, written inside
        ``@starting-style``. Keyed by what follows the class in the selector, as ``when`` is, with
        ``""`` for the class itself: ``{"[open]": {"opacity": 0}}`` makes an element fade in when
        it opens. These rules are written last: ``@starting-style`` adds no specificity, so an
        earlier rule of the same specificity would override them. Names as in CSS.
    **properties : Unpack[StyleProperties]
        Properties, with underscores for hyphens and a trailing underscore for Python keywords:
        ``background_color="red"``, ``continue_="auto"``. Values may use the design tokens,
        ``var(--pv-accent)``, and nothing which loads or runs anything. Numbers only where CSS
        reads them without a unit (``opacity``, ``z-index``...) and ``0``.

    Returns
    -------
    Style
        The style, to be given to an element as ``css=``.

    Raises
    ------
    MarkupError
        When there is nothing to declare, a property is not a CSS property or is given twice -
        in ``declarations`` and as a keyword, by the name CSS writes - a number needs a unit, or a
        value, selector or condition is not allowed.
    """
    given: Mapping[str, object] = _mapping(declarations, what="declarations")
    keywords: MutableMapping[str, object] = {}
    for keyword, value in properties.items():
        # compared as written, so ``font_size=`` meets ``{"font-size": ...}`` - one would be lost
        name: str = keyword.removesuffix("_").replace("_", "-")
        if name in given or name in keywords:
            raise MarkupError(f"Style property {name!r} is given twice")

        keywords[name] = value

    base: Mapping[str, object] = {**given, **keywords}
    states: Mapping[str, object] = _keyed_by_text(when, what="when")
    conditions: Mapping[str, object] = _keyed_by_text(media, what="media")
    initial: Mapping[str, object] = _keyed_by_text(starting, what="starting")
    if any(not condition.strip() for condition in conditions):
        raise MarkupError("A media condition cannot be empty - give the declarations directly")

    return make(
        Style,
        rules=(
            *([make(Rule, declarations=_pairs(base))] if base else []),
            *(
                make(Rule, declarations=_pairs(_mapping(state, what=suffix)), suffix=suffix)
                for suffix, state in states.items()
            ),
            *(
                make(
                    Rule,
                    declarations=_pairs(_mapping(overrides, what=condition)),
                    condition=condition,
                )
                for condition, overrides in conditions.items()
            ),
            *(
                make(
                    Rule,
                    declarations=_pairs(_mapping(values, what=suffix)),
                    suffix=suffix,
                    starting=True,
                )
                for suffix, values in initial.items()
            ),
        ),
    )


def _mapping(given: object, /, *, what: str) -> Mapping[str, object]:
    if given is None:
        return {}

    if not isinstance(given, Mapping):
        raise MarkupError(f"{what} takes a mapping of properties to values")

    return cast("Mapping[str, object]", given)


def _keyed_by_text(given: object, /, *, what: str) -> Mapping[str, object]:
    mapping: Mapping[str, object] = _mapping(given, what=what)
    if not all(isinstance(key, str) for key in mapping):  # pyright: ignore[reportUnnecessaryIsInstance]
        raise MarkupError(f"{what} takes text for its keys")

    return mapping


def _pairs(given: Mapping[str, object], /) -> Sequence[tuple[str, str]]:
    return tuple(check_declaration(name, value) for name, value in given.items())


def _verified_styles(value: Sequence[Style]) -> Sequence[Style]:
    # equal styles are declared once, the first where it stands - however the styles are given.
    # A style is named by what it holds, which its closed grammar writes one way only: equal
    # styles, and only they, share a name - so they are told apart as values, without their names,
    # and styles with no equal among them are taken as they are
    if len(set(value)) == len(value):
        return value

    return tuple(dict.fromkeys(value))


class Styles(State):
    """The styles an application serves as its stylesheet, kept in its context.

    The content security policy of the pages allows no inline styles, so the styles used by
    pages are declared here and served as part of the one stylesheet of the pages. A style which is
    not declared is missing from the page, so each set of views exposes the styles it uses for the
    application to declare.

    Parameters
    ----------
    styles : Sequence[Style]
        Declared styles, written out in this order - when styles which set the same property are
        combined, the later one wins. Equal styles are declared once, where the first of them
        stands.
    """

    styles: Annotated[Sequence[Style], Verifier(_verified_styles)] = ()

    @classmethod
    def of(cls, *styles: Style | Iterable[Style]) -> Self:
        """Declare styles, given one by one or in groups. Equal styles are declared once."""
        return cls(
            styles=tuple(
                style for item in styles for style in ((item,) if isinstance(item, Style) else item)
            )
        )

    def merged(self, *others: Styles) -> Self:
        """Declarations of this and of the others, as one.

        Parameters
        ----------
        *others : Styles
            Declarations to add to these.

        Returns
        -------
        Styles
            A new declaration holding every style once, in the order they are met.
        """
        return type(self).of(self.styles, *(other.styles for other in others))

    def stylesheet(self) -> str:
        """All declared styles as CSS.

        Returns
        -------
        str
            The CSS of each style on its own line, in the order they were declared.
        """
        return "".join(f"{style.css}\n" for style in self.styles)
