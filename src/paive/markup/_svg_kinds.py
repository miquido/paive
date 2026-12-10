import math
import re
from collections.abc import Mapping, MutableSequence, Sequence
from typing import Final, Literal, cast, override

from paive.markup._errors import MarkupError
from paive.markup._kinds import Kind
from paive.markup._values import MAX_GRAMMAR_LENGTH, check_length

__all__ = (
    "Dashes",
    "Paint",
    "PathData",
    "PointList",
    "PreserveAspectRatio",
    "SvgLength",
    "SvgNumber",
    "Transform",
    "ViewBox",
    "compact",
)

# numbers are written with at most three decimals and ten digits before them: far above any
# drawing, and nothing which could make a number a long string
_MAGNITUDE: Final = 1_000_000_000
_DECIMALS: Final = 3
_PLAIN: Final = r"-?[0-9]{1,10}(?:\.[0-9]{1,3})?"
_PLAIN_NUMBER: Final = re.compile(_PLAIN)
_LENGTH: Final = re.compile(rf"{_PLAIN}%?")
_PAIR: Final = 2
_VIEW_BOX_PARTS: Final = 4
# the data of a path or a list of points: far more than a chart of a few thousand points needs
_MAX_DATA_LENGTH: Final = 65536
# the commands of a path, numbers and what separates them: nothing else is read as a path
_PATH: Final = re.compile(r"[MmLlHhVvCcSsQqTtAaZz0-9eE.,+\- \t\n\r\f]+")
_PAINT: Final = re.compile(r"none|currentColor|#(?:[0-9a-fA-F]{3,4}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})")
_POINTS: Final = re.compile(rf"{_PLAIN},{_PLAIN}(?: {_PLAIN},{_PLAIN})*")
_DASH: Final = r"[0-9]{1,10}(?:\.[0-9]{1,3})?"
_DASHES: Final = re.compile(rf"none|{_DASH}(?:[ ,]{_DASH})*")
_ASPECT: Final = re.compile(r"none|x(?:Min|Mid|Max)Y(?:Min|Mid|Max)(?: (?:meet|slice))?")
_SEPARATORS: Final = re.compile(r"[ \t\n\r\f,]+")
_TRANSFORM_NUMBER: Final = re.compile(r"[+-]?(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")
_TRANSFORM_CALL: Final = re.compile(r"([A-Za-z]+)\(([^()]*)\)[ \t\n\r\f,]*")
# how many numbers each function of a transform takes
_TRANSFORMS: Final[Mapping[str, Sequence[int]]] = {
    "translate": (1, 2),
    "scale": (1, 2),
    "rotate": (1, 3),
    "matrix": (6,),
    "skewX": (1,),
    "skewY": (1,),
}


def _plain(value: str, /) -> str:
    return str.__str__(value)  # as the string itself, not what a subclass makes of it


def compact(value: object, /, *, what: str) -> str:
    """Write a finite number the shortest way, rounded to three decimals: ``1.5``, ``-3``, ``0``."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise MarkupError(f"{what} takes a number, got {type(value).__name__}")

    if isinstance(value, int):
        whole: int = int.__int__(value)  # as the integer itself, not what a subclass makes of it
        if abs(whole) > _MAGNITUDE:
            raise MarkupError(f"{what} is out of range")

        return str(whole)

    real: float = float.__float__(value)
    if not math.isfinite(real):
        raise MarkupError(f"{what} takes a finite number")

    if abs(real) > _MAGNITUDE:
        raise MarkupError(f"{what} is out of range")

    text: str = f"{real:.{_DECIMALS}f}".rstrip("0").rstrip(".")
    return "0" if text in {"", "-0"} else text


def _bounded(text: str, minimum: float | None, maximum: float | None, *, what: str) -> None:
    number: float = float(text.removesuffix("%"))
    if (minimum is not None and number < minimum) or (maximum is not None and number > maximum):
        raise MarkupError(f"{what} is out of range")


class SvgNumber(Kind):
    """A finite number, written compactly, optionally within a range.

    Parameters
    ----------
    minimum : float | None
        The least value allowed.
    maximum : float | None
        The greatest value allowed.
    """

    minimum: float | None = None
    maximum: float | None = None

    @override
    def annotation(self) -> str:
        return "int | float"

    @override
    def format(self, value: object, /, *, what: str) -> str | Literal[True] | None:
        return compact(value, what=what)

    @override
    def check(self, text: str, /, *, what: str) -> str:
        if _PLAIN_NUMBER.fullmatch(text) is None:
            raise MarkupError(f"{what} takes a number")

        _bounded(text, self.minimum, self.maximum, what=what)
        return text


class SvgLength(Kind):
    """A number as ``SvgNumber`` takes it, or a percentage given as text, such as ``"100%"``.

    Parameters
    ----------
    minimum : float | None
        The least value allowed, the number of a percentage too.
    maximum : float | None
        The greatest value allowed, the number of a percentage too.
    """

    minimum: float | None = None
    maximum: float | None = None

    @override
    def annotation(self) -> str:
        return "int | float | str"

    @override
    def format(self, value: object, /, *, what: str) -> str | Literal[True] | None:
        if isinstance(value, str):
            return _plain(value)

        return compact(value, what=what)

    @override
    def check(self, text: str, /, *, what: str) -> str:
        if _LENGTH.fullmatch(text) is None:
            raise MarkupError(f"{what} takes a number or a percentage")

        _bounded(text, self.minimum, self.maximum, what=what)
        return text


class Paint(Kind):
    """``none``, ``currentColor`` or a hex colour. Colours of the design are given by styles."""

    @override
    def check(self, text: str, /, *, what: str) -> str:
        if _PAINT.fullmatch(text) is None:
            raise MarkupError(f"{what} takes none, currentColor or a hex colour such as #0a7")

        return text


class Transform(Kind):
    """``translate``, ``scale``, ``rotate``, ``matrix``, ``skewX`` and ``skewY`` of numbers."""

    @override
    def check(self, text: str, /, *, what: str) -> str:
        check_length(text, MAX_GRAMMAR_LENGTH, what=what)
        position: int = 0
        calls: int = 0
        rest: str = text.strip(" \t\n\r\f")
        while position < len(rest):
            call: re.Match[str] | None = _TRANSFORM_CALL.match(rest, position)
            if call is None:
                raise MarkupError(f"{what} is not a list of transform functions")

            name, arguments = call.groups()
            counts: Sequence[int] | None = _TRANSFORMS.get(name)
            if counts is None:
                raise MarkupError(f"{what} does not take {name!r}")

            numbers: Sequence[str] = [
                item for item in _SEPARATORS.split(arguments.strip(" \t\n\r\f")) if item
            ]
            if len(numbers) not in counts or any(
                _TRANSFORM_NUMBER.fullmatch(item) is None for item in numbers
            ):
                raise MarkupError(f"{what} {name} takes {' or '.join(map(str, counts))} numbers")

            position = call.end()
            calls += 1

        if not calls:
            raise MarkupError(f"{what} is empty")

        return text


class PathData(Kind):
    """The data of a path: commands, numbers and what separates them, and nothing else."""

    @override
    def check(self, text: str, /, *, what: str) -> str:
        check_length(text, _MAX_DATA_LENGTH, what=what)
        # a character class only: nothing here can take long to refuse
        if _PATH.fullmatch(text) is None:
            raise MarkupError(f"{what} takes path commands, numbers, commas and whitespace only")

        if text.lstrip(" \t\n\r\f")[:1] not in {"M", "m"}:
            raise MarkupError(f"{what} has to start with a moveto command")

        return text


class PointList(Kind):
    """Points of a polyline or polygon: pairs of numbers, written as ``x,y x,y``."""

    @override
    def annotation(self) -> str:
        return "Sequence[tuple[int | float, int | float]]"

    @override
    def format(self, value: object, /, *, what: str) -> str | Literal[True] | None:
        if isinstance(value, str) or not isinstance(value, Sequence):
            raise MarkupError(f"{what} takes a sequence of (x, y) pairs")

        written: MutableSequence[str] = []
        for point in value:  # pyright: ignore[reportUnknownVariableType]
            if not isinstance(point, tuple | list) or len(point) != _PAIR:  # pyright: ignore[reportUnknownArgumentType]
                raise MarkupError(f"{what} takes a sequence of (x, y) pairs")

            written.append(
                f"{compact(point[0], what=what)},{compact(point[1], what=what)}"  # pyright: ignore[reportUnknownArgumentType]
            )

        return " ".join(written) or None

    @override
    def check(self, text: str, /, *, what: str) -> str:
        check_length(text, _MAX_DATA_LENGTH, what=what)
        if _POINTS.fullmatch(text) is None:
            raise MarkupError(f"{what} takes pairs of numbers, written x,y x,y")

        return text


class Dashes(Kind):
    """``none``, or lengths of dashes and gaps."""

    @override
    def annotation(self) -> str:
        return "str | Sequence[int | float]"

    @override
    def format(self, value: object, /, *, what: str) -> str | Literal[True] | None:
        if isinstance(value, str):
            return _plain(value)

        if not isinstance(value, Sequence):
            raise MarkupError(f"{what} takes text or a sequence of numbers")

        items: Sequence[object] = value  # pyright: ignore[reportUnknownVariableType]
        return " ".join(compact(item, what=what) for item in items) or None

    @override
    def check(self, text: str, /, *, what: str) -> str:
        check_length(text, MAX_GRAMMAR_LENGTH, what=what)
        if _DASHES.fullmatch(text) is None:
            raise MarkupError(f"{what} takes none or lengths, such as 4 2")

        return text


class ViewBox(Kind):
    """The ``viewBox``: ``x, y, width, height`` as numbers, the size above zero."""

    @override
    def annotation(self) -> str:
        return "tuple[int | float, int | float, int | float, int | float]"

    @override
    def format(self, value: object, /, *, what: str) -> str | Literal[True] | None:
        if not isinstance(value, tuple) or len(value) != _VIEW_BOX_PARTS:  # pyright: ignore[reportUnknownArgumentType]
            raise MarkupError(f"{what} takes four numbers: x, y, width and height")

        return " ".join(compact(part, what=what) for part in cast("Sequence[object]", value))

    @override
    def check(self, text: str, /, *, what: str) -> str:
        parts: Sequence[str] = text.split(" ")
        if len(parts) != _VIEW_BOX_PARTS or any(
            _PLAIN_NUMBER.fullmatch(part) is None for part in parts
        ):
            raise MarkupError(f"{what} takes four numbers: x, y, width and height")

        if float(parts[2]) <= 0 or float(parts[3]) <= 0:
            raise MarkupError(f"{what} needs a width and a height above zero")

        return text


class PreserveAspectRatio(Kind):
    """``none``, or an alignment such as ``xMidYMid`` with ``meet`` or ``slice``."""

    @override
    def check(self, text: str, /, *, what: str) -> str:
        if _ASPECT.fullmatch(text) is None:
            raise MarkupError(f"{what} takes none, or an alignment such as xMidYMid meet")

        return text
