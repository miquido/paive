from collections.abc import Mapping, Sequence
from math import isfinite
from typing import Final, Literal

from paive._context import state_of
from paive.branding import TOAST_FADE
from paive.components._base import TONES, Target, Tone, element_id, styled, tone_role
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
    gap="0.5rem",
    width="min(24rem, calc(100vw - 2rem))",
    pointer_events="none",
)
_TOAST: Final = htmx.style(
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

    A page holds one (``page`` writes it), and it has to be in the page before a toast is put into
    it: a live region announces what is inserted into it, not one which appears with its content.

    Parameters
    ----------
    id : str | Target
        The identifier of the region - what ``toast(region=...)`` is sent to, ``TOASTS`` when not
        given.
    """
    return htmx.div(
        id=element_id(id, what="Toast region id"), aria_live="polite", css=_TOAST_REGION
    )


def toast(
    text: Child,
    *,
    tone: Tone = "info",
    region: Target = TOASTS,
    dismiss_label: str | None = None,
    duration: float | Literal["persistent"] | None = None,
) -> Node:
    """A notice which any htmx response can carry - it is moved into ``region`` out of band.

    Put it anywhere in a response, next to the fragment it belongs to. To answer with a toast only,
    make the request ``swap="none"``: htmx 4 then places nothing of the main content but still
    moves the out-of-band content (read from the vendored build, which collects it before the main
    swap is skipped), and the response is just ``toast(...)``.

    The region (``toast_region``, written by ``page``) is the live region, ``aria-live="polite"``,
    and it has to be in the page before a toast is inserted - a region which appears together with
    its content is not announced. A status toast (``info``, ``success``) carries no role of its
    own, as one would announce it twice; the region announces it politely. An alert (``warning``,
    ``error``) is a ``role="alert"``, which interrupts, and stays until its ``dismiss_label``
    button removes it.

    Parameters
    ----------
    text : Child
        What the toast says.
    tone : Tone
        ``info``, ``success``, ``warning`` or ``error`` - the border color, and what decides how
        it is announced and whether it stays.
    region : Target
        The region to put the toast in, ``TOASTS`` when not given.
    dismiss_label : str | None
        The text of the button which removes a toast that stays.
    duration : float | Literal["persistent"] | None
        How long a status toast stays before it fades out, in seconds, from 1 to 600 (else a
        ``MarkupError``) - hovering or focusing it holds the fade. ``None`` is the default of
        the tone: a status toast fades after 8 seconds, an alert stays. ``"persistent"`` keeps a
        toast of any tone until it is dismissed, with the same button as an alert: for a notice
        which must not vanish on a reader who needs more time (WCAG 2.2.1). A number for an
        alert is a ``MarkupError``, as an alert always stays. The fade is timed by the script of
        the page, from the milliseconds in the toast.
    """
    texts: Texts = state_of(Texts)
    dismiss_label = texts.toast_dismiss_label if dismiss_label is None else dismiss_label
    role = tone_role(tone)
    if role == "alert" and duration is not None and duration != "persistent":
        raise MarkupError(f"A {tone!r} toast stays until it is dismissed, it takes no duration")

    selector: str = region.selector
    styles: Sequence[Style] = styled(_TOAST, _TOAST_TONES, tone, "tone")
    if role == "status" and duration != "persistent":
        seconds: float = _TOAST_SECONDS if duration is None else duration
        if isinstance(seconds, bool) or not (
            isfinite(seconds) and _TOAST_MIN_SECONDS <= seconds <= _TOAST_MAX_SECONDS
        ):
            raise MarkupError(
                f"toast duration must be a number of seconds from {_TOAST_MIN_SECONDS:g} to "
                f"{_TOAST_MAX_SECONDS:g}, or 'persistent' to stay until dismissed: {duration!r}"
            )

        # the polite region announces a status - a role of its own would say it twice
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

    return htmx.div(
        notice,
        # htmx 4 places the content of the element - the wrapper itself is dropped
        hx_swap_oob=f"beforeend:{selector}",
    )
