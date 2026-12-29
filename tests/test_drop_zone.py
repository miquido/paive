import re
from collections.abc import Callable, Mapping, MutableSequence, Sequence
from html.parser import HTMLParser
from typing import Final

import pytest
from haiway import ValidationError, ctx

from paive import Formats, ui
from paive._hooks import (
    DROP_ZONE_DRAGGING,
    DROP_ZONE_PROCESSING,
    DROP_ZONE_SENDING,
    DROP_ZONE_SHARE,
    DROP_ZONE_UPLOADING,
    SLIDE,
)
from paive.branding import asset_text
from paive.components import DROP_ZONE, ChatAttachments
from paive.components import _drop_zone as zone
from paive.components._base import ERROR_PAINT, STATE_MOTION
from paive.components._fields import FILE_INPUT
from paive.markup import MarkupError, Node, Style, render
from paive.texts import Texts

HOSTILE = '"><script>alert(1)</script>'


def test_a_drop_zone_wraps_a_real_file_input() -> None:
    html = render(
        ui.drop_zone(
            "Files",
            name="docs",
            accept=(".pdf", "image/*"),
            max_size=1000,
            max_files=3,
            required=True,
            hint="h",
        )
    )
    assert html.startswith(f"<div data-{DROP_ZONE}=")
    assert 'type="file"' in html
    assert 'name="docs"' in html
    assert 'accept=".pdf,image/*"' in html
    assert "multiple" in html
    assert "required" in html
    assert f'data-{DROP_ZONE}-accept=".pdf,image/*"' in html
    assert f'data-{DROP_ZONE}-max-size="1000"' in html
    assert f'data-{DROP_ZONE}-max-files="3"' in html
    assert f'data-{DROP_ZONE}-wrong-type="{{name}} is not a type of file this field takes."' in html
    assert f'data-{DROP_ZONE}-too-large="{{name}} is larger than {{limit}}."' in html
    assert f'data-{DROP_ZONE}-too-many="Too many files - the limit is {{limit}}."' in html
    assert f'data-{DROP_ZONE}-busy="Files can be added once the upload has ended."' in html
    assert f'data-{DROP_ZONE}-not-sent="The files were not sent. Try again."' in html
    not_received = "The answer was not received. Check whether the files were saved."
    assert f'data-{DROP_ZONE}-not-received="{not_received}"' in html
    # the word drawn as a link is a part of the sentence, and a drop has its own while it is due
    assert "Drop files here or <span>browse</span>" in html
    assert re.search(r'<span aria-hidden="true" class="[^"]+">Drop to upload</span>', html)
    # the prompt and the hint describe the input, and so does the error, which is always there
    assert 'aria-describedby="pv-docs-prompt pv-docs-hint pv-docs-error"' in html
    assert 'id="pv-docs-error"' in html
    assert 'role="alert"' in html
    assert '<ul hidden=""' in html or "<ul hidden" in html
    assert 'for="pv-docs"' in html
    assert 'aria-label="Remove {name}"' in html


def test_a_drop_zone_without_limits_carries_only_what_it_is_given() -> None:
    html = render(ui.drop_zone("Files", name="docs"))
    for part in ("accept", "max-size"):
        assert f"data-{DROP_ZONE}-{part}" not in html

    # one file is the default: a single-file input
    assert f'data-{DROP_ZONE}-max-files="1"' in html
    assert "multiple" not in html


def test_the_number_of_files_makes_the_input_single_or_multiple() -> None:
    single = render(ui.drop_zone("Files", name="docs", max_files=1))
    assert " multiple" not in single
    assert f'data-{DROP_ZONE}-max-files="1"' in single

    several = render(ui.drop_zone("Files", name="docs", max_files=4))
    assert " multiple" in several
    assert f'data-{DROP_ZONE}-max-files="4"' in several

    unlimited = render(ui.drop_zone("Files", name="docs", max_files=None))
    assert " multiple" in unlimited
    assert f"data-{DROP_ZONE}-max-files" not in unlimited


def test_the_error_of_the_server_is_written_and_escaped() -> None:
    html = render(ui.drop_zone("Files", name="docs", error=HOSTILE, hint=HOSTILE))
    assert HOSTILE not in html
    assert 'aria-invalid="true"' in html
    assert "&lt;script&gt;" in html


def test_a_label_and_a_hint_are_escaped() -> None:
    assert HOSTILE not in render(ui.drop_zone(HOSTILE, name="d", prompt=HOSTILE))


def test_the_texts_given_win() -> None:
    html = render(
        ui.drop_zone(
            "F",
            name="f",
            prompt="Upuść pliki",
            remove_label="Usuń {name}!",
            cancel_label="Przerwij {name}!",
        )
    )
    assert "Upuść pliki" in html
    assert 'aria-label="Usuń {name}!"' in html
    assert 'aria-label="Przerwij {name}!"' in html
    # a text without a place for the name is followed by it
    named = render(ui.drop_zone("F", name="f", remove_label="Usuń", cancel_label="Przerwij"))
    assert 'aria-label="Usuń {name}"' in named
    assert 'aria-label="Przerwij {name}"' in named


@pytest.mark.asyncio
async def test_the_context_words_every_text() -> None:
    texts = Texts(
        drop_zone_prompt="P0",
        drop_zone_remove_label="R {name}",
        drop_zone_cancel_label="C {name}",
        drop_zone_uploading="U0",
        drop_zone_processing="G0",
        drop_zone_progress_label="B {name}",
        drop_zone_wrong_type="T {name}",
        drop_zone_too_large="L {name} {limit}",
        drop_zone_too_many="M {limit}",
        drop_zone_busy=f"W {HOSTILE}",
        drop_zone_not_sent=f"N {HOSTILE}",
        drop_zone_not_received=f"A {HOSTILE}",
    )
    async with ctx.scope("test", texts):
        html = render(ui.drop_zone("F", name="f"))

    assert "P0" in html
    # the remove button of a file held and of a file refused
    assert html.count('aria-label="R {name}"') == 2
    assert 'aria-label="C {name}"' in html
    assert ">U0</span>" in html
    assert ">G0</span>" in html
    assert 'aria-label="B {name}"' in html
    assert f'data-{DROP_ZONE}-wrong-type="T {{name}}"' in html
    assert f'data-{DROP_ZONE}-too-large="L {{name}} {{limit}}"' in html
    assert f'data-{DROP_ZONE}-too-many="M {{limit}}"' in html
    assert f'data-{DROP_ZONE}-busy="W &quot;&gt;&lt;script&gt;' in html
    assert f'data-{DROP_ZONE}-not-sent="N &quot;&gt;&lt;script&gt;' in html
    assert f'data-{DROP_ZONE}-not-received="A &quot;&gt;&lt;script&gt;' in html
    assert HOSTILE not in html


DROP = "Drop to upload"


@pytest.mark.asyncio
async def test_a_prompt_of_the_application_is_written_as_it_was() -> None:
    # neither the word drawn as a link nor the English text of a drop comes into it
    given = render(ui.drop_zone("F", name="f", prompt="Add {files} or browse"))
    assert '<span id="pv-f-prompt">Add {files} or browse</span>' in given
    assert DROP not in given

    async with ctx.scope("test", Texts(drop_zone_prompt="Upuść pliki")):
        worded = render(ui.drop_zone("F", name="f"))

    assert '<span id="pv-f-prompt">Upuść pliki</span>' in worded
    assert DROP not in worded


@pytest.mark.asyncio
async def test_the_word_of_a_prompt_and_the_text_of_a_drop_are_worded() -> None:
    texts = Texts(
        drop_zone_prompt="Upuść lub {browse}!",
        drop_zone_browse_text="wybierz <b>",
        drop_zone_drop_text="Puść",
    )
    async with ctx.scope("test", texts):
        html = render(ui.drop_zone("F", name="f"))
        own = render(ui.drop_zone("F", name="f", prompt="{browse} {browse}", drop_text="Tu"))

    assert ">Upuść lub <span>wybierz &lt;b&gt;</span>!</span>" in html
    assert ">Puść</span>" in html
    assert "><span>wybierz &lt;b&gt;</span> {browse}</span>" in own
    assert ">Tu</span>" in own
    assert "Puść" not in own


def test_a_message_which_the_client_cannot_fill_is_refused() -> None:
    for field, template in (
        ("drop_zone_remove_label", "{limit}"),
        ("drop_zone_remove_label", " "),
        ("drop_zone_cancel_label", "{limit}"),
        ("drop_zone_cancel_label", " "),
        ("drop_zone_uploading", " "),
        ("drop_zone_processing", " "),
        ("drop_zone_progress_label", "{limit}"),
        ("drop_zone_progress_label", " "),
        ("drop_zone_wrong_type", "{limit}"),
        ("drop_zone_too_large", "{size}"),
        ("drop_zone_too_large", "{name!r}"),
        ("drop_zone_too_many", "{name}"),
        ("drop_zone_too_many", "{limit:>3}"),
        ("drop_zone_prompt", " "),
        ("drop_zone_browse_text", " "),
        ("drop_zone_drop_text", " "),
        ("drop_zone_busy", " "),
        ("drop_zone_not_sent", " "),
        ("drop_zone_not_received", " "),
    ):
        with pytest.raises(ValidationError, match=field):
            Texts(**{field: template})

    for given in (
        {"remove_label": "{other}"},
        {"remove_label": " "},
        {"cancel_label": "{other}"},
        {"cancel_label": " "},
        {"prompt": " "},
        {"drop_text": " "},
    ):
        with pytest.raises(MarkupError):
            ui.drop_zone("F", name="f", **given)


def test_a_literal_which_would_read_as_a_placeholder_is_refused_when_the_texts_are_made() -> None:
    for field, template in (
        ("drop_zone_too_many", "{{limit}} {limit}"),
        ("drop_zone_wrong_type", "{{name}} is not taken"),
        ("drop_zone_too_large", "{{limit}} {name}"),
        ("drop_zone_remove_label", "{{name}} {name}"),
        ("drop_zone_cancel_label", "{{name}} {name}"),
        ("drop_zone_progress_label", "{{name}} {name}"),
        ("drop_zone_wrong_type", "{"),
    ):
        with pytest.raises(ValidationError, match=field):
            Texts(**{field: template})


def test_a_literal_which_would_read_as_a_placeholder_is_refused_for_the_call() -> None:
    for given in ({"remove_label": "{{name}} {name}"}, {"cancel_label": "{{name}} {name}"}):
        with pytest.raises(MarkupError):
            ui.drop_zone("F", name="f", **given)


def test_the_limits_and_the_types_are_checked() -> None:
    for bad in (HOSTILE, "pdf", "image/", ".p df"):
        with pytest.raises(MarkupError):
            ui.drop_zone("F", name="f", accept=(bad,))

    with pytest.raises(MarkupError, match="list"):
        ui.drop_zone("F", name="f", accept=".pdf")

    for size in (0, -1, True, 1.5):
        with pytest.raises(MarkupError, match="max_size"):
            ui.drop_zone("F", name="f", max_size=size)  # pyright: ignore[reportArgumentType]

    for files in (0, -1, True, 2.0):
        with pytest.raises(MarkupError, match="max_files"):
            ui.drop_zone("F", name="f", max_files=files)  # pyright: ignore[reportArgumentType]

    with pytest.raises(MarkupError):
        ui.drop_zone("F", name="f", id="1 bad")

    with pytest.raises(MarkupError):
        ui.drop_zone(" ", name="f")


def test_a_disabled_zone_disables_its_input() -> None:
    assert "disabled" in render(ui.drop_zone("F", name="f", disabled=True))


def _carried(html: str) -> Mapping[str, str | None]:
    # the attributes of the root of the zone, as the browser reads them (unescaped)
    roots: MutableSequence[Mapping[str, str | None]] = []

    class Reader(HTMLParser):
        def handle_starttag(self, tag: str, attrs: Sequence[tuple[str, str | None]]) -> None:
            given: Mapping[str, str | None] = dict(attrs)
            if f"data-{DROP_ZONE}" in given:
                roots.append(given)

    Reader().feed(html)
    (root,) = roots
    return root


def _sizes(root: Mapping[str, str | None]) -> Sequence[str | None]:
    return [
        root.get(f"data-{DROP_ZONE}-{part}")
        for part in (
            "kilobyte",
            "megabyte",
            "bytes-text",
            "kilobytes-text",
            "megabytes-text",
            "decimal-mark",
            "group-mark",
        )
    ]


ZONES: Final = {
    "drop_zone": lambda: ui.drop_zone("Files", name="docs"),
    "chat_composer": lambda: ui.chat_composer(
        endpoint="/send", target="#log", attachments=ChatAttachments()
    ),
}


@pytest.mark.asyncio
@pytest.mark.parametrize("zone", ZONES.values(), ids=ZONES.keys())
async def test_a_zone_carries_the_rule_of_a_size_in_the_words_and_marks_of_the_context(
    zone: Callable[[], Node],
) -> None:
    # the client writes the size of a file held by these, as the server writes a chip's
    assert _sizes(_carried(render(zone()))) == [
        "1000",
        "1000000",
        "{size} byte",
        "{size} kB",
        "{size} MB",
        ".",
        " ",
    ]
    texts = Texts(
        file_size_bytes_text=f"{HOSTILE} {{size}}",
        file_size_kilobytes_text="{size} kB & more",
        file_size_megabytes_text="{{x}} {size} MB",
    )
    for group in ("\u00a0", "\u202f", "'", ""):
        async with ctx.scope("test", texts, Formats(decimal_mark=",", group_mark=group)):
            html = render(zone())

        assert HOSTILE not in html
        assert _sizes(_carried(html)) == [
            "1000",
            "1000000",
            f"{HOSTILE} {{size}}",
            "{size} kB & more",
            # a literal brace goes to the client as it is shown
            "{x} {size} MB",
            ",",
            group,
        ]


def _rule(style: Style, suffix: str, /) -> str:
    # the declarations of the rule of ``style`` whose selector ends the class with ``suffix``
    return style.css.split(f".{style.name}{suffix}{{", 1)[1].split("}", 1)[0].replace(": ", ":")


def test_the_zone_is_a_dashed_box_of_eight_rem_with_a_state_for_each_look() -> None:
    box = zone._ZONE
    rest = _rule(box, "")
    assert "min-height:8rem" in rest
    assert "border:1px dashed var(--pv-border-strong)" in rest
    assert "border-radius:var(--pv-radius-lg)" in rest
    assert "background:var(--pv-surface)" in rest
    assert "font-size:0.875rem;line-height:calc(20 / 14)" in rest
    hover = _rule(box, ":hover")
    assert "background:var(--pv-fill-ghost-hover)" in hover
    assert "border-color:var(--pv-muted)" in hover
    assert "background:var(--pv-fill-ghost-pressed)" in _rule(box, ":active")
    assert f"transition:{STATE_MOTION}" in rest
    # the ring of the keyboard only, not of a click which focuses the input
    ring = _rule(box, ":has(input:focus-visible)")
    assert "outline:2px solid var(--pv-focus);outline-offset:2px" in ring
    assert ":focus-within" not in box.css
    # the root carries the drag, the box below it shows it
    dragging = _rule(zone._ROOT, f"[data-{DROP_ZONE_DRAGGING}] > div")
    assert "border-color:light-dark(var(--pv-accent), var(--pv-accent-fg))" in dragging
    # a light accent ground, a mix of the soft accent
    assert "background:color-mix(in srgb, var(--pv-accent-soft) 50%, var(--pv-surface))" in dragging
    disabled = _rule(box, ":has(input:disabled)")
    assert "border-color:var(--pv-border)" in disabled
    assert "color:var(--pv-text-disabled)" in disabled
    assert "background:var(--pv-surface)" in disabled
    assert "color:var(--pv-text-disabled)" in _rule(zone._ROOT, ":has(input:disabled) > label")


def test_a_zone_whose_files_are_sent_has_the_quiet_look_of_a_disabled_one() -> None:
    box = zone._ZONE
    sending = ':has(input[aria-disabled="true"])'
    quiet = "background:var(--pv-surface);border-color:var(--pv-border);cursor:not-allowed"
    assert quiet in _rule(box, ":has(input:disabled)")
    assert quiet in _rule(box, sending)
    # its prompt stays readable
    assert ";color:" not in f";{_rule(box, sending)}"
    label = _rule(zone._ROOT, ":has(input:disabled) > label")
    assert _rule(zone._ROOT, f"{sending} > label") == label
    # and so is its input, which is not disabled itself
    for part in ("", "::file-selector-button"):
        assert _rule(FILE_INPUT, f':is(:disabled, [aria-disabled="true"]){part}')


def test_a_composer_says_nothing_of_its_upload_in_the_error_of_its_files() -> None:
    composer = render(ui.chat_composer(endpoint="/s", target="#l", attachments=ChatAttachments()))
    assert f"data-{DROP_ZONE}-busy" not in composer
    assert f"data-{DROP_ZONE}-not-sent" not in composer
    assert f"data-{DROP_ZONE}-not-received" not in composer


def test_a_file_row_is_a_tile_of_an_icon_a_name_over_its_size_and_a_small_ghost_button() -> None:
    row = _rule(zone._ROW, "")
    assert "display:flex" in row
    assert "align-items:flex-start" in row
    assert "gap:0.5rem" in row
    assert "background:var(--pv-fill-subtle)" in row
    assert "border-radius:var(--pv-radius)" in row
    assert "padding:0.5rem" in row
    icon = _rule(zone._ROW, " > svg")
    assert "margin-top:0.125rem" in icon
    assert "color:var(--pv-icon)" in icon
    assert "font-size:0.875rem;line-height:calc(16 / 14)" in _rule(zone._ROW_NAME, "")
    size = _rule(zone.FILE_SIZE, "")
    assert "font-size:0.75rem;line-height:calc(16 / 12)" in size
    assert "color:var(--pv-muted)" in size
    # the buttons are the ghost icon button of 1.5rem, with corners of 4px in the icon colour
    assert "width:1.5rem" in "".join(style.css for style in zone.FILE_BUTTON)
    button = _rule(zone._ROW_BUTTON, "")
    assert "border-radius:var(--pv-radius-sm)" in button
    assert "color:var(--pv-icon)" in button
    html = render(ui.drop_zone("Files", name="files"))
    assert all(style.name in html for style in (*zone.FILE_BUTTON, zone._ROW_BUTTON))


def test_the_lists_are_below_the_zone_their_files_a_little_apart() -> None:
    assert "margin:0.5rem 0 0" in _rule(zone._LIST, "")
    assert "margin-bottom:0.25rem" in _rule(zone._LIST, " > li:not(:last-child)")
    # the refused files follow the files held as closely as one file follows another
    assert "margin-top:0.25rem" in _rule(zone._LIST, ":not([hidden]) ~ ul")
    html = render(ui.drop_zone("Files", name="files", hint="h"))
    box_end = html.index("</div>")
    # the label, the input and the notes are in the box, the lists after it
    assert html.index('for="pv-files"') < html.index('id="pv-files-error"') < box_end
    assert box_end < html.index('id="pv-files-files"') < html.index('id="pv-files-refused"')


def test_a_file_held_shows_its_size_at_rest_and_the_upload_in_flight() -> None:
    html = render(ui.drop_zone("Files", name="files"))
    item = html.split('data-drop-zone-part="item">', 1)[1].split("</template>", 1)[0]
    rest, flight = zone._AT_REST.name, zone._IN_FLIGHT.name
    assert f'data-drop-zone-part="size" class="{zone.FILE_SIZE.name} {rest}"' in item
    until, once = zone._UNTIL_SENT.name, zone._ONCE_SENT.name
    assert (
        f'data-loader="" class="{zone.FILE_SIZE.name} {zone._WORDS.name} {flight}">'
        f'<span class="{until}">Uploading</span><span class="{once}">Processing</span></span>'
    ) in item
    _shows_the_bar(item, zone._BAR.name)
    chip = render(ui.chat_composer(endpoint="/s", target="#l", attachments=ChatAttachments()))
    _shows_the_bar(chip, zone._CHIP_BAR.name)
    assert "Processing</span>" in chip
    remove = item.split('aria-label="Remove {name}"', 1)[1].split("</button>", 1)[0]
    assert 'data-drop-zone-part="remove"' in remove
    assert rest in remove
    assert '<line x1="4" y1="7" x2="20" y2="7">' in remove  # the bin
    cancel = item.split('aria-label="Cancel upload {name}"', 1)[1].split("</button>", 1)[0]
    assert 'data-drop-zone-part="cancel"' in cancel
    assert flight in cancel
    assert "display:none" in _rule(zone._AT_REST, f":is([data-{DROP_ZONE_UPLOADING}] *)")
    assert "display:none" in _rule(zone._IN_FLIGHT, f":not([data-{DROP_ZONE_UPLOADING}] *)")


def _shows_the_bar(html: str, track: str) -> None:
    # at rest, as the script fills it: named by the file, with its range and no value
    bar = html.split('role="progressbar"', 1)[1].split("</span></span>", 1)[0]
    assert 'aria-label="Upload of {name}"' in bar
    assert 'aria-valuemin="0" aria-valuemax="100"' in bar
    assert "aria-valuenow" not in bar
    assert f'data-loader="" class="{track} {zone._IN_FLIGHT.name}"' in bar
    assert bar.endswith(
        f'<span class="{zone._BAR_STRIPE.name}"></span><span class="{zone._BAR_FILL.name}">'
    )


def test_the_name_of_the_bar_without_a_place_for_the_name_is_followed_by_it() -> None:
    with ctx.updating(Texts(drop_zone_progress_label="Postęp")):
        assert 'aria-label="Postęp {name}"' in render(ui.drop_zone("F", name="f"))


def test_the_bar_of_an_upload_is_filled_only_while_a_part_of_it_is_sent() -> None:
    sending = f'[data-{DROP_ZONE_UPLOADING}="{DROP_ZONE_SENDING}"] *'
    processing = f'[data-{DROP_ZONE_UPLOADING}="{DROP_ZONE_PROCESSING}"] *'
    # one of the two words, the other keeping its room, and one of the two parts of the bar
    assert "visibility:hidden" in _rule(zone._UNTIL_SENT, f":is({processing})")
    assert "visibility:hidden" in _rule(zone._ONCE_SENT, f":not({processing})")
    assert "display:none" in _rule(zone._BAR_STRIPE, f":is({sending})")
    assert "display:none" in _rule(zone._BAR_FILL, f":not({sending})")
    fill = _rule(zone._BAR_FILL, "")
    assert f"width:calc(var({DROP_ZONE_SHARE}, 0) * 100%)" in fill
    # in the paint of the stripe, moved by a token, which less motion sets to 0s
    assert "background:light-dark(var(--pv-accent), var(--pv-accent-fg))" in fill
    assert "transition:width var(--pv-duration) var(--pv-ease)" in fill
    forced = zone._BAR_FILL.css.replace(": ", ":").split("forced-colors")[1]
    assert "background:Highlight" in forced


def test_the_bar_of_an_upload_runs_a_stripe_which_runs_at_half_speed_for_less_motion() -> None:
    bar = _rule(zone._BAR, "")
    assert "height:0.25rem" in bar
    assert "margin-top:0.375rem" in bar
    assert "background:var(--pv-border)" in bar
    assert "border-radius:calc(var(--pv-radius-sm) / 2)" in bar
    # ``SLIDE`` translates the stripe, and ``base.css`` turns the sign of that in a right-to-left
    # text: nothing forces the bar left to right
    assert "direction" not in bar
    stripe = zone._BAR_STRIPE.css.replace(": ", ":")
    assert "background:light-dark(var(--pv-accent), var(--pv-accent-fg))" in stripe
    assert "width:40%" in stripe.split("@media")[0]
    assert f"animation:{SLIDE} 1.2s" in stripe
    # it keeps moving for less motion, at half the speed: a stripe which stood still looks stuck
    slower = stripe.split("prefers-reduced-motion")[1].split("}")[0]
    assert f"animation:{SLIDE} 2.4s ease-in-out infinite" in slower
    assert "width" not in slower
    assert "opacity" not in slower
    base = asset_text("paive", "base.css")
    assert f"@keyframes {SLIDE} " in base
    slide = base.split(f"@keyframes {SLIDE} ")[1].split("\n}")[0]
    # from wholly off the start edge to wholly off the end edge of a bar of 250% of the stripe
    assert "translate: calc(var(--stripe-sign, 1) * -100%)" in slide
    assert "translate: calc(var(--stripe-sign, 1) * 250%)" in slide
    assert "margin" not in slide
    assert "[data-loader]:dir(rtl) {\n  --stripe-sign: -1;" in base


def test_a_file_refused_is_a_row_on_the_error_tint_with_its_reason_and_a_dismiss_button() -> None:
    html = render(ui.drop_zone("Files", name="files"))
    item = html.split('data-drop-zone-part="refused-item">', 1)[1].split("</template>", 1)[0]
    assert f'class="{zone._ROW.name} {zone._ROW_REFUSED.name}"' in item
    assert '<circle cx="12" cy="12" r="9">' in item  # the error icon
    assert f'data-drop-zone-part="reason" class="{zone._ROW_REASON.name}"' in item
    assert 'aria-label="Remove {name}"' in item
    assert 'data-drop-zone-part="dismiss"' in item
    assert '<ul hidden id="pv-files-refused" data-drop-zone-part="refused"' in html
    assert f"background:{ERROR_PAINT.soft}" in _rule(zone._ROW_REFUSED, "")
    assert f"color:{ERROR_PAINT.text}" in _rule(zone._ROW_REFUSED, " > svg")
    reason = _rule(zone._ROW_REASON, "")
    assert "font-size:0.75rem;line-height:calc(16 / 12)" in reason
    assert "font-weight:500" in reason
    assert f"color:{ERROR_PAINT.text}" in reason


def test_a_refused_chip_starts_with_the_error_icon_in_the_colour_of_its_edge() -> None:
    composer = render(ui.chat_composer(endpoint="/s", target="#l", attachments=ChatAttachments()))
    item = composer.split('data-drop-zone-part="refused-item">', 1)[1].split("</template>", 1)[0]
    assert item.startswith(f'<li class="{zone.CHIP.name} {zone._CHIP_REFUSED.name}"><svg')
    assert '<circle cx="12" cy="12" r="9">' in item
    assert f"border-color:{ERROR_PAINT.color}" in _rule(zone._CHIP_REFUSED, "")
    assert f"color:{ERROR_PAINT.color}" in _rule(zone._CHIP_REFUSED, " > svg")


def test_a_chip_clips_nothing_and_its_bar_is_clipped_by_the_corners_by_itself() -> None:
    # the focus ring of the button of a chip goes over its edge
    assert "overflow" not in _rule(zone.CHIP, "")
    bar = _rule(zone._CHIP_BAR, "")
    radius = "calc(var(--pv-radius) - 1px)"
    assert f"clip-path:inset(-1rem 0 0 round 0 0 {radius} {radius})" in bar


def test_a_drop_zone_lists_the_reason_of_a_refused_file_in_full_and_no_word_of_its_cause() -> None:
    html = render(ui.drop_zone("Files", name="files"))
    assert 'data-drop-zone-part="refused-item"' in html
    assert "-word=" not in html
    # the chips of a composer have the word of each cause
    composer = render(ui.chat_composer(endpoint="/s", target="#l", attachments=ChatAttachments()))
    assert composer.count("-word=") == 3


def test_a_file_input_is_drawn_as_a_secondary_button_and_a_muted_name() -> None:
    button = _rule(FILE_INPUT, "::file-selector-button")
    assert "height:2rem" in button
    assert "background:var(--pv-fill)" in button
    assert "border-radius:var(--pv-radius)" in button
    assert "font-weight:500" in button
    assert "color:var(--pv-muted)" in _rule(FILE_INPUT, "")
    assert "background:var(--pv-fill-hover)" in _rule(FILE_INPUT, ":hover::file-selector-button")
    assert "background:var(--pv-fill-pressed)" in _rule(FILE_INPUT, ":active::file-selector-button")
    # disabled, or shown so by a drop zone whose files are sent
    off = ':is(:disabled, [aria-disabled="true"])'
    disabled = _rule(FILE_INPUT, f"{off}::file-selector-button")
    assert "background:var(--pv-fill-disabled)" in disabled
    assert "color:var(--pv-text-disabled)" in disabled
    assert FILE_INPUT.name in render(ui.file_field("File", name="doc"))
    assert FILE_INPUT.name in render(ui.drop_zone("Files", name="files"))
