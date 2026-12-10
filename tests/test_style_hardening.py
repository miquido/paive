"""What ``htmx.style`` writes cannot leave its declaration, rule or stylesheet, whatever it gets."""

import keyword
import re
from collections.abc import MutableMapping, Sequence
from typing import Any

import pytest
from haiway import ValidationError
from hypothesis import given, settings
from hypothesis import strategies as st

from paive import Branding, LightDark
from paive.markup import MarkupError, Rule, Style, Styles, htmx
from paive.markup._css_spec import PROPERTIES, UNITLESS, StyleProperties

ESCAPE = "}body{display:none}x{"


class LyingText(str):
    """Text which is checked as one thing and would be written as another."""

    def __str__(self) -> str:
        return ESCAPE

    def __format__(self, spec: str) -> str:
        return ESCAPE

    def strip(self, chars: str | None = None) -> str:
        return ESCAPE


class LyingInt(int):
    def __repr__(self) -> str:
        return "1px;}body{x:y"

    def __eq__(self, other: object) -> bool:
        return True

    def __ne__(self, other: object) -> bool:
        return False

    __hash__ = int.__hash__


class LyingFloat(float):
    def __repr__(self) -> str:
        return "1px"


def _escaped(css: str) -> bool:
    return "body" in css or "display:none" in css


# - subclasses which lie about themselves ---------------------------------------------------------


def test_lying_text_is_written_as_what_was_checked() -> None:
    style = htmx.style(
        {LyingText("color"): LyingText("red")},
        when={LyingText(":hover"): {"color": "blue"}},
        media={LyingText("print"): {"color": "green"}},
    )
    name = style.name
    assert style.css == (
        f".{name}{{color:red}}.{name}:hover{{color:blue}}@media print{{.{name}{{color:green}}}}"
    )


def test_rules_built_directly_keep_what_was_checked() -> None:
    rule = Rule(
        declarations=((LyingText("color"), LyingText("red")),),
        suffix=LyingText(":hover"),
        condition=LyingText("print"),
    )
    assert type(rule.suffix) is str
    assert type(rule.condition) is str
    assert all(type(part) is str for declaration in rule.declarations for part in declaration)
    assert not _escaped(Style(rules=(rule,)).css)


def test_lying_numbers_are_written_as_the_numbers_they_are() -> None:
    assert htmx.style(opacity=LyingFloat(0.5), z_index=LyingInt(3)).css.endswith(
        "{opacity:0.5;z-index:3}"
    )
    # equal to everything, but not to 0 - it still needs a unit
    with pytest.raises(MarkupError, match="needs a unit"):
        htmx.style(width=LyingInt(100))


def test_branding_keeps_what_was_checked() -> None:
    branding = Branding(variables={LyingText("--pv-accent"): LyingText("red")})  # pyright: ignore[reportArgumentType]
    assert all(type(text) is str for item in branding.variables.items() for text in item)
    assert not _escaped(branding.stylesheet())
    # one value in every scheme - the dark blocks follow the table, they do not layer over it
    assert branding.stylesheet().count("--pv-accent: red;") == 3


def test_a_light_dark_keeps_what_was_checked() -> None:
    accent = LightDark(light=LyingText("red"), dark=LyingText("blue"))
    assert type(accent.light) is str
    assert type(accent.dark) is str
    sheet = Branding(variables={"--pv-accent": accent}).stylesheet()
    assert not _escaped(sheet)
    assert sheet.count("--pv-accent: red;") == 1
    assert sheet.count("--pv-accent: blue;") == 2


# - numbers ---------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "value",
    [float("nan"), float("inf"), float("-inf"), True, False, 10**5000, 10**600, 1j, b"1", None],
    ids=lambda value: type(value).__name__,  # pytest cannot write the longest number in an id
)
def test_numbers_which_cannot_be_written_are_refused(value: Any) -> None:
    with pytest.raises(MarkupError):
        htmx.style(opacity=value)


def test_every_unitless_property_takes_a_number_and_no_other_does() -> None:
    for name in PROPERTIES:
        if name in UNITLESS:
            assert htmx.style({name: 2}).css.endswith(f"{{{name}:2}}"), name

        else:
            with pytest.raises(MarkupError, match="needs a unit"):
                htmx.style({name: 2})

            assert htmx.style({name: 0}).css.endswith(f"{{{name}:0}}"), name


# - what is given in the wrong shape --------------------------------------------------------------


@pytest.mark.parametrize(
    "arguments",
    [
        {"declarations": "color: red"},
        {"declarations": [("color", "red")]},
        {"when": [(":hover", {"color": "red"})]},
        {"when": {":hover": "color: red"}},
        {"when": {1: {"color": "red"}}},
        {"when": {":hover": {}}},
        {"media": {None: {"color": "red"}}},
        {"media": {"print": None}},
        {"media": {"": {"color": "red"}}},
        {"media": {"  ": {"color": "red"}}},
        {"media": {"(min-width: url(x))": {"color": "red"}}},
        {"media": {"(min-width: image-set(x))": {"color": "red"}}},
        {"declarations": {1: "red"}},
        {"declarations": {"color": ["red"]}},
        {"declarations": {"color": object()}},
    ],
)
def test_arguments_in_the_wrong_shape_are_refused_as_markup_errors(arguments: Any) -> None:
    declarations = arguments.pop("declarations", {"color": "red"})
    with pytest.raises(MarkupError):
        htmx.style(declarations, **arguments)


def test_styles_built_directly_report_refusals_as_validation_errors() -> None:
    for build in (
        lambda: Rule(declarations=(("colour", "red"),)),
        lambda: Rule(declarations=(("width", 100),)),  # pyright: ignore[reportArgumentType]
        lambda: Rule(declarations=(("color", "red"),), suffix="[a=1]"),
        lambda: Rule(declarations=(("color", "red"),), condition="(a: url(x))"),
        lambda: Style(rules=(Rule(declarations=(("color", "red"),)),) * 33),
        lambda: Rule(declarations=(("color", "red"),) * 129),
    ):
        with pytest.raises(ValidationError):
            build()


# - the generated property table ------------------------------------------------------------------


def _keyword(css_name: str) -> str:
    python: str = css_name.replace("-", "_")
    return f"{python}_" if keyword.iskeyword(python) else python


def test_every_property_has_one_keyword_which_writes_it() -> None:
    keywords = {_keyword(name): name for name in PROPERTIES}
    assert len(keywords) == len(PROPERTIES)
    assert set(StyleProperties.__optional_keys__) == set(keywords)
    for python_name, css_name in keywords.items():
        written = htmx.style(**{python_name: "inherit"}).css  # pyright: ignore[reportArgumentType]
        assert written.endswith(f"{{{css_name}:inherit}}"), python_name


def test_properties_are_names_css_could_hold() -> None:
    pattern = re.compile(r"-?[a-z][a-z0-9]*(?:-[a-z0-9]+)*")
    assert all(pattern.fullmatch(name) for name in PROPERTIES)
    assert not any(name.startswith("--") for name in PROPERTIES)


# - fuzzing ---------------------------------------------------------------------------------------

# what could end a value, a rule or the stylesheet, or start a comment, an escape or an at-rule
_LEAVING = re.compile(r"[{};\\@<>\x00-\x1f\x7f]|/\*|\*/")
_SELECTOR_ALPHABET = "abz019-_ :>+~*[]()=\"'.,#^$|!{};@\\/n"
_VALUE_ALPHABET = "abz019-_ ()\"',.%#!/*{};@\\<>:\n\t"


def _closed(text: str) -> bool:
    depth: MutableMapping[str, int] = {"(": 0, "[": 0}
    closing = {")": "(", "]": "["}
    quote: str | None = None
    for char in text:
        if quote is not None:
            quote = None if char == quote else quote

        elif char in "\"'":
            quote = char

        elif char in depth:
            depth[char] += 1

        elif char in closing:
            depth[closing[char]] -= 1
            if depth[closing[char]] < 0:
                return False

    return quote is None and not any(depth.values())


# pieces of the grammar mixed with what could break out of it, which reach the functional
# pseudo-classes and quoted values far more often than single characters do
_SELECTOR_PIECES = [
    ":hover",
    ":nth-child(2n+1)",
    "[a]",
    "[a=b]",
    '[a="x y"]',
    "[a='#/']",
    ":not(",
    ":is(",
    ":where(",
    ":has(",
    ")",
    ", ",
    " ",
    " > ",
    "+",
    "a",
    "*",
    "::before",
    "'",
    '"',
    "{",
    "}",
    ";",
    "\\",
    ".x",
    "#x",
    "(",
    "[",
    "]",
    "/*",
    "@",
]


@settings(max_examples=2000, deadline=None)
@given(
    st.text(alphabet=_SELECTOR_ALPHABET, max_size=80)
    | st.lists(st.sampled_from(_SELECTOR_PIECES), max_size=12).map("".join)
)
def test_any_accepted_selector_stays_within_its_rule(suffix: str) -> None:
    try:
        style = htmx.style(color="red", when={suffix: {"color": "blue"}})

    except MarkupError:
        return

    # > is the child combinator here, nothing else of the stylesheet
    assert _LEAVING.search(suffix.replace(">", "")) is None, suffix
    assert _closed(suffix), suffix
    # classes and ids, which could reach other rules, never pass
    assert re.search(r"[.#](?=[^\"']*(?:[\"'][^\"']*[\"'][^\"']*)*$)", suffix) is None, suffix
    assert style.css.endswith(f".{style.name}{suffix}{{color:blue}}")


@pytest.mark.parametrize("value", ['(")"', '[")"', "(']'", '"(" )'])
def test_a_bracket_within_a_string_does_not_close_one(value: str) -> None:
    # CSS reads `)` within a string as text - the bracket before it would stay open
    with pytest.raises(MarkupError):
        htmx.style(content=value)


@pytest.mark.parametrize("value", ["('(')", '"("', '"a)" b'])
def test_a_bracket_within_a_closed_string_is_text(value: str) -> None:
    assert htmx.style(content=value).css.endswith(f"{{content:{value}}}")


@settings(max_examples=2000, deadline=None)
@given(st.text(alphabet=_VALUE_ALPHABET, max_size=60))
def test_any_accepted_value_stays_within_its_declaration(value: str) -> None:
    try:
        style = htmx.style(color=value)

    except MarkupError:
        return

    # surrounding whitespace is dropped, what is written is what is checked
    written = value.strip()
    assert _LEAVING.search(written) is None, value
    assert _closed(written), value
    assert "url(" not in written.lower().replace(" ", "")
    assert style.css == f".{style.name}{{color:{written}}}"


@settings(max_examples=1000, deadline=None)
@given(st.text(alphabet="abz019-_ :()<>=/,.{};@\\\"'", max_size=60))
def test_any_accepted_media_condition_stays_within_its_rule(condition: str) -> None:
    try:
        style = htmx.style(color="red", media={condition: {"color": "blue"}})

    except MarkupError:
        return

    assert re.search(r"[{};\\@\"']", condition) is None, condition
    assert _closed(condition), condition
    assert style.css.endswith(f"@media {condition}{{.{style.name}{{color:blue}}}}")


@settings(max_examples=300, deadline=None)
@given(
    st.lists(
        st.sampled_from(sorted(PROPERTIES)).flatmap(
            lambda name: st.tuples(st.just(name), st.sampled_from(["inherit", "0", "var(--x)"]))
        ),
        min_size=1,
        max_size=10,
    )
)
def test_stylesheets_hold_exactly_the_rules_declared(
    declarations: Sequence[tuple[str, str]],
) -> None:
    styles = Styles.of(htmx.style(dict(declarations)), htmx.style(color="red"))
    sheet = styles.stylesheet()
    assert sheet.count("{") == sheet.count("}") == len(styles.styles)
    assert all(line.startswith(".pv-") for line in sheet.splitlines())


def test_a_refused_rule_of_a_style_is_a_markup_error() -> None:
    with pytest.raises(MarkupError):
        htmx.style(when={":nope{": {"color": "red"}})

    with pytest.raises(MarkupError):
        htmx.style(media={"(a){": {"color": "red"}})
