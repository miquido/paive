import re
from collections.abc import Mapping

import pytest

from paive.branding import TOKENS, asset_text
from paive.components._base import TEXT_STYLES, TextStyle

BASE = asset_text("paive", "base.css")


def _forced_colours() -> str:
    forced = BASE[BASE.index("@media (forced-colors: active) {") :]
    return " ".join(forced[: forced.index("\n}\n")].split())


def test_the_forced_colours_mark_covers_every_current_value_but_false_on_items_and_rows() -> None:
    forced = _forced_colours()
    assert '[aria-current]:not([aria-current="false"], [aria-current=""], tr)' in forced
    assert (
        'tr[aria-current]:not([aria-current="false"], [aria-current=""]) > :first-child' in forced
    )
    assert '[role="tab"][aria-selected="true"]' in forced


def test_the_forced_colours_mark_takes_no_room_and_leaves_a_focused_item_to_its_ring() -> None:
    forced = _forced_colours()
    mark = forced[forced.index("[aria-current]:not") :]
    selectors, declarations = mark[: mark.index("}")].split("{")
    # every marked item, focused, shows only its focus ring - the one of the page, or the one a
    # component draws itself (on ``::after``, with no outline), which the mark would cover
    marked = selectors.strip().split(":not(:focus-visible), ")
    assert len(marked) == 3
    assert marked[-1].endswith(":not(:focus-visible)")
    assert "outline: 2px dashed CanvasText;" in declarations
    assert "outline-offset: -2px;" in declarations
    assert "border" not in declarations
    # the ring is written once, for every element
    assert forced.count("outline: 2px solid Highlight;") == 1
    assert forced.startswith(
        "@media (forced-colors: active) { :focus-visible { outline: 2px solid Highlight;"
    )


def test_a_picture_which_shrinks_keeps_its_proportions() -> None:
    # at no specificity: the size a component gives its picture is a single class, and wins
    assert (
        ":where(img, svg:not([data-graph-layer])) {\n  max-width: 100%;\n  height: auto;\n}" in BASE
    )


def test_long_words_wrap_and_a_pre_scrolls_instead_of_widening_the_page() -> None:
    assert re.search(r"\nbody \{[^}]*overflow-wrap: break-word;", BASE)
    assert re.search(r"\npre \{\s*overflow-x: auto;", BASE)


def test_a_scroll_cue_fades_one_end_and_keeps_opaque_strips_along_the_sides() -> None:
    flat = " ".join(BASE.split())
    assert "@supports (animation-timeline: scroll())" in BASE
    assert "[data-scroll-cue] {" in BASE
    assert (
        "mask-image: linear-gradient( to var(--pvi-scroll-to), transparent 0,"
        " black var(--pvi-scroll-fade-start), black calc(100% - var(--pvi-scroll-fade-end)),"
        " transparent 100% ), linear-gradient(black 0 0), linear-gradient(black 0 0),"
        " linear-gradient(black 0 0), linear-gradient(black 0 0);"
    ) in flat
    assert (
        "mask-size: 100% 100%, 100% var(--pvi-scroll-edge), 100% var(--pvi-scroll-edge),"
        " var(--pvi-scroll-edge) 100%, var(--pvi-scroll-edge) 100%;"
    ) in flat
    assert "@property --pvi-scroll-fade-start" in BASE
    assert "@keyframes pv-scroll-cue " in BASE


def test_the_focus_ring_of_a_scroll_cue_is_opaque_in_the_mask() -> None:
    assert "--pvi-scroll-edge: 2px;" in BASE
    assert "outline: var(--pvi-scroll-edge) solid var(--pv-focus);" in BASE
    assert BASE.count("linear-gradient(black 0 0)") == 4
    assert BASE.count("var(--pvi-scroll-edge)") >= 6


def test_only_the_tokens_are_named_pv_and_the_internal_properties_are_not() -> None:
    names = set(re.findall(r"(?<![\w-])(--[a-z0-9-]+)", BASE))
    assert {name for name in names if name.startswith("--pv-")} <= set(TOKENS)
    assert {"--pvi-side-width", "--pvi-scroll-fade-start", "--pvi-scroll-fade-end"} <= names


def _declarations(selector: str) -> Mapping[str, str]:
    # the declarations of the rule of ``selector`` at the top of the sheet, which starts after a
    # rule or a comment - not within a longer list of selectors
    found = re.search(rf"(?:\}}\n\n|\*/\n){re.escape(selector)} \{{([^}}]*)\}}", BASE)
    assert found is not None, selector
    declarations = (line.split(":", 1) for line in found.group(1).split(";") if ":" in line)
    return {name.strip(): value.strip() for name, value in declarations}


@pytest.mark.parametrize(
    ("selector", "style"),
    [
        ("h1", "heading-large"),
        ("h2", "heading-medium"),
        ("h3", "heading-small"),
    ],
)
def test_the_headings_are_the_text_styles_of_the_design(selector: str, style: TextStyle) -> None:
    written = _declarations(selector)
    for name, value in TEXT_STYLES[style].items():
        assert written[name] == str(value), (selector, name)


def test_the_text_of_the_page_is_14_on_20_of_a_16px_root() -> None:
    assert TOKENS["--pv-size"] == ("100%", None)
    body = _declarations("body")
    paragraph = TEXT_STYLES["paragraph-medium"]
    assert body["font-size"] == paragraph["font-size"] == "0.875rem"
    # the line height is a ratio, so it scales with the text below: 20/14
    assert body["line-height"] == "calc(20 / 14)"
    assert paragraph["line-height"] == "calc(20 / 14)"
    lower = _declarations("h4,\nh5,\nh6")
    assert lower["font-size"] == "0.875rem"
    assert lower["line-height"] == "calc(20 / 14)"


def test_every_size_of_the_text_styles_is_relative() -> None:
    for style in TEXT_STYLES.values():
        assert str(style["font-size"]).endswith("rem")
        assert re.fullmatch(r"calc\(\d+ / \d+\)", str(style["line-height"]))


@pytest.mark.parametrize("selector", ["h1", "h2", "h3", "h4,\nh5,\nh6"])
def test_no_heading_line_height_is_a_length(selector: str) -> None:
    # a length does not follow a heading set larger than its element (``ui.heading`` size), so its
    # wrapped lines would overlap: a ratio does
    assert re.fullmatch(r"calc\(\d+ / \d+\)", _declarations(selector)["line-height"])


def test_the_links_are_the_accent_foreground_and_the_focus_rings_the_focus_token() -> None:
    # the accent itself is a fill: as a text it is too light on the dark surfaces
    assert _declarations("a")["color"] == "var(--pv-accent-fg)"
    assert _declarations("[data-page-menu]:focus-visible")["outline"] == (
        "2px solid var(--pv-focus)"
    )
    assert "solid var(--pv-accent)" not in BASE
    assert _declarations("a[data-skip-link]:focus")["background"] == "var(--pv-accent)"
    skip = _declarations("a[data-skip-link]:focus")
    assert skip["outline"] == "2px solid var(--pv-focus)"
    assert skip["outline-offset"] == "2px"
