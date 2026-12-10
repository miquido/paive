import copy
import itertools
import json
import time
from array import array
from collections import UserString
from collections.abc import Callable, Iterator, Mapping, MutableMapping, MutableSequence, Sequence
from types import MappingProxyType
from typing import Any

import pytest
from haiway import ValidationError
from markupsafe import Markup

from paive.markup import (
    Comment,
    Element,
    Fragment,
    InlineSources,
    JsonScript,
    Location,
    MarkupError,
    PushUrl,
    Redirect,
    ReplaceUrl,
    ScrollTo,
    Swap,
    Trigger,
    document_response,
    html_response,
    htmx,
    render,
)
from paive.markup._elements import A, Div, Script
from paive.markup._htmx_values import _split_triggers
from paive.markup._nodes import Raw, flatten
from tests._helpers import shallow_then_endless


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
    __format__ = lambda self, spec: "<script>"  # type: ignore[assignment]  # noqa: E731


def test_json_scripts_cannot_be_built_with_unescaped_data() -> None:
    for data in (
        "</script><script>alert(1)</script>",
        '"<"',
        '"&"',
        "<!--",
        '"\u2028"',
        "not json",
        "{",
    ):
        with pytest.raises(ValidationError):
            JsonScript(identifier="x", data=data)

    assert render(JsonScript(identifier="x", data='{"a":"\\u003c"}')) == (
        '<script type="application/json" id="x">{"a":"\\u003c"}</script>'
    )


def test_elements_cannot_be_defined_outside_of_the_package() -> None:
    with pytest.raises(TypeError, match="outside of the markup package"):

        class Evil(Element):
            def parts(self) -> Any:
                return ("script", {"onclick": "x()"}, ("alert(1)",))

    with pytest.raises(TypeError):

        class FakeDiv(Div):  # pyright: ignore[reportGeneralTypeIssues]
            pass


def test_text_is_written_as_the_string_it_is_whatever_its_class() -> None:
    assert render(htmx.p(ReplacingText("<i>"))) == "<p>&lt;i&gt;</p>"
    assert render(htmx.p(Markup("<i>"))) == "<p>&lt;i&gt;</p>"
    assert render(htmx.div(title=ReplacingText('"'))) == '<div title="&quot;"></div>'
    assert (
        render(htmx.div(title=Markup('"><script>')))
        == '<div title="&quot;&gt;&lt;script&gt;"></div>'
    )
    assert (
        render(htmx.div(data={ReplacingText("a"): ReplacingText("b")})) == '<div data-a="b"></div>'
    )
    assert render(htmx.p(LyingNumber(5))) == "<p>5</p>"
    assert render(htmx.td("x", colspan=LyingNumber(2))) == '<td colspan="2">x</td>'


def test_children_are_limited() -> None:
    with pytest.raises(MarkupError, match="Too many"):
        htmx.div(range(200_000))

    # an endless iterator is no child, and flatten, which takes one, stops it
    with pytest.raises(MarkupError, match="count is not a valid child"):
        htmx.div(itertools.count())  # pyright: ignore[reportArgumentType]

    with pytest.raises(MarkupError, match="Too many"):
        flatten(itertools.count())

    with pytest.raises(MarkupError, match="Too many"):
        flatten(itertools.repeat("x"))

    assert len(htmx.div(range(1000)).children) == 1000


def test_self_referential_and_deep_iterables_are_refused() -> None:
    loop: MutableSequence[Any] = []
    loop.append(loop)
    with pytest.raises(MarkupError, match="nested too deeply"):
        htmx.div(loop)

    deep: Sequence[Any] = []
    for _ in range(500):
        deep = [deep]

    with pytest.raises(MarkupError, match="nested too deeply"):
        htmx.div(deep)


def test_attributes_are_given_by_their_keyword_only() -> None:
    # each attribute has the one keyword of the generated table - its HTML spelling is no other
    with pytest.raises(MarkupError, match="'class' is not allowed"):
        htmx.div(**{"class": "a", "class_": "b"})

    with pytest.raises(MarkupError, match="'hx-get' is not allowed"):
        htmx.div(**{"hx-get": "a", "hx_get": "b"})

    with pytest.raises(MarkupError, match="'href_' is not allowed"):
        htmx.a(href_="/")  # pyright: ignore[reportCallIssue]


def test_numbers_which_are_too_large_are_refused_cleanly() -> None:
    for number in (10**18, 10**5000, -(10**5000)):
        with pytest.raises(MarkupError):
            htmx.td("x", colspan=number)

    assert (
        render(htmx.input(maxlength=999_999_999_999_999_999))
        == '<input maxlength="999999999999999999">'
    )


def test_deep_json_is_refused_cleanly() -> None:
    deep: Any = {}
    for _ in range(3000):
        deep = {"a": deep}

    with pytest.raises(MarkupError):
        htmx.div(hx_vals=deep)

    with pytest.raises(MarkupError):
        htmx.json_script("x", deep)

    with pytest.raises(MarkupError):
        htmx.respond(htmx.p("x"), trigger=deep)


def test_json_is_read_as_htmx_and_browsers_read_it() -> None:
    # htmx parses JSON only from text which starts with {, reading the rest as name:value pairs -
    # and JSON.parse has no NaN or infinities, which Python reads
    for name in ("hx-vals", "hx-headers", "hx-config"):
        assert Div(attributes={name: "{}"})
        for text in (" {}", "\n{}", '{"a":NaN}', '{"a":Infinity}', '{"a":-Infinity}'):
            with pytest.raises(ValidationError):
                Div(attributes={name: text})

    assert htmx.meta(name="htmx-config", content='{"defaultSettleDelay":0}')
    for content in (' {"defaultSettleDelay":0}', '{"defaultSettleDelay":NaN}'):
        with pytest.raises(MarkupError):
            htmx.meta(name="htmx-config", content=content)

    # a JSON script is read by JSON.parse alone, which takes any value and whitespace around it
    assert JsonScript(identifier="data", data=' [1, {"a": null}]')
    for data in ("NaN", "[1,Infinity]", '{"a":-Infinity}'):
        with pytest.raises(ValidationError):
            JsonScript(identifier="data", data=data)


def test_json_data_with_a_lone_surrogate_is_written_escaped() -> None:
    # data comes from outside: what cannot be encoded is written as its escape, never a failure
    assert (
        render(htmx.div(hx_vals={"a": "x\ud800ł"}))
        == '<div hx-vals="{&quot;a&quot;:&quot;x\\ud800\\u0142&quot;}"></div>'
    )
    # a header cannot carry it, whatever the JSON
    with pytest.raises(MarkupError):
        htmx.div(hx_headers={"X-Name": "x\ud800"})


def test_json_data_of_any_mapping_and_sequence_is_written() -> None:
    data = MappingProxyType({"a": range(3), "b": (1, "x"), "c": MappingProxyType({})})
    assert (
        render(htmx.div(hx_vals=data))
        == '<div hx-vals="{&quot;a&quot;:[0,1,2],&quot;b&quot;:[1,&quot;x&quot;],'
        '&quot;c&quot;:{}}"></div>'
    )
    assert (
        render(htmx.json_script("data", data))
        == '<script type="application/json" id="data">{"a":[0,1,2],"b":[1,"x"],"c":{}}</script>'
    )
    with pytest.raises(MarkupError):
        htmx.json_script("data", {"a": b"bytes"})  # pyright: ignore[reportArgumentType]

    for binary in (bytearray(b"x"), memoryview(b"x")):
        with pytest.raises(MarkupError):
            htmx.div(hx_vals={"a": binary})  # pyright: ignore[reportArgumentType]


def _nested(levels: int, kind: str, /) -> Any:
    # a JSON value of so many levels: lists, mappings and sequences json writes only converted
    value: Any = "x"
    for _ in range(levels):
        match kind:
            case "list":
                value = [value]

            case "proxy":
                value = MappingProxyType({"a": value})

            case _:
                value = range(1) if value == "x" else (value, range(2))

    return value


@pytest.mark.parametrize("kind", ["list", "proxy", "range"])
def test_json_data_is_limited_to_64_levels_however_it_nests(kind: str) -> None:
    sites = (
        lambda data: htmx.json_script("data", data),
        # the mapping of these is a level of its own
        lambda data: htmx.div(hx_vals={"a": data}),
        lambda data: htmx.respond(htmx.fragment(), trigger={"a": data}),
    )
    for index, site in enumerate(sites):
        top: int = 0 if index == 0 else 1
        site(_nested(64 - top, kind))
        with pytest.raises(MarkupError, match="nested too deeply"):
            site(_nested(65 - top, kind))

    # what holds itself through a converted mapping is refused by json, never recursed into
    holder: MutableMapping[str, object] = {}
    holder["a"] = MappingProxyType(holder)
    for site in sites:
        with pytest.raises(MarkupError):
            site(holder)


def test_json_data_which_holds_itself_twice_or_a_number_too_long_is_refused_quickly() -> None:
    # read path by path, what holds itself twice is 2**65 paths at the limit
    twice: MutableMapping[str, object] = {}
    twice["a"] = twice
    twice["b"] = MappingProxyType(twice)
    for site in (
        lambda data: htmx.json_script("data", data),
        lambda data: htmx.div(hx_vals={"a": data}),
        lambda data: htmx.respond(htmx.fragment(), trigger={"a": data}),
    ):
        for data in (twice, {"n": 10**5000}):
            started: float = time.perf_counter()
            with pytest.raises(MarkupError):
                site(data)

            assert time.perf_counter() - started < 1


def test_json_data_which_reads_shallow_then_endlessly_deep_is_refused_as_markup() -> None:
    # the value is written once, and what was written is what is checked
    assert render(htmx.json_script("data", {"a": shallow_then_endless()})) == (
        '<script type="application/json" id="data">{"a":[]}</script>'
    )
    assert render(htmx.div(hx_vals={"a": shallow_then_endless()})) == (
        '<div hx-vals="{&quot;a&quot;:[]}"></div>'
    )
    trigger = {"a": shallow_then_endless()}
    assert htmx.respond(htmx.fragment(), trigger=trigger).headers["hx-trigger"] == '{"a":[]}'
    for site in (
        lambda data: htmx.json_script("data", data),
        lambda data: htmx.div(hx_vals={"a": data}),
        lambda data: htmx.respond(htmx.fragment(), trigger={"a": data}),
    ):
        # json recursing until the stack runs out is a refusal of the library, never a
        # RecursionError
        endless = shallow_then_endless()
        assert not list(endless)  # read once: endlessly deep from now on
        with pytest.raises(MarkupError):
            site(endless)


def _shallow_then_deep() -> Mapping[str, object]:
    # read shallow the first time and 100 levels deep after, as a hostile mapping could be
    reads: MutableSequence[None] = []

    class ShallowThenDeep(Mapping[str, object]):
        def __getitem__(self, key: str) -> object:
            reads.append(None)
            return "x" if len(reads) == 1 else _nested(100, "list")

        def __iter__(self) -> Iterator[str]:
            return iter(("a",))

        def __len__(self) -> int:
            return 1

    return ShallowThenDeep()


@pytest.mark.parametrize(
    ("site", "written"),
    [
        (
            lambda data: render(htmx.json_script("data", {"a": data})),
            '<script type="application/json" id="data">{"a":{"a":"x"}}</script>',
        ),
        (
            lambda data: render(htmx.div(hx_vals={"a": data})),
            '<div hx-vals="{&quot;a&quot;:{&quot;a&quot;:&quot;x&quot;}}"></div>',
        ),
        (
            lambda data: htmx.respond(htmx.fragment(), trigger={"a": data}).headers["hx-trigger"],
            '{"a":{"a":"x"}}',
        ),
    ],
    ids=["script", "attribute", "trigger"],
)
def test_json_data_is_held_to_the_limit_by_what_was_written(
    site: Callable[[object], str], written: str
) -> None:
    # read once, as it is written - however it reads after
    assert site(_shallow_then_deep()) == written
    # read shallow by whatever looked at it first, and deep as it is written
    value = _shallow_then_deep()
    assert value["a"] == "x"
    with pytest.raises(MarkupError, match="nested too deeply"):
        site(value)


def test_a_json_script_built_directly_is_held_to_the_limit() -> None:
    assert JsonScript(identifier="data", data="[" * 64 + "]" * 64)
    with pytest.raises(ValidationError):
        JsonScript(identifier="data", data="[" * 65 + "]" * 65)


@pytest.mark.parametrize("text", [UserString("ab"), array("w", "ab")])
def test_json_data_refuses_text_which_is_not_a_str(text: object) -> None:
    # text of another type is no JSON value - written as it reads, it would be a list of letters
    for site in (
        lambda data: htmx.json_script("data", data),
        lambda data: htmx.div(hx_vals={"a": data}),
        lambda data: htmx.respond(htmx.fragment(), trigger={"a": data}),
    ):
        with pytest.raises(MarkupError, match="is not JSON serializable"):
            site({"a": text})

    # an array of numbers is a sequence of them
    assert render(htmx.div(hx_vals={"a": array("i", (1, 2))})) == (
        '<div hx-vals="{&quot;a&quot;:[1,2]}"></div>'
    )


@pytest.mark.parametrize(
    "headers",
    [
        {"X-A": "a\r\nSet-Cookie: x=1"},
        {"X-A": "a\nb"},
        {"X-A": "a\x00b"},
        {"X-A\r\nB": "a"},
        {"X A": "a"},
        {"": "a"},
        {"X-A:": "a"},
    ],
)
def test_headers_cannot_inject_others(headers: Mapping[str, str]) -> None:
    with pytest.raises(MarkupError):
        html_response(htmx.p("x"), headers=headers)

    with pytest.raises(MarkupError):
        htmx.respond(htmx.p("x"), headers=headers)


def test_values_of_data_and_status_attributes_are_text() -> None:
    for value in (object(), 1, b"x", ["a"]):
        with pytest.raises(MarkupError):
            htmx.div(data={"x": value})  # pyright: ignore[reportArgumentType]

    with pytest.raises(MarkupError):
        htmx.div(hx_status={404: 5})  # pyright: ignore[reportArgumentType]

    with pytest.raises(MarkupError):
        htmx.div(data=["a"])  # pyright: ignore[reportArgumentType]


@pytest.mark.parametrize(
    "text",
    ["a\u202eb", "a\u200bb", "a\u2060b", "a\u00adb", "\ufeffa", "a\u2028b", "a\ue000b", "a\u0085b"],
)
def test_invisible_characters_are_refused_in_names_and_addresses(text: str) -> None:
    with pytest.raises(MarkupError):
        htmx.a("x", href=f"/{text}")

    with pytest.raises(MarkupError):
        htmx.div(id=text)

    with pytest.raises(MarkupError):
        htmx.div(class_=[text])

    with pytest.raises(MarkupError):
        htmx.div(hx_get=f"/{text}")


def test_text_may_hold_what_languages_need() -> None:
    # bidirectional marks and joiners belong to text, they are not refused there
    text = "\u05e9\u05dc\u05d5\u05dd \u200f \U0001f468\u200d\U0001f469 \u00e9 \u4e2d\u6587"
    assert render(htmx.p(text)) == f"<p>{text}</p>"
    assert render(htmx.div(title=text)) == f'<div title="{text}"></div>'


def test_unicode_that_is_ordinary_is_accepted_in_urls_and_names() -> None:
    assert render(htmx.a("x", href="/z\u00f3\u0142w")) == '<a href="/z\u00f3\u0142w">x</a>'
    assert (
        render(htmx.div(id="u\u00f1ico", class_=["\u4e2d"]))
        == '<div id="u\u00f1ico" class="\u4e2d"></div>'
    )


def test_falsy_values_are_kept_where_they_mean_something() -> None:
    assert render(htmx.p(0)) == "<p>0</p>"
    assert render(htmx.p("")) == "<p></p>"
    assert render(htmx.p(None, "", 0)) == "<p>0</p>"
    assert render(htmx.td("x", colspan=1, rowspan=0)) == '<td colspan="1" rowspan="0">x</td>'
    assert render(htmx.input(value="")) == '<input value="">'
    assert render(htmx.input(value=None)) == "<input>"
    assert render(htmx.div(hidden=False)) == "<div></div>"
    assert render(htmx.div(class_="")) == "<div></div>"
    assert render(htmx.div(hx_boost=False)) == '<div hx-boost="false"></div>'
    assert render(htmx.div(hx_push_url=False)) == '<div hx-push-url="false"></div>'


def test_nodes_are_values() -> None:
    node = htmx.div("a", htmx.b("x"), id="i")
    assert node == htmx.div("a", htmx.b("x"), id="i")
    assert hash(node) == hash(htmx.div("a", htmx.b("x"), id="i"))
    assert node != htmx.div("a", htmx.b("x"), id="j")
    assert copy.deepcopy(node) == node
    assert copy.copy(node) == node
    assert render(copy.deepcopy(node)) == render(node)


def test_nodes_are_reusable_and_do_not_share_state() -> None:
    shared = htmx.b("x")
    first = htmx.div(shared, shared)
    assert render(first) == "<div><b>x</b><b>x</b></div>"
    assert render(htmx.div(first, first)).count("<b>x</b>") == 4
    items = [htmx.li("a"), htmx.li("b")]
    built = htmx.ul(items)
    items.append(htmx.li("c"))
    assert render(built) == "<ul><li>a</li><li>b</li></ul>"


def test_generators_are_refused_and_unpacked_in_order() -> None:
    def numbers() -> Any:
        yield "a"
        yield [htmx.b("1"), (htmx.i("2"),)]
        yield None
        yield "z"

    # a child is a node or a sequence: a generator is refused, unpacked it is read once, in order
    with pytest.raises(MarkupError, match="generator is not a valid child"):
        htmx.p(numbers())

    assert render(htmx.p(*numbers())) == "<p>a<b>1</b><i>2</i>z</p>"


def test_fragments_inside_elements_inside_fragments() -> None:
    inner = htmx.fragment("a", htmx.fragment("b", htmx.fragment("c")))
    assert render(htmx.div(inner, htmx.fragment("d"))) == "<div>abcd</div>"
    assert render(htmx.fragment()) == ""
    assert render(htmx.fragment(None, [], ())) == ""


def test_textarea_and_pre_line_breaks_survive_a_parse() -> None:
    import html5lib

    for tag in ("textarea", "pre"):
        for content in ("\nfirst", "\n\nsecond", "plain", "x\ny"):
            parsed = html5lib.parseFragment(
                render(getattr(htmx, tag)(content)), container="div", treebuilder="etree"
            )
            assert (parsed[0].text or "") == content, (tag, content)


def test_a_failing_render_never_leaks_a_half_response() -> None:
    node: Any = htmx.span("x")
    for _ in range(200):
        node = htmx.span(node)

    with pytest.raises(MarkupError):
        html_response(node)

    # the same with headers: still the failure, never a response
    with pytest.raises(MarkupError):
        html_response(node, headers={"X-A": "b"})


def test_size_limit_counts_every_piece() -> None:
    node = htmx.div(*(htmx.p("x" * 100) for _ in range(100)))
    assert len(render(node, max_size=1_000_000)) > 10_000
    with pytest.raises(MarkupError, match="too long"):
        render(node, max_size=5_000)

    with pytest.raises(MarkupError, match="too long"):
        render(htmx.p("x" * 10_000), max_size=100)


def test_large_inputs_are_handled_quickly() -> None:
    started = time.perf_counter()
    render(htmx.p("x" * 2_000_000))
    render(htmx.div(*(htmx.span(str(i)) for i in range(20_000))))
    assert time.perf_counter() - started < 10


@pytest.mark.parametrize(
    ("build", "size"),
    [
        (lambda text: htmx.div(hx_trigger=text), 50_000),
        (lambda text: htmx.div(hx_target=text), 50_000),
        (lambda text: htmx.div(hx_swap=text), 50_000),
        (lambda text: htmx.a("x", href=text), 50_000),
        (lambda text: htmx.div(class_=text), 50_000),
        (lambda text: htmx.img(src="/a.png", alt="", srcset=text), 50_000),
    ],
)
def test_hostile_long_values_do_not_take_long_to_refuse(build: Any, size: int) -> None:
    for text in ("a " * size, "(" * size, "a:" * size, "a, " * size, "\t" * size, "x:(" * size):
        started = time.perf_counter()
        try:
            build(text)

        except MarkupError, TypeError:
            pass

        assert time.perf_counter() - started < 2, text[:5]


def test_comments_and_raw_are_the_only_nodes_which_hold_markup_as_it_is() -> None:
    assert render(Comment(text="x")) == "<!--x-->"
    assert render(Raw(markup="<b>")) == "<b>"
    assert render(Fragment(children=("<b>",))) == "&lt;b&gt;"


def test_direct_construction_is_checked_like_the_functions() -> None:
    with pytest.raises(ValidationError):
        A(attributes={"href": "javascript:alert(1)"})

    with pytest.raises(ValidationError):
        Script(attributes={"src": "/a.js"}, children=("x",))

    with pytest.raises(ValidationError):
        Div(attributes={"hx-on": "x"})

    with pytest.raises(ValidationError):
        Div(attributes={"data-A": "x"})

    with pytest.raises(ValidationError):
        Div(attributes={"hx-status:abc": "x"})

    with pytest.raises(ValidationError):
        Div(children=(True,))  # pyright: ignore[reportArgumentType]


def test_the_noopener_rule_survives_direct_construction() -> None:
    link = A(attributes={"href": "/x", "target": "_blank"}, children=("x",))
    assert render(link) == '<a href="/x" target="_blank" rel="noopener">x</a>'


# --- found by an attempt to break the library from the outside ---------------------------------


@pytest.mark.parametrize(
    "key",
    ["hx-on", "hx-get", "hx-vals", "hx-trigger", "hx-action", "hx-on--event", "hx", "htmx-get"],
)
def test_data_attributes_cannot_spell_htmx_attributes(key: str) -> None:
    # htmx reads data-hx-* exactly as hx-*, which would be every rule about hx-* gone
    with pytest.raises(MarkupError):
        htmx.div(data={key: "load -> window.PWNED=1"})

    with pytest.raises(ValidationError):
        Div(attributes={f"data-{key}": "x"})

    assert render(htmx.div(data={"hexagon": "x", "hash": "y"})) == (
        '<div data-hexagon="x" data-hash="y"></div>'
    )


@pytest.mark.parametrize(
    "text",
    [
        "js:alert(1)",
        "javascript:alert(1)",
        "JavaScript:alert(1)",
        "JS:x",
        "  javascript:x",
        "\tjs:x",
    ],
)
def test_htmx_never_gets_text_which_it_runs_as_code(text: str) -> None:
    for attribute in (
        "hx_confirm",
        "hx_target",
        "hx_select",
        "hx_include",
        "hx_indicator",
        "hx_disable",
        "hx_sync",
    ):
        with pytest.raises(MarkupError):
            htmx.div(**{attribute: text})

    # htmx runs only a whole value as code - text inside JSON is data, sent as it is
    assert render(htmx.div(hx_vals={"a": {"b": [text]}}))
    assert render(htmx.div(hx_headers={"X-A": text.strip()}))

    with pytest.raises(MarkupError):
        htmx.div(hx_status={404: f"target:{text}"})

    with pytest.raises(MarkupError):
        htmx.div(hx_swap_oob=f"beforeend:{text}")

    with pytest.raises(MarkupError):
        htmx.div(hx_trigger=text)


def test_hx_config_cannot_replace_the_request() -> None:
    for config in (
        {"action": "javascript:window.PWNED=1"},
        {"action": "//evil.test"},
        {"method": "DELETE"},
        {"body": "x"},
        {"headers": {"a": "b"}},
        {"mode": "no-cors"},
        {"signal": 1},
    ):
        with pytest.raises(MarkupError):
            htmx.button(hx_get="/ok", hx_config=config)  # pyright: ignore[reportArgumentType]

    assert render(
        htmx.button(hx_get="/ok", hx_config={"timeout": 5000, "credentials": "omit"})
    ) == (
        '<button hx-get="/ok" hx-config="'
        "{&quot;timeout&quot;:5000,&quot;credentials&quot;:&quot;omit&quot;}"
        '"></button>'
    )


def test_hx_headers_are_headers() -> None:
    assert render(htmx.div(hx_headers={"X-Token": "1"})) == (
        '<div hx-headers="{&quot;X-Token&quot;:&quot;1&quot;}"></div>'
    )
    for headers in ({"X Token": "1"}, {"X-T": "a\r\nb"}, {"X-T": 1}, {"": "x"}):
        with pytest.raises(MarkupError):
            htmx.div(hx_headers=headers)  # pyright: ignore[reportArgumentType]


def test_status_attributes_are_held_to_a_grammar() -> None:
    assert render(htmx.div(hx_status={"4xx": "swap:none target:#errors"})) == (
        '<div hx-status:4xx="swap:none target:#errors"></div>'
    )
    for value in (
        "js:alert(1)",
        "swap:nope",
        "unknown:x",
        "target:[x]",
        "",
        "swap",
        "push:javascript:x",
    ):
        with pytest.raises(MarkupError):
            htmx.div(hx_status={404: value})

    for key in ("\u0664\u0660\u0664", "abc", "4", "4xxx", "40", "-404", "4 4"):
        with pytest.raises(MarkupError):
            htmx.div(hx_status={key: "swap:none"})


def test_history_addresses_are_of_this_site_only() -> None:
    other_origins = ("https://example.com/x", "http://example.com/", "//example.com/x")
    for address in other_origins:
        with pytest.raises(MarkupError):
            htmx.div(hx_push_url=address)

        with pytest.raises(MarkupError):
            htmx.div(hx_replace_url=address)

        for modifier in ("push", "replace"):
            with pytest.raises(MarkupError):
                htmx.div(hx_status={404: f"{modifier}:{address}"})

        with pytest.raises(ValidationError):
            PushUrl(url=address)

        with pytest.raises(ValidationError):
            ReplaceUrl(url=address)

    for address in ("/x?a=1", "x/y", "?tab=2", "#top"):
        assert f'hx-push-url="{address}"' in render(htmx.div(hx_push_url=address))
        assert f'hx-replace-url="{address}"' in render(htmx.div(hx_replace_url=address))
        assert f'hx-status:404="push:{address}"' in render(
            htmx.div(hx_status={404: f"push:{address}"})
        )

    # the switches stay what they were
    assert 'hx-push-url="true"' in render(htmx.div(hx_push_url=True))
    assert 'hx-replace-url="false"' in render(htmx.div(hx_replace_url="false"))


def test_code_is_refused_in_a_trigger_by_every_prefix_in_any_case() -> None:
    # events are named by any word, so only the check for code refuses these
    events = ("a:js:b", "a:JS:b", "a:Js:b", "a:javascript:b", "a:JavaScript:b", "a:JAVASCRIPT:b")
    for event in events:
        with pytest.raises(MarkupError):
            htmx.div(hx_trigger=event)

        with pytest.raises(MarkupError):
            htmx.trigger(event)

    for modifier in ("JS:x", "javascript:x", "JavaScript:x"):
        with pytest.raises(MarkupError):
            htmx.div(hx_trigger=f"click delay:{modifier}")

    for prefix in ("JavaScript:x", "JS:x"):
        with pytest.raises(ValidationError):
            Trigger(event="click", target=prefix)

    assert 'hx-trigger="a:b"' in render(htmx.div(hx_trigger="a:b"))


def test_a_swap_state_and_its_function_refuse_in_their_own_ways() -> None:
    # the function reports the refusal itself, the state as the validation error it is made of
    with pytest.raises(MarkupError):
        htmx.swap(swap_delay="zz")

    with pytest.raises(ValidationError):
        Swap(swap_delay="zz")


def test_a_document_is_made_of_a_head_and_a_body() -> None:
    with pytest.raises(MarkupError, match="head and a body"):
        htmx.document(htmx.div(), htmx.body(), lang="en")  # pyright: ignore[reportArgumentType]

    with pytest.raises(MarkupError, match="head and a body"):
        htmx.document(htmx.head(), htmx.div(), lang="en")  # pyright: ignore[reportArgumentType]


def test_the_base_of_a_page_stays_on_the_site() -> None:
    assert render(htmx.base(href="/app/")) == '<base href="/app/">'
    for href in ("https://evil.test/", "//evil.test/", "http://x.test", "javascript:x"):
        with pytest.raises(MarkupError):
            htmx.base(href=href)


@pytest.mark.parametrize("target", ["_blank", "_BLANK", "_Blank"])
def test_target_blank_gets_noopener_in_any_case(target: str) -> None:
    assert 'rel="noopener"' in render(htmx.a("x", href="/", target=target))
    assert 'rel="noopener"' in render(htmx.area(alt="x", target=target))


def test_ping_urls_are_each_a_url() -> None:
    assert 'ping="/a /b"' in render(htmx.a("x", href="/", ping=["/a", "/b"]))
    with pytest.raises(MarkupError):
        htmx.a("x", href="/", ping=["/a /b"])

    with pytest.raises(MarkupError):
        htmx.a("x", href="/", ping=["/a", "javascript:x"])


def test_responses_own_their_headers() -> None:
    for headers in (
        {"HX-Redirect": "javascript:alert(1)"},
        {"hx-trigger": "x"},
        {"Content-Type": "text/html; charset=utf-7"},
        {"content-length": "1"},
    ):
        with pytest.raises(MarkupError):
            htmx.respond(htmx.p("x"), headers=headers)

    for headers in ({"Content-Type": "x"}, {"content-length": "1"}):
        with pytest.raises(MarkupError):
            html_response(htmx.p("x"), headers=headers)

    assert (
        htmx.respond(htmx.p("x"), headers={"Cache-Control": "no-store"}).headers["cache-control"]
        == "no-store"
    )
    assert html_response(
        htmx.p("x"), headers={"Content-Security-Policy": "default-src 'none'"}
    ).headers["content-security-policy"]


def _page() -> Any:
    return htmx.document(
        htmx.head(htmx.title("t"), htmx.inline_script("run()")),
        htmx.body(htmx.p("x")),
        lang="en",
    )


def test_a_document_is_never_sent_without_its_policy() -> None:
    with pytest.raises(MarkupError, match="document_response"):
        html_response(_page())  # pyright: ignore[reportArgumentType]

    with pytest.raises(MarkupError, match="document_response"):
        htmx.respond(_page())  # pyright: ignore[reportArgumentType]

    seen: Sequence[InlineSources] = []

    def policy(sources: InlineSources) -> str:
        seen.append(sources)
        return "default-src 'none'"

    response = document_response(_page(), policy=policy, status_code=201)
    assert response.status_code == 201
    assert response.headers["content-security-policy"] == "default-src 'none'"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.body.startswith(b"<!doctype html>")
    # the policy is made from the hashes of what the document holds
    assert len(seen) == 1
    assert seen[0] == _page().inline_sources()
    assert len(seen[0].scripts) >= 1


def test_the_policy_of_a_document_cannot_be_given_as_a_header() -> None:
    for name in ("Content-Security-Policy", "content-security-policy"):
        with pytest.raises(MarkupError, match="policy"):
            document_response(_page(), policy=lambda _: "x", headers={name: "default-src *"})

    for headers in ({"Content-Type": "x"}, {"content-length": "1"}, {"X-A": "a\nb"}):
        with pytest.raises(MarkupError):
            document_response(_page(), policy=lambda _: "x", headers=headers)

    with pytest.raises(MarkupError):
        document_response(_page(), policy=lambda _: "a\nb")

    kept = document_response(
        _page(), policy=lambda _: "x", headers={"Referrer-Policy": "no-referrer"}
    )
    assert kept.headers["referrer-policy"] == "no-referrer"


def test_numbers_too_large_to_write_never_raise_a_value_error() -> None:
    for build in (
        lambda: render(htmx.div(10**5000)),
        lambda: htmx.meter("x", value=10**5000),
        lambda: htmx.meter("x", max=-(10**5000)),
        lambda: htmx.td("x", colspan=10**5000),
        lambda: htmx.div(hx_vals={"a": 10**5000}),
        lambda: htmx.json_script("x", 10**5000),
    ):
        with pytest.raises(MarkupError):
            build()


# --- found by a review of the code ------------------------------------------------------------


def _parsed_text(markup: str) -> str:
    import html5lib

    fragment = html5lib.parseFragment(markup, container="div", treebuilder="etree")
    return fragment[0].text or ""


def test_a_comment_cannot_end_early() -> None:
    import html5lib

    for text in ("->x", "->", ">x", "a--b", "a-", "<!x"):
        with pytest.raises(MarkupError):
            htmx.comment(text)

    for text in ("x", "a->b", "a>b", " ->"):
        written = render(htmx.div(htmx.comment(text), "after"))
        parsed = html5lib.parseFragment(written, container="div", treebuilder="etree")
        assert parsed[0].text is None or parsed[0].text == "", written  # the text is in the tail
        assert [child.tail for child in parsed[0]] == ["after"], written


@pytest.mark.parametrize("tag", ["pre", "textarea"])
@pytest.mark.parametrize(
    "children",
    [
        ("\nx",),
        (None, "\nx"),
        ("", "\nx"),
        ("", None, "\nx"),
        ("\n\nx",),
        ("\rx",),
        ("\r\nx",),
        ("x\n",),
        ("a", "\nb"),
        ("\n",),
    ],
)
def test_a_leading_line_break_survives_whatever_comes_first(
    tag: str, children: Sequence[Any]
) -> None:
    wanted = "".join(child for child in children if isinstance(child, str)).replace("\r\n", "\n")
    wanted = wanted.replace("\r", "\n")
    assert _parsed_text(render(getattr(htmx, tag)(*children))) == wanted


def test_a_leading_line_break_survives_a_fragment_and_a_nested_node() -> None:
    assert _parsed_text(render(htmx.pre(htmx.fragment("\nx")))) == "\nx"
    assert _parsed_text(render(htmx.pre(htmx.fragment(None, htmx.fragment(""), "\nx")))) == "\nx"
    assert render(htmx.pre(htmx.b("\nx"))) == "<pre><b>\nx</b></pre>"  # it is not at the start


def test_selectors_of_triggers_are_quoted_when_they_hold_spaces() -> None:
    assert render(htmx.div(hx_trigger=htmx.trigger("click", from_="form input"))) == (
        '<div hx-trigger="click from:&quot;form input&quot;"></div>'
    )
    assert 'from:"x y"' in render(htmx.div(hx_trigger='click from:"x y"')).replace("&quot;", '"')
    for trigger in (
        "click from:",
        'click from:"x',
        "click from:x y z",
        "click once (",
        "click  once",
    ):
        with pytest.raises(MarkupError):
            htmx.div(hx_trigger=trigger)

    with pytest.raises(MarkupError):
        htmx.trigger("click", from_='it\'s a "both" x')


def test_selectors_of_triggers_with_commas_or_parentheses_are_quoted() -> None:
    assert htmx.trigger("click", from_="a,b").text() == 'click from:"a,b"'
    rendered = htmx.trigger("click", from_="div:is(.a,.b)").text()
    assert rendered == 'click from:"div:is(.a,.b)"'
    assert render(htmx.div(hx_trigger=htmx.trigger("click", from_="div:is(.a,.b)")))
    assert render(htmx.div(hx_trigger=htmx.trigger("click", from_="div:is(.a)")))


def test_triggers_are_split_where_htmx_splits_them() -> None:
    # a quote opened inside parentheses is not closed before the comma - htmx keeps it as one part
    assert len(_split_triggers('click from:"div:is(.a", keyup from:"x)"')) == 1
    assert len(_split_triggers("click, keyup")) == 2
    assert len(_split_triggers('click from:"a, b"')) == 1


def test_intervals_and_thresholds_are_read_as_htmx_reads_them() -> None:
    for trigger in (
        "click delay:0.5s",
        "click delay:.5s",
        "click delay:1m",
        "click throttle:250",
        "every 2s",
        "every 500ms",
        "every 100",
        "intersect threshold:1.0",
        "intersect threshold:0.5",
        "intersect threshold:1",
        "intersect threshold:0",
        'intersect rootMargin:"10px 20px"',
        "intersect root:body",
    ):
        render(htmx.div(hx_trigger=trigger))

    for trigger in (
        "click delay:soon",
        "intersect threshold:1.5",
        "intersect threshold:2",
        # htmx reads the interval of polling as a key, where a dot nests: 1.5s would be 1ms
        "every 1.5s",
        "every .5s",
        "every 0.5s",
        "every 0",
        "every 0s",
        "every 99ms",
        "every 61m",
    ):
        with pytest.raises(MarkupError):
            htmx.div(hx_trigger=trigger)

    assert "swap:0.5s" in render(htmx.div(hx_swap="innerHTML swap:0.5s"))


def test_selectors_may_hold_what_css_selectors_hold() -> None:
    for selector in (
        "#a, #b",
        "[name=x]",
        ".a, .b",
        "input[type='text']",
        "#a\\\\:b",
        "ul > li:nth-child(2)",
        "#ñ",
        "closest [data-x]",
    ):
        render(htmx.div(hx_target=selector, hx_include=selector))

    # hx-select-oob is cut at the colon - what follows it is a swap style - so no pseudo-class
    for selector in ("#a, #b", "[name=x]", ".a, .b", "input[type='text']", "#ñ"):
        render(htmx.div(hx_select_oob=selector))

    for selector in ("ul > li:nth-child(2)", "#a\\\\:b", "a:hover"):
        with pytest.raises(MarkupError):
            htmx.div(hx_select_oob=selector)

    render(htmx.p("x"))
    assert htmx.respond(htmx.p("x"), retarget="#a, #b").headers["hx-retarget"] == "#a, #b"
    for selector in ("a;b", "a{b}", "<b>", "a\tb", "a\nb"):
        with pytest.raises(MarkupError):
            htmx.div(hx_target=selector)


def test_oob_swaps_are_read_as_htmx_reads_them() -> None:
    for value in (
        "true",
        "beforeend",
        "beforeend:#list",
        "outerHTML target:#x",
        "innerHTML swap:1s",
    ):
        render(htmx.div(hx_swap_oob=value))

    for value in (
        "beforeend:#a .b",
        "innerHTML:closest div",
        "true:",
        "beforeend:",
        "outerHTML target:",
    ):
        with pytest.raises(MarkupError):
            htmx.div(hx_swap_oob=value)


def test_htmx_partials_can_be_written() -> None:
    assert render(htmx.partial(htmx.li("x"), hx_target="#list", hx_swap="beforeend")) == (
        '<hx-partial hx-target="#list" hx-swap="beforeend"><li>x</li></hx-partial>'
    )


def test_inheritance_can_be_asked_for() -> None:
    assert render(htmx.form(hx_target_inherited="#out", hx_swap_inherited="outerHTML")) == (
        '<form hx-target:inherited="#out" hx-swap:inherited="outerHTML"></form>'
    )
    with pytest.raises(MarkupError):
        htmx.div(hx_target_inherited="js:x")

    with pytest.raises(ValidationError):
        Div(attributes={"hx-on:inherited": "x"})


def test_flags_are_bare_or_have_their_values() -> None:
    assert render(htmx.div(hidden=True)) == "<div hidden></div>"
    assert render(htmx.div(hidden="until-found")) == '<div hidden="until-found"></div>'
    assert render(htmx.div(popover=True)) == "<div popover></div>"
    assert render(htmx.div(popover="manual")) == '<div popover="manual"></div>'
    assert render(htmx.img(src="/a.png", alt="", crossorigin=True)) == (
        '<img src="/a.png" alt="" crossorigin>'
    )
    assert render(htmx.a("x", href="/a.pdf", download=True)) == '<a href="/a.pdf" download>x</a>'
    assert render(htmx.a("x", href="/a.pdf", download="report.pdf")) == (
        '<a href="/a.pdf" download="report.pdf">x</a>'
    )
    for build in (
        lambda: htmx.div(hidden="yes"),
        lambda: htmx.div(popover="nope"),
        lambda: htmx.div(hidden=1),
    ):
        with pytest.raises(MarkupError):
            build()


def test_field_values_and_limits_may_be_numbers() -> None:
    assert render(htmx.input(type="number", min=0, max=10, step=0.5, value=5)) == (
        '<input type="number" min="0" max="10" step="0.5" value="5">'
    )
    assert render(htmx.input(value=0)) == '<input value="0">'
    assert render(htmx.input(type="date", min="2024-01-01")) == (
        '<input type="date" min="2024-01-01">'
    )
    for value in (True, float("nan"), object()):
        with pytest.raises(MarkupError):
            htmx.input(value=value)  # pyright: ignore[reportArgumentType]


def test_true_and_false_choices_take_booleans() -> None:
    assert render(htmx.div(contenteditable=True, draggable=False, spellcheck=True)) == (
        '<div contenteditable="true" draggable="false" spellcheck="true"></div>'
    )
    assert render(htmx.div(aria_pressed=True, aria_current=False, aria_expanded="false")) == (
        '<div aria-pressed="true" aria-current="false" aria-expanded="false"></div>'
    )
    assert render(htmx.div(contenteditable="plaintext-only")) == (
        '<div contenteditable="plaintext-only"></div>'
    )
    with pytest.raises(MarkupError):
        htmx.div(lang_=True)  # pyright: ignore[reportCallIssue]


def test_false_leaves_an_attribute_out_unless_it_means_false() -> None:
    condition = False
    assert render(htmx.div(class_=condition and "x", title=condition, id=None)) == "<div></div>"
    assert render(htmx.div(class_=["a", condition and "b", None, "c"])) == '<div class="a c"></div>'
    assert render(htmx.td("x", colspan=False)) == "<td>x</td>"
    assert render(htmx.div(data={"a": None, "b": "x"})) == '<div data-b="x"></div>'
    assert render(htmx.div(hx_boost=False)) == '<div hx-boost="false"></div>'
    assert render(htmx.div(draggable=False)) == '<div draggable="false"></div>'
    assert render(htmx.div(aria_hidden=False)) == '<div aria-hidden="false"></div>'
    assert render(htmx.input(disabled=False)) == "<input>"


def test_srcsets_may_hold_bare_addresses_and_fractions() -> None:
    assert 'srcset="/a.png, /b.png 2x, /c.png .5x, /d.png 480w"' in render(
        htmx.img(
            src="/a.png",
            alt="",
            srcset=["/a.png", ("/b.png", "2x"), ("/c.png", ".5x"), ("/d.png", "480w")],
        )
    )
    for candidate in (("/a.png", "big"), ("/a.png", "2"), ("/a.png", "x"), ("/a.png 1x 2x", "1x")):
        with pytest.raises(MarkupError):
            htmx.img(src="/a.png", alt="", srcset=[candidate])


def test_standard_attributes_which_were_missing_are_there() -> None:
    assert render(
        htmx.div(itemscope=True, itemprop="name", itemtype="https://schema.org/Thing")
    ) == ('<div itemscope itemprop="name" itemtype="https://schema.org/Thing"></div>')
    assert render(htmx.meta(charset="UTF-8")) == '<meta charset="UTF-8">'
    assert render(htmx.meta(property="og:title", content="x")) == (
        '<meta property="og:title" content="x">'
    )
    assert render(
        htmx.meta(name="theme-color", content="#fff", media="(prefers-color-scheme: dark)")
    )
    assert render(htmx.dialog(closedby="any")) == '<dialog closedby="any"></dialog>'
    assert render(htmx.div(role=["button", "link"])) == '<div role="button link"></div>'
    assert render(htmx.div(role="image")) == '<div role="image"></div>'
    with pytest.raises(MarkupError):
        htmx.div(itemtype="javascript:x")

    with pytest.raises(MarkupError):
        htmx.meta(http_equiv="content-security-policy", content="default-src *")  # pyright: ignore[reportArgumentType]


def test_only_what_can_be_rendered_is_rendered() -> None:
    for thing in (1.5, b"x", [htmx.b("x")], {"a": 1}, object(), True):
        with pytest.raises(MarkupError):
            render(thing)  # pyright: ignore[reportArgumentType]

    with pytest.raises(MarkupError):
        htmx.respond(1.5)  # pyright: ignore[reportArgumentType]

    assert render("text") == "text"
    assert render(3) == "3"
    assert render(None) == ""


def test_headers_carry_latin_1_and_addresses_are_written_escaped() -> None:
    with pytest.raises(MarkupError):
        htmx.respond(htmx.p("x"), headers={"X-A": "ł"})

    with pytest.raises(MarkupError):
        html_response(htmx.p("x"), headers={"X-A": "\U0001f600"})

    redirected = htmx.respond(htmx.p("x"), navigate=Redirect(url="/ścieżka"))
    assert redirected.headers["hx-redirect"] == "/%C5%9Bcie%C5%BCka"
    located = htmx.respond(htmx.p("x"), navigate=Location(url="/\U0001f600"))
    assert located.headers["hx-location"] == '{"path":"/%F0%9F%98%80"}'
    assert htmx.respond(htmx.p("x"), headers={"X-A": "café"}).headers["x-a"]


def test_endless_iterables_of_nothing_are_stopped() -> None:
    # a child is never an iterator, so an endless one is refused before it is walked
    with pytest.raises(MarkupError, match="generator is not a valid child"):
        htmx.div([] for _ in itertools.count())  # pyright: ignore[reportArgumentType]

    with pytest.raises(MarkupError, match="repeat is not a valid child"):
        htmx.div(itertools.repeat(None))  # pyright: ignore[reportArgumentType]

    with pytest.raises(MarkupError, match="Too many"):
        htmx.div(((),) * 200_000)

    # flatten itself takes any iterable of children, and stops an endless one
    with pytest.raises(MarkupError, match="Too many"):
        flatten([] for _ in itertools.count())

    with pytest.raises(MarkupError, match="Too many"):
        flatten(itertools.repeat(None))


def test_unordered_collections_are_not_children() -> None:
    keyed = {"a": 1}
    for children in ({"a", "b"}, frozenset({"a"}), keyed, keyed.keys(), keyed.values()):
        with pytest.raises(MarkupError, match="is not a valid child"):
            htmx.div(children)  # pyright: ignore[reportArgumentType]

    assert render(htmx.div(list("ab"), tuple("cd"), range(2))) == "<div>abcd01</div>"


def test_bytes_and_text_which_is_no_str_are_not_children() -> None:
    # sequences, but not of children: their items would be written as numbers or letters
    for children in (b"<b>", bytearray(b"<b>"), memoryview(b"<b>"), UserString("<b>")):
        with pytest.raises(MarkupError, match="is not a valid child"):
            htmx.div(children)  # pyright: ignore[reportArgumentType]

        with pytest.raises(MarkupError, match="is not a valid child"):
            htmx.div([children])  # pyright: ignore[reportArgumentType]


def test_numbers_are_written_with_ascii_digits_only() -> None:
    for text in ("\u0663", "\u0661\u0662", "\uff11"):
        with pytest.raises(ValidationError):
            Div(attributes={"tabindex": text})

        with pytest.raises(ValidationError):
            Div(attributes={"aria-level": text})

    from paive.markup._elements import Td

    with pytest.raises(ValidationError):
        Td(attributes={"colspan": "\u0663"})


def test_numbers_which_are_enumerations_are_written_as_numbers() -> None:
    import enum

    class Level(enum.IntEnum):
        LOW = 1

    class Ratio(enum.IntEnum):
        HALF = 5

    assert render(htmx.progress(value=Ratio.HALF, max=Level.LOW)) == (
        '<progress value="5" max="1"></progress>'
    )
    assert render(htmx.td("x", colspan=Level.LOW)) == '<td colspan="1">x</td>'
    assert render(htmx.p(Level.LOW)) == "<p>1</p>"


def test_joiners_are_allowed_where_other_invisible_characters_are_not() -> None:
    family = "/\U0001f468\u200d\U0001f469\u200d\U0001f467"
    assert render(htmx.a("x", href=family)) == f'<a href="{family}">x</a>'
    assert render(htmx.div(class_=["a\u200cb"])) == '<div class="a\u200cb"></div>'
    for hidden in ("\u200b", "\u200e", "\u202e", "\u2060", "\ufeff", "­"):
        with pytest.raises(MarkupError):
            htmx.a("x", href=f"/a{hidden}b")


def test_attributes_of_an_element_cannot_be_changed_after_they_are_checked() -> None:
    element = htmx.div("x", id="a")
    with pytest.raises((TypeError, AttributeError)):
        element.attributes["onclick"] = "alert(1)"  # pyright: ignore[reportIndexIssue]

    assert render(element) == '<div id="a">x</div>'


def test_data_of_an_inline_script_is_scrubbed_once_when_it_is_made() -> None:
    script = htmx.inline_script("x()", data={"x": "a\x01b\ud800"})

    assert render(script) == '<script data-x="a\ufffdb\ufffd">x()</script>'


def test_responses_do_not_take_htmx_headers_from_the_caller() -> None:
    with pytest.raises(MarkupError):
        html_response(htmx.div(), headers={"HX-Redirect": "javascript:alert(1)"})

    with pytest.raises(MarkupError):
        htmx.respond(htmx.div(), headers={"HX-Trigger": "x"})

    assert htmx.respond(htmx.div(), navigate=Redirect(url="/x")).headers["hx-redirect"] == "/x"


def test_empty_url_lists_leave_the_attribute_out() -> None:
    assert render(htmx.img(src="/a.png", alt="", srcset=[])) == '<img src="/a.png" alt="">'


def test_status_addresses_hold_no_further_settings() -> None:
    # htmx parses status settings as options, where a comma starts the next one
    for status in ("push:/x?a=1,2", "push:/x,target:body", "replace:/a,swap:outerHTML"):
        with pytest.raises(MarkupError):
            htmx.div(hx_status={404: status})

    assert 'hx-status:404="push:/x?a=1"' in render(htmx.div(hx_status={404: "push:/x?a=1"}))


def test_locations_are_sent_as_a_path_htmx_never_reads_options_from() -> None:
    url = "/a,path:/admin/x,target:body,swap:outerHTML"
    located = htmx.respond(htmx.p("x"), navigate=Location(url=url))
    assert json.loads(located.headers["hx-location"]) == {"path": url}


def test_a_written_htmx_config_holds_only_safe_settings() -> None:
    for content in (
        '{"prefix":"x-"}',
        '{"mode":"cors"}',
        "[]",
        "not json",
    ):
        with pytest.raises(MarkupError):
            htmx.meta(name="htmx-config", content=content)

        with pytest.raises(MarkupError):
            htmx.meta(name=" HTMX-Config ", content=content)

    assert render(htmx.meta(name="htmx-config", content='{"defaultSwap":"outerHTML"}'))
    assert render(htmx.meta(name="description", content='{"prefix":"x-"}'))


def test_swap_flags_are_written_when_given_and_scroll_targets_come_with_their_edge() -> None:
    assert htmx.swap("innerHTML", transition=False).text() == "innerHTML transition:false"
    assert htmx.swap("innerHTML", strip=True).text() == "innerHTML strip:true"
    assert htmx.swap("innerHTML").text() == "innerHTML"
    assert (
        htmx.swap(scroll=ScrollTo(edge="top", target="#x")).text()
        == "innerHTML scroll:top scrollTarget:#x"
    )
    assert (
        htmx.swap(show=ScrollTo(edge="bottom", target="#y")).text()
        == "innerHTML show:bottom showTarget:#y"
    )
    assert htmx.swap(scroll="top", show="bottom").text() == "innerHTML scroll:top show:bottom"


def test_switches_are_true_or_false_and_only_looked_up_ones_are_inherited() -> None:
    # htmx reads any text but "false" as on - "undefined" would boost
    with pytest.raises(MarkupError):
        htmx.div(hx_boost="undefined")  # pyright: ignore[reportArgumentType]

    with pytest.raises(MarkupError):
        htmx.div(hx_swap_oob_inherited="true")  # pyright: ignore[reportCallIssue]

    assert render(htmx.div(hx_target_inherited="#x")) == '<div hx-target:inherited="#x"></div>'


def test_a_page_has_a_language_and_a_title() -> None:
    for lang in ("", " ", "english language", "e", "en_US", "x", "x-", "x--a", "x-toolongsubtag"):
        with pytest.raises(MarkupError):
            htmx.document(htmx.head(htmx.title("t")), htmx.body(), lang=lang)

    for lang in ("en", "pt-BR", "zh-Hant-TW", "x-klingon", "x-a-b"):
        assert render(htmx.document(htmx.head(htmx.title("t")), htmx.body(), lang=lang))

    for title in ("", "  ", None):
        with pytest.raises(MarkupError):
            htmx.title(title)


def test_a_quoted_selector_may_hold_commas() -> None:
    assert render(htmx.div(hx_trigger='click from:"a, b", keyup')) == (
        '<div hx-trigger="click from:&quot;a, b&quot;, keyup"></div>'
    )
    with pytest.raises(MarkupError):
        htmx.div(hx_trigger='click from:"a, b')


def test_a_scroll_target_is_checked_when_made() -> None:
    with pytest.raises(ValidationError):
        ScrollTo(edge="top", target="a b")

    assert htmx.swap(scroll=ScrollTo(edge="top", target="#list")).text() == (
        "innerHTML scroll:top scrollTarget:#list"
    )


def test_navigation_may_lead_to_another_site_but_never_to_code() -> None:
    # another site is allowed on purpose - checking an address taken from a request is the
    # application's, as it is for a link
    redirected = htmx.respond(htmx.p("x"), navigate=Redirect(url="https://example.com/a"))
    assert redirected.headers["hx-redirect"] == "https://example.com/a"
    for url in ("javascript:alert(1)", "//example.com", "data:text/html,x"):
        with pytest.raises(ValidationError):
            Redirect(url=url)


def test_a_swap_target_is_never_code() -> None:
    for text in ("innerHTML target:js:x", "innerHTML target:javascript:x"):
        with pytest.raises(MarkupError):
            htmx.div(hx_swap=text)

    with pytest.raises((MarkupError, ValidationError)):
        htmx.swap("innerHTML", target="js:x")
