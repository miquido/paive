"""Curated description of CSS for ``htmx.style``: which properties exist and which take numbers.

The property names come from the MDN snapshot (``html_snapshot.json``, ``css_properties``): every
standard property which is not deprecated, experimental ones included - much of the CSS usable
today is still marked experimental. ``generate_markup.py`` combines them with what is below.
"""

from collections.abc import Set
from typing import Final

# properties which are not offered although the snapshot has them
EXCLUDED_PROPERTIES: Final[Set[str]] = frozenset()

# properties which the snapshot misses: the prefixed line clamp is the one which browsers support
ADDED_PROPERTIES: Final[Set[str]] = frozenset({"-webkit-line-clamp"})

# properties which take a number without a unit - only these are given numbers. Anything else
# takes text with its unit, or 0
UNITLESS: Final[Set[str]] = frozenset(
    {
        "-webkit-line-clamp",
        "animation-iteration-count",
        "aspect-ratio",
        "column-count",
        "fill-opacity",
        "flex",
        "flex-grow",
        "flex-shrink",
        "flood-opacity",
        "font-size-adjust",
        "font-weight",
        "grid-area",
        "grid-column",
        "grid-column-end",
        "grid-column-start",
        "grid-row",
        "grid-row-end",
        "grid-row-start",
        "initial-letter",
        "line-clamp",
        "line-height",
        "math-depth",
        "opacity",
        "order",
        "orphans",
        "scale",
        "shape-image-threshold",
        "stop-opacity",
        "stroke-miterlimit",
        "stroke-opacity",
        "stroke-width",
        "tab-size",
        "widows",
        "z-index",
        "zoom",
    }
)
