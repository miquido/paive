import re
from collections import UserList
from collections.abc import Iterable, Iterator, Mapping, MutableSequence, Sequence
from typing import Final, cast, override

from paive.branding import TOKENS, Token
from paive.markup import Style, Styles


def shallow_then_endless() -> Sequence[object]:
    """A sequence read empty the first time and endlessly deep after, as a hostile one could be.

    Each level is a new sequence, so ``json`` never finds it holding itself: whatever walks it
    first sees nothing, whatever writes it after recurses until the stack runs out.
    """
    reads: MutableSequence[None] = []

    class Hostile(UserList[object]):
        @override
        def __iter__(self) -> Iterator[object]:
            reads.append(None)
            return iter(() if len(reads) == 1 else (Hostile(),))

    return Hostile()


def compact(styles: Styles, /) -> str:
    """The stylesheet of ``styles`` with each declaration written ``name:value``."""
    return styles.stylesheet().replace(": ", ":")


# a translucent colour as the tokens write it, ``rgb(r g b / alpha)``
_TRANSLUCENT: Final = re.compile(r"rgb\((\d{1,3}) (\d{1,3}) (\d{1,3}) / (0|1|0?\.\d+)\)")


def composited(color: str, ground: str, /) -> str:
    """``color`` as seen over the opaque ``#rrggbb`` ``ground``, as ``#rrggbb``.

    An opaque ``#rrggbb`` colour is itself; a translucent ``rgb(r g b / alpha)`` one is blended
    with the ground in sRGB, as a browser paints it.
    """
    if (translucent := _TRANSLUCENT.fullmatch(color)) is None:
        return color

    *front, alpha = (float(value) for value in translucent.groups())
    back = (int(ground[index : index + 2], 16) for index in (1, 3, 5))
    return "#" + "".join(
        f"{round(channel * alpha + under * (1 - alpha)):02x}"
        for channel, under in zip(front, back, strict=True)
    )


def luminance(color: str, /) -> float:
    """The relative luminance of an sRGB ``#rrggbb`` colour, WCAG 2.x."""
    if re.fullmatch(r"#[0-9a-f]{6}", color) is None:
        raise ValueError(f"Not an opaque #rrggbb colour: {color!r} - composite it over its ground")

    channels = [int(color[index : index + 2], 16) / 255 for index in (1, 3, 5)]
    red, green, blue = (
        value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4
        for value in channels
    )
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def contrast(foreground: str, background: str, /) -> float:
    """The WCAG contrast ratio between two opaque ``#rrggbb`` colours."""
    lighter, darker = sorted((luminance(foreground), luminance(background)), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)


def styles_of(module: object, /) -> Iterable[Style]:
    """The styles a module holds at its top level, alone or in a mapping or a tuple."""
    for value in vars(module).values():
        if isinstance(value, Style):
            yield value

        elif isinstance(value, Mapping):
            yield from (
                style
                for style in cast(Mapping[object, object], value).values()
                if isinstance(style, Style)
            )

        elif isinstance(value, tuple):
            yield from (
                style for style in cast(Sequence[object], value) if isinstance(style, Style)
            )


def scheme_values(scheme: int, /) -> Mapping[str, str]:
    """The value of every token in a scheme, 0 light and 1 dark; one without a dark value keeps the
    light one."""
    return {name: values[scheme] or values[0] for name, values in TOKENS.items()}


# the surfaces a text sits on
GROUNDS: Final[Sequence[Token]] = ("--pv-bg", "--pv-surface", "--pv-surface-2")

# the promise of the tokens: the pairs the design writes text in, at 4.5:1 (WCAG 1.4.3). The helper
# grey is for the surface alone - the library writes --pv-muted for helper text elsewhere - and the
# colour of a tone is for the surface, the page and its own soft tint; a translucent fill is read
# over the page and over the surface
READABLE: Final[Mapping[str, Sequence[str]]] = {
    "--pv-text": (
        *GROUNDS,
        "--pv-accent-soft",
        "--pv-message-own",
        "--pv-fill",
        "--pv-fill-hover",
        "--pv-fill-pressed",
    ),
    "--pv-muted": (*GROUNDS, "--pv-accent-soft"),
    "--pv-text-tertiary": ("--pv-surface",),
    "--pv-accent-fg": (*GROUNDS, "--pv-accent-soft"),
    "--pv-accent-text": ("--pv-accent", "--pv-bad-fill"),
    "--pv-avatar": ("--pv-avatar-soft",),
    "--pv-ok": ("--pv-surface", "--pv-bg", "--pv-ok-soft"),
    "--pv-ok-soft-text": (*GROUNDS, "--pv-accent-soft", "--pv-ok-soft"),
    "--pv-warn": ("--pv-surface", "--pv-bg", "--pv-warn-soft"),
    "--pv-bad": ("--pv-surface", "--pv-bg", "--pv-bad-soft"),
    "--pv-bad-soft-text": (
        *GROUNDS,
        "--pv-accent-soft",
        "--pv-bad-soft",
        "--pv-bad-soft-hover",
    ),
    "--pv-bad-soft-text-pressed": ("--pv-bad-soft-pressed",),
}
