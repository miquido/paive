import json
import math
import re
from collections.abc import Mapping, MutableSequence, Sequence
from functools import lru_cache
from typing import Final, Literal, cast, override

from haiway import State

from paive.markup._errors import MarkupError
from paive.markup._htmx_values import (
    SWAP_STYLES,
    Poll,
    Swap,
    Trigger,
    check_confirm,
    check_event,
    check_headers_json,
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
    MAX_JSON_DEPTH,
    MAX_URL_LENGTH,
    check_length,
    check_text,
    check_token,
    json_depth,
    scrubbed,
)

__all__ = (
    "Boolean",
    "Choice",
    "Confirm",
    "Content",
    "EventKind",
    "Flag",
    "HxConfig",
    "HxHeaders",
    "Identifier",
    "Ids",
    "ImageSet",
    "Integer",
    "Json",
    "Kind",
    "Number",
    "OobSwap",
    "PushUrl",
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
    check_length(text, MAX_URL_LENGTH, what=what)
    for token in text.split(" "):
        check_token(token, what=what)

    return text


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
        """The static type of the value in an element function, as the source text of it.

        Returns
        -------
        str
            The annotation for ``Boolean``.
        """
        return "bool"

    @override
    def format(self, value: object, /, *, what: str) -> str | Literal[True] | None:
        """Write the value as the text of the attribute.

        Parameters
        ----------
        value : object
            The value given in Python, for ``Boolean``.
        what : str
            The name of the attribute, for the message of a refusal.

        Returns
        -------
        str | Literal[True] | None
            The text, ``True`` for a bare attribute, or ``None`` to leave the attribute out.

        Raises
        ------
        MarkupError
            When the value is not one ``Boolean`` takes.
        """
        if value is True:
            return True

        if value is False or value is None:
            return None

        raise MarkupError(f"{what} takes a boolean, got {type(value).__name__}")

    @override
    def check(self, text: str, /, *, what: str) -> str:
        """Verify the text of the attribute, held to the rules of ``Boolean``.

        Parameters
        ----------
        text : str
            The text of the attribute.
        what : str
            The name of the attribute, for the message of a refusal.

        Returns
        -------
        str
            The text, accepted.

        Raises
        ------
        MarkupError
            When the text breaks the rules.
        """
        raise MarkupError(f"{what} is a boolean attribute and takes no value")

    @override
    def is_boolean(self) -> bool:
        """Whether the attribute of ``Boolean`` is written bare, without a value.

        Returns
        -------
        bool
            ``True`` for a bare attribute.
        """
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
        """The static type of the value in an element function, as the source text of it.

        Returns
        -------
        str
            The annotation for ``Flag``.
        """
        if self.values is None:
            return "bool | str"

        return "bool | Literal[" + ", ".join(repr(value) for value in self.values) + "]"

    values: Sequence[str] | None = None

    @override
    def format(self, value: object, /, *, what: str) -> str | Literal[True] | None:
        """Write the value as the text of the attribute.

        Parameters
        ----------
        value : object
            The value given in Python, for ``Flag``.
        what : str
            The name of the attribute, for the message of a refusal.

        Returns
        -------
        str | Literal[True] | None
            The text, ``True`` for a bare attribute, or ``None`` to leave the attribute out.

        Raises
        ------
        MarkupError
            When the value is not one ``Flag`` takes.
        """
        if value is True:
            return True

        if value is False or value is None:
            return None

        return _as_str(value, what)

    @override
    def check(self, text: str, /, *, what: str) -> str:
        """Verify the text of the attribute, held to the rules of ``Flag``.

        Parameters
        ----------
        text : str
            The text of the attribute.
        what : str
            The name of the attribute, for the message of a refusal.

        Returns
        -------
        str
            The text, accepted.

        Raises
        ------
        MarkupError
            When the text breaks the rules.
        """
        check_text(text, what=what)
        if text and self.values is not None and text not in self.values:
            raise MarkupError(f"{what} takes one of {', '.join(self.values)}, got {text!r}")

        return text

    @override
    def is_boolean(self) -> bool:
        """Whether the attribute of ``Flag`` is written bare, without a value.

        Returns
        -------
        bool
            ``True`` for a bare attribute.
        """
        return True


class Value(Kind):
    """Text, or a number written as text - the value of a field, its limits and its step."""

    @override
    def annotation(self) -> str:
        """The static type of the value in an element function, as the source text of it.

        Returns
        -------
        str
            The annotation for ``Value``.
        """
        return "str | int | float"

    @override
    def format(self, value: object, /, *, what: str) -> str | Literal[True] | None:
        """Write the value as the text of the attribute.

        Parameters
        ----------
        value : object
            The value given in Python, for ``Value``.
        what : str
            The name of the attribute, for the message of a refusal.

        Returns
        -------
        str | Literal[True] | None
            The text, ``True`` for a bare attribute, or ``None`` to leave the attribute out.

        Raises
        ------
        MarkupError
            When the value is not one ``Value`` takes.
        """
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
        """Verify the text of the attribute, held to the rules of ``Value``.

        Parameters
        ----------
        text : str
            The text of the attribute.
        what : str
            The name of the attribute, for the message of a refusal.

        Returns
        -------
        str
            The text, accepted.

        Raises
        ------
        MarkupError
            When the text breaks the rules.
        """
        return scrubbed(text)


class Content(Kind):
    """Text which people read - names, labels, titles, often of data. What cannot be shown is
    replaced, as in the text of a page."""

    @override
    def check(self, text: str, /, *, what: str) -> str:
        """Verify the text of the attribute, held to the rules of ``Content``.

        Parameters
        ----------
        text : str
            The text of the attribute.
        what : str
            The name of the attribute, for the message of a refusal.

        Returns
        -------
        str
            The text, accepted.

        Raises
        ------
        MarkupError
            When the text breaks the rules.
        """
        return scrubbed(text)


class Text(Kind):
    """Free text."""

    @override
    def check(self, text: str, /, *, what: str) -> str:
        """Verify the text of the attribute, held to the rules of ``Text``.

        Parameters
        ----------
        text : str
            The text of the attribute.
        what : str
            The name of the attribute, for the message of a refusal.

        Returns
        -------
        str
            The text, accepted.

        Raises
        ------
        MarkupError
            When the text breaks the rules.
        """
        return check_text(text, what=what)


class Integer(Kind):
    """Whole number, optionally within a range."""

    @override
    def annotation(self) -> str:
        """The static type of the value in an element function, as the source text of it.

        Returns
        -------
        str
            The annotation for ``Integer``.
        """
        return "int"

    minimum: int | None = None
    maximum: int | None = None

    @override
    def format(self, value: object, /, *, what: str) -> str | Literal[True] | None:
        """Write the value as the text of the attribute.

        Parameters
        ----------
        value : object
            The value given in Python, for ``Integer``.
        what : str
            The name of the attribute, for the message of a refusal.

        Returns
        -------
        str | Literal[True] | None
            The text, ``True`` for a bare attribute, or ``None`` to leave the attribute out.

        Raises
        ------
        MarkupError
            When the value is not one ``Integer`` takes.
        """
        if isinstance(value, bool) or not isinstance(value, int):
            raise MarkupError(f"{what} takes an integer, got {type(value).__name__}")

        try:
            text: str = int.__repr__(value)

        except ValueError:  # too many digits for the interpreter to write the number
            raise MarkupError(f"{what} is out of range") from None

        return text

    @override
    def check(self, text: str, /, *, what: str) -> str:
        """Verify the text of the attribute, held to the rules of ``Integer``.

        Parameters
        ----------
        text : str
            The text of the attribute.
        what : str
            The name of the attribute, for the message of a refusal.

        Returns
        -------
        str
            The text, accepted.

        Raises
        ------
        MarkupError
            When the text breaks the rules.
        """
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
        """The static type of the value in an element function, as the source text of it.

        Returns
        -------
        str
            The annotation for ``Number``.
        """
        return "int | float"

    @override
    def format(self, value: object, /, *, what: str) -> str | Literal[True] | None:
        """Write the value as the text of the attribute.

        Parameters
        ----------
        value : object
            The value given in Python, for ``Number``.
        what : str
            The name of the attribute, for the message of a refusal.

        Returns
        -------
        str | Literal[True] | None
            The text, ``True`` for a bare attribute, or ``None`` to leave the attribute out.

        Raises
        ------
        MarkupError
            When the value is not one ``Number`` takes.
        """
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
        """Verify the text of the attribute, held to the rules of ``Number``.

        Parameters
        ----------
        text : str
            The text of the attribute.
        what : str
            The name of the attribute, for the message of a refusal.

        Returns
        -------
        str
            The text, accepted.

        Raises
        ------
        MarkupError
            When the text breaks the rules.
        """
        if _NUMBER.fullmatch(text) is None:
            raise MarkupError(f"{what} takes a number")

        return text


class Choice(Kind):
    """One of a closed set of values, where ``True`` and ``False`` stand for the text."""

    @override
    def annotation(self) -> str:
        """The static type of the value in an element function, as the source text of it.

        Returns
        -------
        str
            The annotation for ``Choice``.
        """
        literal: str = "Literal[" + ", ".join(repr(value) for value in self.values) + "]"
        # true and false are written for a boolean as well
        return f"bool | {literal}" if self.accepts_false() else literal

    values: Sequence[str]

    @override
    def format(self, value: object, /, *, what: str) -> str | Literal[True] | None:
        """Write the value as the text of the attribute.

        Parameters
        ----------
        value : object
            The value given in Python, for ``Choice``.
        what : str
            The name of the attribute, for the message of a refusal.

        Returns
        -------
        str | Literal[True] | None
            The text, ``True`` for a bare attribute, or ``None`` to leave the attribute out.

        Raises
        ------
        MarkupError
            When the value is not one ``Choice`` takes.
        """
        if isinstance(value, bool) and self.accepts_false():
            return "true" if value else "false"

        return super().format(value, what=what)

    @override
    def accepts_false(self) -> bool:
        """Whether ``False`` is a value of ``Choice`` - otherwise it leaves it out.

        Returns
        -------
        bool
            ``True`` when ``False`` is written as ``false``.
        """
        return "true" in self.values and "false" in self.values

    @override
    def check(self, text: str, /, *, what: str) -> str:
        """Verify the text of the attribute, held to the rules of ``Choice``.

        Parameters
        ----------
        text : str
            The text of the attribute.
        what : str
            The name of the attribute, for the message of a refusal.

        Returns
        -------
        str
            The text, accepted.

        Raises
        ------
        MarkupError
            When the text breaks the rules.
        """
        if text not in self.values:
            raise MarkupError(f"{what} takes one of {', '.join(self.values)}, got {text!r}")

        return text


class Tokens(Kind):
    """Space separated tokens, restricted to a set when it is closed.

    Parameters
    ----------
    values : Sequence[str] | None
        The tokens which are allowed. ``None`` is an open set: any token.
    keep_empty : bool
        Whether no tokens is written as an empty attribute instead of leaving it out.
    """

    @override
    def annotation(self) -> str:
        """The static type of the value in an element function, as the source text of it.

        Returns
        -------
        str
            The annotation for ``Tokens``.
        """
        if self.values is None:
            return "str | Sequence[str | Literal[False] | None]"

        literal: str = "Literal[" + ", ".join(repr(value) for value in self.values) + "]"
        return f"{literal} | Sequence[{literal}]"

    values: Sequence[str] | None = None
    keep_empty: bool = False

    @override
    def format(self, value: object, /, *, what: str) -> str | Literal[True] | None:
        """Write the value as the text of the attribute.

        Parameters
        ----------
        value : object
            The value given in Python, for ``Tokens``.
        what : str
            The name of the attribute, for the message of a refusal.

        Returns
        -------
        str | Literal[True] | None
            The text, ``True`` for a bare attribute, or ``None`` to leave the attribute out.

        Raises
        ------
        MarkupError
            When the value is not one ``Tokens`` takes.
        """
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

        if not tokens:
            return "" if self.keep_empty else None

        return " ".join(tokens)

    @override
    def check(self, text: str, /, *, what: str) -> str:
        """Verify the text of the attribute, held to the rules of ``Tokens``.

        Parameters
        ----------
        text : str
            The text of the attribute.
        what : str
            The name of the attribute, for the message of a refusal.

        Returns
        -------
        str
            The text, accepted.

        Raises
        ------
        MarkupError
            When the text breaks the rules.
        """
        if not text and self.keep_empty:
            return text

        if self.values is None and len(text) <= _REMEMBERED_TOKENS_LENGTH:
            return _open_tokens(text, what)

        check_length(text, MAX_URL_LENGTH, what=what)
        for token in text.split(" "):
            check_token(token, what=what)
            if self.values is not None and token not in self.values:
                raise MarkupError(f"{what} does not take {token!r}")

        return text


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
        """The static type of the value in an element function, as the source text of it.

        Returns
        -------
        str
            The annotation for ``Ids``.
        """
        return "str | Sequence[str]"

    @override
    def format(self, value: object, /, *, what: str) -> str | Literal[True] | None:
        """Write the value as the text of the attribute.

        Parameters
        ----------
        value : object
            The value given in Python, for ``Ids``.
        what : str
            The name of the attribute, for the message of a refusal.

        Returns
        -------
        str | Literal[True] | None
            The text, ``True`` for a bare attribute, or ``None`` to leave the attribute out.

        Raises
        ------
        MarkupError
            When the value is not one ``Ids`` takes.
        """
        return _OPEN_TOKENS.format(value, what=what)

    @override
    def check(self, text: str, /, *, what: str) -> str:
        """Verify the text of the attribute, held to the rules of ``Ids``.

        Parameters
        ----------
        text : str
            The text of the attribute.
        what : str
            The name of the attribute, for the message of a refusal.

        Returns
        -------
        str
            The text, accepted.

        Raises
        ------
        MarkupError
            When the text breaks the rules.
        """
        return _OPEN_TOKENS.check(text, what=what)


class Identifier(Kind):
    """A single identifier, such as an id or a name."""

    @override
    def check(self, text: str, /, *, what: str) -> str:
        """Verify the text of the attribute, held to the rules of ``Identifier``.

        Parameters
        ----------
        text : str
            The text of the attribute.
        what : str
            The name of the attribute, for the message of a refusal.

        Returns
        -------
        str
            The text, accepted.

        Raises
        ------
        MarkupError
            When the text breaks the rules.
        """
        return check_token(text, what=what)


class Url(Kind):
    """A URL held to the rules of a policy."""

    policy: UrlPolicy

    @override
    def check(self, text: str, /, *, what: str) -> str:
        """Verify the text of the attribute, held to the rules of ``Url``.

        Parameters
        ----------
        text : str
            The text of the attribute.
        what : str
            The name of the attribute, for the message of a refusal.

        Returns
        -------
        str
            The text, accepted.

        Raises
        ------
        MarkupError
            When the text breaks the rules.
        """
        return check_url(text, self.policy, what=what)


class UrlList(Kind):
    """Space separated URLs, as in ``ping``."""

    @override
    def annotation(self) -> str:
        """The static type of the value in an element function, as the source text of it.

        Returns
        -------
        str
            The annotation for ``UrlList``.
        """
        return "str | Sequence[str]"

    policy: UrlPolicy

    @override
    def format(self, value: object, /, *, what: str) -> str | Literal[True] | None:
        """Write the value as the text of the attribute.

        Parameters
        ----------
        value : object
            The value given in Python, for ``UrlList``.
        what : str
            The name of the attribute, for the message of a refusal.

        Returns
        -------
        str | Literal[True] | None
            The text, ``True`` for a bare attribute, or ``None`` to leave the attribute out.

        Raises
        ------
        MarkupError
            When the value is not one ``UrlList`` takes.
        """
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
        """Verify the text of the attribute, held to the rules of ``UrlList``.

        Parameters
        ----------
        text : str
            The text of the attribute.
        what : str
            The name of the attribute, for the message of a refusal.

        Returns
        -------
        str
            The text, accepted.

        Raises
        ------
        MarkupError
            When the text breaks the rules.
        """
        check_length(text, MAX_URL_LENGTH, what=what)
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
        """The static type of the value in an element function, as the source text of it.

        Returns
        -------
        str
            The annotation for ``ImageSet``.
        """
        return "Sequence[str | tuple[str, str]]"

    @override
    def format(self, value: object, /, *, what: str) -> str | Literal[True] | None:
        """Write the value as the text of the attribute.

        Parameters
        ----------
        value : object
            The value given in Python, for ``ImageSet``.
        what : str
            The name of the attribute, for the message of a refusal.

        Returns
        -------
        str | Literal[True] | None
            The text, ``True`` for a bare attribute, or ``None`` to leave the attribute out.

        Raises
        ------
        MarkupError
            When the value is not one ``ImageSet`` takes.
        """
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
                    raise MarkupError(f"{what} URL {candidate[0]!r} cannot be written in a set")

                candidates.append(f"{candidate[0]} {candidate[1]}")

            else:
                raise MarkupError(f"{what} takes addresses, or (url, descriptor) pairs")

        return ", ".join(candidates) or None

    @override
    def check(self, text: str, /, *, what: str) -> str:
        """Verify the text of the attribute, held to the rules of ``ImageSet``.

        Parameters
        ----------
        text : str
            The text of the attribute.
        what : str
            The name of the attribute, for the message of a refusal.

        Returns
        -------
        str
            The text, accepted.

        Raises
        ------
        MarkupError
            When the text breaks the rules.
        """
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
                raise MarkupError(f"{what} descriptor {descriptor!r} is not a width or density")

            check_url(url, "image", what=what)
            position = candidate.end()

        return text


class Json(Kind):
    """A JSON object, written compactly. Never a string of code."""

    @override
    def annotation(self) -> str:
        """The static type of the value in an element function, as the source text of it.

        Returns
        -------
        str
            The annotation for ``Json``.
        """
        return "Mapping[str, JsonValue]"

    @override
    def format(self, value: object, /, *, what: str) -> str | Literal[True] | None:
        """Write the value as the text of the attribute.

        Parameters
        ----------
        value : object
            The value given in Python, for ``Json``.
        what : str
            The name of the attribute, for the message of a refusal.

        Returns
        -------
        str | Literal[True] | None
            The text, ``True`` for a bare attribute, or ``None`` to leave the attribute out.

        Raises
        ------
        MarkupError
            When the value is not one ``Json`` takes.
        """
        if not isinstance(value, Mapping):
            raise MarkupError(f"{what} takes a mapping")

        try:
            text: str = json.dumps(
                value, separators=(",", ":"), ensure_ascii=False, allow_nan=False
            )

        except (TypeError, ValueError, RecursionError) as exc:
            raise MarkupError(f"{what} takes JSON values") from exc

        return text

    def check_parsed(self, parsed: Mapping[str, object], /, *, what: str) -> None:
        """Extra checks of the parsed object, for kinds which hold known settings."""

    @override
    def check(self, text: str, /, *, what: str) -> str:
        """Verify the text of the attribute, held to the rules of ``Json``.

        Parameters
        ----------
        text : str
            The text of the attribute.
        what : str
            The name of the attribute, for the message of a refusal.

        Returns
        -------
        str
            The text, accepted.

        Raises
        ------
        MarkupError
            When the text breaks the rules.
        """
        check_text(text, what=what)
        try:
            parsed: object = json.loads(text)

        except (ValueError, RecursionError) as exc:
            raise MarkupError(f"{what} is not valid JSON") from exc

        if not isinstance(parsed, dict):
            raise MarkupError(f"{what} takes a JSON object")

        # htmx runs the value as code only when it starts as code, which an object never does -
        # the text inside it is data, never run
        if json_depth(parsed) > MAX_JSON_DEPTH:  # pyright: ignore[reportUnknownArgumentType]
            raise MarkupError(f"{what} is nested too deeply")

        self.check_parsed(cast("Mapping[str, object]", parsed), what=what)
        return text


class HxConfig(Json):
    """The fetch options of ``hx-config``. Not the request: its address and body are not offered."""

    @override
    def annotation(self) -> str:
        """The static type of the value in an element function, as the source text of it.

        Returns
        -------
        str
            The annotation for ``HxConfig``.
        """
        return "FetchConfig"

    @override
    def check_parsed(self, parsed: Mapping[str, object], /, *, what: str) -> None:
        """Verify the parsed JSON of the attribute, held to the rules of ``HxConfig``.

        Parameters
        ----------
        parsed : Mapping[str, object]
            The parsed JSON object.
        what : str
            The name of the attribute, for the message of a refusal.

        Raises
        ------
        MarkupError
            When the object breaks the rules.
        """
        check_hx_config(parsed)


class HxHeaders(Json):
    """Headers which htmx adds to its requests."""

    @override
    def annotation(self) -> str:
        """The static type of the value in an element function, as the source text of it.

        Returns
        -------
        str
            The annotation for ``HxHeaders``.
        """
        return "Mapping[str, str]"

    @override
    def check_parsed(self, parsed: Mapping[str, object], /, *, what: str) -> None:
        """Verify the parsed JSON of the attribute, held to the rules of ``HxHeaders``.

        Parameters
        ----------
        parsed : Mapping[str, object]
            The parsed JSON object.
        what : str
            The name of the attribute, for the message of a refusal.

        Raises
        ------
        MarkupError
            When the object breaks the rules.
        """
        check_headers_json(parsed)


class Switch(Kind):
    """Attribute written as ``true`` or ``false`` - left out, it is undefined."""

    @override
    def annotation(self) -> str:
        """The static type of the value in an element function, as the source text of it.

        Returns
        -------
        str
            The annotation for ``Switch``.
        """
        return "bool"

    @override
    def accepts_false(self) -> bool:
        """Whether ``False`` is a value of ``Switch`` - otherwise it leaves it out.

        Returns
        -------
        bool
            ``True`` when ``False`` is written as ``false``.
        """
        return True

    @override
    def format(self, value: object, /, *, what: str) -> str | Literal[True] | None:
        """Write the value as the text of the attribute.

        Parameters
        ----------
        value : object
            The value given in Python, for ``Switch``.
        what : str
            The name of the attribute, for the message of a refusal.

        Returns
        -------
        str | Literal[True] | None
            The text, ``True`` for a bare attribute, or ``None`` to leave the attribute out.

        Raises
        ------
        MarkupError
            When the value is not one ``Switch`` takes.
        """
        if isinstance(value, bool):
            return "true" if value else "false"

        return _as_str(value, what)

    @override
    def check(self, text: str, /, *, what: str) -> str:
        # "undefined" is the attribute left out - and htmx reads any text but "false" as on
        """Verify the text of the attribute, held to the rules of ``Switch``.

        Parameters
        ----------
        text : str
            The text of the attribute.
        what : str
            The name of the attribute, for the message of a refusal.

        Returns
        -------
        str
            The text, accepted.

        Raises
        ------
        MarkupError
            When the text breaks the rules.
        """
        if text not in {"true", "false"}:
            raise MarkupError(f"{what} takes true or false")

        return text


class Selector(Kind):
    """A CSS selector in the extended form of htmx. No code."""

    @override
    def check(self, text: str, /, *, what: str) -> str:
        """Verify the text of the attribute, held to the rules of ``Selector``.

        Parameters
        ----------
        text : str
            The text of the attribute.
        what : str
            The name of the attribute, for the message of a refusal.

        Returns
        -------
        str
            The text, accepted.

        Raises
        ------
        MarkupError
            When the text breaks the rules.
        """
        return check_selector(text, what=what)


class SelectOob(Kind):
    """The selections of ``hx-select-oob``: ``selector[:swapStyle]``, separated by commas."""

    @override
    def check(self, text: str, /, *, what: str) -> str:
        """Verify the text of the attribute, held to the rules of ``SelectOob``.

        Parameters
        ----------
        text : str
            The text of the attribute.
        what : str
            The name of the attribute, for the message of a refusal.

        Returns
        -------
        str
            The text, accepted.

        Raises
        ------
        MarkupError
            When the text breaks the rules.
        """
        return check_select_oob(text, what=what)


class SyncKind(Kind):
    """The value of ``hx-sync``: ``[selector:]strategy``."""

    @override
    def check(self, text: str, /, *, what: str) -> str:
        """Verify the text of the attribute, held to the rules of ``SyncKind``.

        Parameters
        ----------
        text : str
            The text of the attribute.
        what : str
            The name of the attribute, for the message of a refusal.

        Returns
        -------
        str
            The text, accepted.

        Raises
        ------
        MarkupError
            When the text breaks the rules.
        """
        return check_sync(text, what=what)


class EventKind(Kind):
    """The name of an event, as ``hx-sse:close`` takes it."""

    @override
    def check(self, text: str, /, *, what: str) -> str:
        """Verify the text of the attribute, held to the rules of ``EventKind``.

        Parameters
        ----------
        text : str
            The text of the attribute.
        what : str
            The name of the attribute, for the message of a refusal.

        Returns
        -------
        str
            The text, accepted.

        Raises
        ------
        MarkupError
            When the text breaks the rules.
        """
        return check_event(text, what=what)


class Confirm(Kind):
    """A confirmation message. Never a ``js:`` expression."""

    @override
    def check(self, text: str, /, *, what: str) -> str:
        """Verify the text of the attribute, held to the rules of ``Confirm``.

        Parameters
        ----------
        text : str
            The text of the attribute.
        what : str
            The name of the attribute, for the message of a refusal.

        Returns
        -------
        str
            The text, accepted.

        Raises
        ------
        MarkupError
            When the text breaks the rules.
        """
        return check_confirm(text)


class PushUrl(Kind):
    """``true``, ``false`` or the URL to put into the history."""

    @override
    def annotation(self) -> str:
        """The static type of the value in an element function, as the source text of it.

        Returns
        -------
        str
            The annotation for ``PushUrl``.
        """
        return "bool | str"

    @override
    def accepts_false(self) -> bool:
        """Whether ``False`` is a value of ``PushUrl`` - otherwise it leaves it out.

        Returns
        -------
        bool
            ``True`` when ``False`` is written as ``false``.
        """
        return True

    @override
    def format(self, value: object, /, *, what: str) -> str | Literal[True] | None:
        """Write the value as the text of the attribute.

        Parameters
        ----------
        value : object
            The value given in Python, for ``PushUrl``.
        what : str
            The name of the attribute, for the message of a refusal.

        Returns
        -------
        str | Literal[True] | None
            The text, ``True`` for a bare attribute, or ``None`` to leave the attribute out.

        Raises
        ------
        MarkupError
            When the value is not one ``PushUrl`` takes.
        """
        if isinstance(value, bool):
            return "true" if value else "false"

        return _as_str(value, what)

    @override
    def check(self, text: str, /, *, what: str) -> str:
        """Verify the text of the attribute, held to the rules of ``PushUrl``.

        Parameters
        ----------
        text : str
            The text of the attribute.
        what : str
            The name of the attribute, for the message of a refusal.

        Returns
        -------
        str
            The text, accepted.

        Raises
        ------
        MarkupError
            When the text breaks the rules.
        """
        if text in {"true", "false"}:
            return text

        return check_url(text, "resource", what=what)


class SwapKind(Kind):
    """The swap of ``hx-swap``, as text or a ``Swap``."""

    @override
    def annotation(self) -> str:
        # text is checked as it is built, as it is for hx-trigger - modifiers may be given in it
        """The static type of the value in an element function, as the source text of it.

        Returns
        -------
        str
            The annotation for ``SwapKind``.
        """
        return "SwapStyle | Swap | str"

    @override
    def format(self, value: object, /, *, what: str) -> str | Literal[True] | None:
        """Write the value as the text of the attribute.

        Parameters
        ----------
        value : object
            The value given in Python, for ``SwapKind``.
        what : str
            The name of the attribute, for the message of a refusal.

        Returns
        -------
        str | Literal[True] | None
            The text, ``True`` for a bare attribute, or ``None`` to leave the attribute out.

        Raises
        ------
        MarkupError
            When the value is not one ``SwapKind`` takes.
        """
        if isinstance(value, Swap):
            # checked when made; the text is checked once more, as any text of the attribute is
            return value.text()

        return _as_str(value, what)

    @override
    def check(self, text: str, /, *, what: str) -> str:
        """Verify the text of the attribute, held to the rules of ``SwapKind``.

        Parameters
        ----------
        text : str
            The text of the attribute.
        what : str
            The name of the attribute, for the message of a refusal.

        Returns
        -------
        str
            The text, accepted.

        Raises
        ------
        MarkupError
            When the text breaks the rules.
        """
        return check_swap(text)


class OobSwap(Kind):
    """``true``, a swap style, or a style with the selector of the target."""

    @override
    def check(self, text: str, /, *, what: str) -> str:
        """Verify the text of the attribute, held to the rules of ``OobSwap``.

        Parameters
        ----------
        text : str
            The text of the attribute.
        what : str
            The name of the attribute, for the message of a refusal.

        Returns
        -------
        str
            The text, accepted.

        Raises
        ------
        MarkupError
            When the text breaks the rules.
        """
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
        """The static type of the value in an element function, as the source text of it.

        Returns
        -------
        str
            The annotation for ``TriggerKind``.
        """
        return "str | Trigger | Poll | Sequence[Trigger | Poll]"

    @override
    def format(self, value: object, /, *, what: str) -> str | Literal[True] | None:
        """Write the value as the text of the attribute.

        Parameters
        ----------
        value : object
            The value given in Python, for ``TriggerKind``.
        what : str
            The name of the attribute, for the message of a refusal.

        Returns
        -------
        str | Literal[True] | None
            The text, ``True`` for a bare attribute, or ``None`` to leave the attribute out.

        Raises
        ------
        MarkupError
            When the value is not one ``TriggerKind`` takes.
        """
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
        """Verify the text of the attribute, held to the rules of ``TriggerKind``.

        Parameters
        ----------
        text : str
            The text of the attribute.
        what : str
            The name of the attribute, for the message of a refusal.

        Returns
        -------
        str
            The text, accepted.

        Raises
        ------
        MarkupError
            When the text breaks the rules.
        """
        return check_trigger(text)
