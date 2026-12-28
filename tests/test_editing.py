import copy
import re
from collections.abc import Sequence

import pytest
from haiway import ValidationError

from paive.components import (
    EDIT_CANCEL,
    EDIT_FORM,
    TOAST,
    TOAST_DISMISS,
    TOASTS,
    Paging,
    Target,
)
from paive.components._base import STYLES as TONE_STYLES
from paive.components._editing import edit_form, editable
from paive.components._navigation import pagination
from paive.components._overlays import (
    _DIALOG_HEAD,
    DIALOG_LOAD,
    dialog,
    dialog_body,
    open_dialog,
)
from paive.components._toasts import _TOAST_FADING, STYLES, toast, toast_region
from paive.markup import MarkupError, htmx, render
from paive.pages import page_head
from tests._client import client_source
from tests._helpers import compact, contrast, scheme_values

BOX = Target(id="box")


def test_a_toast_which_fades_has_no_dismiss_button_to_name() -> None:
    for tone in ("info", "success"):
        with pytest.raises(MarkupError, match="dismiss_label is given"):
            toast("x", tone=tone, dismiss_label="Zamknij")  # pyright: ignore[reportArgumentType]

    # a toast which stays has it
    assert "Zamknij" in render(toast("x", tone="error", dismiss_label="Zamknij"))
    assert "Zamknij" in render(toast("x", duration="persistent", dismiss_label="Zamknij"))


def test_toast_region_holds_one_polite_live_region_and_is_none_itself() -> None:
    html = render(toast_region())
    assert f'id="{TOASTS.id}"' in html
    # the container has no live role, the status toasts go into the one child: nothing is nested
    assert html.count("aria-live") == 1
    assert html.index('id="toasts"') < html.index('aria-live="polite"')
    container, child = html.split("<div", 2)[1:]
    assert "aria-live" not in container
    assert 'aria-live="polite"' in child
    assert "data-toast-statuses" in child
    assert "data-toast-region" in container
    assert 'id="other"' in render(toast_region(id=Target(id="other")))
    assert 'id="other"' in render(toast_region(id="other"))
    with pytest.raises(MarkupError):
        toast_region(id="a b")

    with pytest.raises(TypeError):
        toast_region(Target(id="other"))  # pyright: ignore[reportCallIssue]


def test_toast_goes_out_of_band_into_the_region() -> None:
    html = render(toast("Saved", tone="success"))
    assert f'hx-swap-oob="beforeend:{TOASTS.selector}&gt;[data-toast-statuses]"' in html
    assert "Saved" in html
    other = Target(id="elsewhere")
    assert f'hx-swap-oob="beforeend:{other.selector}&gt;[data-toast-statuses]"' in render(
        toast("x", target=other)
    )
    # a text is a selector as it is, a Target is the element with its id
    assert 'hx-swap-oob="beforeend:.notices&gt;[data-toast-statuses]"' in render(
        toast("x", target=".notices")
    )
    # an alert goes into the region itself, outside the polite live region, a persistent status
    # toast (no role) into it
    assert 'hx-swap-oob="beforeend:#toasts"' in render(toast("x", tone="error"))
    assert 'hx-swap-oob="beforeend:.notices"' in render(
        toast("x", tone="warning", target=".notices")
    )
    assert 'hx-swap-oob="beforeend:#toasts&gt;[data-toast-statuses]"' in render(
        toast("x", duration="persistent")
    )
    # htmx splits the swap at a colon, a list would take the status part on its last selector
    # only, so a selector which holds either is misrouted: refused
    for selector in ("#a:not(.b)", '[data-x="a:b"]', "#a, #b"):
        with pytest.raises(MarkupError, match="holds a ':' or ','"):
            toast("x", target=selector)
    assert 'hx-swap-oob="beforeend:#elsewhere&gt;[data-toast-statuses]"' in render(
        toast("x", target="#elsewhere")
    )
    assert render(toast("x", target="#elsewhere")) == render(toast("x", target=other))


def test_a_toast_takes_only_its_text_by_position() -> None:
    with pytest.raises(TypeError):
        toast("x", "error")  # pyright: ignore[reportCallIssue]


def _classes(html: str) -> Sequence[str]:
    return html.split('class="')[1].split('"', maxsplit=1)[0].split()


def test_only_a_status_toast_fades_out() -> None:
    fading = _TOAST_FADING.name  # pyright: ignore[reportPrivateUsage]
    assert fading in _classes(render(toast("x", tone="success")))
    assert fading in _classes(render(toast("x")))
    assert fading not in _classes(render(toast("x", tone="error")))
    assert fading not in _classes(render(toast("x", tone="warning")))


def test_only_an_alert_toast_has_a_dismiss_button() -> None:
    marker = f"data-{TOAST_DISMISS}"
    for tone in ("error", "warning"):
        html = render(toast("Oops", tone=tone))  # pyright: ignore[reportArgumentType]
        assert html.count("<button") == 1
        assert 'type="button"' in html
        assert marker in html
        assert 'aria-label="Dismiss"' in html
    for tone in ("info", "success"):
        html = render(toast("Fine", tone=tone))  # pyright: ignore[reportArgumentType]
        assert "<button" not in html
        assert marker not in html


def test_the_dismiss_button_takes_its_label_from_the_argument() -> None:
    html = render(toast("Oops", tone="error", dismiss_label="Zamknij"))
    assert 'aria-label="Zamknij"' in html
    assert "Dismiss" not in html


def test_every_toast_is_marked_and_only_a_fading_one_carries_a_duration() -> None:
    for tone in ("info", "success", "warning", "error"):
        for duration in (None, "persistent"):
            html = render(toast("Fine", tone=tone, duration=duration))  # pyright: ignore[reportArgumentType]
            assert f"data-{TOAST}" in html
    assert f'data-{TOAST}=""' in render(toast("Oops", tone="error"))
    assert f'data-{TOAST}=""' in render(toast("Fine", duration="persistent"))
    assert f'data-{TOAST}="8000"' in render(toast("Fine"))
    suffixes = {rule.suffix for rule in _TOAST_FADING.rules}  # pyright: ignore[reportPrivateUsage]
    assert {":hover", ":focus-within"} <= suffixes


def test_a_status_toast_of_the_default_duration_carries_it_in_milliseconds() -> None:
    assert render(toast("Fine", duration=8)) == render(toast("Fine"))
    assert render(toast("Fine", duration=None)) == render(toast("Fine"))
    assert f'data-{TOAST}="8000"' in render(toast("Fine"))


def test_a_status_toast_of_another_duration_carries_it_in_milliseconds() -> None:
    assert f'data-{TOAST}="2500"' in render(toast("Fine", tone="success", duration=2.5))
    assert f'data-{TOAST}="600000"' in render(toast("Fine", duration=600))
    assert f'data-{TOAST}="1000"' in render(toast("Fine", duration=1))


def test_the_duration_of_a_toast_is_a_finite_number_from_1_to_600_seconds() -> None:
    for duration in (0, 0.9, -3, 600.1, float("inf"), float("nan"), True):
        with pytest.raises(MarkupError, match="1 to 600"):
            toast("Fine", duration=duration)


def test_a_persistent_toast_of_any_tone_stays_with_a_dismiss_button() -> None:
    for tone in ("info", "success", "warning", "error"):
        html = render(
            toast("Fine", tone=tone, dismiss_label="Zamknij", duration="persistent")  # pyright: ignore[reportArgumentType]
        )
        assert f"data-{TOAST_DISMISS}" in html
        assert f'data-{TOAST}=""' in html
        assert _TOAST_FADING.name not in html  # pyright: ignore[reportPrivateUsage]
        assert 'aria-label="Zamknij"' in html


def test_an_alert_takes_no_duration_but_none_or_persistent() -> None:
    for tone in ("warning", "error"):
        alert = render(toast("Oops", tone=tone))  # pyright: ignore[reportArgumentType]
        assert render(toast("Oops", tone=tone, duration=None)) == alert  # pyright: ignore[reportArgumentType]
        assert render(toast("Oops", tone=tone, duration="persistent")) == alert  # pyright: ignore[reportArgumentType]
        for duration in (3, 0, 8, float("nan")):
            with pytest.raises(MarkupError, match="stays until it is dismissed"):
                toast("Oops", tone=tone, duration=duration)  # pyright: ignore[reportArgumentType]


def test_an_alert_toast_is_an_alert_and_a_status_one_leaves_it_to_the_polite_region() -> None:
    assert 'role="alert"' in render(toast("x", tone="error"))
    assert 'role="alert"' in render(toast("x", tone="warning"))
    for tone in ("info", "success"):
        for duration in (None, "persistent"):
            html = render(toast("x", tone=tone, duration=duration))  # pyright: ignore[reportArgumentType]
            assert "role=" not in html
    # the region is the one live region, so a status is not announced twice
    assert 'aria-live="polite"' in render(toast_region())


def test_toast_fragment_swaps_in_a_response() -> None:
    html = render(htmx.fragment(htmx.p("done"), toast("Saved")))
    assert html.index("done") < html.index("hx-swap-oob")


def test_toast_with_unknown_tone_raises() -> None:
    with pytest.raises(MarkupError):
        toast("x", tone="loud")  # pyright: ignore[reportArgumentType]


def test_a_page_with_the_toast_region_holds_it() -> None:
    body = htmx.body(htmx.p("x"), toast_region())
    page = htmx.document(page_head("T", base="/"), body, lang="en")
    assert f'id="{TOASTS.id}"' in render(page)


def test_dialog_is_labelled_and_closed_by_its_button() -> None:
    html = render(dialog(htmx.p("Hello"), id=BOX, title="Edit item"))
    assert f'<dialog id="{BOX.id}"' in html
    assert f'aria-labelledby="{BOX.id}-title"' in html
    assert f'id="{BOX.id}-title"' in html
    assert 'command="close"' in html
    assert f'commandfor="{BOX.id}"' in html
    assert f'id="{dialog_body(BOX).id}"' in html
    assert "Hello" in html
    assert "Dismiss" in render(dialog(id=BOX, title="T", close_label="Dismiss"))


def test_open_dialog_pairs_with_its_dialog() -> None:
    html = render(open_dialog("Open", target=BOX))
    assert 'command="show-modal"' in html
    assert f'commandfor="{BOX.id}"' in html
    assert "hx-get" not in html


def test_open_dialog_takes_an_id_and_data_as_a_button_does() -> None:
    html = render(open_dialog("Open", target=BOX, id="opener", data={"x": "1"}))
    assert 'id="opener"' in html
    assert 'data-x="1"' in html
    assert "disabled" not in html
    with pytest.raises(MarkupError, match="Button id"):
        open_dialog("Open", target=BOX, id="a b")
    with pytest.raises(TypeError):
        open_dialog("Open", target=BOX, class_="mine")  # pyright: ignore[reportCallIssue]
    with pytest.raises(TypeError):
        open_dialog("Open", target=BOX, disabled=True)  # pyright: ignore[reportCallIssue]
    # the marker of a dialog which loads stays beside the data given
    loading = render(
        open_dialog(
            "Open",
            target=BOX,
            data={"x": "1"},
            load_endpoint="item/1",
        )
    )
    assert 'data-x="1"' in loading
    assert f"data-{DIALOG_LOAD}" in loading


def test_open_dialog_loads_into_the_body() -> None:
    html = render(open_dialog("Open", target=BOX, load_endpoint="item/1"))
    assert 'hx-get="item/1"' in html
    assert f'hx-target="{dialog_body(BOX).selector}"' in html
    assert 'command="show-modal"' in html
    # the invoker is never disabled while the request runs, a disabled one does not open the dialog
    assert "hx-disable" not in html
    # a second click while the content loads is dropped; with nothing to load there is no request
    assert 'hx-sync="this:drop"' in html
    assert "hx-sync" not in render(open_dialog("Open", target=BOX))


def test_open_dialog_has_the_size_of_a_button() -> None:
    assert render(open_dialog("Open", target=BOX, size="small")) != render(
        open_dialog("Open", target=BOX)
    )
    assert render(open_dialog("Open", target=BOX)) == render(
        open_dialog("Open", target=BOX, size="medium")
    )
    with pytest.raises(MarkupError, match="size"):
        open_dialog("Open", target=BOX, size="huge")  # pyright: ignore[reportArgumentType]


def test_paging_counts_pages() -> None:
    assert Paging(total=0, per_page=10).count == 1
    assert Paging(total=10, per_page=10).count == 1
    assert Paging(total=11, per_page=10).count == 2
    assert Paging(total=25, per_page=10, number=3).count == 3
    assert Paging(total=25, per_page=10).number == 1


@pytest.mark.parametrize(
    ("total", "per_page", "number"),
    [(25, 10, 4), (0, 10, 2), (5, 10, 0), (-1, 10, 1), (5, 0, 1), (5, 10, -1)],
)
def test_paging_refuses_invalid_input(total: int, per_page: int, number: int) -> None:
    with pytest.raises((ValueError, ValidationError)):
        Paging(total=total, per_page=per_page, number=number)


def test_paging_cannot_be_beyond_its_count_by_any_way_of_making_it() -> None:
    paging = Paging(total=25, per_page=10, number=3)
    values = {"total": 25, "per_page": 10, "number": 4}
    with pytest.raises(ValueError):
        paging.updating(number=4)

    with pytest.raises(ValueError):
        copy.replace(paging, number=4)

    with pytest.raises(ValueError):
        Paging.validate(values)

    with pytest.raises(ValueError):
        Paging.from_mapping(values)

    with pytest.raises(ValueError):
        Paging.from_json('{"total": 25, "per_page": 10, "number": 4}')

    # the page is checked against what the update leaves, not against what it was
    with pytest.raises(ValueError):
        paging.updating(total=5)

    with pytest.raises((ValueError, ValidationError)):
        paging.updating(per_page=0)

    assert paging.updating(number=2).number == 2
    assert copy.replace(paging, total=15, number=2) == Paging(total=15, per_page=10, number=2)
    assert Paging.validate({"total": 25, "per_page": 10}) == Paging(total=25, per_page=10)
    assert copy.copy(paging) == paging
    assert copy.deepcopy(paging) == paging


def test_paging_fields_cannot_be_assigned() -> None:
    paging = Paging(total=25, per_page=10)
    with pytest.raises(AttributeError):
        paging.number = 9  # pyright: ignore[reportAttributeAccessIssue]


def test_paging_slices_items_and_steps_from_its_own_size() -> None:
    items = list(range(25))
    assert Paging(total=25, per_page=10, number=1).slice(items) == items[0:10]
    assert Paging(total=25, per_page=10, number=3).slice(items) == items[20:25]
    assert Paging(total=0, per_page=10).slice([]) == []
    middle = Paging(total=25, per_page=10, number=2)
    assert (middle.previous, middle.next) == (1, 3)
    assert Paging(total=25, per_page=10).previous is None
    assert Paging(total=25, per_page=10, number=3).next is None


def test_pagination_on_first_page_disables_previous() -> None:
    html = render(pagination(Paging(total=25, per_page=10), endpoint="items", target=BOX))
    assert 'aria-label="Pagination"' in html
    assert "Page 1 of 3" in html
    assert html.count("disabled") == 1
    assert html.index("disabled") < html.index("Page 1")
    assert 'hx-get="items?page=2"' in html
    assert f'hx-target="{BOX.selector}"' in html
    assert "hx-push-url" not in html


def test_pagination_buttons_have_ids_of_their_target_so_the_focus_stays_on_the_one_used() -> None:
    html = render(pagination(Paging(total=25, per_page=10, number=2), endpoint="items", target=BOX))
    assert f'id="{BOX.id}-previous"' in html
    assert f'id="{BOX.id}-next"' in html
    assert 'hx-sync="this:drop"' in html
    assert "hx-disable" not in html


def test_pagination_refuses_a_status_it_cannot_format() -> None:
    for status in (
        "Page {num}",
        "Page {} of {count}",
        "Page {number",
        "{number!x}",
        # an index and an attribute of a number: a TypeError and an AttributeError
        "{number[0]}",
        "{number.nope}",
    ):
        with pytest.raises(MarkupError, match="can only use"):
            pagination(
                Paging(total=25, per_page=10, number=2), endpoint="items", target=BOX, status=status
            )


def test_the_chevrons_of_a_pagination_turn_around_with_the_text() -> None:
    html = render(pagination(Paging(total=30, per_page=10), endpoint="/items", target="#items"))
    assert re.search(r"<nav [^>]*data-mirrored", html)


def test_pagination_words_are_parameters() -> None:
    html = render(
        pagination(
            Paging(total=25, per_page=10, number=2),
            endpoint="items",
            target=BOX,
            previous_label="Wstecz",
            next_label="Dalej",
            label="Strony",
            status="Strona {number} z {count}",
        )
    )
    assert ">Wstecz<" in html
    assert ">Dalej<" in html
    assert 'aria-label="Strony"' in html
    assert "Strona 2 z 3" in html
    assert "Previous" not in html


def test_pagination_in_the_middle_loads_both_neighbours() -> None:
    html = render(
        pagination(Paging(total=25, per_page=10, number=2), endpoint="items", target="#list")
    )
    assert 'hx-get="items?page=1"' in html
    assert 'hx-get="items?page=3"' in html
    assert 'hx-target="#list"' in html
    assert "hx-push-url" not in html
    assert "disabled" not in html


def test_pagination_on_last_page_disables_next() -> None:
    html = render(pagination(Paging(total=25, per_page=10, number=3), endpoint="items", target=BOX))
    assert html.count("disabled") == 1
    assert html.index("Page 3") < html.index("disabled")
    assert 'hx-get="items?page=2"' in html


def test_pagination_of_one_page_disables_both() -> None:
    html = render(pagination(Paging(total=3, per_page=10), endpoint="items", target=BOX))
    assert html.count("disabled") == 2
    assert "hx-get" not in html
    assert "Page 1 of 1" in html


def test_pagination_continues_a_query_and_encodes_the_parameter() -> None:
    html = render(
        pagination(Paging(total=25, per_page=10), endpoint="items?q=a%20b&sort=name", target=BOX)
    )
    assert 'hx-get="items?q=a%20b&amp;sort=name&amp;page=2"' in html
    html = render(
        pagination(Paging(total=25, per_page=10), endpoint="items", target=BOX, param="p&x")
    )
    assert 'hx-get="items?p%26x=2"' in html


def test_pagination_puts_the_query_before_the_fragment() -> None:
    html = render(pagination(Paging(total=25, per_page=10), endpoint="items#list", target=BOX))
    assert 'hx-get="items?page=2#list"' in html
    html = render(pagination(Paging(total=25, per_page=10), endpoint="items?q=a#list", target=BOX))
    assert 'hx-get="items?q=a&amp;page=2#list"' in html
    html = render(pagination(Paging(total=25, per_page=10), endpoint="/a/items?q=1", target=BOX))
    assert 'hx-get="/a/items?q=1&amp;page=2"' in html
    with pytest.raises(MarkupError, match="not an address"):
        pagination(Paging(total=25, per_page=10), endpoint="http://[::1/x", target=BOX)


def test_pagination_needs_a_parameter() -> None:
    with pytest.raises(MarkupError):
        pagination(Paging(total=25, per_page=10), endpoint="items", target=BOX, param="")


def test_editable_loads_the_form_in_place() -> None:
    html = render(editable(htmx.span("Value"), id=BOX, endpoint="item/edit"))
    assert f'id="{BOX.id}"' in html
    assert "Value" in html
    assert 'hx-get="item/edit"' in html
    assert f'hx-target="{BOX.selector}"' in html
    assert 'hx-swap="outerHTML"' in html
    assert ">Edit<" in html
    assert ">Rename<" in render(editable("v", id=BOX, endpoint="e", edit_label="Rename"))


def test_edit_form_saves_and_cancels_in_place() -> None:
    html = render(
        edit_form(
            htmx.input(name="title"),
            id=BOX,
            endpoint="item",
            cancel_endpoint="item/view",
            method="patch",
        )
    )
    assert f'<form id="{BOX.id}"' in html
    assert 'hx-patch="item"' in html
    assert f'hx-target="{BOX.selector}"' in html
    assert html.count('hx-swap="outerHTML"') == 2
    assert 'type="submit"' in html
    assert ">Save<" in html
    assert 'hx-get="item/view"' in html
    assert ">Cancel<" in html
    labelled = render(
        edit_form(
            htmx.input(name="a"),
            id=BOX,
            endpoint="s",
            cancel_endpoint="c",
            save_label="Zapisz",
            cancel_label="Anuluj",
        )
    )
    assert ">Zapisz<" in labelled
    assert ">Anuluj<" in labelled
    assert 'hx-put="' in render(
        edit_form(htmx.input(name="a"), id=BOX, endpoint="s", cancel_endpoint="c")
    )


def test_edit_form_refuses_invalid_input() -> None:
    with pytest.raises(MarkupError):
        edit_form(id=BOX, endpoint="item", cancel_endpoint="item/view")

    with pytest.raises(MarkupError):
        edit_form(htmx.input(name="a"), id=BOX, endpoint="s", cancel_endpoint="c", method="delete")  # pyright: ignore[reportArgumentType]


def test_dialog_title_takes_the_level_of_its_place_and_stays_the_label() -> None:
    assert f'<h2 id="{BOX.id}-title">' in render(dialog(id=BOX, title="T"))
    html = render(dialog(id=BOX, title="T", heading_level=4))
    assert f'<h4 id="{BOX.id}-title">T</h4>' in html
    with pytest.raises(MarkupError, match="2, 3, 4, 5, 6"):
        dialog(id=BOX, title="T", heading_level=7)  # pyright: ignore[reportArgumentType]
    assert f'aria-labelledby="{BOX.id}-title"' in html


def test_the_dialog_head_style_matches_a_title_of_any_level() -> None:
    assert " > :is(h2, h3, h4, h5, h6)" in str(_DIALOG_HEAD.css)


def test_the_client_script_returns_the_focus_of_a_dismissed_toast_to_where_it_was() -> None:

    script = client_source()
    assert '"focusin"' in script
    assert "lastOutside" in script


def test_edit_form_marks_itself_and_its_cancel_for_the_escape_key() -> None:
    html = render(edit_form(htmx.input(name="a"), id=BOX, endpoint="s", cancel_endpoint="c"))
    assert html.count(f"data-{EDIT_FORM}") == 1
    assert html.startswith(f'<form id="{BOX.id}" data-{EDIT_FORM}=""')
    # the mark is on the Cancel button, the one which loads ``cancel``
    assert 'hx-get="c"' in html.split(f"data-{EDIT_CANCEL}")[1]
    assert html.count(f"data-{EDIT_CANCEL}") == 1
    assert (EDIT_FORM, EDIT_CANCEL) == ("edit-form", "edit-cancel")


def test_the_client_cancels_an_edit_form_on_escape_unless_handled_or_composing() -> None:
    script = client_source()
    assert "event.defaultPrevented" in script
    assert "event.isComposing" in script
    assert 'event.key !== "Escape"' in script


def test_editable_and_its_form_take_the_id_as_a_text_or_a_target() -> None:
    plain = render(editable("v", id="box", endpoint="e"))
    assert plain == render(editable("v", id=BOX, endpoint="e"))
    fields = htmx.input(name="a")
    assert render(edit_form(fields, id="box", endpoint="s", cancel_endpoint="c")) == render(
        edit_form(fields, id=BOX, endpoint="s", cancel_endpoint="c")
    )
    for bad in ("1a", "a.b", "a b"):
        with pytest.raises(MarkupError):
            editable("v", id=bad, endpoint="e")

        with pytest.raises(MarkupError):
            edit_form(fields, id=bad, endpoint="s", cancel_endpoint="c")


def test_open_dialog_takes_the_dialog_as_a_target_only() -> None:
    with pytest.raises(AttributeError):
        open_dialog("Open", target="box")  # pyright: ignore[reportArgumentType]

    assert 'commandfor="box"' in render(open_dialog("Open", target=BOX))


def test_escape_in_an_open_layer_within_the_form_is_left_to_the_layer() -> None:
    script = client_source()
    assert 'closest?.(":popover-open, dialog[open]")' in script
    assert "form?.contains(layer)" in script


def test_a_toast_has_the_icon_of_its_tone_and_one_edge_for_all() -> None:
    sheet = compact(STYLES.merged(TONE_STYLES))
    assert "border:1px solid var(--pv-border)" in sheet
    assert "border-color" not in sheet
    for tone, color in (
        ("info", "--pv-icon"),
        ("success", "--pv-ok"),
        ("warning", "--pv-warn"),
        ("error", "--pv-bad"),
    ):
        html = render(toast("x", tone=tone))  # pyright: ignore[reportArgumentType]
        assert "<svg" in html
        assert 'aria-hidden="true"' in html
        assert f"color:var({color})" in sheet


@pytest.mark.parametrize("scheme", [0, 1], ids=["light", "dark"])
def test_the_icon_of_a_toast_is_seen_on_its_surface(scheme: int) -> None:
    colors = scheme_values(scheme)
    for token in ("--pv-icon", "--pv-ok", "--pv-warn", "--pv-bad"):
        assert contrast(colors[token], colors["--pv-surface"]) >= 3, token


def test_a_toast_title_is_read_before_its_text_in_the_one_notice() -> None:
    html = render(toast("Changes apply later.", title="Role saved", tone="success"))
    assert html.index("Role saved") < html.index("Changes apply later.")
    # one notice, one announcement: no role or live region of its own for a status
    assert html.count("Role saved") == 1
    assert "role=" not in html
    assert "aria-live" not in html
    alert = render(toast("Name is taken.", title="Could not save", tone="error"))
    assert alert.count('role="alert"') == 1
    assert alert.index("Could not save") < alert.index("Name is taken.")


def test_a_toast_without_a_title_writes_none_and_a_blank_one_is_refused() -> None:
    assert "Role saved" not in render(toast("x"))
    with pytest.raises(MarkupError, match="toast title"):
        toast("x", title=" ")


def test_a_toast_shows_its_action_before_the_dismiss_button() -> None:
    link = htmx.a("Retry", href="/retry")
    html = render(toast("x", tone="error", action=link))
    assert html.index("Retry") < html.index(f"data-{TOAST_DISMISS}")
    assert 'href="/retry"' in html
    assert "Retry" not in render(toast("x", tone="error"))
    assert "color:var(--pv-accent-fg)" in compact(STYLES)


def test_an_action_on_a_toast_which_fades_is_refused() -> None:
    link = htmx.a("Retry", href="/retry")
    for tone in ("info", "success"):
        with pytest.raises(MarkupError, match="action is given"):
            toast("x", tone=tone, action=link)  # pyright: ignore[reportArgumentType]
    assert "Retry" in render(toast("x", duration="persistent", action=link))


def test_a_toast_takes_its_title_and_action_by_keyword_only() -> None:
    with pytest.raises(TypeError):
        toast("x", "Title")  # pyright: ignore[reportCallIssue]
