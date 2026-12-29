from collections.abc import Mapping, Sequence
from typing import Final, NamedTuple

from paive._context import state_of
from paive._hooks import (
    DROP_ZONE,
    DROP_ZONE_ACCEPT,
    DROP_ZONE_BUSY,
    DROP_ZONE_BYTES_TEXT,
    DROP_ZONE_CANCEL,
    DROP_ZONE_DECIMAL_MARK,
    DROP_ZONE_DISMISS,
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
    DROP_ZONE_NOT_RECEIVED,
    DROP_ZONE_NOT_SENT,
    DROP_ZONE_PART,
    DROP_ZONE_PROCESSING,
    DROP_ZONE_REASON,
    DROP_ZONE_REFUSED,
    DROP_ZONE_REFUSED_ITEM,
    DROP_ZONE_REMOVE,
    DROP_ZONE_SENDING,
    DROP_ZONE_SHARE,
    DROP_ZONE_SIZE,
    DROP_ZONE_TOO_LARGE,
    DROP_ZONE_TOO_MANY,
    DROP_ZONE_UPLOADING,
    DROP_ZONE_WRONG_TYPE,
    LOADER,
    SLIDE,
)
from paive.components._base import (
    ERROR_PAINT,
    MARK_ACCENT,
    MARK_RADIUS,
    STATE_MOTION,
    TEXT_STYLES,
    Target,
    accessible_name,
    focus_ring,
    names_control,
)
from paive.components._buttons import icon_button_styles
from paive.components._fields import (
    FILE_INPUT,
    described,
    field_id,
    field_label,
    field_notes,
    verified_accept,
)
from paive.components._icons import IconName, icon
from paive.formatting import Formats, number
from paive.markup import Child, MarkupError, Node, Style, Styles, htmx
from paive.texts import Texts, checked_client_text

_NAME: Final = "name"
_LIMIT: Final = "limit"
_SIZE: Final = "size"
_KILOBYTE: Final = 1000
_MEGABYTE: Final = _KILOBYTE * _KILOBYTE
_TENTHS: Final = 10


def dragged_over(edge: Mapping[str, str]) -> Mapping[str, Mapping[str, str]]:
    """The rule of a root of dropped files while files are dragged over it (internal).

    ``edge`` is how its edge takes the accent - the border of a zone, the outline of a root which
    has none - on the light accent ground of every root files are dropped on.
    """
    return {
        f"[data-{DROP_ZONE_DRAGGING}]": {
            **edge,
            "background": "color-mix(in srgb, var(--pv-accent-soft) 50%, var(--pv-surface))",
        },
    }


# the look of a zone which takes no files
_QUIET: Final = {
    "background": "var(--pv-surface)",
    "border-color": "var(--pv-border)",
    "cursor": "not-allowed",
}
_QUIET_LABEL: Final = {"color": "var(--pv-text-disabled)"}
# the zone is the box the files are dropped in, 8rem high at least, its content in the middle: the
# icon, the invitation and the hint or the error, an empty one taking no room. It shows the focus of
# the input in it, the pointer over it and the files being dragged over its root. One which takes no
# files - disabled, or while those it holds are sent, which the script says by ``aria-disabled`` -
# is quiet, and answers to none of them; only a disabled one has its prompt in the colour of a
# disabled text, too faint for a text which is there to be read
_ZONE: Final = htmx.style(
    TEXT_STYLES["paragraph-medium"],
    position="relative",
    display="grid",
    align_content="center",
    grid_template_columns="minmax(0, 1fr)",
    justify_items="center",
    gap="0.5rem",
    box_sizing="border-box",
    min_height="8rem",
    padding="0.75rem",
    color="var(--pv-text)",
    text_align="center",
    background="var(--pv-surface)",
    border="1px dashed var(--pv-border-strong)",
    border_radius="var(--pv-radius-lg)",
    transition=STATE_MOTION,
    when={
        ":hover": {"background": "var(--pv-fill-ghost-hover)", "border-color": "var(--pv-muted)"},
        ":active": {"background": "var(--pv-fill-ghost-pressed)"},
        # the ring of the keyboard only: a click in the zone focuses the input, which draws none
        ":has(input:focus-visible)": focus_ring(2),
        ":has(input:disabled)": {**_QUIET, "color": "var(--pv-text-disabled)"},
        ':has(input[aria-disabled="true"])': _QUIET,
        " > svg": {"color": "var(--pv-icon)"},
        " > span > span": {"color": "var(--pv-accent-fg)", "text-decoration": "underline"},
        ":has(input:disabled) > span > span": {"color": "inherit"},
        ':has(input[aria-disabled="true"]) > span > span': {"color": "inherit"},
        ":has(input:disabled) > svg": {"color": "var(--pv-text-disabled)"},
        " > span": {"max-width": "100%", "overflow-wrap": "anywhere"},
        " > span:empty": {"position": "absolute"},
    },
)
# while files are held over the root the invitation makes place for what a drop does
_DRAGGED: Final = f":is([data-{DROP_ZONE_DRAGGING}] > div > *)"
_INVITATION: Final = htmx.style(when={_DRAGGED: {"display": "none"}})
_DROP: Final = htmx.style(display="none", when={_DRAGGED: {"display": "block"}})
# the root holds the label, the zone and, below it, the lists of the files held and refused: the box
# takes the edge of the accent, and its icon the accent, while files are dragged over the root, the
# one element which carries it
_ROOT: Final = htmx.style(
    when={
        " > label": {"display": "block", "margin-bottom": "0.25rem"},
        ":has(input:disabled) > label": _QUIET_LABEL,
        ':has(input[aria-disabled="true"]) > label': _QUIET_LABEL,
        **{
            f"{selector} > div": declarations
            for selector, declarations in dragged_over({"border-color": MARK_ACCENT}).items()
        },
        f"[data-{DROP_ZONE_DRAGGING}] > div > svg": {"color": "var(--pv-accent-fg)"},
    }
)
# the native input covers the zone, unseen: the whole zone opens its dialog, takes the focus of the
# keyboard, which the zone shows, and is what a screen reader reads. What it holds is listed below
# by the script; without scripting it is shown as it is, its button and the name of the file chosen
_INPUT: Final = htmx.style(
    cursor="pointer",
    when={
        ":focus-visible": {"outline": "none"},
    },
    media={
        "(scripting: enabled)": {
            "position": "absolute",
            "inset": 0,
            "width": "100%",
            "height": "100%",
            "opacity": 0,
        }
    },
)
# a list 0.5rem below the zone, its files 0.25rem apart, and as far below the list before it while
# that one is shown; no display of its own: a list is hidden while it is empty by its ``hidden``
_LIST: Final = htmx.style(
    list_style="none",
    margin="0.5rem 0 0",
    padding=0,
    when={
        " > li:not(:last-child)": {"margin-bottom": "0.25rem"},
        ":not([hidden]) ~ ul": {"margin-top": "0.25rem"},
    },
)
# a file: its icon, its name over a line of what it is - its size, the upload or why it was refused
# - and its button, at the top of the row
_ROW: Final = htmx.style(
    display="flex",
    align_items="flex-start",
    gap="0.5rem",
    padding="0.5rem",
    color="var(--pv-text)",
    background="var(--pv-fill-subtle)",
    border_radius="var(--pv-radius)",
    when={" > svg": {"flex": "none", "margin-top": "0.125rem", "color": "var(--pv-icon)"}},
)
# a file refused: on the tint of an error, its icon in the text colour of an error
_ROW_REFUSED: Final = htmx.style(
    background=ERROR_PAINT.soft, when={" > svg": {"color": ERROR_PAINT.text}}
)
_ROW_TEXT: Final = htmx.style(display="grid", flex="1", min_width=0)
_ROW_NAME: Final = htmx.style(TEXT_STYLES["label-medium"], overflow_wrap="anywhere")
_ROW_REASON: Final = htmx.style(
    {**TEXT_STYLES["paragraph-small"], "font-weight": 500},
    color=ERROR_PAINT.text,
    overflow_wrap="anywhere",
)
# the size of a file, in a list or a chip, and the muted line under the name of a file uploaded
FILE_SIZE: Final = htmx.style(
    TEXT_STYLES["paragraph-small"], flex="none", grid_column=1, color="var(--pv-muted)"
)
# the button of a file which removes it: a small ghost icon button
FILE_BUTTON: Final = tuple(icon_button_styles("ghost", "small"))
# in a row, its corners of 4px and the colour of an icon
_ROW_BUTTON: Final = htmx.style(
    flex="none",
    color="var(--pv-icon)",
    border_radius="var(--pv-radius-sm)",
    transition=STATE_MOTION,
)
# the parts of a file held at rest - its size and its remove button - and those shown while the form
# is sent: the word of the upload, its bar and the cancel button
_AT_REST: Final = htmx.style(when={f":is([data-{DROP_ZONE_UPLOADING}] *)": {"display": "none"}})
_IN_FLIGHT: Final = htmx.style(when={f":not([data-{DROP_ZONE_UPLOADING}] *)": {"display": "none"}})
# of those, by how far the upload is: the word until all of the form was sent and the one after it,
# in one cell as wide as the wider of the two, so what follows them in a chip stays in its place
_WORDS: Final = htmx.style(display="grid", when={" > *": {"grid-area": "1 / 1"}})
_SENT: Final = f'[data-{DROP_ZONE_UPLOADING}="{DROP_ZONE_PROCESSING}"]'
_UNTIL_SENT: Final = htmx.style(when={f":is({_SENT} *)": {"visibility": "hidden"}})
_ONCE_SENT: Final = htmx.style(when={f":not({_SENT} *)": {"visibility": "hidden"}})
# the bar of an upload: a track of 4px, 6px under the word, filled up to the share of the form which
# was sent. While that is not known - nothing told yet, or all of it sent and no answer yet - a
# stripe of the accent runs across it, at half speed for less motion (a stripe which stood still
# would look stuck) - one the bar does not fill, so it does not read as a measure. In forced colours
# the accent is ``Highlight`` on ``Canvas``, the pair a focus ring is drawn in, and an outline shows
# how far the track goes. ``SLIDE`` translates the stripe by its own width, and ``base.css`` turns
# its sign in a right-to-left text (on the bar, marked ``LOADER``), so it runs in the direction of
# the text. The two are elements of their own, so the fill does not start at the width of the stripe
_MEASURED: Final = f'[data-{DROP_ZONE_UPLOADING}="{DROP_ZONE_SENDING}"]'
_BAR: Final = htmx.style(
    display="block",
    height="0.25rem",
    margin_top="0.375rem",
    overflow="hidden",
    background="var(--pv-border)",
    border_radius=MARK_RADIUS,
    media={
        "(forced-colors: active)": {
            "forced-color-adjust": "none",
            "background": "Canvas",
            "outline": "1px solid CanvasText",
        }
    },
)
_BAR_STRIPE: Final = htmx.style(
    display="block",
    width="40%",
    height="100%",
    background=MARK_ACCENT,
    border_radius=MARK_RADIUS,
    animation=f"{SLIDE} 1.2s ease-in-out infinite",
    media={
        "(prefers-reduced-motion: reduce)": {"animation": f"{SLIDE} 2.4s ease-in-out infinite"},
        "(forced-colors: active)": {"forced-color-adjust": "none", "background": "Highlight"},
    },
    when={f":is({_MEASURED} *)": {"display": "none"}},
)
_BAR_FILL: Final = htmx.style(
    display="block",
    width=f"calc(var({DROP_ZONE_SHARE}, 0) * 100%)",
    height="100%",
    background=MARK_ACCENT,
    border_radius=MARK_RADIUS,
    transition="width var(--pv-duration) var(--pv-ease)",
    media={"(forced-colors: active)": {"forced-color-adjust": "none", "background": "Highlight"}},
    when={f":not({_MEASURED} *)": {"display": "none"}},
)
# the files as chips, of those a composer holds and of those a message carries: a row which wraps, 8
# apart, each file a chip 32 high whose long name is cut short (the full name is its tooltip, and
# the name of its button); the list is hidden while it is empty. The padding takes the edge in, and
# a button stands 4 from the end of the chip, whose focus ring the chip does not clip; a chip
# without one (a file a message carries which cannot be saved) ends as far from its text as it
# starts
CHIPS: Final = htmx.style(
    display="flex",
    flex_wrap="wrap",
    gap="0.5rem",
    margin=0,
    padding=0,
    list_style="none",
    when={"[hidden]": {"display": "none"}},
)
CHIP: Final = htmx.style(
    TEXT_STYLES["paragraph-medium"],
    position="relative",
    display="inline-flex",
    align_items="center",
    gap="0.5rem",
    box_sizing="border-box",
    min_width=0,
    max_width="100%",
    height="2rem",
    padding="0 calc(0.625rem - 1px)",
    color="var(--pv-text)",
    background="var(--pv-surface)",
    border="1px solid var(--pv-border)",
    border_radius="var(--pv-radius)",
    transition=STATE_MOTION,
    when={
        ":hover": {"border-color": "var(--pv-border-strong)"},
        " > svg": {"color": "var(--pv-muted)"},
        ":has(> a)": {"padding-inline-end": "calc(0.25rem - 1px)"},
        ":has(> button)": {"padding-inline-end": "calc(0.25rem - 1px)"},
    },
)
# a file refused: the edge, the icon and the word of an error, the reason in full is the error of
# the input
_CHIP_REFUSED: Final = htmx.style(
    border_color=ERROR_PAINT.color,
    when={":hover": {"border-color": ERROR_PAINT.color}, " > svg": {"color": ERROR_PAINT.color}},
)
_CHIP_WORD: Final = htmx.style(
    {**TEXT_STYLES["paragraph-small"], "font-weight": 500}, flex="none", color=ERROR_PAINT.text
)
# the bar of an upload along the bottom of a chip, 2px, clipped by its corners - those inside its
# edge of 1px - by itself, as the chip clips nothing; so in forced colours its track has no outline,
# but the edge of the chip under it
_CHIP_BAR: Final = htmx.style(
    position="absolute",
    inset_inline=0,
    bottom=0,
    height="2px",
    overflow="hidden",
    clip_path=(
        "inset(-1rem 0 0 round 0 0 calc(var(--pv-radius) - 1px) calc(var(--pv-radius) - 1px))"
    ),
    background="var(--pv-border)",
    media={"(forced-colors: active)": {"forced-color-adjust": "none", "background": "Canvas"}},
)
# a name is isolated, with a direction of its own: what it holds of right-to-left text or of the
# marks which turn text around stays in it
CHIP_NAME: Final = htmx.style(
    min_width=0,
    max_width="16rem",
    overflow="hidden",
    text_overflow="ellipsis",
    white_space="nowrap",
    unicode_bidi="plaintext",
)
STYLES: Final = Styles.of(
    _ZONE,
    _ROOT,
    _INVITATION,
    _DROP,
    _INPUT,
    _LIST,
    _ROW,
    _ROW_REFUSED,
    _ROW_TEXT,
    _ROW_NAME,
    _ROW_REASON,
    FILE_SIZE,
    FILE_BUTTON,
    _ROW_BUTTON,
    _AT_REST,
    _IN_FLIGHT,
    _WORDS,
    _UNTIL_SENT,
    _ONCE_SENT,
    _BAR,
    _BAR_STRIPE,
    _BAR_FILL,
    CHIPS,
    CHIP,
    CHIP_NAME,
    _CHIP_REFUSED,
    _CHIP_WORD,
    _CHIP_BAR,
)


class HeldFiles(NamedTuple):
    """The parts the client script drives (``client/drop_zone.js``), for the root to hold.

    Internal: ``data`` are the attributes of the root, ``input`` the file input and ``files`` the
    list of the files held with the template of its items.
    """

    data: Mapping[str, str]
    input: Node
    files: Node


def _tenths(size: int, divisor: int, /) -> int:
    # the tenths rounded half up, in whole numbers: the size is never negative
    return (size * _TENTHS * 2 + divisor) // (divisor * 2)


def size_text(size: int, /) -> str:
    """The size of a file in bytes as it is shown, by the one rule of a size (internal).

    Bytes, else kilobytes or megabytes of 1000 with one decimal at most, rounded half up, in the
    words of ``Texts.file_size_bytes_text`` (and ``_kilobytes_text``, ``_megabytes_text``)
    and the marks of the ``Formats`` of the context. The client script writes the size of a file
    held by the same rule (``sized`` in ``client/drop_zone.js``), from what ``held_files`` puts on
    the root: these steps, words and marks.
    """
    texts: Texts = state_of(Texts)
    # a size which rounds to a megabyte is one: 999 950 bytes are not a thousand kilobytes
    template, divisor = (
        (texts.file_size_megabytes_text, _MEGABYTE)
        if _tenths(size, _KILOBYTE) * _KILOBYTE >= _MEGABYTE * _TENTHS
        else (texts.file_size_kilobytes_text, _KILOBYTE)
        if size >= _KILOBYTE
        else (texts.file_size_bytes_text, 1)
    )
    whole, rest = divmod(_tenths(size, divisor), _TENTHS)
    shown: str = number(whole) + (f"{state_of(Formats).decimal_mark}{rest}" if rest else "")
    return template.format(size=shown)


def verified_limit(value: int | None, what: str, minimum: int, /) -> None:
    """Refuse a limit of files which is not a whole number of ``minimum`` or more (internal)."""
    if value is None:
        return

    if type(value) is not int or value < minimum:
        raise MarkupError(f"{what} is a whole number of {minimum} or more, not {value!r}")


@names_control
def drop_zone(  # noqa: PLR0913 - the attributes of a control, each one optional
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
    drop_text: str | None = None,
    remove_label: str | None = None,
    cancel_label: str | None = None,
) -> Node:
    """A labelled file input to which files are dragged, with a list of the files chosen.

    It is a real ``file_field`` - the files are sent with the form, which has to be
    ``form(..., multipart=True)``, and read by the server - and without the script it is exactly
    that. With the script the files can also be dropped on the zone, and the chosen ones are listed
    below it with a button which removes each; a file which is not of a type ``accept`` lists, is
    above ``max_size`` bytes or beyond ``max_files`` is not taken, the reason is said in the error
    in the zone, and the file is listed with it until it is dismissed, a file chosen is removed or
    the next choice is all valid - the removal and the valid choice clear the error too. That is a
    help for the user and never a check: the server checks what it gets. While a request of the
    form which sends the files is in flight (a request without them leaves them at rest), they say
    so, with a bar which shows how much of the request was sent - the same for each file - and a
    button which cancels the request in place of the one which removes. Once all of it was sent,
    until the server answers, they say that instead, and the bar has no measure. Meanwhile the zone
    takes no other file and removes none: it has the look of a disabled one, and an attempt is told
    in its error. When the request ends, the form left in place, they are listed as before. One
    which ended without an answer - the network failed, or its time ran out - is told in the error
    until the files are sent again or changed, and so is one whose answer broke off, by a text of
    its own, as the server may have taken the files; one which the user cancelled is not. The limit
    of time of htmx (``timeout`` of ``hx_config``, else ``defaultTimeout``, 60 seconds) starts again
    whenever more of the files was sent, so it ends an upload which stands still, not a long one.

    ``accept`` is as for a ``file_field``. ``max_size`` is the size of one file in bytes, above
    zero. ``max_files`` is the number of files: ``1``, the default, is a single-file input, where
    choosing again replaces the file chosen - unless what is chosen is refused, which keeps it;
    more than one is an input which takes several, up to that many, and choosing again adds to the
    files chosen; ``None`` takes several without a limit. It is one or more; ``0``, a negative
    number and a ``bool`` are refused. ``id``, ``required``,
    ``disabled``, ``hint`` and ``error`` are as for a ``file_field``; the error, whose element is
    always there, is ``<id>-error``.

    The texts: ``prompt`` is the invitation shown in the zone, in which ``{browse}`` stands for
    ``drop_zone_browse_text`` of ``Texts``, drawn as a link - a drawing, as the whole zone opens the
    dialog of the files. ``drop_text`` takes its place while files are held over the zone; ``None``
    is ``drop_zone_drop_text``, and nothing where the invitation is your own and that text is not.
    ``remove_label`` names the
    button which removes a file - ``{name}`` stands for the name of the file (``Remove notes.txt``),
    and a text without it is followed by the name - and ``cancel_label`` the button which cancels
    the upload, likewise (``Cancel upload notes.txt``). ``None`` is ``drop_zone_prompt``,
    ``drop_zone_remove_label`` and ``drop_zone_cancel_label`` of ``Texts``, which also holds the
    word of a file being sent, ``drop_zone_uploading``, the one once all was sent,
    ``drop_zone_processing``, the name of the bar, ``drop_zone_progress_label`` (``{name}``, as
    above), and the messages of the refused files:
    ``drop_zone_wrong_type``, ``drop_zone_too_large`` and ``drop_zone_too_many``, that of a file
    added while others are sent, ``drop_zone_busy``, that of an upload without an answer,
    ``drop_zone_not_sent``, and that of one whose answer broke off, ``drop_zone_not_received``.
    The size of a file listed, and the limit of a file too large, are written as the size of a
    ``ChatAttachment``: bytes, else kilobytes or megabytes of 1000 with one decimal at most, in
    the words of ``file_size_bytes_text`` (and ``_kilobytes_text``, ``_megabytes_text``) of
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
    dropping: str | None = _drop_text(texts, prompt=prompt, given=drop_text)
    notes: str | None = described(control_id, hint=hint, error=error, error_slot=True)
    remove: str = _remove_label(remove_label)
    cancel: str = _cancel_label(cancel_label)
    held: HeldFiles = held_files(
        control_id,
        name=name,
        accept=accept,
        max_size=max_size,
        max_files=max_files,
        files_css=_LIST,
        item=htmx.li(
            icon("file", size="small"),
            htmx.span(
                htmx.span(data={DROP_ZONE_PART: DROP_ZONE_NAME}, css=_ROW_NAME),
                htmx.span(data={DROP_ZONE_PART: DROP_ZONE_SIZE}, css=[FILE_SIZE, _AT_REST]),
                _upload_words(),
                _upload_bar(_BAR),
                css=_ROW_TEXT,
            ),
            _file_button("trash", remove, DROP_ZONE_REMOVE, _ROW_BUTTON, _AT_REST),
            _file_button("x", cancel, DROP_ZONE_CANCEL, _ROW_BUTTON, _IN_FLIGHT),
            css=_ROW,
        ),
        input_css=[FILE_INPUT, _INPUT],
        described_by=f"{prompt_id} {notes}",
        required=required,
        disabled=disabled,
        invalid=bool(error),
    )
    return htmx.div(
        field_label(label, control_id, required=required),
        htmx.div(
            icon("upload"),
            htmx.span(
                _invitation(prompt_text, texts.drop_zone_browse_text),
                id=prompt_id,
                css=None if dropping is None else _INVITATION,
            ),
            # drawn for who holds the files by the pointer, and nothing to read
            None if dropping is None else htmx.span(dropping, aria_hidden=True, css=_DROP),
            held.input,
            field_notes(control_id, hint=hint, error=error, error_slot=True),
            css=_ZONE,
        ),
        held.files,
        refused_files(
            control_id,
            files_css=_LIST,
            item=htmx.li(
                icon("error", size="small"),
                htmx.span(
                    htmx.span(data={DROP_ZONE_PART: DROP_ZONE_NAME}, css=_ROW_NAME),
                    htmx.span(data={DROP_ZONE_PART: DROP_ZONE_REASON}, css=_ROW_REASON),
                    css=_ROW_TEXT,
                ),
                _file_button("trash", remove, DROP_ZONE_DISMISS, _ROW_BUTTON),
                css=[_ROW, _ROW_REFUSED],
            ),
        ),
        data={
            **held.data,
            DROP_ZONE_BUSY: texts.drop_zone_busy,
            DROP_ZONE_NOT_SENT: texts.drop_zone_not_sent,
            DROP_ZONE_NOT_RECEIVED: texts.drop_zone_not_received,
        },
        css=_ROOT,
    )


_BROWSE: Final = "{browse}"


def _invitation(prompt: str, browse: str, /) -> Child:
    # only the one placeholder is read: any other brace of a prompt is a brace
    before, placed, after = prompt.partition(_BROWSE)
    return (before, htmx.span(browse), after) if placed else prompt


def _drop_text(texts: Texts, /, *, prompt: str | None, given: str | None) -> str | None:
    # an application which worded the invitation and not this text is not shown the English one
    if given is not None:
        return accessible_name(given, what="The drop text of a drop zone")

    english: Texts = Texts()
    worded: bool = texts.drop_zone_drop_text != english.drop_zone_drop_text
    own: bool = prompt is not None or texts.drop_zone_prompt != english.drop_zone_prompt
    return None if own and not worded else texts.drop_zone_drop_text


def _file_button(shape: IconName, label: str, part: str, *look: Style) -> Node:
    # a button of a file, in a row of the list of a zone or in a chip, named by ``label`` - the
    # script fills its ``{name}``
    return htmx.button(
        icon(shape, size="small"),
        type="button",
        aria_label=label,
        title=label,
        data={DROP_ZONE_PART: part},
        css=[*FILE_BUTTON, *look],
    )


def _named_label(label: str, /, *, what: str) -> str:
    """The name of a button or the bar of a file, as the template the client script fills.

    Not blank, checked as a text of the client with ``{name}`` alone, which stands for the name of
    the file; a text without it is followed by the name.
    """
    named: str = checked_client_text(accessible_name(label, what=what), frozenset({_NAME}))
    return named if f"{{{_NAME}}}" in named else f"{named} {{{_NAME}}}"


def _remove_label(given: str | None, /) -> str:
    # the name of the button which removes a file, given or of ``Texts``, a template of ``{name}``
    return _named_label(
        state_of(Texts).drop_zone_remove_label if given is None else given,
        what="The remove button of a drop zone",
    )


def _cancel_label(given: str | None, /) -> str:
    # the name of the button which cancels an upload, likewise
    return _named_label(
        state_of(Texts).drop_zone_cancel_label if given is None else given,
        what="The cancel button of a drop zone",
    )


def _upload_words() -> Node:
    # what a file says while the form is sent, then until the server answers. The words and the bar
    # show the upload: a busy area does not dim them
    texts: Texts = state_of(Texts)
    return htmx.span(
        htmx.span(texts.drop_zone_uploading, css=_UNTIL_SENT),
        htmx.span(texts.drop_zone_processing, css=_ONCE_SENT),
        data={LOADER: ""},
        css=[FILE_SIZE, _WORDS, _IN_FLIGHT],
    )


def _upload_bar(track: Style, /) -> Node:
    # the bar of the upload of a file on its ``track``; the script gives it its value while a part
    # of the form is sent
    return htmx.span(
        htmx.span(css=_BAR_STRIPE),
        htmx.span(css=_BAR_FILL),
        role="progressbar",
        aria_label=_named_label(
            state_of(Texts).drop_zone_progress_label, what="The progress bar of a drop zone"
        ),
        aria_valuemin=0,
        aria_valuemax=100,
        data={LOADER: ""},
        css=[track, _IN_FLIGHT],
    )


def refused_files(control_id: str, *, files_css: Style, item: Node) -> Node:
    """The list of the files the script refused and the template of its items (internal).

    Each refused file is listed with why (``DROP_ZONE_REASON`` of ``item``) until it is dismissed
    (its ``DROP_ZONE_DISMISS`` button), a file held is removed or the next choice is all valid.
    """
    return htmx.fragment(
        htmx.ul(
            hidden=True,
            id=f"{control_id}-refused",
            data={DROP_ZONE_PART: DROP_ZONE_REFUSED},
            css=files_css,
        ),
        htmx.template(item, data={DROP_ZONE_PART: DROP_ZONE_REFUSED_ITEM}),
    )


def chip_item() -> Node:
    """A file held as a chip - its icon, its name, its size and the button which removes it
    (internal).

    The item of ``held_files`` for the composer of a chat, the button named by
    ``drop_zone_remove_label`` of ``Texts``. While the form sends the files, the chip shows the
    upload as a row of a drop zone does, its bar along its bottom, and its button cancels the
    request (``drop_zone_cancel_label``).
    """
    remove: str = _remove_label(None)
    cancel: str = _cancel_label(None)
    return htmx.li(
        icon("file", size="small"),
        htmx.span(data={DROP_ZONE_PART: DROP_ZONE_NAME}, css=CHIP_NAME),
        htmx.span(data={DROP_ZONE_PART: DROP_ZONE_SIZE}, css=[FILE_SIZE, _AT_REST]),
        _upload_words(),
        _file_button("x", remove, DROP_ZONE_REMOVE, _AT_REST),
        _file_button("x", cancel, DROP_ZONE_CANCEL, _IN_FLIGHT),
        _upload_bar(_CHIP_BAR),
        css=CHIP,
    )


def refused_chip() -> Node:
    """A file refused as a chip - the error icon, its name, the word of its cause in the colour of
    an error and the button which dismisses it (internal), for ``refused_files`` of the composer of
    a chat.

    The word is the one the root gives for the cause (``DROP_ZONE_WRONG_TYPE_WORD`` and the
    others); the button is named by ``drop_zone_remove_label`` of ``Texts``.
    """
    remove: str = _remove_label(None)
    return htmx.li(
        icon("error", size="small"),
        htmx.span(data={DROP_ZONE_PART: DROP_ZONE_NAME}, css=CHIP_NAME),
        htmx.span(data={DROP_ZONE_PART: DROP_ZONE_REASON}, css=_CHIP_WORD),
        _file_button("x", remove, DROP_ZONE_DISMISS),
        css=[CHIP, _CHIP_REFUSED],
    )


def held_files(
    control_id: str,
    *,
    name: str,
    accept: Sequence[str] | None,
    max_size: int | None,
    max_files: int | None,
    files_css: Style,
    item: Node,
    input_css: Style | Sequence[Style],
    described_by: str | None,
    required: bool = False,
    disabled: bool = False,
    invalid: bool = False,
) -> HeldFiles:
    """The file input ``control_id`` and the list of its files, as the client script drives them.

    Internal: the one writer of the parts of ``ui.drop_zone`` and of the attachments of
    ``ui.chat_composer``. The limits are checked by the caller (``verified_accept``,
    ``verified_limit``); the messages of refused files are the texts of ``Texts``, and the sizes of
    the files are written by the rule of ``size_text``. ``item`` is what the script fills for each
    file held, in the list of ``files_css``: its parts ``DROP_ZONE_NAME``, ``DROP_ZONE_SIZE`` and
    the buttons named as templates of ``{name}``. The error of the input, ``<control_id>-error``,
    is written by the caller.
    """
    texts: Texts = state_of(Texts)
    formats: Formats = state_of(Formats)
    carried: Mapping[str, str | None] = {
        DROP_ZONE: "",
        DROP_ZONE_ACCEPT: ",".join(accept) if accept else None,
        DROP_ZONE_MAX_SIZE: None if max_size is None else str(max_size),
        DROP_ZONE_MAX_FILES: None if max_files is None else str(max_files),
        DROP_ZONE_WRONG_TYPE: checked_client_text(texts.drop_zone_wrong_type, frozenset({_NAME})),
        DROP_ZONE_TOO_LARGE: checked_client_text(
            texts.drop_zone_too_large, frozenset({_NAME, _LIMIT})
        ),
        DROP_ZONE_TOO_MANY: checked_client_text(texts.drop_zone_too_many, frozenset({_LIMIT})),
        # what the script writes the size of a file held by, as ``size_text`` writes it
        DROP_ZONE_KILOBYTE: str(_KILOBYTE),
        DROP_ZONE_MEGABYTE: str(_MEGABYTE),
        DROP_ZONE_BYTES_TEXT: checked_client_text(texts.file_size_bytes_text, frozenset({_SIZE})),
        DROP_ZONE_KILOBYTES_TEXT: checked_client_text(
            texts.file_size_kilobytes_text, frozenset({_SIZE})
        ),
        DROP_ZONE_MEGABYTES_TEXT: checked_client_text(
            texts.file_size_megabytes_text, frozenset({_SIZE})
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
                css=files_css,
            ),
            htmx.template(item, data={DROP_ZONE_PART: DROP_ZONE_ITEM}),
        ),
    )
