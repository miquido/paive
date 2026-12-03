from collections.abc import Mapping, Sequence, Set
from typing import Final

from paive._context import state_of
from paive._hooks import (
    DROP_ZONE,
    DROP_ZONE_ACCEPT,
    DROP_ZONE_DRAGGING,
    DROP_ZONE_ITEM,
    DROP_ZONE_LIST,
    DROP_ZONE_MAX_FILES,
    DROP_ZONE_MAX_SIZE,
    DROP_ZONE_NAME,
    DROP_ZONE_PART,
    DROP_ZONE_REMOVE,
    DROP_ZONE_SIZE,
    DROP_ZONE_TOO_LARGE,
    DROP_ZONE_TOO_MANY,
    DROP_ZONE_WRONG_TYPE,
)
from paive.components._base import Target, accessible_name, names_control
from paive.components._fields import (
    described,
    field_id,
    field_label,
    field_notes,
    verified_accept,
)
from paive.components._icons import icon
from paive.markup import MarkupError, Node, Styles, htmx
from paive.texts import Texts, client_template

_NAME: Final = "name"
_LIMIT: Final = "limit"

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
        ":focus-within": {"outline": "2px solid var(--pv-accent)", "outline-offset": "2px"},
        f"[data-{DROP_ZONE_DRAGGING}]": {
            "border-color": "var(--pv-accent)",
            "background": "var(--pv-accent-soft, var(--pv-surface))",
        },
        ":has(input:disabled)": {"opacity": 0.6},
    },
)
_PROMPT: Final = htmx.style(color="var(--pv-muted)")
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
_ITEM_SIZE: Final = htmx.style(flex="none", font_size="0.8rem", color="var(--pv-muted)")
_REMOVE: Final = htmx.style(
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
        ":focus-visible": {"outline": "2px solid var(--pv-accent)", "outline-offset": "1px"},
    },
    media={"(forced-colors: active)": {"border": "1px solid ButtonText"}},
)
STYLES: Final = Styles.of(
    _ZONE,
    _PROMPT,
    _INPUT,
    _LIST,
    _ITEM,
    _ITEM_NAME,
    _ITEM_SIZE,
    _REMOVE,
)


def _template(template: str, names: Set[str], /) -> str:
    # a text of ``Texts`` or of a call as the client script fills it, by the one rule of ``Texts``
    try:
        return client_template(template, names)

    except ValueError as exc:
        raise MarkupError(str(exc)) from exc


def _verified_limit(value: int | None, what: str, minimum: int, /) -> None:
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
    ``drop_zone_wrong_type``, ``drop_zone_too_large`` and ``drop_zone_too_many``.
    """
    verified_accept(accept)
    _verified_limit(max_size, "The max_size of a drop zone", 1)
    _verified_limit(max_files, "The max_files of a drop zone", 1)

    texts: Texts = state_of(Texts)
    control_id: str = field_id(id, name)
    prompt_id: str = f"{control_id}-prompt"
    prompt_text: str = accessible_name(
        texts.drop_zone_prompt if prompt is None else prompt, what="The prompt of a drop zone"
    )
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
    }
    notes: str | None = described(control_id, hint=hint, error=error, error_slot=True)
    return htmx.div(
        field_label(label, control_id, required=required),
        htmx.span(prompt_text, id=prompt_id, css=_PROMPT),
        htmx.input(
            id=control_id,
            name=name,
            type="file",
            accept=",".join(accept) if accept else None,
            multiple=max_files != 1,
            required=required,
            disabled=disabled,
            aria_describedby=f"{prompt_id} {notes}",
            aria_invalid=True if error else None,
            css=_INPUT,
        ),
        htmx.ul(
            hidden=True, id=f"{control_id}-files", data={DROP_ZONE_PART: DROP_ZONE_LIST}, css=_LIST
        ),
        htmx.template(
            htmx.li(
                htmx.span(data={DROP_ZONE_PART: DROP_ZONE_NAME}, css=_ITEM_NAME),
                htmx.span(data={DROP_ZONE_PART: DROP_ZONE_SIZE}, css=_ITEM_SIZE),
                htmx.button(
                    icon("x", size="small"),
                    type="button",
                    aria_label=remove,
                    title=remove,
                    data={DROP_ZONE_PART: DROP_ZONE_REMOVE},
                    css=_REMOVE,
                ),
                css=_ITEM,
            ),
            data={DROP_ZONE_PART: DROP_ZONE_ITEM},
        ),
        field_notes(control_id, hint=hint, error=error, error_slot=True),
        data={key: value for key, value in carried.items() if value is not None},
        css=_ZONE,
    )
