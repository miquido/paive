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
    "arrow-down",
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
    "sliders",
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
    "scroll-text",
    "brain",
    "database",
    "message-square-code",
    "scan-search",
    "activity",
    "flask",
    "shield-check",
    "app-window",
    "code-xml",
    "bot",
    "workflow",
    "route",
    "wrench",
    "cpu",
    "sparkles",
    "plug",
    "key-round",
    "play",
    "pause",
    "square",
    "loader-circle",
    "history",
    "git-branch",
    "rotate-ccw",
    "thumbs-up",
    "thumbs-down",
    "gauge",
    "panel-left-close",
    "panel-left-open",
    "chevrons-up-down",
    "command",
    "arrow-up-down",
    "grip-vertical",
    "tag",
    "list",
    "code",
]

# the icons have a fixed size, in ``rem`` so that it follows the root and not the text around them;
# ``middle`` centres one on the middle of the lowercase letters of its line, whatever its size, and
# a flex row (a button) centres it itself
_ICON: Final = htmx.style(
    flex="none",
    width="1.25rem",
    height="1.25rem",
    vertical_align="middle",
    overflow="visible",
)
_ICON_SIZES: Final[Mapping[Size, Style | None]] = {
    "small": htmx.style(width="1rem", height="1rem"),
    "medium": None,
    "large": htmx.style(width="1.5rem", height="1.5rem"),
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


def _filled_dot(cx: float, cy: float, /) -> Node:
    return svg.circle(cx=cx, cy=cy, r=0.5, fill="currentColor")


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

_SLIDERS: Final = (
    _line(4, 7, 6.5, 7),
    _circle(9, 7, 2.5),
    _line(11.5, 7, 20, 7),
    _line(4, 17, 12.5, 17),
    _circle(15, 17, 2.5),
    _line(17.5, 17, 20, 17),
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
    "arrow-down": (_line(12, 4, 12, 20), _polyline((6, 14), (12, 20), (18, 14))),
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
    "settings": _SLIDERS,
    "sliders": _SLIDERS,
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
    "scroll-text": (
        _path("M 15 12 H 10"),
        _path("M 15 8 H 10"),
        _path("M 19 17 V 5 A 2 2 0 0 0 17 3 H 4"),
        _path(
            "M 8 21 H 20 A 2 2 0 0 0 22 19 V 18 A 1 1 0 0 0 21 17 H 11 A 1 1 0 0 0 10 18 "
            "V 19 A 2 2 0 1 1 6 19 V 5 A 2 2 0 1 0 2 5 V 7 A 1 1 0 0 0 3 8 H 6"
        ),
    ),
    "brain": (
        _path("M 12 18 V 5"),
        _path("M 15 13 A 4.17 4.17 0 0 1 12 9 A 4.17 4.17 0 0 1 9 13"),
        _path("M 17.707 6.294 A 3 3 0 1 0 12 5 A 3 3 0 1 0 6.293 6.294"),
        _path("M 17.996 5.125 A 4 4 0 0 1 20.522 10.895"),
        _path("M 18 18 A 4 4 0 0 0 20 10.535"),
        _path("M 19.967 17.482 A 4 4 0 1 1 12 17.999 A 4 4 0 1 1 4.033 17.482"),
        _path("M 6 18 A 4 4 0 0 1 4 10.535"),
        _path("M 6.004 5.125 A 4 4 0 0 0 3.478 10.895"),
    ),
    "database": (
        svg.ellipse(cx=12, cy=5, rx=9, ry=3),
        _path("M 3 5 V 19 A 9 3 0 0 0 21 19 V 5"),
        _path("M 3 12 A 9 3 0 0 0 21 12"),
    ),
    "message-square-code": (
        _path(
            "M 22 17 A 2 2 0 0 1 20 19 H 6.828 A 2 2 0 0 0 5.414 19.586 L 3.212 21.788 "
            "A 0.71 0.71 0 0 1 2 21.286 V 5 A 2 2 0 0 1 4 3 H 20 A 2 2 0 0 1 22 5 Z"
        ),
        _path("M 10 8 L 7 11 L 10 14"),
        _path("M 14 14 L 17 11 L 14 8"),
    ),
    "scan-search": (
        _path("M 3 7 V 5 A 2 2 0 0 1 5 3 H 7"),
        _path("M 17 3 H 19 A 2 2 0 0 1 21 5 V 7"),
        _path("M 21 17 V 19 A 2 2 0 0 1 19 21 H 17"),
        _path("M 7 21 H 5 A 2 2 0 0 1 3 19 V 17"),
        _circle(12, 12, 3),
        _path("M 16 16 L 14.1 14.1"),
    ),
    "activity": (
        _path(
            "M 22 12 H 19.52 A 2 2 0 0 0 17.59 13.46 L 15.24 21.82 "
            "A 0.25 0.25 0 0 1 14.76 21.82 L 9.24 2.18 A 0.25 0.25 0 0 0 8.76 2.18 "
            "L 6.41 10.54 A 2 2 0 0 1 4.49 12 H 2"
        ),
    ),
    "flask": (
        _path(
            "M 14 2 V 8 A 2 2 0 0 0 14.245 8.96 L 19.755 19.04 A 2 2 0 0 1 18 22 H 6 "
            "A 2 2 0 0 1 4.245 19.04 L 9.755 8.96 A 2 2 0 0 0 10 8 V 2"
        ),
        _path("M 6.453 15 H 17.547"),
        _path("M 8.5 2 H 15.5"),
    ),
    "shield-check": (
        _path(
            "M 20 13 C 20 18 16.5 20.5 12.34 21.95 A 1 1 0 0 1 11.67 21.94 "
            "C 7.5 20.5 4 18 4 13 V 6 A 1 1 0 0 1 5 5 C 7 5 9.5 3.8 11.24 2.28 "
            "A 1.17 1.17 0 0 1 12.76 2.28 C 14.51 3.81 17 5 19 5 A 1 1 0 0 1 20 6 Z"
        ),
        _path("M 9 12 L 11 14 L 15 10"),
    ),
    "app-window": (
        _rect(2, 4, 20, 16, 2),
        _path("M 14 4 V 8"),
        _path("M 18 4 V 8"),
        _path("M 2 8 H 22"),
    ),
    "code-xml": (
        _path("M 18 16 L 22 12 L 18 8"),
        _path("M 6 8 L 2 12 L 6 16"),
        _path("M 14.5 4 L 9.5 20"),
    ),
    "bot": (
        _path("M 12 8 V 4 H 8"),
        _rect(4, 8, 16, 12, 2),
        _path("M 2 14 H 4"),
        _path("M 20 14 H 22"),
        _path("M 15 13 V 15"),
        _path("M 9 13 V 15"),
    ),
    "workflow": (
        _rect(3, 3, 8, 8, 2),
        _path("M 7 11 V 15 A 2 2 0 0 0 9 17 H 13"),
        _rect(13, 13, 8, 8, 2),
    ),
    "route": (
        _path("M 9 5 H 17.5 A 1 1 0 0 1 17.5 12 H 6.5 A 1 1 0 0 0 6.5 19 H 15"),
        _circle(18, 19, 3),
        _circle(6, 5, 3),
    ),
    "wrench": (
        _path(
            "M 14.7 6.3 A 1 1 0 0 0 14.7 7.7 L 16.3 9.3 A 1 1 0 0 0 17.7 9.3 "
            "L 20.806 6.195 C 21.126 5.873 21.669 5.975 21.789 6.413 "
            "A 6 6 0 0 1 13.53 13.47 L 5.62 21.38 A 1 1 0 0 1 2.621 18.38 L 10.531 10.47 "
            "A 6 6 0 0 1 17.588 2.211 C 18.026 2.331 18.128 2.873 17.807 3.195 Z"
        ),
    ),
    "cpu": (
        _path("M 12 20 V 22"),
        _path("M 12 2 V 4"),
        _path("M 17 20 V 22"),
        _path("M 17 2 V 4"),
        _path("M 2 12 H 4"),
        _path("M 2 17 H 4"),
        _path("M 2 7 H 4"),
        _path("M 20 12 H 22"),
        _path("M 20 17 H 22"),
        _path("M 20 7 H 22"),
        _path("M 7 20 V 22"),
        _path("M 7 2 V 4"),
        _rect(4, 4, 16, 16, 2),
        _rect(8, 8, 8, 8, 1),
    ),
    "sparkles": (
        _path(
            "M 11.017 2.814 A 1 1 0 0 1 12.983 2.814 L 14.034 8.372 "
            "A 2 2 0 0 0 15.628 9.966 L 21.186 11.017 A 1 1 0 0 1 21.186 12.983 "
            "L 15.628 14.034 A 2 2 0 0 0 14.034 15.628 L 12.983 21.186 "
            "A 1 1 0 0 1 11.017 21.186 L 9.966 15.628 A 2 2 0 0 0 8.372 14.034 "
            "L 2.814 12.983 A 1 1 0 0 1 2.814 11.017 L 8.372 9.966 "
            "A 2 2 0 0 0 9.966 8.372 Z"
        ),
        _path("M 20 2 V 6"),
        _path("M 22 4 H 18"),
        _circle(4, 20, 2),
    ),
    "plug": (
        _path("M 12 22 V 17"),
        _path("M 15 8 V 2"),
        _path(
            "M 17 8 A 1 1 0 0 1 18 9 V 13 A 4 4 0 0 1 14 17 H 10 A 4 4 0 0 1 6 13 V 9 "
            "A 1 1 0 0 1 7 8 Z"
        ),
        _path("M 9 8 V 2"),
    ),
    "key-round": (
        _path(
            "M 2.586 17.414 A 2 2 0 0 0 2 18.828 V 21 A 1 1 0 0 0 3 22 H 6 "
            "A 1 1 0 0 0 7 21 V 20 A 1 1 0 0 1 8 19 H 9 A 1 1 0 0 0 10 18 V 17 "
            "A 1 1 0 0 1 11 16 H 11.172 A 2 2 0 0 0 12.586 15.414 L 13.4 14.6 "
            "A 6.5 6.5 0 1 0 9.4 10.6 Z"
        ),
        _filled_dot(16.5, 7.5),
    ),
    "play": (
        _path(
            "M 5 5 A 2 2 0 0 1 8.008 3.272 L 20.005 10.27 A 2 2 0 0 1 20.008 13.728 "
            "L 8.008 20.728 A 2 2 0 0 1 5 19 Z"
        ),
    ),
    "pause": (
        _rect(14, 3, 5, 18, 1),
        _rect(5, 3, 5, 18, 1),
    ),
    "square": (_rect(3, 3, 18, 18, 2),),
    "loader-circle": (_path("M 21 12 A 9 9 0 1 1 14.781 3.44"),),
    "history": (
        _path("M 3 12 A 9 9 0 1 0 12 3 A 9.75 9.75 0 0 0 5.26 5.74 L 3 8"),
        _path("M 3 3 V 8 H 8"),
        _path("M 12 7 V 12 L 16 14"),
    ),
    "git-branch": (
        _path("M 15 6 A 9 9 0 0 0 6 15 V 3"),
        _circle(18, 6, 3),
        _circle(6, 18, 3),
    ),
    "rotate-ccw": (
        _path("M 3 12 A 9 9 0 1 0 12 3 A 9.75 9.75 0 0 0 5.26 5.74 L 3 8"),
        _path("M 3 3 V 8 H 8"),
    ),
    "thumbs-up": (
        _path(
            "M 15 5.88 L 14 10 H 19.83 A 2 2 0 0 1 21.75 12.56 L 19.42 20.56 "
            "A 2 2 0 0 1 17.5 22 H 4 A 2 2 0 0 1 2 20 V 12 A 2 2 0 0 1 4 10 H 6.76 "
            "A 2 2 0 0 0 8.55 8.89 L 12 2 A 3.13 3.13 0 0 1 15 5.88"
        ),
        _path("M 7 10 V 22"),
    ),
    "thumbs-down": (
        _path(
            "M 9 18.12 L 10 14 H 4.17 A 2 2 0 0 1 2.25 11.44 L 4.58 3.44 "
            "A 2 2 0 0 1 6.5 2 H 20 A 2 2 0 0 1 22 4 V 12 A 2 2 0 0 1 20 14 H 17.24 "
            "A 2 2 0 0 0 15.45 15.11 L 12 22 A 3.13 3.13 0 0 1 9 18.12"
        ),
        _path("M 17 14 V 2"),
    ),
    "gauge": (
        _path("M 12 14 L 16 10"),
        _path("M 3.34 19 A 10 10 0 1 1 20.66 19"),
    ),
    "panel-left-close": (
        _rect(3, 3, 18, 18, 2),
        _path("M 9 3 V 21"),
        _path("M 16 15 L 13 12 L 16 9"),
    ),
    "panel-left-open": (
        _rect(3, 3, 18, 18, 2),
        _path("M 9 3 V 21"),
        _path("M 14 9 L 17 12 L 14 15"),
    ),
    "chevrons-up-down": (
        _path("M 7 15 L 12 20 L 17 15"),
        _path("M 7 9 L 12 4 L 17 9"),
    ),
    "command": (
        _path(
            "M 15 6 V 18 A 3 3 0 1 0 18 15 H 6 A 3 3 0 1 0 9 18 V 6 A 3 3 0 1 0 6 9 H 18 "
            "A 3 3 0 1 0 15 6"
        ),
    ),
    "arrow-up-down": (
        _path("M 21 16 L 17 20 L 13 16"),
        _path("M 17 20 V 4"),
        _path("M 3 8 L 7 4 L 11 8"),
        _path("M 7 4 V 20"),
    ),
    "grip-vertical": (
        _circle(9, 12, 1),
        _circle(9, 5, 1),
        _circle(9, 19, 1),
        _circle(15, 12, 1),
        _circle(15, 5, 1),
        _circle(15, 19, 1),
    ),
    "tag": (
        _path(
            "M 12.586 2.586 A 2 2 0 0 0 11.172 2 H 4 A 2 2 0 0 0 2 4 V 11.172 "
            "A 2 2 0 0 0 2.586 12.586 L 11.29 21.29 A 2.426 2.426 0 0 0 14.71 21.29 "
            "L 21.29 14.71 A 2.426 2.426 0 0 0 21.29 11.29 Z"
        ),
        _filled_dot(7.5, 7.5),
    ),
    "list": (
        _dot(3, 6),
        _dot(3, 12),
        _dot(3, 18),
        _line(8, 6, 21, 6),
        _line(8, 12, 21, 12),
        _line(8, 18, 21, 18),
    ),
    "code": (_polyline((16, 18), (22, 12), (16, 6)), _polyline((8, 6), (2, 12), (8, 18))),
}
ICON_NAMES: Final[Sequence[IconName]] = get_args(IconName.__value__)


def drawn(*shapes: Node, size: Size, label: str | None = None) -> Node:
    """An icon of its shapes on the grid of 24, for ``icon`` and the marks of one component alone
    (internal)."""
    # decoration is hidden from assistive technology, an icon with a label is an image named so
    return svg.svg(
        *shapes,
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
    (name, size): drawn(*shapes, size=size)
    for name, shapes in _SHAPES.items()
    for size in _ICON_SIZES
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
        ``1rem``, ``1.25rem`` or ``1.5rem`` - a fixed size, it does not follow the font size of its
        place.
    """
    if name not in _SHAPES:
        raise MarkupError(f"Unknown icon: {name!r}")

    if label is None:
        if (name, size) not in _DECORATIVE:
            raise MarkupError(f"Unknown icon size: {size!r}")

        return _DECORATIVE[name, size]

    label = accessible_name(label, what="An icon label", hint="leave it out for a decorative icon")
    return drawn(*_SHAPES[name], size=size, label=label)
