from collections.abc import Iterable, Mapping, Sequence
from typing import cast

from paive.markup import Style, Styles


def compact(styles: Styles, /) -> str:
    """The stylesheet of ``styles`` with each declaration written ``name:value``."""
    return styles.stylesheet().replace(": ", ":")


def luminance(color: str, /) -> float:
    """The relative luminance of an sRGB ``#rrggbb`` colour, WCAG 2.x."""
    channels = [int(color[index : index + 2], 16) / 255 for index in (1, 3, 5)]
    red, green, blue = (
        value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4
        for value in channels
    )
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def contrast(foreground: str, background: str, /) -> float:
    """The WCAG contrast ratio between two ``#rrggbb`` colours."""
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
