import re

from paive.branding import TOKENS, asset_text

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
    assert "outline: var(--pvi-scroll-edge) solid var(--pv-accent);" in BASE
    assert BASE.count("linear-gradient(black 0 0)") == 4
    assert BASE.count("var(--pvi-scroll-edge)") >= 6


def test_only_the_tokens_are_named_pv_and_the_internal_properties_are_not() -> None:
    names = set(re.findall(r"(?<![\w-])(--[a-z0-9-]+)", BASE))
    assert {name for name in names if name.startswith("--pv-")} <= set(TOKENS)
    assert {"--pvi-side-width", "--pvi-scroll-fade-start", "--pvi-scroll-fade-end"} <= names
