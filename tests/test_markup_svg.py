import re
from collections.abc import Mapping, MutableSequence, Sequence, Set
from html.parser import HTMLParser
from typing import Any, Literal, get_args, get_origin, get_type_hints

import html5lib
import pytest
from haiway import ValidationError
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

import paive.markup
from paive.markup import MarkupError, htmx, render, svg
from paive.markup._elements import Div
from paive.markup._kinds import Choice
from paive.markup._nodes import Element
from paive.markup._svg import (
    _SPECS,
    Svg,
    SvgAttributes,
    SvgCircleAttributes,
    SvgEllipseAttributes,
    SvgG,
    SvgGlobalAttributes,
    SvgLineAttributes,
    SvgPathAttributes,
    SvgPointsAttributes,
    SvgPolyline,
    SvgRect,
    SvgRectAttributes,
    SvgTextAttributes,
)

HOSTILE = '"><script>alert(1)</script>'
BAR = htmx.style(fill="var(--pv-accent)", stroke="var(--pv-border)")


def test_the_example_renders_as_written() -> None:
    chart = htmx.figure(
        svg.svg(
            svg.title("Sales"),
            svg.rect(x=0, y=0, width=10, height=20, css=BAR),
            view_box=(0, 0, 100, 50),
            role="img",
            aria_labelledby="t",
        )
    )

    assert render(chart) == (
        '<figure><svg viewBox="0 0 100 50" role="img" aria-labelledby="t"><title>Sales</title>'
        f'<rect x="0" y="0" width="10" height="20" class="{BAR.name}"></rect></svg></figure>'
    )


def test_every_element_renders() -> None:
    drawing = svg.svg(
        svg.g(svg.circle(cx=5, cy=5, r=2.5), id="group"),
        svg.line(x1=0, y1=0, x2=10, y2=-10),
        svg.polyline(points=[(0, 0), (1, 1.5)]),
        svg.polygon(points=[(0, 0), (1, 1), (0, 2)]),
        svg.ellipse(cx=1, cy=2, rx=3, ry=4),
        svg.path(d="M0,0 L10 10 Z"),
        svg.text("Total ", svg.tspan("42", dy=-1, text_anchor="end"), x=1, y=2),
        svg.desc("About"),
        htmx.comment("note"),
        None,
    )

    assert render(drawing) == (
        "<svg>"
        '<g id="group"><circle cx="5" cy="5" r="2.5"></circle></g>'
        '<line x1="0" y1="0" x2="10" y2="-10"></line>'
        '<polyline points="0,0 1,1.5"></polyline>'
        '<polygon points="0,0 1,1 0,2"></polygon>'
        '<ellipse cx="1" cy="2" rx="3" ry="4"></ellipse>'
        '<path d="M0,0 L10 10 Z"></path>'
        '<text x="1" y="2">Total <tspan dy="-1" text-anchor="end">42</tspan></text>'
        "<desc>About</desc><!--note-->"
        "</svg>"
    )


def test_attribute_names_keep_their_case() -> None:
    markup = render(
        svg.svg(
            view_box=(0, 0, 10, 10),
            preserve_aspect_ratio="xMidYMid slice",
            focusable=False,
            width="100%",
            height=5,
        )
    )

    assert markup == (
        '<svg viewBox="0 0 10 10" preserveAspectRatio="xMidYMid slice" focusable="false" '
        'width="100%" height="5"></svg>'
    )
    # an HTML parser keeps what the page writes: the names are the ones of SVG
    parsed = html5lib.parseFragment(markup, container="div", treebuilder="etree")
    (element,) = list(parsed)
    assert element.tag.endswith("svg")
    assert "viewBox" in element.attrib
    assert "preserveAspectRatio" in element.attrib


def test_common_attributes_are_written_as_svg_names() -> None:
    markup = render(
        svg.svg(
            svg.g(
                fill="#0a7",
                stroke="currentColor",
                stroke_width=2,
                stroke_dasharray=[4, 2.5],
                stroke_linecap="round",
                stroke_linejoin="bevel",
                opacity=0.5,
                fill_opacity=1,
                stroke_opacity=0,
                transform="translate(1 2) rotate(45, 5, 5) scale(2)",
                vector_effect="non-scaling-stroke",
                shape_rendering="crispEdges",
                tabindex=0,
                aria_label="Group",
                aria_describedby="d",
                class_=["a", None, "b"],
                data={"k": "v"},
                role="group",
            )
        )
    )

    assert markup == (
        '<svg><g fill="#0a7" stroke="currentColor" stroke-width="2" stroke-dasharray="4 2.5" '
        'stroke-linecap="round" stroke-linejoin="bevel" opacity="0.5" fill-opacity="1" '
        'stroke-opacity="0" transform="translate(1 2) rotate(45, 5, 5) scale(2)" '
        'vector-effect="non-scaling-stroke" shape-rendering="crispEdges" tabindex="0" '
        'aria-label="Group" aria-describedby="d" class="a b" data-k="v" role="group"></g></svg>'
    )


def test_numbers_are_compact() -> None:
    def written(value: Any) -> str:
        return render(svg.svg(svg.circle(r=value))).removeprefix('<svg><circle r="')[
            : -len('"></circle></svg>')
        ]

    assert written(1.0) == "1"
    assert written(0.1 + 0.2) == "0.3"
    assert written(1.0000000002) == "1"
    assert written(2.50049) == "2.5"
    assert written(2.5006) == "2.501"
    assert written(0) == "0"
    assert written(1_000_000) == "1000000"
    assert render(svg.svg(svg.circle(cx=-0.0001))) == '<svg><circle cx="0"></circle></svg>'
    assert render(svg.svg(svg.circle(cx=-2.5))) == '<svg><circle cx="-2.5"></circle></svg>'


@pytest.mark.parametrize(
    "value",
    [float("nan"), float("inf"), -float("inf"), True, "1", type(None), 10**30, 1e300, [1]],
)
def test_bad_numbers_are_refused(value: Any) -> None:
    with pytest.raises(MarkupError):
        svg.circle(cx=value)


def test_ranges_are_held() -> None:
    for call in (
        lambda: svg.circle(r=-1),
        lambda: svg.rect(width=-1),
        lambda: svg.rect(rx=-0.5),
        lambda: svg.g(opacity=1.5),
        lambda: svg.g(fill_opacity=-0.1),
        lambda: svg.g(stroke_width=-1),
        lambda: svg.svg(width="-5%"),
        lambda: svg.svg(width="10px"),
        lambda: svg.circle(cx="50%"),  # only sizes and positions of a rect take percentages
        lambda: svg.g(tabindex="x"),  # pyright: ignore[reportArgumentType]
    ):
        with pytest.raises(MarkupError):
            call()

    assert svg.rect(x="50%", y="-10%", width="100%", height=0)


@pytest.mark.parametrize(
    "box",
    [
        (0, 0, 0, 10),
        (0, 0, 10, -1),
        (0, 0, 10),
        (0, 0, 10, 10, 10),
        [0, 0, 10, 10],
        "0 0 10 10",
        (0, 0, float("nan"), 10),
        (0, 0, True, 10),
        (0, 0, "10", 10),
        type(None),
    ],
)
def test_bad_view_boxes_are_refused(box: Any) -> None:
    with pytest.raises(MarkupError):
        svg.svg(view_box=box)


@pytest.mark.parametrize(
    "aspect", ["", "xMidYMid  meet", "xmidymid", "xMidYMid fill", "none meet x", "<"]
)
def test_bad_aspect_ratios_are_refused(aspect: str) -> None:
    with pytest.raises(MarkupError):
        svg.svg(preserve_aspect_ratio=aspect)


@pytest.mark.parametrize("aspect", ["none", "xMinYMax", "xMidYMid meet", "xMaxYMin slice"])
def test_aspect_ratios_are_accepted(aspect: str) -> None:
    assert f'preserveAspectRatio="{aspect}"' in render(svg.svg(preserve_aspect_ratio=aspect))


@pytest.mark.parametrize(
    "data",
    [
        "",
        " ",
        "L0 0",
        "M0 0 <script>",
        'M0 0"',
        "M0 0 url(#a)",
        "M0 0 &amp;",
        "M0 0;",
        "M0 0 x",
        "M0 0\x00",
        "M0 0 \u202e",
        "M" + "0 " * 40000,
        type(None),
        12,
    ],
)
def test_bad_path_data_is_refused(data: Any) -> None:
    with pytest.raises(MarkupError):
        svg.path(d=data)


def test_path_data_is_accepted() -> None:
    for data in (
        "M0 0",
        " M 0,0 L 1.5-2 h3 V4 C1 2 3 4 5 6 S1 2 3 4 Q1 2 3 4 T5 6 A1 1 0 0 1 2 2 Z",
        "m1e2 3E-2z",
    ):
        assert render(svg.svg(svg.path(d=data))) == f'<svg><path d="{data}"></path></svg>'


@pytest.mark.parametrize(
    "paint",
    [
        "",
        "red",
        "url(#a)",
        "url(https://evil.test/x.svg#a)",
        "var(--pv-accent)",
        "#12",
        "#12345",
        "#1234567",
        "#gggggg",
        "rgb(0,0,0)",
        "NONE",
        "currentcolor",
        "none;stroke:red",
        '#fff"',
        "#fff ",
        7,
        True,
    ],
)
def test_bad_paints_are_refused(paint: Any) -> None:
    for name in ("fill", "stroke"):
        with pytest.raises(MarkupError):
            svg.g(**{name: paint})


@pytest.mark.parametrize("paint", ["none", "currentColor", "#abc", "#abcd", "#aabbcc", "#AABBCC80"])
def test_paints_are_accepted(paint: str) -> None:
    assert f'fill="{paint}"' in render(svg.svg(svg.g(fill=paint)))


@pytest.mark.parametrize(
    "transform",
    [
        "",
        "translate()",
        "translate(1 2 3)",
        "rotate(1 2)",
        "matrix(1 2 3)",
        "skewX(1 2)",
        "translate(a)",
        "scale(1) foo(2)",
        "url(#a)",
        "translate(1) )",
        "translate(1;2)",
        "translate((1))",
        "scale(1) <",
        "translate(1)" * 400,
        5,
    ],
)
def test_bad_transforms_are_refused(transform: Any) -> None:
    with pytest.raises(MarkupError):
        svg.g(transform=transform)


@pytest.mark.parametrize(
    "transform",
    [
        "translate(10)",
        "translate(10,20)",
        "scale(2) translate(-1.5e1 .5)",
        "rotate(45)",
        "rotate(45 10 10)",
        "matrix(1 0 0 1 5 5)",
        "skewX(10) skewY(-10)",
        "  translate( 1 , 2 ) ,scale(3)  ",
    ],
)
def test_transforms_are_accepted(transform: str) -> None:
    assert f'transform="{transform}"' in render(svg.svg(svg.g(transform=transform)))


def test_points_and_dashes_are_checked() -> None:
    for points in (
        "0,0 1,1",
        [(0, 0), (1,)],
        [(0, 0, 1)],
        [1, 2],
        [(0, "1")],
        [(0, float("inf"))],
        5,
    ):
        with pytest.raises(MarkupError):
            svg.polyline(points=points)  # pyright: ignore[reportArgumentType]

    assert render(svg.svg(svg.polygon(points=[]))) == "<svg><polygon></polygon></svg>"
    for dashes in ("4,,2", "-1", "4 2 x", "none 4", [-1], ["4"], 4, "4" * 3000):
        with pytest.raises(MarkupError):
            svg.g(stroke_dasharray=dashes)  # pyright: ignore[reportArgumentType]

    assert 'stroke-dasharray="none"' in render(svg.svg(svg.g(stroke_dasharray="none")))
    assert 'stroke-dasharray="4,2"' in render(svg.svg(svg.g(stroke_dasharray="4,2")))


def test_choices_are_closed() -> None:
    for call in (
        lambda: svg.g(stroke_linecap="arrow"),
        lambda: svg.g(stroke_linejoin="miter-clip"),
        lambda: svg.g(vector_effect="fixed-position"),
        lambda: svg.g(shape_rendering="fast"),
        lambda: svg.text(text_anchor="left"),
        lambda: svg.text(dominant_baseline="top"),
        lambda: svg.svg(focusable="auto"),
    ):
        with pytest.raises(MarkupError):
            call()  # pyright: ignore[reportArgumentType]

    for baseline in (
        "auto",
        "alphabetic",
        "central",
        "hanging",
        "ideographic",
        "mathematical",
        "middle",
        "text-bottom",
        "text-top",
    ):
        assert f'dominant-baseline="{baseline}"' in render(
            svg.svg(svg.text(dominant_baseline=baseline))
        )  # pyright: ignore[reportArgumentType]

    assert 'focusable="true"' in render(svg.svg(focusable=True))


@pytest.mark.parametrize(
    "attribute",
    [
        "href",
        "xlink_href",
        "onclick",
        "onload",
        "style",
        "xmlns",
        "clip_path",
        "filter",
        "mask",
        "marker_end",
        "begin",
        "hx_get",
        "hx_status",
        "hx_on",
        "srcdoc",
        "lang",
        "title",
        "viewBox",
        "stroke-width",
        "x y",
        "d",
    ],
)
def test_unknown_attributes_are_refused(attribute: str) -> None:
    for build in (svg.rect, svg.g, svg.title, svg.text):
        value: Any = {404: "a"} if attribute == "hx_status" else "x"
        with pytest.raises(MarkupError):
            build(**{attribute: value})

    with pytest.raises(MarkupError):
        svg.svg(**{attribute: value})


def test_attributes_belong_to_their_element() -> None:
    for call in (
        lambda: svg.rect(d="M0 0"),
        lambda: svg.path(x=1),
        lambda: svg.circle(width=1),
        lambda: svg.g(view_box=(0, 0, 1, 1)),
        lambda: svg.line(points=[(0, 0)]),
        lambda: svg.rect(text_anchor="start"),
        lambda: svg.svg(x=1),
    ):
        with pytest.raises(MarkupError):
            call()  # pyright: ignore[reportCallIssue]


def test_nothing_is_offered_which_loads_or_runs() -> None:
    for name in (
        "a",
        "image",
        "use",
        "script",
        "style",
        "foreignObject",
        "foreign_object",
        "animate",
        "set",
        "filter",
        "mask",
        "clipPath",
        "symbol",
        "defs",
        "pattern",
        "linearGradient",
        "marker",
    ):
        assert not hasattr(svg, name)

    offered = {name for name in vars(svg) if not name.startswith("_")}
    assert offered == {
        "svg",
        "g",
        "path",
        "line",
        "polyline",
        "polygon",
        "rect",
        "circle",
        "ellipse",
        "text",
        "tspan",
        "title",
        "desc",
    }
    # no attribute of any element can hold a reference, a handler or inline style
    for spec in _SPECS.values():
        for name in spec.kinds():
            assert not name.startswith(("on", "xlink", "hx", "aria-hidden-")), name
            assert name not in {"href", "style", "src", "xmlns", "clip-path", "mask", "filter"}


def test_data_attributes_are_checked_as_html_ones_are() -> None:
    assert 'data-k="v"' in render(svg.svg(svg.g(data={"k": "v"})))
    for key in ("hx-get", "HX", "a b", 'a"', ""):
        with pytest.raises(MarkupError):
            svg.g(data={key: "x"})

    with pytest.raises(MarkupError):
        svg.g(data="x")  # pyright: ignore[reportArgumentType]


def test_aria_rules_hold_as_for_html() -> None:
    with pytest.raises(MarkupError):
        svg.g(aria_hidden=True, tabindex=0)

    assert 'aria-hidden="true"' in render(svg.svg(svg.g(aria_hidden=True)))
    with pytest.raises(MarkupError):
        svg.g(role="nonsense")  # pyright: ignore[reportArgumentType]

    # SVG elements are named without a role, unless one given prohibits it
    for tag in _SPECS:
        assert getattr(svg, tag)(aria_label="n").attributes["aria-label"] == "n"

    assert 'aria-label="n"' in render(svg.svg(aria_label="n", role="img"))
    with pytest.raises(MarkupError, match='role "presentation"'):
        svg.g(role="presentation", aria_label="n")


def test_styles_are_classes_after_those_given() -> None:
    other = htmx.style(opacity=0.5)
    markup = render(svg.svg(svg.rect(class_="mine", css=[BAR, other, BAR])))

    assert f'class="mine {BAR.name} {other.name}"' in markup
    with pytest.raises(MarkupError):
        svg.rect(css="fill: red")  # pyright: ignore[reportArgumentType]


def test_svg_properties_are_css_properties() -> None:
    style = htmx.style(
        fill="var(--pv-accent)",
        fill_opacity=0.5,
        stroke="currentColor",
        stroke_width=2,
        stroke_dasharray="4 2",
        stroke_dashoffset="2px",
        stroke_linecap="round",
        stroke_linejoin="round",
        stroke_opacity=1,
        paint_order="stroke fill",
        vector_effect="non-scaling-stroke",
        shape_rendering="crispEdges",
        text_anchor="middle",
        dominant_baseline="middle",
        font_size="12px",
        font_weight=600,
        when={":hover": {"fill": "var(--pv-accent-strong)"}},
    )

    assert style.name.startswith("pv-")
    for declaration in (
        "fill:var(--pv-accent)",
        "stroke-dasharray:4 2",
        "stroke-width:2",
        "paint-order:stroke fill",
        "vector-effect:non-scaling-stroke",
        "dominant-baseline:middle",
    ):
        assert declaration in style.css


def test_titles_descriptions_and_text_are_escaped() -> None:
    markup = render(
        svg.svg(
            svg.title(HOSTILE),
            svg.desc(HOSTILE),
            svg.text(HOSTILE, svg.tspan("</text><script>")),
            svg.g(aria_label=HOSTILE),
        )
    )

    assert "<script>" not in markup
    assert markup.count("&lt;script&gt;") == 5
    assert 'aria-label="&quot;&gt;&lt;script&gt;alert(1)&lt;/script&gt;"' in markup
    assert render(svg.svg(svg.title("a\x00b"))) == "<svg><title>a�b</title></svg>"
    assert render(svg.svg(svg.text(5, 6))) == "<svg><text>56</text></svg>"


def test_content_rules() -> None:
    for call in (
        lambda: svg.title(svg.desc("x")),
        lambda: svg.desc(svg.tspan("x")),
        lambda: svg.title(1.5),
        lambda: svg.title(True),
        lambda: svg.text(svg.rect()),
        lambda: svg.text(svg.text("x")),
        lambda: svg.text(htmx.b("x")),
        lambda: svg.tspan(object()),
        lambda: svg.text(htmx.comment("x")),
        lambda: svg.svg("text"),
        lambda: svg.g("text"),
        lambda: svg.svg(1),
        lambda: svg.svg(True),
        lambda: svg.svg(object()),
        lambda: svg.svg(svg.tspan("x")),
        lambda: svg.g(svg.svg()),
        lambda: svg.svg(svg.svg()),
        lambda: svg.rect("x"),
        lambda: svg.path(None),
    ):
        with pytest.raises((MarkupError, TypeError)):
            call()  # pyright: ignore[reportArgumentType, reportCallIssue]

    assert render(svg.svg(svg.g(svg.g(svg.rect())))) == "<svg><g><g><rect></rect></g></g></svg>"
    assert render(svg.svg([svg.rect(), [svg.line()]])) == "<svg><rect></rect><line></line></svg>"


def test_html_does_not_go_inside_svg() -> None:
    for html in (htmx.div(), htmx.b("x"), htmx.span(), htmx.p()):
        with pytest.raises(MarkupError):
            svg.svg(html)

        with pytest.raises(MarkupError):
            svg.g(html)

        with pytest.raises(MarkupError):
            svg.svg(htmx.fragment(html))

        with pytest.raises(MarkupError):
            svg.svg(svg.g(htmx.fragment(html)))

    with pytest.raises(MarkupError):
        svg.svg(htmx.inline_script("alert(1)"))

    with pytest.raises(MarkupError):
        svg.svg(htmx.inline_style("a{}"))

    with pytest.raises(MarkupError):
        svg.svg(htmx.json_script("a", {}))


def test_fragments_in_svg_are_spliced() -> None:
    drawing = svg.svg(
        htmx.fragment(svg.rect(), htmx.fragment(svg.line())), svg.g(htmx.fragment(svg.circle()))
    )

    assert render(drawing) == "<svg><rect></rect><line></line><g><circle></circle></g></svg>"


def test_svg_parts_are_refused_outside_a_root() -> None:
    part = svg.rect()
    for node in (
        part,
        svg.g(),
        svg.title("x"),
        svg.text("x"),
        htmx.div(part),
        htmx.div(htmx.fragment(part)),
        htmx.fragment(part),
        htmx.ul(htmx.li(part)),
        htmx.p(htmx.span(svg.tspan("x"))),
        [part],
    ):
        with pytest.raises(MarkupError):
            render(node)

    with pytest.raises(MarkupError):
        paive.markup.html_response(part)

    # once its root is closed it is outside again
    with pytest.raises(MarkupError):
        render(htmx.div(svg.svg(), part))

    with pytest.raises(MarkupError):
        render(htmx.fragment(svg.svg(svg.rect()), svg.rect()))


def test_a_root_stands_wherever_html_does() -> None:
    drawing = svg.svg(svg.rect())

    assert render(drawing) == "<svg><rect></rect></svg>"
    assert render(htmx.div(htmx.p("a", drawing, "b"), drawing, drawing)) == (
        "<div><p>a<svg><rect></rect></svg>b</p><svg><rect></rect></svg><svg><rect></rect></svg></div>"
    )
    assert render(htmx.button(drawing, "Go")) == "<button><svg><rect></rect></svg>Go</button>"
    assert render(
        htmx.document(htmx.head(htmx.meta(charset="utf-8")), htmx.body(drawing), lang="en")
    ).endswith("<body><svg><rect></rect></svg></body></html>")
    assert "</svg>" in paive.markup.html_response(drawing).body.decode()


def test_nodes_built_directly_are_held_to_the_same_rules() -> None:
    with pytest.raises(ValidationError):
        SvgRect(attributes={"onclick": "x"})

    with pytest.raises(ValidationError):
        SvgRect(attributes={"x": "1px"})

    with pytest.raises(ValidationError):
        SvgRect(attributes={"x": "1.0000001"})

    with pytest.raises(ValidationError):
        SvgRect(attributes={"hx-status:404": "x"})

    with pytest.raises(ValidationError):
        SvgRect(attributes={"fill": True})

    with pytest.raises(ValidationError):
        SvgRect(children=(svg.rect(),))

    with pytest.raises(ValidationError):
        SvgG(children=(htmx.fragment(svg.rect()),))

    with pytest.raises(ValidationError):
        SvgG(children=(Div(),))

    with pytest.raises(ValidationError):
        Svg(children=("text",))

    with pytest.raises(ValidationError):
        SvgG(children=(True,))  # pyright: ignore[reportArgumentType]

    with pytest.raises(ValidationError):
        SvgPolyline(attributes={"points": "1,1;2,2"})

    with pytest.raises(ValidationError):
        Svg(attributes={"viewBox": "0 0 1"})

    with pytest.raises(ValidationError):
        Svg(attributes={"viewBox": "0 0 0 1"})

    assert (
        render(Svg(attributes={"viewBox": "0 0 1 1"}, children=(SvgG(),)))
        == '<svg viewBox="0 0 1 1"><g></g></svg>'
    )


def test_depth_and_size_are_limited_as_for_html() -> None:
    drawing: Any = svg.rect()
    for _ in range(200):
        drawing = svg.g(drawing)

    with pytest.raises(MarkupError):
        render(svg.svg(drawing))

    with pytest.raises(MarkupError):
        render(svg.svg(*[svg.rect()] * 1000), max_size=1000)


def test_typed_dictionaries_match_the_specs() -> None:
    expected: Mapping[str, Any] = {
        "svg": SvgAttributes,
        "g": SvgGlobalAttributes,
        "title": SvgGlobalAttributes,
        "desc": SvgGlobalAttributes,
        "path": SvgPathAttributes,
        "line": SvgLineAttributes,
        "polyline": SvgPointsAttributes,
        "polygon": SvgPointsAttributes,
        "rect": SvgRectAttributes,
        "circle": SvgCircleAttributes,
        "ellipse": SvgEllipseAttributes,
        "text": SvgTextAttributes,
        "tspan": SvgTextAttributes,
    }

    assert set(expected) == set(_SPECS)
    for tag, typed in expected.items():
        spec = _SPECS[tag]
        assert set(get_type_hints(typed)) == {*spec.attributes, "data", "css"}, tag
        assert spec.tag == tag
        for name, annotation in get_type_hints(typed).items():
            choice = spec.attributes[name][1] if name in spec.attributes else None
            expected_values = choice.values if isinstance(choice, Choice) else ()
            assert _texts_of_literals(annotation) == set(expected_values), (tag, name)


def _texts_of_literals(annotation: Any) -> Set[str]:
    """The texts of every ``Literal`` in an annotation (``Literal[False]`` is not a text)."""
    if get_origin(annotation) is Literal:
        return {value for value in get_args(annotation) if isinstance(value, str)}

    return {text for argument in get_args(annotation) for text in _texts_of_literals(argument)}


def test_the_namespace_is_exported() -> None:
    assert "svg" in paive.markup.__all__
    assert paive.markup.svg is svg


def test_a_parser_reads_back_what_was_built() -> None:
    drawing = svg.svg(
        svg.title("T"),
        svg.g(svg.rect(width=1, height=1), svg.text("a<b", svg.tspan("c"))),
        svg.circle(r=1),
        view_box=(0, 0, 1, 1),
    )
    fragment = html5lib.parseFragment(
        render(htmx.div(drawing)), container="div", treebuilder="etree"
    )

    (container,) = list(fragment)
    elements = list(container.iter())
    tags = [re.sub(r"^\{[^}]*\}", "", element.tag) for element in elements]
    assert tags == ["div", "svg", "title", "g", "rect", "text", "tspan", "circle"]
    svg_namespace = "{http://www.w3.org/2000/svg}"
    assert all(element.tag.startswith(svg_namespace) for element in elements[1:])

    class Collector(HTMLParser):
        def __init__(self) -> None:
            super().__init__()
            self.text: MutableSequence[str] = []

        def handle_data(self, data: str) -> None:
            self.text.append(data)

    collector = Collector()
    collector.feed(render(drawing))
    assert "".join(collector.text) == "Ta<bc"


ANYTHING = st.one_of(
    st.sampled_from(
        [
            "",
            "0",
            "-1",
            "1.5",
            "100%",
            "M0 0 L1 1",
            "#fff",
            "none",
            "currentColor",
            "0 0 10 10",
            "translate(1)",
            "javascript:alert(1)",
            HOSTILE,
            "'><img src=x onerror=alert(1)>",
            "url(#x)",
            "round",
            "middle",
            "true",
            "false",
            "x" * 3000,
            "\x00",
            "\u202e",
        ]
    ),
    st.integers(min_value=-(10**12), max_value=10**12),
    st.floats(),
    st.booleans(),
    st.none(),
    st.tuples(st.integers(-5, 50), st.integers(-5, 50), st.integers(-5, 50), st.integers(-5, 50)),
    st.lists(st.tuples(st.floats(allow_nan=True), st.integers()), max_size=3),
    st.lists(st.one_of(st.integers(), st.floats(), st.text(max_size=5)), max_size=3),
    st.dictionaries(st.text(max_size=5), st.text(max_size=5), max_size=2),
)
TAGS = sorted(_SPECS)


@st.composite
def drawings(draw: st.DrawFn) -> tuple[str, Mapping[str, Any]]:
    tag = draw(st.sampled_from(TAGS))
    spec = _SPECS[tag]
    keywords = [*spec.attributes, "data", "css", "onclick", "style", "href", "hx_status", "xmlns"]
    chosen = draw(st.lists(st.sampled_from(keywords), max_size=5, unique=True))
    return tag, {keyword: draw(ANYTHING) for keyword in chosen}


@settings(max_examples=1500, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(drawings(), st.lists(st.one_of(st.text(max_size=20), ANYTHING), max_size=3))
def test_any_call_is_refused_cleanly_or_is_safe(
    call: tuple[str, Mapping[str, Any]], children: Sequence[Any]
) -> None:
    tag, attributes = call
    function = getattr(svg, tag)
    try:
        node = (
            function(**attributes)
            if _SPECS[tag].content == "empty"
            else function(*children, **attributes)
        )
        markup = render(node if tag == "svg" else svg.svg(node))

    except MarkupError, TypeError:
        return

    class Collector(HTMLParser):
        def __init__(self) -> None:
            super().__init__(convert_charrefs=True)
            self.tags: MutableSequence[tuple[str, Mapping[str, str | None]]] = []

        def handle_starttag(self, tag: str, attrs: Sequence[tuple[str, str | None]]) -> None:
            self.tags.append((tag, dict(attrs)))

    collector = Collector()
    collector.feed(markup)
    collector.close()
    # the tags which came out are the ones built, no text became one
    assert collector.tags[0][0] == "svg"
    assert [name for name, _ in collector.tags] == _tree_tags(
        node if tag == "svg" else svg.svg(node)
    )
    for name, attrs in collector.tags:
        spec = _SPECS[name]
        # a parser lowercases the names, SVG does not
        names = {written.lower(): written for written in spec.kinds()}
        for attribute, value in attrs.items():
            assert not attribute.startswith("on"), (name, attribute)
            assert attribute not in {"style", "href", "xmlns"}, (name, attribute)
            assert attribute in names or attribute.startswith("data-"), (name, attribute)
            if attribute in names:
                assert value is not None
                spec.kinds()[names[attribute]].check(value, what=attribute)


def _tree_tags(node: Any) -> Sequence[str]:
    tags: MutableSequence[str] = []
    stack: MutableSequence[Any] = [node]
    while stack:
        current = stack.pop()
        if isinstance(current, Element):
            tag, _, children = current.parts()
            tags.append(tag)
            stack.extend(reversed(children))

    return tags


@settings(max_examples=300, deadline=None)
@given(st.floats(allow_nan=False, allow_infinity=False, min_value=-1e9, max_value=1e9))
def test_written_numbers_read_back_within_rounding(number: float) -> None:
    text = render(svg.svg(svg.circle(cx=number)))
    written = float(text.split('cx="')[1].split('"')[0])

    assert abs(written - number) <= 0.0005 + 1e-9
    assert re.fullmatch(r'<svg><circle cx="-?[0-9]+(\.[0-9]{1,3})?"></circle></svg>', text)
    assert not re.search(r'cx="-?[0-9]+\.[0-9]*0"', text)


def test_kinds_state_the_types_of_the_functions() -> None:
    annotations = {
        name: kind.annotation()
        for name, kind in _SPECS["svg"].kinds().items() | _SPECS["polyline"].kinds().items()
    }

    assert annotations["viewBox"] == "tuple[int | float, int | float, int | float, int | float]"
    assert annotations["width"] == "int | float | str"
    assert annotations["points"] == "Sequence[tuple[int | float, int | float]]"
    assert annotations["stroke-dasharray"] == "str | Sequence[int | float]"
    assert annotations["stroke-width"] == "int | float"


class ReplacingText(str):
    """Text which escapes nothing, and says it is something else."""

    def replace(self, *args: object, **kwargs: object) -> ReplacingText:
        return self

    def __str__(self) -> str:
        return "<script>alert(1)</script>"

    def __html__(self) -> str:
        return "<script>alert(1)</script>"


class LyingNumber(int):
    def __str__(self) -> str:
        return "<script>alert(1)</script>"

    __repr__ = __str__


class LyingFloat(float):
    def __str__(self) -> str:
        return "<script>alert(1)</script>"

    __repr__ = __str__
    __format__ = lambda self, spec: "<script>"  # type: ignore[assignment]  # noqa: E731


def test_subclasses_which_lie_about_themselves_are_written_as_what_they_are() -> None:
    markup = render(
        svg.svg(
            svg.text(ReplacingText("a"), LyingNumber(7), x=LyingNumber(3), y=LyingFloat(1.5)),
            svg.title(ReplacingText("t")),
            svg.rect(width=ReplacingText("50%"), x=LyingFloat(2)),
            svg.g(fill=ReplacingText("none"), stroke_dasharray=[LyingNumber(4)]),
            width=ReplacingText("100%"),
        )
    )

    assert "<script>" not in markup
    assert 'x="3" y="1.5"' in markup
    assert "<text" in markup
    assert 'width="50%"' in markup
    assert 'stroke-dasharray="4"' in markup
