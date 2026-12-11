from collections.abc import Callable, Mapping, MutableSequence, Sequence
from html.parser import HTMLParser
from typing import Final

import pytest
from haiway import ValidationError, ctx

from paive import Formats, ui
from paive.components import DROP_ZONE, ChatAttachments
from paive.markup import MarkupError, Node, render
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
    assert "Drag files here or choose them" in html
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
    html = render(ui.drop_zone("F", name="f", prompt="Upuść pliki", remove_label="Usuń {name}!"))
    assert "Upuść pliki" in html
    assert 'aria-label="Usuń {name}!"' in html
    # a text without a place for the name is followed by it
    assert 'aria-label="Usuń {name}"' in render(ui.drop_zone("F", name="f", remove_label="Usuń"))


@pytest.mark.asyncio
async def test_the_context_words_every_text() -> None:
    texts = Texts(
        drop_zone_prompt="P0",
        drop_zone_remove_label="R {name}",
        drop_zone_wrong_type="T {name}",
        drop_zone_too_large="L {name} {limit}",
        drop_zone_too_many="M {limit}",
    )
    async with ctx.scope("test", texts):
        html = render(ui.drop_zone("F", name="f"))

    assert "P0" in html
    assert 'aria-label="R {name}"' in html
    assert f'data-{DROP_ZONE}-wrong-type="T {{name}}"' in html
    assert f'data-{DROP_ZONE}-too-large="L {{name}} {{limit}}"' in html
    assert f'data-{DROP_ZONE}-too-many="M {{limit}}"' in html


def test_a_message_which_the_client_cannot_fill_is_refused() -> None:
    for field, template in (
        ("drop_zone_remove_label", "{limit}"),
        ("drop_zone_remove_label", " "),
        ("drop_zone_wrong_type", "{limit}"),
        ("drop_zone_too_large", "{size}"),
        ("drop_zone_too_large", "{name!r}"),
        ("drop_zone_too_many", "{name}"),
        ("drop_zone_too_many", "{limit:>3}"),
        ("drop_zone_prompt", " "),
    ):
        with pytest.raises(ValidationError, match=field):
            Texts(**{field: template})

    for given in ({"remove_label": "{other}"}, {"remove_label": " "}, {"prompt": " "}):
        with pytest.raises(MarkupError):
            ui.drop_zone("F", name="f", **given)


def test_a_literal_which_would_read_as_a_placeholder_is_refused_when_the_texts_are_made() -> None:
    for field, template in (
        ("drop_zone_too_many", "{{limit}} {limit}"),
        ("drop_zone_wrong_type", "{{name}} is not taken"),
        ("drop_zone_too_large", "{{limit}} {name}"),
        ("drop_zone_remove_label", "{{name}} {name}"),
        ("drop_zone_wrong_type", "{"),
    ):
        with pytest.raises(ValidationError, match=field):
            Texts(**{field: template})


def test_a_literal_which_would_read_as_a_placeholder_is_refused_for_the_call() -> None:
    with pytest.raises(MarkupError):
        ui.drop_zone("F", name="f", remove_label="{{name}} {name}")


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
        chat_attachment_bytes_text=f"{HOSTILE} {{size}}",
        chat_attachment_kilobytes_text="{size} kB & more",
        chat_attachment_megabytes_text="{{x}} {size} MB",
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
