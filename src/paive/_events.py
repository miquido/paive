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


def changed(key: str) -> str:
    """The event a response announces that the data of ``key`` changed with.

    Send it with ``htmx.respond(..., trigger=changed(key))``, listen to it with ``on_changed(key)``
    - one name, written once, so a typo cannot make a view stop refreshing silently.
    """
    return f"{key}:changed"


def on_changed(key: str) -> str:
    """The trigger part which refreshes an element when ``changed(key)`` is announced."""
    return f"{changed(key)} from:document"
