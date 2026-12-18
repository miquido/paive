import random
import re
from collections.abc import MutableSequence, Sequence
from time import perf_counter
from xml.etree.ElementTree import Element

import html5lib
import pytest

from paive.components import PROSE, STYLES, ui
from paive.components._fields import CHECKBOX
from paive.components._markdown import _TASK_CHECKBOX, markdown
from paive.markup import MarkupError, render

REL = 'rel="nofollow noopener noreferrer"'
# a table scrolls, so its wrapper is a named region which takes the focus
WRAP = '<div data-scroll-cue="" role="region" aria-label="Table" tabindex="0">'


def _html(text: str, *, heading_offset: int = 1, images: bool = False, breaks: bool = False) -> str:
    # the markup inside the container, without the generated class names
    written = re.sub(
        r' class="pv-[0-9a-f]+(?: pv-[0-9a-f]+)*"',
        "",
        render(markdown(text, heading_offset=heading_offset, images=images, breaks=breaks)),
    )
    assert written.startswith("<div>")
    assert written.endswith("</div>")
    return written[5:-6]


def _tree(text: str, *, images: bool = False) -> Element:
    written = render(markdown(text, images=images))
    return html5lib.parseFragment(written, container="div", treebuilder="etree")


def _elements(root: Element) -> Sequence[Element]:
    return tuple(root.iter())


def _tag(element: Element) -> str:
    return element.tag.rpartition("}")[2] if isinstance(element.tag, str) else ""


GOLDEN = {
    "paragraphs": ("one\n\ntwo", "<p>one</p><p>two</p>"),
    "soft break": ("a\nb", "<p>a\nb</p>"),
    "hard break spaces": ("a  \nb", "<p>a<br>b</p>"),
    "hard break backslash": ("a\\\nb", "<p>a<br>b</p>"),
    "emphasis": ("*a* _b_", "<p><em>a</em> <em>b</em></p>"),
    "strong": ("**a** __b__", "<p><strong>a</strong> <strong>b</strong></p>"),
    "nested emphasis": (
        "***a*** *a **b** c*",
        "<p><em><strong>a</strong></em> <em>a <strong>b</strong> c</em></p>",
    ),
    "intraword underscore": ("snake_case_name", "<p>snake_case_name</p>"),
    "strikethrough": ("~~a~~ ~b~", "<p><del>a</del> ~b~</p>"),
    "code span": ("`a  <b>` `` a`b ``", "<p><code>a  &lt;b&gt;</code> <code>a`b</code></p>"),
    "unclosed code span": ("``a`", "<p>``a`</p>"),
    "fence": ("```\nx <y>\n```", "<pre><code>x &lt;y&gt;</code></pre>"),
    "fence language": (
        "~~~python title=1\nx\n  y\n~~~",
        '<pre><code data-language="python">x\n  y</code></pre>',
    ),
    "unclosed fence": ("```\nx\n\ny", "<pre><code>x\n\ny</code></pre>"),
    "fence in quote": ("> ```\n> x\n> ```", "<blockquote><pre><code>x</code></pre></blockquote>"),
    "headings": ("# a\n## b ##\n###### c", "<h2>a</h2><h3>b</h3><h6>c</h6>"),
    "no heading without space": ("#a", "<p>#a</p>"),
    "quote": (
        "> a\n> > b\n>\n> c",
        "<blockquote><p>a</p><blockquote><p>b</p></blockquote><p>c</p></blockquote>",
    ),
    "thematic": ("a\n\n---\n\n***\n\n_ _ _", "<p>a</p><hr><hr><hr>"),
    "setext is not read": ("Title\n---", "<p>Title</p><hr>"),
    "tight list": ("- a\n- b", "<ul><li>a</li><li>b</li></ul>"),
    "loose list": ("- a\n\n- b", "<ul><li><p>a</p></li><li><p>b</p></li></ul>"),
    "loose item": ("- a\n\n  b\n- c", "<ul><li><p>a</p><p>b</p></li><li><p>c</p></li></ul>"),
    "ordered": ("1. a\n2. b", "<ol><li>a</li><li>b</li></ol>"),
    "ordered start": ("3. a\n4. b", '<ol start="3"><li>a</li><li>b</li></ol>'),
    "nested lists": (
        "1. a\n   - b\n     - c\n2. d",
        "<ol><li>a<ul><li>b<ul><li>c</li></ul></li></ul></li><li>d</li></ol>",
    ),
    "another bullet is another list": ("- a\n* b", "<ul><li>a</li></ul><ul><li>b</li></ul>"),
    "code in an item": (
        "- a\n\n  ```\n  x\n  ```",
        "<ul><li><p>a</p><pre><code>x</code></pre></li></ul>",
    ),
    "list ends the paragraph": ("a\n- b", "<p>a</p><ul><li>b</li></ul>"),
    "only one starts a list in a paragraph": ("a\n2. b", "<p>a\n2. b</p>"),
    "task items": (
        "- [ ] todo\n- [x] done *now*",
        '<ul><li data-task="true"><label><input type="checkbox" disabled>todo</label></li>'
        '<li data-task="true"><label><input type="checkbox" checked disabled>'
        "done <em>now</em></label></li></ul>",
    ),
    "task without text is text": ("- [x]", "<ul><li>[x]</li></ul>"),
    "indented text is no code": ("    a\n    b", "<p>a\nb</p>"),
    "escapes": ("\\*a\\* \\\\ \\q", "<p>*a* \\ \\q</p>"),
    "entities stay literal": ("&amp; &lt;", "<p>&amp;amp; &amp;lt;</p>"),
    "raw html is text": (
        "<b>x</b> <script>y</script>",
        "<p>&lt;b&gt;x&lt;/b&gt; &lt;script&gt;y&lt;/script&gt;</p>",
    ),
    "html block is text": ("<div>\nx\n</div>", "<p>&lt;div&gt;\nx\n&lt;/div&gt;</p>"),
    "link": (
        '[a *b*](https://x.test/p?q=1 "T")',
        f'<p><a href="https://x.test/p?q=1" title="T" {REL}>a <em>b</em></a></p>',
    ),
    "relative and fragment links": (
        "[a](/p) [b](#f) [c](mailto:a@b.test)",
        f'<p><a href="/p" {REL}>a</a> <a href="#f" {REL}>b</a> '
        f'<a href="mailto:a@b.test" {REL}>c</a></p>',
    ),
    "link with parentheses": (
        "[a](https://x.test/a_(b))",
        f'<p><a href="https://x.test/a_(b)" {REL}>a</a></p>',
    ),
    "autolinks": (
        "<https://x.test/a> <me@x.test>",
        f'<p><a href="https://x.test/a" {REL}>https://x.test/a</a> '
        f'<a href="mailto:me@x.test" {REL}>me@x.test</a></p>',
    ),
    "no link in a link": (
        "[a [b](https://x.test) c](https://y.test)",
        f'<p>[a <a href="https://x.test" {REL}>b</a> c](https://y.test)</p>',
    ),
    "references are text": (
        "[a][b]\n\n[b]: https://x.test",
        "<p>[a][b]</p><p>[b]: https://x.test</p>",
    ),
    "table": (
        "| a | b | c |\n|:--|:-:|--:|\n| 1 | 2 | 3 |",
        WRAP + '<table><thead><tr><th scope="col">a</th>'
        '<th data-align="center" scope="col">b</th>'
        '<th data-align="right" scope="col">c</th></tr></thead><tbody><tr><td>1</td>'
        '<td data-align="center">2</td><td data-align="right">3</td></tr></tbody></table></div>',
    ),
    "table rows are cut and not padded": (
        "a|b\n-|-\n1\n1|2|3",
        WRAP + '<table><thead><tr><th scope="col">a</th><th scope="col">b</th>'
        "</tr></thead>"
        "<tbody><tr><td>1</td></tr><tr><td>1</td><td>2</td></tr></tbody></table></div>",
    ),
    "table without rows": (
        "| a |\n| - |",
        WRAP + '<table><thead><tr><th scope="col">a</th></tr></thead></table></div>',
    ),
    "escaped pipe": (
        "| a |\n|---|\n| x \\| y |",
        WRAP + '<table><thead><tr><th scope="col">a</th></tr></thead>'
        "<tbody><tr><td>x | y</td></tr></tbody></table></div>",
    ),
    "table ends at a blank line": (
        "| a |\n|---|\n| 1 |\n\nafter",
        WRAP + '<table><thead><tr><th scope="col">a</th></tr></thead>'
        "<tbody><tr><td>1</td></tr></tbody></table></div><p>after</p>",
    ),
    "table interrupts a paragraph": (
        "text\n| a |\n|---|",
        "<p>text</p>" + WRAP + '<table><thead><tr><th scope="col">a</th></tr>'
        "</thead></table></div>",
    ),
    "a pipe line is text without a delimiter row": ("a | b\nc | d", "<p>a | b\nc | d</p>"),
    "tabs and line ends": ("- a\r\n\t- b\r\n", "<ul><li>a<ul><li>b</li></ul></li></ul>"),
    "controls are replaced": ("a\x00b\x07", "<p>a\ufffdb\ufffd</p>"),
    "empty": ("", ""),
}


@pytest.mark.parametrize("name", sorted(GOLDEN))
def test_markdown_renders_the_subset(name: str) -> None:
    text, expected = GOLDEN[name]
    assert _html(text) == expected


def test_heading_levels_follow_the_offset_and_stop_at_the_sixth() -> None:
    assert _html("# a\n### b", heading_offset=0) == "<h1>a</h1><h3>b</h3>"
    assert _html("# a\n##### b\n###### c") == "<h2>a</h2><h6>b</h6><h6>c</h6>"
    assert _html("# a", heading_offset=5) == "<h6>a</h6>"
    for offset in (-1, 6):
        with pytest.raises(MarkupError):
            markdown("# a", heading_offset=offset)


def test_a_refused_url_leaves_the_text_of_the_link() -> None:
    for url in (
        "javascript:alert(1)",
        "JaVa\tScRiPt:alert(1)",
        "data:text/html,<script>1</script>",
        "vbscript:x",
        "//evil.test/x",
        "https://x.test/a\\b",
        "https://x.test/\u202e",
        "<https://x.test/a b>",
        "",
    ):
        written = _html(f"[*text*]({url})")
        assert "<a" not in written
        assert "<em>text</em>" in written
    assert _html("<javascript:alert(1)>") == "<p>&lt;javascript:alert(1)&gt;</p>"


def test_images_are_shown_only_when_asked_and_only_from_safe_addresses() -> None:
    text = '![a *b*](https://x.test/i.png "T")'
    assert "<img" not in _html(text)
    assert _html(text) == "<p>a b</p>"
    assert _html(text, images=True) == (
        '<p><img src="https://x.test/i.png" alt="a b" title="T" loading="lazy"></p>'
    )
    assert _html("![](/i.png)", images=True) == '<p><img src="/i.png" alt="" loading="lazy"></p>'
    for url in (
        "http://x.test/i.png",
        "data:image/png;base64,AAAA",
        "i.png",
        "//x.test/i.png",
        "javascript:alert(1)",
        "ftp://x.test/i.png",
    ):
        assert "<img" not in _html(f"![alt]({url})", images=True)
        assert "<p>alt</p>" == _html(f"![alt]({url})", images=True)


def test_an_image_inside_a_link_is_allowed_and_a_link_stays_a_single_one() -> None:
    written = _html("[![a](https://x.test/i.png)](https://x.test/p)", images=True)
    assert written.count("<a ") == 1
    assert written.count("<img ") == 1


def test_the_text_is_refused_when_too_long() -> None:
    assert markdown("a" * 10, max_length=10) is not None
    with pytest.raises(MarkupError):
        markdown("a" * 11, max_length=10)
    with pytest.raises(MarkupError):
        markdown("a" * 200_001)


def test_nesting_is_capped() -> None:
    for text in (
        "> " * 200 + "x",
        "\n".join(" " * (2 * index) + "- x" for index in range(100)),
        "*a " * 100 + "a*" * 100,
        "[" * 100 + "a" + "](/x)" * 100,
        "> - " * 100 + "x",
    ):
        depth = _depth(_tree(text))
        assert depth < 60, text[:20]


def _depth(element: Element) -> int:
    deepest = 0
    pending = [(element, 1)]
    while pending:
        node, level = pending.pop()
        deepest = max(deepest, level)
        pending.extend((child, level + 1) for child in node)
    return deepest


def test_a_nested_text_deeper_than_allowed_is_still_shown() -> None:
    written = _html("*a " * 40 + "b" + " a*" * 40)
    assert "b" in written
    assert written.count("<em>") == written.count("</em>")
    assert written.count("<em>") <= 12


ALLOWED_TAGS = {
    "div", "p", "h1", "h2", "h3", "h4", "h5", "h6", "em", "strong", "del", "code", "pre", "br",
    "hr", "blockquote", "ul", "ol", "li", "a", "img", "label", "input", "table", "thead",
    "tbody", "tr", "th", "td",
}  # fmt: skip
ALLOWED_ATTRIBUTES = {
    "class", "href", "src", "alt", "title", "loading", "rel", "start", "type", "checked",
    "disabled", "scope", "data-align", "data-task", "data-language", "data-scroll-cue",
}  # fmt: skip
# the wrapper of a table is the only element with these, and only with these values
WRAPPER_ATTRIBUTES = {"role": "region", "aria-label": "Table", "tabindex": "0"}
HOSTILE = (
    "[x](javascript:alert(1))",
    "[x](JAVASCRIPT:alert(1))",
    "[x](java\tscript:alert(1))",
    "[x](&#106;avascript:alert(1))",
    "[x](data:text/html;base64,PHNjcmlwdD4=)",
    "[x](vbscript:msgbox)",
    '[x](https://x.test" onclick="alert(1))',
    '[x](https://x.test/"><script>alert(1)</script>)',
    '[x](<https://x.test/" onmouseover="alert(1)>)',
    '[x](/a "t" onclick="alert(1)")',
    '[x](/a "t\\" onclick=\\"alert(1)")',
    '![x](https://x.test/a" onerror="alert(1))',
    "![x](javascript:alert(1))",
    "![x](data:image/svg+xml;base64,PHN2Zz48L3N2Zz4=)",
    '[a"onclick="alert(1)](/ok)',
    '<a href="javascript:alert(1)">x</a>',
    "<img src=x onerror=alert(1)>",
    "<script>alert(1)</script>",
    "<style>*{}</style><iframe src=x></iframe>",
    "<javascript:alert(1)>",
    '<https://x.test/"onclick="alert(1)>',
    "[[[x](javascript:a)](javascript:b)](javascript:c)",
    "[x](https://x.test/\u202e\u2066javascript:alert(1))",
    "[x](\u0001javascript:alert(1))",
    "[x](jav&#x09;ascript:alert(1))",
    "[x](\uff1ajavascript:alert(1))",
    "[x](javascript\u2028:alert(1))",
    "[x](https://x.test)<script>",
    "```\n</pre><script>alert(1)</script>\n```",
    '```"><script>alert(1)</script>\n```',
    "```js onclick=alert(1)\nx\n```",
    "| <script> | b |\n|---|---|\n| <img src=x onerror=1> | y |",
    "- [x] <script>alert(1)</script>",
    "# <script>alert(1)</script>",
    "> <script>alert(1)</script>",
    "`<script>alert(1)</script>`",
    "\\<script>alert(1)\\</script>",
    "*<script>*alert(1)</script>",
)


def _unsafe(root: Element) -> Sequence[str]:
    found: MutableSequence[str] = []
    for element in list(root.iter())[1:]:  # the first is the fragment itself
        tag = _tag(element)
        if tag not in ALLOWED_TAGS:
            found.append(f"tag {tag}")

        wrapper = tag == "div" and "data-scroll-cue" in element.attrib
        for name, value in element.attrib.items():
            if wrapper and WRAPPER_ATTRIBUTES.get(name) == value:
                continue

            if name not in ALLOWED_ATTRIBUTES:
                found.append(f"attribute {name}")

            if name in ("href", "src"):
                scheme = re.match(r"([A-Za-z][A-Za-z0-9+.\-]*):", value)
                if scheme is not None and scheme.group(1).lower() not in {
                    "https",
                    "http",
                    "mailto",
                }:
                    found.append(f"{name} {value}")

                if re.search(r"[\s\x00-\x1f\\]", value):
                    found.append(f"{name} {value!r}")

            if name == "rel" and tag != "a":
                found.append("rel")

    return found


@pytest.mark.parametrize("text", HOSTILE)
def test_nothing_executable_is_emitted(text: str) -> None:
    for images in (False, True):
        assert _unsafe(_tree(text, images=images)) == []
        written = render(markdown(text, images=images))
        assert "<script" not in written
        assert (
            "javascript:" not in written.lower().replace("&lt;javascript:", "")
            or 'href="javascript' not in written.lower()
        )
        for element in _elements(_tree(text, images=images)):
            assert not any(name.startswith("on") for name in element.attrib)


def test_every_link_carries_the_relation_of_user_content_and_no_target() -> None:
    for element in _elements(
        _tree("[a](/b) <https://x.test> <a@b.test> [![i](https://x.test/i)](/c)", images=True)
    ):
        if _tag(element) == "a":
            assert element.attrib["rel"] == "nofollow noopener noreferrer"
            assert "target" not in element.attrib


PATHOLOGICAL = {
    "stars": "*a" * 25_000,
    "stars mixed": "*a**a" * 10_000,
    "star run": "*" * 50_000,
    "underscores and stars": "*_" * 25_000,
    "opening brackets": "[" * 50_000,
    "closing brackets": "]" * 50_000,
    "unfinished links": "[a](" * 12_500,
    "long destination": "[a](" + "x" * 49_000,
    "nested links": "[" * 20_000 + "a" + "](b)" * 7_000,
    "many links": "[a](b)" * 8_000,
    "backticks": "`" * 50_000,
    "growing backtick runs": "".join("`" * length + "a" for length in range(1, 300)),
    "alternating backticks": "` ``" * 12_500,
    "quotes": ">" * 50_000,
    "nested quotes": "\n".join(">" * length for length in range(1, 300)),
    "quote lines": "> " * 25_000,
    "list items": "- a\n" * 12_500,
    "nested list marks": "- " * 25_000,
    "ordered": "1. " * 16_000,
    "deep indentation": "".join(" " * length + "- a\n" for length in range(200)),
    "tildes": "~~a" * 16_000,
    "angle brackets": "<a:" * 16_000,
    "bangs": "![" * 25_000,
    "backslashes": "\\" * 50_000,
    "wide table, many short rows": "|a" * 200 + "\n" + "|-" * 200 + "\n" + "x\n" * 20_000,
    "table cells": "| a " * 12_000 + "\n" + "|-" * 12_000 + "\n" + "| x " * 12_000,
    "table rows": "|a|b|\n|-|-|\n" + "|1|2|\n" * 8_000,
    "headings": "#\n" * 25_000,
    "fences": "```\n" * 12_500,
    "spaces": " " * 49_999 + "a",
    "hard breaks": "a  \n" * 12_500,
    "mixed": "*[`_~<!\\>-1.|# \n" * 3_000,
}


@pytest.mark.parametrize("name", sorted(PATHOLOGICAL))
def test_a_hostile_text_is_read_in_a_blink(name: str) -> None:
    started = perf_counter()
    render(markdown(PATHOLOGICAL[name], images=True))
    assert perf_counter() - started < 1.0, name


def test_the_time_grows_with_the_text_and_not_faster() -> None:
    def took(count: int) -> float:
        text = "*a [b](c) `d` _e_ ~~f~~ <https://x.test>\n" * count
        started = perf_counter()
        markdown(text)
        return perf_counter() - started

    took(10)
    small, large = min(took(250) for _ in range(3)), min(took(2_500) for _ in range(3))
    # ten times the text takes about ten times as long - quadratic reading would take a hundred
    assert large < small * 40


def test_random_texts_of_marks_render_or_are_refused_as_markup_errors() -> None:
    generator = random.Random(20260101)
    alphabet = [
        *list("*_~`[]()!<>\\\n -#1.|:\"'ab\t&;=/"),
        "http://",
        "https://x",
        "- ",
        "> ",
        "```",
        "  \n",
        "| a ",
        "|-",
        "[x] ",
        "\u202e",
        "\x00",
    ]
    for _ in range(3_000):
        text = "".join(generator.choice(alphabet) for _ in range(generator.randrange(1, 90)))
        try:
            written = render(markdown(text, images=generator.random() < 0.5))
        except MarkupError:
            continue

        root = html5lib.parseFragment(written, container="div", treebuilder="etree")
        assert _unsafe(root) == [], text


def test_the_prose_is_the_type_and_spacing_of_the_design() -> None:
    sheet = PROSE.css.replace(": ", ":")
    # paragraphs and lists are 8px apart, a list is indented by 20px, a quote has a rail of 3px
    assert " p{margin:0 0 0.5rem}" in sheet
    assert " ul{margin:0 0 0.5rem;padding-left:1.25rem}" in sheet
    assert "border-left:3px solid var(--pv-border)" in sheet
    assert " table th{font-weight:500;" in sheet
    assert "border-bottom-color:var(--pv-surface-2)" in sheet


def test_ui_has_markdown_and_its_style_is_declared() -> None:
    assert render(ui.markdown("*a*")) == render(markdown("*a*"))
    assert PROSE in STYLES.styles
    assert PROSE.name in render(ui.markdown("a"))


# -- the limits of what is read, soft breaks, the notes of the docstring


@pytest.mark.parametrize(
    "text",
    [
        "*a" * 100_000,
        "*a*" * 66_666,
        "_a" * 100_000,
        "`a`" * 66_666,
        "[a](/b)" * 28_000,
        "- [x] a\n" * 24_000,
        "<a@b.c>" * 28_000,
    ],
    ids=["stars", "emphasis", "underscores", "code", "links", "tasks", "mail"],
)
def test_a_text_within_the_limit_never_fails_for_the_number_of_its_nodes(text: str) -> None:
    assert len(text) <= 200_000
    written = render(markdown(text))
    # the output stays within a bound of the text
    assert len(written) <= 12 * len(text) + 100


def test_what_lies_beyond_the_items_of_a_text_is_plain_text() -> None:
    html = _html("*a" * 100_000)
    assert html.startswith("<p>")
    assert html.count("<em>") < 20_000
    assert "*a*a*a" in html


def test_a_text_within_the_cap_is_read_as_before() -> None:
    assert _html("*a* **b** `c`") == "<p><em>a</em> <strong>b</strong> <code>c</code></p>"


def test_a_soft_break_is_whitespace_unless_breaks_are_asked_for() -> None:
    assert _html("a\nb") == "<p>a\nb</p>"
    assert _html("a\nb", breaks=True) == "<p>a<br>b</p>"
    assert _html("a\n\nb", breaks=True) == "<p>a</p><p>b</p>"
    assert _html("a  \nb", breaks=True) == "<p>a<br>b</p>"
    assert _html("- a\n  b", breaks=True) == "<ul><li>a<br>b</li></ul>"
    assert _html("`a\nb`", breaks=True) == "<p><code>a b</code></p>"
    assert _html("*a\nb*", breaks=True) == "<p><em>a<br>b</em></p>"


def test_a_link_is_read_up_to_the_span_the_docstring_names() -> None:
    from paive.components._markdown import _LINK_SPAN  # pyright: ignore[reportPrivateUsage]

    assert markdown.__doc__ is not None
    assert f"{_LINK_SPAN} characters" in markdown.__doc__
    assert "2000" not in markdown.__doc__
    assert "tracking" in markdown.__doc__
    assert "same-site" in markdown.__doc__


def test_the_region_of_a_table_is_named_by_table_label() -> None:
    html = render(markdown("| a |\n|---|\n| 1 |", table_label="Prices"))
    assert 'role="region" aria-label="Prices" tabindex="0"' in html


def test_the_regions_of_several_tables_have_names_of_their_own() -> None:
    table = "| a |\n|---|\n| 1 |"
    html = render(markdown(f"{table}\n\n> {table.replace(chr(10), chr(10) + '> ')}\n\n{table}"))
    names = re.findall(r'role="region" aria-label="([^"]*)"', html)
    assert names == ["Table", "Table 2", "Table 3"]


def test_a_fenced_code_block_has_a_copy_row_only_with_copy() -> None:
    text = "```py\nx = 1\n```\n\nand `span`"
    assert "<button" not in render(markdown(text))
    html = render(markdown(text, copy=True))
    assert html.count("<button") == 1
    assert 'data-copy-code="Copied"' in html
    assert ">Copy</button>" in html
    assert html.index("<pre") < html.index("<button")
    assert '<span role="status"></span>' in html
    assert "<button" not in render(markdown("`span`", copy=True))


def test_every_fenced_code_block_of_a_text_has_its_own_copy_row() -> None:
    html = render(markdown("```\na\n```\n\n> ```\n> b\n> ```", copy=True))
    assert html.count("<button") == 2


def test_a_task_checkbox_is_drawn_as_the_checkbox_of_the_fields_by_the_root() -> None:
    # the rules of ``CHECKBOX`` for the inputs of the items, written once on the root, so a text of
    # tasks carries no class on each of them
    written = render(markdown("- [x] a\n- [ ] b"))
    assert written.startswith(f'<div class="{PROSE.name} {_TASK_CHECKBOX.name}">')
    assert written.count("class=") == 1
    assert len(_TASK_CHECKBOX.rules) == len(CHECKBOX.rules)
    for task, own in zip(_TASK_CHECKBOX.rules, CHECKBOX.rules, strict=True):
        assert task.suffix == f' li[data-task="true"] input{own.suffix}'
        assert task.declarations == own.declarations
        assert task.condition == own.condition

    # declared before the margin of the prose, which the box of the checkbox would overwrite
    names = [style.name for style in STYLES.styles]
    assert names.index(_TASK_CHECKBOX.name) < names.index(PROSE.name)
    # a class named by its hash, written once into the stylesheet - a rule for each of the rules
    assert re.fullmatch(r"pv-[0-9a-f]{16}", _TASK_CHECKBOX.name)
    assert names.count(_TASK_CHECKBOX.name) == 1
    assert STYLES.stylesheet().count(f".{_TASK_CHECKBOX.name} li") == len(CHECKBOX.rules)
