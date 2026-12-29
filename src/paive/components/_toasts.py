from collections.abc import Sequence
from math import isfinite
from typing import Final, Literal

from paive._context import state_of
from paive._download_sources import DownloadSources
from paive._hooks import (
    DOWNLOAD_FAILED,
    ENTER,
    TOAST,
    TOAST_DISMISS,
    TOAST_FADE,
    TOAST_HELD,
    TOAST_REGION,
    TOAST_STATUSES,
)
from paive.components import _icons
from paive.components._base import (
    TEXT_STYLES,
    TONE_COLORS,
    Target,
    Tone,
    accessible_name,
    element_id,
    optional_name,
    refuse_unused,
    styled,
    target_selector,
    tone_role,
)
from paive.components._buttons import icon_button_styles
from paive.markup import Child, MarkupError, Node, Styles, htmx
from paive.texts import Texts

# where toasts are collected - the page holds `toast_region()`, a response sends a `toast` to it
TOASTS: Final = Target(id="toasts")

# how long a status toast stays before it fades out, in seconds, by its style; and the bounds of
# what ``toast`` accepts as a duration
_TOAST_SECONDS: Final = 8.0
_TOAST_MIN_SECONDS: Final = 1.0
_TOAST_MAX_SECONDS: Final = 600.0

# the region keeps to the end of the line in the direction of the text, at the bottom
_TOAST_REGION: Final = htmx.style(
    position="fixed",
    inset_inline_end="1rem",
    inset_block_end="1rem",
    z_index=1000,
    display="grid",
    width="min(22.5rem, calc(100vw - 2rem))",
    pointer_events="none",
)
# a toast fades in as it appears (opacity only); under reduced motion ``--pv-duration`` is 0s
_TOAST_ENTRANCE: Final = f"{ENTER} var(--pv-duration) var(--pv-ease-enter)"
# the toasts of the two parts of the region stack by their margin - the status child holds none of
# its own, so the gap does not depend on whether it is empty. The icon, the text block, the action
# and the dismiss button sit on the middle line of the toast
_TOAST: Final = htmx.style(
    display="flex",
    align_items="center",
    gap="0.75rem",
    margin_block_start="0.5rem",
    padding_block="0.75rem",
    padding_inline="1rem 0.75rem",
    color="var(--pv-text)",
    background="var(--pv-surface)",
    border="1px solid var(--pv-border)",
    border_radius="var(--pv-radius-md)",
    box_shadow="var(--pv-shadow)",
    pointer_events="auto",
)
# a toast which stays only fades in
_TOAST_STAYING: Final = htmx.style(animation=_TOAST_ENTRANCE)
# a status fades out after a while - the keyframes are served with the theme. Alerts stay: what
# needs attention is not taken away from a reader who is slow. The entrance is the later one in the
# list, so its opacity wins over the fade's while it runs (the fade holds the toast whole until its
# end, which is later). A style cannot hold a duration of the call, so another one than the default
# is set by the client script on the fade alone - while it is hovered or holds the focus the fade
# waits, so it can be read and reached, and the entrance runs on. Under reduced motion the fade
# keeps its time but does not move: the toast is shown whole until it is gone
_TOAST_FADING: Final = htmx.style(
    animation=f"{TOAST_FADE} {_TOAST_SECONDS:g}s ease-in forwards, {_TOAST_ENTRANCE}",
    when={
        ":hover": {"animation-play-state": "paused, running"},
        ":focus-within": {"animation-play-state": "paused, running"},
        f"[data-{TOAST_HELD}]": {"animation-play-state": "paused, running"},
    },
    media={"(prefers-reduced-motion: reduce)": {"animation-timing-function": "step-end"}},
)
# the tone is the colour of the icon, the one mark of it: the toast keeps the same edge for all
_TOAST_ICON: Final = htmx.style(display="flex", flex="none", color="var(--pv-icon)")
_TOAST_BODY: Final = htmx.style(
    display="flex", flex_direction="column", flex="1", min_width=0, gap="0.125rem"
)
_TOAST_TITLE: Final = htmx.style(
    {**TEXT_STYLES["label-medium"], "font-weight": 500}, color="var(--pv-text)"
)
_TOAST_TEXT: Final = htmx.style(TEXT_STYLES["paragraph-small"], color="var(--pv-muted)")
_TOAST_ACTION: Final = htmx.style(
    {**TEXT_STYLES["label-medium"], "font-weight": 500},
    white_space="nowrap",
    when={" a": {"color": "var(--pv-accent-fg)"}},
)

# every style above, for the application to declare them
STYLES: Final = Styles.of(
    _TOAST_REGION,
    _TOAST,
    _TOAST_STAYING,
    _TOAST_FADING,
    _TOAST_ICON,
    _TOAST_BODY,
    _TOAST_TITLE,
    _TOAST_TEXT,
    _TOAST_ACTION,
)


def toast_region(*, id: str | Target = TOASTS) -> Node:  # noqa: A002
    """The place toasts appear in - a fixed stack in a corner, announced politely.

    A page holds one (``page`` writes it): every region is fixed in the same corner, so two on one
    page overlap - send every toast to the one region, ``TOASTS``. The container has no live role
    of its own, as an alert inside a polite live region is a nested one, which browsers announce
    inconsistently. It holds one polite live region for the status toasts, ``aria-live="polite"``,
    present from the start (a live region announces what is inserted into it, not one which appears
    with its content); alerts are put into the container itself, beside it, and carry their own
    ``role="alert"``. Status toasts come first, alerts after them, each in the order they arrived.

    With ``DownloadSources`` in the context the region also holds, inert, the error toast of
    ``Texts.download_failed_text``: the page script copies it into the region when a file of
    another origin, saved through a frame (see ``ui.download_button``), could not be.

    Parameters
    ----------
    id : str | Target
        The identifier of the region - what ``toast(target=...)`` is sent to, ``TOASTS`` when not
        given.
    """
    # the toast of a file of another origin which could not be saved, which the page script shows
    # as it cannot write a toast of its own - only where there are such origins
    failure: Node | None = (
        htmx.template(
            toast(state_of(Texts).download_failed_text, tone="error", target=id),
            data={DOWNLOAD_FAILED: ""},
        )
        if state_of(DownloadSources).origins
        else None
    )
    return htmx.div(
        htmx.div(aria_live="polite", data={TOAST_STATUSES: ""}),
        failure,
        id=element_id(id, what="Toast region id"),
        data={TOAST_REGION: ""},
        css=_TOAST_REGION,
    )


def toast(
    text: Child,
    *,
    title: str | None = None,
    action: Child = None,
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
        What the toast says. Without a ``title`` it is shown in the look of one.
    title : str | None
        A short heading above ``text``. It is part of the toast, which is announced as a whole, so
        a screen reader reads the title and then the text once.
    action : Child
        What the reader can do about the notice, shown before the dismiss button - a ``ui.link``
        (in the accent colour) or a small button the caller makes. It is the caller's content: no
        ``Texts`` word stands behind it. Nothing when not given. A toast which fades is gone
        after seconds, before a keyboard or screen-reader reader can reach the action, so an
        ``action`` given for it is a ``MarkupError``.
    tone : Tone
        ``info``, ``success``, ``warning`` or ``error`` - the icon and its color, and what decides
        how it is announced and whether it stays.
    target : str | Target
        The region to put the toast in - a ``toast_region``: a text is a CSS selector, a ``Target``
        the element with its id. ``TOASTS`` when not given. A status toast is sent to the polite
        live region inside it, so an element which is no ``toast_region`` receives no status toast
        (htmx drops it silently). A text with a ``:`` in it (``#a:not(.b)``,
        ``[data-x="a:b"]``) or a ``,`` in it (a selector list) is a ``MarkupError``: htmx 4 splits
        the out-of-band swap at the colon and a status toast is sent to a descendant of the target,
        which a list would apply to its last selector only - an element id always works.
    dismiss_label : str | None
        The name of the button (an icon) which removes a toast that stays. A toast which fades has
        no such button, so a ``dismiss_label`` given for it is a ``MarkupError``.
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
    title = optional_name(title, what="A toast title")
    fades: bool = role == "status" and duration != "persistent"
    refuse_unused("dismiss_label", dismiss_label, not fades, needs="a toast which stays")
    refuse_unused("action", action, not fades, needs="a toast which stays")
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

    content: Sequence[Child] = (
        htmx.span(
            _icons.icon(tone, size="small"),
            css=styled(_TOAST_ICON, TONE_COLORS, tone, "tone"),
        ),
        htmx.div(
            htmx.span(title, css=_TOAST_TITLE) if title is not None else None,
            htmx.span(text, css=_TOAST_TEXT if title is not None else _TOAST_TITLE),
            css=_TOAST_BODY,
        ),
        htmx.span(action, css=_TOAST_ACTION) if action is not None else None,
    )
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
            content,
            data={TOAST: str(round(seconds * 1000))},
            css=[_TOAST, _TOAST_FADING],
        )

    else:
        notice = htmx.div(
            content,
            htmx.button(
                _icons.icon("x", size="small"),
                type="button",
                aria_label=dismiss_label,
                title=dismiss_label,
                data={TOAST_DISMISS: ""},
                css=icon_button_styles("ghost", "small"),
            ),
            role="alert" if role == "alert" else None,
            data={TOAST: ""},
            css=[_TOAST, _TOAST_STAYING],
        )

    # a status goes into the polite child of the region, an alert into the region itself
    destination: str = selector if role == "alert" else f"{selector}>[data-{TOAST_STATUSES}]"
    return htmx.div(
        notice,
        # htmx 4 places the content of the element - the wrapper itself is dropped
        hx_swap_oob=f"beforeend:{destination}",
    )
