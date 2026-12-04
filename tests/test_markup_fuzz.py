import re
from collections.abc import Mapping, MutableMapping, MutableSequence, Sequence
from html import unescape
from html.parser import HTMLParser
from typing import Any

import html5lib
import pytest
from haiway import ValidationError
from hypothesis import HealthCheck, assume, given, settings
from hypothesis import strategies as st

from paive.markup import MarkupError, Node, htmx, render
from paive.markup._kinds import (
    Boolean,
    Flag,
    HistoryUrlKind,
    ImageSet,
    Url,
    UrlList,
)
from paive.markup._nodes import Element
from paive.markup._spec import SPECS, VOID

TAGS = sorted(SPECS)
HOSTILE = [
    "",
    " ",
    "javascript:alert(1)",
    '"><script>alert(1)</script>',
    "'><img src=x onerror=alert(1)>",
    "\x00",
    "a\r\nb",
    "click[ctrlKey]",
    "js:evil()",
    "{}",
    "[x]",
    "\u202e",
    "//evil.test",
    "data:text/html,x",
    "x" * 3000,
    "true",
    "false",
    "innerHTML",
    "outerHTML swap:1s",
    "_blank",
    "allow-scripts allow-same-origin",
    "/ok",
    "https://ok.test/a",
]


class Odd:
    def __str__(self) -> str:
        return "<script>"

    def __iter__(self) -> Any:
        return iter(["<script>"])


VALUES = st.one_of(
    st.none(),
    st.booleans(),
    st.integers(),
    st.floats(),
    st.text(max_size=20),
    st.sampled_from(HOSTILE),
    st.binary(max_size=4),
    st.lists(st.one_of(st.text(max_size=8), st.sampled_from(HOSTILE)), max_size=3),
    st.dictionaries(st.text(max_size=6), st.one_of(st.text(max_size=6), st.integers()), max_size=3),
    st.lists(st.tuples(st.sampled_from(HOSTILE), st.text(max_size=3)), max_size=2),
    st.just(Odd()),
)
CHILDREN = st.one_of(
    st.none(),
    st.booleans(),
    st.integers(),
    st.floats(),
    st.text(max_size=20),
    st.sampled_from(HOSTILE),
    st.lists(st.text(max_size=5), max_size=3),
    st.just(Odd()),
    st.just(htmx.b("x")),
    st.just(htmx.fragment("a", htmx.i("b"))),
)


URLS = [
    "/a",
    "a/b",
    "nav",
    "?q=1",
    "#f",
    "https://x.test/a?b#c",
    "http://x.test",
    "mailto:a@b.test",
    "tel:+4812",
    "javascript:alert(1)",
    "JaVaScRiPt:x",
    "vbscript:x",
    "//evil.test",
    "data:text/html,x",
    "data:image/png;base64,AAAA",
    "data:,",
    "java\tscript:x",
    " javascript:x",
    "\u202e/x",
    "/a b",
    "http://x\\y",
    "\x00",
]
SWAPS = [
    "innerHTML",
    "outerHTML swap:1s",
    "none",
    "afterbegin scroll:top",
    "nope",
    "innerHTML js:x",
    "innerHTML swap:",
]
TRIGGERS = [
    "click",
    "load",
    "every 2s",
    "input changed delay:500ms",
    "click[ctrlKey]",
    "js:x",
    "click from:(a b)",
    ", ",
    "x" * 50,
]
SELECTORS = ["this", "#a", "closest .b", "find input", "next", "[x]", "js:x", "a\nb", "{y}", ""]


def values_for(kind: Any) -> st.SearchStrategy[Any]:  # noqa: C901, PLR0911, PLR0912
    """Values for an attribute: ones it accepts, and ones it should refuse."""
    from paive.markup import _kinds

    if isinstance(kind, _kinds.Boolean | _kinds.Switch):
        return st.booleans() | st.sampled_from(["true", "false", "yes", 1])

    if isinstance(kind, _kinds.Integer):
        return st.integers(-3, 30) | st.integers() | st.just("2") | st.booleans()

    if isinstance(kind, _kinds.Number):
        return st.floats() | st.integers(-3, 30) | st.just("1")

    if isinstance(kind, _kinds.Choice):
        return st.sampled_from(kind.values) | st.sampled_from(HOSTILE)

    if isinstance(kind, _kinds.Tokens | _kinds.Ids):
        valid = (
            list(kind.values)
            if isinstance(kind, _kinds.Tokens) and kind.values is not None
            else ["a", "b-c", "d"]
        )
        return (
            st.lists(st.sampled_from(valid), max_size=3)
            | st.sampled_from(valid + HOSTILE)
            | st.lists(st.sampled_from(HOSTILE), max_size=2)
        )

    if isinstance(kind, _kinds.HistoryUrlKind):
        return st.booleans() | st.sampled_from(URLS)

    if isinstance(kind, _kinds.Url):
        return st.sampled_from(URLS) | st.just(None)

    if isinstance(kind, _kinds.UrlList):
        return st.lists(st.sampled_from(URLS), max_size=2) | st.sampled_from(URLS)

    if isinstance(kind, _kinds.ImageSet):
        return st.lists(
            st.tuples(st.sampled_from(URLS), st.sampled_from(["1x", "2x", "100w", "big"])),
            max_size=2,
        )

    if isinstance(kind, _kinds.Json):
        return st.dictionaries(
            st.text(max_size=4),
            st.one_of(st.text(max_size=4), st.integers(), st.none()),
            max_size=2,
        ) | st.sampled_from(HOSTILE)

    if isinstance(kind, _kinds.SwapKind | _kinds.OobSwap):
        return st.sampled_from([*SWAPS, "true", "beforeend:#x", *HOSTILE])

    if isinstance(kind, _kinds.TriggerKind):
        return st.sampled_from(TRIGGERS) | st.lists(st.sampled_from(TRIGGERS), max_size=2)

    if isinstance(kind, _kinds.Selector | _kinds.Confirm):
        return st.sampled_from(SELECTORS + HOSTILE)

    return st.text(max_size=12) | st.sampled_from(HOSTILE) | st.integers() | st.just(Odd())


@st.composite
def calls(draw: st.DrawFn) -> tuple[str, Sequence[Any], Mapping[str, Any]]:
    tag = draw(st.sampled_from(TAGS))
    spec = SPECS[tag]
    names = list(spec.attributes)
    keywords = {html: python for python, html in spec.names.items()}
    chosen = draw(st.lists(st.sampled_from(names), max_size=5, unique=True))
    attributes: MutableMapping[str, Any] = {
        keywords[name]: draw(values_for(spec.attributes[name])) for name in chosen
    }
    for name in spec.required:  # most calls are complete
        if draw(st.integers(0, 9)) > 0:
            attributes[keywords[name]] = draw(values_for(spec.attributes[name]))

    for extra in draw(
        st.lists(
            st.sampled_from(
                ["data", "hx_status", "clazz", "onclick", "style", "hx_on", "class", "x y"]
            ),
            max_size=2,
            unique=True,
        )
    ):
        attributes[extra] = draw(VALUES)

    children = draw(st.lists(CHILDREN, max_size=3))
    return tag, children, attributes


class Collector(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tags: Sequence[tuple[str, Mapping[str, str | None]]] = []

    def handle_starttag(self, tag: str, attrs: Sequence[tuple[str, str | None]]) -> None:
        self.tags.append((tag, dict(attrs)))


def _tree_tags(node: Node) -> Sequence[str]:
    """Tags of a node in document order, read from the nodes themselves."""
    tags: MutableSequence[str] = []
    stack: MutableSequence[Any] = [node]
    while stack:
        current = stack.pop()
        if isinstance(current, Element):
            tag, _, children = current.parts()
            tags.append(tag)
            stack.extend(reversed(children))

        elif hasattr(current, "children"):
            stack.extend(reversed(current.children))

    return tags


@settings(max_examples=1500, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(calls())
def test_any_call_is_refused_cleanly_or_is_safe(
    call: tuple[str, Sequence[Any], Mapping[str, Any]],
) -> None:
    tag, children, attributes = call
    function = getattr(htmx, {"del": "del_", "hx-partial": "partial"}.get(tag, tag))
    try:
        node = (
            function(**attributes)
            if tag in VOID or SPECS[tag].content == "empty"
            else function(*children, **attributes)
        )
        markup = render(node)

    except MarkupError, TypeError:
        return

    collector = Collector()
    collector.feed(markup)
    collector.close()
    # the tags which came out are the ones built, no text became one
    assert [name for name, _ in collector.tags] == _tree_tags(node)
    for name, attrs in collector.tags:
        spec = SPECS[name]
        for attribute, value in attrs.items():
            # nothing which runs code, and nothing outside of the spec
            assert not attribute.startswith("on"), (name, attribute)
            assert attribute not in {"style", "srcdoc"}, (name, attribute)
            assert (
                attribute in spec.attributes
                or attribute.startswith("data-")
                or attribute.startswith("hx-status:")
            ), (name, attribute)
            kind = spec.attributes.get(attribute)
            if kind is None:
                continue

            if isinstance(kind, Flag) and kind.values is None:
                # a flag which takes text, such as ``download`` with a file name
                assert value is None or isinstance(value, str), (name, attribute, value)
                continue

            if isinstance(kind, Boolean | Flag):
                assert value in {None, "", *(getattr(kind, "values", None) or ())}, (
                    name,
                    attribute,
                    value,
                )
                continue

            # what was written reads back as something the kind accepts
            written = value or ""
            kind.check(written, what=attribute) if not (
                written == "" and attribute in {"sandbox"}
            ) else None
            if isinstance(kind, Url | UrlList | ImageSet | HistoryUrlKind):
                assert not written.lower().lstrip().startswith(("javascript:", "vbscript:")), (
                    written
                )
        if name == "script":
            assert "src" in attrs, "script without a source"


@settings(max_examples=300, deadline=None)
@given(
    st.sampled_from(TAGS),
    st.dictionaries(
        st.sampled_from(["href", "id", "class", "title", "hx-get", "onclick", "style", "data-x"]),
        st.sampled_from(HOSTILE) | st.text(max_size=10),
        max_size=3,
    ),
    st.lists(st.one_of(st.text(max_size=6), st.integers(), st.booleans(), st.floats()), max_size=3),
)
def test_directly_built_elements_only_fail_with_validation_errors(
    tag: str, attributes: Mapping[str, str], children: Sequence[Any]
) -> None:
    from paive.markup import _elements

    element = getattr(_elements, "".join(part.capitalize() for part in tag.split("-")))
    try:
        node = element(attributes=attributes, children=tuple(children))
        render(node)

    except ValidationError, MarkupError:
        return


# --- the output read back by a parser which follows the standard -------------------------------

SAFE_TAGS = ["div", "span", "section", "article", "b", "i", "em", "strong", "code", "small", "mark"]
TEXT = st.text(
    alphabet=st.characters(
        blacklist_categories=("Cs",),
        blacklist_characters="".join(
            chr(code) for code in (*range(0, 9), 11, 12, *range(13, 32), 127)
        ),
    ),
    max_size=15,
)
ATTRIBUTE_TEXT = st.text(
    alphabet=st.characters(
        blacklist_categories=("Cs",),
        blacklist_characters="".join(
            chr(code) for code in (*range(0, 9), 11, 12, *range(13, 32), 127)
        ),
    ),
    max_size=15,
)


@st.composite
def trees(draw: st.DrawFn, depth: int = 0) -> Any:
    """Expected structure and the node built for it: (tag, attributes, children)."""
    tag = draw(st.sampled_from(SAFE_TAGS))
    attributes: MutableMapping[str, str] = {}
    if draw(st.booleans()):
        attributes["title"] = draw(ATTRIBUTE_TEXT)

    if draw(st.booleans()):
        attributes["data-k"] = draw(ATTRIBUTE_TEXT)

    children: MutableSequence[Any] = []
    for _ in range(draw(st.integers(0, 3 if depth < 3 else 0))):
        children.append(draw(st.one_of(TEXT, trees(depth + 1))))

    return (tag, attributes, children)


def _build(tree: Any) -> Node:
    if isinstance(tree, str):
        return tree

    tag, attributes, children = tree
    data = {"k": attributes["data-k"]} if "data-k" in attributes else None
    return getattr(htmx, tag)(
        *(_build(child) for child in children), title=attributes.get("title"), data=data
    )


def _merged(children: Sequence[Any]) -> Sequence[Any]:
    """Adjacent text is one text for a parser, and empty text is nothing."""
    merged: MutableSequence[Any] = []
    for child in children:
        if isinstance(child, str):
            if not child:
                continue

            if merged and isinstance(merged[-1], str):
                merged[-1] += child
                continue

        merged.append(child)

    return merged


def _expected(tree: Any) -> Any:
    tag, attributes, children = tree
    return (
        tag,
        attributes,
        [child if isinstance(child, str) else _expected(child) for child in _merged(children)],
    )


def _read(element: Any) -> Any:
    namespace = "{http://www.w3.org/1999/xhtml}"
    children: MutableSequence[Any] = []
    if element.text:
        children.append(element.text)

    for child in element:
        children.append(_read(child))
        if child.tail:
            children.append(child.tail)

    return (element.tag.removeprefix(namespace), dict(element.attrib), children)


@settings(max_examples=400, deadline=None)
@given(trees())
def test_a_standard_parser_reads_back_what_was_built(tree: Any) -> None:
    fragment = html5lib.parseFragment(render(_build(tree)), container="div", treebuilder="etree")
    assert len(fragment) == 1
    assert _read(fragment[0]) == _expected_normalized(tree)


def _expected_normalized(tree: Any) -> Any:
    tag, attributes, children = _expected(tree)
    return (tag, attributes, _text_merge(children))


def _text_merge(children: Sequence[Any]) -> Sequence[Any]:
    out: MutableSequence[Any] = []
    for child in children:
        if isinstance(child, tuple):
            tag, attributes, nested = child
            out.append((tag, attributes, _text_merge(nested)))

        else:
            out.append(child)

    return out


# --- the policy of what is written: scrubbed content, refused names ------------------------------

# everything which may come from data: any character, controls and lone surrogates included
ARBITRARY = st.text(
    alphabet=st.one_of(
        st.characters(exclude_categories=()),
        st.sampled_from(
            [
                *map(
                    chr,
                    (
                        0,
                        1,
                        8,
                        11,
                        12,
                        14,
                        31,
                        127,
                        9,
                        10,
                        13,
                        0xD800,
                        0xDBFF,
                        0xDC00,
                        0xDFFF,
                        0x202E,
                    ),
                ),
                *"<>\"'&`=/ ",
            ]
        ),
    ),
    max_size=40,
)
# controls other than tab and line breaks, and lone surrogates - what cannot be written
FORBIDDEN = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\ud800-\udfff]")
BROKEN = ARBITRARY.filter(lambda text: FORBIDDEN.search(text) is not None)
CLEAN = ARBITRARY.filter(lambda text: FORBIDDEN.search(text) is None)
SETTINGS = settings(max_examples=500, deadline=None)


def _scrubbed(text: str) -> str:
    """What reading the policy says becomes of content: forbidden characters turn to U+FFFD."""
    return FORBIDDEN.sub("�", text)


def _inside(markup: str, tag: str) -> str:
    assert markup.startswith(f"<{tag}>")
    assert markup.endswith(f"</{tag}>")
    return markup[len(tag) + 2 : -(len(tag) + 3)]


def _written(markup: str) -> None:
    """Whatever comes out is text a browser and a UTF-8 response can carry."""
    assert FORBIDDEN.search(markup) is None
    markup.encode("utf-8")


def _attributes(markup: str) -> Mapping[str, str | None]:
    collector = Collector()
    collector.feed(markup)
    collector.close()
    assert len(collector.tags) == 1
    return collector.tags[0][1]


@SETTINGS
@given(ARBITRARY)
def test_text_is_scrubbed_encodable_and_escaped(text: str) -> None:
    markup = render(htmx.p(text))
    _written(markup)
    inner = _inside(markup, "p")
    # nothing of the text can open a tag or end one
    assert "<" not in inner
    assert ">" not in inner
    # what a reader gets back is the text with only the forbidden characters replaced
    assert unescape(inner) == _scrubbed(text)


@SETTINGS
@given(ARBITRARY)
def test_value_content_and_data_attributes_are_scrubbed_and_cannot_break_out(text: str) -> None:
    # `value` is a Value kind, `title` and `aria-label` are Content, `data-*` is free
    markup = render(
        htmx.input(type="text", value=text, title=text, aria_label=text, data={"k": text})
    )
    _written(markup)
    attributes = _attributes(markup)
    # no value ended its attribute early: these are all the attributes written
    assert set(attributes) == {"type", "value", "title", "aria-label", "data-k"}
    for name in ("value", "title", "aria-label", "data-k"):
        assert attributes[name] == _scrubbed(text), name

    assert attributes["type"] == "text"


@SETTINGS
@given(st.sampled_from(["min", "max", "step"]), ARBITRARY)
def test_the_limits_of_an_input_are_values_too(name: str, text: str) -> None:
    markup = render(htmx.input(type="text", **{name: text}))
    _written(markup)
    assert _attributes(markup)[name] == _scrubbed(text)


@SETTINGS
@given(CLEAN)
def test_rendering_clean_text_changes_nothing_and_scrubbing_is_idempotent(text: str) -> None:
    assert unescape(_inside(render(htmx.p(text)), "p")) == text
    assert (
        _attributes(render(htmx.input(type="text", value=text, data={"k": text})))["value"] == text
    )
    # what was scrubbed once is written as it is the second time
    again = _scrubbed(text)
    assert render(htmx.p(again)) == render(htmx.p(text))


@SETTINGS
@given(ARBITRARY)
def test_scrubbing_is_idempotent_for_any_text(text: str) -> None:
    once = render(htmx.p(text, title=text))
    assert render(htmx.p(_scrubbed(text), title=_scrubbed(text))) == once
    # a text which was scrubbed holds nothing more to scrub
    assert FORBIDDEN.search(_scrubbed(text)) is None


# names, tokens, addresses and the attributes of machines: one attribute of each kind
MACHINE: Mapping[str, Any] = {
    "identifier": lambda text: htmx.div(id=text),
    "tokens": lambda text: htmx.div(class_=text),
    "url": lambda text: htmx.a("x", href=text),
    "htmx url": lambda text: htmx.div(hx_get=text),
    "text kind": lambda text: htmx.div(lang=text),
    "data name": lambda text: htmx.div(data={text: "x"}),
    "swap": lambda text: htmx.div(hx_swap=text),
    "selector": lambda text: htmx.div(hx_target=text),
}


@SETTINGS
@given(st.sampled_from(sorted(MACHINE)), BROKEN)
def test_machine_attributes_refuse_what_cannot_be_written(kind: str, text: str) -> None:
    if kind == "tokens":
        # whitespace separates tokens, even the control characters which are whitespace: they are
        # not written, what is refused is a control character which is part of a token
        assume(any(FORBIDDEN.fullmatch(char) and not char.isspace() for char in text))
    with pytest.raises(MarkupError):
        render(MACHINE[kind](text))


@SETTINGS
@given(st.sampled_from(sorted(MACHINE)), ARBITRARY)
def test_machine_attributes_only_refuse_with_a_markup_error(kind: str, text: str) -> None:
    try:
        markup = render(MACHINE[kind](text))

    except MarkupError:
        return

    # when it is accepted it is written whole, and nothing broke out of the element
    _written(markup)
    assert len(_attributes(markup)) <= 1


@SETTINGS
@given(ARBITRARY, ARBITRARY)
def test_any_text_in_any_place_only_ever_fails_with_a_markup_error(first: str, second: str) -> None:
    try:
        markup = render(
            htmx.div(
                first,
                htmx.span(second, title=first, data={"a b": second}),
                htmx.comment(first),
                id=second,
                title=second,
            )
        )

    except MarkupError:
        return

    _written(markup)
    markup.encode("utf-8")
