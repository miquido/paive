import json
from collections.abc import Sequence
from typing import Final

from paive._context import state_of
from paive._hooks import ERROR_SUFFIX, JSON_EDITOR, JSON_FORMAT, JSON_INVALID
from paive._routing import Address
from paive.components._base import TEXT_STYLES, Action, Target, accessible_name, names_control
from paive.components._buttons import button_styles, live_attributes
from paive.components._feedback import loading as loading_placeholder
from paive.components._fields import (
    FIELD,
    FIELD_ERROR,
    FIELD_INPUT,
    FIELD_LABEL,
    FIELD_LABEL_WHAT,
    FIELD_MONOSPACE,
    described,
    field_id,
    field_notes,
    required_mark,
    unlabelled_text_area,
)
from paive.components._navigation import SHOW, Tab, tab_panel_id, tabs
from paive.markup import JsonValue, Node, Styles, htmx
from paive.markup._values import parsed_json, readable_json
from paive.texts import Texts, checked_client_text

_JSON_ACTIONS: Final = htmx.style(
    display="flex", flex_wrap="wrap", align_items="center", gap="0.5rem"
)
# a large editing surface sits on the page ground, lighter than the box of a field, so a big block
# of code does not look heavy; the pointer changes nothing, as it is no small control to find
_CODE_SURFACE: Final = htmx.style(
    background="var(--pv-bg)", when={":hover": {"background": "var(--pv-bg)"}}
)
# the Markdown editor stands on the second surface with its tabs, its text area on the page ground
# in the mono of the code; rules of the text area by its tag, as its box is made by ``text_area``
_MARKDOWN_BOX: Final = htmx.style(
    background="var(--pv-surface-2)",
    border_radius="var(--pv-radius)",
    when={
        " textarea": {**TEXT_STYLES["code-medium"], "background": "var(--pv-bg)"},
        " textarea:hover": {"background": "var(--pv-bg)"},
    },
)

# every style above, for the application to declare them
STYLES: Final = Styles.of(_JSON_ACTIONS, _CODE_SURFACE, _MARKDOWN_BOX)


def parse_json_field(text: str) -> JsonValue:
    """The value of the text of a ``json_editor``, for the server to check what it was sent.

    Parsed by the rules of JSON as the browser applies them: ``NaN`` and the infinities are
    refused as ``JSON.parse`` refuses them, and so is an empty text.

    Raises
    ------
    ValueError
        When the text is not JSON - never a ``MarkupError``, which is for mistakes of the code
        building a page, not for what a user typed. The message is the reason and the place, for
        example ``Expecting ',' delimiter at line 3, column 5``, to show as the ``error`` of the
        field. It is English: translate it if the application is not.
    """

    try:
        return parsed_json(text)

    except json.JSONDecodeError as exc:
        raise ValueError(f"{exc.msg} at line {exc.lineno}, column {exc.colno}") from None

    except RecursionError:
        raise ValueError("The value is nested too deeply") from None


def _editor_text(value: str | JsonValue, /) -> str | None:
    # a text is what the user typed (or the server kept), anything else is a value to write out
    if value is None or isinstance(value, str):
        return value

    # no limit of depth: what ``parse_json_field`` read is given back
    return readable_json(value, what="The value")


@names_control
def json_editor(
    label: str,
    *,
    name: str,
    value: str | JsonValue = None,
    id: str | Target | None = None,  # noqa: A002
    rows: int = 12,
    required: bool = False,
    hint: str | None = None,
    error: str | None = None,
    invalid: str | None = None,
    format_label: str | None = None,
) -> Node:
    """A monospace text area for JSON which says while it is typed in whether it parses.

    The ``id`` of the text area is as for ``text_area``. A ``value`` which is a ``str`` is the
    text as it is - what the user typed, given back with an ``error``; any other value is written
    as JSON with an indent of 2, ``None`` leaving it empty.

    The client script parses the text with ``JSON.parse`` shortly after the typing stops - never per
    keystroke - marks the area ``aria-invalid`` and writes ``invalid`` (with ``{reason}``, the
    message of the browser, which is English) into a polite message the area is described by. A
    valid or empty text clears both; a server ``error`` keeps the mark. The ``Format`` button
    (``format_label``) rewrites a valid text with an indent of 2 and keeps the focus in the area -
    through ``JSON.parse``, so it may change what the browser reads differently from Python: a
    number beyond a double's precision, a repeated key.

    The browser's check is a help, the server is the authority: read the text with
    ``parse_json_field``, which raises ``ValueError`` for a text which is not JSON, and show its
    message as the ``error`` of the field.

        try:
            payload = parse_json_field(form["payload"])
        except ValueError as exc:
            return ui.json_editor("Payload", name="payload", value=form["payload"], error=str(exc))
    """
    texts: Texts = state_of(Texts)
    invalid = texts.json_editor_invalid if invalid is None else invalid
    format_label = accessible_name(
        texts.json_editor_format_label if format_label is None else format_label,
        what="The format button of a JSON editor",
    )
    control_id: str = field_id(id, name)
    # the text goes to the client with the place of the reason left in it, which the client fills
    template: str = checked_client_text(invalid, frozenset({"reason"}))
    message_id: str = f"{control_id}-json"
    # the hint, the live message of the editor and the error, in the order ``described`` gives the
    # ones which exist
    notes: Sequence[str] = (
        (described(control_id, hint=hint, error=None) or ""),
        message_id,
        (f"{control_id}{ERROR_SUFFIX}" if error else ""),
    )
    return htmx.div(
        htmx.label(
            accessible_name(label, what=FIELD_LABEL_WHAT),
            required_mark(required),
            for_=control_id,
            css=FIELD_LABEL,
        ),
        htmx.textarea(
            _editor_text(value),
            id=control_id,
            name=name,
            rows=rows,
            required=required,
            spellcheck=False,
            aria_describedby=" ".join(note for note in notes if note),
            aria_invalid=True if error else None,
            data={JSON_EDITOR: message_id},
            css=[FIELD_INPUT, FIELD_MONOSPACE, _CODE_SURFACE],
        ),
        htmx.div(
            htmx.button(
                format_label,
                type="button",
                data={JSON_FORMAT: control_id},
                css=button_styles("ghost", "small", False),
            ),
            # a polite live region, there from the start and empty: it is told when its text
            # changes - not an alert, which would interrupt every keystroke which breaks the text
            htmx.span(
                id=message_id, aria_live="polite", data={JSON_INVALID: template}, css=FIELD_ERROR
            ),
            css=_JSON_ACTIONS,
        ),
        field_notes(control_id, hint=hint, error=error),
        css=FIELD,
    )


@names_control
def markdown_editor(
    label: str,
    *,
    name: str,
    preview_endpoint: Address,
    value: str | None = None,
    id: str | Target | None = None,  # noqa: A002
    rows: int = 10,
    required: bool = False,
    hint: str | None = None,
    error: str | None = None,
    write_label: str | None = None,
    preview_label: str | None = None,
    loading: str | None = None,
) -> Node:
    """A text area for Markdown with a preview tab, rendered by the server.

    The ``preview_endpoint`` is an address - a path, or a handler or ``Endpoint`` resolved through
    the ``routing()`` middleware.

    ``Write`` holds the text area (``id``, ``hint`` and ``error`` as for a ``text_area``), named by
    the ``label`` shown above the tabs - the one label of the editor - and
    ``Preview`` a panel which posts to ``preview_endpoint`` every time it is shown - the text is
    sent as
    ``name``, with every other field of the form the editor is in - and shows the answer, which
    the previous one is replaced by. ``label`` also names the tab list. The tabs are those of
    ``tabs``: arrow keys, ``Home`` and ``End``; a newer request replaces the one still running.
    ``loading`` is what the panel says until the first answer.

    ``preview_endpoint`` answers with the rendered text, which it renders itself - the library does
    not guess what is Markdown:

        async def preview(request: Request) -> Response:
            form = await read_form(request, limit=65_536)
            return fragment_response(ui.markdown(form.get("body", "") if form else ""))

    A ``required`` text area cannot be reported while its tab is hidden: the browser has no field
    to focus, so a form sent from ``Preview`` is refused without the message of the field.
    """
    texts: Texts = state_of(Texts)
    write_label = accessible_name(
        texts.markdown_editor_write_label if write_label is None else write_label,
        what="The write tab of a Markdown editor",
    )
    preview_label = accessible_name(
        texts.markdown_editor_preview_label if preview_label is None else preview_label,
        what="The preview tab of a Markdown editor",
    )
    loading = texts.markdown_editor_loading if loading is None else loading
    control_id: str = field_id(id, name)
    editor_id: str = f"{control_id}-editor"
    # a request replaces the one still running: its text is stale
    sent = live_attributes(
        Action(
            endpoint=preview_endpoint,
            method="post",
            include=Target(id=control_id).selector,
            # the panel is shown by the client script, which sends the event to it (SHOW)
            trigger=f"{SHOW} from:{Target(id=tab_panel_id(editor_id, 'preview')).selector}",
        )
    )
    editor: Node = tabs(
        Tab(
            key="write",
            label=write_label,
            # the label is the one above the tabs: the area is named by it (``for``)
            content=unlabelled_text_area(
                None,
                name=name,
                id=control_id,
                value=value,
                rows=rows,
                required=required,
                hint=hint,
                error=error,
            ),
        ),
        Tab(
            key="preview",
            label=preview_label,
            content=htmx.div(loading_placeholder(loading), **sent),
        ),
        label=label,
        id=editor_id,
    )
    # the label first, a real one for the text area (a click on it focuses the area), then the
    # tabs and the panels - the tab list is named by the same text
    return htmx.div(
        htmx.label(
            accessible_name(label, what=FIELD_LABEL_WHAT),
            required_mark(required),
            for_=control_id,
            css=FIELD_LABEL,
        ),
        htmx.div(editor, css=_MARKDOWN_BOX),
        css=FIELD,
    )
