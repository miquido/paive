from collections.abc import Sequence

import pytest

from paive.components import Action, Option, Target
from paive.components._inputs import SEARCH, STYLES, search, segmented
from paive.markup import MarkupError, render
from tests._client import client_source

HOSTILE = '"><script>alert(1)</script>'


def test_a_search_is_a_labelled_search_form() -> None:
    html = render(search("Search users", name="q", endpoint="/users", target="#results"))
    assert '<form role="search" aria-label="Search users"' in html
    assert '<label for="pv-q"' in html
    assert ">Search users</label>" in html
    assert 'id="pv-q" name="q" type="search"' in html
    assert 'hx-get="/users"' in html
    assert 'hx-target="#results"' in html


def test_a_search_shows_a_decorative_icon_before_its_input() -> None:
    html = render(search("Find", name="q", endpoint="/s", target="#r"))
    assert html.index("<svg") < html.index("<input")
    assert 'aria-hidden="true"' in html


def test_a_search_waits_for_the_typing_and_sends_on_enter() -> None:
    html = render(search("S", name="q", endpoint="/s", target="#r", delay=0.5))
    assert 'hx-trigger="input delay:500ms, submit"' in html
    assert 'hx-sync="this:replace"' in html
    assert "changed" not in html
    assert 'hx-trigger="input, submit"' in render(
        search("S", name="q", endpoint="/s", target="#r", delay=0)
    )


def test_a_search_controls_its_target() -> None:
    html = render(search("S", name="q", endpoint="/s", target=Target(id="results")))
    assert 'hx-target="#results"' in html
    assert 'aria-controls="results"' in html
    assert "aria-controls" not in render(search("S", name="q", endpoint="/s", target="#results"))


def test_a_search_carries_its_value_and_placeholder() -> None:
    html = render(
        search("S", name="q", endpoint="/s", target="#r", value="ann", placeholder="Name")
    )
    assert 'value="ann"' in html
    assert 'placeholder="Name"' in html
    assert "value=" not in render(search("S", name="q", endpoint="/s", target="#r"))


def test_a_search_refuses_a_delay_out_of_range() -> None:
    for delay in (-1, 5.001, True):
        with pytest.raises(MarkupError):
            search("S", name="q", endpoint="/s", target="#r", delay=delay)

    assert "delay:5000ms" in render(search("S", name="q", endpoint="/s", target="#r", delay=5))


def test_a_search_escapes_its_texts() -> None:
    html = render(
        search(HOSTILE, name="q", endpoint="/s", target="#r", value=HOSTILE, placeholder=HOSTILE)
    )
    assert HOSTILE not in html


def _options() -> Sequence[Option]:
    return [Option(value="list", label="List"), Option(value="grid"), Option(value="map")]


def test_a_segmented_control_is_a_radio_group_named_by_its_label() -> None:
    html = render(segmented("View", name="view", options=_options(), value="grid"))
    assert '<fieldset id="pv-view"' in html
    assert "<legend>View</legend>" in html
    assert html.count('type="radio"') == 3
    assert html.count('name="view"') == 3
    assert 'id="pv-view-1" name="view" type="radio" value="grid" checked' in html
    assert html.count("checked") == 1
    assert "<span>List</span>" in html
    assert "<span>grid</span>" in html


def test_the_radios_of_a_segmented_control_are_hidden_but_not_removed() -> None:
    html = render(segmented("View", name="view", options=_options()))
    assert "hidden" not in html.replace("hidden-", "")
    assert "tabindex" not in html
    assert "display:none" not in STYLES.stylesheet().replace(" ", "")


def test_a_segmented_control_shows_the_choice_beyond_color_and_the_focus() -> None:
    sheets = STYLES.stylesheet().replace(": ", ":")
    assert ":has(> input:checked)" in sheets
    assert "font-weight:600" in sheets
    assert "box-shadow:inset 0 -3px 0" in sheets
    assert ":has(> input:focus-visible)" in sheets
    assert "min-height:max(2rem, 24px)" in sheets
    assert "@media (forced-colors:active)" in sheets
    assert "--seg-on-bg:Highlight" in sheets


def test_a_segmented_control_honours_disabled_options() -> None:
    html = render(
        segmented(
            "V", name="v", options=[Option(value="a"), Option(value="b", disabled=True)], value="a"
        )
    )
    assert html.count("disabled") == 1
    with pytest.raises(MarkupError):
        segmented(
            "V", name="v", options=[Option(value="a"), Option(value="b", disabled=True)], value="b"
        )


def test_a_segmented_control_takes_texts_as_options() -> None:
    assert render(
        segmented("V", name="v", options=["a", Option(value="b", label="B")], value="a")
    ) == render(
        segmented(
            "V", name="v", options=[Option(value="a"), Option(value="b", label="B")], value="a"
        )
    )
    with pytest.raises(MarkupError):
        segmented("V", name="v", options=["a", "a"])

    with pytest.raises(MarkupError):
        segmented("V", name="v", options=[""])


def test_a_segmented_control_sends_a_request_when_it_changes() -> None:
    html = render(
        segmented(
            "View",
            name="view",
            options=_options(),
            action=Action(endpoint="/view", method="get", target="#out"),
        )
    )
    assert 'hx-get="/view"' in html
    assert 'hx-target="#out"' in html
    assert 'hx-trigger="change"' in html
    assert 'hx-include="this"' in html
    assert 'hx-sync="this:replace"' in html
    assert html.count("hx-get") == 1
    assert "hx-" not in render(segmented("View", name="view", options=_options()))


def test_a_segmented_request_keeps_its_own_trigger_and_include() -> None:
    html = render(
        segmented(
            "V",
            name="v",
            options=_options(),
            action=Action(endpoint="/v", method="post", include="#more", trigger="input"),
        )
    )
    assert 'hx-trigger="input"' in html
    assert 'hx-include="this, #more"' in html


def test_a_segmented_control_refuses_what_is_not_a_choice() -> None:
    with pytest.raises(MarkupError):
        segmented("V", name="v", options=[])

    with pytest.raises(MarkupError):
        segmented("V", name="v", options=[Option(value="a"), Option(value="a")])

    with pytest.raises(MarkupError):
        segmented("V", name="v", options=_options(), value="other")


def test_a_segmented_control_escapes_its_texts() -> None:
    html = render(
        segmented(HOSTILE, name="v", options=[Option(value="a", label=HOSTILE)], value="a")
    )
    assert HOSTILE not in html


def test_the_search_hook_is_the_one_the_client_script_reads() -> None:
    assert f'data-{SEARCH}=""' in render(search("Search", name="q", endpoint="s", target="#r"))
    assert f"form[data-{SEARCH}]" in client_source()


def test_the_delay_of_a_search_is_given_in_seconds() -> None:
    assert 'hx-trigger="input delay:300ms, submit"' in render(
        search("S", name="q", endpoint="/s", target="#r")
    )
    assert 'hx-trigger="input delay:1250ms, submit"' in render(
        search("S", name="q", endpoint="/s", target="#r", delay=1.25)
    )
    with pytest.raises(MarkupError, match="seconds"):
        search("S", name="q", endpoint="/s", target="#r", delay=5.5)


def test_search_and_segmented_take_the_label_alone_by_position() -> None:
    with pytest.raises(TypeError):
        search("q", "Search", endpoint="/s", target="#r")  # pyright: ignore[reportCallIssue]

    with pytest.raises(TypeError):
        segmented("V", "v", _options())  # pyright: ignore[reportCallIssue]
