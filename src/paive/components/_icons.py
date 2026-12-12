import math
from collections.abc import Mapping, Sequence
from typing import Final, Literal, get_args

from paive.components._base import Size, accessible_name, picked
from paive.markup import MarkupError, Node, Style, Styles, htmx, svg

type IconName = Literal[
    "check",
    "x",
    "plus",
    "minus",
    "chevron-left",
    "chevron-right",
    "chevron-up",
    "chevron-down",
    "arrow-left",
    "arrow-right",
    "search",
    "menu",
    "more",
    "edit",
    "trash",
    "copy",
    "info",
    "warning",
    "error",
    "success",
    "user",
    "users",
    "settings",
    "home",
    "external",
    "download",
    "upload",
    "refresh",
    "send",
    "filter",
    "calendar",
    "clock",
    "eye",
    "eye-off",
    "lock",
    "mail",
    "bell",
    "star",
    "heart",
    "link",
    "paperclip",
    "file",
    "folder",
    "image",
    "login",
    "logout",
    "fit",
]

# the icons follow the text they stand in: their size is in ``em``, and they sit on its baseline
_ICON: Final = htmx.style(
    flex="none",
    width="1.25em",
    height="1.25em",
    vertical_align="-0.25em",
    overflow="visible",
)
_ICON_SIZES: Final[Mapping[Size, Style | None]] = {
    "small": htmx.style(width="1em", height="1em", vertical_align="-0.125em"),
    "medium": None,
    "large": htmx.style(width="1.5em", height="1.5em", vertical_align="-0.375em"),
}

# every style above, for the application to declare them
STYLES: Final = Styles.of(
    _ICON,
    (style for style in _ICON_SIZES.values() if style is not None),
)


# the shapes are drawn on a 24 by 24 grid with a stroke of 2, round caps and joins, no fill - the
# attributes are of the root, the shapes carry geometry only
def _path(data: str, /) -> Node:
    return svg.path(d=data)


def _line(x1: float, y1: float, x2: float, y2: float, /) -> Node:
    return svg.line(x1=x1, y1=y1, x2=x2, y2=y2)


def _dot(x: float, y: float, /) -> Node:
    # a zero-length line with round caps is a dot of the width of the stroke
    return svg.line(x1=x, y1=y, x2=x, y2=y + 0.01)


def _polyline(*points: tuple[float, float]) -> Node:
    return svg.polyline(points=points)


def _polygon(*points: tuple[float, float]) -> Node:
    return svg.polygon(points=points)


def _circle(cx: float, cy: float, r: float, /) -> Node:
    return svg.circle(cx=cx, cy=cy, r=r)


def _rect(x: float, y: float, width: float, height: float, radius: float = 0, /) -> Node:
    return svg.rect(x=x, y=y, width=width, height=height, rx=radius or False)


def _star_points() -> Sequence[tuple[float, float]]:
    # five points, the upper one straight up, with the inner vertices between them
    angles = [-math.pi / 2 + index * math.pi / 5 for index in range(10)]
    radii = [9.5 if index % 2 == 0 else 4.2 for index in range(10)]
    return [
        (round(12 + radius * math.cos(angle), 2), round(12.8 + radius * math.sin(angle), 2))
        for radius, angle in zip(radii, angles, strict=True)
    ]


_EYE: Final = (
    "M2 12 C5 6.5 8.5 5 12 5 C15.5 5 19 6.5 22 12 C19 17.5 15.5 19 12 19 C8.5 19 5 17.5 2 12 Z"
)

_SHAPES: Final[Mapping[IconName, Sequence[Node]]] = {
    "check": (_polyline((4, 12.5), (9.5, 18), (20, 6.5)),),
    "x": (_line(6, 6, 18, 18), _line(18, 6, 6, 18)),
    "plus": (_line(12, 5, 12, 19), _line(5, 12, 19, 12)),
    "minus": (_line(5, 12, 19, 12),),
    "chevron-left": (_polyline((15, 5), (8, 12), (15, 19)),),
    "chevron-right": (_polyline((9, 5), (16, 12), (9, 19)),),
    "chevron-up": (_polyline((5, 15), (12, 8), (19, 15)),),
    "chevron-down": (_polyline((5, 9), (12, 16), (19, 9)),),
    "arrow-left": (_line(20, 12, 4, 12), _polyline((10, 6), (4, 12), (10, 18))),
    "arrow-right": (_line(4, 12, 20, 12), _polyline((14, 6), (20, 12), (14, 18))),
    "search": (_circle(10.5, 10.5, 6.5), _line(15.5, 15.5, 20, 20)),
    "menu": (_line(4, 6, 20, 6), _line(4, 12, 20, 12), _line(4, 18, 20, 18)),
    "more": (_circle(5, 12, 1.1), _circle(12, 12, 1.1), _circle(19, 12, 1.1)),
    "edit": (
        _path("M4 20 L4.7 15.3 L16 4 L20 8 L8.7 19.3 Z"),
        _line(13.5, 6.5, 17.5, 10.5),
    ),
    "trash": (
        _line(4, 7, 20, 7),
        _path("M6 7 L7 20 H17 L18 7"),
        _path("M9 7 V4 H15 V7"),
        _line(10, 11, 10, 16),
        _line(14, 11, 14, 16),
    ),
    "copy": (_rect(9, 9, 11, 11, 2), _path("M5 15 V5 H15")),
    "info": (_circle(12, 12, 9), _line(12, 11, 12, 16.5), _dot(12, 7.5)),
    "warning": (
        _polygon((12, 3.5), (21.5, 20), (2.5, 20)),
        _line(12, 10, 12, 14),
        _dot(12, 17),
    ),
    "error": (_circle(12, 12, 9), _line(9, 9, 15, 15), _line(15, 9, 9, 15)),
    "success": (_circle(12, 12, 9), _polyline((8, 12.5), (11, 15.5), (16, 9))),
    "user": (
        _circle(12, 8, 4),
        _path("M4 20 C4 15.5 7.5 14 12 14 C16.5 14 20 15.5 20 20"),
    ),
    "users": (
        _circle(9, 8, 3.5),
        _path("M2.5 20 C2.5 16 5.5 14 9 14 C12.5 14 15.5 16 15.5 20"),
        _path("M15.5 4.7 A3.5 3.5 0 0 1 15.5 11.3"),
        _path("M17.5 14.3 C20 14.8 21.5 16.5 21.5 20"),
    ),
    "settings": (
        _line(4, 7, 6.5, 7),
        _circle(9, 7, 2.5),
        _line(11.5, 7, 20, 7),
        _line(4, 17, 12.5, 17),
        _circle(15, 17, 2.5),
        _line(17.5, 17, 20, 17),
    ),
    "home": (
        _polyline((3, 11), (12, 3.5), (21, 11)),
        _path("M5.5 9.5 V20.5 H18.5 V9.5"),
        _path("M10 20.5 V14.5 H14 V20.5"),
    ),
    "external": (
        _path("M14 4 H20 V10"),
        _line(20, 4, 11, 13),
        _path("M18 14 V20 H4 V6 H10"),
    ),
    "download": (
        _line(12, 4, 12, 15),
        _polyline((7, 10.5), (12, 15.5), (17, 10.5)),
        _line(4, 19.5, 20, 19.5),
    ),
    "upload": (
        _line(12, 16, 12, 5),
        _polyline((7, 9.5), (12, 4.5), (17, 9.5)),
        _line(4, 19.5, 20, 19.5),
    ),
    "refresh": (
        _path("M19.5 12 A7.5 7.5 0 1 1 17.3 6.7"),
        _polyline((18.5, 3), (18.5, 7.5), (14, 7.5)),
    ),
    "send": (
        _polygon((21, 3), (3, 10.5), (10.5, 13.5), (13.5, 21)),
        _line(10.5, 13.5, 21, 3),
    ),
    "filter": (_polygon((4, 5), (20, 5), (14, 12), (14, 19), (10, 21), (10, 12)),),
    "calendar": (
        _rect(3.5, 5, 17, 15.5, 2),
        _line(3.5, 10, 20.5, 10),
        _line(8, 3, 8, 7),
        _line(16, 3, 16, 7),
    ),
    "clock": (_circle(12, 12, 9), _polyline((12, 7), (12, 12), (15.5, 14))),
    "eye": (_path(_EYE), _circle(12, 12, 3)),
    "eye-off": (_path(_EYE), _circle(12, 12, 3), _line(3.5, 3.5, 20.5, 20.5)),
    "lock": (_rect(5, 11, 14, 10, 2), _path("M8 11 V8 A4 4 0 0 1 16 8 V11")),
    "mail": (_rect(3, 5, 18, 14, 2), _polyline((3.5, 7), (12, 13.5), (20.5, 7))),
    "bell": (
        _path("M6 10 A6 6 0 0 1 18 10 V16 L20 18.5 H4 L6 16 Z"),
        _line(10, 21.5, 14, 21.5),
    ),
    "star": (_polygon(*_star_points()),),
    "heart": (
        _path(
            "M12 20 C5 15 3 11.5 3 8.5 A4.5 4.5 0 0 1 12 7 "
            "A4.5 4.5 0 0 1 21 8.5 C21 11.5 19 15 12 20 Z"
        ),
    ),
    "link": (
        svg.g(
            _rect(2, 9, 11, 6, 3),
            _rect(11, 9, 11, 6, 3),
            transform="rotate(-45 12 12)",
        ),
    ),
    # a wire bent in three turns, leaning as a clip on a sheet does
    "paperclip": (
        svg.g(
            _path("M10 8 V15 A2 2 0 0 0 14 15 V6 A4 4 0 0 0 6 6 V16 A6 6 0 0 0 18 16 V8"),
            transform="rotate(45 12 12)",
        ),
    ),
    "file": (
        _path("M6 3 H14 L19 8 V21 H6 Z"),
        _polyline((14, 3), (14, 8), (19, 8)),
        _line(9, 13, 16, 13),
        _line(9, 17, 16, 17),
    ),
    "folder": (
        _path(
            "M3 6.5 A1.5 1.5 0 0 1 4.5 5 H9.5 L11.5 7.5 H19.5 A1.5 1.5 0 0 1 21 9 V18.5 "
            "A1.5 1.5 0 0 1 19.5 20 H4.5 A1.5 1.5 0 0 1 3 18.5 Z"
        ),
    ),
    "image": (
        _rect(3, 4, 18, 16, 2),
        _circle(9, 9.5, 1.5),
        _polyline((3.5, 17.5), (9, 12.5), (13.5, 16.5), (16.5, 13.5), (20.5, 17.5)),
    ),
    "login": (
        _path("M14 4 H19 V20 H14"),
        _line(4, 12, 15, 12),
        _polyline((11, 8), (15, 12), (11, 16)),
    ),
    "logout": (
        _path("M10 4 H5 V20 H10"),
        _line(9, 12, 20, 12),
        _polyline((16, 8), (20, 12), (16, 16)),
    ),
    "fit": (
        _path("M4 9 V4 H9"),
        _path("M15 4 H20 V9"),
        _path("M20 15 V20 H15"),
        _path("M9 20 H4 V15"),
    ),
}
ICON_NAMES: Final[Sequence[IconName]] = get_args(IconName.__value__)


def _drawing(name: IconName, /, *, size: Size, label: str | None) -> Node:
    # decoration is hidden from assistive technology, an icon with a label is an image named so
    return svg.svg(
        *_SHAPES[name],
        view_box=(0, 0, 24, 24),
        width=24,
        height=24,
        fill="none",
        stroke="currentColor",
        stroke_width=2,
        stroke_linecap="round",
        stroke_linejoin="round",
        css=[_ICON, *picked(_ICON_SIZES, size, "icon size")],
        focusable=False,
        role=None if label is None else "img",
        aria_label=label,
        aria_hidden=True if label is None else None,
    )


# the decorative icons, the common case, are built once
_DECORATIVE: Final[Mapping[tuple[IconName, Size], Node]] = {
    (name, size): _drawing(name, size=size, label=None) for name in _SHAPES for size in _ICON_SIZES
}


def icon(name: IconName, *, label: str | None = None, size: Size = "medium") -> Node:
    """A small drawn icon, in the colour of the text around it.

    Parameters
    ----------
    name : IconName
        Which icon - one of ``ICON_NAMES``.
    label : str | None
        What the icon says. Left out, the icon is decoration (hidden from assistive technology),
        for one next to a text which says the same; given, it is an image with this name.
    size : Size
        ``1em``, ``1.25em`` or ``1.5em`` - the icon follows the font size of its place.
    """
    if name not in _SHAPES:
        raise MarkupError(f"Unknown icon: {name!r}")

    if label is None:
        if (name, size) not in _DECORATIVE:
            raise MarkupError(f"Unknown icon size: {size!r}")

        return _DECORATIVE[name, size]

    label = accessible_name(label, what="An icon label", hint="leave it out for a decorative icon")
    return _drawing(name, size=size, label=label)
