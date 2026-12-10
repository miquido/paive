from collections.abc import Mapping

import pytest
from haiway import ValidationError, ctx
from starlette.requests import Request

from paive import Branding, Texts
from paive.branding import asset_text
from paive.components._containers import (
    PAGE_WIDTHS,
    PageWidth,
)
from paive.components._containers import (
    STYLES as CONTAINER_STYLES,
)
from paive.markup import Child, MarkupError, Styles, htmx, render
from paive.markup._htmx_values import check_settings
from paive.pages import (
    _DEFAULT_HTMX_CONFIG,  # pyright: ignore[reportPrivateUsage]
    _UNHIDE_WITHOUT_SCRIPT,  # pyright: ignore[reportPrivateUsage]
    ON_READY,
    READY,
    RELEASE,
    Guard,
    HtmxLoading,
    HtmxSettings,
    PageMeta,
    PageSide,
    changed,
    no_script_notice,
    on_changed,
    page,
    page_head,
)
from paive.serving import main_css_src, main_js_src
from tests._asgi import request_of as shared_request_of
from tests._client import client_source
from tests._helpers import compact


def request_of(root_path: str = "") -> Request:
    return shared_request_of(scope={"root_path": root_path})


def test_the_ready_trigger_waits_for_the_event_on_the_body() -> None:
    assert ON_READY == f"{READY} from:body"
    assert READY != RELEASE


def test_a_guarded_page_head_unhides_the_page_without_scripting() -> None:
    guarded = render(page_head("T", base="/", guard=Guard()))
    assert f"<noscript><style>{_UNHIDE_WITHOUT_SCRIPT}</style></noscript>" in guarded
    assert _UNHIDE_WITHOUT_SCRIPT not in render(page_head("T", base="/"))
    assert _UNHIDE_WITHOUT_SCRIPT not in render(page_head("T", base="/", guard=None))


def test_the_head_links_the_main_assets_below_the_base_and_loads_the_script_blocking() -> None:
    head = render(page_head("T", base="/app/", script=htmx.inline_script("window.x = 1;")))
    assert f'<link rel="stylesheet" href="{main_css_src("/app/")}">' in head
    # neither defer nor async - the inline scripts run as the page is parsed and may use htmx
    assert f'<script src="{main_js_src("/app/")}"></script>' in head
    assert main_css_src("/app/").startswith("/app/assets/paive.css?v=")
    assert main_js_src("/app/").startswith("/app/assets/paive.js?v=")
    assert head.index('<link rel="stylesheet"') < head.index("<script")
    assert head.index("htmx-config") < head.index(main_js_src("/app/"))
    assert head.index(main_js_src("/app/")) < head.index("window.x = 1;")


@pytest.mark.parametrize("base", ["", "app/", "/app", "//evil.test/", "https://x.test/", "/a b/"])
def test_the_base_of_the_assets_has_to_be_a_path_of_the_site(base: str) -> None:
    with pytest.raises(ValueError):
        page_head("T", base=base)


def test_the_head_has_no_stylesheet_of_its_own() -> None:
    assert "<style>" not in render(page_head("T", base="/"))


def test_htmx_is_configured_by_the_head() -> None:
    # Back and Forward load the page whole: htmx would swap the body, which runs no page script
    # and a swap is inserted, wired and focused in one task: no settle delay
    default = (
        "&quot;includeIndicatorCSS&quot;:false,&quot;history&quot;:&quot;reload&quot;,"
        "&quot;defaultSettleDelay&quot;:0"
    )
    assert f'content="{{{default}}}"' in render(page_head("T", base="/"))
    assert check_settings(_DEFAULT_HTMX_CONFIG) == _DEFAULT_HTMX_CONFIG
    loading = HtmxLoading(config={"defaultSwap": "outerHTML"})
    configured = render(page_head("T", base="/", htmx_config=loading))
    # what is given adds to the default, which keeps the CSS of indicators out
    assert f'content="{{{default},&quot;defaultSwap&quot;:&quot;outerHTML&quot;}}"' in configured
    # the delay is the application's to set
    delayed = HtmxLoading(config={"defaultSettleDelay": 20})
    assert "&quot;defaultSettleDelay&quot;:20" in render(
        page_head("T", base="/", htmx_config=delayed)
    )
    assert "&quot;defaultSettleDelay&quot;:0" not in render(
        page_head("T", base="/", htmx_config=delayed)
    )


def test_the_settings_of_htmx_are_checked_where_they_are_given() -> None:
    for config in (
        {"prefix": "data-x-"},
        {"defaultSwap": "nope"},
        {"defaultTimeout": float("nan")},
    ):
        with pytest.raises(ValidationError) as raised:
            HtmxLoading(config=config)

        # an unknown key and a value of another type are refused by the type of the settings,
        # the rest by their rules
        assert isinstance(raised.value.cause, Exception)


def test_enabling_the_css_of_indicators_is_refused() -> None:
    # htmx would add a style element, which the policy blocks
    with pytest.raises(ValidationError, match="includeIndicatorCSS"):
        HtmxLoading(config={"includeIndicatorCSS": True})

    assert "includeIndicatorCSS&quot;:false" in render(
        page_head("T", base="/", htmx_config=HtmxLoading(config={"includeIndicatorCSS": False}))
    )


@pytest.mark.asyncio
async def test_the_stylesheet_address_follows_the_context() -> None:
    style = htmx.style(color="red")
    outside = main_css_src("/")
    async with ctx.scope("test", Branding(variables={"--pv-accent": "#0a7"}), Styles.of(style)):
        inside = main_css_src("/")

    assert inside != outside
    assert outside == main_css_src("/")


@pytest.mark.asyncio
async def test_page_answers_a_page_with_toasts_and_a_main() -> None:
    script = htmx.inline_script("window.seen = 1;")
    response = page(request_of(), "Title", htmx.p("hello"), script=script)
    body = bytes(response.body).decode()
    assert body.startswith('<!doctype html><html lang="en">')
    assert "<title>Title</title>" in body
    assert 'aria-live="polite"' in body
    assert '<main id="main"><p>hello</p></main>' in body
    # the content comes first in the document order, the toasts after it
    assert body.index("<main") < body.index('aria-live="polite"')
    assert "<body>" in body
    assert response.status_code == 200
    policy = response.headers["content-security-policy"]
    assert "script-src 'self' 'sha256-" in policy
    assert "'none'" not in policy.split("script-src")[1].split(";")[0]
    assert response.headers["cache-control"] == "no-store"


@pytest.mark.asyncio
async def test_a_page_is_in_the_language_of_the_texts_unless_given_its_own() -> None:
    async with ctx.scope("test", Texts(lang="pl")):
        assert '<html lang="pl">' in bytes(page(request_of(), "T").body).decode()
        assert '<html lang="de">' in bytes(page(request_of(), "T", lang="de").body).decode()

    assert '<html lang="en">' in bytes(page(request_of(), "T").body).decode()


def test_page_takes_a_language_a_status_and_a_guard() -> None:
    response = page(request_of(), "T", lang="pl", status_code=404, guard=Guard())
    body = bytes(response.body).decode()
    assert response.status_code == 404
    assert '<html lang="pl">' in body
    assert "<body hidden>" in body
    assert render(no_script_notice()) in body
    assert "<body hidden>" not in bytes(page(request_of(), "T").body).decode()


def test_page_has_no_parameter_for_a_stylesheet_of_its_own() -> None:
    with pytest.raises(TypeError):
        page(request_of(), "T", css="p {}")  # pyright: ignore[reportCallIssue]

    with pytest.raises(TypeError):
        page_head("T", base="/", css="p {}")  # pyright: ignore[reportCallIssue]


def test_changed_and_on_changed_name_one_event() -> None:
    assert changed("items") == "items:changed"
    assert on_changed("items") == "items:changed from:document"
    assert on_changed("items").startswith(changed("items"))


def test_the_notice_without_script_takes_its_text() -> None:
    assert "Wymagany JavaScript" in render(no_script_notice("Wymagany JavaScript"))
    body = bytes(page(request_of(), "T", guard=Guard(no_script="Wymagany JavaScript")).body)
    assert "Wymagany JavaScript" in body.decode()


def test_main_has_no_tabindex_of_its_own() -> None:
    # the toast dismissal gives it one when it needs the focus, a click in the page must not
    assert '<main id="main">' in bytes(page(request_of(), "T").body).decode()


def test_the_notice_without_script_is_a_warning_in_a_noscript() -> None:
    notice = render(no_script_notice())
    assert notice.startswith("<noscript>")
    assert notice.endswith("</noscript>")
    assert "JavaScript is required" in notice
    assert 'role="alert"' in notice


def test_only_a_mapping_of_known_settings_is_taken_as_htmx_config() -> None:
    for config in ([], "x", 1, b"x"):
        with pytest.raises(ValidationError):
            HtmxLoading(config=config)  # pyright: ignore[reportArgumentType]

    with pytest.raises(ValidationError):
        HtmxLoading(config={1: "x"})  # pyright: ignore[reportArgumentType]


def test_page_links_the_assets_below_the_mount_base_of_the_request() -> None:
    body = bytes(page(request_of("/app/mod"), "T").body).decode()
    assert 'href="/app/mod/assets/paive.css?v=' in body
    assert 'src="/app/mod/assets/paive.js?v=' in body
    assert 'href="/assets/paive.css?v=' in bytes(page(request_of(), "T").body).decode()


def test_history_may_be_set_and_the_settings_are_a_typed_dict() -> None:
    loading = HtmxLoading(config=HtmxSettings(history=True))
    assert "&quot;history&quot;:true" in render(page_head("T", base="/", htmx_config=loading))
    for history in ("replace", "maybe"):
        with pytest.raises(ValidationError):
            HtmxLoading(config={"history": history})  # pyright: ignore[reportArgumentType]


def test_the_client_script_announces_ready_again_for_a_body_swapped_in() -> None:
    client = client_source()
    # a boosted navigation swaps the body: the latch is reset and a hidden body waits for release
    swap = client[client.index("const onSwap = ") :]
    assert "document.body" in swap
    assert "announced = false;" in swap
    assert "released = false;" in swap


def test_the_width_of_a_page_is_a_style_of_its_main() -> None:
    normal = bytes(page(request_of(), "T").body).decode()
    wide = bytes(page(request_of(), "T", width="wide").body).decode()
    full = bytes(page(request_of(), "T", width="full").body).decode()
    assert '<main id="main">' in normal
    sheet = compact(CONTAINER_STYLES)
    pages: Mapping[PageWidth, tuple[str, str]] = {
        "wide": (wide, "max-width:96rem"),
        "full": (full, "max-width:none"),
    }
    for width, (body, text) in pages.items():
        style = PAGE_WIDTHS[width]
        assert style is not None
        assert f'<main id="main" class="{style.name}">' in body
        assert text in sheet


def test_an_unknown_width_of_a_page_is_refused() -> None:
    with pytest.raises(MarkupError, match="page width"):
        page(request_of(), "T", width="huge")  # pyright: ignore[reportArgumentType]


_FULL_META = PageMeta(
    description="A <b>page</b> & more",
    icon="/icon.svg",
    canonical="https://example.com/a",
    image="https://example.com/a.png",
    site_name="Example",
    indexed=False,
)


def test_the_default_head_has_no_icon_request_and_no_open_graph() -> None:
    head = render(page_head("T", base="/"))
    assert '<link rel="icon" href="data:,">' in head
    assert "og:" not in head
    assert "twitter:" not in head
    assert 'name="description"' not in head
    assert 'name="robots"' not in head
    assert 'rel="canonical"' not in head
    assert head == render(page_head("T", base="/", meta=PageMeta()))


def test_the_meta_of_a_page_is_written_in_order() -> None:
    head = render(page_head("The title", base="/", meta=_FULL_META))
    expected = [
        '<meta name="viewport"',
        "<title>The title</title>",
        '<meta name="description" content="A &lt;b&gt;page&lt;/b&gt; &amp; more">',
        '<meta name="robots" content="noindex, nofollow">',
        '<link rel="icon" href="/icon.svg">',
        '<link rel="canonical" href="https://example.com/a">',
        '<meta property="og:type" content="website">',
        '<meta property="og:title" content="The title">',
        '<meta property="og:description" content="A &lt;b&gt;page&lt;/b&gt; &amp; more">',
        '<meta property="og:url" content="https://example.com/a">',
        '<meta property="og:image" content="https://example.com/a.png">',
        '<meta property="og:site_name" content="Example">',
        '<meta name="twitter:image" content="https://example.com/a.png">',
        '<meta name="twitter:card" content="summary_large_image">',
        '<link rel="stylesheet"',
    ]
    positions = [head.index(part) for part in expected]
    assert positions == sorted(positions)
    assert 'href="data:,"' not in head
    assert "<b>" not in head


def test_open_graph_is_written_when_any_of_its_values_is_given() -> None:
    head = render(page_head("T", base="/", meta=PageMeta(site_name="S")))
    assert '<meta property="og:site_name" content="S">' in head
    assert '<meta name="twitter:card" content="summary">' in head
    assert "og:image" not in head
    assert "twitter:image" not in head
    only_icon = render(page_head("T", base="/", meta=PageMeta(icon="/i.png")))
    assert "og:" not in only_icon
    assert "twitter:card" not in only_icon


def test_a_page_may_be_hidden_from_search_engines_only() -> None:
    head = render(page_head("T", base="/", meta=PageMeta(indexed=False)))
    assert '<meta name="robots" content="noindex, nofollow">' in head
    assert "og:" not in head
    assert 'name="robots"' not in render(page_head("T", base="/", meta=PageMeta()))


@pytest.mark.parametrize(
    "field",
    ["icon", "canonical", "image"],
)
def test_hostile_addresses_in_the_meta_of_a_page_are_refused(field: str) -> None:
    with pytest.raises(ValidationError):
        PageMeta(**{field: "javascript:alert(1)"})  # pyright: ignore[reportArgumentType]


def test_the_meta_of_a_page_refuses_other_hostile_values() -> None:
    with pytest.raises(ValidationError):
        PageMeta(image="http://example.com/a.png")
    with pytest.raises(ValidationError):
        PageMeta(description="a\x00b")
    with pytest.raises(ValidationError):
        PageMeta(site_name="a\x07b")
    with pytest.raises(ValidationError):
        PageMeta(description="x" * 5000)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("canonical", "/page"),
        ("canonical", "mailto:a@example.com"),
        ("canonical", "https:/no-host"),
        ("image", "/a.png"),
        ("image", "data:image/png;base64,AAAA"),
    ],
)
def test_what_crawlers_read_is_an_absolute_address(field: str, value: str) -> None:
    with pytest.raises(ValidationError):
        PageMeta(**{field: value})  # pyright: ignore[reportArgumentType]


def test_the_meta_does_not_change_the_policy_of_the_page() -> None:
    plain = page(request_of(), "T")
    described = page(request_of(), "T", meta=_FULL_META)
    assert described.headers["content-security-policy"] == plain.headers["content-security-policy"]
    assert 'property="og:title"' in bytes(described.body).decode()


def test_page_takes_the_theme_and_writes_it_on_the_html_element() -> None:
    assert '<html lang="en">' in bytes(page(request_of(), "T").body).decode()
    assert '<html lang="en">' in bytes(page(request_of(), "T", theme="system").body).decode()
    for theme in ("light", "dark"):
        body = bytes(page(request_of(), "T", theme=theme).body).decode()  # pyright: ignore[reportArgumentType]
        assert f'data-theme="{theme}"' in body.split(">", 2)[1] + ">"

    with pytest.raises(MarkupError):
        page(request_of(), "T", theme="sepia")  # pyright: ignore[reportArgumentType]


def test_the_stylesheet_answers_to_a_forced_light_theme() -> None:
    assert ':root:not([data-theme="light"])' in Branding().stylesheet()


def test_a_page_starts_with_a_skip_link_to_its_main() -> None:
    body = bytes(page(request_of(), "T", htmx.p("x")).body).decode()
    link = '<a href="#main" data-skip-link="">Skip to content</a>'
    assert link in body
    assert body.index("<body>") + len("<body>") == body.index(link)
    assert body.index(link) < body.index("<main")
    assert 'id="main"' in body
    assert (
        "Przejdź do treści"
        in bytes(page(request_of(), "T", skip_label="Przejdź do treści").body).decode()
    )
    assert "a[data-skip-link]:not(:focus)" in asset_text("paive", "base.css")


def _body_of(
    *content: Child,
    side: Child = None,
    menu_label: str | None = None,
    guard: Guard | None = None,
) -> str:
    response = page(
        request_of(),
        "T",
        *content,
        side=None if side is None else PageSide(content=side, menu_label=menu_label),
        guard=guard,
    )
    return bytes(response.body).decode()


def test_a_page_without_a_side_has_no_menu_and_no_column() -> None:
    body = _body_of(htmx.p("x"))
    assert "popover" not in body
    assert "data-page-side" not in body
    assert "data-page-menu" not in body
    # the output of a page without a side, as before the side existed
    assert body[body.index("<body") :].startswith(
        '<body><a href="#main" data-skip-link="">Skip to content</a>'
        '<main id="main"><p>x</p></main>'
        '<div id="toasts" data-toast-region="" class="pv-'
    )
    assert body.endswith(
        '"><div aria-live="polite" data-toast-statuses=""></div></div></body></html>'
    )


def test_a_side_is_a_popover_column_before_the_main_with_a_menu_button_after_the_skip_link() -> (
    None
):
    body = _body_of(htmx.p("x"), side=htmx.nav(htmx.a("Home", href="/"), aria_label="Main"))
    skip = body.index("data-skip-link")
    button = body.index(
        '<button type="button" popovertarget="side" aria-controls="side" data-page-menu=""'
    )
    side = body.index('<header id="side" popover="auto" data-page-side="">')
    main = body.index("<main")
    assert skip < button < side < main < body.index("</main>") < body.index("</body>")
    assert body[button:side].endswith("Menu</button>")
    assert 'aria-hidden="true"' in body[button:side]
    assert '<nav aria-label="Main"><a href="/">Home</a></nav></header>' in body
    assert '<main id="main">' in body


@pytest.mark.asyncio
async def test_the_menu_button_takes_its_text_from_the_texts_or_the_page() -> None:
    assert "Menu</button>" in _body_of(side=htmx.p("s"))
    assert "Menü</button>" in _body_of(side=htmx.p("s"), menu_label="Menü")
    async with ctx.scope("test", Texts(page_menu_label="Navigation")):
        assert "Navigation</button>" in _body_of(side=htmx.p("s"))
        assert "Menü</button>" in _body_of(side=htmx.p("s"), menu_label="Menü")


def test_a_guarded_page_with_a_side_is_hidden_as_a_whole() -> None:
    body = _body_of(side=htmx.p("s"), guard=Guard())
    assert body.startswith("<!doctype html>") and "<body hidden>" in body
    assert body.index("data-page-side") < body.rindex("<noscript>")


def test_a_side_refuses_empty_content_and_an_empty_menu_label() -> None:
    for empty in (None, "", "  ", (), [None, ""], htmx.fragment(None, " ")):
        with pytest.raises(ValidationError):
            PageSide(content=empty)

    with pytest.raises(ValidationError):
        PageSide(content=htmx.p("s"), menu_label=" ")

    assert PageSide(content=htmx.p("s")).menu_label is None
    assert PageSide(content=[None, "x"]).content == (None, "x")
    # content is a node or a sequence of children: a generator is refused, never walked
    with pytest.raises(ValidationError):
        PageSide(content=(item for item in ("x",)))  # pyright: ignore[reportArgumentType]


def test_the_ids_of_the_side_and_the_main_are_taken_by_the_page() -> None:
    with pytest.raises(MarkupError, match='Duplicate id "side"'):
        _body_of(htmx.div(id="side"), side=htmx.p("s"))
    with pytest.raises(MarkupError, match='Duplicate id "main"'):
        _body_of(htmx.div(id="main"), side=htmx.p("s"))


def test_the_stylesheet_lays_the_side_out_as_a_drawer_and_a_column() -> None:
    css = asset_text("paive", "base.css")
    for part in (
        "[data-page-menu]",
        "[data-page-side]:popover-open",
        "[data-page-side]::backdrop",
        "body:not([hidden]):has(> [data-page-side])",
        "body:not([hidden]) > [data-page-side][popover]",
    ):
        assert part in css


def test_a_no_script_text_belongs_to_the_guard_and_a_page_without_one_has_none() -> None:
    with pytest.raises(TypeError):
        page(request_of(), "T", no_script="x")  # pyright: ignore[reportCallIssue]

    with pytest.raises(TypeError):
        page(request_of(), "T", guarded=True)  # pyright: ignore[reportCallIssue]

    assert "x" in bytes(page(request_of(), "T", guard=Guard(no_script="x")).body).decode()
    assert "JavaScript is required" in bytes(page(request_of(), "T", guard=Guard()).body).decode()
    assert "<noscript>" not in bytes(page(request_of(), "T").body).decode()


def test_the_page_names_the_htmx_configuration_htmx_config() -> None:
    with pytest.raises(TypeError):
        page(request_of(), "T", htmx=HtmxLoading())  # pyright: ignore[reportCallIssue]

    with pytest.raises(TypeError):
        page_head("T", base="/", htmx=HtmxLoading())  # pyright: ignore[reportCallIssue]


def test_a_guard_refuses_a_blank_notice() -> None:
    for blank in ("", "  "):
        with pytest.raises(ValidationError):
            Guard(no_script=blank)


@pytest.mark.parametrize(
    ("branding", "meta", "expected"),
    [
        (Branding(icon="/brand.svg"), PageMeta(icon="/page.svg"), "/page.svg"),
        (Branding(icon="/brand.svg"), PageMeta(), "/brand.svg"),
        (Branding(), PageMeta(icon="/page.svg"), "/page.svg"),
        (Branding(), PageMeta(), "data:,"),
    ],
)
def test_the_icon_of_the_page_wins_over_the_one_of_the_branding(
    branding: Branding, meta: PageMeta | None, expected: str
) -> None:
    with ctx.updating(branding):
        head = render(page_head("T", base="/", meta=meta))

    assert head.count('rel="icon"') == 1
    assert f'<link rel="icon" href="{expected}">' in head
