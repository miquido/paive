import json
from collections.abc import Sequence
from typing import Final

from paive._context import state_of
from paive._hooks import (
    ERROR_SUFFIX,
    JSON_EDITOR,
    JSON_FORMAT,
    JSON_INVALID,
    MARKDOWN_ACTION,
    MARKDOWN_BOLD,
    MARKDOWN_CODE,
    MARKDOWN_EDITOR,
    MARKDOWN_ITALIC,
    MARKDOWN_LINK,
    MARKDOWN_LIST,
)
from paive._routing import Address
from paive.components._base import (
    TEXT_STYLES,
    Action,
    Target,
    accessible_name,
    focus_ring,
    names_control,
)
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
from paive.components._icons import icon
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
# the tab list of the Markdown editor and its tabs - those of ``tabs`` - drawn as a segmented
# control by the box around them: by the roles of the elements, as ``tabs`` makes them, through the
# child combinators, so no tabs of the preview are reached, and of a higher weight than the rules of
# the tab, which they replace - its states too (the focus ring, inset, is the tab's). The track is
# the translucent fill, which reads on the second surface. The colours of the segments are
# properties of the box: the forced-colors mode drops background colours, so there the segments opt
# out of the forced colours and take system colours by them, as the segments of ``segmented`` do
_TAB_LIST: Final = ' > div > [role="tablist"]'
_SEGMENT: Final = f'{_TAB_LIST} > [role="tab"]'
# the Markdown editor stands on the second surface with its tabs, its text area on the page ground
# in the mono of the code; rules of the text area by its tag, as its box is made by ``text_area``.
# The panel is closer to the tab list than the panel of ``tabs``: the toolbar is its first row
_MARKDOWN_BOX: Final = htmx.style(
    {
        "--md-segment-text": "var(--pv-muted)",
        "--md-segment-hover-text": "var(--pv-text)",
        "--md-segment-hover": "var(--pv-fill-ghost-hover)",
        "--md-segment-press": "var(--pv-fill-ghost-pressed)",
        "--md-segment-on": "var(--pv-surface)",
        "--md-segment-on-text": "var(--pv-text)",
        "--md-segment-focus": "var(--pv-focus)",
    },
    background="var(--pv-surface-2)",
    border_radius="var(--pv-radius)",
    when={
        _TAB_LIST: {
            "gap": "2px",
            "width": "fit-content",
            "max-width": "calc(100% - 1rem)",
            "margin": "0.5rem 0.5rem 0",
            "padding": "2px",
            "background": "var(--pv-fill)",
            "border": "none",
            "border-radius": "0.375rem",
        },
        _SEGMENT: {
            **TEXT_STYLES["paragraph-small"],
            "box-sizing": "border-box",
            "justify-content": "center",
            "height": "1.5rem",
            "min-height": "24px",
            "padding": "0 0.5rem",
            "margin": 0,
            "color": "var(--md-segment-text)",
            "border": "none",
            "border-radius": "0.25rem",
            "forced-color-adjust": "none",
        },
        f"{_SEGMENT}:hover": {
            "color": "var(--md-segment-hover-text)",
            "background": "var(--md-segment-hover)",
        },
        f"{_SEGMENT}:active": {"background": "var(--md-segment-press)"},
        f"{_SEGMENT}:focus-visible": {"outline-color": "var(--md-segment-focus)"},
        # after the pointer, of the same weight: the selected segment has no states of its own
        f'{_SEGMENT}[aria-selected="true"]': {
            "font-weight": 500,
            "color": "var(--md-segment-on-text)",
            "background": "var(--md-segment-on)",
        },
        ' > div > [role="tabpanel"]': {"padding-top": "0.5rem"},
        " textarea": {
            **TEXT_STYLES["code-medium"],
            "min-height": "6rem",
            "background": "var(--pv-bg)",
        },
        " textarea:hover": {"background": "var(--pv-bg)"},
    },
    media={
        "(forced-colors: active)": {
            "--md-segment-text": "CanvasText",
            "--md-segment-hover-text": "CanvasText",
            "--md-segment-hover": "Canvas",
            "--md-segment-press": "Canvas",
            "--md-segment-on": "Highlight",
            "--md-segment-on-text": "HighlightText",
            "--md-segment-focus": "Highlight",
        },
    },
)
# the toolbar above the text area, with the divider under it; written hidden, as its buttons work
# only with the script, which shows it
_MARKDOWN_TOOLS: Final = htmx.style(
    display="flex",
    flex_wrap="wrap",
    gap="2px",
    padding="0.25rem 0.25rem 0.25rem 0.5rem",
    border_bottom="1px solid var(--pv-border)",
    when={"[hidden]": {"display": "none"}},
)
# a button of the toolbar: a ghost square of 24px in the colour of icons, its focus ring inset; the
# edge is transparent, which the forced-colors mode draws
_MARKDOWN_TOOL: Final = htmx.style(
    TEXT_STYLES["label-medium"],
    display="inline-flex",
    align_items="center",
    justify_content="center",
    box_sizing="border-box",
    width="1.5rem",
    min_width="24px",
    height="1.5rem",
    min_height="24px",
    padding=0,
    font_family="inherit",
    color="var(--pv-icon)",
    cursor="pointer",
    background="transparent",
    border="1px solid transparent",
    border_radius="0.25rem",
    when={
        ":not(:disabled):hover": {"background": "var(--pv-fill-ghost-hover)"},
        ":not(:disabled):active": {"background": "var(--pv-fill-ghost-pressed)"},
        ":focus-visible": focus_ring(-2),
        ":disabled": {"color": "var(--pv-text-disabled)", "cursor": "not-allowed"},
    },
)
# the glyphs of the bold and italic buttons are letters in the look they give - Fira Sans has no
# 700 nor an italic, so the bold one is the heaviest bundled weight and the italic a slant
_MARKDOWN_BOLD: Final = htmx.style(font_weight=600)
_MARKDOWN_ITALIC: Final = htmx.style(font_style="italic")

# every style above, for the application to declare them
STYLES: Final = Styles.of(
    _JSON_ACTIONS,
    _CODE_SURFACE,
    _MARKDOWN_BOX,
    _MARKDOWN_TOOLS,
    _MARKDOWN_TOOL,
    _MARKDOWN_BOLD,
    _MARKDOWN_ITALIC,
)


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
def markdown_editor(  # noqa: PLR0913 - the attributes of a text area and the words of its controls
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
    bold_label: str | None = None,
    italic_label: str | None = None,
    link_label: str | None = None,
    list_label: str | None = None,
    code_label: str | None = None,
) -> Node:
    """A text area for Markdown with a toolbar and a preview tab, rendered by the server.

    The ``preview_endpoint`` is an address - a path, or a handler or ``Endpoint`` resolved through
    the ``routing()`` middleware.

    ``Write`` holds the text area (``id``, ``hint`` and ``error`` as for a ``text_area``), named by
    the ``label`` shown above the tabs - the one label of the editor - and
    ``Preview`` a panel which posts to ``preview_endpoint`` every time it is shown - the text is
    sent as
    ``name``, with every other field of the form the editor is in - and shows the answer, which
    the previous one is replaced by. ``label`` also names the tab list. The tabs are those of
    ``tabs``: arrow keys, ``Home`` and ``End``; a newer request replaces the one still running.
    ``loading`` is what the panel says until the first answer. The tab list is drawn as a
    segmented control.

    Above the text area, in ``Write``, a toolbar named ``label`` (``role="toolbar"``: one stop of
    the tab order, the arrow keys, ``Home`` and ``End`` move between its buttons) edits the
    selection of the text area: Bold wraps it in ``**``, Italic in ``_``, Code in a pair of
    backticks - or in a fenced block when it spans lines -, Link makes ``[selection](https://)``
    with the address selected for typing over, and List puts a dash and a space (``-``) before each
    line it touches.
    With nothing selected the marks are written and the caret is put between them. The edit is one
    step of the undo of the browser where it keeps one (through ``insertText``), the text area gets
    an ``input`` event and the focus. The buttons are named ``bold_label``, ``italic_label``,
    ``link_label``, ``list_label`` and ``code_label``. The toolbar needs the client script: without
    it the toolbar is hidden.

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
    # the first button is the stop of the tab order, the arrow keys move it
    tools: Sequence[Node] = (
        _tool(
            MARKDOWN_BOLD,
            texts.markdown_editor_bold_label if bold_label is None else bold_label,
            htmx.span("B", css=_MARKDOWN_BOLD),
            first=True,
        ),
        _tool(
            MARKDOWN_ITALIC,
            texts.markdown_editor_italic_label if italic_label is None else italic_label,
            htmx.span("I", css=_MARKDOWN_ITALIC),
        ),
        _tool(
            MARKDOWN_LINK,
            texts.markdown_editor_link_label if link_label is None else link_label,
            icon("link", size="small"),
        ),
        _tool(
            MARKDOWN_LIST,
            texts.markdown_editor_list_label if list_label is None else list_label,
            icon("list", size="small"),
        ),
        _tool(
            MARKDOWN_CODE,
            texts.markdown_editor_code_label if code_label is None else code_label,
            icon("code", size="small"),
        ),
    )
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
            content=(
                htmx.div(
                    tools,
                    role="toolbar",
                    aria_label=accessible_name(label, what="A toolbar label"),
                    hidden=True,
                    data={MARKDOWN_EDITOR: control_id},
                    css=_MARKDOWN_TOOLS,
                ),
                # the label is the one above the tabs: the area is named by it (``for``)
                unlabelled_text_area(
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


def _tool(action: str, label: str, glyph: Node, /, *, first: bool = False) -> Node:
    # a button of the toolbar of the Markdown editor; the glyph is decoration, the label names it
    name: str = accessible_name(label, what=f"The {action} button of a Markdown editor")
    return htmx.button(
        glyph,
        type="button",
        aria_label=name,
        title=name,
        tabindex=0 if first else -1,
        data={MARKDOWN_ACTION: action},
        css=_MARKDOWN_TOOL,
    )
