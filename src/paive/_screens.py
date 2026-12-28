from collections.abc import Awaitable, Callable, MutableMapping, Sequence
from dataclasses import dataclass
from types import ModuleType
from typing import Final, Literal, final, get_args, override

from starlette.responses import Response
from starlette.routing import Route

from paive._params import Parameters
from paive._routing import DeclaredHandler, DeclaredRoute

__all__ = (
    "ActionHandler",
    "FragmentHandler",
    "ScreenHandler",
    "action",
    "declared",
    "fragment",
    "screen",
)

# the methods which change something, the ones ``same_origin`` guards
type _ActionMethod = Literal["post", "put", "patch", "delete"]
_ACTION_METHODS: Final[Sequence[str]] = get_args(_ActionMethod.__value__)


@final
@dataclass(frozen=True, slots=True, eq=False, repr=False)
class ScreenHandler[**P](DeclaredHandler[P]):
    """A page of the application, made by ``screen`` only.

    An address wherever paive takes one: itself when every parameter has a default, else
    ``handler.at(...)``. Called, it calls its function.
    """


@final
@dataclass(frozen=True, slots=True, eq=False, repr=False)
class FragmentHandler[**P](DeclaredHandler[P]):
    """What a page asks for with ``GET`` and is no page itself, made by ``fragment`` only.

    An address wherever paive takes one: itself when every parameter has a default, else
    ``handler.at(...)``. Called, it calls its function.
    """


@final
@dataclass(frozen=True, slots=True, eq=False, repr=False)
class ActionHandler[**P](DeclaredHandler[P]):
    """A change of something, made by ``action`` only.

    An address wherever paive takes one: itself when every parameter has a default, else
    ``handler.at(...)``. Called, it calls its function.
    """

    _method: _ActionMethod

    def __post_init__(self) -> None:
        if self._method not in _ACTION_METHODS:
            # a change made by a ``GET`` would pass ``same_origin``
            raise ValueError(
                f"The method of an action is one of {_ACTION_METHODS}, not {self._method!r}"
            )

    @property
    @override
    def method(self) -> str:
        return self._method


def screen[**P](path: str, /) -> Callable[[Callable[P, Awaitable[Response]]], ScreenHandler[P]]:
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
        path of a type which does not fit there.
    """

    def declare(function: Callable[P, Awaitable[Response]]) -> ScreenHandler[P]:
        return ScreenHandler(Parameters.of(function, path))

    return declare


def fragment[**P](path: str, /) -> Callable[[Callable[P, Awaitable[Response]]], FragmentHandler[P]]:
    """Declare what a page asks for with ``GET`` and is no page itself.

    A part of a page (``ui.lazy``, a refreshed region), a live stream or a file to download. The
    rest is as ``screen`` says.

    Parameters
    ----------
    path : str
        The path, as ``screen`` takes it.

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

    def declare(function: Callable[P, Awaitable[Response]]) -> FragmentHandler[P]:
        return FragmentHandler(Parameters.of(function, path))

    return declare


def action[**P](
    path: str, /, *, method: Literal["post", "put", "patch", "delete"] = "post"
) -> Callable[[Callable[P, Awaitable[Response]]], ActionHandler[P]]:
    """Declare a change: an async function which answers ``method`` requests of ``path``.

    ::

        @action("/tasks/{task_id}", method="delete")
        async def delete_task(task_id: int) -> Response: ...

        ui.button("Delete", Action(endpoint=delete_task.at(task_id=7)))

    Its parameters are the address, as ``screen`` says; the body of the request is not read.

    Parameters
    ----------
    path : str
        The path, as ``screen`` takes it.
    method : Literal["post", "put", "patch", "delete"]
        The method of the request.

    Returns
    -------
    Callable[[Callable[P, Awaitable[Response]]], ActionHandler[P]]
        The decorator.

    Raises
    ------
    ValueError
        As ``screen`` does, or when ``method`` is another one.
    TypeError
        As ``screen`` does.
    """

    def declare(function: Callable[P, Awaitable[Response]]) -> ActionHandler[P]:
        return ActionHandler(Parameters.of(function, path), method)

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
                f"declared takes modules and declared handlers, not {type(source).__name__}"
            )
