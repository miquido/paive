import json
import re
import unicodedata
from array import array
from collections import UserString
from collections.abc import Iterable, Iterator, Mapping, MutableSequence, Sequence
from typing import Final, NoReturn, cast

from paive.markup._errors import MarkupError

__all__ = (
    "MAX_GRAMMAR_LENGTH",
    "MAX_JSON_DEPTH",
    "MAX_LIST_LENGTH",
    "MAX_URL_LENGTH",
    "NOT_SEQUENCES",
    "JsonValue",
    "check_header",
    "check_identifier",
    "check_json_depth",
    "check_length",
    "check_text",
    "check_token",
    "compact_json",
    "has_hidden_characters",
    "htmx_object",
    "is_json_sequence",
    "parsed_json",
    "readable_json",
    "scrubbed",
    "verified_children",
)

# longest values of attributes which are read by a grammar, which keeps a hostile one from taking
# long to refuse. Nothing sensible comes near them
MAX_GRAMMAR_LENGTH: Final = 2048
MAX_URL_LENGTH: Final = 8192
# longest list of tokens or of addresses, all of them together - each address held to the above
MAX_LIST_LENGTH: Final = 8192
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
# sequences which are not sequences of values (of JSON, of children): text is one value, bytes and
# text which is not a ``str`` are refused
NOT_SEQUENCES: Final = (str, bytes, bytearray, memoryview, UserString)
# the type codes of an ``array`` of characters, which is text and not a sequence of values
_TEXT_TYPECODES: Final = frozenset({"u", "w"})


def check_length(value: str, limit: int, /, *, what: str) -> str:
    """Refuse a value which is longer than anything sensible."""
    if len(value) > limit:
        raise MarkupError(f"{what} is longer than {limit} characters")

    return value


def check_json_depth(value: object, /, *, what: str) -> None:
    """Refuse parsed JSON which nests deeper than ``MAX_JSON_DEPTH``.

    Held to the text which was written and parsed, never to the value it was written from: a
    container may read differently each time it is read. Walked without recursion and stopped at
    the limit.

    Raises
    ------
    MarkupError
        When the value nests too deeply.
    """
    # what is being read, one iterator per level - the first a level of its own around the value,
    # so the length of the stack is the level of a container found in the last of them
    stack: MutableSequence[Iterator[object]] = [iter((value,))]
    while stack:
        for item in stack[-1]:
            # parsed JSON holds only these two containers
            nested: Iterable[object]
            if isinstance(item, dict):
                nested = cast("Mapping[object, object]", item).values()

            elif isinstance(item, list):
                nested = cast("Sequence[object]", item)

            else:
                continue

            if len(stack) > MAX_JSON_DEPTH:
                raise MarkupError(f"{what} is nested too deeply")

            stack.append(iter(nested))
            break  # into the container - the one around it is read on once it is done

        else:
            stack.pop()


def is_json_sequence(value: object, /) -> bool:
    """Whether a value is a sequence of JSON values, which is written as an array.

    Text is one value, not a sequence: a ``str``, and text of another type (a ``UserString``, an
    ``array`` of characters), which is no JSON value. Bytes are a sequence of numbers, not of JSON.
    """
    return (
        isinstance(value, Sequence)
        and not isinstance(value, NOT_SEQUENCES)
        and not (isinstance(value, array) and value.typecode in _TEXT_TYPECODES)
    )


def _json_default(value: object, /) -> object:
    # what ``json`` writes of a ``JsonValue`` it has no form for: ``JsonValue`` takes any mapping
    # and sequence - a ``MappingProxyType``, a ``range`` - which ``json`` writes only as a ``dict``
    # and a ``list``. Anything else is refused with ``TypeError``, as ``json`` refuses it
    if isinstance(value, Mapping):
        return dict(cast("Mapping[object, object]", value))

    if is_json_sequence(value):
        return list(cast("Sequence[object]", value))

    # in the words of ``json``
    raise TypeError(f"Object of type {type(value).__name__} is not JSON serializable")


def _written_json(
    value: object,
    /,
    *,
    what: str,
    indent: int | None,
    separators: tuple[str, str],
    ensure_ascii: bool,
) -> str:
    try:
        return json.dumps(
            value,
            indent=indent,
            separators=separators,
            ensure_ascii=ensure_ascii,
            allow_nan=False,
            default=_json_default,
        )

    # TypeError: no JSON value; ValueError: NaN, an infinity, what holds itself, an integer too
    # long to write; RecursionError: too deep for json, however a hostile container reads
    except (TypeError, ValueError, RecursionError) as exc:
        raise MarkupError(f"{what} is not JSON: {exc}") from exc


def compact_json(value: object, /, *, what: str) -> str:
    """The JSON text of a ``JsonValue`` for markup: on one line, without spaces, ASCII only.

    Every character beyond ASCII is escaped - a lone surrogate in data is written as its escape,
    never refused. Any mapping and sequence is written as an object and an array. ``NaN`` and the
    infinities, which browsers do not read, are refused. The depth is not limited here - the sites
    which hold JSON to ``MAX_JSON_DEPTH`` check what was written - but a value too deep for
    ``json``, or which holds itself, is refused, never a ``RecursionError``.

    Raises
    ------
    MarkupError
        When the value is not JSON, or ``json`` cannot write it.
    """
    return _written_json(value, what=what, indent=None, separators=(",", ":"), ensure_ascii=True)


def readable_json(value: object, /, *, what: str) -> str:
    """The JSON text of a ``JsonValue`` to be read: indented by two, text beyond ASCII as it is.

    Written as ``compact_json`` writes it otherwise, with the same refusals and no limit of depth.

    Raises
    ------
    MarkupError
        When the value is not JSON, or ``json`` cannot write it.
    """
    return _written_json(value, what=what, indent=2, separators=(",", ": "), ensure_ascii=False)


def _refused_constant(name: str) -> NoReturn:
    raise ValueError(f"{name} is not valid JSON")


def parsed_json(text: str, /) -> JsonValue:
    """JSON read as browsers read it: ``NaN`` and ``Infinity``, which Python reads besides, refused.

    Raises ``ValueError`` for text which is not JSON, as ``json.loads`` does.
    """
    return json.loads(text, parse_constant=_refused_constant)


def htmx_object(text: str, /, *, what: str) -> Mapping[str, object]:
    """The JSON object of an htmx attribute, setting or header, read as htmx reads it.

    htmx parses the text as JSON only when it starts with ``{`` - anything else, leading whitespace
    too, it reads as ``name:value`` pairs - and with ``JSON.parse``, which has no ``NaN``. It runs
    the value as code only when it starts as code, which an object never does: the text inside it
    is data, never run.
    """
    if not text.startswith("{"):
        raise MarkupError(f"{what} takes a JSON object, starting with {{")

    try:
        parsed: object = parsed_json(text)

    except (ValueError, RecursionError) as exc:
        raise MarkupError(f"{what} is not valid JSON") from exc

    if not isinstance(parsed, dict):
        raise MarkupError(f"{what} takes a JSON object")

    check_json_depth(parsed, what=what)
    return cast("Mapping[str, object]", parsed)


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


def check_identifier(value: str, *, what: str = "Identifier") -> str:
    """Refuse an empty identifier, or one with whitespace and markup characters."""
    return check_token(value, what=what)
