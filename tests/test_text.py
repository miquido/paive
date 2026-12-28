import re
import subprocess
import sys
from collections.abc import Mapping, MutableSet, Sequence
from typing import cast

import pytest
from haiway import ctx

from paive import Branding, Logo, ui
from paive.branding import (
    DARK_MEDIA,
    FORCED_DARK_ROOT,
    SYSTEM_DARK_ROOT,
    THEME_DARK,
    THEME_LIGHT,
    TOKENS,
)
from paive.components import PROSE, _text
from paive.components._base import STATE_MOTION, TONE_TEXT, TONES, Action, Size, Tone, picked
from paive.components._base import STYLES as TONE_STYLES
from paive.components._layout import MONO, VISUALLY_HIDDEN
from paive.components._text import (
    avatar,
    avatar_group,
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
from paive.markup import MarkupError, Styles, render
from tests._helpers import compact, contrast, styles_of
from tests._mixes import resolved

HOSTILE = '"><script>alert(1)</script>'


def _colors(scheme: int) -> Mapping[str, str]:
    return {name: values[scheme] or values[0] for name, values in TOKENS.items()}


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
    surface = colors["--pv-surface"]
    tones = _text._TEXT_TONES  # pyright: ignore[reportPrivateUsage]
    plain = ("muted", "accent")
    used: MutableSet[str] = set()
    for tone in plain:
        style = tones[tone]
        assert style is not None
        used.update(re.findall(r"color:var\((--pv-[a-z-]+)\)", Styles.of(style).stylesheet()))

    assert used == {"--pv-muted", "--pv-accent-fg"}
    # the promise of the tokens: these on the page and the surfaces
    for token in used | {"--pv-text"}:
        for ground in ("--pv-bg", "--pv-surface", "--pv-surface-2"):
            assert contrast(colors[token], colors[ground]) >= 4.5, (token, ground)

    # the colours of the tones are the text of their tints: readable on the page, the surfaces, the
    # tint of the tone and ``--pv-accent-soft`` - a text in a selected or a current row of a table
    for tone, (_, paint) in TONES.items():
        if paint is None:
            continue

        style = tones[tone]
        assert style is not None
        assert f"color:{paint.text}" in compact(Styles.of(style))
        foreground = resolved(paint.text, colors, surface)
        for ground in ("var(--pv-bg)", "var(--pv-surface)", "var(--pv-surface-2)", paint.soft):
            assert contrast(foreground, resolved(ground, colors, surface)) >= 4.5, (tone, ground)

        selected = resolved("var(--pv-accent-soft)", colors, surface)
        assert contrast(foreground, selected) >= 4.5, tone


# code, keys and hidden text


def _declarations(css: str, selector: str, /) -> str:
    found = re.search(rf"\.pv-[0-9a-f]+{re.escape(selector)}\{{([^}}]*)\}}", css)
    assert found is not None, selector
    return found[1]


def test_code_is_a_code_element_written_as_given_and_escaped() -> None:
    html = render(ui.code(' <b> "x" '))
    assert html.startswith('<code class="pv-')
    assert "> &lt;b&gt; &quot;x&quot; </code>" in html


def test_code_looks_as_a_span_of_code_of_markdown_does() -> None:
    own = re.search(r'class="(pv-[0-9a-f]+)"', render(ui.code("x")))
    assert own is not None
    found = re.search(rf"\.{own[1]}\{{([^}}]*)\}}", compact(_text.STYLES))
    assert found is not None
    assert found[1] == _declarations(PROSE.css, " code")


@pytest.mark.parametrize("blank", ["", "  ", "\n"])
def test_code_and_keys_refuse_a_blank_text(blank: str) -> None:
    with pytest.raises(MarkupError, match="piece of code"):
        ui.code(blank)

    with pytest.raises(MarkupError, match="key combination"):
        ui.kbd(blank)


@pytest.mark.parametrize(
    ("keys", "written"),
    [
        ("Q", "<span><kbd>Q</kbd></span>"),
        ("Control+E", "<span><kbd>Control</kbd>+<kbd>E</kbd></span>"),
        ("Control++", "<span><kbd>Control</kbd>+<kbd>+</kbd></span>"),
        ("+", "<span><kbd>+</kbd></span>"),
        ("Control+Shift+?", "<span><kbd>Control</kbd>+<kbd>Shift</kbd>+<kbd>?</kbd></span>"),
        (
            " Control+K \n Meta+K ",
            "<span><kbd>Control</kbd>+<kbd>K</kbd></span> "
            "<span><kbd>Meta</kbd>+<kbd>K</kbd></span>",
        ),
        # no character of a key is lost, however it is written
        ("Control+", "<span><kbd>Control+</kbd></span>"),
        ("++", "<span><kbd>++</kbd></span>"),
        ("<+&", "<span><kbd>&lt;</kbd>+<kbd>&amp;</kbd></span>"),
    ],
)
def test_keys_are_a_kbd_each_in_a_span_of_their_combination(keys: str, written: str) -> None:
    html = render(ui.kbd(keys))
    assert re.fullmatch(
        rf'<span dir="ltr" class="pv-[0-9a-f]+">{re.escape(written)}</span>', html
    ), html


def test_a_key_is_a_small_box_of_the_tokens_within_the_line_of_the_text() -> None:
    declarations = _declarations(compact(_text.STYLES), " > span > kbd")
    for declaration in (
        "font-family:var(--pv-mono)",
        "font-size:0.75rem",
        "line-height:calc(16 / 12)",
        "display:inline-block",
        "min-width:1.25rem",
        "text-align:center",
        "padding:0 0.25rem",
        "border:1px solid var(--pv-border)",
        "border-radius:var(--pv-radius-sm)",
        "background:var(--pv-surface-2)",
        "color:var(--pv-text)",
    ):
        assert declaration in declarations


@pytest.mark.parametrize("scheme", [0, 1], ids=["light", "dark"])
def test_the_text_of_a_key_is_readable_on_its_box(scheme: int) -> None:
    colors = _colors(scheme)
    assert contrast(colors["--pv-text"], colors["--pv-surface-2"]) >= 4.5


def test_visually_hidden_content_is_a_span_with_the_shared_style() -> None:
    html = render(ui.visually_hidden("<a> ", ui.code("x")))
    assert html.startswith(f'<span class="{VISUALLY_HIDDEN.name}">&lt;a&gt; <code ')
    assert html.endswith("x</code></span>")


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


def test_a_tag_remove_button_moves_as_a_state_and_the_corners_are_the_scale() -> None:
    remove = _text._TAG_REMOVE.css.replace(": ", ":")  # pyright: ignore[reportPrivateUsage]
    assert f"transition:{STATE_MOTION}" in remove
    for style in (_text._TAG, _text._TAG_REMOVE):  # pyright: ignore[reportPrivateUsage]
        assert "border-radius:var(--pv-radius-sm)" in style.css.replace(": ", ":")
        assert "border-radius:0.25rem" not in style.css.replace(": ", ":")


def test_a_removable_tag_can_remove_its_target_by_the_delete_swap() -> None:
    html = render(
        tag(
            "python",
            remove=Action(endpoint="tags/1", method="delete", target="closest span", swap="delete"),
        )
    )
    assert 'hx-delete="tags/1" hx-target="closest span" hx-swap="delete"' in html


def test_the_tones_of_text_and_tags_are_those_of_tone() -> None:
    # declared once, with the looks of the tones
    sheet = compact(TONE_STYLES)
    for tone, (_, paint) in TONES.items():
        if paint is not None:
            (style,) = picked(TONE_TEXT, tone, "tone")
            assert f".{style.name}{{color:{paint.text}}}" in sheet
            assert style.name in render(text("x", tone=tone))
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
        avatar("Ada", size=cast(Size, "huge"))


def test_the_name_of_an_avatar_is_escaped() -> None:
    assert "<script>" not in render(avatar(HOSTILE))
    assert "<script>" not in render(avatar("Ada", image="/a.png"))


def test_the_tint_follows_the_name_and_not_the_case() -> None:
    assert avatar_tint("Ada Lovelace") == avatar_tint("  ada lovelace")
    assert 0 <= avatar_tint("x") < 4
    assert len({avatar_tint(f"person {number}") for number in range(60)}) == 4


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
    for number, style in enumerate(_text._AVATAR_TINTS):  # pyright: ignore[reportPrivateUsage]
        sheet = compact(Styles.of(style))
        found = re.search(r"\{color:(?P<text>.+);background:(?P<ground>var\(--[\w-]+\))\}", sheet)
        assert found is not None, number
        ground = resolved(found["ground"], colors, colors["--pv-surface"])
        assert contrast(resolved(found["text"], colors, ground), ground) >= 4.5, (number, ground)


def test_the_tints_of_the_avatar_are_four_pairs_and_it_has_no_border() -> None:
    tints = _text._AVATAR_TINTS  # pyright: ignore[reportPrivateUsage]
    assert len(tints) == 4
    sheet = Styles.of(*tints).stylesheet()
    for token in ("--pv-accent-soft", "--pv-avatar-soft", "--pv-ok-soft", "--pv-warn-soft"):
        assert f"background:var({token})" in compact(Styles.of(*tints))
    assert "--pv-chart" not in sheet
    declarations = compact(Styles.of(_text._AVATAR, *tints))  # pyright: ignore[reportPrivateUsage]
    assert re.search(r"[{;]border(-width|-style|-color)?:", declarations) is None


def test_an_avatar_group_is_a_named_group_of_the_avatars_which_keep_their_names() -> None:
    html = render(avatar_group(avatar("Ada Lovelace"), avatar("Grace Hopper"), label="Reviewers"))
    assert html.startswith('<div role="group" aria-label="Reviewers" class="')
    assert _text._AVATAR_GROUP.name in html  # pyright: ignore[reportPrivateUsage]
    assert 'role="img" aria-label="Ada Lovelace"' in html
    assert 'role="img" aria-label="Grace Hopper"' in html
    assert html.index("Ada Lovelace") < html.index("Grace Hopper")
    assert render(avatar_group(avatar("A"), label="L", id="team")).startswith('<div id="team"')


def test_an_avatar_group_refuses_no_avatars_a_blank_label_and_escapes() -> None:
    with pytest.raises(MarkupError, match="at least one avatar"):
        avatar_group(label="Reviewers")

    with pytest.raises(MarkupError, match="needs a name"):
        avatar_group(avatar("A"), label=" ")

    assert "<script>" not in render(avatar_group(avatar("A"), label=HOSTILE))


def test_the_avatars_of_a_group_overlap_by_half_a_rem_ringed_in_the_surface() -> None:
    css = compact(Styles.of(_text._AVATAR_GROUP))  # pyright: ignore[reportPrivateUsage]
    assert re.search(r" > \*\{box-shadow:0 0 0 2px var\(--pv-surface\)\}", css)
    # every avatar but the first: the first keeps its place at the start of the row
    assert re.search(r" > \* \+ \*\{margin-inline-start:-0\.5rem\}", css)
    assert _text._AVATAR_GROUP in _text.STYLES.styles  # pyright: ignore[reportPrivateUsage]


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


def test_every_style_of_the_module_is_declared() -> None:
    defined = {
        style.name
        for style in styles_of(_text)
        if style.name not in {VISUALLY_HIDDEN.name, MONO.name} and style not in TONE_STYLES.styles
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
