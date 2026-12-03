from collections.abc import Mapping, Sequence
from typing import Final, Literal, cast

from paive._routing import Address, address_for
from paive.components import _icons
from paive.components._base import (
    SYNC_DROP,
    SYNC_REPLACE,
    Action,
    ActionAttributes,
    ButtonSize,
    Requested,
    Target,
    Variant,
    accessible_name,
    adopts_id,
    attributes_of,
    own_id,
    picked,
    plain_name,
    requested,
    styled,
)
from paive.components._icons import IconName
from paive.markup import Child, HxAttributes, Node, Style, Styles, htmx

# styles are plain values - the application declares them as `Styles` state, see `STYLES`
_BUTTON: Final = htmx.style(
    display="inline-flex",
    align_items="center",
    justify_content="center",
    gap="0.4rem",
    padding="0.5rem 0.9rem",
    font="inherit",
    font_size="0.9rem",
    font_weight=500,
    line_height=1.2,
    color="var(--pv-accent-text)",
    text_decoration="none",
    white_space="nowrap",
    cursor="pointer",
    background="var(--pv-accent)",
    border="1px solid var(--pv-accent)",
    border_radius="var(--pv-radius)",
    when={
        ":hover": {"text-decoration": "none", "filter": "brightness(1.08)"},
        ":focus-visible": {"outline": "2px solid var(--pv-accent)", "outline-offset": "2px"},
        "[disabled]": {"cursor": "not-allowed", "opacity": 0.6},
        # a request in flight (htmx puts its class on the element, matched as an attribute because
        # the grammar of selectors has no classes) - the button is not disabled, which would take
        # the focus from it, so this is how it shows
        '[class~="htmx-request"]': {"cursor": "progress", "opacity": 0.7},
    },
)
_BUTTON_VARIANTS: Final[Mapping[Variant, Style | None]] = {
    "primary": None,
    "secondary": htmx.style(color="var(--pv-accent)", background="transparent"),
    "ghost": htmx.style(
        color="var(--pv-text)", background="transparent", border_color="var(--pv-border)"
    ),
    "danger": htmx.style(background="var(--pv-bad)", border_color="var(--pv-bad)"),
}
_BUTTON_SIZES: Final[Mapping[ButtonSize, Style | None]] = {
    "medium": None,
    # the minimum height keeps the target at 24px whatever the root size is
    "small": htmx.style(padding="0.25rem 0.55rem", font_size="0.8rem", min_height="24px"),
}
_BUTTON_BLOCK: Final = htmx.style(display="flex", width="100%")
# a button of an icon alone: a square, well beyond the 24px of a target
_ICON_BUTTON: Final = htmx.style(
    padding="0.5rem", min_width="2.25rem", min_height="2.25rem", font_size="1rem", line_height=1
)
_ICON_BUTTON_SIZES: Final[Mapping[ButtonSize, Style | None]] = {
    "medium": None,
    "small": htmx.style(padding="0.25rem", min_width="2rem", min_height="2rem"),
}

# every style above, for the application to declare them
STYLES: Final = Styles.of(
    _BUTTON,
    (style for style in _BUTTON_VARIANTS.values() if style is not None),
    (style for style in _BUTTON_SIZES.values() if style is not None),
    _BUTTON_BLOCK,
    _ICON_BUTTON,
    (style for style in _ICON_BUTTON_SIZES.values() if style is not None),
)


def button_styles(variant: Variant, size: ButtonSize, block: bool) -> Sequence[Style]:
    """The styles of a button, for elements which are not made by ``button``.

    ``block`` is the full width modifier of ``button(block=...)``, a layout of the same button.
    """
    return [
        *styled(_BUTTON, _BUTTON_VARIANTS, variant, "button variant"),
        *picked(_BUTTON_SIZES, size, "button size"),
        *([_BUTTON_BLOCK] if block else []),
    ]


def action_attributes(
    action: Action | Literal["submit"] | None,
    /,
    *,
    sent: Requested | None = None,
    data: Mapping[str, str] | None = None,
) -> ActionAttributes:
    """The ``hx_*`` attributes of a control which does what ``action`` says, ``hx-sync`` included.

    The one place which decides what a request does to the control which sends it, for ``button``
    and every other control built the same way. The request of an ``action`` which was found already
    (``requested``) is given as ``sent``, so it is not resolved again. The ``data`` of the control
    comes back merged with the one of the action (its ``busy``), as a control writes only one.
    """
    attributes: ActionAttributes = {}
    if isinstance(action, Action):
        attributes = attributes_of(action, requested(action) if sent is None else sent)
        attributes["hx_sync"] = SYNC_DROP

    return _with_data(attributes, data)


def split_data(attributes: ActionAttributes, /) -> tuple[HxAttributes, Mapping[str, str] | None]:
    """The ``hx_*`` attributes and the ``data`` of ``attributes`` apart, for a control which writes
    its ``data`` before them (internal)."""
    rest: HxAttributes = cast(HxAttributes, {k: v for k, v in attributes.items() if k != "data"})
    return rest, attributes.get("data")


def _with_data(attributes: ActionAttributes, data: Mapping[str, str] | None, /) -> ActionAttributes:
    merged: Mapping[str, str] = {**(data or {}), **attributes.get("data", {})}
    if merged:
        attributes["data"] = merged

    return attributes


def live_attributes(
    action: Action, /, *, data: Mapping[str, str] | None = None
) -> ActionAttributes:
    """The ``hx_*`` attributes of a control which asks the server as its value changes.

    The counterpart of ``action_attributes`` for a live request: a newer request replaces the one
    running, whose answer would be stale, so ``hx-sync`` is ``replace`` where a button drops. The
    ``data`` of the control is merged as in ``action_attributes``.
    """
    sent: ActionAttributes = action.attributes()
    sent["hx_sync"] = SYNC_REPLACE
    return _with_data(sent, data)


@adopts_id
def button(
    label: Child,
    action: Action | Literal["submit"] | None = None,
    *,
    variant: Variant = "primary",
    size: ButtonSize = "medium",
    block: bool = False,
    class_: str | None = None,
    id: str | Target | None = None,  # noqa: A002
    data: Mapping[str, str] | None = None,
    disabled: bool = False,
    icon: IconName | None = None,
) -> Node:
    """A button which asks the server for a fragment, submits its form, or does nothing itself.

    Parameters
    ----------
    label : Child
        What the button says.
    action : Action | Literal["submit"] | None
        A ``Action`` to send on click, ``"submit"`` for the form the button is in, or ``None``
        for a plain button, which scripts react to through ``data``.
    variant : Variant
        Look of the button: ``primary``, ``secondary``, ``ghost`` or ``danger``.
    size : ButtonSize
        ``medium`` or ``small``.
    block : bool
        Fill the width of the container.
    class_ : str | None
        Additional class.
    id : str | Target | None
        Identifier of the button - htmx returns the focus to the element with the same id after a
        swap which replaced it.
    data : Mapping[str, str] | None
        ``data-*`` attributes.
    disabled : bool
        The button cannot be used - it is shown with the cursor ``not-allowed``. Not what a request
        does meanwhile: that never disables it.
    icon : IconName | None
        An icon before the label, decoration - the label says what the button does.

    A request is dropped while the previous one of the button runs; the button is not disabled.
    """
    sent, written = split_data(action_attributes(action, data=data))
    return htmx.button(
        None if icon is None else _icons.icon(icon),
        plain_name(label, what="A button label"),
        id=own_id(id, what="Button id"),
        type="submit" if action == "submit" else "button",
        class_=class_,
        css=button_styles(variant, size, block),
        data=written,
        disabled=disabled,
        **sent,
    )


@adopts_id
def icon_button(
    icon: IconName,
    label: str,
    action: Action | Literal["submit"] | None = None,
    *,
    variant: Variant = "ghost",
    size: ButtonSize = "medium",
    class_: str | None = None,
    id: str | Target | None = None,  # noqa: A002
    data: Mapping[str, str] | None = None,
    disabled: bool = False,
) -> Node:
    """A square button which shows an icon alone, named by ``label`` for assistive technology.

    Parameters
    ----------
    icon : IconName
        What the button shows.
    label : str
        What the button does - its accessible name and its tooltip (``title``), required because
        the icon is no name.
    action : Action | Literal["submit"] | None
        As for ``button``.
    variant : Variant
        Look of the button, ``ghost`` when not given.
    size : ButtonSize
        ``medium`` (2.25rem) or ``small`` (2rem) - both beyond the 24px of a target.
    id : str | Target | None
        Identifier of the button.
    class_ : str | None
        Additional class.
    data : Mapping[str, str] | None
        ``data-*`` attributes.
    disabled : bool
        As for ``button``.

    A request is sent and dropped as ``button`` does.
    """
    label = accessible_name(label, what="An icon button")

    sent, written = split_data(action_attributes(action, data=data))
    return htmx.button(
        _icons.icon(icon),
        id=own_id(id, what="Button id"),
        type="submit" if action == "submit" else "button",
        aria_label=label,
        title=label,
        class_=class_,
        css=[
            *button_styles(variant, size, False),
            _ICON_BUTTON,
            *picked(_ICON_BUTTON_SIZES, size, "button size"),
        ],
        data=written,
        disabled=disabled,
        **sent,
    )


@adopts_id
def link_button(
    label: Child,
    *,
    href: Address,
    variant: Variant = "secondary",
    size: ButtonSize = "medium",
    block: bool = False,
    class_: str | None = None,
    id: str | Target | None = None,  # noqa: A002
    data: Mapping[str, str] | None = None,
    icon: IconName | None = None,
) -> Node:
    """A link which looks like a button, for leaving the page - an htmx request is a ``button``.

    The ``href`` is an address - a path, or a handler or ``Endpoint`` resolved through the
    ``routing()`` middleware.

    ``icon``, ``class_``, ``id`` and ``data`` are as for ``button``. A link has no ``disabled``.
    """
    return htmx.a(
        None if icon is None else _icons.icon(icon),
        plain_name(label, what="A button label"),
        href=address_for(href, "get"),
        id=own_id(id, what="Button id"),
        class_=class_,
        data=data,
        css=button_styles(variant, size, block),
    )
