import inspect
import re
from collections.abc import (
    Callable,
    Hashable,
    Mapping,
    MutableMapping,
    MutableSequence,
    MutableSet,
    Sequence,
)
from hashlib import sha256
from math import isfinite
from typing import Annotated, Any, Concatenate, Final, Literal, cast, overload

from haiway import State, Verifier
from starlette.responses import Response

from paive._context import state_of
from paive._download_sources import CheckedDownload, checked_download
from paive._events import DIALOG_CLOSE, DOWNLOAD
from paive._events import changed as changed_event
from paive._hooks import DIALOG_CLOSE_IDS, DIALOG_OPENED, DOWNLOAD_FOREIGN, DOWNLOAD_URL
from paive._routing import Address, Endpoint, Handler, download_address, page_address
from paive.components._base import (
    KEY_TEXT,
    Target,
    is_empty,
    partial,
    places_itself,
    provenance_of,
    recording_provenance,
    selectable_id,
)
from paive.markup import (
    Element,
    Location,
    MarkupError,
    Node,
    PushUrl,
    Redirect,
    ReplaceUrl,
    htmx,
)
from paive.markup._elements import Dialog
from paive.markup._values import JsonValue

__all__ = (
    "Append",
    "Close",
    "Download",
    "KeyedView",
    "Motion",
    "Open",
    "Prepend",
    "Remove",
    "View",
    "update",
    "view",
)

_SLUG_UNSAFE: Final = re.compile(r"[^a-z0-9]+")
_DIGEST_LENGTH: Final = 6
_KEY_DIGEST_LENGTH: Final = 10
_POSITIONAL: Final = (
    inspect.Parameter.POSITIONAL_ONLY,
    inspect.Parameter.POSITIONAL_OR_KEYWORD,
    inspect.Parameter.VAR_POSITIONAL,
)


class Remove(State):
    """An element which an answer takes out of the page - see ``update``.

    Parameters
    ----------
    target : Target
        The element to remove, as ``View.target`` gives it for a view.
    """

    target: Target


def _verified_content(value: Sequence[Node]) -> Sequence[Node]:
    if is_empty(value):
        raise ValueError("What is added renders nothing: give it at least one node with content")

    return value


class Append(State):
    """Nodes which an answer adds at the end of an element of the page - see ``update``.

    What a list or a log grows by, without writing the whole of it again: the nodes go after the
    last child of the element (``beforeend``), in the order given.

    Parameters
    ----------
    target : Target
        The element to add to, as ``View.target`` gives it for a view.
    content : Sequence[Node]
        What is added - at least one node which renders something, else a ``ValidationError`` when
        it is made.
    """

    target: Target
    content: Annotated[Sequence[Node], Verifier(_verified_content)]


class Prepend(State):
    """Nodes which an answer adds at the start of an element of the page - see ``update``.

    As ``Append``, before the first child of the element (``afterbegin``), in the order given -
    the newest entry of a feed on top.

    Parameters
    ----------
    target : Target
        The element to add to, as ``View.target`` gives it for a view.
    content : Sequence[Node]
        What is added - at least one node which renders something, else a ``ValidationError`` when
        it is made.
    """

    target: Target
    content: Annotated[Sequence[Node], Verifier(_verified_content)]


def _verified_dialog(value: Node) -> Node:
    if not isinstance(value, Dialog) or "id" not in value.attributes:
        raise ValueError(
            "Open takes a dialog with an id, as ui.dialog, ui.sheet and ui.confirm_dialog write "
            f"it, not {_shown(value)}"
        )

    if "open" in value.attributes:
        # the browser refuses to show a dialog which is open already as a modal one
        raise ValueError("Open shows the dialog by itself: remove its open attribute")

    return value


class Open(State):
    """A dialog which an answer opens - see ``update``.

    The dialog is not in the page before: the answer brings it, the page shows it as a modal one
    with the focus inside, and takes it out again once it is closed, whichever way. A dialog of
    the same id which is in the page is replaced, also one the page wrote itself - which is then
    gone once it is closed, so give a dialog which is opened by answers an id of its own.

    Parameters
    ----------
    dialog : Node
        What ``ui.dialog``, ``ui.sheet`` or ``ui.confirm_dialog`` writes, also as the root of a
        ``view``. Anything but a ``dialog`` element with an id and without ``open`` is a
        ``ValidationError`` when this is made.
    """

    dialog: Annotated[Node, Verifier(_verified_dialog)]


class Close(State):
    """A dialog which an answer closes - see ``update``.

    One which an answer opened leaves the page after its fade, one which the page wrote itself
    stays in it, closed. Nothing happens when the dialog is not open or not in the page: the
    reader may have closed it while the request ran. Unlike a ``Remove`` of the dialog, it gives
    the focus back.

    Parameters
    ----------
    target : Target
        The dialog to close, by the ``id`` it was given.
    """

    target: Target


type _Changes = Node | Remove | Append | Prepend | Open | Close

# what a change does to the element of its id: a replace, a ``Remove``, an ``Open`` and a ``Close``
# change all of it, an ``Append`` and a ``Prepend`` each one end of it
type _Change = Literal["whole", "end", "start"]


def _verified_endpoint(value: Address) -> Address:
    # a text is checked by the rule of a download when made, as the address of a ``Redirect`` is;
    # a handler is resolved - and checked once more - when ``update`` is called
    if isinstance(value, str):
        checked_download(value)

    return value


class Download(State):
    """The file an answer makes the browser save, without leaving the page - see ``update``.

    Parameters
    ----------
    endpoint : Address
        The route which sends the file with ``download_response``: a path, or a handler or
        ``Endpoint`` resolved when ``update`` is called, which has to take ``GET``. Of this site,
        or an absolute address of an origin of the ``DownloadSources`` of the context: a text is
        checked when this is made, so within that context (an absolute address of another origin
        is a ``MarkupError``), a handler when ``update`` is called, and the page saves nothing
        from an origin which is not listed.
    """

    endpoint: Annotated[Address, Verifier(_verified_endpoint)]


# the most seconds a transition lasts: htmx waits out a fade by a browser timer, which holds at most
# 2_147_483_647 milliseconds (a signed 32-bit number) - a technical limit, not a policy of design
_LONGEST_TRANSITION: Final = 2_147_483_647 / 1000


def _verified_transition(value: float | None) -> float | None:
    # seconds which pass, so finite and not negative, and which a browser timer holds; none is no
    # fade. A bool is no number of seconds, though Python takes it for one
    if value is not None and (
        isinstance(value, bool) or not (isfinite(value) and 0 <= value <= _LONGEST_TRANSITION)
    ):
        raise MarkupError(
            f"A transition is a finite number of seconds from 0 to {_LONGEST_TRANSITION!r}, the "
            f"longest a browser timer waits - not {value!r}"
        )

    return value


class Motion(State):
    """How the answers of ``update`` move on the page - a ``State`` of the context.

    The default of every ``update`` which names no ``transition`` of its own. Read from the
    context as ``Branding`` and ``Texts`` are; outside a context, or when the context holds none,
    ``Motion()`` is the default, which moves nothing::

        async with ctx.scope("app", Motion(transition=0.33)):
            ...

    Only the answers of ``update`` follow it: what a component places by itself (``ui.lazy``,
    the items of "load more", a tab panel, the items of a chat stream) and a morph never fade.

    Parameters
    ----------
    transition : float | None
        The seconds a change of an answer fades for: what an answer places fades in, what a
        ``Remove`` takes out fades out first. ``None`` or ``0``, the default, places every change
        at once. Nothing moves for a reader who asks the system for reduced motion.

    Raises
    ------
    ValidationError
        When ``transition`` is negative, not a number, infinite, a ``bool`` or longer than
        2147483.647 seconds, the longest a browser timer waits.
    """

    transition: Annotated[float | None, Verifier(_verified_transition)] = None


def _fade(transition: float | None, /) -> str | None:
    # what ``hx-swap`` carries for the page script: whole milliseconds, none for no time at all
    seconds: float | None = _verified_transition(transition)
    milliseconds: int = 0 if seconds is None else round(seconds * 1000)
    return f"{milliseconds}ms" if milliseconds > 0 else None


def _shown(change: object, /) -> str:
    return type(change).__name__


def update(
    *changes: Node | Remove | Append | Prepend | Open | Close,
    status_code: int = 200,
    navigate: (
        Handler
        | Endpoint
        | Redirect
        | Location
        | PushUrl
        | ReplaceUrl
        | Download
        | Literal["refresh", "keep"]
        | None
    ) = None,
    changed: str | None = None,
    transition: float | Literal["default"] | None = "default",
) -> Response:
    """Answer a request by changing the parts of the page, wherever they are.

    The handler decides where its answer goes, and application code writes no element id and no
    swap: each element with an ``id`` (every view made by ``view`` has one) replaces the element
    of that id in the page, whichever element sent the request. The sender is left as it is
    unless it is one of the elements replaced. A toast (``ui.toast``), which places itself, is
    passed on as it is.

    A dialog is opened by ``Open`` and closed by ``Close``, whatever else the answer changes: a
    form in a dialog is answered with the view of what it saved, the ``Close`` of the dialog and a
    toast. A refused one is answered with the view of the form again, and the dialog stays open.
    A closed dialog gives the focus back to the control which had it, or to the element which sent
    the request that opened it, found by its ``id`` when it was replaced, else to the ``main``.

    The changes are placed in the order given, and dialogs are closed after them. An id is replaced,
    removed, opened or closed only once, and then has no other change in the answer: what is added
    to an element which is also replaced would land in the old one or the new one by the order
    alone - give the new element with what it holds instead. An ``Append`` and a ``Prepend`` may
    add to the same element, one each.

    Parameters
    ----------
    *changes : Node | Remove | Append | Prepend | Open | Close
        What changes: an element with an ``id`` replaces the element of that id, a ``Remove`` takes
        one out, an ``Append`` or a ``Prepend`` adds nodes at the end or at the start of one, an
        ``Open`` shows a dialog and a ``Close`` closes one, an element which places itself
        (``hx-swap-oob``, as a toast does) is passed on. At least one is needed unless
        ``navigate`` is given.
    status_code : int
        Status of the response. The answer is placed whatever the status is, so a refused form is
        answered with ``status_code=422`` and the form again.
    navigate : Handler | Endpoint | Redirect | Location | PushUrl | ReplaceUrl | Download | ...
        Where the browser goes, as in ``htmx.respond`` (``Redirect``, ``Location``, ``PushUrl``,
        ``ReplaceUrl``, ``"refresh"``, ``"keep"``, ``None``). A handler or an ``Endpoint`` is the
        page of its route, which has to take ``GET``, a ``screen`` when it is declared: resolved
        when ``update`` is called (see ``address``), the browser goes there as with
        ``Redirect(url=address(...))``. As a ``Download``, the file the browser saves while the page
        stays: the answer fires the ``pv:download`` event, which the script of the page answers by
        saving the file of the address. An answer may be a navigation alone.
    changed : str | None
        A key of ``changed``: the answer announces that the data of this key changed, so the
        elements listening with ``on_changed`` refresh.
    transition : float | Literal["default"] | None
        The seconds each change fades for: what an answer places (an element which replaces
        another, the nodes of an ``Append`` or a ``Prepend``) fades in as it is placed, and an
        element a ``Remove`` takes out fades out and leaves after it - the answer is done (the
        busy mark goes, ``changed`` is announced) once it left. ``None`` or ``0`` places every
        change at once; ``"default"`` (the default) is the ``transition`` of the ``Motion`` of
        the context, which is none unless the application sets it. Written in whole
        milliseconds, so less than half of one is none. Nothing moves, and nothing waits, for a
        reader who asks the system for reduced motion, and a toast never fades. Nor does this fade
        a dialog of an ``Open`` or a ``Close``, which has a fade of its own (``--pv-duration``).

    Returns
    -------
    Response
        The response, never cached, with ``X-Content-Type-Options: nosniff``. It tells htmx not to
        place the answer in the element which sent the request (``HX-Reswap: none``): every
        change has its place of its own.

    Raises
    ------
    MarkupError
        When nothing changes and there is no navigation, an id is changed twice the same way, or
        replaced, removed, opened or closed and changed otherwise too, or is not one a selector can
        hold, or a change is not an element with an ``id`` - an element without one, a text or a
        fragment. Give the element an id, or make it with ``view``. When an ``Append``, a
        ``Prepend`` or an ``Open`` holds an element placed out of band (a toast), as a replaced
        element may not either. Also when the address of a ``Download`` is not of this site or is of
        a route which takes no ``GET``, and when a handler or an ``Endpoint`` to navigate to cannot
        be resolved, as ``address`` says, its route takes no ``GET``, or it is a declared
        ``fragment`` or ``action``. When ``transition`` is
        negative, not a number, infinite, a ``bool`` or longer than 2147483.647 seconds, the longest
        a browser timer waits.
    """
    if not changes and navigate is None:
        raise MarkupError("update needs at least one change, or a navigation")

    parts: Sequence[Node] = _partials(
        changes, _fade(state_of(Motion).transition if transition == "default" else transition)
    )
    # one HX-Trigger header holds every event, fired in this order: a dialog gives the focus back
    # before what listens to ``changed`` asks for its new content, so the focus is looked after when
    # that content replaces what holds it
    events: MutableMapping[str, JsonValue] = {}
    if closed := [change.target.id for change in changes if isinstance(change, Close)]:
        events[DIALOG_CLOSE] = {DIALOG_CLOSE_IDS: closed}

    if changed is not None:
        events[changed_event(changed)] = {}

    if isinstance(navigate, Endpoint) or callable(navigate):
        # the page of a handler, written as the application would write it by hand
        navigate = Redirect(url=page_address(navigate))

    elif isinstance(navigate, Download):
        # the page's script saves the file - the event reaches the document whichever element sent
        # the request or was replaced
        checked: CheckedDownload = download_address(navigate.endpoint)
        events[DOWNLOAD] = {DOWNLOAD_URL: checked.address, DOWNLOAD_FOREIGN: checked.foreign}
        navigate = None

    return htmx.respond(
        htmx.fragment(*parts),
        status_code=status_code,
        navigate=navigate,
        # each change is a partial of its own: the main swap gets nothing, also when the sender
        # has a target of its own
        reswap="none",
        # ``changed`` alone is written as its name
        trigger=changed_event(changed)
        if changed is not None and len(events) == 1
        else events or None,
    )


def _partials(changes: Sequence[_Changes], fade: str | None, /) -> Sequence[Node]:
    # each change placed where it goes, an id changed once in each way
    seen: MutableMapping[str, MutableSet[_Change]] = {}
    parts: MutableSequence[Node] = []
    for change in changes:
        if places_itself(change):
            # a toast places itself - out of band, so it has to stay at the top level
            parts.append(change)
            continue

        identifier, kind, part = _placed(change, fade)
        held: MutableSet[_Change] = seen.setdefault(identifier, set())
        if kind in held:
            raise MarkupError(
                f"update changes {identifier!r} twice"
                + ("" if kind == "whole" else f": give all the nodes to one {_shown(change)}")
            )

        if held and "whole" in {*held, kind}:
            raise MarkupError(
                f"update replaces, removes, opens or closes {identifier!r} and adds to it in one "
                "answer: where the nodes land would depend on the order - give the new element "
                "with what it holds instead"
            )

        held.add(kind)
        if part is not None:
            parts.append(part)

    return parts


def _placed(change: _Changes, fade: str | None, /) -> tuple[str, _Change, Node | None]:
    # the id a change names, what it does to that element, and the partial which does it - none for
    # a ``Close``, which travels as an event
    if isinstance(change, Close):
        return change.target.id, "whole", None

    if isinstance(change, Open):
        # a dialog is what ``Open`` verified; it fades by its own style
        dialog = cast("Dialog", change.dialog)
        identifier = selectable_id(str(dialog.attributes["id"]), what="The id of an opened dialog")
        marked = dialog.updating(attributes={**dialog.attributes, f"data-{DIALOG_OPENED}": ""})
        where = f"the dialog {identifier!r}"
        return identifier, "whole", partial("body", [marked], "beforeend", where, fade=None)

    if isinstance(change, Remove):
        identifier = change.target.id
        where = f"the Remove of {identifier!r}"
        return identifier, "whole", partial(f"#{identifier}", (), "delete", where, fade=fade)

    if isinstance(change, Append | Prepend):
        identifier = change.target.id
        where = f"the content of the {_shown(change)} to {identifier!r}"
        if isinstance(change, Append):
            appended = partial(f"#{identifier}", change.content, "beforeend", where, fade=fade)
            return identifier, "end", appended

        prepended = partial(f"#{identifier}", change.content, "afterbegin", where, fade=fade)
        return identifier, "start", prepended

    if not isinstance(change, Element):
        raise MarkupError(
            "update takes elements with an id, Remove, Append, Prepend, Open and Close, not "
            f"{_shown(change)}: give the element an id, or make it with a view"
        )

    attributes = change.parts()[1]
    if "id" not in attributes:
        raise MarkupError(
            "update replaces the element of an id, but this element has none: make it "
            "with a view, or give it an id"
        )

    identifier = selectable_id(str(attributes["id"]), what="The id of an updated element")
    where = f"the element with the id {identifier!r}"
    return identifier, "whole", partial(f"#{identifier}", [change], "outerHTML", where, fade=fade)


def _slug(name: str, /) -> str:
    slug: str = _SLUG_UNSAFE.sub("-", name.lower()).strip("-") or "view"
    return f"view-{slug}" if slug[0].isdigit() else slug


def _key_text(part: int | str, /) -> str:
    if isinstance(part, int):
        return str(part)

    # a text which is no id is written as the hash of its bytes: the same in every process
    if KEY_TEXT.fullmatch(part):
        return part

    return sha256(part.encode("utf-8")).hexdigest()[:_KEY_DIGEST_LENGTH]


def _key_part(key: object, /) -> str:
    kind: str = type(key).__name__
    if isinstance(key, int | str) and not isinstance(key, bool):
        return _key_text(key)

    if isinstance(key, tuple) and key:
        parts: Sequence[object] = cast("Sequence[object]", key)
        if all(isinstance(part, int | str) and not isinstance(part, bool) for part in parts):
            return "-".join(_key_text(cast("int | str", part)) for part in parts)

    raise MarkupError(
        f"The key of a view is a number, a text or a tuple of them, not {kind}: "
        "anything else has no text which is the same in every request"
    )


class _Made:
    """What only ``view`` and ``View.keyed`` hold: proof that a view is made by them."""


_MADE: Final = _Made()


def _digest_base(function: Callable[..., Node], name: str | None, /) -> str:
    if name is None:
        digest: str = sha256(f"{function.__module__}:{function.__qualname__}".encode()).hexdigest()[
            :_DIGEST_LENGTH
        ]
        base: str = f"{_slug(function.__name__)}-{digest}"

    else:
        base = name

    return selectable_id(base, what="The id of a view")


def _written(
    function: Callable[..., Node],
    target: Callable[[], Target],
    args: Sequence[object],
    kwargs: Mapping[str, object],
    /,
) -> Element:
    # ``target`` is asked for before the function runs: a key which cannot be written fails first
    wanted: Target = target()
    with recording_provenance() as records:
        node: Node = function(*args, **kwargs)

    if not isinstance(node, Element):
        raise MarkupError(
            f"A view writes one element, not {_shown(node)}: wrap what it writes in one"
        )

    made = provenance_of(records, node)
    # a component which needs an id and was called without one is given it only as the root
    for record in records.values():
        if record.needs_id is not None and (
            record.element is not node or made is None or made.again is None
        ):
            raise MarkupError(record.needs_id)

    attributes = node.parts()[1]
    if attributes.get("id") == wanted.id:
        # given by the function, to a component which has to have one
        return node

    if made is not None and made.control is not None:
        raise MarkupError(
            f"ui.{made.control} cannot be the root of a view: its id names its control, not "
            "the element - put it inside a container such as ui.vstack(...)"
        )

    # the component which made the root is made again with the id, so what it derives from its
    # id is written for it; any other element has the id set. Only a component which was called
    # without an id has this, so an id it wrote by default is not the function's own
    if made is not None and made.again is not None:
        again: Node = made.again(wanted)
        if not isinstance(again, Element) or again.parts()[1].get("id") != wanted.id:
            raise MarkupError(
                "The component at the root of a view does not put the id of the view on its "
                "root element: wrap it in a container such as ui.vstack(...)"
            )

        return again

    if "id" in attributes:
        raise MarkupError(
            f"The element of a view takes its id from the view: remove id={attributes['id']!r}"
        )

    return node.updating(attributes={**attributes, "id": wanted.id})


class View[**P]:
    """A function which writes the same element wherever it is used, with an id of its own.

    Made by ``view`` only. Called as the function is, it returns the element the function wrote
    with its ``id`` set, so one view in a page is one place an answer of ``update`` can replace.
    A view which is repeated (a row for each item) is made one for each by ``keyed``.
    """

    def __init__(self, function: Callable[P, Node], name: str | None, *, made: _Made) -> None:
        if made is not _MADE:
            raise MarkupError("A view is made by view(), not by its class")

        self._function: Final = function
        # checked once, here: the id of a view is the base of the id of its keyed ones as well
        self._base: Final = _digest_base(function, name)

    def target(self) -> Target:
        """The ``Target`` of the element of this view, for ``Remove``, ``Action`` and the like.

        Returns
        -------
        Target
            The element the view writes, with the same id the call gives it.
        """
        return Target(id=self._base)

    def keyed[A, K: Hashable, **Q](
        self: View[Concatenate[A, Q]],
        key: Callable[[A], K],
    ) -> KeyedView[K, Concatenate[A, Q]]:
        """The view for the elements of a list: the id of each is the id of the view and its key.

        ::

            @view
            def _task_row(task: Task, selected: bool = False) -> Node: ...

            task_row = _task_row.keyed(lambda task: task.id)

        Only a view whose function takes a first positional parameter has one to key by - the type
        checker refuses any other.

        Parameters
        ----------
        key : Callable[[A], K]
            Gives the key from the first argument of a call. A number, a text or a tuple of them:
            a number or a text of letters, digits, ``-`` and ``_`` (32 at most) is written as it
            is, any other text as a hash of its bytes, a tuple joined with ``-``; anything else is
            a ``MarkupError`` when the id is made.

        Returns
        -------
        KeyedView[K, Concatenate[A, Q]]
            The view, called as the function is, with ``target(key)`` for the element of a key.

        Raises
        ------
        MarkupError
            When the function takes no first positional parameter.
        """
        return KeyedView(self._function, self._base, key, made=_MADE)

    def __call__(self, *args: P.args, **kwargs: P.kwargs) -> Element:
        return _written(self._function, self.target, args, kwargs)


class KeyedView[K, **P]:
    """A view for the elements of a list, each with the id of the view and its own key.

    Made by ``View.keyed`` only. Called as the function is; the key comes from the first argument.
    The same key twice in a page is refused when rendering, as any repeated id.
    """

    def __init__(
        self,
        function: Callable[P, Node],
        base: str,
        key: Callable[[Any], K],
        *,
        made: _Made,
    ) -> None:
        if made is not _MADE:
            raise MarkupError("A keyed view is made by View.keyed(), not by its class")

        parameters = list(inspect.signature(function).parameters.values())
        if not parameters or parameters[0].kind not in _POSITIONAL:
            raise MarkupError(
                f"{function.__qualname__} takes no first positional parameter: there is nothing "
                "to key it by"
            )

        self._function: Final = function
        self._base: Final = base
        self._key: Final = key
        self._first: Final = parameters[0]

    def target(self, key: K) -> Target:
        """The ``Target`` of the element of ``key``, for ``Remove``, ``Action`` and the like.

        Parameters
        ----------
        key : K
            What the key function gives for the element.

        Returns
        -------
        Target
            The element the view writes for it, with the same id a call gives it.

        Raises
        ------
        MarkupError
            When the key cannot be written into an id the same way in every request.
        """
        return Target(id=selectable_id(f"{self._base}-{_key_part(key)}", what="The id of a view"))

    def __call__(self, *args: P.args, **kwargs: P.kwargs) -> Element:
        if args:
            first: object = args[0]

        elif self._first.name in kwargs:
            first = kwargs[self._first.name]

        else:
            raise MarkupError(
                f"A keyed view is called with its first argument ({self._first.name}): it gives "
                "the key"
            )

        return _written(self._function, lambda: self.target(self._key(first)), args, kwargs)


@overload
def view[**P](function: Callable[P, Node], /) -> View[P]: ...


@overload
def view[**P](*, name: str | None = None) -> Callable[[Callable[P, Node]], View[P]]: ...


def view[**P](
    function: Callable[P, Node] | None = None,
    /,
    *,
    name: str | None = None,
) -> View[P] | Callable[[Callable[P, Node]], View[P]]:
    """Make a function which writes one element a view: the element gets an id of its own.

    ::

        @view
        def greeting(*content: Child) -> Node:
            return ui.section(*content, title="Greeting")

    The id is made of the name of the function and a short hash of where it is defined, as in
    ``greeting-2fd13b``, so it is stable between requests and deploys of the same code. Pin it
    with ``name`` where an id has to outlive a rename or a move of the function. A view which is
    repeated - a row for each item - is made one for each by ``View.keyed``.

    The element is the one the function returns. A component with an optional ``id`` at its root
    is made again with the id of the view, so what it derives from it is written for it; a
    component which must have an ``id`` is given ``id=view.target()`` in the function; any other
    root has the id set. A root with another id is a ``MarkupError``, as is one of the components
    whose ``id`` names its control (a field, a choice, an editor), which goes inside a container.

    Written bare (``@view``) or called (``@view(name="tasks")``) when it takes a ``name``.

    Parameters
    ----------
    function : Callable[P, Node] | None
        The function, when the decorator is written bare (``@view``).
    name : str | None
        The id, instead of the derived one - the same rule as every id of the library. A keyed
        view of it has it as the base of its ids.

    Returns
    -------
    View[P] | Callable[[Callable[P, Node]], View[P]]
        The view, for ``@view``; the decorator, for ``@view(...)``.

    Raises
    ------
    MarkupError
        On a ``name`` which is not a valid id. A function decorated returns an element without an
        id of its own, else calling it is a ``MarkupError`` - the view owns the id.
    """
    if function is not None:
        return View(function, name, made=_MADE)

    return lambda decorated: View(decorated, name, made=_MADE)
