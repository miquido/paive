import re
from collections import Counter
from collections.abc import Mapping, MutableMapping, Sequence, Set
from pathlib import Path
from typing import get_args

import pytest
from haiway import ValidationError

from paive import Branding, LightDark, Logo
from paive.branding import TOKENS, Token
from tests._helpers import GROUNDS, READABLE, composited, contrast, scheme_values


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


_REDUCED = "@media (prefers-reduced-motion: reduce)"
_DURATION_TOKENS: Sequence[Token] = ("--pv-duration-fast", "--pv-duration", "--pv-duration-slow")


def test_the_new_tokens_are_written() -> None:
    sheet = Branding().stylesheet()
    for token in (
        "--pv-radius-sm: 4px;",
        "--pv-radius-md: 8px;",
        "--pv-radius-full: 999px;",
        "--pv-fill-subtle: rgb(9 9 9 / 0.04);",
        "--pv-fill-subtle: rgb(255 255 255 / 0.06);",
        "--pv-backdrop: rgb(0 0 0 / 0.45);",
        "--pv-backdrop: rgb(0 0 0 / 0.65);",
        "--pv-duration-fast: 0.1s;",
        "--pv-duration: 0.33s;",
        "--pv-duration-slow: 0.5s;",
        "--pv-ease: ease-in-out;",
        "--pv-ease-enter: cubic-bezier(0, 0, 0.38, 0.9);",
        "--pv-ease-exit: cubic-bezier(0.2, 0, 1, 0.9);",
    ):
        assert token in sheet, token


def test_the_dark_warn_is_the_one_of_the_design() -> None:
    assert TOKENS["--pv-warn"] == ("#9d530f", "#ffbf38")


def _reduced(branding: Branding) -> tuple[str, str]:
    # what comes before the reduced-motion block, and the block
    before, found, block = branding.stylesheet().partition(_REDUCED)
    assert found
    return before, block


def test_the_reduced_motion_block_comes_last_and_names_exactly_the_durations() -> None:
    before, block = _reduced(Branding())
    assert block.count("@media") == 0
    assert re.findall(r"(--pv-[\w-]+):", block) == list(_DURATION_TOKENS)
    assert re.findall(r": ([^;]+);", block) == ["0s"] * len(_DURATION_TOKENS)
    assert block.startswith(
        ' {\n  :root, :root:not([data-theme="light"]), :root[data-theme="dark"] {'
    )
    assert "@media (prefers-color-scheme: dark)" in before
    assert before.rstrip().endswith("}")


def test_an_override_of_a_duration_is_still_zero_under_reduced_motion() -> None:
    plain = Branding(variables={"--pv-duration": "1s"})
    split = Branding(variables={"--pv-duration": LightDark(light="1s", dark="2s")})
    for branding in (plain, split):
        before, block = _reduced(branding)
        assert "--pv-duration: 1s;" in before
        assert "--pv-duration: 0s;" in block

    assert "--pv-duration: 2s;" in _reduced(split)[0]
    assert "--pv-duration: 2s;" not in _reduced(split)[1]


# what a translucent token is painted over: it sits on the page or on a surface
_UNDER: tuple[Token, Token] = ("--pv-bg", "--pv-surface")


def _grounds(colors: Mapping[str, str], token: str) -> Set[str]:
    # the opaque colours a token is seen as: itself, or each blend over what it sits on
    return {composited(colors[token], colors[under]) for under in _UNDER}


def _failing(
    colors: Mapping[str, str], pairs: Mapping[str, Sequence[str]], least: float
) -> Sequence[tuple[str, str, str, float]]:
    return [
        (front, back, seen, round(contrast(colors[front], seen), 2))
        for front, backs in pairs.items()
        for back in backs
        for seen in sorted(_grounds(colors, back))
        if contrast(colors[front], seen) < least
    ]


# and the boundaries of controls, the icons and the focus rings, at 3:1 (WCAG 1.4.11)
VISIBLE: Mapping[str, Sequence[str]] = {
    "--pv-border-strong": GROUNDS,
    "--pv-icon": GROUNDS,
    "--pv-focus": GROUNDS,
    "--pv-focus-danger": GROUNDS,
}


def test_a_translucent_token_is_read_over_the_ground_it_sits_on() -> None:
    assert composited("rgb(85 36 223 / 0.2)", "#171717") == "#231a3f"
    assert composited("rgb(85 36 223 / 0.2)", "#090909") == "#180e34"
    assert composited("#ecebff", "#171717") == "#ecebff"
    # the dark accent tint is translucent, so it is checked over the page and the surface
    assert len(_grounds(scheme_values(1), "--pv-accent-soft")) == 2
    with pytest.raises(ValueError, match="opaque"):
        contrast("rgb(85 36 223 / 0.2)", "#ffffff")


@pytest.mark.parametrize("scheme", [0, 1], ids=["light", "dark"])
def test_text_tokens_are_readable_where_the_design_writes_them(scheme: int) -> None:
    assert not _failing(scheme_values(scheme), READABLE, 4.5)


@pytest.mark.parametrize("scheme", [0, 1], ids=["light", "dark"])
def test_the_border_of_controls_and_the_icons_are_visible_on_the_surfaces(scheme: int) -> None:
    assert not _failing(scheme_values(scheme), VISIBLE, 3)


def test_the_accent_is_visible_as_a_mark_on_the_light_surfaces() -> None:
    marks: Mapping[str, Sequence[str]] = {"--pv-accent": GROUNDS}
    assert not _failing(scheme_values(0), marks, 3)
    quick_start = {name: values[0] for name, values in _quick_start_accent().items()}
    assert not _failing({**scheme_values(0), **quick_start}, marks, 3)


# the accent of the quick start of the README: the fill, its hover, the foreground, the tint and
# the focus ring, each a text for every scheme or a ``LightDark``
_ACCENT_TOKENS: Sequence[Token] = (
    "--pv-accent",
    "--pv-accent-hover",
    "--pv-accent-fg",
    "--pv-accent-soft",
    "--pv-focus",
)
_VALUE: str = r'"(#[0-9a-f]{6}|rgb\([0-9 ./]+\))"'
_ACCENT_ENTRY: re.Pattern[str] = re.compile(
    rf'"(--pv-accent(?:-[a-z]+)?|--pv-focus)": '
    rf"(?:{_VALUE}|LightDark\(light={_VALUE}, dark={_VALUE}\))"
)


def _accent_entries(text: str) -> Sequence[tuple[str, tuple[str, str]]]:
    # each entry of an accent token as its light and dark value
    return [
        (found.group(1), (found.group(2), found.group(2)))
        if found.group(2) is not None
        else (found.group(1), (found.group(3), found.group(4)))
        for found in _ACCENT_ENTRY.finditer(text)
    ]


def _quick_start_accent() -> Mapping[str, tuple[str, str]]:
    readme = (Path(__file__).resolve().parent.parent / "README.md").read_text(encoding="utf-8")
    entries = dict(_accent_entries(readme))
    assert set(entries) == set(_ACCENT_TOKENS)
    return entries


@pytest.mark.parametrize("scheme", [0, 1], ids=["light", "dark"])
def test_the_accent_of_the_quick_start_keeps_the_promise_of_the_tokens(scheme: int) -> None:
    # the override of the README in place of the defaults: every pair of the promise holds with it
    colors = {
        **scheme_values(scheme),
        **{name: values[scheme] for name, values in _quick_start_accent().items()},
    }
    assert not _failing(colors, READABLE, 4.5)
    assert not _failing(colors, VISIBLE, 3)
    # the fill under the pointer holds the text of the fill as well
    assert contrast(colors["--pv-accent-text"], colors["--pv-accent-hover"]) >= 4.5


def test_every_copy_of_the_quick_start_accent_is_the_one_checked() -> None:
    # the documents repeat the accent of the README, which the test above checks - a copy which
    # kept an old value, or left out a token of the accent, would pass unseen
    root = Path(__file__).resolve().parent.parent
    checked = _quick_start_accent()
    copies = 0
    for name in (
        "README.md",
        "llms.txt",
        "docs/index.md",
        "docs/frontend.md",
        "examples/hello.py",
        "skills/paive/references/styles.md",
    ):
        entries = _accent_entries((root / name).read_text(encoding="utf-8"))
        for token, values in entries:
            assert checked[token] == values, (name, token)

        # each copy is the whole override, not a part of it
        counts = Counter(token for token, _ in entries)
        assert set(counts) == set(_ACCENT_TOKENS), name
        assert len(set(counts.values())) == 1, name
        copies += counts["--pv-accent"]

    assert copies >= 8


CHART_TOKENS = tuple(f"--pv-chart-{number}" for number in range(1, 7))


# the slots at 3:1 or more against the page and the card: all six in the dark scheme; in the light
# one the second, fourth and sixth are lighter, which the charts make up for by naming every series
# in text beside its colour (a legend, the data as a table)
_VISIBLE_CHARTS: Mapping[int, Sequence[str]] = {
    0: ("--pv-chart-1", "--pv-chart-3", "--pv-chart-5"),
    1: CHART_TOKENS,
}


@pytest.mark.parametrize("scheme", [0, 1], ids=["light", "dark"])
def test_the_chart_palette_is_visible_on_the_surfaces(scheme: int) -> None:
    colors = scheme_values(scheme)
    assert set(CHART_TOKENS) <= set(TOKENS)
    assert len({colors[token] for token in CHART_TOKENS}) == len(CHART_TOKENS)
    for token in _VISIBLE_CHARTS[scheme]:
        for surface in ("--pv-bg", "--pv-surface"):
            assert contrast(colors[token], colors[surface]) >= 3, (token, surface)


def test_the_chart_palette_is_the_one_of_the_design() -> None:
    assert [TOKENS[token] for token in CHART_TOKENS] == [
        ("#5524df", "#8469fb"),
        ("#f79009", "#f79009"),
        ("#0c66cc", "#0c66cc"),
        ("#a498fe", "#a498fe"),
        ("#166534", "#17a34a"),
        ("#4da0ff", "#4da0ff"),
    ]


def test_neighbouring_chart_colours_differ_in_luminance_for_grayscale() -> None:
    # bars of a stack and slices of a ring touch their neighbours, the last the first: in the light
    # scheme they differ in luminance by a ratio of 2 or more (the actual ones are 2.2+); in both
    # schemes a gap of the surface parts them
    colors = scheme_values(0)
    values = [colors[token] for token in CHART_TOKENS]
    for index, color in enumerate(values):
        following = values[(index + 1) % len(values)]
        assert contrast(color, following) >= 2, (index, color, following)


def test_the_base_font_size_is_relative_to_the_one_of_the_browser() -> None:
    # a length in px would ignore the font size a user chose in their browser
    assert TOKENS["--pv-size"][0] == "100%"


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


def _table_rows(document: str) -> Sequence[Sequence[str]]:
    # the cells of every row of a Markdown table which starts with a token
    return [
        [cell.strip() for cell in line.strip().strip("|").split("|")]
        for line in document.splitlines()
        if line.startswith("| `--pv-")
    ]


def _tokens_of(cell: str) -> Sequence[str]:
    # the tokens a cell names: each one, or a range written ```--pv-chart-1` to `--pv-chart-6```
    names = re.findall(r"`(--pv-[\w-]+)`", cell)
    if " to " not in cell:
        return [token for token in TOKENS if token in names]

    first, last = names
    stem, start = first.rsplit("-", 1)
    return [f"{stem}-{number}" for number in range(int(start), int(last.rsplit("-", 1)[1]) + 1)]


def _documented(document: Path, /) -> Mapping[str, tuple[str, str]]:
    # the light and the dark value each row of the token tables of a document gives each token
    # (``same`` is the light value); a row which only points at the text below is left out
    documented: MutableMapping[str, tuple[str, str]] = {}
    for row in _table_rows(document.read_text(encoding="utf-8")):
        tokens = _tokens_of(row[0])
        light, dark = row[-2], row[-1]
        lights = re.findall(r"`([^`]+)`", light)
        if not lights:
            continue

        darks = lights if dark == "same" else re.findall(r"`([^`]+)`", dark)
        assert len(tokens) == len(lights) == len(darks), row
        documented |= dict(zip(tokens, zip(lights, darks, strict=True), strict=True))

    return documented


@pytest.mark.parametrize(
    "document", ["docs/frontend.md", "skills/paive/references/styles.md"], ids=["docs", "skill"]
)
def test_the_documented_token_tables_hold_the_values_of_the_tokens(document: str) -> None:
    root = Path(__file__).resolve().parent.parent
    documented = _documented(root / document)
    for token, (light, dark) in documented.items():
        assert token in TOKENS, token
        assert (light, dark) == (TOKENS[token][0], TOKENS[token][1] or TOKENS[token][0]), token

    # a token the table leaves to the text below (the font stacks) is written there as it is
    text = (root / document).read_text(encoding="utf-8")
    for token in TOKENS.keys() - documented.keys():
        assert f"`{TOKENS[token][0]}`" in text, token
