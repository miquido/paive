import pytest

from paive.markup import MarkupError, htmx, render
from paive.markup._urls import UrlPolicy, check_url

# what the pages of an application use today - all of it has to keep working
EXISTING = (
    "nav",
    "token",
    "oauth/google/authorize",
    "assets/paive.css?v=0123456789ab",
    "modules",
    "session",
    "/app/",
)


@pytest.mark.parametrize("url", EXISTING)
@pytest.mark.parametrize("policy", ["link", "resource", "image", "icon"])
def test_relative_urls_pass(url: str, policy: UrlPolicy) -> None:
    assert check_url(url, policy) == url


@pytest.mark.parametrize(
    "url",
    ["", "/", "/a/b?c=d#e", "?q=1", "#fragment", "../up", "a/b:c", "./x", "/a%20b", "x?u=http://y"],
)
def test_relative_shapes_pass(url: str) -> None:
    assert check_url(url, "resource") == url


@pytest.mark.parametrize("url", ["http://a.test/x", "https://a.test/x?y#z", "HTTPS://A.TEST"])
def test_http_urls_pass_everywhere_but_for_images(url: str) -> None:
    for policy in ("link", "resource", "icon"):
        assert check_url(url, policy) == url  # pyright: ignore[reportArgumentType]

    # the policy of the pages allows images from https only: http would be refused by the browser
    if url.lower().startswith("http:"):
        with pytest.raises(MarkupError, match="http"):
            check_url(url, "image")

    else:
        assert check_url(url, "image") == url


@pytest.mark.parametrize("url", ["mailto:a@b.test", "tel:+48123456789", "MAILTO:a@b.test"])
def test_mail_and_phone_pass_for_links_only(url: str) -> None:
    assert check_url(url, "link") == url
    with pytest.raises(MarkupError):
        check_url(url, "resource")


@pytest.mark.parametrize(
    "url",
    [
        "javascript:alert(1)",
        "JavaScript:alert(1)",
        "jAvAsCrIpT:alert(1)",
        "vbscript:x",
        "data:text/html,<script>alert(1)</script>",
        "data:image/svg+xml;base64,AAAA",
        "file:///etc/passwd",
        "ftp://x.test",
        "blob:https://x.test/1",
        "//evil.test/x",
        "//",
        "\\\\evil.test",
        "/\\evil.test",
        "java\tscript:alert(1)",
        "java\nscript:alert(1)",
        "java\rscript:alert(1)",
        " javascript:alert(1)",
        "javascript:alert(1) ",
        "\x00javascript:alert(1)",
        "\u2028javascript:alert(1)",
        "\u0085javascript:alert(1)",
        "a b",
        "1abc:x",
        ":x",
        "ja\x01vascript:x",
    ],
)
def test_dangerous_urls_never_pass(url: str) -> None:
    for policy in ("link", "resource", "image", "icon"):
        with pytest.raises(MarkupError):
            check_url(url, policy)  # pyright: ignore[reportArgumentType]


def test_images_and_icons_have_their_own_data_urls() -> None:
    png = "data:image/png;base64,iVBORw0KGgo="
    assert check_url(png, "image") == png
    with pytest.raises(MarkupError):
        check_url(png, "resource")

    with pytest.raises(MarkupError):
        check_url("data:image/svg+xml;base64,AAAA", "image")

    assert check_url("data:,", "icon") == "data:,"
    with pytest.raises(MarkupError):
        check_url("data:,", "resource")

    with pytest.raises(MarkupError):
        check_url("data:,x", "icon")


def test_the_urls_pages_use_still_build() -> None:
    assert 'hx-post="token"' in render(htmx.form(hx_post="token", hx_target="#session"))
    assert 'href="oauth/google/authorize"' in render(htmx.a("x", href="oauth/google/authorize"))
    assert 'href="data:,"' in render(htmx.link(rel="icon", href="data:,"))


def test_every_attribute_which_holds_a_url_is_checked() -> None:
    hostile = "javascript:alert(1)"
    cases = [
        lambda: htmx.a("x", href=hostile),
        lambda: htmx.area(alt="x", href=hostile),
        lambda: htmx.base(href=hostile),
        lambda: htmx.link(rel="stylesheet", href=hostile),
        lambda: htmx.link(rel="preload", imagesrcset=[(hostile, "1x")]),
        lambda: htmx.img(src=hostile, alt=""),
        lambda: htmx.img(src="/a.png", alt="", srcset=[(hostile, "1x")]),
        lambda: htmx.script(src=hostile),
        lambda: htmx.iframe(src=hostile, sandbox=()),
        lambda: htmx.embed(src=hostile),
        lambda: htmx.object(data_=hostile),
        lambda: htmx.audio(src=hostile),
        lambda: htmx.video(src=hostile),
        lambda: htmx.video(poster=hostile),
        lambda: htmx.source(src=hostile),
        lambda: htmx.track(src=hostile),
        lambda: htmx.input(type="image", src=hostile),
        lambda: htmx.blockquote(cite=hostile),
        lambda: htmx.q(cite=hostile),
        lambda: htmx.ins(cite=hostile),
        lambda: htmx.form(action=hostile),
        lambda: htmx.button(formaction=hostile),
        lambda: htmx.input(formaction=hostile),
        lambda: htmx.a("x", href="/", ping=[hostile]),
        lambda: htmx.div(hx_get=hostile),
        lambda: htmx.div(hx_post=hostile),
        lambda: htmx.div(hx_put=hostile),
        lambda: htmx.div(hx_patch=hostile),
        lambda: htmx.div(hx_delete=hostile),
        lambda: htmx.div(hx_query=hostile),
        lambda: htmx.div(hx_action=hostile),
        lambda: htmx.div(hx_push_url=hostile),
        lambda: htmx.div(hx_replace_url=hostile),
    ]
    for build in cases:
        with pytest.raises(MarkupError):
            build()
