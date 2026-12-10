import pytest
from haiway import ctx
from starlette.requests import Request

from paive import event_stream_response, fragment_response, page, ui
from paive.markup import MarkupError, Node, html_response, htmx, render, svg
from paive.pages import page_head
from paive.serving import page_policy, page_response
from tests._asgi import request_of

SEP = "\N{SINGLE RIGHT-POINTING ANGLE QUOTATION MARK}"
ELLIPSIS = "\N{HORIZONTAL ELLIPSIS}"
DERIVED_HINT = "give one of them another name or an explicit id"


def _two_fields() -> Node:
    return htmx.form(
        htmx.aside(ui.field("Search", name="q", type="search")),
        htmx.section(ui.field("Again", name="q", type="search"), id="tasks"),
    )


def _request() -> Request:
    return request_of(scope={"root_path": ""})


def test_a_repeated_id_is_refused_with_both_elements_and_their_places() -> None:
    with pytest.raises(MarkupError) as caught:
        render(_two_fields())

    message = str(caught.value)
    assert message.startswith('Duplicate id "pv-q": first on <input name="q" type="search"')
    assert f"inside <form> {SEP} <aside>, again on <input" in message
    assert f'inside <form> {SEP} <section id="tasks">.' in message
    # the id is derived from the name of the field, which the hint says
    assert message.endswith(DERIVED_HINT + ".")


def test_the_hint_is_only_for_derived_ids() -> None:
    with pytest.raises(MarkupError) as caught:
        render(
            htmx.div(
                htmx.p(id="a"), htmx.p("x" * 100, htmx.b(id="a"), role="note", aria_label="y" * 100)
            )
        )

    message = str(caught.value)
    assert message == 'Duplicate id "a": first on <p>, again on <b>.'


def test_long_attributes_are_cut_and_only_three_ancestors_are_shown() -> None:
    inner = htmx.input(id="a", aria_label="y  y\n" + "z" * 100, role="search")
    nested = htmx.main(htmx.nav(htmx.section(htmx.article(inner, id="deep"), id="s")))
    with pytest.raises(MarkupError) as caught:
        render(htmx.div(htmx.p(id="a"), nested))

    message = str(caught.value)
    assert 'first on <p>, again on <input role="search" aria-label="y y ' in message
    assert f'{ELLIPSIS}"> inside <nav> {SEP} <section id="s"> {SEP} <article id="deep">.' in message
    assert "<main>" not in message


def test_the_message_works_for_a_fragment_a_root_and_a_document() -> None:
    with pytest.raises(MarkupError, match='Duplicate id "a": first on <p>, again on <p>'):
        render(htmx.fragment(htmx.p(id="a"), htmx.fragment(htmx.p(id="a"))))

    with pytest.raises(MarkupError, match='Duplicate id "x": first on <p>, again on <p>'):
        render(htmx.document(htmx.head(), htmx.body(htmx.p(id="x"), htmx.p(id="x")), lang="en"))


def test_a_page_with_a_repeated_id_is_refused() -> None:
    with pytest.raises(MarkupError, match='Duplicate id "pv-q"'):
        page(_request(), "T", _two_fields())

    document = htmx.document(
        page_head("T", base="/"),
        htmx.body(htmx.p(id="a"), htmx.p(id="a")),
        lang="en",
    )
    with pytest.raises(MarkupError, match='Duplicate id "a"'):
        page_response(document)

    with pytest.raises(MarkupError, match='Duplicate id "a"'):
        page_policy(document)


def test_a_fragment_with_a_repeated_id_is_refused_in_every_response() -> None:
    for response in (html_response, htmx.respond, fragment_response):
        with pytest.raises(MarkupError, match='Duplicate id "pv-q": first on <input name="q"'):
            response(_two_fields())


@pytest.mark.asyncio
async def test_each_message_of_a_stream_is_checked_separately() -> None:
    async def source():
        # the same id in two messages is two documents' worth of nodes, not a repeat
        yield htmx.p("one", id="a")
        yield htmx.p("two", id="a")
        yield htmx.div(htmx.p(id="b"), htmx.p(id="b"))
        yield htmx.p("after")

    async with ctx.scope("test"):
        response = event_stream_response(source())
        chunks = [
            chunk if isinstance(chunk, str) else bytes(chunk).decode()
            async for chunk in response.body_iterator
        ]

    assert chunks[:2] == ['data: <p id="a">one</p>\n\n', 'data: <p id="a">two</p>\n\n']
    # the third message does not render, which ends the stream, as any message which fails does
    assert len(chunks) == 3
    assert "after" not in "".join(chunks)


def test_ids_of_svg_elements_count() -> None:
    drawing = svg.svg(svg.title("T", id="t"), svg.g(svg.rect(id="t")), view_box=(0, 0, 1, 1))
    with pytest.raises(MarkupError, match='Duplicate id "t": first on <title>, again on <rect>'):
        render(htmx.div(drawing))

    with pytest.raises(MarkupError, match='Duplicate id "c"'):
        render(
            htmx.div(
                svg.svg(svg.rect(id="c"), view_box=(0, 0, 1, 1)),
                svg.svg(svg.rect(id="c"), view_box=(0, 0, 1, 1)),
            )
        )

    # an html element and an svg one share the document
    with pytest.raises(MarkupError, match='Duplicate id "t"'):
        render(htmx.div(htmx.p(id="t"), svg.svg(svg.rect(id="t"), view_box=(0, 0, 1, 1))))


def test_the_content_of_a_template_is_not_the_page() -> None:
    # each copy of a template repeats its ids once it is in the page, which is not a repeat here
    template = htmx.template(htmx.p(id="row"), htmx.div(htmx.span(id="row")))
    assert render(htmx.div(template, htmx.template(htmx.p(id="row")), htmx.p(id="row"))) == (
        '<div><template><p id="row"></p><div><span id="row"></span></div></template>'
        '<template><p id="row"></p></template><p id="row"></p></div>'
    )
    # the template element is in the page: its own id counts, and what follows it does again
    with pytest.raises(MarkupError, match='Duplicate id "t"'):
        render(htmx.div(htmx.template(id="t"), htmx.p(id="t")))

    with pytest.raises(MarkupError, match='Duplicate id "p"'):
        render(htmx.div(htmx.template(htmx.p(id="p")), htmx.p(id="p"), htmx.p(id="p")))


def test_distinct_ids_and_a_script_identifier_render() -> None:
    assert (
        render(htmx.div(htmx.p(id="a"), htmx.p(id="b")))
        == '<div><p id="a"></p><p id="b"></p></div>'
    )
    with pytest.raises(MarkupError, match='Duplicate id "data"'):
        render(htmx.div(htmx.json_script("data", {"a": 1}), htmx.p(id="data")))
