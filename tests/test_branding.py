import re
from collections.abc import Mapping
from pathlib import Path
from typing import get_args

import pytest
from haiway import ValidationError

from paive import Branding, LightDark, Logo
from paive.branding import TOKENS, Token
from tests._helpers import contrast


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


def _schemes(branding: Branding) -> tuple[str, str, str]:
    # the light block, then the dark one for the system preference and the one for data-theme
    light, _, dark = branding.stylesheet().partition("@media")
    system, _, forced = dark.partition("}\n}\n")
    assert light.startswith(":root {")
    assert ":root:not(" in system
    assert ":root[data-theme" in forced
    return light, system, forced


def test_a_text_override_applies_in_every_scheme() -> None:
    light, system, forced = _schemes(Branding(variables={"--pv-accent": " red "}))
    assert "--pv-accent: red;" in light
    for dark in (system, forced):
        assert "--pv-accent: red;" in dark
        assert TOKENS["--pv-accent"][1] not in dark  # instead of the dark default


def test_a_light_dark_override_gives_each_scheme_its_value() -> None:
    accent = LightDark(light="red", dark="blue")
    light, system, forced = _schemes(Branding(variables={"--pv-accent": accent}))
    assert "--pv-accent: red;" in light
    assert "--pv-accent: blue;" not in light
    for dark in (system, forced):
        assert "--pv-accent: blue;" in dark
        assert "--pv-accent: red;" not in dark


def test_a_light_dark_override_of_a_token_without_a_dark_value_is_written_in_both() -> None:
    font = LightDark(light="Georgia, serif", dark="Verdana, sans-serif")
    radius = LightDark(light="2px", dark="0")
    light, system, forced = _schemes(Branding(variables={"--pv-font": font, "--pv-radius": radius}))
    assert "--pv-font: Georgia, serif;" in light
    assert "--pv-radius: 2px;" in light
    assert "Verdana" not in light
    for dark in (system, forced):
        assert "--pv-font: Verdana, sans-serif;" in dark
        assert "--pv-radius: 0;" in dark
        assert "--pv-gap" not in dark  # not given, so not repeated in the dark scheme


def test_the_values_of_a_light_dark_are_checked_and_kept_as_checked() -> None:
    assert LightDark(light=" red ", dark="\tblue\n") == LightDark(light="red", dark="blue")
    for unsafe in ("red; } body { display: none", "url(https://evil)", "", "  "):
        with pytest.raises(ValidationError, match="Invalid CSS value"):
            LightDark(light=unsafe, dark="blue")

        with pytest.raises(ValidationError, match="Invalid CSS value"):
            LightDark(light="red", dark=unsafe)


def test_a_light_dark_needs_both_values() -> None:
    with pytest.raises(ValidationError):
        LightDark(light="red")  # pyright: ignore[reportCallIssue]

    with pytest.raises(ValidationError):
        LightDark(dark="red")  # pyright: ignore[reportCallIssue]


def test_branding_has_no_dark_variables() -> None:
    # replaced by a LightDark value in variables
    with pytest.raises(TypeError, match="dark_variables"):
        Branding(dark_variables={"--pv-accent": "blue"})  # pyright: ignore[reportCallIssue]


def test_the_token_type_names_the_tokens_of_the_table() -> None:
    assert set(get_args(Token.__value__)) == set(TOKENS)


def test_branding_has_no_token_of_a_shell() -> None:
    assert "--pv-nav-w" not in Branding().stylesheet()


def test_a_light_override_alone_does_not_add_tokens_to_the_dark_scheme() -> None:
    _, _, dark = Branding(variables={"--pv-font": "Georgia"}).stylesheet().partition("@media")
    assert "--pv-font" not in dark


def _scheme_values(scheme: int) -> Mapping[str, str]:
    # a token without a dark value holds the light one there as well
    return {name: values[scheme] or values[0] for name, values in TOKENS.items()}


@pytest.mark.parametrize("scheme", [0, 1], ids=["light", "dark"])
def test_text_tokens_are_readable_on_the_surfaces(scheme: int) -> None:
    colors = _scheme_values(scheme)
    failing = [
        (text, surface, round(contrast(colors[text], colors[surface]), 2))
        for text in ("--pv-text", "--pv-muted", "--pv-accent", "--pv-ok", "--pv-warn", "--pv-bad")
        for surface in ("--pv-bg", "--pv-surface", "--pv-surface-2", "--pv-accent-soft")
        if contrast(colors[text], colors[surface]) < 4.5
    ]
    failing += [
        (text, surface, round(contrast(colors[text], colors[surface]), 2))
        for text, surface in (("--pv-accent-text", "--pv-accent"),)
        if contrast(colors[text], colors[surface]) < 4.5
    ]
    assert not failing


@pytest.mark.parametrize("scheme", [0, 1], ids=["light", "dark"])
def test_the_border_of_controls_is_visible_on_the_surfaces(scheme: int) -> None:
    colors = _scheme_values(scheme)
    for surface in ("--pv-bg", "--pv-surface", "--pv-surface-2"):
        assert contrast(colors["--pv-border-strong"], colors[surface]) >= 3, surface


def _quick_start_accents() -> Mapping[int, str]:
    # the accent the quick start of the README gives to the light scheme (0) and the dark one (1)
    readme = (Path(__file__).resolve().parent.parent / "README.md").read_text(encoding="utf-8")
    color = "(#[0-9a-f]{6})"
    accent = re.search(
        rf'\bvariables={{"--pv-accent": LightDark\(light="{color}", dark="{color}"\)}}', readme
    )
    assert accent is not None
    return {0: accent.group(1), 1: accent.group(2)}


@pytest.mark.parametrize("scheme", [0, 1], ids=["light", "dark"])
def test_the_accent_of_the_quick_start_is_readable_and_visible_in_its_scheme(scheme: int) -> None:
    # one value cannot do both: white text needs a dark accent, the dark accent text a light one
    colors = _scheme_values(scheme)
    accent = _quick_start_accents()[scheme]
    assert contrast(colors["--pv-accent-text"], accent) >= 4.5
    for surface in ("--pv-bg", "--pv-surface", "--pv-surface-2", "--pv-accent-soft"):
        assert contrast(accent, colors[surface]) >= 4.5, surface  # text, above the 3:1 of a ring


def test_every_copy_of_the_quick_start_accent_is_the_one_checked() -> None:
    # the documents repeat the accent of the README, which the test above checks - a copy which
    # kept an old pair would pass unseen
    root = Path(__file__).resolve().parent.parent
    pair = re.compile(r'"--pv-accent": LightDark\(light="(#[0-9a-f]{6})", dark="(#[0-9a-f]{6})"\)')
    checked = _quick_start_accents()
    copies = 0
    for name in (
        "README.md",
        "llms.txt",
        "docs/index.md",
        "docs/frontend.md",
        "examples/hello.py",
        "skills/paive/references/styles.md",
    ):
        for found in pair.finditer((root / name).read_text(encoding="utf-8")):
            copies += 1
            assert (found.group(1), found.group(2)) == (checked[0], checked[1]), name

    assert copies >= 7


CHART_TOKENS = tuple(f"--pv-chart-{number}" for number in range(1, 7))


@pytest.mark.parametrize("scheme", [0, 1], ids=["light", "dark"])
def test_the_chart_palette_is_visible_on_the_surfaces(scheme: int) -> None:
    colors = _scheme_values(scheme)
    assert set(CHART_TOKENS) <= set(TOKENS)
    assert len({colors[token] for token in CHART_TOKENS}) == len(CHART_TOKENS)
    for token in CHART_TOKENS:
        for surface in ("--pv-bg", "--pv-surface", "--pv-surface-2"):
            assert contrast(colors[token], colors[surface]) >= 3, (token, surface)


@pytest.mark.parametrize("scheme", [0, 1], ids=["light", "dark"])
def test_neighbouring_chart_colours_differ_in_luminance_for_grayscale(scheme: int) -> None:
    # bars of a stack and slices of a ring touch their neighbours, the last the first: dark and
    # light alternate, at a ratio of the luminances of 1.7 or more (the actual ones are 2.1+)
    colors = _scheme_values(scheme)
    values = [colors[token] for token in CHART_TOKENS]
    for index, color in enumerate(values):
        following = values[(index + 1) % len(values)]
        assert contrast(color, following) >= 1.7, (index, color, following)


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
