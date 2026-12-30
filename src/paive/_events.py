# the names of the events of the page and of its streams, in one place which imports nothing of
# paive: the components, the pages, the placement and the streams all need them, and none of them
# can import the others. ``pages.py``, ``_streams.py`` (through ``serving``) and ``components``
# export them

from typing import Final

__all__ = (
    "ON_READY",
    "READY",
    "RELEASE",
    "SHOW",
    "STREAM_END",
    "changed",
    "on_changed",
)

# the event a page announces on its body once it may load its data - the application releases it
# (see RELEASE). The content of the page itself waits for it (ON_READY); what is swapped in later
# (a panel) has missed the event and loads with "load"
READY: Final = "pv:ready"

# the trigger of whatever loads its data once the page may (``hx_trigger=ON_READY``), for the
# content of the page itself, as ``on_changed`` is of ``changed``
ON_READY: Final = f"{READY} from:body"

# the event the script of a guarded page dispatches on ``document`` once the page may load its data
# (e.g. once what it needs is ready) - the client script then announces READY. A page which is not
# guarded needs no release, it announces READY as soon as it is loaded
RELEASE: Final = "pv:release"

# the event a panel of ``tabs`` receives when it is shown (it bubbles); a lazy panel loads on it
SHOW: Final = "pv:show"

# the event which ends a finite event stream: ``hx_sse_close`` of the connected element names it
STREAM_END: Final = "pv:end"


# the event an answer fires to make the page save a file (``update(navigate=Download(...))``): it
# carries the address of the file in its detail (``DOWNLOAD_URL`` of ``_hooks.py``), and the script
# of the page saves what that address sends. A response writes it in ``HX-Trigger``, which htmx
# fires on the document when the element which sent the request is gone. Internal: written by
# ``update`` and read by the script, not a name for applications to listen to, so it is not exported
DOWNLOAD: Final = "pv:download"

# the event an answer fires to close dialogs (``update(Close(...))``): it carries their ids in its
# detail (``DIALOG_CLOSE_IDS`` of ``_hooks.py``). Internal, and written in ``HX-Trigger`` as
# ``DOWNLOAD`` is
DIALOG_CLOSE: Final = "pv:dialog-close"

# the event which ends an edit, sent by the script to the group of the two inputs of a
# ``ui.datetime_field`` and to a date or a time in ``ui.filters`` once it was changed and left.
# Internal: the trigger of the live validation of the group and one of those of the filters
EDIT_LEFT: Final = "pv:edit-left"


def verified_key(value: str) -> str:
    # a key becomes part of a trigger, which htmx splits at commas and spaces: any of them (or an
    # empty key) would make it read as another trigger or none
    if not value or any(character.isspace() or character == "," for character in value):
        raise ValueError(f"A key of changed is not empty and has no whitespace or comma: {value!r}")

    return value


def changed(key: str) -> str:
    """The event a response announces that the data of ``key`` changed with.

    Send it with ``htmx.respond(..., trigger=changed(key))``, listen to it with ``on_changed(key)``
    - one name, written once, so a typo cannot make a view stop refreshing silently.

    Parameters
    ----------
    key : str
        What changed, as the application names it (``"tasks"``).

    Returns
    -------
    str
        The name of the event, ``<key>:changed``.
    """
    return f"{key}:changed"


def on_changed(key: str) -> str:
    """The trigger part which refreshes an element when ``changed(key)`` is announced.

    Parameters
    ----------
    key : str
        What changed, the same ``key`` as given to ``changed``.

    Returns
    -------
    str
        The trigger, ``<key>:changed from:document``: the event is listened to on the document,
        as a response announces it there.
    """
    return f"{changed(key)} from:document"
