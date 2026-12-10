from collections.abc import Callable, Mapping
from typing import Any

import pytest
from haiway import ValidationError

from paive.markup import MarkupError, Node, htmx, render
from paive.markup._elements import A, Div, Img, Input


def test_unknown_attributes_and_attributes_of_other_elements_raise() -> None:
    with pytest.raises(MarkupError, match="'clazz'"):
        htmx.div(clazz="x")  # pyright: ignore[reportCallIssue]

    with pytest.raises(MarkupError, match="'href' is not allowed on <div>"):
        htmx.div(href="/x")  # pyright: ignore[reportCallIssue]

    with pytest.raises(MarkupError, match="'download' is not allowed on <button>"):
        htmx.button(download="x")  # pyright: ignore[reportCallIssue]


@pytest.mark.parametrize("name", ["onclick", "onload", "style", "srcdoc", "formmethod"])
def test_inline_code_attributes_do_not_exist(name: str) -> None:
    with pytest.raises(MarkupError):
        htmx.div(**{name: "x"})  # pyright: ignore[reportArgumentType]


def test_names_are_written_as_html_names() -> None:
    node = htmx.div(
        class_=["a", "b"],
        role="group",
        aria_label="L",
        hx_get="nav",
        hx_push_url=False,
        data={"role": "x", "k-2": "y"},
    )
    assert render(node) == (
        '<div class="a b" role="group" aria-label="L" hx-get="nav" hx-push-url="false" '
        'data-role="x" data-k-2="y"></div>'
    )
    assert render(htmx.label("x", for_="a")) == '<label for="a">x</label>'
    assert render(htmx.script(src="/a.js", async_=True)) == '<script src="/a.js" async></script>'
    assert render(htmx.object(data_="/x.pdf")) == '<object data="/x.pdf"></object>'


@pytest.mark.parametrize("key", ["Role", "a b", "a=b", "1x", 'a"', ""])
def test_data_names_are_validated(key: str) -> None:
    with pytest.raises(MarkupError):
        htmx.div(data={key: "x"})


def test_data_values_are_escaped_and_checked() -> None:
    assert render(htmx.div(data={"x": '"><b>'})) == '<div data-x="&quot;&gt;&lt;b&gt;"></div>'
    # data comes from outside - what cannot be shown is replaced, never a failed page
    assert render(htmx.div(data={"x": "a\x00b\ud800"})) == '<div data-x="a\ufffdb\ufffd"></div>'


def test_choices_are_closed() -> None:
    assert render(htmx.button("x", type="submit")) == '<button type="submit">x</button>'
    with pytest.raises(MarkupError, match="takes one of"):
        htmx.button("x", type="nope")  # pyright: ignore[reportArgumentType]


def test_integers_are_checked_and_ranged() -> None:
    assert render(htmx.td("x", colspan=2)) == '<td colspan="2">x</td>'
    with pytest.raises(MarkupError, match="out of range"):
        htmx.td("x", colspan=0)

    with pytest.raises(MarkupError, match="integer"):
        htmx.td("x", colspan=True)  # pyright: ignore[reportArgumentType]

    with pytest.raises(MarkupError, match="integer"):
        htmx.td("x", colspan="2")  # pyright: ignore[reportArgumentType]


def test_numbers_must_be_finite() -> None:
    assert render(htmx.meter("x", value=0.5, max=1)) == '<meter value="0.5" max="1">x</meter>'
    with pytest.raises(MarkupError):
        htmx.meter("x", value=float("inf"))


def test_tokens_are_split_and_validated() -> None:
    assert render(htmx.div(class_="a  b")) == '<div class="a b"></div>'
    assert render(htmx.div(class_=[])) == "<div></div>"
    with pytest.raises(MarkupError):
        htmx.div(class_=['a"b'])

    with pytest.raises(MarkupError, match="does not take"):
        htmx.link(rel="stylesheet", href="/a.css", blocking="nope")  # pyright: ignore[reportArgumentType]


def test_boolean_attributes_take_booleans_only() -> None:
    with pytest.raises(MarkupError, match="boolean"):
        htmx.input(checked="yes")  # pyright: ignore[reportArgumentType]


def test_required_attributes() -> None:
    assert render(htmx.img(src="/a.png", alt="")) == '<img src="/a.png" alt="">'
    with pytest.raises(MarkupError, match="'alt'"):
        htmx.img(src="/a.png")  # pyright: ignore[reportCallIssue]

    with pytest.raises(MarkupError, match="'src'"):
        htmx.script()  # pyright: ignore[reportCallIssue]

    with pytest.raises(MarkupError, match="'sandbox'"):
        htmx.iframe(src="/x")  # pyright: ignore[reportCallIssue]


def test_target_blank_gets_noopener() -> None:
    assert render(htmx.a("x", href="/x", target="_blank")) == (
        '<a href="/x" target="_blank" rel="noopener">x</a>'
    )
    assert render(htmx.a("x", href="/x", target="_blank", rel="nofollow")) == (
        '<a href="/x" target="_blank" rel="nofollow noopener">x</a>'
    )
    assert render(htmx.a("x", href="/x", target="_self")) == '<a href="/x" target="_self">x</a>'


def test_sandbox_cannot_remove_itself() -> None:
    assert render(htmx.iframe(src="/x", sandbox=())) == '<iframe src="/x" sandbox=""></iframe>'
    assert 'sandbox="allow-forms"' in render(htmx.iframe(src="/x", sandbox=["allow-forms"]))
    with pytest.raises(MarkupError, match="sandbox"):
        htmx.iframe(src="/x", sandbox=["allow-scripts", "allow-same-origin"])


def test_images_sets_and_pings() -> None:
    node = htmx.img(src="/a.png", alt="x", srcset=[("/a.png", "1x"), ("/b.png", "2x")])
    assert 'srcset="/a.png 1x, /b.png 2x"' in render(node)
    with pytest.raises(MarkupError):
        htmx.img(src="/a.png", alt="x", srcset=[("/a.png", "big")])

    # browsers read an address up to whitespace - a comma inside is its own, one ending it is not
    commas = htmx.img(src="/a.png", alt="x", srcset=[("/a,b.png", "1x")])
    assert 'srcset="/a,b.png 1x"' in render(commas)
    for url in ("/a,", "/a b.png", ""):
        with pytest.raises(MarkupError):
            htmx.img(src="/a.png", alt="x", srcset=[(url, "1x")])

    # the attribute is named, the refused address - which may carry a token - is not repeated
    with pytest.raises(MarkupError, match=r"^srcset ") as refused:
        htmx.img(src="/a.png", alt="x", srcset=[("/a?token=secret,", "1x")])

    assert "secret" not in str(refused.value)

    # nor the text after a space in it, which is read as its descriptor
    with pytest.raises(MarkupError, match=r"^srcset has a descriptor ") as refused:
        htmx.img(src="/a.png", alt="x", srcset="/a?x=1 token=secret")

    assert "secret" not in str(refused.value)

    assert 'ping="/p https://x.test/q"' in render(
        htmx.a("x", href="/", ping=["/p", "https://x.test/q"])
    )


def test_directly_built_elements_are_held_to_the_same_rules() -> None:
    with pytest.raises(ValidationError, match="not allowed on <div>"):
        Div(attributes={"onclick": "x()"})

    with pytest.raises(ValidationError, match="needs the attribute 'alt'"):
        Img(attributes={"src": "/a.png"})

    with pytest.raises(ValidationError, match="takes one of"):
        Input(attributes={"type": "nope"})

    with pytest.raises(ValidationError, match="javascript"):
        A(attributes={"href": "javascript:alert(1)"})

    with pytest.raises(ValidationError, match="needs a value"):
        Div(attributes={"id": True})

    with pytest.raises(ValidationError):
        Div(children=(1.5,))  # pyright: ignore[reportArgumentType]


def test_a_direct_tag_cannot_be_changed() -> None:
    # the tag is the class itself, not a field to give
    with pytest.raises(TypeError, match="Unexpected attribute 'tag'"):
        Div(tag="script")  # pyright: ignore[reportCallIssue]

    assert Div().tag == "div"


def test_values_are_given_as_given_types_only() -> None:
    kwargs: Mapping[str, Any] = {"hx_vals": {"a": 1, "b": [True, None, "x"]}}
    assert (
        render(htmx.div(**kwargs))
        == '<div hx-vals="{&quot;a&quot;:1,&quot;b&quot;:[true,null,&quot;x&quot;]}"></div>'
    )
    with pytest.raises(MarkupError):
        htmx.div(hx_vals="js:evil()")  # pyright: ignore[reportArgumentType]

    with pytest.raises(MarkupError):
        htmx.div(hx_vals={"a": float("nan")})


@pytest.mark.parametrize(
    "build",
    [
        lambda: htmx.button("x", aria_hidden=True),
        lambda: htmx.input(type="text", aria_hidden=True),
        lambda: htmx.input(aria_hidden=True),
        lambda: htmx.select(aria_hidden=True),
        lambda: htmx.textarea(aria_hidden=True),
        lambda: htmx.a("x", href="/a", aria_hidden=True),
        lambda: htmx.area(href="/a", alt="x", aria_hidden=True),
        lambda: htmx.div(tabindex=0, aria_hidden=True),
        lambda: htmx.span(tabindex=3, aria_hidden="true"),
        lambda: htmx.p("x", tabindex=0, aria_hidden=True),
        lambda: htmx.summary("x", aria_hidden=True),
        lambda: htmx.iframe(src="/a", title="x", sandbox=[], aria_hidden=True),
        lambda: htmx.video(controls=True, aria_hidden=True),
        lambda: htmx.audio(controls=True, aria_hidden=True),
        lambda: htmx.div("x", contenteditable=True, aria_hidden=True),
        lambda: htmx.p("x", contenteditable="plaintext-only", aria_hidden=True),
    ],
)
def test_something_which_can_be_focused_is_not_hidden_from_assistive_technology(
    build: Callable[[], Node],
) -> None:
    with pytest.raises(MarkupError, match="aria-hidden"):
        build()


@pytest.mark.parametrize(
    "build",
    [
        lambda: htmx.input(type="hidden", aria_hidden=True),
        lambda: htmx.a("x", aria_hidden=True),  # no href: not a link, not focusable
        lambda: htmx.div(aria_hidden=True),
        lambda: htmx.span("*", aria_hidden=True),
        lambda: htmx.div(tabindex=-1, aria_hidden=True),
        lambda: htmx.button("x", aria_hidden=False),
        lambda: htmx.div(tabindex=0),
        # disabled controls are not focused, whatever their tabindex
        lambda: htmx.button("x", disabled=True, aria_hidden=True),
        lambda: htmx.button("x", disabled=True, tabindex=0, aria_hidden=True),
        lambda: htmx.input(type="text", disabled=True, aria_hidden=True),
        lambda: htmx.select(disabled=True, aria_hidden=True),
        lambda: htmx.textarea(disabled=True, aria_hidden=True),
        lambda: htmx.video(aria_hidden=True),
        lambda: htmx.div("x", contenteditable=False, aria_hidden=True),
    ],
)
def test_aria_hidden_is_fine_where_nothing_is_focused(build: Callable[[], Node]) -> None:
    assert render(build())


@pytest.mark.parametrize(
    ("tag", "role"),
    [
        (htmx.b, "generic"),
        (htmx.bdi, "generic"),
        (htmx.bdo, "generic"),
        (htmx.body, "generic"),
        (htmx.data, "generic"),
        (htmx.div, "generic"),
        (htmx.i, "generic"),
        (htmx.pre, "generic"),
        (htmx.q, "generic"),
        (htmx.samp, "generic"),
        (htmx.small, "generic"),
        (htmx.span, "generic"),
        (htmx.u, "generic"),
        (htmx.caption, "caption"),
        (htmx.code, "code"),
        (htmx.del_, "deletion"),
        (htmx.s, "deletion"),
        (htmx.em, "emphasis"),
        (htmx.ins, "insertion"),
        (htmx.p, "paragraph"),
        (htmx.strong, "strong"),
        (htmx.sub, "subscript"),
        (htmx.sup, "superscript"),
    ],
)
@pytest.mark.parametrize("name", ["aria_label", "aria_labelledby"])
def test_an_element_whose_own_role_prohibits_a_name_is_not_named(
    tag: Callable[..., Node], role: str, name: str
) -> None:
    with pytest.raises(MarkupError, match=f'role "{role}"'):
        tag("x", **{name: "x"})

    assert render(tag("x"))
    # a role given takes the place of the element's own
    assert render(tag("x", role="group", **{name: "x"})).count(f'{name.replace("_", "-")}="x"') == 1
    with pytest.raises(MarkupError, match='role "none"'):
        tag("x", role="none", **{name: "x"})


@pytest.mark.parametrize(
    "role",
    [
        "none",
        "presentation",
        "generic",
        "caption",
        "code",
        "deletion",
        "emphasis",
        "insertion",
        "paragraph",
        "strong",
        "subscript",
        "superscript",
    ],
)
@pytest.mark.parametrize("name", ["aria_label", "aria_labelledby"])
def test_a_role_which_prohibits_a_name_is_not_named(role: str, name: str) -> None:
    for tag in (htmx.div, htmx.p, htmx.nav):
        with pytest.raises(MarkupError, match=f'role "{role}"'):
            tag("x", role=role, **{name: "x"})

    # the first role is the one browsers take
    with pytest.raises(MarkupError, match=f'role "{role}"'):
        htmx.div("x", role=[role, "group"], **{name: "x"})

    assert render(htmx.div("x", role=["group", role], **{name: "x"}))


def test_elements_with_a_role_of_their_own_are_named_without_one() -> None:
    assert render(htmx.p("x", role="note", aria_label="Note")) == (
        '<p role="note" aria-label="Note">x</p>'
    )
    assert render(htmx.nav(aria_label="Main"))
    assert render(htmx.section(aria_label="Part"))
    assert render(htmx.button("x", aria_label="Close"))
    assert render(htmx.div("x", aria_label="Close", role="button", tabindex=0))


def test_the_rules_of_aria_hold_for_an_element_built_directly() -> None:
    with pytest.raises(ValidationError, match="role"):
        Div(attributes={"aria-label": "x"})

    with pytest.raises(ValidationError, match="aria-hidden"):
        Div(attributes={"aria-hidden": "true", "tabindex": "0"})
