from collections.abc import (
    Awaitable,
    Callable,
    Mapping,
    MutableMapping,
    Sequence,
)
from dataclasses import dataclass
from inspect import iscoroutinefunction
from types import MappingProxyType, ModuleType
from typing import ClassVar, Concatenate, Final, Literal, final, get_args, overload, override

from haiway import State
from starlette.exceptions import HTTPException
from starlette.responses import Response
from starlette.routing import Route

from paive._params import Parameters
from paive._routing import DeclaredHandler, DeclaredRoute, ParentScreen, ScreenHandler
from paive._submitted import FormRules, Submitted

__all__ = (
    "ActionHandler",
    "FragmentHandler",
    "ScreenHandler",
    "Submitted",
    "action",
    "declared",
    "fragment",
    "screen",
)

# the methods which change something, the ones ``same_origin`` guards
type _ActionMethod = Literal["post", "put", "patch", "delete"]
_ACTION_METHODS: Final[Sequence[str]] = get_args(_ActionMethod.__value__)


# ``P`` given twice, as ``typing`` refuses a base which leaves it to the default
@final
@dataclass(frozen=True, slots=True, eq=False, repr=False)
class FragmentHandler[**P](DeclaredHandler[P, P]):
    """What a page asks for with ``GET`` and is no page itself, made by ``fragment`` only.

    An address wherever paive takes one: itself when every parameter has a default, else
    ``handler.at(...)``. Called, it calls its function.
    """

    _kind: ClassVar[str] = "fragment"


@final
@dataclass(frozen=True, slots=True, eq=False, repr=False)
class ActionHandler[**P, **C = P](DeclaredHandler[P, C]):
    """A change of something, made by ``action`` only.

    An address wherever paive takes one: itself when every parameter has a default, else
    ``handler.at(...)``. Called, it calls its function. ``P`` is what ``at`` takes and ``C`` what
    the call does: the same, but for the ``Submitted`` form, which the call takes first.
    """

    _kind: ClassVar[str] = "action"

    _method: _ActionMethod

    def __post_init__(self) -> None:
        if self._method not in _ACTION_METHODS:
            # a change made by a ``GET`` would pass ``same_origin``
            raise ValueError(
                f"The method of an action is one of {_ACTION_METHODS}, not {self._method!r}"
            )

        if self._method == "delete" and self.parameters.form is not None:
            raise TypeError(
                f"{self.parameters.name} takes a Submitted with the method 'delete', for which "
                "htmx sends the fields in the query and no body: read them as parameters of the "
                "address, or as one which is a State"
            )

    @property
    @override
    def method(self) -> str:
        return self._method


def _parameters_of(
    function: Callable[..., Awaitable[Response]], path: str, /, *, rules: FormRules | None = None
) -> Parameters:
    if isinstance(function, DeclaredHandler):
        raise TypeError(
            f"{function!r} is already declared, and a handler is declared once: write a function "
            "for each address, which may call what they share"
        )

    return Parameters.of(function, path, rules=rules)


def _verified_refused(
    refused: Callable[[HTTPException], Awaitable[Response | None]] | None, /
) -> Callable[[HTTPException], Awaitable[Response | None]] | None:
    # it answers a rare request, so a mistake is told here and not by a failure of that one
    if refused is not None and not iscoroutinefunction(refused):
        raise TypeError(
            f"refused= is an async function which takes the HTTPException, not {refused!r}"
        )

    return refused


def screen[**P](
    path: str,
    /,
    *,
    parent: ScreenHandler[...] | None = None,
    refused: Callable[[HTTPException], Awaitable[Response | None]] | None = None,
) -> Callable[[Callable[P, Awaitable[Response]]], ScreenHandler[P]]:
    """Declare a page: an async function which answers ``GET`` requests of ``path``.

    ::

        @screen("/tasks/{task_id}")
        async def task_page(task_id: int, *, tab: Literal["details", "history"] = "details"):
            return page("Task", ...)

        ui.link("History", href=task_page.at(task_id=7, tab="history"))

    The parameters of the function are the address. One which ``path`` names is read from the path,
    any other from the query; one which is a ``State`` is the query read as a form, its fields
    under their own names. They are read by the rules of ``bind_form``: the same types, ``Length``
    and ``Bounds``, a blank text is absent, a ``bool`` is ``True`` when it is there and ``False``
    otherwise, whatever its default. A parameter left out has its default. An address with a value
    which does not fit is answered ``404``; what the query holds besides is ignored. The
    ``__init__`` of a ``State`` refuses its values with a ``FieldError``, a ``404`` too; a plain
    ``ValueError`` it raises is a failure of the application, a ``500``. The function is given no
    request: ``current_request()`` is the one being served.

    A declaration serves nothing by itself: give the handler, or its module, to ``declared``.

    Parameters
    ----------
    path : str
        The path, with ``{name}`` for each parameter in it. Its type is the annotation of the
        parameter: a single value, no ``bool`` and not optional, without a default.
        ``{name:path}`` is a ``str`` which may hold ``/``: what the client sent, ``..`` and a
        leading ``/`` included, so not a path of a file to open as it is.
    parent : ScreenHandler | None
        The screen this one is below: ``ui.back_link()`` leads to it, and ``ui.nav_list`` and
        ``ui.nav_tabs`` mark the item which leads to it when none leads to this one. A parameter
        its address cannot do without has the value of the parameter of this screen of the same
        name - declared the same, limits included, and in the path here where it is in the path
        there -, any other its default. A request with a value no address of the parent holds
        (``..`` in the path) is a ``404`` of ``ui.back_link()``.
    refused : Callable[[HTTPException], Awaitable[Response | None]] | None
        An async function which answers a request refused before the function is called, with the
        exception of the refusal, whose ``status_code`` is the ``404`` of a value which does not
        fit. The response it returns is the answer, its status included; ``None``, and no
        ``refused``, leave it to the exception handlers of the application (``error_handlers``).
        It runs in the context of the request, whose ``current_request()`` has the address as it
        was sent. What the function itself raises never comes here, nor does an address which no
        route matches, as a text where the path has a number.

    Returns
    -------
    Callable[[Callable[P, Awaitable[Response]]], ScreenHandler[P]]
        The decorator.

    Raises
    ------
    ValueError
        When ``path`` is not written as above.
    TypeError
        When the function is not async, or has a parameter which an address cannot hold: of a type
        ``bind_form`` does not read, without an annotation, ``Sensitive``, positional-only,
        ``*args`` or ``**kwargs``, optional without a default, one sent under the name of another,
        one named as a member of haiway's ``State`` (``validate``, ``updating``, ...), or one in the
        path of a type which does not fit there. When ``parent`` is no ``ScreenHandler``, or the
        parameters of the function do not give the address of it; when ``refused`` is no async
        function.
    """
    if parent is not None and not isinstance(parent, ScreenHandler):  # pyright: ignore[reportUnnecessaryIsInstance]
        raise TypeError(f"The parent of a screen is another screen, not {parent!r}")

    answered = _verified_refused(refused)

    def declare(function: Callable[P, Awaitable[Response]]) -> ScreenHandler[P]:
        parameters: Parameters = _parameters_of(function, path)
        return ScreenHandler(
            parameters,
            answered,
            None
            if parent is None
            else ParentScreen(parent, parent.parameters.given_by(parameters)),
        )

    return declare


def fragment[**P](
    path: str,
    /,
    *,
    refused: Callable[[HTTPException], Awaitable[Response | None]] | None = None,
) -> Callable[[Callable[P, Awaitable[Response]]], FragmentHandler[P]]:
    """Declare what a page asks for with ``GET`` and is no page itself.

    A part of a page (``ui.lazy``, a refreshed region), a live stream or a file to download. The
    rest is as ``screen`` says.

    Parameters
    ----------
    path : str
        The path, as ``screen`` takes it.
    refused : Callable[[HTTPException], Awaitable[Response | None]] | None
        The answer to an address with a value which does not fit, as ``screen`` takes it.

    Returns
    -------
    Callable[[Callable[P, Awaitable[Response]]], FragmentHandler[P]]
        The decorator.

    Raises
    ------
    ValueError
        As ``screen`` does.
    TypeError
        As ``screen`` does.
    """
    answered = _verified_refused(refused)

    def declare(function: Callable[P, Awaitable[Response]]) -> FragmentHandler[P]:
        return FragmentHandler(_parameters_of(function, path), answered)

    return declare


@overload
def action[**P](
    path: str,
    /,
    *,
    method: Literal["post", "put", "patch", "delete"] = "post",
    refused: Callable[[HTTPException], Awaitable[Response | None]] | None = None,
) -> Callable[[Callable[P, Awaitable[Response]]], ActionHandler[P]]: ...


@overload
def action[F: State, **P](
    path: str,
    /,
    *,
    method: Literal["post", "put", "patch"] = "post",
    limit: int,
    strip: bool = False,
    messages: Mapping[str, str] | Callable[[], Mapping[str, str]] | None = None,
    refused: Callable[[HTTPException], Awaitable[Response | None]] | None = None,
) -> Callable[
    [Callable[Concatenate[Submitted[F], P], Awaitable[Response]]],
    ActionHandler[P, Concatenate[Submitted[F], P]],
]: ...


def action(
    path: str,
    /,
    *,
    method: Literal["post", "put", "patch", "delete"] = "post",
    limit: int | None = None,
    strip: bool = False,
    messages: Mapping[str, str] | Callable[[], Mapping[str, str]] | None = None,
    refused: Callable[[HTTPException], Awaitable[Response | None]] | None = None,
) -> Callable[[Callable[..., Awaitable[Response]]], ActionHandler[...]]:
    """Declare a change: an async function which answers ``method`` requests of ``path``.

    ::

        @action("/tasks/{task_id}", method="delete")
        async def delete_task(task_id: int) -> Response: ...

        ui.button("Delete", Action(endpoint=delete_task.at(task_id=7)))

    Its parameters are the address, as ``screen`` says. One which is sent a form takes it as a
    ``Submitted`` before them, and says how many bytes it reads::

        @action("/tasks/{task_id}", method="put", limit=65_536)
        async def save_task(submitted: Submitted[TaskForm], task_id: int) -> Response: ...

    The form is urlencoded or ``multipart/form-data``, as its content type says, and read by
    ``bind_form`` once the address is; ``submitted.result`` is the ``TaskForm`` or the
    ``FormErrors``, which the function answers itself. A body above the limit is answered ``413``,
    one which is no such form ``400``, both before the function is called: ``refused`` answers them
    in place of the error page or toast. ``save_task.at`` does not take the form, and a call of
    ``save_task`` does.

    The body is read then: reading it again through ``current_request()`` fails with the
    ``RuntimeError`` of Starlette. An action without a ``Submitted`` reads no body, so the function
    may read it, through ``current_request()``.

    Parameters
    ----------
    path : str
        The path, as ``screen`` takes it.
    method : Literal["post", "put", "patch", "delete"]
        The method of the request. ``"delete"`` is refused with a ``Submitted``, as htmx sends the
        fields of one in the query and no body: read them as parameters of the address, or as one
        which is a ``State``.
    limit : int
        The most bytes of the body of a form, its files included; at least 1. Given with a
        ``Submitted``, which needs it, and only then.
    strip : bool
        Whether the texts of the form lose their surrounding whitespace, as ``bind_form`` says.
        Only for a ``Submitted``, whose ``values`` stay as they were sent.
    messages : Mapping[str, str] | Callable[[], Mapping[str, str]] | None
        The messages of the fields of the form, as ``bind_form`` takes them, or a function which
        gives them, called for each form in the context of its request: for messages in the
        language of the request. One of no field is refused at the declaration, and one a function
        gives when it is called. Only for a ``Submitted``.
    refused : Callable[[HTTPException], Awaitable[Response | None]] | None
        The answer to a request refused before the function is called, as ``screen`` takes it: the
        ``404`` of the address, and the ``413`` and the ``400`` of the form, of which nothing is
        known then - its body may be unread, so do not read it. Answer with the ``status_code`` of
        the exception, and place what says why, not the whole form: what was typed is in the page
        still.

    Returns
    -------
    Callable[[Callable[P, Awaitable[Response]]], ActionHandler[P]]
        The decorator.

    Raises
    ------
    ValueError
        As ``screen`` does, when ``method`` is another one, or ``limit`` is no positive ``int``.
    TypeError
        As ``screen`` does; for a ``Submitted`` without a ``limit``, one which is not the first
        parameter or has a default, a second one, one with the method ``"delete"``, one which does
        not say its ``State``, or whose ``State`` ``bind_form`` cannot read; for ``limit``,
        ``strip`` or ``messages`` without a ``Submitted``, and ``messages`` of no field of it.
    """

    answered = _verified_refused(refused)
    rules: FormRules | None = None
    if limit is not None:
        # an infinity or a ``nan`` would be no limit at all
        if type(limit) is not int or limit < 1:
            raise ValueError(f"The limit of a form is a positive number of bytes, not {limit!r}")

        rules = FormRules(
            limit=limit,
            strip=strip,
            messages=messages if callable(messages) else MappingProxyType(dict(messages or {})),
        )

    elif strip or messages is not None:
        raise TypeError("strip= and messages= are for a Submitted form, which needs a limit= too")

    def declare(function: Callable[..., Awaitable[Response]]) -> ActionHandler[...]:
        return ActionHandler(_parameters_of(function, path, rules=rules), answered, method)

    return declare


def declared(*sources: ModuleType | DeclaredHandler[...]) -> Sequence[Route]:
    """The routes of declared handlers, for the ``routes`` of an application or a ``Mount``.

    ::

        app = application(ServerContext(), routes=[*declared(pages, actions), Route("/raw", raw)])

    A module gives every handler defined in it, not those it imports; one made by a factory of
    another module is not defined in it either: give that handler by its name. A handler given more
    than once has one route. Where two paths match a request, the first segment they differ in
    decides which is tried first, not the order of the declarations: a text, then a text with
    parameters in it, then a parameter, then a ``{name:path}`` - of two of these the one with more
    text from there on.

    Parameters
    ----------
    *sources : ModuleType | ScreenHandler | FragmentHandler | ActionHandler
        Modules, and single handlers.

    Returns
    -------
    Sequence[Route]
        A route for each handler. Give them on as they are, before or among other routes.

    Raises
    ------
    TypeError
        When something else is given.
    ValueError
        When a module defines no handler, or two handlers have the same method and the same path but
        for the names and the types of its parameters.
    """
    routes: MutableMapping[int, DeclaredRoute] = {}
    for source in sources:
        for route in _routes_of(source):
            routes.setdefault(id(route.handler), route)

    taken: MutableMapping[tuple[str, str], DeclaredRoute] = {}
    for route in routes.values():
        shape: str = route.handler.parameters.shape
        other: DeclaredRoute = taken.setdefault((route.handler.method, shape), route)
        if other is not route:
            raise ValueError(
                f"{other.handler.parameters.name} ({other.path}) and "
                f"{route.handler.parameters.name} ({route.path}) both answer "
                f"{route.handler.method.upper()} at one path"
            )

    ordered: Sequence[DeclaredRoute] = sorted(
        routes.values(), key=lambda route: tuple(route.handler.parameters.order)
    )
    return tuple(ordered)


def _routes_of(source: ModuleType | DeclaredHandler[...], /) -> Sequence[DeclaredRoute]:
    match source:
        case DeclaredHandler():
            return (DeclaredRoute(source),)

        case ModuleType():
            routes: Sequence[DeclaredRoute] = [
                DeclaredRoute(value)
                for value in vars(source).values()
                if isinstance(value, DeclaredHandler)
                and value.parameters.function.__module__ == source.__name__
            ]
            if not routes:
                raise ValueError(
                    f"The module {source.__name__} defines no screen, fragment or action: give the "
                    "module which defines them, not one which imports them"
                )

            return routes

        case _:
            raise TypeError(
                f"declared takes modules and declared handlers, not {source!r}: declare a function "
                "with @screen, @fragment or @action, or give it to a Route beside the declared ones"
            )
