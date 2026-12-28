from paive._hooks import ENTER, TOAST_FADE
from paive.components._icons import icon
from paive.components._overlays import dialog, sheet
from paive.components._toasts import (
    _TOAST,  # pyright: ignore[reportPrivateUsage]
    _TOAST_FADING,  # pyright: ignore[reportPrivateUsage]
    _TOAST_REGION,  # pyright: ignore[reportPrivateUsage]
    _TOAST_STAYING,  # pyright: ignore[reportPrivateUsage]
    toast,
)
from paive.markup import render

ENTRANCE = f"{ENTER} var(--pv-duration) var(--pv-ease-enter)"


def _classes(html: str) -> str:
    return html.split('class="')[1].split('"', maxsplit=1)[0]


def test_the_region_and_the_toast_follow_the_direction_of_the_text() -> None:
    for style in (_TOAST_REGION, _TOAST):
        for physical in ("right:", "left:", "top:", "bottom:", "margin-top:", "padding:"):
            assert f";{physical}" not in style.css and f"{{{physical}" not in style.css, physical
    assert "inset-inline-end:1rem" in _TOAST_REGION.css
    assert "inset-block-end:1rem" in _TOAST_REGION.css
    assert "padding-inline:1rem 0.75rem" in _TOAST.css


def test_every_toast_fades_in_with_the_motion_tokens() -> None:
    assert f"animation:{ENTRANCE}}}" in _TOAST_STAYING.css
    for tone in ("warning", "error"):
        assert _TOAST_STAYING.name in _classes(render(toast("Oops", tone=tone)))
    assert _TOAST_STAYING.name in _classes(render(toast("Fine", duration="persistent")))
    status = _classes(render(toast("Fine")))
    assert _TOAST_FADING.name in status
    assert _TOAST_STAYING.name not in status
    # the entrance comes last, so its opacity wins over the fade's, which holds the toast whole
    assert f"animation:{TOAST_FADE} 8s ease-in forwards, {ENTRANCE}}}" in _TOAST_FADING.css
    # the base style holds no animation which the fading one would have to override
    assert "animation" not in _TOAST.css


def test_hovering_or_focusing_a_status_toast_holds_only_its_fade() -> None:
    for state in (":hover", ":focus-within"):
        assert f".{_TOAST_FADING.name}{state}{{animation-play-state:paused, running}}" in (
            _TOAST_FADING.css
        )


def test_under_reduced_motion_the_fade_keeps_its_time_but_does_not_move() -> None:
    reduced = _TOAST_FADING.css.split("@media (prefers-reduced-motion: reduce){")[1]
    assert reduced == f".{_TOAST_FADING.name}{{animation-timing-function:step-end}}}}"


def test_a_close_button_shows_its_icon_at_the_size_of_an_icon_button() -> None:
    small = render(icon("x", size="small"))
    for closed in (
        toast("Oops", tone="error"),
        dialog("Text", id="d", title="Title"),
        sheet("Text", id="s", title="Title"),
    ):
        assert small in render(closed)
