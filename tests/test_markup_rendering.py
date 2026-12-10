import pytest
from haiway import ValidationError

from paive.markup import MarkupError, htmx, render
from paive.markup._elements import Br, Title


def test_text_is_escaped() -> None:
    assert render(htmx.p("<b>&\"'")) == "<p>&lt;b&gt;&amp;&quot;&#x27;</p>"


def test_children_are_flattened_and_none_is_skipped() -> None:
    items = ["a", "b"]
    node = htmx.ul(
        *(htmx.li(item) for item in items),
        None,
        [htmx.li("c"), [htmx.li("d")]],
        3,
    )
    assert render(node) == "<ul><li>a</li><li>b</li><li>c</li><li>d</li>3</ul>"


def test_attributes_keep_their_order_and_booleans_are_bare() -> None:
    node = htmx.input(type="checkbox", name="x", checked=True, disabled=False, value=None)
    assert render(node) == '<input type="checkbox" name="x" checked>'


def test_void_elements_have_no_end_tag_and_take_no_children() -> None:
    assert render(htmx.br()) == "<br>"
    with pytest.raises(ValidationError, match="no children"):
        Br(children=("x",))


def test_title_and_textarea_take_only_text() -> None:
    assert render(htmx.title("A & B")) == "<title>A &amp; B</title>"
    with pytest.raises(ValidationError, match="only text"):
        Title(children=(htmx.b("x"),))  # pyright: ignore[reportArgumentType]


def test_textarea_and_pre_keep_a_leading_line_break() -> None:
    assert render(htmx.textarea("\nfirst")) == "<textarea>\n\nfirst</textarea>"
    assert render(htmx.pre("\nfirst")) == "<pre>\n\nfirst</pre>"


def test_document_has_a_doctype_and_a_language() -> None:
    page = htmx.document(
        htmx.head(htmx.meta(charset="utf-8"), htmx.title("T")),
        htmx.body(htmx.p("x")),
        lang="en",
    )
    assert render(page) == (
        '<!doctype html><html lang="en"><head><meta charset="utf-8"><title>T</title></head>'
        "<body><p>x</p></body></html>"
    )


def test_document_adds_nothing_to_what_it_is_given() -> None:
    page = htmx.document(
        htmx.head(htmx.meta(charset="utf-8"), htmx.script(src="assets/app.js", defer=True)),
        htmx.body(),
        lang="en",
    )
    assert render(page) == (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<script src="assets/app.js" defer></script></head><body></body></html>'
    )
    assert page.inline_sources().scripts == ()
    assert render(htmx.inline_script("x")) == "<script>x</script>"


def test_document_requires_a_language() -> None:
    with pytest.raises(MarkupError, match="lang"):
        htmx.document(htmx.head(), htmx.body())  # pyright: ignore[reportCallIssue]


def test_fragment_splices_into_its_parent() -> None:
    inner = htmx.fragment(htmx.b("1"), htmx.fragment(htmx.i("2")))
    assert render(htmx.p(inner, "3")) == "<p><b>1</b><i>2</i>3</p>"
    assert render(inner) == "<b>1</b><i>2</i>"


def test_comment_rules() -> None:
    assert render(htmx.comment("note")) == "<!--note-->"
    for bad in ("a--b", "<!x", ">start", "end-"):
        with pytest.raises(MarkupError):
            htmx.comment(bad)


def test_unsafe_is_written_as_it_is() -> None:
    assert render(htmx.p(htmx.unsafe("<b>x</b>"))) == "<p><b>x</b></p>"
    assert render(htmx.p("<b>x</b>")) == "<p>&lt;b&gt;x&lt;/b&gt;</p>"


def test_json_script_escapes_what_could_end_the_script() -> None:
    script = htmx.json_script("data", {"t": "</script><!--", "n": 1, "u": "\u2028"})
    written = render(script)
    assert written.startswith('<script type="application/json" id="data">')
    assert "</script><!--" not in written
    assert "<" not in written.removeprefix(
        '<script type="application/json" id="data">'
    ).removesuffix("</script>")
    assert "\u2028" not in written


def test_json_script_refuses_non_json_data() -> None:
    with pytest.raises(MarkupError):
        htmx.json_script("data", float("nan"))


def test_depth_and_size_are_limited() -> None:
    node = htmx.div("x")
    for _ in range(50):
        node = htmx.div(node)

    assert render(node, max_depth=60).count("<div>") == 51
    with pytest.raises(MarkupError, match="nested too deeply"):
        render(node, max_depth=10)

    with pytest.raises(MarkupError, match="too long"):
        render(node, max_size=20)


def test_deep_documents_do_not_reach_the_interpreter_limit() -> None:
    node = htmx.span("x")
    for _ in range(5000):
        node = htmx.span(node)

    assert render(node, max_depth=10_000).count("<span>") == 5001


def test_booleans_and_unknown_values_are_not_children() -> None:
    with pytest.raises(MarkupError):
        htmx.p(True)  # pyright: ignore[reportArgumentType]

    with pytest.raises(MarkupError):
        htmx.p(1.5)  # pyright: ignore[reportArgumentType]

    with pytest.raises(MarkupError):
        htmx.p(b"bytes")  # pyright: ignore[reportArgumentType]


def test_text_which_cannot_be_shown_is_replaced() -> None:
    # content comes from outside - one control character or lone surrogate in a stored value must
    # not take the whole page down
    assert render(htmx.p("a\x00b\x0cc\ud800")) == "<p>a\ufffdb\ufffdc\ufffd</p>"
    assert render(htmx.p("tab\tline\n")) == "<p>tab\tline\n</p>"


def test_attributes_read_by_people_are_replaced_too() -> None:
    page = render(
        htmx.div(
            htmx.input(name="q", value="a\x00", placeholder="b\x0c"),
            title="t\x01",
            role="group",
            aria_label="l\ud800",
        )
    )
    assert "\x00" not in page
    assert 'title="t\ufffd"' in page
    assert 'aria-label="l\ufffd"' in page
    assert 'value="a\ufffd"' in page


def test_names_and_tokens_stay_refused() -> None:
    with pytest.raises(MarkupError):
        htmx.p(id="a\x00b")


def test_nodes_are_immutable_and_comparable() -> None:
    node = htmx.p("x", id="a")
    assert node == htmx.p("x", id="a")
    with pytest.raises(AttributeError):
        node.children = ()  # pyright: ignore[reportAttributeAccessIssue]
