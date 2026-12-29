import time
from collections.abc import Mapping

import pytest

from paive.markup import MarkupError, Styles, htmx, render


def test_style_is_named_by_content_and_deduplicated() -> None:
    first = htmx.style(padding="1rem", color="red")
    second = htmx.style(padding="1rem", color="red")
    assert first == second
    assert first.name.startswith("pv-")
    assert htmx.style(padding="2rem").name != first.name
    declared = Styles.of(first, [second, htmx.style(padding="2rem")])
    assert declared.stylesheet().count(first.name) == 1


def test_rules_are_written_with_states_and_media() -> None:
    style = htmx.style(
        {"--size": "2rem"},
        background_color="var(--pv-accent)",
        font_weight=500,
        when={":hover": {"opacity": 0.5}, " > :last-child": {"margin": 0}},
        media={"(max-width: 900px)": {"padding": "0.5rem"}},
    )
    sheet = Styles.of(style).stylesheet()
    name = style.name
    assert f".{name}{{--size:2rem;background-color:var(--pv-accent);font-weight:500}}" in sheet
    assert f".{name}:hover{{opacity:0.5}}" in sheet
    assert f".{name} > :last-child{{margin:0}}" in sheet
    assert f"@media (max-width: 900px){{.{name}{{padding:0.5rem}}}}" in sheet


def test_declarations_are_merged_in_order() -> None:
    first, second, third = (htmx.style(color=color) for color in ("red", "green", "blue"))
    merged = Styles.of(first, second).merged(Styles.of(second, third))
    assert [style.name for style in merged.styles] == [first.name, second.name, third.name]


def test_styles_declared_directly_are_declared_once_as_by_of() -> None:
    first, second = (htmx.style(color=color) for color in ("red", "green"))
    declared = Styles(styles=(first, second, first))
    assert declared.styles == (first, second)
    assert declared == Styles.of(first, second, first)
    assert declared.stylesheet().count(first.name) == 1
    assert Styles.from_mapping({"styles": [first, first]}).styles == (first,)
    assert Styles().updating(styles=(second, second)).styles == (second,)
    # built another way, an equal style is the same value, which is declared once
    assert Styles(styles=(first, htmx.style({"color": " red "}))).styles == (first,)


def test_styles_share_a_name_only_when_they_are_equal() -> None:
    # styles are declared once by what they hold, which their name is derived from
    styles = [
        htmx.style(color="red"),
        htmx.style(color="red", padding=0),
        htmx.style(padding=0, color="red"),
        htmx.style(color="red", when={":hover": {"color": "red"}}),
        htmx.style(color="red", when={" > p": {"color": "red"}}),
        htmx.style(color="red", media={"(max-width: 900px)": {"color": "red"}}),
        htmx.style(media={"(max-width: 900px)": {"color": "red"}}),
        htmx.style({"--a": "red"}),
    ]
    for first in styles:
        for second in styles:
            assert (first == second) == (first.name == second.name)


@pytest.mark.parametrize(
    ("declarations", "properties"),
    [
        ({"color": "red"}, {"color": "blue"}),
        ({"color": "red"}, {"color": "red"}),
        ({"font-size": "1rem"}, {"font_size": "2rem"}),
        ({"continue": "auto"}, {"continue_": "auto"}),
        ({}, {"font_size": "1rem", "font_size_": "2rem"}),
    ],
)
def test_a_property_given_twice_is_refused_not_dropped(
    declarations: Mapping[str, str], properties: Mapping[str, str]
) -> None:
    with pytest.raises(MarkupError, match="given twice"):
        htmx.style(declarations, **properties)  # pyright: ignore[reportArgumentType]

    assert htmx.style({"--size": "1rem"}, font_size="var(--size)").css.count("font-size") == 1


@pytest.mark.parametrize(
    "value",
    [
        "red; background: blue",
        "red} body{display:none",
        "url(https://x.test/a.png)",
        "URL (x)",
        "image-set(x 1x)",
        "expression(alert(1))",
        "red /* c */",
        "\\75rl(x)",
        "@import 'x'",
        "var(--x",
        '"open',
        "",
        "a\nb",
    ],
)
def test_values_which_leave_the_declaration_are_refused(value: str) -> None:
    with pytest.raises(MarkupError):
        htmx.style(color=value)


@pytest.mark.parametrize(
    "name",
    ["Color", "col or", "color:x", "1a", "a{", "colour", "-webkit-nbsp-mode", "clip", "--A", "--"],
)
def test_property_names_are_checked(name: str) -> None:
    with pytest.raises(MarkupError):
        htmx.style({name: "x"})


def test_only_css_properties_are_written() -> None:
    with pytest.raises(MarkupError, match="not a CSS property"):
        htmx.style(colour="red")  # pyright: ignore[reportCallIssue]

    style = htmx.style({"--my-size": "2rem"}, continue_="auto", _webkit_line_clamp=2)
    assert style.css.endswith("{--my-size:2rem;continue:auto;-webkit-line-clamp:2}")


@pytest.mark.parametrize(
    ("name", "value"),
    [("width", 100), ("margin", 1.5), ("font-size", 16), ("gap", -1)],
)
def test_numbers_need_a_unit(name: str, value: float) -> None:
    with pytest.raises(MarkupError, match="needs a unit"):
        htmx.style({name: value})


def test_numbers_are_taken_where_css_reads_them_without_a_unit() -> None:
    style = htmx.style({"--columns": 3}, width=0, margin=0.0, opacity=0.5, z_index=10)
    assert style.css.endswith("{--columns:3;width:0;margin:0.0;opacity:0.5;z-index:10}")
    assert htmx.style(width="100px").css.endswith("{width:100px}")


@pytest.mark.parametrize(
    "suffix",
    [
        "{}",
        ":hover{",
        ", body",
        "x",
        ":hover;",
        ":hover }",
        "[",
        ":hover[",
        "[a]]",
        ":not(",
        "> ",
        " >",
        ":Hover",
        " > > p",
        # what browsers drop: an unquoted value which is not an identifier, anything after a
        # pseudo-element
        "[data-x=1]",
        "[data-x=-a]",
        "::before p",
        "::before:hover",
        "::before::after",
        # classes and ids, nested functions, pseudo-elements and quotes within them
        " .child",
        "#main",
        ":not(.x)",
        ":not(:not(a))",
        ":is(::before)",
        ":has()",
        ":not(a,)",
        ":where(a",
        '[a="x\'"]',
        '[a="x\\"]',
        '[a="x"',
        "[a='x\"]",
        ":hover(1)",
        # vendor pseudo-elements: the closed list as written, at the very end, and nothing else
        "::-webkit-scrollbar",
        "::-webkit-anything",
        "::-moz-selection",
        "::-WEBKIT-slider-thumb",
        "::-Moz-range-thumb",
        "::-moz-range-thumb(x)",
        "::-moz-range-thumbx",
        "::-moz-range-thumb-",
        "::-webkit-slider",
        "::-webkit-slider-thumb ",
        "::-webkit-slider-thumb\n",
        "::-webkit-slider-thumb:hover",
        "::-webkit-slider-thumb::before",
        "::-moz-range-thumb::-moz-range-track",
        "::-webkit-progress-value p",
        "::-moz-progress-bar, ::before",
        "::-moz-progress-bar{",
        "::--webkit-slider-thumb",
        ":-webkit-slider-thumb",
        ":-moz-range-thumb",
        ":::-moz-range-thumb",
        ":not(::-webkit-slider-thumb)",
        ":has(::-moz-range-track)",
        " ::-moz-range-thumb",
        "::-webkit-slider-thumb" + "-x" * 100,
        "::-webkit-calendar-picker",
        "::-webkit-calendar-picker-indicator:hover",
        "::-webkit-datetime-edit",
        "::-webkit-search-decoration",
        # the meter: its four WebKit parts and nothing near them - Firefox's are not listed
        "::-moz-meter-bar",
        "::-webkit-meter-inner-element",
        "::-webkit-meter-optimum",
        "::-webkit-meter-value",
        "::-webkit-meter",
        "::-webkit-meter-bar-x",
        "::-webkit-meter-barx",
        "::-webkit-meter-optimum-valuex",
        "::-webkit-meter-even-less-good",
        "::-webkit-meter-less-good-value",
        "::-WEBKIT-meter-bar",
        "::-webkit-Meter-bar",
        "::-webkit-meter-OPTIMUM-value",
        ":-webkit-meter-bar",
        ":-moz-meter-optimum",
        ":-moz-meter-sub-optimum",
        ":-moz-meter-sub-sub-optimum",
        "::-webkit-meter-bar ",
        "::-webkit-meter-bar{",
        "::-webkit-meter-bar {",
        "::-webkit-meter-bar}",
        "::-webkit-meter-bar;",
        "::-webkit-meter-bar(x)",
        "::-webkit-meter-bar:hover",
        "::-webkit-meter-bar p",
        "::-webkit-meter-bar, ::before",
        "::-webkit-meter-bar::-webkit-meter-optimum-value",
        ":not(::-webkit-meter-bar)",
        " ::-webkit-meter-suboptimum-value",
    ],
)
def test_selectors_are_checked(suffix: str) -> None:
    with pytest.raises(MarkupError):
        htmx.style(color="red", when={suffix: {"color": "blue"}})


@pytest.mark.parametrize("condition", ["x{}", "screen; a", "(a) {", "(max-width: 1px", ")("])
def test_media_conditions_are_checked(condition: str) -> None:
    with pytest.raises(MarkupError):
        htmx.style(color="red", media={condition: {"color": "blue"}})


def test_empty_style_is_refused() -> None:
    with pytest.raises(MarkupError):
        htmx.style()


def test_css_becomes_classes() -> None:
    first = htmx.style(color="red")
    second = htmx.style(color="blue")
    html = render(htmx.div("x", class_="own", css=[first, second]))
    assert f'class="own {first.name} {second.name}"' in html
    assert f'class="{first.name}"' in render(htmx.div(css=first))
    assert "class" not in render(htmx.div(css=False))
    with pytest.raises(MarkupError):
        htmx.div(css="color: red")  # pyright: ignore[reportArgumentType]
    with pytest.raises(MarkupError):
        htmx.div(css=["x"])  # pyright: ignore[reportArgumentType]


@pytest.mark.parametrize(
    "suffix",
    [
        ":hover",
        "[disabled]",
        ":focus-visible",
        " > :last-child",
        " p",
        ":nth-child(2n+1)",
        " + li",
        '[aria-expanded="true"]',
        "[type='checkbox']",
        "[data-state=open]",
        ":not([disabled]):hover",
        ":is(:hover, :focus-visible)",
        ":where(a, button)",
        ":has(> img)",
        ":has(+ li, ~ p)",
        " > li:not(:last-child)",
        "::before",
        ":hover::after",
        " > li::marker",
        "::-webkit-slider-thumb",
        "::-webkit-slider-runnable-track",
        "::-moz-range-thumb",
        "::-moz-range-track",
        "::-moz-range-progress",
        "::-webkit-progress-bar",
        "::-webkit-progress-value",
        "::-moz-progress-bar",
        "::-webkit-meter-bar",
        "::-webkit-meter-optimum-value",
        "::-webkit-meter-suboptimum-value",
        "::-webkit-meter-even-less-good-value",
        "::-webkit-calendar-picker-indicator",
        ":has(> [hidden]) > input::-webkit-calendar-picker-indicator",
        "::-webkit-search-cancel-button",
        ":hover::-webkit-slider-thumb",
        "[low]::-webkit-meter-suboptimum-value",
        ":focus-visible::-moz-range-thumb",
        " > input[type=range]::-moz-range-track",
    ],
)
def test_selectors_of_the_grammar_are_accepted(suffix: str) -> None:
    style = htmx.style(color="red", when={suffix: {"color": "blue"}})
    assert f".{style.name}{suffix}{{color:blue}}" in style.css


@pytest.mark.parametrize(
    "suffix",
    [
        ":not(" + "a " * 95,
        ":has(" + "a>" * 95,
        ":is(" + "[a]:b" * 38 + "(",
        ":where(" + "a, " * 63 + ",",
        " a" * 99 + "{",
        ":not(" + ":a" * 96 + ".",
    ],
)
def test_near_misses_of_the_selector_grammar_are_refused_quickly(suffix: str) -> None:
    started = time.process_time()
    with pytest.raises(MarkupError):
        htmx.style(color="red", when={suffix: {"color": "blue"}})

    assert time.process_time() - started < 0.5


def test_a_style_built_directly_is_held_to_the_same_checks() -> None:
    from haiway import ValidationError

    from paive.markup import Rule, Style

    assert Style(rules=(Rule(declarations=(("color", "red"),)),)).css.endswith("{color:red}")
    with pytest.raises(ValidationError):
        Style(rules=())

    with pytest.raises(ValidationError):
        Rule(declarations=(("color", "red; x: y"),))

    with pytest.raises(ValidationError):
        Rule(declarations=(("color", "red"),), suffix="{")

    with pytest.raises(ValidationError):
        Rule(declarations=(("color", "red"),), condition="a{")

    with pytest.raises(ValidationError):
        Rule(declarations=(("color", "red"),), condition="   ")

    unconditional = Style(rules=(Rule(declarations=(("color", "red"),), condition=None),))
    assert "@media" not in unconditional.css

    with pytest.raises(MarkupError):
        htmx.style(color="red", media={"   ": {"color": "blue"}})

    with pytest.raises(ValidationError):
        Style(rules=("a {}",))  # pyright: ignore[reportArgumentType]


def test_a_style_given_twice_is_one_class() -> None:
    style = htmx.style(color="red")
    assert render(htmx.div(css=[style, style])).count(style.name) == 1


def test_starting_rules_are_written_last_inside_starting_style() -> None:
    style = htmx.style(
        opacity=1,
        when={":not([open])": {"opacity": 0}},
        media={"(max-width: 900px)": {"padding": "0.5rem"}},
        starting={"[open]": {"opacity": 0}, "": {"transform": "scale(0.9)"}},
    )
    name = style.name
    assert style.css == (
        f".{name}{{opacity:1}}.{name}:not([open]){{opacity:0}}"
        f"@media (max-width: 900px){{.{name}{{padding:0.5rem}}}}"
        f"@starting-style{{.{name}[open]{{opacity:0}}}}"
        f"@starting-style{{.{name}{{transform:scale(0.9)}}}}"
    )


def test_a_starting_rule_is_not_the_same_style_as_the_plain_rule() -> None:
    plain = htmx.style(when={"[open]": {"opacity": 0}})
    starting = htmx.style(starting={"[open]": {"opacity": 0}})
    assert plain != starting
    assert plain.name != starting.name


def test_starting_is_checked_as_when_is() -> None:
    with pytest.raises(MarkupError):
        htmx.style(starting={"[open]": {}})

    with pytest.raises(MarkupError):
        htmx.style(starting={"{": {"opacity": 0}})

    with pytest.raises(MarkupError):
        htmx.style(starting={"[open]": {"opacity": "0; x: y"}})

    with pytest.raises(MarkupError):
        htmx.style(starting={"[open]": {"colour": "red"}})

    with pytest.raises(MarkupError):
        htmx.style(starting={f":nth-child({n})": {"opacity": 0} for n in range(33)})


def test_a_starting_rule_built_directly_nests_in_a_media_condition() -> None:
    from paive.markup import Rule

    rule = Rule(declarations=(("opacity", "0"),), suffix="[open]", starting=True)
    assert rule.written("x") == "@starting-style{.x[open]{opacity:0}}"
    conditional = rule.updating(condition="(min-width: 10px)")
    assert conditional.written("x") == (
        "@media (min-width: 10px){@starting-style{.x[open]{opacity:0}}}"
    )


def test_the_dialog_transition_pattern_is_accepted() -> None:
    htmx.style(
        transition="opacity 0.2s, display 0.2s allow-discrete, overlay 0.2s allow-discrete",
        transition_behavior="allow-discrete",
    )
