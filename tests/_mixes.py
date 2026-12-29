import re
from collections.abc import Mapping
from typing import Final

from tests._helpers import composited

# ``color-mix(in srgb, <color> [p%], <color> [p%])`` as the components write it: the colours are
# ``var(--token)`` or a ``black``, and the first is the one which gets the share
_MIX: Final = re.compile(
    r"color-mix\(in srgb, (?P<first>var\(--[\w-]+\)|black)(?: (?P<share>\d+)%)?, "
    r"(?P<second>var\(--[\w-]+\)|black)(?: (?P<rest>\d+)%)?\)"
)
_VAR: Final = re.compile(r"var\((--[\w-]+)\)")


_PAIR: Final = re.compile(r"light-dark\((var\(--[\w-]+\)), (var\(--[\w-]+\))\)")


def scheme_side(pair: str, scheme: int, /) -> str:
    """The colour of a ``light-dark()`` pair of tokens in a scheme, 0 light and 1 dark."""
    found = _PAIR.fullmatch(pair)
    assert found is not None
    return found.group(scheme + 1)


def resolved(color: str, colors: Mapping[str, str], ground: str, /) -> str:
    """``color`` - a token, a hex, a translucent ``rgb()`` or a ``color-mix`` of those - as the
    opaque ``#rrggbb`` it is drawn as over the opaque ``#rrggbb`` ``ground``.

    ``colors`` is the value of every token in one scheme (``scheme_values``).
    """
    if (mixed := _MIX.fullmatch(color)) is not None:
        share, rest = mixed["share"], mixed["rest"]
        first = int(share) if share is not None else 100 - int(rest) if rest is not None else 50
        parts = [resolved(mixed[name], colors, ground) for name in ("first", "second")]
        front, back = ([int(part[index : index + 2], 16) for index in (1, 3, 5)] for part in parts)
        return "#" + "".join(
            f"{round(a * first / 100 + b * (1 - first / 100)):02x}"
            for a, b in zip(front, back, strict=True)
        )

    if color == "black":
        return "#000000"

    if (named := _VAR.fullmatch(color)) is not None:
        return resolved(colors[named.group(1)], colors, ground)

    return composited(color, ground)
