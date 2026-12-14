from collections.abc import Sequence
from typing import Final

from paive._hooks import SEARCH
from paive._routing import Address
from paive.components._base import Action, ActionAttributes, Target, accessible_name, focus_ring
from paive.components._buttons import live_attributes, split_data
from paive.components._fields import (
    FIELD_INPUT,
    Option,
    chosen_value,
    field_group,
    field_id,
    option_label,
    resolved_options,
)
from paive.components._icons import icon
from paive.components._layout import VISUALLY_HIDDEN
from paive.markup import MarkupError, Node, Styles, htmx

# how long a search waits for the user to stop typing, in seconds - above it the results would
# seem not to follow the typing at all
MAX_DELAY: Final = 5.0


def verified_delay(value: float, what: str, /) -> float:
    """The delay of ``what``, in seconds, when it is 0 to ``MAX_DELAY``; else a ``MarkupError``."""
    if isinstance(value, bool) or not 0 <= value <= MAX_DELAY:
        raise MarkupError(f"The delay of {what} is between 0 and {MAX_DELAY:g} seconds")

    return value


def delayed(events: str, delay: float, /) -> str:
    """The trigger of ``events`` which waits ``delay`` seconds for the typing to pause, if any."""
    return events if delay == 0 else f"{events} delay:{round(delay * 1000)}ms"


_SEARCH: Final = htmx.style(margin=0)
# the search icon sits inside the field, at its start edge, and the text is padded past it; the
# rule is on the wrapper, so it wins over the padding of the field whatever the order of the styles
_SEARCH_FIELD: Final = htmx.style(
    position="relative",
    when={" > input": {"padding-inline-start": "2.1rem"}},
)
_SEARCH_ICON: Final = htmx.style(
    position="absolute",
    inset_inline_start="0.7rem",
    top="50%",
    display="flex",
    color="var(--pv-muted)",
    pointer_events="none",
    transform="translateY(-50%)",
)
# a segmented control is a row of joined choices; the choice made is told by the weight and the bar
# under it as well as by the color. Its colors are properties of its own: the forced-colors mode
# drops background colors and box shadows, so there it opts out of the forced colors and sets
# system colors by them
_SEGMENTED: Final = htmx.style(
    display="inline-flex",
    justify_self="start",
    max_width="100%",
    border="1px solid var(--pv-border-strong)",
    border_radius="var(--pv-radius)",
)
_SEGMENT: Final = htmx.style(
    {
        "--seg-bg": "var(--pv-surface)",
        "--seg-text": "var(--pv-text)",
        "--seg-on-bg": "var(--pv-accent-soft)",
        "--seg-on-text": "var(--pv-text)",
        "--seg-bar": "var(--pv-accent-fg)",
        "--seg-hover": "var(--pv-surface-2)",
        "--seg-line": "var(--pv-border-strong)",
        "--seg-focus": "var(--pv-focus)",
    },
    # the radio is hidden and stays focusable, so the label is what it is placed against
    position="relative",
    display="flex",
    align_items="center",
    justify_content="center",
    min_height="max(2rem, 24px)",
    padding="0.25rem 0.9rem",
    font_size="0.9rem",
    color="var(--seg-text)",
    cursor="pointer",
    background="var(--seg-bg)",
    when={
        ":not(:first-child)": {"border-inline-start": "1px solid var(--seg-line)"},
        ":hover": {"background": "var(--seg-hover)"},
        ":has(> input:checked)": {
            "font-weight": 600,
            "color": "var(--seg-on-text)",
            "background": "var(--seg-on-bg)",
            "box-shadow": "inset 0 -3px 0 var(--seg-bar)",
        },
        ":has(> input:focus-visible)": {
            **focus_ring(2, color="var(--seg-focus)"),
            "z-index": 1,
        },
        ":first-child": {
            "border-start-start-radius": "var(--pv-radius)",
            "border-end-start-radius": "var(--pv-radius)",
        },
        ":last-child": {
            "border-start-end-radius": "var(--pv-radius)",
            "border-end-end-radius": "var(--pv-radius)",
        },
        ":has(> input:disabled)": {"opacity": 0.5, "cursor": "not-allowed"},
    },
    media={
        "(forced-colors: active)": {
            "forced-color-adjust": "none",
            "--seg-bg": "Canvas",
            "--seg-text": "CanvasText",
            "--seg-on-bg": "Highlight",
            "--seg-on-text": "HighlightText",
            "--seg-bar": "HighlightText",
            "--seg-hover": "Canvas",
            "--seg-line": "ButtonText",
            "--seg-focus": "Highlight",
        },
    },
)

# every style above, for the application to declare them
STYLES: Final = Styles.of(_SEARCH, _SEARCH_FIELD, _SEARCH_ICON, _SEGMENTED, _SEGMENT)


def search(
    label: str,
    *,
    name: str,
    endpoint: Address,
    target: str | Target,
    value: str = "",
    placeholder: str | None = None,
    delay: float = 0.3,
) -> Node:
    """A live search: a ``GET`` form with a search input, which asks ``endpoint`` as the user types.

    The ``endpoint`` is an address - a path, or a handler or ``Endpoint`` resolved through the
    ``routing()`` middleware.

    The request is sent ``delay`` seconds (0 to 5, 0.3 when not given) after the last key, and at
    once on Enter,
    which never reloads the page (the query sent by Enter is not sent again by the delayed request
    still waiting, which needs the client script); a newer request replaces a running one, whose
    answer would be stale. The answer goes to ``target``: make it a live region (``ui.region``,
    ``aria-live="polite"``) so the results are announced, and a ``Target`` is named by the input
    as the element it controls (``aria-controls``). The ``label`` names the form, a search
    landmark, and the input - it is visible to assistive technology only, as a placeholder is no
    label; the field shows a decorative search icon at its start. The input has the id ``pv-<name>``
    and sends ``name``.
    """
    verified_delay(delay, "a search")

    control_id: str = field_id(None, name)
    sent: ActionAttributes = live_attributes(
        Action(
            endpoint=endpoint,
            method="get",
            target=target,
            # ``submit`` is Enter, which the form would otherwise send as a page load. ``search``
            # is left out: it fires on Enter as well, and the second request would abort the
            # first. The delayed ``input`` which still waits when Enter is pressed would send the
            # same query once more: the client script (``client/search.js``) drops that request
            trigger=f"{delayed('input', delay)}, submit",
        ),
        data={SEARCH: ""},
    )
    rest, written = split_data(sent)
    label = accessible_name(label, what="A search label")
    return htmx.form(
        htmx.label(label, for_=control_id, css=VISUALLY_HIDDEN),
        htmx.div(
            htmx.span(icon("search"), css=_SEARCH_ICON),
            htmx.input(
                id=control_id,
                name=name,
                type="search",
                value=value or None,
                placeholder=placeholder,
                autocomplete="off",
                aria_controls=target.id if isinstance(target, Target) else None,
                css=FIELD_INPUT,
            ),
            css=_SEARCH_FIELD,
        ),
        role="search",
        aria_label=label,
        data=written,
        css=_SEARCH,
        **rest,
    )


def segmented(
    label: str,
    *,
    name: str,
    options: Sequence[Option | str],
    value: str | None = None,
    action: Action | None = None,
) -> Node:
    """A segmented control: a choice of one of ``options``, shown as a row of joined buttons.

    It is a group of radio buttons named by the ``label`` (a ``fieldset``), so the arrow keys move
    the choice, as they do for any radio group, and it sends ``name`` with a form. The radios are
    hidden by style and stay focusable; the focus shows on the segment. The choice made is shown by
    its weight and a bar, not by the color alone. ``value`` is the chosen one, which has to be an
    enabled option. The group has the id ``pv-<name>`` and its options ``pv-<name>-0``,
    ``pv-<name>-1`` and so on.

    With an ``action`` a change sends it, the choice with it; the newest request replaces a
    running one. A ``GET`` or ``DELETE`` sends the choice alone, any other method also the form
    around the control, and its ``include`` is added to the group.
    """
    value = chosen_value(value)
    known: Sequence[Option] = resolved_options(options)
    if not known:
        raise MarkupError("A segmented control needs at least one option")

    if value is not None and value not in (option.value for option in known if not option.disabled):
        raise MarkupError(f"Segmented value {value!r} is not one of its enabled options")

    sent: ActionAttributes = {}
    if action is not None:
        # the request is made by the group, which is no form: it names itself to be sent with the
        # choice made, as the radios are within it
        sent = live_attributes(
            action.updating(
                trigger="change" if action.trigger is None else action.trigger,
                include="this" if action.include is None else f"this, {action.include}",
            )
        )

    group_id: str = field_id(None, name)
    return field_group(
        label,
        htmx.div(
            [
                htmx.label(
                    htmx.input(
                        id=f"{group_id}-{index}",
                        name=name,
                        type="radio",
                        value=option.value,
                        checked=option.value == value,
                        disabled=option.disabled,
                        css=VISUALLY_HIDDEN,
                    ),
                    htmx.span(accessible_name(option_label(option), what="An option label")),
                    css=_SEGMENT,
                )
                for index, option in enumerate(known)
            ],
            css=_SEGMENTED,
            **sent,
        ),
        group_id=group_id,
        required=False,
        hint=None,
        error=None,
    )
