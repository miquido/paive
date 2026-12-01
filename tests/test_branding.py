from collections.abc import Mapping
from typing import get_args

import pytest
from haiway import ValidationError

from paive import Branding, Logo
from paive.branding import TOKENS, Token


@pytest.mark.parametrize(
    "variables",
    [{"--pv-bg": "red; } body { display: none"}, {"--pv-bg": "url(https://evil)"}],
)
def test_branding_rejects_unsafe_values(variables: Mapping[str, str]) -> None:
    with pytest.raises(Exception, match="CSS variable"):
        Branding(variables=variables)  # pyright: ignore[reportArgumentType]


@pytest.mark.parametrize("name", ["--x", "color", "--pv-", "--pv-bg; } body {"])
def test_branding_accepts_only_design_tokens(name: str) -> None:
    with pytest.raises(Exception, match="expected literal values"):
        Branding(variables={name: "red"})  # pyright: ignore[reportArgumentType]


def test_branding_overrides_apply_in_every_scheme() -> None:
    sheet = Branding(variables={"--pv-accent": "red"}, dark_variables={"--pv-accent": "blue"})
    light, _, dark = sheet.stylesheet().partition("@media")
    assert "--pv-accent: red;" in light
    assert "--pv-accent: blue;" in dark
    assert "--pv-accent: red;" not in dark


def test_the_token_type_names_the_tokens_of_the_table() -> None:
    assert set(get_args(Token.__value__)) == set(TOKENS)


def test_branding_has_no_token_of_a_shell() -> None:
    assert "--pv-nav-w" not in Branding().stylesheet()


def test_a_dark_override_of_a_token_without_a_dark_value_is_kept() -> None:
    sheet = Branding(dark_variables={"--pv-font": "Georgia, serif", "--pv-radius": "0"})
    light, _, dark = sheet.stylesheet().partition("@media")
    assert "--pv-font: Georgia" not in light
    assert dark.count("--pv-font: Georgia, serif;") == 2  # for the system preference and data-theme
    assert dark.count("--pv-radius: 0;") == 2
    assert "--pv-gap" not in dark  # not given, so not repeated in the dark scheme


def test_a_light_override_alone_does_not_add_tokens_to_the_dark_scheme() -> None:
    _, _, dark = Branding(variables={"--pv-font": "Georgia"}).stylesheet().partition("@media")
    assert "--pv-font" not in dark


def _luminance(color: str) -> float:
    # relative luminance of an sRGB color, WCAG 2.x
    channels = [int(color[index : index + 2], 16) / 255 for index in (1, 3, 5)]
    red, green, blue = (
        value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4
        for value in channels
    )
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def _contrast(foreground: str, background: str) -> float:
    lighter, darker = sorted((_luminance(foreground), _luminance(background)), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)


def _scheme_values(scheme: int) -> Mapping[str, str]:
    # a token without a dark value holds the light one there as well
    return {name: values[scheme] or values[0] for name, values in TOKENS.items()}


@pytest.mark.parametrize("scheme", [0, 1], ids=["light", "dark"])
def test_text_tokens_are_readable_on_the_surfaces(scheme: int) -> None:
    colors = _scheme_values(scheme)
    failing = [
        (text, surface, round(_contrast(colors[text], colors[surface]), 2))
        for text in ("--pv-text", "--pv-muted", "--pv-accent", "--pv-ok", "--pv-warn", "--pv-bad")
        for surface in ("--pv-bg", "--pv-surface", "--pv-surface-2")
        if _contrast(colors[text], colors[surface]) < 4.5
    ]
    failing += [
        (text, surface, round(_contrast(colors[text], colors[surface]), 2))
        for text, surface in (
            ("--pv-accent", "--pv-accent-soft"),
            ("--pv-accent-text", "--pv-accent"),
        )
        if _contrast(colors[text], colors[surface]) < 4.5
    ]
    assert not failing


@pytest.mark.parametrize("scheme", [0, 1], ids=["light", "dark"])
def test_the_border_of_controls_is_visible_on_the_surfaces(scheme: int) -> None:
    colors = _scheme_values(scheme)
    for surface in ("--pv-bg", "--pv-surface"):
        assert _contrast(colors["--pv-border-strong"], colors[surface]) >= 3


CHART_TOKENS = tuple(f"--pv-chart-{number}" for number in range(1, 7))


@pytest.mark.parametrize("scheme", [0, 1], ids=["light", "dark"])
def test_the_chart_palette_is_visible_on_the_surfaces(scheme: int) -> None:
    colors = _scheme_values(scheme)
    assert set(CHART_TOKENS) <= set(TOKENS)
    assert len({colors[token] for token in CHART_TOKENS}) == len(CHART_TOKENS)
    for token in CHART_TOKENS:
        for surface in ("--pv-bg", "--pv-surface", "--pv-surface-2"):
            assert _contrast(colors[token], colors[surface]) >= 3, (token, surface)


@pytest.mark.parametrize("scheme", [0, 1], ids=["light", "dark"])
def test_neighbouring_chart_colours_differ_in_luminance_for_grayscale(scheme: int) -> None:
    # bars of a stack and slices of a ring touch their neighbours, the last the first: dark and
    # light alternate, at a ratio of the luminances of 1.7 or more (the actual ones are 2.1+)
    colors = _scheme_values(scheme)
    values = [colors[token] for token in CHART_TOKENS]
    for index, color in enumerate(values):
        following = values[(index + 1) % len(values)]
        assert _contrast(color, following) >= 1.7, (index, color, following)


def test_the_base_font_size_is_relative_to_the_one_of_the_browser() -> None:
    # a length in px would ignore the font size a user chose in their browser
    assert TOKENS["--pv-size"][0] == "93.75%"


def test_a_logo_needs_its_name_and_an_address_of_an_image() -> None:
    logo = Logo(src="/logo.svg", alt="Acme", dark_src="https://cdn.example/dark.svg")
    assert logo.size is None
    for alt in ("", "   "):
        with pytest.raises(ValidationError, match="alt of a logo"):
            Logo(src="/logo.svg", alt=alt)

    # the policy of images: https and relative, no http, no script
    for src in ("http://example.com/a.png", "javascript:alert(1)", "//example.com/a.png", "a b"):
        with pytest.raises(ValidationError):
            Logo(src=src, alt="Acme")

        with pytest.raises(ValidationError):
            Logo(src="/logo.svg", alt="Acme", dark_src=src)


def test_the_size_of_a_logo_is_a_positive_width_and_height_or_none() -> None:
    logo = Logo(src="/l.svg", alt="A", size=(120, 32))
    assert logo.size == (120, 32)
    # one side alone cannot be said, also by updating a logo
    assert logo.updating(size=(10, 20)).size == (10, 20)
    for size in ((0, 32), (120, -1), (0, 0)):
        with pytest.raises(ValidationError, match="positive width and height"):
            Logo(src="/l.svg", alt="A", size=size)

        with pytest.raises(ValidationError, match="positive width and height"):
            logo.updating(size=size)


def test_branding_checks_the_icon_as_the_icon_of_a_page_is() -> None:
    assert Branding(icon="/favicon.svg").icon == "/favicon.svg"
    assert Branding(icon="http://example.com/i.ico").icon == "http://example.com/i.ico"
    assert Branding().icon is None
    assert Branding().logo is None
    for icon in ("javascript:alert(1)", "//example.com/i.ico", "/a b"):
        with pytest.raises(ValidationError):
            Branding(icon=icon)


def test_the_logo_and_the_icon_are_no_part_of_the_stylesheet() -> None:
    plain = Branding().stylesheet()
    assert Branding(icon="/i.svg", logo=Logo(src="/l.svg", alt="A")).stylesheet() == plain
