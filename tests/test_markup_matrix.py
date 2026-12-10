"""Every attribute of every element, held to what its kind accepts and refuses.

Nothing here is random: a rule which is relaxed or dropped fails these for certain.
"""

import keyword
from collections.abc import Mapping, MutableMapping, MutableSequence, Sequence
from typing import Any

import pytest

from paive.markup import MarkupError, htmx, render
from paive.markup import _kinds as kinds
from paive.markup._spec import SPECS

DANGEROUS_URLS = [
    "javascript:alert(1)",
    "JaVaScRiPt:alert(1)",
    "java\tscript:alert(1)",
    " javascript:alert(1)",
    "vbscript:x",
    "data:text/html,<script>alert(1)</script>",
    "//evil.test/x",
    "\\\\evil.test",
    "/a b",
    "/\u202ex",
    "file:///etc/passwd",
]
SAFE_URLS = ["/a", "a/b", "nav", "?q=1", "#f", "https://x.test/a?b#c", "http://x.test"]
DANGEROUS_SELECTORS = ["js:alert(1)", "javascript:x", "a\nb", "{y}", "x;y", "<b>", ""]
DANGEROUS_TRIGGERS = ["click[ctrlKey]", "js:evil()", "{}", "", ", ", "click wat", "1click"]
DANGEROUS_SWAPS = ["nope", "innerHTML js:x", "innerHTML swap:soon", "innerHTML foo:bar", ""]
REQUIRED_VALUES: Mapping[str, Any] = {
    "alt": "",
    "sandbox": (),
    "src": "/a.js",
    "rel": "icon",
    "lang": "en",
}


def _keyword(attribute: str, tag: str) -> str:
    name = attribute.replace("-", "_").replace(":", "_")
    return f"{name}_" if keyword.iskeyword(name) or (name == "data" and tag == "object") else name


def _function(tag: str) -> Any:
    name = {"del": "del_", "hx-partial": "partial"}.get(tag, tag)
    return getattr(htmx, name)


def _build(tag: str, attribute: str, value: Any) -> str:
    spec = SPECS[tag]
    attributes: MutableMapping[str, Any] = {
        _keyword(name, tag): REQUIRED_VALUES[name] for name in spec.required
    }
    attributes[_keyword(attribute, tag)] = value
    if tag == "div" and attribute in {"aria-label", "aria-labelledby"}:
        attributes["role"] = "group"  # ARIA names no element without a role

    function = _function(tag)
    childless = spec.content in ("void", "empty")
    node = function(**attributes) if childless else function("x", **attributes)
    return render(node)


# attributes which every element takes - global, ARIA and htmx ones - are the ones of a div, which
# has none of its own. They are held to their kind once, and each element is checked to take them
SHARED = dict(SPECS["div"].kinds())


def _cases() -> Sequence[tuple[str, str, Any]]:
    cases = [("div", attribute, kind) for attribute, kind in SHARED.items()]
    for tag, spec in SPECS.items():
        for attribute, kind in spec.kinds().items():
            if attribute not in SHARED:
                cases.append((tag, attribute, kind))

    # inherited variants of htmx attributes hold what the attribute itself holds
    return [case for case in cases if not case[1].endswith(":inherited")]


CASES = _cases()


def _ids(case: tuple[str, str, Any]) -> str:
    return f"{case[0]}.{case[1]}"


def _requires_others(tag: str, attribute: str) -> bool:
    # a rule which relates attributes can refuse a value alone, which is not what is tested here
    return tag == "iframe" and attribute == "sandbox"


@pytest.mark.parametrize("case", CASES, ids=_ids)
def test_every_attribute_refuses_what_is_dangerous_for_its_kind(  # noqa: C901, PLR0912, PLR0915
    case: tuple[str, str, Any],
) -> None:
    tag, attribute, kind = case
    if isinstance(kind, kinds.Url):
        hostile: MutableSequence[Any] = DANGEROUS_URLS
    elif isinstance(kind, kinds.UrlList):
        hostile = [[url] for url in DANGEROUS_URLS]
    elif isinstance(kind, kinds.ImageSet):
        hostile = [[(url, "1x")] for url in DANGEROUS_URLS] + [[("/a,", "1x")], [("/a", "big")]]
    elif isinstance(kind, kinds.HistoryUrlKind):
        hostile = DANGEROUS_URLS
    elif isinstance(kind, kinds.Selector):
        hostile = DANGEROUS_SELECTORS
    elif isinstance(kind, kinds.SelectOob):
        hostile = [*DANGEROUS_SELECTORS, "#a:hover", "#a:nope", "#a:", "#a,", "li:nth-child(2)"]
    elif isinstance(kind, kinds.SyncKind):
        hostile = [
            *DANGEROUS_SELECTORS,
            "this",
            "#a",
            "this:nope",
            "drop:this",
            "this:queue firstly",
            "this:",
            ":drop",
        ]
    elif isinstance(kind, kinds.Confirm):
        hostile = ["js:alert(1)"]
    elif isinstance(kind, kinds.TriggerKind):
        hostile = DANGEROUS_TRIGGERS
    elif isinstance(kind, kinds.SwapKind):
        hostile = DANGEROUS_SWAPS
    elif isinstance(kind, kinds.OobSwap):
        hostile = ["nope", "none:{x}", "true:", "beforeend:", "outerHTML target:", ""]
    elif isinstance(kind, kinds.HxConfig):
        hostile = [
            {"action": "javascript:alert(1)"},
            {"method": "POST"},
            {"body": "x"},
            {"headers": {"a": "b"}},
            {"mode": "no-cors"},
            {"credentials": "x"},
            {"timeout": -1},
            {"timeout": True},
            {"keepalive": "yes"},
            "x",
        ]
    elif isinstance(kind, kinds.HxHeaders):
        hostile = [
            {"X A": "1"},
            {"X-A": "a\r\nb"},
            {"X-A": 1},
            {"": "1"},
            "x",
        ]
    elif isinstance(kind, kinds.Json):
        hostile = [
            "js:evil()",
            "x",
            [],
            1,
            {"a": float("nan")},
        ]
    elif isinstance(kind, kinds.Switch):
        hostile = ["yes", "TRUE", 1, "undefined"]
    elif isinstance(kind, kinds.Flag):
        hostile = [1.5, object(), "a\x00b", *(["definitely-not-a-value"] if kind.values else [])]
    elif isinstance(kind, kinds.Value):
        hostile = [True, float("nan"), float("inf"), 10**5000, object()]  # text is scrubbed
    elif isinstance(kind, kinds.Content):
        hostile = [1.5, object()]  # text is scrubbed
    elif isinstance(kind, kinds.Boolean):
        hostile = ["yes", "", 1, "true"]
    elif isinstance(kind, kinds.Choice):
        hostile = ["definitely-not-a-value", "", *[value + "x" for value in kind.values[:1]]]
    elif isinstance(kind, kinds.Integer):
        hostile = ["1", 1.5, True, 10**30, "x"]
        if kind.minimum is not None:
            hostile.append(kind.minimum - 1)

        if kind.maximum is not None:
            hostile.append(kind.maximum + 1)
    elif isinstance(kind, kinds.Number):
        hostile = ["1", float("nan"), float("inf"), True]
    elif isinstance(kind, kinds.Tokens):
        hostile = ['a"b', "a<b", "a\u202eb", "a=b", ["a b\u2028c"]]
        if kind.values is not None:
            hostile.append("definitely-not-a-value")
    elif isinstance(kind, kinds.KeptTokens):
        hostile = ['a"b', "a<b", "a\u202eb", "definitely-not-a-value", ["a b\u2028c"]]
    elif isinstance(kind, kinds.Ids):
        hostile = ['a"b', "a<b", "a\u202eb", "a=b", ["a b\u2028c"]]
    elif isinstance(kind, kinds.Identifier):
        hostile = ["a b", 'a"b', "a\u202eb", "a<b", ""]
    elif isinstance(kind, kinds.EventKind):
        # an event name is a line of the event stream - a line break would start another field
        hostile = ["a b", "a\nb", "a\rb", "a\x00b", "", 1.5]
    else:
        hostile = ["a\x00b", 1.5, object()]

    for value in hostile:
        if _requires_others(tag, attribute) and value == ():
            continue

        with pytest.raises(MarkupError):
            _build(tag, attribute, value)


@pytest.mark.parametrize("case", CASES, ids=_ids)
def test_every_attribute_accepts_what_is_valid_for_its_kind(  # noqa: C901, PLR0912, PLR0915
    case: tuple[str, str, Any],
) -> None:
    tag, attribute, kind = case
    if isinstance(kind, kinds.Flag):
        valid: MutableSequence[Any] = [True, *(kind.values or ["any text"])]
    elif isinstance(kind, kinds.Value):
        valid = ["text", 5, 1.5, "2024-01-01", -3]
    elif isinstance(kind, kinds.Boolean):
        valid = [True]
    elif isinstance(kind, kinds.Switch):
        valid = [True, False, "true", "false"]
    elif isinstance(kind, kinds.Choice):
        valid = list(kind.values)
        if kind.accepts_false():
            valid += [True, False]
    elif isinstance(kind, kinds.Integer):
        valid = [kind.minimum if kind.minimum is not None else 0]
        if kind.maximum is not None:
            valid.append(kind.maximum)
    elif isinstance(kind, kinds.Number):
        valid = [0, 1.5]
    elif isinstance(kind, kinds.Tokens):
        valid = [list(kind.values[:2])] if kind.values else [["a", "b-c"], "d e"]
    elif isinstance(kind, kinds.KeptTokens):
        valid = [[kind.values[1]], []]
    elif isinstance(kind, kinds.Ids):
        valid = [["a", "b-c"], "d e"]
    elif isinstance(kind, kinds.UrlList):
        valid = [SAFE_URLS[:2]]
    elif isinstance(kind, kinds.ImageSet):
        valid = [[("/a.png", "1x"), ("https://x.test/b.png", ".5x"), "/c.png"]]
    elif isinstance(kind, kinds.HistoryUrlKind):
        valid = [True, False, "/a"]
    elif isinstance(kind, kinds.Url):
        valid = SAFE_URLS
        if kind.policy == "image":
            # the policy of the pages allows images from https only
            valid = [url for url in SAFE_URLS if not url.startswith("http:")]
        if kind.policy == "local":
            valid = ["/a", "a/b", "nav", "?q=1", "#f"]
        if kind.policy == "link":
            valid = [*SAFE_URLS, "mailto:a@b.test", "tel:+4812"]
        if kind.policy == "icon":
            valid = [*SAFE_URLS, "data:,"]
        if kind.policy == "image":
            valid = [*valid, "data:image/png;base64,iVBORw0KGgo="]
    elif isinstance(kind, kinds.HxConfig):
        valid = [{"timeout": 100, "credentials": "include", "keepalive": True}]
    elif isinstance(kind, kinds.HxHeaders):
        valid = [{"X-A": "1", "Accept": "text/html"}]
    elif isinstance(kind, kinds.Json):
        valid = [{"a": [1, "b", None, True]}]
    elif isinstance(kind, kinds.SwapKind):
        valid = ["innerHTML", "outerHTML swap:1s settle:2ms scroll:top"]
    elif isinstance(kind, kinds.OobSwap):
        valid = ["true", "beforeend", "beforeend:#list"]
    elif isinstance(kind, kinds.TriggerKind):
        valid = ["click", "pv:ready from:body", "every 2s", "input changed delay:500ms"]
    elif isinstance(kind, kinds.Selector):
        valid = ["this", "#a", "closest .b", "find input"]
    elif isinstance(kind, kinds.SelectOob):
        valid = ["#a", "#a:outerHTML", "#a, .b:beforeend", "[name=x]"]
    elif isinstance(kind, kinds.SyncKind):
        valid = ["drop", "queue all", "this:drop", "closest form:queue last", "a:hover:abort"]
    elif isinstance(kind, kinds.Identifier):
        valid = ["a", "a-b_c", "ñ"]
    elif isinstance(kind, kinds.EventKind):
        valid = ["done", "pv:ready", "hx:release"]
    else:
        valid = ["text", "a b", "中文", "a\nb"]

    for value in valid:
        written = _build(tag, attribute, value)
        assert written.startswith(f"<{tag}"), (tag, attribute, value)


def test_the_matrix_covers_every_kind() -> None:
    covered = {type(kind) for _, _, kind in CASES}
    for name in kinds.__all__:
        candidate = getattr(kinds, name)
        if candidate is kinds.Kind:
            continue

        assert candidate in covered, f"no attribute holds a {name}"


def test_target_blank_gets_noopener_on_every_element_which_has_a_target_and_a_rel() -> None:
    for tag in ("a", "area"):
        written = (
            _build(tag, "target", "_blank")
            if tag != "area"
            else render(htmx.area(alt="x", target="_blank"))
        )
        assert 'rel="noopener"' in written, tag


def test_every_element_takes_the_shared_attributes_of_the_same_kind() -> None:
    for tag, spec in SPECS.items():
        for attribute, kind in SHARED.items():
            assert spec.kinds()[attribute] == kind, (tag, attribute)


def test_inherited_variants_hold_what_the_attribute_holds() -> None:
    for attribute, kind in SHARED.items():
        if attribute.endswith(":inherited"):
            assert SHARED[attribute.removesuffix(":inherited")] == kind, attribute

    assert render(htmx.div(hx_target_inherited="#a", hx_boost_inherited=True)) == (
        '<div hx-target:inherited="#a" hx-boost:inherited="true"></div>'
    )
