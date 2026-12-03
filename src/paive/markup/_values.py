import re
import unicodedata
from collections.abc import Mapping, MutableSequence, Sequence
from typing import Final

from paive.markup._errors import MarkupError

__all__ = (
    "MAX_GRAMMAR_LENGTH",
    "MAX_JSON_DEPTH",
    "MAX_URL_LENGTH",
    "JsonValue",
    "check_header",
    "check_identifier",
    "check_length",
    "check_text",
    "check_token",
    "check_unicode_range",
    "has_hidden_characters",
    "json_depth",
    "scrubbed",
    "verified_children",
)

# longest values of attributes which are read by a grammar, which keeps a hostile one from taking
# long to refuse. Nothing sensible comes near them
MAX_GRAMMAR_LENGTH: Final = 2048
MAX_URL_LENGTH: Final = 8192
MAX_JSON_DEPTH: Final = 64

type JsonValue = str | int | float | bool | Sequence[JsonValue] | Mapping[str, JsonValue] | None

# C0 controls other than tab, line feed and carriage return, and DEL
_FORBIDDEN: Final = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_UNENCODABLE: Final = re.compile("[\ud800-\udfff]")  # lone surrogates
_IDENTIFIER: Final = re.compile(r"[^\s\"'`<>=&]+")
_HEADER_NAME: Final = re.compile(r"[A-Za-z0-9\-]+")
# controls, format characters (bidirectional controls, zero width), separators, private and
# unassigned characters: invisible or misleading in what is meant to be read as a name or address
_HIDDEN: Final = frozenset({"Cc", "Cf", "Co", "Cs", "Zl", "Zp", "Zs"})
# the joiners which scripts and emoji sequences are written with, the rest of the format
# characters (bidirectional controls, zero width spaces) only mislead
_JOINERS: Final = frozenset({"\u200c", "\u200d"})


def check_length(value: str, limit: int, /, *, what: str) -> str:
    """Refuse a value which is longer than anything sensible."""
    if len(value) > limit:
        raise MarkupError(f"{what} is longer than {limit} characters")

    return value


def json_depth(value: object, /) -> int:
    """How deeply a JSON value nests, counted without recursion."""
    deepest: int = 0
    stack: MutableSequence[tuple[object, int]] = [(value, 1)]
    while stack:
        current, level = stack.pop()
        if isinstance(current, Mapping):
            deepest = max(deepest, level)
            stack.extend((child, level + 1) for child in current.values())  # pyright: ignore[reportUnknownVariableType, reportUnknownArgumentType]

        elif isinstance(current, list | tuple):
            deepest = max(deepest, level)
            stack.extend((child, level + 1) for child in current)  # pyright: ignore[reportUnknownVariableType, reportUnknownArgumentType]

    return deepest


def has_hidden_characters(value: str, /) -> bool:
    """Whether the text holds characters which cannot be seen, or change how text reads."""
    return not value.isascii() and any(
        unicodedata.category(char) in _HIDDEN and char not in _JOINERS for char in value
    )


def check_header(name: str, value: str, /) -> tuple[str, str]:
    """Accept a header which cannot be used to inject others."""
    if _HEADER_NAME.fullmatch(name) is None:
        raise MarkupError(f"Header name {name!r} is not valid")

    if "\r" in value or "\n" in value or "\x00" in value:
        raise MarkupError(f"Header {name} contains line breaks")

    try:
        value.encode("latin-1")

    except UnicodeEncodeError:
        raise MarkupError(f"Header {name} holds characters which headers cannot carry") from None

    return name, check_text(value, what=f"Header {name}")


def scrubbed(value: str, /) -> str:
    """Text of the page with what cannot be shown replaced by U+FFFD.

    Content comes from outside - telemetry, users, stores - and one control character or lone
    surrogate in it must not take the whole page down. Names, tokens and addresses are refused
    instead (``check_text``) - they are written by code, not read from data.
    """
    return _UNENCODABLE.sub("\ufffd", _FORBIDDEN.sub("\ufffd", value))


def verified_children[Item](value: Sequence[Item]) -> Sequence[Item]:
    """The children of an element: a boolean refused, text scrubbed."""
    for child in value:
        if isinstance(child, bool):
            raise MarkupError("A boolean is not a valid child")

    # text is content, which comes from outside - what cannot be shown is replaced
    return tuple(scrubbed(child) if isinstance(child, str) else child for child in value)


def check_text(value: str, /, *, what: str = "Text") -> str:
    """Refuse control characters and text which cannot be encoded."""
    if _FORBIDDEN.search(value) is not None:
        raise MarkupError(f"{what} contains control characters")

    if _UNENCODABLE.search(value) is not None:
        raise MarkupError(f"{what} is not valid unicode")

    return value


def check_token(value: str, /, *, what: str = "Token") -> str:
    """Refuse a token which could end an attribute value, or be read as several tokens."""
    if _IDENTIFIER.fullmatch(value) is None:
        raise MarkupError(f"{what} {value!r} is empty or contains whitespace or markup characters")

    if has_hidden_characters(value):
        raise MarkupError(f"{what} contains invisible characters")

    return check_text(value, what=what)


# one range of a ``unicode-range`` descriptor: code points, a span of them or a wildcard
_UNICODE_RANGE_ITEM: Final = r"U\+(?:[0-9A-F]{1,6}(?:-[0-9A-F]{1,6})?|[0-9A-F]{0,5}\?{1,6})"
_UNICODE_RANGE: Final = re.compile(rf"{_UNICODE_RANGE_ITEM}(?:, ?{_UNICODE_RANGE_ITEM})*")


def check_unicode_range(value: str) -> str:
    """Accept the value of a ``unicode-range`` descriptor - written into a stylesheet as it is."""
    if _UNICODE_RANGE.fullmatch(value) is None:
        raise ValueError(f"Not a unicode-range: {value!r}")

    return value


def check_identifier(value: str, /, *, what: str = "Identifier") -> str:
    """Refuse an empty identifier, or one with whitespace and markup characters."""
    return check_token(value, what=what)
