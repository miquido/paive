from base64 import b64encode
from hashlib import sha256

import pytest

from paive import page_policy
from paive.markup import (
    InlineScript,
    InlineStyle,
    MarkupError,
    html_response,
    htmx,
    render,
)


def _source(body: str) -> str:
    return f"'sha256-{b64encode(sha256(body.encode('utf-8')).digest()).decode('ascii')}'"


@pytest.mark.parametrize(
    "code",
    [
        "a</script>b",
        "a</SCRIPT>b",
        "a</ScRiPt >b",
        "a<!--b",
        "",
        "  \n ",
        "a\r\nb",
        "a\x00b",
        "x" * (512 * 1024 + 1),
    ],
)
def test_inline_script_refuses_what_could_end_or_change_it(code: str) -> None:
    with pytest.raises(MarkupError):
        htmx.inline_script(code)


@pytest.mark.parametrize("css", ["a{}</style>b", "a{}</STYLE>", "", "\n", "a{}\r\n"])
def test_inline_style_refuses_what_could_end_or_change_it(css: str) -> None:
    with pytest.raises(MarkupError):
        htmx.inline_style(css)


def test_inline_elements_cannot_be_built_around_the_checks() -> None:
    with pytest.raises(Exception, match="script"):
        InlineScript(code="</script>")

    with pytest.raises(Exception, match="style"):
        InlineStyle(css="</style>")


def test_inline_script_data_is_checked_like_data_attributes() -> None:
    assert render(htmx.inline_script("run()", data={"login": "/a/"})) == (
        '<script data-login="/a/">run()</script>'
    )
    assert render(htmx.inline_script("run()", data={"a": '"><b>'})) == (
        '<script data-a="&quot;&gt;&lt;b&gt;">run()</script>'
    )
    for name in ("hx-on", "Bad Name", 'x"y'):
        with pytest.raises(MarkupError):
            htmx.inline_script("run()", data={name: "x"})


def test_digest_is_the_hash_of_the_body_which_is_written() -> None:
    code = "const x = '<b>é</b>' && 1 < 2;\n"
    script = htmx.inline_script(code)
    assert render(script) == f"<script>{code}</script>"  # not escaped, so what is hashed
    assert script.digest == _source(code)
    css = "a > b { content: 'x & y'; }"
    style = htmx.inline_style(css)
    assert render(style) == f"<style>{css}</style>"
    assert style.digest == _source(css)


def test_inline_sources_are_those_of_the_whole_document_without_repeats() -> None:
    page = htmx.document(
        htmx.head(
            htmx.inline_style("a{}"),
            htmx.inline_script("one()"),
            htmx.inline_script("one()", data={"x": "y"}),  # same body, one source
        ),
        htmx.body(
            htmx.div(htmx.fragment(htmx.inline_script("two()"), htmx.inline_style("b{}"))),
            htmx.inline_style("a{}"),
        ),
        lang="en",
    )
    sources = page.inline_sources()
    assert sources.scripts == (_source("one()"), _source("two()"))
    assert sources.styles == (_source("a{}"), _source("b{}"))


def test_the_policy_is_derived_from_the_document() -> None:
    page = htmx.document(
        htmx.head(htmx.inline_style("a{}"), htmx.inline_script("one()")),
        htmx.body(),
        lang="en",
    )
    policy = page_policy(page)
    assert f"script-src 'self' {_source('one()')};" in policy
    assert f"style-src 'self' {_source('a{}')};" in policy
    assert "unsafe-inline" not in policy
    assert "default-src 'none'" in policy
    assert "frame-ancestors 'none'" in policy


def test_the_policy_without_inline_code_allows_only_the_site() -> None:
    page = htmx.document(htmx.head(), htmx.body(), lang="en")
    policy = page_policy(page)
    assert "script-src 'self';" in policy
    assert "style-src 'self';" in policy


def test_fragments_opened_on_their_own_run_nothing() -> None:
    from paive import fragment_response

    for response in (
        fragment_response(htmx.div("x")),
        html_response(htmx.div("x")),
        htmx.respond(htmx.div("x")),
    ):
        assert response.headers["content-security-policy"].startswith("default-src 'none';")
        assert response.headers["cache-control"] == "no-store"

    given = html_response(
        htmx.div("x"),
        headers={"cache-control": "max-age=60", "Content-Security-Policy": "sandbox"},
    )
    assert given.headers.getlist("cache-control") == ["max-age=60"]
    assert given.headers.getlist("content-security-policy") == ["sandbox"]


def test_raw_nodes_never_close_a_noscript() -> None:
    # with scripting on, a noscript holds raw text which its closing tag ends - a comment included
    for build in (
        lambda: htmx.comment("</noscript><meta http-equiv=refresh content=0>"),
        lambda: htmx.inline_style("a{}</NOSCRIPT><a href=//x>x</a>"),
        lambda: htmx.inline_script("x()</noscript>"),
    ):
        with pytest.raises(MarkupError, match="noscript"):
            htmx.noscript(build())


def test_a_fragment_which_carries_inline_code_is_refused() -> None:
    from paive import fragment_response

    for node in (
        htmx.div(htmx.inline_script("run()")),
        htmx.fragment(htmx.p("x"), htmx.div(htmx.inline_style("a{}"))),
        htmx.inline_script("run()"),
    ):
        for send in (html_response, htmx.respond, fragment_response):
            with pytest.raises(MarkupError, match="inline"):
                send(node)


def test_a_document_still_carries_inline_code() -> None:
    page = htmx.document(
        htmx.head(htmx.inline_script("run()"), htmx.inline_style("a{}")), htmx.body(), lang="en"
    )
    assert len(page.inline_sources().scripts) == 1
    assert len(page.inline_sources().styles) == 1
