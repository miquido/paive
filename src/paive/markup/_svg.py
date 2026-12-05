"""The ``svg`` namespace: a small, checked subset of SVG for charts and icons drawn on the server.

Written by hand, unlike the HTML elements: the MDN snapshot the generator reads holds no SVG, and
the subset is closed and curated. It reuses the kinds, the attribute checks and the renderer of the
HTML elements.
"""

from collections.abc import Mapping, MutableMapping, Sequence
from collections.abc import Set as AbstractSet
from typing import Annotated, ClassVar, Final, Literal, TypedDict, Unpack, final

from haiway import Default, Verifier, Verifying

from paive.markup._attributes import (
    STATUS_PREFIX,
    Attributes,
    TagSpec,
    attributes_verifier,
    build_attributes,
    make,
)
from paive.markup._errors import MarkupError
from paive.markup._kinds import Choice, Kind
from paive.markup._nodes import Child, Comment, Node, SvgPart, SvgRoot, flatten
from paive.markup._spec import SPECS
from paive.markup._style import Style
from paive.markup._svg_kinds import (
    Dashes,
    Paint,
    PathData,
    PointList,
    PreserveAspectRatio,
    SvgNumber,
    Transform,
    ViewBox,
)
from paive.markup._values import verified_children

__all__ = ("svg",)

# what every element takes, the identity and accessibility attributes as HTML elements take them
_HTML: Final[Mapping[str, Kind]] = SPECS["div"].attributes
_SHARED_HTML: Final = (
    "id",
    "class",
    "role",
    "aria-label",
    "aria-labelledby",
    "aria-describedby",
    "aria-hidden",
    "tabindex",
)
_NUMBER: Final = SvgNumber()
_SIZE: Final = SvgNumber(percent=True, minimum=0)
_UNIT: Final = SvgNumber(minimum=0, maximum=1)
_COMMON: Final[Mapping[str, Kind]] = {
    **{name: _HTML[name] for name in _SHARED_HTML},
    "fill": Paint(),
    "stroke": Paint(),
    "stroke-width": SvgNumber(minimum=0),
    "stroke-dasharray": Dashes(),
    "stroke-linecap": Choice(values=("butt", "round", "square")),
    "stroke-linejoin": Choice(values=("miter", "round", "bevel")),
    "opacity": _UNIT,
    "fill-opacity": _UNIT,
    "stroke-opacity": _UNIT,
    "transform": Transform(),
    "vector-effect": Choice(values=("non-scaling-stroke", "none")),
    "shape-rendering": Choice(values=("auto", "optimizeSpeed", "crispEdges", "geometricPrecision")),
}
# the keyword of the element functions for each: ``class_`` is ``class``
_COMMON_NAMES: Final[Mapping[str, str]] = {
    ("class_" if name == "class" else name.replace("-", "_")): name for name in _COMMON
}


def _tag(
    tag: str,
    content: Literal["empty", "text", "any"],
    own: Mapping[str, tuple[str, Kind]] | None = None,
) -> TagSpec:
    """The spec of an element: what every element takes and what it takes besides."""
    own = own or {}
    return TagSpec(
        tag=tag,
        content=content,
        attributes={**_COMMON, **dict(own.values())},
        names={**_COMMON_NAMES, **{keyword: name for keyword, (name, _) in own.items()}},
    )


def _text_position() -> Mapping[str, tuple[str, Kind]]:
    return {
        "x": ("x", _NUMBER),
        "y": ("y", _NUMBER),
        "dx": ("dx", _NUMBER),
        "dy": ("dy", _NUMBER),
        "text_anchor": ("text-anchor", Choice(values=("start", "middle", "end"))),
        "dominant_baseline": (
            "dominant-baseline",
            Choice(
                values=(
                    "auto",
                    "alphabetic",
                    "central",
                    "hanging",
                    "ideographic",
                    "mathematical",
                    "middle",
                    "text-bottom",
                    "text-top",
                )
            ),
        ),
    }


_SPECS: Final[Mapping[str, TagSpec]] = {
    "svg": _tag(
        "svg",
        "any",
        {
            "view_box": ("viewBox", ViewBox()),
            "width": ("width", _SIZE),
            "height": ("height", _SIZE),
            "preserve_aspect_ratio": ("preserveAspectRatio", PreserveAspectRatio()),
            "focusable": ("focusable", Choice(values=("false", "true"))),
        },
    ),
    "g": _tag("g", "any"),
    "path": _tag("path", "empty", {"d": ("d", PathData())}),
    "line": _tag(
        "line",
        "empty",
        {name: (name, _NUMBER) for name in ("x1", "y1", "x2", "y2")},
    ),
    "polyline": _tag("polyline", "empty", {"points": ("points", PointList())}),
    "polygon": _tag("polygon", "empty", {"points": ("points", PointList())}),
    "rect": _tag(
        "rect",
        "empty",
        {
            "x": ("x", SvgNumber(percent=True)),
            "y": ("y", SvgNumber(percent=True)),
            "width": ("width", _SIZE),
            "height": ("height", _SIZE),
            "rx": ("rx", SvgNumber(minimum=0)),
            "ry": ("ry", SvgNumber(minimum=0)),
        },
    ),
    "circle": _tag(
        "circle",
        "empty",
        {
            "cx": ("cx", _NUMBER),
            "cy": ("cy", _NUMBER),
            "r": ("r", SvgNumber(minimum=0)),
        },
    ),
    "ellipse": _tag(
        "ellipse",
        "empty",
        {
            "cx": ("cx", _NUMBER),
            "cy": ("cy", _NUMBER),
            "rx": ("rx", SvgNumber(minimum=0)),
            "ry": ("ry", SvgNumber(minimum=0)),
        },
    ),
    "text": _tag("text", "any", _text_position()),
    "tspan": _tag("tspan", "any", _text_position()),
    "title": _tag("title", "text"),
    "desc": _tag("desc", "text"),
}

# what each element holds besides text, set below once the classes exist: the SVG elements are
# found by their exact class, so no HTML element, fragment or subclass is ever one of them
_CHILDREN: Final[MutableMapping[str, AbstractSet[type]]] = {}
# the elements which hold text
_HOLDS_TEXT: Final[AbstractSet[str]] = frozenset({"text", "tspan", "title", "desc"})


def _attributes(tag: str, /) -> Verifying[Attributes]:
    verify: Verifying[Attributes] = attributes_verifier(_SPECS[tag])

    def verified(value: Attributes) -> Attributes:
        # open names are the one thing which the spec does not list: data-* are written by every
        # element, hx-status:* is htmx and has no place here
        if any(name.startswith(STATUS_PREFIX) for name in value):
            raise MarkupError(f"Attribute 'hx-status' is not allowed on <{tag}>")

        return verify(value)

    return verified


def _children(tag: str, /) -> Verifying[Sequence[Node]]:
    holds_text: bool = tag in _HOLDS_TEXT
    empty: bool = _SPECS[tag].content == "empty"

    def verified(value: Sequence[Node]) -> Sequence[Node]:
        if empty and value:
            raise MarkupError(f"<{tag}> takes no children")

        children: Sequence[Node] = verified_children(value)
        allowed: AbstractSet[type] = _CHILDREN[tag]
        for child in children:
            if child is None:
                continue

            if isinstance(child, str | int):
                if not holds_text:
                    raise MarkupError(f"<{tag}> takes elements, not text")

            elif type(child) not in allowed:
                raise MarkupError(f"<{tag}> does not take {type(child).__name__}")

        return children

    return verified


def _build(tag: str, given: Mapping[str, object], /) -> Attributes:
    if given.get("hx_status") is not None:
        raise MarkupError(f"Attribute 'hx_status' is not allowed on <{tag}>")

    return build_attributes(_SPECS[tag], given)


class SvgGlobalAttributes(TypedDict, total=False):
    """The keyword attributes every SVG element takes: identity, accessibility and paint."""

    id: str | Literal[False] | None
    class_: str | Sequence[str | Literal[False] | None] | Literal[False] | None
    css: Style | Sequence[Style] | Literal[False] | None
    data: Mapping[str, str] | Literal[False] | None
    role: str | Sequence[str] | Literal[False] | None
    aria_label: str | Literal[False] | None
    aria_labelledby: str | Sequence[str] | Literal[False] | None
    aria_describedby: str | Sequence[str] | Literal[False] | None
    aria_hidden: bool | None
    tabindex: int | Literal[False] | None
    fill: str | Literal[False] | None
    stroke: str | Literal[False] | None
    stroke_width: int | float | Literal[False] | None
    stroke_dasharray: str | Sequence[int | float] | Literal[False] | None
    stroke_linecap: Literal["butt", "round", "square"] | Literal[False] | None
    stroke_linejoin: Literal["miter", "round", "bevel"] | Literal[False] | None
    opacity: int | float | Literal[False] | None
    fill_opacity: int | float | Literal[False] | None
    stroke_opacity: int | float | Literal[False] | None
    transform: str | Literal[False] | None
    vector_effect: Literal["non-scaling-stroke", "none"] | Literal[False] | None
    shape_rendering: (
        Literal["auto", "optimizeSpeed", "crispEdges", "geometricPrecision"] | Literal[False] | None
    )


class SvgAttributes(SvgGlobalAttributes, total=False):
    """The keyword attributes of the ``<svg>`` root, besides what every element takes."""

    view_box: tuple[int | float, int | float, int | float, int | float] | Literal[False] | None
    width: int | float | str | Literal[False] | None
    height: int | float | str | Literal[False] | None
    preserve_aspect_ratio: str | Literal[False] | None
    focusable: bool | Literal["false", "true"] | None


class SvgPathAttributes(SvgGlobalAttributes, total=False):
    """The keyword attributes of ``svg.path``."""

    d: str | Literal[False] | None


class SvgLineAttributes(SvgGlobalAttributes, total=False):
    """The keyword attributes of ``svg.line``."""

    x1: int | float | Literal[False] | None
    y1: int | float | Literal[False] | None
    x2: int | float | Literal[False] | None
    y2: int | float | Literal[False] | None


class SvgPointsAttributes(SvgGlobalAttributes, total=False):
    """The keyword attributes of ``svg.polyline`` and ``svg.polygon``."""

    points: Sequence[tuple[int | float, int | float]] | Literal[False] | None


class SvgRectAttributes(SvgGlobalAttributes, total=False):
    """The keyword attributes of ``svg.rect``."""

    x: int | float | str | Literal[False] | None
    y: int | float | str | Literal[False] | None
    width: int | float | str | Literal[False] | None
    height: int | float | str | Literal[False] | None
    rx: int | float | Literal[False] | None
    ry: int | float | Literal[False] | None


class SvgCircleAttributes(SvgGlobalAttributes, total=False):
    """The keyword attributes of ``svg.circle``."""

    cx: int | float | Literal[False] | None
    cy: int | float | Literal[False] | None
    r: int | float | Literal[False] | None


class SvgEllipseAttributes(SvgGlobalAttributes, total=False):
    """The keyword attributes of ``svg.ellipse``."""

    cx: int | float | Literal[False] | None
    cy: int | float | Literal[False] | None
    rx: int | float | Literal[False] | None
    ry: int | float | Literal[False] | None


class SvgTextAttributes(SvgGlobalAttributes, total=False):
    """The keyword attributes of ``svg.text`` and ``svg.tspan``."""

    x: int | float | Literal[False] | None
    y: int | float | Literal[False] | None
    dx: int | float | Literal[False] | None
    dy: int | float | Literal[False] | None
    text_anchor: Literal["start", "middle", "end"] | Literal[False] | None
    dominant_baseline: (
        Literal[
            "auto",
            "alphabetic",
            "central",
            "hanging",
            "ideographic",
            "mathematical",
            "middle",
            "text-bottom",
            "text-top",
        ]
        | Literal[False]
        | None
    )


class Svg(SvgRoot):
    """The ``<svg>`` element as a node, made by ``svg.svg``."""

    tag: ClassVar[str] = "svg"
    attributes: Annotated[Mapping[str, str | bool], Verifier(_attributes("svg"))] = Default(
        factory=dict[str, str | bool]
    )
    children: Annotated[Sequence[Node], Verifier(_children("svg"))] = ()

    def parts(self) -> tuple[str, Mapping[str, str | bool], Sequence[Node]]:
        """The tag, attributes and children of the element, as the renderer reads them."""
        return self.tag, self.attributes, self.children


class SvgG(SvgPart):
    """The ``<g>`` element as a node, made by ``svg.g``."""

    tag: ClassVar[str] = "g"
    attributes: Annotated[Mapping[str, str | bool], Verifier(_attributes("g"))] = Default(
        factory=dict[str, str | bool]
    )
    children: Annotated[Sequence[Node], Verifier(_children("g"))] = ()

    def parts(self) -> tuple[str, Mapping[str, str | bool], Sequence[Node]]:
        """The tag, attributes and children of the element, as the renderer reads them."""
        return self.tag, self.attributes, self.children


class SvgPath(SvgPart):
    """The ``<path>`` element as a node, made by ``svg.path``."""

    tag: ClassVar[str] = "path"
    attributes: Annotated[Mapping[str, str | bool], Verifier(_attributes("path"))] = Default(
        factory=dict[str, str | bool]
    )
    children: Annotated[Sequence[Node], Verifier(_children("path"))] = ()

    def parts(self) -> tuple[str, Mapping[str, str | bool], Sequence[Node]]:
        """The tag, attributes and children of the element, as the renderer reads them."""
        return self.tag, self.attributes, self.children


class SvgLine(SvgPart):
    """The ``<line>`` element as a node, made by ``svg.line``."""

    tag: ClassVar[str] = "line"
    attributes: Annotated[Mapping[str, str | bool], Verifier(_attributes("line"))] = Default(
        factory=dict[str, str | bool]
    )
    children: Annotated[Sequence[Node], Verifier(_children("line"))] = ()

    def parts(self) -> tuple[str, Mapping[str, str | bool], Sequence[Node]]:
        """The tag, attributes and children of the element, as the renderer reads them."""
        return self.tag, self.attributes, self.children


class SvgPolyline(SvgPart):
    """The ``<polyline>`` element as a node, made by ``svg.polyline``."""

    tag: ClassVar[str] = "polyline"
    attributes: Annotated[Mapping[str, str | bool], Verifier(_attributes("polyline"))] = Default(
        factory=dict[str, str | bool]
    )
    children: Annotated[Sequence[Node], Verifier(_children("polyline"))] = ()

    def parts(self) -> tuple[str, Mapping[str, str | bool], Sequence[Node]]:
        """The tag, attributes and children of the element, as the renderer reads them."""
        return self.tag, self.attributes, self.children


class SvgPolygon(SvgPart):
    """The ``<polygon>`` element as a node, made by ``svg.polygon``."""

    tag: ClassVar[str] = "polygon"
    attributes: Annotated[Mapping[str, str | bool], Verifier(_attributes("polygon"))] = Default(
        factory=dict[str, str | bool]
    )
    children: Annotated[Sequence[Node], Verifier(_children("polygon"))] = ()

    def parts(self) -> tuple[str, Mapping[str, str | bool], Sequence[Node]]:
        """The tag, attributes and children of the element, as the renderer reads them."""
        return self.tag, self.attributes, self.children


class SvgRect(SvgPart):
    """The ``<rect>`` element as a node, made by ``svg.rect``."""

    tag: ClassVar[str] = "rect"
    attributes: Annotated[Mapping[str, str | bool], Verifier(_attributes("rect"))] = Default(
        factory=dict[str, str | bool]
    )
    children: Annotated[Sequence[Node], Verifier(_children("rect"))] = ()

    def parts(self) -> tuple[str, Mapping[str, str | bool], Sequence[Node]]:
        """The tag, attributes and children of the element, as the renderer reads them."""
        return self.tag, self.attributes, self.children


class SvgCircle(SvgPart):
    """The ``<circle>`` element as a node, made by ``svg.circle``."""

    tag: ClassVar[str] = "circle"
    attributes: Annotated[Mapping[str, str | bool], Verifier(_attributes("circle"))] = Default(
        factory=dict[str, str | bool]
    )
    children: Annotated[Sequence[Node], Verifier(_children("circle"))] = ()

    def parts(self) -> tuple[str, Mapping[str, str | bool], Sequence[Node]]:
        """The tag, attributes and children of the element, as the renderer reads them."""
        return self.tag, self.attributes, self.children


class SvgEllipse(SvgPart):
    """The ``<ellipse>`` element as a node, made by ``svg.ellipse``."""

    tag: ClassVar[str] = "ellipse"
    attributes: Annotated[Mapping[str, str | bool], Verifier(_attributes("ellipse"))] = Default(
        factory=dict[str, str | bool]
    )
    children: Annotated[Sequence[Node], Verifier(_children("ellipse"))] = ()

    def parts(self) -> tuple[str, Mapping[str, str | bool], Sequence[Node]]:
        """The tag, attributes and children of the element, as the renderer reads them."""
        return self.tag, self.attributes, self.children


class SvgText(SvgPart):
    """The ``<text>`` element as a node, made by ``svg.text``."""

    tag: ClassVar[str] = "text"
    attributes: Annotated[Mapping[str, str | bool], Verifier(_attributes("text"))] = Default(
        factory=dict[str, str | bool]
    )
    children: Annotated[Sequence[Node], Verifier(_children("text"))] = ()

    def parts(self) -> tuple[str, Mapping[str, str | bool], Sequence[Node]]:
        """The tag, attributes and children of the element, as the renderer reads them."""
        return self.tag, self.attributes, self.children


class SvgTspan(SvgPart):
    """The ``<tspan>`` element as a node, made by ``svg.tspan``."""

    tag: ClassVar[str] = "tspan"
    attributes: Annotated[Mapping[str, str | bool], Verifier(_attributes("tspan"))] = Default(
        factory=dict[str, str | bool]
    )
    children: Annotated[Sequence[Node], Verifier(_children("tspan"))] = ()

    def parts(self) -> tuple[str, Mapping[str, str | bool], Sequence[Node]]:
        """The tag, attributes and children of the element, as the renderer reads them."""
        return self.tag, self.attributes, self.children


class SvgTitle(SvgPart):
    """The ``<title>`` element as a node, made by ``svg.title``."""

    tag: ClassVar[str] = "title"
    attributes: Annotated[Mapping[str, str | bool], Verifier(_attributes("title"))] = Default(
        factory=dict[str, str | bool]
    )
    children: Annotated[Sequence[Node], Verifier(_children("title"))] = ()

    def parts(self) -> tuple[str, Mapping[str, str | bool], Sequence[Node]]:
        """The tag, attributes and children of the element, as the renderer reads them."""
        return self.tag, self.attributes, self.children


class SvgDesc(SvgPart):
    """The ``<desc>`` element as a node, made by ``svg.desc``."""

    tag: ClassVar[str] = "desc"
    attributes: Annotated[Mapping[str, str | bool], Verifier(_attributes("desc"))] = Default(
        factory=dict[str, str | bool]
    )
    children: Annotated[Sequence[Node], Verifier(_children("desc"))] = ()

    def parts(self) -> tuple[str, Mapping[str, str | bool], Sequence[Node]]:
        """The tag, attributes and children of the element, as the renderer reads them."""
        return self.tag, self.attributes, self.children


_SHAPES: Final[AbstractSet[type]] = frozenset(
    {SvgPath, SvgLine, SvgPolyline, SvgPolygon, SvgRect, SvgCircle, SvgEllipse}
)
_CONTAINED: Final[AbstractSet[type]] = frozenset(
    {SvgG, SvgText, SvgTitle, SvgDesc, Comment} | _SHAPES
)
_CHILDREN.update(
    {
        "svg": _CONTAINED,
        "g": _CONTAINED,
        "text": frozenset({SvgTspan}),
        "tspan": frozenset({SvgTspan}),
        "title": frozenset(),
        "desc": frozenset(),
        **{tag: frozenset() for tag in ("path", "line", "polyline", "polygon", "rect", "circle")},
        "ellipse": frozenset(),
    }
)


def _contained(children: Sequence[Child], /) -> Sequence[Node]:
    # fragments are spliced in, so that what they hold is checked as if written in place
    return flatten(children, splice=True)


@final
class svg:
    """Drawings as inline SVG: a small, checked subset of the elements, for charts and icons.

    ``svg.svg`` is the root and stands wherever HTML content does; every other element belongs
    inside one and is refused when rendered anywhere else. Numbers are finite and written to three
    decimals, paints are ``none``, ``currentColor`` or a hex colour (colours of the design are
    given by ``css=`` styles, which take ``fill`` and ``stroke``), and there are no links, handlers,
    scripts, images or references. ``title``, ``desc`` take text only, ``text`` and ``tspan`` text
    and ``tspan``; shapes take no children. Attributes are keywords: ``view_box`` is ``viewBox``.
    """

    @staticmethod
    def svg(*children: Child, **attributes: Unpack[SvgAttributes]) -> Svg:
        """The ``<svg>`` root, which takes ``g``, shapes, ``text``, ``title`` and ``desc``."""
        return make(Svg, attributes=_build("svg", attributes), children=_contained(children))

    @staticmethod
    def g(*children: Child, **attributes: Unpack[SvgGlobalAttributes]) -> SvgG:
        """The ``<g>`` element, a group which takes what the root takes."""
        return make(SvgG, attributes=_build("g", attributes), children=_contained(children))

    @staticmethod
    def path(**attributes: Unpack[SvgPathAttributes]) -> SvgPath:
        """The ``<path>`` element, ``d`` being checked path data.

        Parameters
        ----------
        **attributes : Unpack[SvgPathAttributes]
            The attributes of the element, as keywords; ``d`` is the path data, checked when built.

        Returns
        -------
        SvgPath
            The element, which takes no children.
        """
        return make(SvgPath, attributes=_build("path", attributes))

    @staticmethod
    def line(**attributes: Unpack[SvgLineAttributes]) -> SvgLine:
        """The ``<line>`` element, drawn from ``(x1, y1)`` to ``(x2, y2)``.

        Parameters
        ----------
        **attributes : Unpack[SvgLineAttributes]
            The attributes of the element, as keywords.

        Returns
        -------
        SvgLine
            The element, which takes no children.
        """
        return make(SvgLine, attributes=_build("line", attributes))

    @staticmethod
    def polyline(**attributes: Unpack[SvgPointsAttributes]) -> SvgPolyline:
        """The ``<polyline>`` element, ``points`` being a sequence of ``(x, y)`` pairs."""
        return make(SvgPolyline, attributes=_build("polyline", attributes))

    @staticmethod
    def polygon(**attributes: Unpack[SvgPointsAttributes]) -> SvgPolygon:
        """The ``<polygon>`` element, ``points`` being a sequence of ``(x, y)`` pairs."""
        return make(SvgPolygon, attributes=_build("polygon", attributes))

    @staticmethod
    def rect(**attributes: Unpack[SvgRectAttributes]) -> SvgRect:
        """The ``<rect>`` element, a rectangle with optionally rounded corners (``rx``, ``ry``).

        Parameters
        ----------
        **attributes : Unpack[SvgRectAttributes]
            The attributes of the element, as keywords.

        Returns
        -------
        SvgRect
            The element, which takes no children.
        """
        return make(SvgRect, attributes=_build("rect", attributes))

    @staticmethod
    def circle(**attributes: Unpack[SvgCircleAttributes]) -> SvgCircle:
        """The ``<circle>`` element, a circle of radius ``r`` around ``(cx, cy)``.

        Parameters
        ----------
        **attributes : Unpack[SvgCircleAttributes]
            The attributes of the element, as keywords.

        Returns
        -------
        SvgCircle
            The element, which takes no children.
        """
        return make(SvgCircle, attributes=_build("circle", attributes))

    @staticmethod
    def ellipse(**attributes: Unpack[SvgEllipseAttributes]) -> SvgEllipse:
        """The ``<ellipse>`` element, an ellipse of radii ``rx`` and ``ry`` around ``(cx, cy)``.

        Parameters
        ----------
        **attributes : Unpack[SvgEllipseAttributes]
            The attributes of the element, as keywords.

        Returns
        -------
        SvgEllipse
            The element, which takes no children.
        """
        return make(SvgEllipse, attributes=_build("ellipse", attributes))

    @staticmethod
    def text(
        *children: str | int | SvgTspan | None, **attributes: Unpack[SvgTextAttributes]
    ) -> SvgText:
        """The ``<text>`` element, which takes text and ``tspan``.

        Parameters
        ----------
        *children : str | int | SvgTspan | None
            Text, numbers and nested ``tspan`` elements; ``None`` is left out.
        **attributes : Unpack[SvgTextAttributes]
            The attributes of the element, as keywords.

        Returns
        -------
        SvgText
            The element.
        """
        return make(SvgText, attributes=_build("text", attributes), children=flatten(children))

    @staticmethod
    def tspan(
        *children: str | int | SvgTspan | None, **attributes: Unpack[SvgTextAttributes]
    ) -> SvgTspan:
        """The ``<tspan>`` element, which takes text and ``tspan``.

        Parameters
        ----------
        *children : str | int | SvgTspan | None
            Text, numbers and nested ``tspan`` elements; ``None`` is left out.
        **attributes : Unpack[SvgTextAttributes]
            The attributes of the element, as keywords.

        Returns
        -------
        SvgTspan
            The element.
        """
        return make(SvgTspan, attributes=_build("tspan", attributes), children=flatten(children))

    @staticmethod
    def title(*children: str | int | None, **attributes: Unpack[SvgGlobalAttributes]) -> SvgTitle:
        """The ``<title>`` element, the name of the drawing or of a part of it. Text only."""
        return make(SvgTitle, attributes=_build("title", attributes), children=flatten(children))

    @staticmethod
    def desc(*children: str | int | None, **attributes: Unpack[SvgGlobalAttributes]) -> SvgDesc:
        """The ``<desc>`` element, the longer description of the drawing. Text only."""
        return make(SvgDesc, attributes=_build("desc", attributes), children=flatten(children))
