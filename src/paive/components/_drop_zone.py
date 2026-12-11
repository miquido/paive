from collections.abc import Mapping, Sequence, Set
from typing import Final, NamedTuple

from paive._context import state_of
from paive._hooks import (
    DROP_ZONE,
    DROP_ZONE_ACCEPT,
    DROP_ZONE_BYTES_TEXT,
    DROP_ZONE_DECIMAL_MARK,
    DROP_ZONE_DRAGGING,
    DROP_ZONE_GROUP_MARK,
    DROP_ZONE_ITEM,
    DROP_ZONE_KILOBYTE,
    DROP_ZONE_KILOBYTES_TEXT,
    DROP_ZONE_LIST,
    DROP_ZONE_MAX_FILES,
    DROP_ZONE_MAX_SIZE,
    DROP_ZONE_MEGABYTE,
    DROP_ZONE_MEGABYTES_TEXT,
    DROP_ZONE_NAME,
    DROP_ZONE_PART,
    DROP_ZONE_REMOVE,
    DROP_ZONE_SIZE,
    DROP_ZONE_TOO_LARGE,
    DROP_ZONE_TOO_MANY,
    DROP_ZONE_WRONG_TYPE,
)
from paive.components._base import Target, accessible_name, focus_ring, names_control
from paive.components._fields import (
    described,
    field_id,
    field_label,
    field_notes,
    verified_accept,
)
from paive.components._icons import icon
from paive.components._layout import MUTED
from paive.formatting import Formats, number
from paive.markup import MarkupError, Node, Style, Styles, htmx
from paive.texts import Texts, client_template

_NAME: Final = "name"
_LIMIT: Final = "limit"
_SIZE: Final = "size"
_KILOBYTE: Final = 1000
_MEGABYTE: Final = _KILOBYTE * _KILOBYTE
_TENTHS: Final = 10


def dragged_over(edge: Mapping[str, str]) -> Mapping[str, Mapping[str, str]]:
    """The rule of a root of dropped files while files are dragged over it (internal).

    ``edge`` is how its edge takes the accent - the border of a zone, the outline of a root which
    has none - on the soft ground of every root files are dropped on.
    """
    return {
        f"[data-{DROP_ZONE_DRAGGING}]": {
            **edge,
            "background": "var(--pv-accent-soft, var(--pv-surface))",
        },
    }


# the zone is the box the files are dropped in: it shows the focus of the input in it and the files
# being dragged over it
_ZONE: Final = htmx.style(
    display="grid",
    gap="0.5rem",
    padding="0.75rem",
    font_size="0.92rem",
    border="2px dashed var(--pv-border-strong)",
    border_radius="var(--pv-radius)",
    when={
        ":focus-within": focus_ring(2),
        **dragged_over({"border-color": "var(--pv-accent)"}),
        ":has(input:disabled)": {"opacity": 0.6},
    },
)
# the zone shows the focus, so the input shows none of its own
_INPUT: Final = htmx.style(
    width="100%",
    font="inherit",
    color="var(--pv-text)",
    when={":focus-visible": {"outline": "none"}},
)
# no display of its own: the list is hidden while it is empty by its ``hidden`` attribute
_LIST: Final = htmx.style(list_style="none", margin=0, padding=0)
_ITEM: Final = htmx.style(
    display="flex",
    align_items="center",
    gap="0.5rem",
    padding="0.2rem 0",
)
_ITEM_NAME: Final = htmx.style(flex="1 1 auto", min_width=0, overflow_wrap="anywhere")
# the size of a file, in a list or a chip
FILE_SIZE: Final = htmx.style(flex="none", font_size="0.8rem", color="var(--pv-muted)")
# the small round button of a file: the one which removes it, the one which saves it
FILE_BUTTON: Final = htmx.style(
    display="inline-flex",
    align_items="center",
    justify_content="center",
    flex="none",
    min_width="24px",
    min_height="24px",
    padding=0,
    color="inherit",
    font="inherit",
    background="transparent",
    border=0,
    border_radius="50%",
    cursor="pointer",
    when={
        ":hover": {"background": "var(--pv-border)"},
        ":focus-visible": focus_ring(1),
    },
    media={"(forced-colors: active)": {"border": "1px solid ButtonText"}},
)
# the files as chips: a row which wraps, each file a compact pill whose long name is cut short
# (the full name is its tooltip, and the name of its button); the list is hidden while it is empty
_CHIPS: Final = htmx.style(
    display="flex",
    flex_wrap="wrap",
    gap="0.375rem",
    margin=0,
    padding=0,
    list_style="none",
    when={"[hidden]": {"display": "none"}},
)
_CHIP: Final = htmx.style(
    display="inline-flex",
    align_items="center",
    gap="0.375rem",
    min_width=0,
    max_width="100%",
    padding="0.1rem 0.25rem 0.1rem 0.6rem",
    font_size="0.85rem",
    background="var(--pv-surface)",
    border="1px solid var(--pv-border)",
    border_radius="999px",
)
# a name is isolated, with a direction of its own: what it holds of right-to-left text or of the
# marks which turn text around stays in it
_CHIP_NAME: Final = htmx.style(
    min_width=0,
    max_width="16rem",
    overflow="hidden",
    text_overflow="ellipsis",
    white_space="nowrap",
    unicode_bidi="plaintext",
)
STYLES: Final = Styles.of(
    _ZONE,
    MUTED,
    _INPUT,
    _LIST,
    _ITEM,
    _ITEM_NAME,
    FILE_SIZE,
    FILE_BUTTON,
    _CHIPS,
    _CHIP,
    _CHIP_NAME,
)


class FileLook(NamedTuple):
    """The styles of a list of files: the list, a file and its name (internal).

    The size and the button of a file are ``FILE_SIZE`` and ``FILE_BUTTON`` in every look.
    """

    files: Style
    item: Style
    name: Style


# the list of a drop zone, and the chips of the chat - of the files a composer holds and of the
# ones a message carries
LIST_LOOK: Final = FileLook(files=_LIST, item=_ITEM, name=_ITEM_NAME)
CHIP_LOOK: Final = FileLook(files=_CHIPS, item=_CHIP, name=_CHIP_NAME)


class HeldFiles(NamedTuple):
    """The parts the client script drives (``client/drop_zone.js``), for the root to hold.

    Internal: ``data`` are the attributes of the root, ``input`` the file input and ``files`` the
    list of the files held with the template of its items.
    """

    data: Mapping[str, str]
    input: Node
    files: Node


def _template(template: str, names: Set[str], /) -> str:
    # a text of ``Texts`` or of a call as the client script fills it, by the one rule of ``Texts``
    try:
        return client_template(template, names)

    except ValueError as exc:
        raise MarkupError(str(exc)) from exc


def size_text(size: int, /) -> str:
    """The size of a file in bytes as it is shown, by the one rule of a size (internal).

    Bytes, else kilobytes or megabytes of 1000 with one decimal at most, rounded half up, in the
    words of ``Texts.chat_attachment_bytes_text`` (and ``_kilobytes_text``, ``_megabytes_text``)
    and the marks of the ``Formats`` of the context. The client script writes the size of a file
    held by the same rule (``sized`` in ``client/drop_zone.js``), from what ``held_files`` puts on
    the root: these steps, words and marks.
    """
    texts: Texts = state_of(Texts)
    template, divisor = (
        (texts.chat_attachment_megabytes_text, _MEGABYTE)
        if size >= _MEGABYTE
        else (texts.chat_attachment_kilobytes_text, _KILOBYTE)
        if size >= _KILOBYTE
        else (texts.chat_attachment_bytes_text, 1)
    )
    # the tenths rounded half up, in whole numbers: the size is never negative
    whole, rest = divmod((size * _TENTHS * 2 + divisor) // (divisor * 2), _TENTHS)
    shown: str = number(whole) + (f"{state_of(Formats).decimal_mark}{rest}" if rest else "")
    return template.format(size=shown)


def verified_limit(value: int | None, what: str, minimum: int, /) -> None:
    """Refuse a limit of files which is not a whole number of ``minimum`` or more (internal)."""
    if value is None:
        return

    if type(value) is not int or value < minimum:
        raise MarkupError(f"{what} is a whole number of {minimum} or more, not {value!r}")


@names_control
def drop_zone(
    label: str,
    *,
    name: str,
    id: str | Target | None = None,  # noqa: A002
    accept: Sequence[str] | None = None,
    max_size: int | None = None,
    max_files: int | None = 1,
    required: bool = False,
    disabled: bool = False,
    hint: str | None = None,
    error: str | None = None,
    prompt: str | None = None,
    remove_label: str | None = None,
) -> Node:
    """A labelled file input to which files are dragged, with a list of the files chosen.

    It is a real ``file_field`` - the files are sent with the form, which has to be
    ``form(..., multipart=True)``, and read by the server - and without the script it is exactly
    that. With the script the files can also be dropped on the zone, and the chosen ones are listed
    with a button which removes each; a file which is not of a type ``accept`` lists, is above
    ``max_size`` bytes or beyond ``max_files`` is not taken, and the reason is said in the error
    below the zone. That is a help for the user and never a check: the server checks what it gets.

    ``accept`` is as for a ``file_field``. ``max_size`` is the size of one file in bytes, above
    zero. ``max_files`` is the number of files: ``1``, the default, is a single-file input, where
    choosing again replaces the file chosen - unless what is chosen is refused, which keeps it;
    more than one is an input which takes several, up to that many, and choosing again adds to the
    files chosen; ``None`` takes several without a limit. It is one or more; ``0``, a negative
    number and a ``bool`` are refused. ``id``, ``required``,
    ``disabled``, ``hint`` and ``error`` are as for a ``file_field``; the error, whose element is
    always there, is ``<id>-error``.

    The texts: ``prompt`` is the invitation shown above the input, and ``remove_label`` names the
    button which removes a file - ``{name}`` stands for the name of the file (``Remove notes.txt``),
    and a text without it is followed by the name. ``None`` is ``drop_zone_prompt`` and
    ``drop_zone_remove_label`` of ``Texts``, which also holds the messages of the refused files:
    ``drop_zone_wrong_type``, ``drop_zone_too_large`` and ``drop_zone_too_many``. The size of a
    file listed, and the limit of a file too large, are written as the size of a
    ``ChatAttachment``: bytes, else kilobytes or megabytes of 1000 with one decimal at most, in
    the words of ``chat_attachment_bytes_text`` (and ``_kilobytes_text``, ``_megabytes_text``) of
    ``Texts`` and the marks of the ``Formats`` of the context.
    """
    verified_accept(accept)
    verified_limit(max_size, "The max_size of a drop zone", 1)
    verified_limit(max_files, "The max_files of a drop zone", 1)

    texts: Texts = state_of(Texts)
    control_id: str = field_id(id, name)
    prompt_id: str = f"{control_id}-prompt"
    prompt_text: str = accessible_name(
        texts.drop_zone_prompt if prompt is None else prompt, what="The prompt of a drop zone"
    )
    notes: str | None = described(control_id, hint=hint, error=error, error_slot=True)
    held: HeldFiles = held_files(
        control_id,
        name=name,
        accept=accept,
        max_size=max_size,
        max_files=max_files,
        remove_label=remove_label,
        look=LIST_LOOK,
        input_css=_INPUT,
        described_by=f"{prompt_id} {notes}",
        required=required,
        disabled=disabled,
        invalid=bool(error),
    )
    return htmx.div(
        field_label(label, control_id, required=required),
        htmx.span(prompt_text, id=prompt_id, css=MUTED),
        held.input,
        held.files,
        field_notes(control_id, hint=hint, error=error, error_slot=True),
        data=held.data,
        css=_ZONE,
    )


def held_files(
    control_id: str,
    *,
    name: str,
    accept: Sequence[str] | None,
    max_size: int | None,
    max_files: int | None,
    remove_label: str | None,
    look: FileLook,
    input_css: Style,
    described_by: str | None,
    required: bool = False,
    disabled: bool = False,
    invalid: bool = False,
) -> HeldFiles:
    """The file input ``control_id`` and the list of its files, as the client script drives them.

    Internal: the one writer of the parts of ``ui.drop_zone`` and of the attachments of
    ``ui.chat_composer``. The limits are checked by the caller (``verified_accept``,
    ``verified_limit``); ``remove_label`` and the messages of refused files are the texts of the
    call or of ``Texts``, and the sizes of the files are written by the rule of ``size_text``. The
    error of the input, ``<control_id>-error``, is written by the caller.
    """
    texts: Texts = state_of(Texts)
    formats: Formats = state_of(Formats)
    remove: str = _template(
        accessible_name(
            texts.drop_zone_remove_label if remove_label is None else remove_label,
            what="The remove button of a drop zone",
        ),
        frozenset({_NAME}),
    )
    if f"{{{_NAME}}}" not in remove:
        remove = f"{remove} {{{_NAME}}}"

    carried: Mapping[str, str | None] = {
        DROP_ZONE: "",
        DROP_ZONE_ACCEPT: ",".join(accept) if accept else None,
        DROP_ZONE_MAX_SIZE: None if max_size is None else str(max_size),
        DROP_ZONE_MAX_FILES: None if max_files is None else str(max_files),
        DROP_ZONE_WRONG_TYPE: _template(texts.drop_zone_wrong_type, frozenset({_NAME})),
        DROP_ZONE_TOO_LARGE: _template(texts.drop_zone_too_large, frozenset({_NAME, _LIMIT})),
        DROP_ZONE_TOO_MANY: _template(texts.drop_zone_too_many, frozenset({_LIMIT})),
        # what the script writes the size of a file held by, as ``size_text`` writes it
        DROP_ZONE_KILOBYTE: str(_KILOBYTE),
        DROP_ZONE_MEGABYTE: str(_MEGABYTE),
        DROP_ZONE_BYTES_TEXT: _template(texts.chat_attachment_bytes_text, frozenset({_SIZE})),
        DROP_ZONE_KILOBYTES_TEXT: _template(
            texts.chat_attachment_kilobytes_text, frozenset({_SIZE})
        ),
        DROP_ZONE_MEGABYTES_TEXT: _template(
            texts.chat_attachment_megabytes_text, frozenset({_SIZE})
        ),
        DROP_ZONE_DECIMAL_MARK: formats.decimal_mark,
        DROP_ZONE_GROUP_MARK: formats.group_mark,
    }
    return HeldFiles(
        data={key: value for key, value in carried.items() if value is not None},
        input=htmx.input(
            id=control_id,
            name=name,
            type="file",
            accept=",".join(accept) if accept else None,
            multiple=max_files != 1,
            required=required,
            disabled=disabled,
            aria_describedby=described_by,
            aria_invalid=True if invalid else None,
            css=input_css,
        ),
        files=htmx.fragment(
            htmx.ul(
                hidden=True,
                id=f"{control_id}-files",
                data={DROP_ZONE_PART: DROP_ZONE_LIST},
                css=look.files,
            ),
            htmx.template(
                htmx.li(
                    htmx.span(data={DROP_ZONE_PART: DROP_ZONE_NAME}, css=look.name),
                    htmx.span(data={DROP_ZONE_PART: DROP_ZONE_SIZE}, css=FILE_SIZE),
                    htmx.button(
                        icon("x", size="small"),
                        type="button",
                        aria_label=remove,
                        title=remove,
                        data={DROP_ZONE_PART: DROP_ZONE_REMOVE},
                        css=FILE_BUTTON,
                    ),
                    css=look.item,
                ),
                data={DROP_ZONE_PART: DROP_ZONE_ITEM},
            ),
        ),
    )
