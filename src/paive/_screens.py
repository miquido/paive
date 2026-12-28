import re
from collections.abc import Awaitable, Callable, MutableMapping, MutableSequence, Sequence
from dataclasses import dataclass
from types import ModuleType
from typing import Final, Literal, final, override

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
_ACTION_METHODS: Final[Sequence[str]] = ("post", "put", "patch", "delete")


@final
@dataclass(frozen=True, slots=True, eq=False, repr=False)
class ScreenHandler[**P](DeclaredHandler[P]):
    """A page of the application, made by ``screen``.

    An address wherever paive takes one: itself when every parameter has a default, else
    ``handler.at(...)``. Called, it calls its function.
    """


@final
@dataclass(frozen=True, slots=True, eq=False, repr=False)
class FragmentHandler[**P](DeclaredHandler[P]):
    """What a page asks for with ``GET`` and is no page itself, made by ``fragment``.

    An address wherever paive takes one: itself when every parameter has a default, else
    ``handler.at(...)``. Called, it calls its function.
    """


@final
@dataclass(frozen=True, slots=True, eq=False, repr=False)
class ActionHandler[**P](DeclaredHandler[P]):
    """A change of something, made by ``action``.

    An address wherever paive takes one: itself when every parameter has a default, else
    ``handler.at(...)``. Called, it calls its function.
    """

    _method: _ActionMethod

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
    which does not fit is answered ``404``; what the query holds besides is ignored. The function is
    given no request: ``current_request()`` is the one being served.

    A declaration serves nothing by itself: give the handler, or its module, to ``declared``.

    Parameters
    ----------
    path : str
        The path, with ``{name}`` for each parameter in it. Its type is the annotation of the
        parameter: a single value, no ``bool`` and not optional, without a default.
        ``{name:path}`` is a ``str`` which may hold ``/``.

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
        or one in the path of a type which does not fit there.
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
    if method not in _ACTION_METHODS:
        # a change made by a ``GET`` would pass ``same_origin``
        raise ValueError(f"The method of an action is one of {_ACTION_METHODS}, not {method!r}")

    def declare(function: Callable[P, Awaitable[Response]]) -> ActionHandler[P]:
        return ActionHandler(Parameters.of(function, path), method)

    return declare


def declared(*sources: ModuleType | DeclaredHandler[...]) -> Sequence[Route]:
    """The routes of declared handlers, for the ``routes`` of an application or a ``Mount``.

    ::

        app = application(ServerContext(), routes=[*declared(pages, actions), Route("/raw", raw)])

    A module gives every handler defined in it, not those it imports. A handler given more than
    once has one route. Where two paths match a request, the first segment they differ in decides
    which is tried first, not the order of the declarations: a text, then a text with parameters
    in it, then a parameter, then a ``{name:path}``.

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
        shape: str = _PARAMETER.sub("{}", route.path)
        other: DeclaredRoute = taken.setdefault((route.handler.method, shape), route)
        if other is not route:
            raise ValueError(
                f"{other.handler.parameters.name} ({other.path}) and "
                f"{route.handler.parameters.name} ({route.path}) both answer "
                f"{route.handler.method.upper()} at one path"
            )

    return tuple(sorted(routes.values(), key=lambda route: tuple(_order(route))))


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


# a parameter in the path of a route, with its convertor
_PARAMETER: Final = re.compile(r"\{[^}:]*(:[^}]*)?\}")
_TEXT, _MIXED, _WHOLE, _REST, _END = range(5)


def _order(route: Route, /) -> Sequence[tuple[int, int]]:
    # what each segment matches, the narrower first: a text; a text with parameters, the longer text
    # first; a parameter; one which holds ``/`` too. The end is last, so ``/{rest:path}/edit`` is
    # tried before ``/{rest:path}``, which would take its requests
    ranks: MutableSequence[tuple[int, int]] = []
    for segment in route.path.split("/"):
        text: str = _PARAMETER.sub("", segment)
        if text == segment:
            ranks.append((_TEXT, 0))

        elif ":path}" in segment:
            ranks.append((_REST, -len(text)))

        elif text:
            ranks.append((_MIXED, -len(text)))

        else:
            ranks.append((_WHOLE, 0))

    ranks.append((_END, 0))
    return ranks
