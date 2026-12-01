from collections.abc import (
    Awaitable,
    Callable,
    Iterator,
    Mapping,
    MutableMapping,
    MutableSet,
    Sequence,
    Set,
)
from typing import Any, Final, Self, cast, final
from urllib.parse import quote, urlencode

from haiway import State, ctx
from starlette.convertors import PathConvertor
from starlette.endpoints import HTTPEndpoint
from starlette.middleware import Middleware
from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import BaseRoute, Mount, Route, replace_params
from starlette.types import ASGIApp, Receive, Scope, Send

from paive._context import state_of
from paive.markup import MarkupError

__all__ = (
    "Address",
    "Endpoint",
    "Handler",
    "Resolved",
    "address",
    "resolve",
    "routing",
)

# a route handler of a Starlette application, as given to ``Route``
type Handler = Callable[[Request], Awaitable[Response]] | type[HTTPEndpoint]


@final
class Endpoint(State):
    """A route handler with the values of its path parameters and a query, as an address.

    Written as ``Endpoint(task_detail, task_id=7, query={"tab": "history"})`` for
    ``Route("/tasks/{task_id}", task_detail)``: the handler first, then each path parameter of its
    route by keyword, then the ``query`` of the address. The address is found from the routes of the
    application which handles the current request, see ``address``. A handler of a route without
    path parameters is also an address of its own, without an ``Endpoint``.

    str | ints
    ----------
    handler : Handler
        The handler a route of the application was made with.
    params : Mapping[str, str | int]
        The path parameters, by name - all of them, and no other.
    query : Mapping[str, str | int] | None
        The query of the address, in the order given.

    Notes
    -----
    The name ``query`` is the query of the address, so a route with a path parameter named
    ``query`` cannot be written as an ``Endpoint``: ``address`` refuses it, rename the parameter.
    """

    handler: Handler
    params: Mapping[str, str | int]
    query: Mapping[str, str | int] | None

    def __init__(
        self,
        handler: Handler,
        /,
        *,
        query: Mapping[str, str | int] | None = None,
        **params: str | int,
    ) -> None:
        super().__init__(handler=handler, params=params, query=query)

    def updating(self, **values: Any) -> Self:
        """A copy with ``handler``, ``params`` or ``query`` replaced."""
        merged: Mapping[str, Any] = {**self.to_mapping(), **values}
        return type(self)(
            merged["handler"],
            query=merged["query"],
            **merged["params"],
        )

    def __replace__(self, **values: Any) -> Self:
        return self.updating(**values)


# where a request goes: an address as text, a route handler or an ``Endpoint``
type Address = str | Handler | Endpoint


def _name_of(handler: Handler, /) -> str:
    module: str = getattr(handler, "__module__", "")
    name: str = getattr(handler, "__qualname__", repr(handler))
    return f"{module}.{name}" if module else name


@final
class _Routing(State):
    # the routes the request is served by, and where they are mounted - what is known when the
    # request enters the application, as the scope is changed by every mount below
    routes: Sequence[BaseRoute] = ()
    root: str = ""
    here: str = "/"
    served: bool = False


@final
class _RoutingMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self._app: Final[ASGIApp] = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return

        # the router of an enclosing application when mounted, the application itself otherwise
        provider: Any = scope.get("router") or scope.get("app")
        routes: Sequence[BaseRoute] = getattr(provider, "routes", ())
        # the router puts the mount prefixes between the root path and the address, the external
        # root path is the one which stays the same
        root: str = str(scope.get("app_root_path", scope.get("root_path", ""))).rstrip("/")
        here: str = str(scope.get("root_path", "")).rstrip("/") + "/"
        with ctx.updating(_Routing(routes=routes, root=root, here=here, served=True)):
            await self._app(scope, receive, send)


def routing() -> Middleware:
    """The middleware which lets handlers be used as addresses.

    It keeps the routes of the application in the context of the request, so ``address`` and the
    components which take an ``Address`` find the address of a handler. Pass it to the application
    made by Haiway, which runs it within the context of each request:
    ``application(context, routes=routes, middleware=[routing()])``.

    Returns
    -------
    Middleware
        The Starlette middleware to give as ``middleware``.
    """
    return Middleware(_RoutingMiddleware)


@final
class Resolved(State):
    """What a handler resolves to: its address and the methods its route takes.

    str | ints
    ----------
    address : str
        The address from the root of the site, with the query.
    methods : Sequence[str] | None
        The lowercase methods of the routes at that address, without ``head``; ``None`` where a
        route does not tell them (a class based endpoint).
    """

    address: str
    methods: Sequence[str] | None


def _routes(
    routes: Sequence[BaseRoute],
    handler: Handler,
    prefix: str,
    parametrised: str | None,
    /,
) -> Iterator[tuple[str, Route, str | None]]:
    # every route made with the handler, with the mount prefix and the first mount with path
    # parameters it is below
    for route in routes:
        if isinstance(route, Mount):
            yield from _routes(
                route.routes,
                handler,
                prefix + route.path,
                parametrised or (route.path if set(route.param_convertors) - {"path"} else None),
            )

        elif isinstance(route, Route) and route.endpoint is handler:
            yield prefix, route, parametrised


def _path_of(route: Route, params: Mapping[str, str | int], /) -> str | None:
    if "query" in route.param_convertors:
        raise MarkupError(
            f"The route {route.path!r} has a path parameter named 'query', which is the query "
            "of an Endpoint: rename the path parameter, or write the address as text"
        )

    if set(route.param_convertors) != set(params):
        return None

    # a value is written as a path segment, so nothing in it can end the path or start a query
    values: MutableMapping[str, str] = {
        name: quote(
            str(value),
            safe="/" if isinstance(route.param_convertors[name], PathConvertor) else "",
        )
        for name, value in params.items()
    }
    try:
        path, _ = replace_params(route.path_format, route.param_convertors, values)

    except (AssertionError, ValueError, TypeError) as exc:
        raise MarkupError(
            f"{_name_of(cast(Handler, route.endpoint))} cannot take the path parameters "
            f"{dict(params)!r} for the route {route.path!r}: {exc or 'not a valid value'}"
        ) from exc

    return path


def _verbs(route: Route, /) -> Set[str] | None:
    if route.methods is None:
        return None

    return frozenset(method.lower() for method in route.methods) - {"head"}


def _refused(
    handler: Handler,
    params: Mapping[str, str | int],
    found: Mapping[str, Set[str] | None],
    named: Set[str],
    under: str | None,
    /,
) -> MarkupError:
    given: str = ", ".join(f"{name}={value!r}" for name, value in params.items()) or "none"
    if found:
        return MarkupError(
            f"{_name_of(handler)} is routed at more than one address taking the path parameters "
            f"({given}): {', '.join(sorted(found))}. Give the path parameters which tell the "
            "routes apart, or route the handler once"
        )

    if under is not None:
        return MarkupError(
            f"{_name_of(handler)} is routed under the mount {under!r}, which has path parameters "
            "of its own, so no address can be made for it. Mount without path parameters, or "
            "write the address as text"
        )

    if named:
        taking: str = "; ".join(f"({names})" if names else "(none)" for names in sorted(named))
        return MarkupError(
            f"{_name_of(handler)} is routed with the path parameters {taking}, not with ({given}). "
            "Give exactly the path parameters of its route: Endpoint(handler, name=value)"
        )

    return MarkupError(
        f"{_name_of(handler)} is not the handler of any route of the application. A route is "
        "found by the very handler it was made with: a handler wrapped on the way "
        "(Route('/x', guard(handler))), a route made by static_route, a Mount or a "
        "WebSocketRoute is not found. Write the address as text"
    )


def resolve(target: Handler | Endpoint, /) -> Resolved:
    """The address of a handler, and the methods of its route - see ``address``.

    Raises
    ------
    MarkupError
        As ``address`` does.
    """
    handler: Handler
    params: Mapping[str, str | int]
    query: Mapping[str, str | int] | None
    match target:
        case Endpoint():
            handler, params, query = target.handler, target.params, target.query

        case _:
            handler, params, query = target, {}, None

    current: _Routing = state_of(_Routing)
    if not current.served:
        raise MarkupError(
            f"{_name_of(handler)} cannot be resolved to an address: the application has no "
            "routing middleware. Add it to the application: "
            "application(context, routes=routes, middleware=[routing()])"
        )

    found: MutableMapping[str, Set[str] | None] = {}
    named: MutableSet[str] = set()
    under: str | None = None
    for prefix, route, parametrised in _routes(current.routes, handler, "", None):
        named.add(", ".join(sorted(route.param_convertors)))
        path: str | None = _path_of(route, params)
        if path is None:
            continue

        if parametrised is not None:
            under = parametrised
            continue

        full: str = current.root + prefix + path
        verbs: Set[str] | None = _verbs(route)
        if full in found:
            # one address with more routes, one for each method
            previous: Set[str] | None = found[full]
            verbs = None if previous is None or verbs is None else previous | verbs

        found[full] = verbs

    if len(found) > 1:
        # mounted more than once: the one under the mount which handles the request
        found = {path: verbs for path, verbs in found.items() if path.startswith(current.here)}

    if len(found) == 1:
        ((path, verbs),) = found.items()
        return Resolved(
            address=f"{path}?{urlencode(query)}" if query else path,
            methods=None if verbs is None else tuple(sorted(verbs)),
        )

    raise _refused(handler, params, found, named, under)


def address(target: Address, /) -> str:
    """The address a request is sent to - for a handler, the address of its route.

    A text is returned as it is. For a handler, or an ``Endpoint`` (a handler with the values of
    its path parameters and a query), the routes of the application serving the current request are
    searched for the one made with that very handler, and its path is written with the values of
    the path parameters, below the mount prefix of the application and the root path of the server,
    followed by the query. The result is an address from the root of the site, which works from any
    page. It can be given where an address of text is taken, such as ``Redirect`` or ``href``.

    The application must use the ``routing()`` middleware. A handler routed more than once is found
    by the names of its path parameters; routed under a mount with path parameters of its own,
    wrapped when routed, or by ``static_route``, it is not found.

    str | ints
    ----------
    target : Address
        The text, the handler or the ``Endpoint``.

    Returns
    -------
    str
        The address.

    Raises
    ------
    MarkupError
        When the handler has no route which takes exactly the given path parameters, has more than
        one, is mounted with path parameters, or the application has no ``routing()`` middleware.
    """
    match target:
        case str():
            return target

        case _:
            return resolve(target).address
