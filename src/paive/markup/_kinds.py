import math
import re
from collections.abc import Mapping, MutableSequence, Sequence
from functools import lru_cache
from typing import Final, Literal, cast, override

from haiway import State

from paive.markup._errors import MarkupError
from paive.markup._htmx_values import (
    HISTORY_SWITCHES,
    SWAP_STYLES,
    Poll,
    Swap,
    Trigger,
    check_confirm,
    check_event,
    check_headers_json,
    check_history_url,
    check_hx_config,
    check_select_oob,
    check_selector,
    check_swap,
    check_sync,
    check_trigger,
    triggers_text,
)
from paive.markup._urls import UrlPolicy, check_url
from paive.markup._values import (
    MAX_LIST_LENGTH,
    MAX_URL_LENGTH,
    check_length,
    check_text,
    check_token,
    compact_json,
    htmx_object,
    scrubbed,
)

__all__ = (
    "Boolean",
    "Choice",
    "Confirm",
    "Content",
    "EventKind",
    "Flag",
    "HistoryUrlKind",
    "HxConfig",
    "HxHeaders",
    "Identifier",
    "Ids",
    "ImageSet",
    "Integer",
    "Json",
    "KeptTokens",
    "Kind",
    "Number",
    "OobSwap",
    "SelectOob",
    "Selector",
    "SwapKind",
    "Switch",
    "SyncKind",
    "Text",
    "Tokens",
    "TriggerKind",
    "Url",
    "UrlList",
    "Value",
)

# 18 digits fit any integer which is a sensible attribute, and a huge one is no integer to a browser
_INTEGER: Final = re.compile(r"-?[0-9]{1,18}")
_NUMBER: Final = re.compile(r"-?[0-9]+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?")
_PAIR: Final = 2
_ASCII_WHITESPACE: Final = re.compile(r"[ \t\n\r\f]+")
_DESCRIPTOR: Final = re.compile(r"(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)[xw]")


def _words(text: str, /) -> Sequence[str]:
    # only the whitespace of HTML separates tokens, anything else is part of one and refused
    return [word for word in _ASCII_WHITESPACE.split(text) if word]


def _as_str(value: object, what: str) -> str:
    if not isinstance(value, str):
        raise MarkupError(f"{what} takes text, got {type(value).__name__}")

    return str.__str__(value)  # as the string itself, not what a subclass makes of it


# the classes of a page are few and written on many elements: each short text is checked once.
# Only what passed is remembered - a refusal raises, which the cache does not keep
_REMEMBERED_TOKENS_LENGTH: Final = 256


@lru_cache(maxsize=4096)
def _open_tokens(text: str, what: str, /) -> str:
    return _checked_tokens(text, None, what=what)


class Kind(State):
    """What an attribute holds, which decides how its value is written and checked.

    ``format`` only turns the value given in Python into the text of the attribute. ``check``
    is the one place that verifies the text, run when an element is built - so a value given as
    text by a node built directly is held to the same rules as one given through an element
    function. ``annotation`` is the type the generated element functions declare for the value,
    so what the type checker accepts is written next to what the runtime does.
    """

    def format(self, value: object, /, *, what: str) -> str | Literal[True] | None:
        """Write the value as the text of the attribute, ``True`` for a bare attribute."""
        return _as_str(value, what)

    def check(self, text: str, /, *, what: str) -> str:
        """Verify the text of the attribute."""
        raise NotImplementedError

    def annotation(self) -> str:
        """The static type of the value in an element function, as the source text of it."""
        return "str"

    def is_boolean(self) -> bool:
        """Whether the attribute is written bare, without a value."""
        return False

    def accepts_false(self) -> bool:
        """Whether ``False`` is a value of the attribute - otherwise it leaves it out."""
        return False


class Boolean(Kind):
    """Attribute which is either present or absent."""

    @override
    def annotation(self) -> str:
        return "bool"

    @override
    def format(self, value: object, /, *, what: str) -> str | Literal[True] | None:
        if value is True:
            return True

        if value is False or value is None:
            return None

        raise MarkupError(f"{what} takes a boolean, got {type(value).__name__}")

    @override
    def check(self, text: str, /, *, what: str) -> str:
        raise MarkupError(f"{what} is a boolean attribute and takes no value")

    @override
    def is_boolean(self) -> bool:
        return True


class Flag(Kind):
    """Attribute which can be bare, or hold one of the values it has - or any text, with none.

    Parameters
    ----------
    values : Sequence[str] | None
        The values the attribute takes besides being bare. ``None`` is an open set: any text.
    """

    @override
    def annotation(self) -> str:
        if self.values is None:
            return "bool | str"

        return "bool | Literal[" + ", ".join(repr(value) for value in self.values) + "]"

    values: Sequence[str] | None = None

    @override
    def format(self, value: object, /, *, what: str) -> str | Literal[True] | None:
        if value is True:
            return True

        if value is False or value is None:
            return None

        return _as_str(value, what)

    @override
    def check(self, text: str, /, *, what: str) -> str:
        check_text(text, what=what)
        if text and self.values is not None and text not in self.values:
            raise MarkupError(f"{what} takes one of {', '.join(self.values)}, got {text!r}")

        return text

    @override
    def is_boolean(self) -> bool:
        return True


class Value(Kind):
    """Text, or a number written as text - the value of a field, its limits and its step."""

    @override
    def annotation(self) -> str:
        return "str | int | float"

    @override
    def format(self, value: object, /, *, what: str) -> str | Literal[True] | None:
        if isinstance(value, bool):
            raise MarkupError(f"{what} takes text or a number, got a boolean")

        if isinstance(value, int):
            try:
                return int.__repr__(value)

            except ValueError:  # too many digits for the interpreter to write the number
                raise MarkupError(f"{what} is out of range") from None

        if isinstance(value, float):
            if not math.isfinite(value):
                raise MarkupError(f"{what} takes a finite number")

            return float.__repr__(value)

        return _as_str(value, what)

    @override
    def check(self, text: str, /, *, what: str) -> str:
        return scrubbed(text)


class Content(Kind):
    """Text which people read - names, labels, titles, often of data. What cannot be shown is
    replaced, as in the text of a page."""

    @override
    def check(self, text: str, /, *, what: str) -> str:
        return scrubbed(text)


class Text(Kind):
    """Free text."""

    @override
    def check(self, text: str, /, *, what: str) -> str:
        return check_text(text, what=what)


class Integer(Kind):
    """Whole number, optionally within a range."""

    @override
    def annotation(self) -> str:
        return "int"

    minimum: int | None = None
    maximum: int | None = None

    @override
    def format(self, value: object, /, *, what: str) -> str | Literal[True] | None:
        if isinstance(value, bool) or not isinstance(value, int):
            raise MarkupError(f"{what} takes an integer, got {type(value).__name__}")

        try:
            text: str = int.__repr__(value)

        except ValueError:  # too many digits for the interpreter to write the number
            raise MarkupError(f"{what} is out of range") from None

        return text

    @override
    def check(self, text: str, /, *, what: str) -> str:
        if _INTEGER.fullmatch(text) is None:
            raise MarkupError(f"{what} takes an integer")

        number: int = int(text)
        if (self.minimum is not None and number < self.minimum) or (
            self.maximum is not None and number > self.maximum
        ):
            raise MarkupError(f"{what} is out of range")

        return text


class Number(Kind):
    """Finite number."""

    @override
    def annotation(self) -> str:
        return "int | float"

    @override
    def format(self, value: object, /, *, what: str) -> str | Literal[True] | None:
        if isinstance(value, bool) or not isinstance(value, int | float):
            raise MarkupError(f"{what} takes a number, got {type(value).__name__}")

        if isinstance(value, float) and not math.isfinite(value):
            raise MarkupError(f"{what} takes a finite number")

        try:
            # as the number it is - an enumeration of numbers would write its own name
            text: str = int.__repr__(value) if isinstance(value, int) else float.__repr__(value)

        except ValueError:  # too many digits for the interpreter to write the number
            raise MarkupError(f"{what} is out of range") from None

        return text

    @override
    def check(self, text: str, /, *, what: str) -> str:
        if _NUMBER.fullmatch(text) is None:
            raise MarkupError(f"{what} takes a number")

        return text


class Choice(Kind):
    """One of a closed set of values, where ``True`` and ``False`` stand for the text."""

    @override
    def annotation(self) -> str:
        literal: str = "Literal[" + ", ".join(repr(value) for value in self.values) + "]"
        # true and false are written for a boolean as well
        return f"bool | {literal}" if self.accepts_false() else literal

    values: Sequence[str]

    @override
    def format(self, value: object, /, *, what: str) -> str | Literal[True] | None:
        if isinstance(value, bool) and self.accepts_false():
            return "true" if value else "false"

        return super().format(value, what=what)

    @override
    def accepts_false(self) -> bool:
        return "true" in self.values and "false" in self.values

    @override
    def check(self, text: str, /, *, what: str) -> str:
        if text not in self.values:
            raise MarkupError(f"{what} takes one of {', '.join(self.values)}, got {text!r}")

        return text


class Tokens(Kind):
    """Space separated tokens, restricted to a set when it is closed.

    Parameters
    ----------
    values : Sequence[str] | None
        The tokens which are allowed. ``None`` is an open set: any token.
    """

    @override
    def annotation(self) -> str:
        if self.values is None:
            return "str | Sequence[str | Literal[False] | None]"

        literal: str = "Literal[" + ", ".join(repr(value) for value in self.values) + "]"
        return f"{literal} | Sequence[{literal}]"

    values: Sequence[str] | None = None

    @override
    def format(self, value: object, /, *, what: str) -> str | Literal[True] | None:
        tokens: MutableSequence[str] = []
        if isinstance(value, str):
            tokens.extend(_words(value))

        elif isinstance(value, Sequence):
            items: Sequence[object] = value  # pyright: ignore[reportUnknownVariableType]
            for item in items:
                if item is None or item is False:  # as in class_=["a", flag and "b"]
                    continue

                if not isinstance(item, str):
                    raise MarkupError(f"{what} takes text or a sequence of text")

                tokens.extend(_words(item))

        else:
            raise MarkupError(f"{what} takes text or a sequence of text")

        return " ".join(tokens) or None

    @override
    def check(self, text: str, /, *, what: str) -> str:
        if self.values is None and len(text) <= _REMEMBERED_TOKENS_LENGTH:
            return _open_tokens(text, what)

        return _checked_tokens(text, self.values, what=what)


def _checked_tokens(text: str, values: Sequence[str] | None, /, *, what: str) -> str:
    # the tokens of ``Tokens`` and ``KeptTokens``, each held to the set when it is closed
    check_length(text, MAX_LIST_LENGTH, what=what)
    for token in text.split(" "):
        check_token(token, what=what)
        if values is not None and token not in values:
            raise MarkupError(f"{what} does not take {token!r}")

    return text


class KeptTokens(Kind):
    """Tokens of a closed set, for an attribute which means something with none of them: no
    tokens are written as the attribute empty, never left out - as ``sandbox``, which empty
    allows nothing and left out everything.

    Written and checked as ``Tokens`` of the same values, besides being empty.

    Parameters
    ----------
    values : Sequence[str]
        The tokens which are allowed.
    """

    values: Sequence[str]

    @override
    def annotation(self) -> str:
        return Tokens(values=self.values).annotation()

    @override
    def format(self, value: object, /, *, what: str) -> str | Literal[True] | None:
        # tokens are written alike whatever set they are of - only checking reads the set
        written: str | Literal[True] | None = _OPEN_TOKENS.format(value, what=what)
        return "" if written is None else written

    @override
    def check(self, text: str, /, *, what: str) -> str:
        return _checked_tokens(text, self.values, what=what) if text else text


# an open set of tokens, which the kinds made of it hand their work to
_OPEN_TOKENS: Final = Tokens()


class Ids(Kind):
    """Space separated identifiers, as in ``for`` and ``aria-controls``.

    Written and checked as any open set of tokens, but offered to the type checker as text or
    identifiers only - what ``class`` takes besides (``None`` and ``False`` in a sequence) is no
    use here.
    """

    @override
    def annotation(self) -> str:
        return "str | Sequence[str]"

    @override
    def format(self, value: object, /, *, what: str) -> str | Literal[True] | None:
        return _OPEN_TOKENS.format(value, what=what)

    @override
    def check(self, text: str, /, *, what: str) -> str:
        return _OPEN_TOKENS.check(text, what=what)


class Identifier(Kind):
    """A single identifier, such as an id or a name."""

    @override
    def check(self, text: str, /, *, what: str) -> str:
        return check_token(text, what=what)


class Url(Kind):
    """A URL held to the rules of a policy."""

    policy: UrlPolicy

    @override
    def check(self, text: str, /, *, what: str) -> str:
        return check_url(text, self.policy, what=what)


class UrlList(Kind):
    """Space separated URLs, as in ``ping``."""

    @override
    def annotation(self) -> str:
        return "str | Sequence[str]"

    policy: UrlPolicy

    @override
    def format(self, value: object, /, *, what: str) -> str | Literal[True] | None:
        if isinstance(value, str):
            return value

        if not isinstance(value, Sequence):
            raise MarkupError(f"{what} takes a sequence of URLs")

        urls: Sequence[object] = value  # pyright: ignore[reportUnknownVariableType]
        checked: MutableSequence[str] = []
        for item in urls:
            # each on its own - one with a space in it would otherwise read as two
            checked.append(check_url(_as_str(item, what), self.policy, what=what))

        return " ".join(checked) or None

    @override
    def check(self, text: str, /, *, what: str) -> str:
        check_length(text, MAX_LIST_LENGTH, what=what)
        for url in text.split(" "):
            check_url(url, self.policy, what=what)

        return text


# one candidate of srcset, after the commas and whitespace before it: the address without its
# trailing commas, and the descriptor before the next comma
_SRCSET_SEPARATORS: Final = " \t\n\f\r,"
_SRCSET_URL: Final = re.compile(r"[^\s,](?:\S*[^\s,])?")
_SRCSET_CANDIDATE: Final = re.compile(r"[\s,]*([^\s,](?:\S*[^\s,])?)(?:,+|\s+([^,]*?)\s*(?:,|$)|$)")


class ImageSet(Kind):
    """Candidates of ``srcset``, each a URL with a width or density descriptor."""

    @override
    def annotation(self) -> str:
        return "Sequence[str | tuple[str, str]]"

    @override
    def format(self, value: object, /, *, what: str) -> str | Literal[True] | None:
        if isinstance(value, str):
            return value

        if not isinstance(value, Sequence):
            raise MarkupError(f"{what} takes a sequence of (url, descriptor) pairs")

        candidates: MutableSequence[str] = []
        for candidate in value:  # pyright: ignore[reportUnknownVariableType]
            if isinstance(candidate, str):
                candidates.append(candidate)  # a bare address is the one for the plain density

            elif isinstance(candidate, tuple) and len(candidate) == _PAIR:  # pyright: ignore[reportUnknownArgumentType]
                # an address read back as written: not ending in a comma, without whitespace
                if _SRCSET_URL.fullmatch(str(candidate[0])) is None:  # pyright: ignore[reportUnknownArgumentType]
                    # the attribute named, not the address - which may carry what is not to be shown
                    raise MarkupError(
                        f"{what} has an address which ends in a comma or holds whitespace"
                    )

                candidates.append(f"{candidate[0]} {candidate[1]}")

            else:
                raise MarkupError(f"{what} takes addresses, or (url, descriptor) pairs")

        return ", ".join(candidates) or None

    @override
    def check(self, text: str, /, *, what: str) -> str:
        check_length(text, 8 * MAX_URL_LENGTH, what=what)
        # read as browsers read it (WHATWG srcset): an address is everything up to whitespace -
        # commas inside it are its own, as in data: images - commas ending it end the candidate,
        # otherwise its descriptor runs up to the next comma
        position: int = 0
        while text[position:].strip(_SRCSET_SEPARATORS):
            candidate = _SRCSET_CANDIDATE.match(text, position)
            if candidate is None:
                raise MarkupError(f"{what} is not a list of URLs with descriptors")

            url, descriptor = candidate.groups()
            if descriptor and _DESCRIPTOR.fullmatch(descriptor) is None:
                # the attribute named, not the descriptor - the text after a space in an address
                # is read as one, and may carry what is not to be shown
                raise MarkupError(f"{what} has a descriptor which is not a width or density")

            check_url(url, "image", what=what)
            position = candidate.end()

        return text


class Json(Kind):
    """A JSON object, written compactly. Never a string of code."""

    @override
    def annotation(self) -> str:
        return "Mapping[str, JsonValue]"

    @override
    def format(self, value: object, /, *, what: str) -> str | Literal[True] | None:
        if not isinstance(value, Mapping):
            raise MarkupError(f"{what} takes a mapping")

        # not walked for its depth: ``build_attributes``, the one caller of ``format``, gives the
        # text to an element whose attributes are verified by ``check`` - which parses what was
        # written and holds that to the limit, however the value read when it was written.
        # Every character beyond ASCII escaped, as in a JSON script: a lone surrogate in data is
        # written as its escape, never refused as text which cannot be encoded
        given = cast("Mapping[object, object]", value)  # the isinstance only narrowed its type
        return compact_json(given, what=what)

    def check_parsed(self, parsed: Mapping[str, object], /, *, what: str) -> None:
        """Extra checks of the parsed object, for kinds which hold known settings."""

    @override
    def check(self, text: str, /, *, what: str) -> str:
        check_text(text, what=what)
        self.check_parsed(htmx_object(text, what=what), what=what)
        return text


class HxConfig(Json):
    """The fetch options of ``hx-config``. Not the request: its address and body are not offered."""

    @override
    def annotation(self) -> str:
        return "FetchConfig"

    @override
    def check_parsed(self, parsed: Mapping[str, object], /, *, what: str) -> None:
        check_hx_config(parsed)


class HxHeaders(Json):
    """Headers which htmx adds to its requests."""

    @override
    def annotation(self) -> str:
        return "Mapping[str, str]"

    @override
    def check_parsed(self, parsed: Mapping[str, object], /, *, what: str) -> None:
        check_headers_json(parsed)


class Switch(Kind):
    """Attribute written as ``true`` or ``false`` - left out, it is undefined."""

    @override
    def annotation(self) -> str:
        return "bool"

    @override
    def accepts_false(self) -> bool:
        return True

    @override
    def format(self, value: object, /, *, what: str) -> str | Literal[True] | None:
        if isinstance(value, bool):
            return "true" if value else "false"

        return _as_str(value, what)

    @override
    def check(self, text: str, /, *, what: str) -> str:
        # "undefined" is the attribute left out - and htmx reads any text but "false" as on
        if text not in {"true", "false"}:
            raise MarkupError(f"{what} takes true or false")

        return text


class Selector(Kind):
    """A CSS selector in the extended form of htmx. No code."""

    @override
    def check(self, text: str, /, *, what: str) -> str:
        return check_selector(text, what=what)


class SelectOob(Kind):
    """The selections of ``hx-select-oob``: ``selector[:swapStyle]``, separated by commas."""

    @override
    def check(self, text: str, /, *, what: str) -> str:
        return check_select_oob(text, what=what)


class SyncKind(Kind):
    """The value of ``hx-sync``: ``[selector:]strategy``."""

    @override
    def check(self, text: str, /, *, what: str) -> str:
        return check_sync(text, what=what)


class EventKind(Kind):
    """The name of an event, as ``hx-sse:close`` takes it."""

    @override
    def check(self, text: str, /, *, what: str) -> str:
        return check_event(text, what=what)


class Confirm(Kind):
    """A confirmation message. Never a ``js:`` expression."""

    @override
    def check(self, text: str, /, *, what: str) -> str:
        return check_confirm(text)


class HistoryUrlKind(Kind):
    """``true``, ``false`` or the URL to put into the history."""

    @override
    def annotation(self) -> str:
        return "bool | str"

    @override
    def accepts_false(self) -> bool:
        return True

    @override
    def format(self, value: object, /, *, what: str) -> str | Literal[True] | None:
        if isinstance(value, bool):
            return "true" if value else "false"

        return _as_str(value, what)

    @override
    def check(self, text: str, /, *, what: str) -> str:
        if text in HISTORY_SWITCHES:
            return text

        return check_history_url(text, what=what)


class SwapKind(Kind):
    """The swap of ``hx-swap``, as text or a ``Swap``."""

    @override
    def annotation(self) -> str:
        # text is checked as it is built, as it is for hx-trigger - modifiers may be given in it
        return "SwapStyle | Swap | str"

    @override
    def format(self, value: object, /, *, what: str) -> str | Literal[True] | None:
        if isinstance(value, Swap):
            # checked when made; the text is checked once more, as any text of the attribute is
            return value.text()

        return _as_str(value, what)

    @override
    def check(self, text: str, /, *, what: str) -> str:
        return check_swap(text)


class OobSwap(Kind):
    """``true``, a swap style, or a style with the selector of the target."""

    @override
    def check(self, text: str, /, *, what: str) -> str:
        check_text(text, what=what)
        if text == "true":
            return text

        if " " in text:  # htmx reads a value with spaces as a whole swap: outerHTML target:#a
            return check_swap(text)

        style, separator, selector = text.partition(":")
        if style not in SWAP_STYLES:
            raise MarkupError(f"{what} takes true or a swap style")

        if separator:  # a selector has to follow it
            check_selector(selector, what=what)

        return text


class TriggerKind(Kind):
    """The triggers of ``hx-trigger``, as text, a ``Trigger``, a ``Poll`` or a sequence of them."""

    @override
    def annotation(self) -> str:
        return "str | Trigger | Poll | Sequence[Trigger | Poll]"

    @override
    def format(self, value: object, /, *, what: str) -> str | Literal[True] | None:
        if isinstance(value, Trigger | Poll):
            # checked when made; the text is checked once more, as any text of the attribute is
            return value.text()

        if isinstance(value, Sequence) and not isinstance(value, str):
            items: Sequence[object] = value  # pyright: ignore[reportUnknownVariableType]
            if all(isinstance(item, Trigger | Poll) for item in items):
                return triggers_text(items)  # pyright: ignore[reportArgumentType]

            raise MarkupError(f"{what} takes triggers")

        return _as_str(value, what)

    @override
    def check(self, text: str, /, *, what: str) -> str:
        return check_trigger(text)
