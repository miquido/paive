import re
import subprocess
import sys
from collections.abc import Iterable, Mapping, MutableSet, Sequence
from typing import cast

import pytest
from haiway import ctx

from paive import Branding, Logo
from paive.branding import (
    DARK_MEDIA,
    FORCED_DARK_ROOT,
    SYSTEM_DARK_ROOT,
    THEME_DARK,
    THEME_LIGHT,
    TOKENS,
)
from paive.components import _text
from paive.components._base import Action, Tone
from paive.components._layout import MONO, VISUALLY_HIDDEN
from paive.components._text import (
    avatar,
    avatar_tint,
    divider,
    heading,
    image,
    initials,
    link,
    logo,
    tag,
    text,
)
from paive.markup import MarkupError, Style, Styles, render

HOSTILE = '"><script>alert(1)</script>'


def _luminance(color: str) -> float:
    channels = [int(color[index : index + 2], 16) / 255 for index in (1, 3, 5)]
    red, green, blue = (
        value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4
        for value in channels
    )
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def _contrast(foreground: str, background: str) -> float:
    lighter, darker = sorted((_luminance(foreground), _luminance(background)), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)


def _colors(scheme: int) -> Mapping[str, str]:
    return {name: values[scheme] or values[0] for name, values in TOKENS.items()}


def _mixed(front: str, back: str, share: float) -> str:
    # what ``color-mix(in srgb, front share%, back)`` is, as a hex colour
    channels = (
        round(
            int(front[index : index + 2], 16) * share
            + int(back[index : index + 2], 16) * (1 - share)
        )
        for index in (1, 3, 5)
    )
    return "#" + "".join(f"{channel:02x}" for channel in channels)


# the heading


def test_heading_has_its_level_and_the_size_of_it_by_default() -> None:
    assert render(heading("Title")) == "<h2>Title</h2>"
    assert render(heading("T", level=4, id="t")).startswith('<h4 id="t"')
    assert "class=" not in render(heading("Title", level=3))


def test_heading_size_is_independent_of_its_level() -> None:
    sizes = {
        render(heading("T", level=2, size=size)) for size in ("small", "medium", "large", "xlarge")
    }
    assert len(sizes) == 4
    assert all(html.startswith("<h2 class=") for html in sizes)


def test_heading_refuses_what_is_out_of_range() -> None:
    with pytest.raises(MarkupError):
        heading("T", level=cast(_text.Heading, 1))

    with pytest.raises(MarkupError, match="size"):
        heading("T", size=cast(_text.HeadingSize, "huge"))


# text


def test_text_is_a_paragraph_or_a_span() -> None:
    assert render(text("Hello")) == "<p>Hello</p>"
    assert render(text("Hello", inline=True)) == "<span>Hello</span>"


def test_text_takes_inline_content_and_escapes() -> None:
    assert "&lt;script&gt;" in render(text("a ", HOSTILE))


def test_every_option_of_text_changes_the_styles() -> None:
    plain = render(text("x"))
    for options in (
        {"size": "small"},
        {"size": "large"},
        {"tone": "muted"},
        {"tone": "success"},
        {"tone": "warning"},
        {"tone": "error"},
        {"tone": "accent"},
        {"weight": "medium"},
        {"weight": "bold"},
        {"mono": True},
        {"truncate": True},
    ):
        assert render(text("x", **options)) != plain, options  # pyright: ignore[reportArgumentType]


def test_truncated_inline_text_is_a_box_of_its_own() -> None:
    assert render(text("x", truncate=True, inline=True)) != render(text("x", truncate=True))
    sheet = _text.STYLES.stylesheet()
    assert "text-overflow:ellipsis" in sheet
    assert "min-width:0" in sheet


def test_text_refuses_unknown_options() -> None:
    for name, value in (("size", "huge"), ("tone", "pink"), ("weight", "heavy")):
        with pytest.raises(MarkupError):
            text("x", **{name: value})  # pyright: ignore[reportArgumentType]


@pytest.mark.parametrize("scheme", [0, 1], ids=["light", "dark"])
def test_the_tones_of_text_are_readable_on_the_page_and_the_surfaces(scheme: int) -> None:
    colors = _colors(scheme)
    used: MutableSet[str] = set()
    for style in _text._TEXT_TONES.values():  # pyright: ignore[reportPrivateUsage]
        if style is not None:
            used.update(re.findall(r"color:var\((--pv-[a-z-]+)\)", Styles.of(style).stylesheet()))

    assert used == {"--pv-muted", "--pv-ok", "--pv-warn", "--pv-bad", "--pv-accent"}
    for token in used | {"--pv-text"}:
        for surface in ("--pv-bg", "--pv-surface", "--pv-surface-2"):
            assert _contrast(colors[token], colors[surface]) >= 4.5, (token, surface)


# link


def test_a_link_is_an_anchor() -> None:
    assert render(link("Docs", href="/docs")) == '<a href="/docs">Docs</a>'


def test_an_external_link_opens_a_new_tab_safely_and_says_so() -> None:
    html = render(link("Docs", href="https://example.com/x", external=True))
    assert 'target="_blank"' in html
    assert 'rel="noopener noreferrer"' in html
    assert "(opens in a new tab)" in html
    assert VISUALLY_HIDDEN.name in html
    # the icon is decoration
    assert 'aria-hidden="true"' in html
    assert "<svg" in html


def test_the_text_of_an_external_link_is_the_applications() -> None:
    html = render(
        link("Docs", href="https://example.com", external=True, new_tab_text="(nowa karta)")
    )
    assert "(nowa karta)" in html
    assert "new tab" not in html


def test_a_link_which_stays_in_the_tab_reads_no_texts(monkeypatch: pytest.MonkeyPatch) -> None:
    def refused(_: object) -> None:
        raise AssertionError("the texts are read only for the text of a new tab")

    monkeypatch.setattr(_text, "state_of", refused)
    assert render(link("x", href="/y")) == '<a href="/y">x</a>'


def test_a_link_follows_the_url_policy() -> None:
    with pytest.raises(MarkupError):
        link("x", href="javascript:alert(1)")

    with pytest.raises(MarkupError):
        link("x", href="javascript:alert(1)", external=True)


def test_an_external_link_needs_a_text_for_the_new_tab() -> None:
    with pytest.raises(MarkupError, match="new tab"):
        link("x", href="https://example.com", external=True, new_tab_text=" ")


# divider


def test_a_divider_without_a_label_is_a_rule() -> None:
    html = render(divider())
    assert html.startswith("<hr ")
    assert "role=" not in html


def test_a_labelled_divider_is_a_separator_named_by_its_label() -> None:
    html = render(divider("or"))
    assert html.startswith('<div role="separator" aria-label="or"')
    assert ">or</div>" in html


def test_a_divider_refuses_an_empty_label() -> None:
    with pytest.raises(MarkupError, match="label"):
        divider("  ")


# tag


def test_a_tag_is_a_chip() -> None:
    html = render(tag("python"))
    assert html.startswith("<span ")
    assert "python" in html
    assert "<button" not in html


def test_the_tones_of_a_tag_differ() -> None:
    tones: Sequence[Tone] = ("info", "success", "warning", "error")
    assert len({render(tag("x", tone=tone)) for tone in tones}) == 4
    with pytest.raises(MarkupError):
        tag("x", tone=cast(Tone, "pink"))


def test_a_removable_tag_has_a_button_named_by_the_text() -> None:
    html = render(tag("python", remove=Action(endpoint="tags/1", method="delete")))
    assert 'aria-label="Remove python"' in html
    assert 'title="Remove python"' in html
    assert 'hx-delete="tags/1"' in html
    assert 'hx-sync="this:drop"' in html
    assert 'type="button"' in html


def test_a_removable_tag_can_remove_its_target_by_the_delete_swap() -> None:
    html = render(
        tag(
            "python",
            remove=Action(endpoint="tags/1", method="delete", target="closest span", swap="delete"),
        )
    )
    assert 'hx-delete="tags/1" hx-target="closest span" hx-swap="delete"' in html


def test_the_tones_of_text_and_tags_are_those_of_tone() -> None:
    sheet = _text.STYLES.stylesheet().replace(": ", ":")
    for color in ("var(--pv-ok)", "var(--pv-warn)", "var(--pv-bad)"):
        assert f"color:{color}" in sheet
    assert render(text("x", tone="info")) == render(text("x"))
    with pytest.raises(MarkupError):
        text("x", tone="good")  # pyright: ignore[reportArgumentType]


def test_the_remove_label_is_the_applications() -> None:
    html = render(tag("python", remove=Action(endpoint="t", method="post"), remove_label="Usuń"))
    assert 'aria-label="Usuń python"' in html


def test_a_tag_of_a_node_is_removed_by_the_label_alone() -> None:
    html = render(
        tag(
            text("x", inline=True),
            remove=Action(endpoint="t", method="post"),
            remove_label="Remove x",
        )
    )
    assert 'aria-label="Remove x"' in html


def test_the_remove_label_is_escaped_and_must_not_be_empty() -> None:
    html = render(tag(HOSTILE, remove=Action(endpoint="t", method="post")))
    assert "<script>" not in html
    with pytest.raises(MarkupError, match="needs a name"):
        tag("x", remove=Action(endpoint="t", method="post"), remove_label=" ")


def test_the_remove_button_is_a_target_of_24_pixels() -> None:
    assert "min-width:24px;min-height:24px" in _text.STYLES.stylesheet()


# avatar


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Ada Lovelace", "AL"),
        ("ada", "A"),
        ("  grace   brewster  murray hopper ", "GH"),
        ("ŁUKASZ żółw", "ŁŻ"),
        ("émile zola", "ÉZ"),
        ("(Bob) @alice", "BA"),
        ("😀 Bob", "😀B"),
        ("👩‍💻", "👩"),
        ("école", "É"),
        ("...", "."),
        ("ß", "SS"),
    ],
)
def test_initials(name: str, expected: str) -> None:
    assert initials(name) == expected


@pytest.mark.parametrize("name", ["", "   ", "\n\t"])
def test_a_name_without_letters_is_refused(name: str) -> None:
    with pytest.raises(MarkupError, match="name"):
        avatar(name)

    with pytest.raises(MarkupError):
        initials(name)


def test_initials_avatar_is_an_image_named_by_the_name() -> None:
    html = render(avatar("Ada Lovelace"))
    assert html.startswith('<span role="img" aria-label="Ada Lovelace"')
    assert ">AL</span>" in html


def test_a_decorative_avatar_is_hidden() -> None:
    html = render(avatar("Ada Lovelace", decorative=True))
    assert 'aria-hidden="true"' in html
    assert "role=" not in html
    assert "aria-label" not in html


def test_an_avatar_with_an_image_is_lazy_and_sized() -> None:
    html = render(avatar("Ada", image="/a.png", size="large"))
    assert html.startswith('<img src="/a.png" alt="Ada"')
    assert 'width="52" height="52"' in html
    assert 'loading="lazy"' in html
    assert 'decoding="async"' in html
    assert "aria-hidden" not in html


def test_a_decorative_image_avatar_has_an_empty_alt_and_is_hidden() -> None:
    html = render(avatar("Ada", image="/a.png", decorative=True))
    assert 'alt=""' in html
    assert 'aria-hidden="true"' in html


def test_an_avatar_image_follows_the_url_policy_and_the_size_is_checked() -> None:
    with pytest.raises(MarkupError):
        avatar("Ada", image="javascript:alert(1)")

    with pytest.raises(MarkupError, match="size"):
        avatar("Ada", size=cast(_text.AvatarSize, "huge"))


def test_the_name_of_an_avatar_is_escaped() -> None:
    assert "<script>" not in render(avatar(HOSTILE))
    assert "<script>" not in render(avatar("Ada", image="/a.png"))


def test_the_tint_follows_the_name_and_not_the_case() -> None:
    assert avatar_tint("Ada Lovelace") == avatar_tint("  ada lovelace")
    assert 0 <= avatar_tint("x") < 6
    assert len({avatar_tint(f"person {number}") for number in range(60)}) == 6


def test_the_tint_is_the_same_in_every_process() -> None:
    # the hash of a string in Python is random per process: this one is not
    code = (
        "from paive.components._text import avatar_tint as t; print(t('Ada Lovelace'), t('Zażółć'))"
    )
    outputs = {
        subprocess.run(
            [sys.executable, "-c", code],
            check=True,
            capture_output=True,
            text=True,
            env={"PYTHONHASHSEED": seed, "PATH": ""},
        ).stdout
        for seed in ("1", "2", "random")
    }
    assert len(outputs) == 1
    assert outputs == {f"{avatar_tint('Ada Lovelace')} {avatar_tint('Zażółć')}\n"}


@pytest.mark.parametrize("scheme", [0, 1], ids=["light", "dark"])
def test_the_initials_are_readable_on_every_tint(scheme: int) -> None:
    colors = _colors(scheme)
    for number in range(1, 7):
        tint = _mixed(
            colors[f"--pv-chart-{number}"],
            colors["--pv-surface"],
            _text._AVATAR_TINT / 100,  # pyright: ignore[reportPrivateUsage]
        )
        assert _contrast(colors["--pv-text"], tint) >= 4.5, (number, tint)


def test_the_tints_of_the_avatar_are_the_chart_tokens() -> None:
    sheet = Styles.of(*_text._AVATAR_TINTS).stylesheet()  # pyright: ignore[reportPrivateUsage]
    for number in range(1, 7):
        assert f"var(--pv-chart-{number})" in sheet


# image


def test_an_image_has_its_alt_and_loads_lazily() -> None:
    html = render(image("/a.png", "A cat"))
    assert html.startswith('<img src="/a.png" alt="A cat"')
    assert 'loading="lazy"' in html
    assert 'decoding="async"' in html


def test_an_empty_alt_makes_a_decorative_image() -> None:
    assert 'alt=""' in render(image("/a.png", ""))


def test_an_image_can_reserve_its_space_and_load_at_once() -> None:
    html = render(image("/a.png", "x", width=640, height=480, lazy=False))
    assert 'width="640"' in html
    assert 'height="480"' in html
    assert 'loading="eager"' in html


@pytest.mark.parametrize("size", [0, -1])
def test_an_image_refuses_a_size_which_is_not_positive(size: int) -> None:
    with pytest.raises(MarkupError, match="width"):
        image("/a.png", "x", width=size)

    with pytest.raises(MarkupError, match="height"):
        image("/a.png", "x", height=size)


def test_the_shape_of_an_image_is_styled() -> None:
    plain = render(image("/a.png", "x"))
    variants = {
        render(image("/a.png", "x", **options))  # pyright: ignore[reportArgumentType]
        for options in (
            {"ratio": "square"},
            {"ratio": "video"},
            {"ratio": "wide"},
            {"fit": "contain"},
            {"rounded": True},
        )
    }
    assert plain not in variants
    assert len(variants) == 5
    assert "aspect-ratio:16 / 9" in _text.STYLES.stylesheet()


def test_an_image_refuses_unknown_options_and_unsafe_addresses() -> None:
    with pytest.raises(MarkupError):
        image("/a.png", "x", ratio=cast(_text.ImageRatio, "tall"))

    with pytest.raises(MarkupError):
        image("/a.png", "x", fit=cast(_text.ImageFit, "fill"))

    with pytest.raises(MarkupError):
        image("javascript:alert(1)", "x")


def test_the_alt_of_an_image_is_escaped() -> None:
    assert "<script>" not in render(image("/a.png", HOSTILE))


# styles


def _styles_of(module: object) -> Iterable[Style]:
    for value in vars(module).values():
        if isinstance(value, Style):
            yield value

        elif isinstance(value, Mapping):
            yield from (
                style
                for style in cast(Mapping[object, object], value).values()
                if isinstance(style, Style)
            )

        elif isinstance(value, tuple):
            yield from (
                style for style in cast(Sequence[object], value) if isinstance(style, Style)
            )


def test_every_style_of_the_module_is_declared() -> None:
    defined = {
        style.name
        for style in _styles_of(_text)
        if style.name not in {VISUALLY_HIDDEN.name, MONO.name}
    }
    declared = {style.name for style in _text.STYLES.styles}
    assert defined <= declared


def test_a_link_takes_its_label_by_position_and_the_rest_by_keyword() -> None:
    from paive.components._text import link
    from paive.markup import render

    assert render(link("Docs", href="/docs")) == '<a href="/docs">Docs</a>'
    with pytest.raises(TypeError):
        link("Docs", "/docs")  # pyright: ignore[reportCallIssue]


def test_a_removable_tag_names_its_action() -> None:
    from paive.components._text import tag
    from paive.markup import render

    html = render(tag("x", remove=Action(endpoint="/t", method="delete")))
    assert 'hx-delete="/t"' in html


# logo

_LOGO = Logo(src="/logo.svg", alt="Acme", size=(120, 32))
_LOGO_WITH_DARK = Logo(src="/logo.svg", alt="Acme", dark_src="/logo-dark.svg", size=(120, 32))


def _logo_html(branding: Branding, /, **options: object) -> str:
    with ctx.updating(branding):
        return render(logo(**options))  # pyright: ignore[reportArgumentType]


def test_a_logo_renders_nothing_where_the_branding_has_none() -> None:
    assert _logo_html(Branding()) == ""
    assert _logo_html(Branding(), href="/", size="large", id="brand") == ""


def test_a_logo_is_an_image_with_its_alt_and_size_loaded_at_once() -> None:
    html = _logo_html(Branding(logo=_LOGO))
    assert html.count("<img") == 1
    assert 'src="/logo.svg" alt="Acme" width="120" height="32" decoding="async"' in html
    assert "loading=" not in html
    assert "<a " not in html
    # without a size the image carries none, the page reserves nothing
    bare = _logo_html(Branding(logo=Logo(src="/l.svg", alt="A")))
    assert "width=" not in bare
    assert "height=" not in bare


def test_a_logo_of_one_image_is_shown_in_every_scheme() -> None:
    html = _logo_html(Branding(logo=_LOGO))
    only = next(
        style for style in _text.STYLES.styles if style.name in html and "block" in style.css
    )
    assert "none" not in only.css


def test_a_logo_with_a_dark_image_shows_one_per_scheme_by_the_rules_of_the_tokens() -> None:
    html = _logo_html(Branding(logo=_LOGO_WITH_DARK))
    assert html.count("<img") == 2
    assert html.count('alt="Acme"') == 2
    assert 'src="/logo.svg"' in html
    assert 'src="/logo-dark.svg"' in html
    light, dark = (
        style
        for style in _text.STYLES.styles
        if style in (_text._LOGO_LIGHT, _text._LOGO_DARK)  # pyright: ignore[reportPrivateUsage]
    )
    # the hidden one is display: none - assistive technology skips it
    assert light.css.startswith(f".{light.name}{{display:block;")
    assert dark.css.startswith(f".{dark.name}{{display:none;")
    # one owner of "which scheme is active": the selectors and the media condition of
    # ``branding.py``, which the stylesheet of the tokens is written by as well
    sheet = Branding().stylesheet()
    assert f"@media {DARK_MEDIA} {{\n{SYSTEM_DARK_ROOT} {{" in sheet
    assert f"\n{FORCED_DARK_ROOT} {{" in sheet
    for style, shown in ((light, "none"), (dark, "block")):
        assert (
            f"@media {DARK_MEDIA}{{.{style.name}:not(:root{THEME_LIGHT} *){{display:{shown}}}}}"
        ) in style.css
        assert f".{style.name}:is(:root{THEME_DARK} *){{display:{shown}}}" in style.css


def test_a_logo_with_an_address_is_a_link_named_by_its_alt_alone() -> None:
    for branding in (Branding(logo=_LOGO), Branding(logo=_LOGO_WITH_DARK)):
        html = _logo_html(branding, href="/home")
        assert html.startswith('<a href="/home" class="')
        assert html.endswith("</a>")
        assert html.count("<a ") == 1
        # the link holds images and no text, so its name is the alt
        assert re.sub(r"<[^>]*>", "", html) == ""


def test_a_logo_takes_an_id_on_its_outermost_element() -> None:
    assert ' id="brand"' in _logo_html(Branding(logo=_LOGO), id="brand")
    assert _logo_html(Branding(logo=_LOGO), id="brand").count("id=") == 1
    assert _logo_html(Branding(logo=_LOGO_WITH_DARK), id="brand").startswith('<span id="brand"')
    assert _logo_html(Branding(logo=_LOGO), href="/", id="brand").startswith(
        '<a href="/" id="brand"'
    )
    with pytest.raises(MarkupError, match="Logo id"):
        _logo_html(Branding(logo=_LOGO), id="a b")


def test_a_logo_has_the_size_it_is_asked_for_and_refuses_another() -> None:
    sizes = {
        size: _logo_html(Branding(logo=_LOGO), size=size) for size in ("small", "medium", "large")
    }
    assert len(set(sizes.values())) == 3
    with pytest.raises(MarkupError, match="logo size"):
        _logo_html(Branding(logo=_LOGO), size="huge")


def test_the_logo_is_refused_a_link_which_is_not_one() -> None:
    with pytest.raises(MarkupError):
        _logo_html(Branding(logo=_LOGO), href="javascript:alert(1)")
