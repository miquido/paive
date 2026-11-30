from typing import Final, Literal, get_args

from paive.components._base import Action, Target, element_id
from paive.components._buttons import button
from paive.components._forms import form
from paive.markup import Child, MarkupError, Node, Styles, htmx

# the ``data-`` attribute (without its prefix) which marks an edit form; the client script reads the
# same name and, on Escape in the form, activates the button marked by ``EDIT_CANCEL``;
# test_editing.py keeps them equal
EDIT_FORM: Final = "edit-form"
EDIT_CANCEL: Final = "edit-cancel"
type EditMethod = Literal["put", "patch", "post"]

_EDITABLE: Final = htmx.style(display="flex", flex_wrap="wrap", align_items="center", gap="0.5rem")
_EDIT_ACTIONS: Final = htmx.style(display="flex", flex_wrap="wrap", gap="0.5rem")

_EDIT_METHODS: Final = get_args(EditMethod.__value__)

# every style above, for the application to declare them
STYLES: Final = Styles.of(
    _EDITABLE,
    _EDIT_ACTIONS,
)


def editable(
    display: Child,
    *,
    id: str | Target,  # noqa: A002
    endpoint: str,
    edit_label: str = "Edit",
) -> Node:
    """A value with an Edit button which replaces the whole element with the form from ``endpoint``.

    Answer ``endpoint`` with ``edit_form`` of the same ``id``.

    Parameters
    ----------
    display : Child
        The value shown.
    id : str | Target
        The identifier of the element, which the form replaces and its answers return to. Required
        as the component wires itself by it; the same one is given to ``edit_form``.
    endpoint : str
        The address the Edit button loads the form from (a ``GET``).
    edit_label : str
        The text of the Edit button.
    """
    element: str = element_id(id, what="Editable id")
    return htmx.div(
        display,
        button(
            edit_label,
            Action(endpoint=endpoint, method="get", target=Target(id=element), swap="outerHTML"),
            variant="ghost",
            size="small",
        ),
        id=element,
        css=_EDITABLE,
    )


def edit_form(
    *fields: Child,
    id: str | Target,  # noqa: A002
    endpoint: str,
    cancel_endpoint: str,
    method: EditMethod = "put",
    save_label: str = "Save",
    cancel_label: str = "Cancel",
) -> Node:
    """The form which replaces ``editable``: Save sends to ``endpoint``, Cancel loads another.

    Both replace the whole element - answer ``endpoint`` with ``editable`` again, or with this form
    showing the errors, and ``cancel_endpoint`` with ``editable``. Escape in the form activates
    Cancel - the client script does it, by ``EDIT_FORM`` and ``EDIT_CANCEL``, unless an input method
    is composing or a control (an open select) already handled the key.

    Parameters
    ----------
    *fields : Child
        The fields of the form; at least one.
    id : str | Target
        The identifier of the element, the same as the ``editable`` it replaces.
    endpoint : str
        Where Save sends the form.
    cancel_endpoint : str
        Where Cancel loads the display from (a ``GET``).
    method : EditMethod
        The HTTP method of Save, ``put``, ``patch`` or ``post``.
    save_label : str
        The text of the Save button.
    cancel_label : str
        The text of the Cancel button.
    """
    if not fields:
        raise MarkupError("An edit form needs fields")

    if method not in _EDIT_METHODS:
        raise MarkupError(f"An edit form sends with {', '.join(_EDIT_METHODS)}, not {method!r}")

    target: Target = Target(id=element_id(id, what="Edit form id"))
    return form(
        *fields,
        htmx.div(
            button(save_label, "submit"),
            button(
                cancel_label,
                Action(endpoint=cancel_endpoint, method="get", target=target, swap="outerHTML"),
                variant="ghost",
                data={EDIT_CANCEL: ""},
            ),
            css=_EDIT_ACTIONS,
        ),
        endpoint=endpoint,
        method=method,
        target=target,
        swap="outerHTML",
        id=target,
        data={EDIT_FORM: ""},
    )
