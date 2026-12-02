from collections.abc import Mapping, Sequence
from math import isfinite
from typing import Final, Literal

from paive._context import state_of
from paive.branding import TOAST_FADE
from paive.components._base import (
    TONES,
    Target,
    Tone,
    accessible_name,
    element_id,
    refuse_unused,
    styled,
    target_selector,
    tone_role,
)
from paive.components._buttons import button_styles
from paive.markup import Child, MarkupError, Node, Style, Styles, htmx
from paive.texts import Texts

# where toasts are collected - the page holds `toast_region()`, a response sends a `toast` to it
TOASTS: Final = Target(id="toasts")

# the ``data-`` attribute (without its prefix) which marks the button dismissing a toast; the client
# script reads the same name, test_editing.py keeps them equal
TOAST_DISMISS: Final = "dismiss-toast"

# the ``data-`` attribute (without its prefix) which marks every toast - the element the client
# script finds from its dismiss button and removes once its fade ended; it reads the same name,
# test_editing.py keeps them equal. Its value is the duration of the fade in milliseconds for a
# toast which fades, empty for one which stays. The roles say how a toast is announced, not what it
# is: a status toast has none
TOAST: Final = "toast"

# the ``data-`` attributes (without their prefix) which mark the region (the container of every
# toast, found by the client script from a toast) and its polite child, which holds the status
# toasts; the script reads the first, test_editing.py keeps them equal
_REGION: Final = "toast-region"
_STATUSES: Final = "toast-statuses"

# how long a status toast stays before it fades out, in seconds, by its style; and the bounds of
# what ``toast`` accepts as a duration
_TOAST_SECONDS: Final = 8.0
_TOAST_MIN_SECONDS: Final = 1.0
_TOAST_MAX_SECONDS: Final = 600.0

_TOAST_REGION: Final = htmx.style(
    position="fixed",
    right="1rem",
    bottom="1rem",
    z_index=1000,
    display="grid",
    width="min(24rem, calc(100vw - 2rem))",
    pointer_events="none",
)
# the toasts of the two parts of the region stack by their margin - the status child holds none of
# its own, so the gap does not depend on whether it is empty
_TOAST: Final = htmx.style(
    margin_top="0.5rem",
    padding="0.6rem 0.9rem",
    font_size="0.9rem",
    color="var(--pv-text)",
    background="var(--pv-surface)",
    border="1px solid var(--pv-border)",
    border_radius="var(--pv-radius)",
    box_shadow="var(--pv-shadow)",
    pointer_events="auto",
)
# a status fades out after a while - the keyframes are served with the theme. Alerts stay: what
# needs attention is not taken away from a reader who is slow. A style cannot hold a duration of
# the call, so another one than the default is set by the client script from the toast's attribute
# - while it is hovered or holds the focus it waits, so it can be read and reached
_TOAST_FADING: Final = htmx.style(
    animation=f"{TOAST_FADE} {_TOAST_SECONDS:g}s ease-in forwards",
    when={
        ":hover": {"animation-play-state": "paused"},
        ":focus-within": {"animation-play-state": "paused"},
    },
)
_TOAST_ALERT: Final = htmx.style(
    display="flex", align_items="center", justify_content="space-between", gap="0.75rem"
)
_TOAST_TONES: Final[Mapping[Tone, Style | None]] = {
    tone: htmx.style(border_color=color) if color else None for tone, (_, color) in TONES.items()
}

# every style above, for the application to declare them
STYLES: Final = Styles.of(
    _TOAST_REGION,
    _TOAST,
    _TOAST_FADING,
    _TOAST_ALERT,
    (style for style in _TOAST_TONES.values() if style is not None),
)


def toast_region(*, id: str | Target = TOASTS) -> Node:  # noqa: A002
    """The place toasts appear in - a fixed stack in a corner, announced politely.

    A page holds one (``page`` writes it). The container has no live role of its own, as an alert
    inside a polite live region is a nested one, which browsers announce inconsistently. It holds
    one polite live region for the status toasts, ``aria-live="polite"``, present from the start
    (a live region announces what is inserted into it, not one which appears with its content);
    alerts are put into the container itself, beside it, and carry their own ``role="alert"``.
    Status toasts come first, alerts after them, each in the order they arrived.

    Parameters
    ----------
    id : str | Target
        The identifier of the region - what ``toast(target=...)`` is sent to, ``TOASTS`` when not
        given.
    """
    return htmx.div(
        htmx.div(aria_live="polite", data={_STATUSES: ""}),
        id=element_id(id, what="Toast region id"),
        data={_REGION: ""},
        css=_TOAST_REGION,
    )


def toast(
    text: Child,
    *,
    tone: Tone = "info",
    target: str | Target = TOASTS,
    dismiss_label: str | None = None,
    duration: float | Literal["persistent"] | None = None,
) -> Node:
    """A notice which any htmx response can carry - it is moved into ``target`` out of band.

    Put it anywhere in a response, next to the fragment it belongs to. To answer with a toast only,
    make the request ``swap="none"``: htmx 4 then places nothing of the main content but still
    moves the out-of-band content (read from the vendored build, which collects it before the main
    swap is skipped), and the response is just ``toast(...)``.

    The region (``toast_region``, written by ``page``) has to be in the page before a toast is
    inserted - a live region which appears together with its content is not announced. A status
    toast (``info``, ``success``) carries no role of its own, as one would announce it twice; it is
    put into the polite live region inside the region, which announces it. An alert (``warning``,
    ``error``) is a ``role="alert"``, which interrupts, put into the region itself, outside the
    polite one so no live region is nested in another, and stays until its ``dismiss_label``
    button removes it.

    Parameters
    ----------
    text : Child
        What the toast says.
    tone : Tone
        ``info``, ``success``, ``warning`` or ``error`` - the border color, and what decides how
        it is announced and whether it stays.
    target : str | Target
        The region to put the toast in - a ``toast_region``: a text is a CSS selector, a ``Target``
        the element with its id. ``TOASTS`` when not given. A status toast is sent to the polite
        live region inside it, so an element which is no ``toast_region`` receives no status toast
        (htmx drops it silently). A text with a ``:`` in it (``#a:not(.b)``,
        ``[data-x="a:b"]``) or a ``,`` in it (a selector list) is a ``MarkupError``: htmx 4 splits
        the out-of-band swap at the colon and a status toast is sent to a descendant of the target,
        which a list would apply to its last selector only - an element id always works.
    dismiss_label : str | None
        The text of the button which removes a toast that stays. A toast which fades has no such
        button, so a ``dismiss_label`` given for it is a ``MarkupError``.
    duration : float | Literal["persistent"] | None
        How long a status toast stays before it fades out, in seconds, from 1 to 600 (else a
        ``MarkupError``) - hovering or focusing it holds the fade. ``None`` is the default of
        the tone: a status toast fades after 8 seconds, an alert stays. ``"persistent"`` keeps a
        toast of any tone until it is dismissed, with the same button as an alert: for a notice
        which must not vanish on a reader who needs more time (WCAG 2.2.1). A number for an
        alert is a ``MarkupError``, as an alert always stays. The fade is timed by the script of
        the page, from the milliseconds in the toast.
    """
    role = tone_role(tone)
    fades: bool = role == "status" and duration != "persistent"
    refuse_unused("dismiss_label", dismiss_label, not fades, needs="a toast which stays")
    texts: Texts = state_of(Texts)
    dismiss_label = accessible_name(
        texts.toast_dismiss_label if dismiss_label is None else dismiss_label,
        what="The dismiss button of a toast",
    )
    if role == "alert" and duration is not None and duration != "persistent":
        raise MarkupError(f"A {tone!r} toast stays until it is dismissed, it takes no duration")

    selector: str = target_selector(target)
    if isinstance(target, str) and (":" in target or "," in target):
        # htmx 4 splits ``beforeend:<selector>`` at a colon, so a selector with one (a
        # pseudo-class, an attribute value) would be cut in the middle and the toast misrouted; a
        # list would take the suffix of a status toast's selector on its last item only
        raise MarkupError(
            f"The toast target {target!r} holds a ':' or ',', which cannot be read in an "
            "out-of-band swap to the status part of the region; give the element as a Target "
            "(its id)"
        )

    styles: Sequence[Style] = styled(_TOAST, _TOAST_TONES, tone, "tone")
    if fades:
        seconds: float = (
            _TOAST_SECONDS if duration is None or duration == "persistent" else duration
        )
        if isinstance(seconds, bool) or not (
            isfinite(seconds) and _TOAST_MIN_SECONDS <= seconds <= _TOAST_MAX_SECONDS
        ):
            raise MarkupError(
                f"toast duration must be a number of seconds from {_TOAST_MIN_SECONDS:g} to "
                f"{_TOAST_MAX_SECONDS:g}, or 'persistent' to stay until dismissed: {duration!r}"
            )

        # the polite part of the region announces a status - a role of its own would say it twice
        notice: Node = htmx.div(
            text,
            data={TOAST: str(round(seconds * 1000))},
            css=[*styles, _TOAST_FADING],
        )

    else:
        notice = htmx.div(
            htmx.span(text),
            htmx.button(
                dismiss_label,
                type="button",
                data={TOAST_DISMISS: ""},
                css=button_styles("ghost", "small", False),
            ),
            role="alert" if role == "alert" else None,
            data={TOAST: ""},
            css=[*styles, _TOAST_ALERT],
        )

    # a status goes into the polite child of the region, an alert into the region itself
    destination: str = selector if role == "alert" else f"{selector}>[data-{_STATUSES}]"
    return htmx.div(
        notice,
        # htmx 4 places the content of the element - the wrapper itself is dropped
        hx_swap_oob=f"beforeend:{destination}",
    )
