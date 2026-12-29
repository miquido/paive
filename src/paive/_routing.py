import re
from collections.abc import (
    Awaitable,
    Callable,
    Hashable,
    Mapping,
    MutableMapping,
    MutableSequence,
    MutableSet,
    Sequence,
    Set,
)
from dataclasses import dataclass
from functools import wraps
from http import HTTPStatus
from types import MappingProxyType, MethodType
from typing import Any, ClassVar, Final, Self, final, override
from urllib.parse import parse_qsl, quote, urlencode
from weakref import WeakKeyDictionary

from haiway import ContextMissing, ContextStateMissing, State, ctx
from starlette.convertors import PathConvertor
from starlette.datastructures import QueryParams
from starlette.endpoints import HTTPEndpoint
from starlette.exceptions import HTTPException
from starlette.middleware import Middleware
from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import BaseRoute, Host, Match, Mount, Route
from starlette.types import ASGIApp, Receive, Scope, Send
from starlette.websockets import WebSocket

from paive._context import state_of
from paive._download_sources import CheckedDownload, checked_download
from paive._params import RESERVED, Parameters, Written, leads_elsewhere
from paive._responses import mount_base_of
from paive.markup import MarkupError

__all__ = (
    "Address",
    "Carried",
    "DeclaredHandler",
    "DeclaredRoute",
    "Endpoint",
    "Handler",
    "Link",
    "ParentScreen",
    "Resolved",
    "RoutingMiddleware",
    "ScreenHandler",
    "address",
    "carried_query",
    "carry",
    "current_request",
    "index_routes",
    "parent_screen",
    "resolve",
    "root_of",
    "routing",
    "served_item",
)


@dataclass(frozen=True, slots=True, eq=False, repr=False)
class DeclaredHandler[**P, **C = P]:
    """What ``screen``, ``fragment`` and ``action`` make of a function (internal).

    The base of ``ScreenHandler``, ``FragmentHandler`` and ``ActionHandler``. One is itself and
    equal to no other, as a function is. ``P`` is what its address takes, ``C`` what a call of it
    does: a form too.
    """

    # what the messages call it: a screen, a fragment or an action
    _kind: ClassVar[str]

    # what the library reads of the function (internal), and the lowercase method it answers
    parameters: Parameters

    def __repr__(self) -> str:
        return f"<{self._kind} {self.parameters.name}>"

    @property
    def method(self) -> str:
        return "get"

    def at(self, *args: P.args, **kwargs: P.kwargs) -> Endpoint:
        """The address of the handler with these arguments, for wherever paive takes an address.

        Takes what the function takes, but for the ``Submitted`` form of an action. A path
        parameter is written into the path, any other into the query unless it is its default; a
        parameter which is a ``State`` is written field by field.
        The address is read back as the same values - a ``datetime`` as the same moment, in UTC -,
        and values which no address holds are refused. The address is found, and the language of the
        request added, when a component writes it - see ``address``.

        Returns
        -------
        Endpoint
            The address.

        Raises
        ------
        TypeError
            When the function cannot be called with these arguments.
        MarkupError
            When no address is read back as the values given: a blank text, an empty sequence or
            ``None`` where the default is another value, a ``datetime`` without a time zone, a value
            outside its ``Length`` or ``Bounds``; and in the path a negative number, ``"."``,
            ``".."`` or a ``/`` (but for a parameter written ``{name:path}``). Validate a text
            which a user gave before it is written.
        """
        try:
            given: Mapping[str, Any] = self.parameters.signature.bind(*args, **kwargs).arguments

        except TypeError as exc:
            raise TypeError(f"{self.parameters.name}.at: {exc}") from None

        return _endpoint(self, self.parameters.write(given))

    def __call__(self, *args: C.args, **kwargs: C.kwargs) -> Awaitable[Response]:
        """Call the function itself, with no request and no address involved."""
        return self.parameters.function(*args, **kwargs)


@final
@dataclass(frozen=True, slots=True)
class ParentScreen:
    """The parent of a screen, and the parameters of its address the child gives (internal)."""

    screen: ScreenHandler[...]
    names: Set[str]


# ``P`` given twice, as ``typing`` refuses a base which leaves it to the default
@final
@dataclass(frozen=True, slots=True, eq=False, repr=False)
class ScreenHandler[**P](DeclaredHandler[P, P]):
    """A page of the application, made by ``screen`` only.

    An address wherever paive takes one: itself when every parameter has a default, else
    ``handler.at(...)``. Called, it calls its function.
    """

    _kind: ClassVar[str] = "screen"

    # what the library reads of the declaration (internal)
    parent: ParentScreen | None


@final
@dataclass(frozen=True, slots=True)
class _ServedScreen:
    # a declared screen with its arguments: the one which serves the request, or an ancestor of it
    screen: ScreenHandler[...]
    arguments: Mapping[str, Any]

    def parent(self) -> _ServedScreen | None:
        # its arguments are those the child gives it, and the defaults
        parent: ParentScreen | None = self.screen.parent
        if parent is None:
            return None

        return _ServedScreen(
            parent.screen, parent.screen.parameters.derived(parent.names, self.arguments)
        )

    def path(self) -> str:
        return _located(self.screen, self.screen.parameters.write_path(self.arguments))[0]

    def endpoint(self) -> Endpoint:
        return _endpoint(self.screen, self.screen.parameters.write(self.arguments))


# a route handler of a Starlette application, as given to ``Route`` - a coroutine function, a
# function (which Starlette runs in a thread) or a class based endpoint - or a declared handler
type Handler = (
    Callable[[Request], Awaitable[Response]]
    | Callable[[Request], Response]
    | type[HTTPEndpoint]
    | DeclaredHandler[...]
)

# a value of a query: one, or one for each time the key is repeated
type QueryValue = str | int | Sequence[str | int]

_NO_QUERY: Final[Mapping[str, QueryValue]] = MappingProxyType({})


@final
class Endpoint(State):
    """A route handler with the values of its path parameters and a query, as an address.

    Written as ``Endpoint(task_detail, task_id=7, query={"tab": "history"})`` for
    ``Route("/tasks/{task_id}", task_detail)``: the handler first, then each path parameter of its
    route by keyword, then the ``query`` of the address. The address is found from the routes of the
    application which handles the current request, see ``address``. A handler of a route without
    path parameters is also an address of its own, without an ``Endpoint``.

    Parameters
    ----------
    handler : Handler
        The handler a route of the application was made with.
    params : Mapping[str, str | int]
        The path parameters, by name - all of them, and no other.
    query : Mapping[str, str | int | Sequence[str | int]]
        The query of the address, in the order given; a sequence repeats its key. Empty for none.
        Within an application with a ``Localization`` the parameter of the language of the request
        is added to it when that is not the default one, unless the query sets it or the handler
        is a declared one with a parameter of its own of that name.

    Notes
    -----
    The names ``handler``, ``params`` and ``query`` are the ones of the ``Endpoint`` itself, so a
    route with a path parameter of such a name cannot be written as an ``Endpoint``: ``address``
    refuses it, rename the path parameter.
    """

    handler: Handler
    params: Mapping[str, str | int]
    query: Mapping[str, str | int | Sequence[str | int]]

    def __init__(
        self,
        handler: Handler,
        /,
        *,
        query: Mapping[str, str | int | Sequence[str | int]] = _NO_QUERY,
        **params: str | int,
    ) -> None:
        super().__init__(handler=handler, params=params, query=query)

    def updating(self, **values: Any) -> Self:
        """A copy with ``handler``, ``params`` or ``query`` replaced.

        A keyword which is none of these is the value of a path parameter, so
        ``Endpoint(tag, name="x").updating(name="y")`` is the address of ``y``.
        """
        handler: Handler = values.pop("handler", self.handler)
        query: Mapping[str, QueryValue] = values.pop("query", self.query)
        params: Mapping[str, str | int] = values.pop("params", self.params)
        return type(self)(handler, query=query, **{**params, **values})

    def __replace__(self, **values: Any) -> Self:
        return self.updating(**values)


# where a request goes: an address as text, a route handler or an ``Endpoint``
type Address = str | Handler | Endpoint


def _endpoint(handler: DeclaredHandler[...], written: Written, /) -> Endpoint:
    return Endpoint(handler, query=written.query, **written.path)


async def _answered(
    parameters: Parameters, given: Mapping[str, Any], request: Request, /
) -> Response:
    # the function called with the arguments of the address, after the form where it takes one
    if parameters.form is None:
        return await parameters.function(**given)

    return await parameters.function(await parameters.form.read(request), **given)


@final
class DeclaredRoute(Route):
    """The route of a declared handler (internal), which is found by the handler alone."""

    def __init__(self, handler: DeclaredHandler[...], /) -> None:
        parameters: Parameters = handler.parameters

        # a function, as Starlette takes any other object for an ASGI application; with the name of
        # the one declared, which is the name of the route
        @wraps(parameters.function)
        async def endpoint(request: Request) -> Response:
            given: Mapping[str, Any] | None = parameters.read(
                request.path_params, request.query_params
            )
            if given is None:
                # says nothing of what was sent
                raise HTTPException(HTTPStatus.NOT_FOUND)

            current: _Routing | None = _served(
                request,
                _ServedScreen(handler, given) if isinstance(handler, ScreenHandler) else None,
            )
            if current is None:
                return await _answered(parameters, given, request)

            with ctx.updating(current):
                # read through the request the function reads through, as a body is sent once
                return await _answered(parameters, given, current_request())

        super().__init__(parameters.route, endpoint, methods=[handler.method])
        self.handler: Final = handler

    @override
    def matches(self, scope: Scope) -> tuple[Match, Scope]:
        try:
            return super().matches(scope)

        except ValueError:
            # digits past the limit of Python for a number: no address of this route
            return Match.NONE, {}


def _name_of(handler: Handler, /) -> str:
    if isinstance(handler, DeclaredHandler):
        return handler.parameters.name

    module: str = getattr(handler, "__module__", "")
    name: str = getattr(handler, "__qualname__", repr(handler))
    return f"{module}.{name}" if module else name


@final
class _Entry(State):
    # a route made with a handler, where it is mounted, and what makes it unusable if anything:
    # the first mount with path parameters of its own, or the host route it is below
    prefix: str
    route: Route
    parametrised: str | None
    hosted: str | None


@final
class _Index(State):
    # the routes of an application by the handler they were made with (see ``_key``), found once
    # and not at each resolution; ``source`` and ``size`` tell the routes they were found from
    source: Any
    size: int
    entries: Mapping[Hashable, Sequence[_Entry]]


def _key(handler: Any, /) -> Hashable:
    # a handler need not be hashable and the routes keep it alive, so its ``id`` stands for it; a
    # bound method is made again at each attribute access, so it is the function with the object
    if isinstance(handler, MethodType):
        return (id(handler.__self__), id(handler.__func__))

    return id(handler)


def _walk(
    routes: Sequence[BaseRoute],
    prefix: str,
    parametrised: str | None,
    hosted: str | None,
    entries: MutableMapping[Hashable, MutableSequence[_Entry]],
    /,
) -> None:
    for route in routes:
        if isinstance(route, Mount):
            _walk(
                route.routes,
                prefix + route.path,
                parametrised or (route.path if set(route.param_convertors) - {"path"} else None),
                hosted,
                entries,
            )

        elif isinstance(route, Host):
            _walk(route.routes, prefix, parametrised, hosted or route.host, entries)

        elif isinstance(route, Route):
            if isinstance(route.endpoint, DeclaredHandler):
                raise MarkupError(
                    f"Route({route.path!r}, ...) is given the declared handler "
                    f"{_name_of(route.endpoint)}, which has its own path and method: route it by "
                    "declared(handler), or by declared(module)"
                )

            # a declared handler by itself alone: its endpoint reads what the address leaves out
            handler: Any = route.handler if isinstance(route, DeclaredRoute) else route.endpoint
            entry = _Entry(prefix=prefix, route=route, parametrised=parametrised, hosted=hosted)
            entries.setdefault(_key(handler), []).append(entry)


def index_routes(routes: Sequence[BaseRoute], /) -> _Index:
    """The routes by their handlers, those of the mounts included (internal).

    Raises
    ------
    MarkupError
        When a declared handler is given to a ``Route``, which could not call it.
    """
    entries: MutableMapping[Hashable, MutableSequence[_Entry]] = {}
    _walk(routes, "", None, None, entries)
    return _Index(source=routes, size=len(routes), entries=entries)


_INDEXES: Final[MutableMapping[Any, _Index]] = WeakKeyDictionary()


def _index_of(provider: Any, /) -> _Index:
    routes: Sequence[BaseRoute] = getattr(provider, "routes", ())
    try:
        index: _Index | None = _INDEXES.get(provider)

    except TypeError:
        # nothing to key the index by (a provider which cannot be weakly referenced)
        return index_routes(routes)

    # the routes are the same list while the application is the same, one added to it is seen by
    # its length - the check does not look at each route
    if index is None or index.source is not routes or index.size != len(routes):
        index = index_routes(routes)
        _INDEXES[provider] = index

    return index


@final
class _Routing(State):
    # what the request is served by: the application (or the router of the enclosing one) with the
    # routes, the root path of the server, and the request itself - its scope is the very dict of
    # the request, which the router changes in place as it descends the mounts, so the mount which
    # serves the request is only known when it is read
    provider: Any
    root: str
    connection: Request | WebSocket
    # the declared screen which serves the request, ``None`` while anything else does
    screen: _ServedScreen | None = None


@final
class Carried(State):
    """Query parameters which every address resolved in the request carries (internal).

    ``resolve`` appends each one the query of the ``Endpoint`` does not set itself and no parameter
    a declared handler has in its query is named as; plain text addresses are left as they are.
    Empty unless a middleware enters it - the localization middleware does, with the language of
    the request.
    """

    query: Mapping[str, str] = MappingProxyType({})


def _own(target: Address, /) -> Set[str]:
    # the parameters a declared handler has in its query: a part of its address, never carried
    match target:
        case Endpoint(handler=DeclaredHandler() as handler) | (DeclaredHandler() as handler):
            return handler.parameters.in_query

        case _:
            return frozenset()


def carried_query(handler: Handler, query: Mapping[str, QueryValue], /) -> Mapping[str, QueryValue]:
    """``query`` with the parameters the request carries, those it does not set itself (internal).

    The one place which says how a resolved address takes them on: a parameter which a declared
    ``handler`` has in its query is left out for its default, so it is not carried.
    """
    own: Set[str] = _own(handler)
    carried: Mapping[str, str] = {
        name: value
        for name, value in state_of(Carried).query.items()
        if name not in query and name not in own
    }
    return {**query, **carried}


def carry(address: str, /) -> str:
    """A text address with the parameters the request carries, as ``resolve`` does (internal).

    For an address the application writes itself and which should stay in the language of the
    request, such as a link home.
    """
    path, _, query = address.partition("?")
    pairs = parse_qsl(query, keep_blank_values=True)
    named: Set[str] = {name for name, _ in pairs}
    pairs += [(n, v) for n, v in state_of(Carried).query.items() if n not in named]
    return f"{path}?{urlencode(pairs)}" if pairs else path


@final
@dataclass(frozen=True, slots=True)
class Link:
    """An address as it is written, to compare with others (internal).

    A handler resolves with the parameters the request carries and a text address does not: two
    addresses of the same page are compared without, and written with. Only a parameter with the
    very name and value carried is left out - one an ``Endpoint`` or a text sets to another value
    is part of the address, and so is one of a declared handler (``own``), which is never carried.
    """

    address: str
    own: Set[str]

    @classmethod
    def to(cls, target: Address, address: str, /) -> Self:
        """The link to ``target``, resolved to ``address``."""
        return cls(address, _own(target))

    def __str__(self) -> str:
        """The address without what the request carries."""
        return self._without_carried(self.own)

    def same_as(self, other: Link, /) -> bool:
        """Whether both are one address, as text."""
        own: Set[str] = self.own | other.own
        return self._without_carried(own) == other._without_carried(own)

    @property
    def path(self) -> str:
        return self.address.partition("#")[0].partition("?")[0]

    def query(self, own: Set[str], /) -> Sequence[tuple[str, str]]:
        """What the query says, with ``own`` a part of the address too: the order of two names
        says nothing, the one of the values of a name does.
        """
        _, _, query = self.address.partition("#")[0].partition("?")
        return sorted(_uncarried(query, self.own | own), key=lambda pair: pair[0])

    def _without_carried(self, own: Set[str], /) -> str:
        if not state_of(Carried).query:
            return self.address

        path, _, query = self.address.partition("?")
        kept: Sequence[tuple[str, str]] = _uncarried(query, own)
        return f"{path}?{urlencode(kept)}" if kept else path


def _uncarried(query: str, own: Set[str], /) -> Sequence[tuple[str, str]]:
    carried: Mapping[str, str] = state_of(Carried).query
    return [
        (name, value)
        for name, value in parse_qsl(query, keep_blank_values=True)
        if name in own or carried.get(name) != value
    ]


def root_of(scope: Scope, /) -> str:
    """The root path of the server of the request, without a trailing slash (internal).

    The external one, which stays the same as the router puts the mount prefixes after it.
    """
    return str(scope.get("app_root_path", scope.get("root_path", ""))).rstrip("/")


@final
class RoutingMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self._app: Final[ASGIApp] = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        connection: Request | WebSocket
        match scope["type"]:
            case "http":
                connection = Request(scope, receive, send)

            case "websocket":
                connection = WebSocket(scope, receive, send)

            case _:
                await self._app(scope, receive, send)
                return

        # the router of an enclosing application when mounted, the application itself otherwise
        provider: Any = scope.get("router") or scope.get("app")
        with ctx.updating(_Routing(provider=provider, root=root_of(scope), connection=connection)):
            await self._app(scope, receive, send)


def _known_routing() -> _Routing | None:
    # ``None`` without the middleware, and outside a request
    try:
        return ctx.state(_Routing)

    except ContextMissing, ContextStateMissing:
        return None


def _served(request: Request, screen: _ServedScreen | None, /) -> _Routing | None:
    # the routing state of a declared handler: the ``screen`` it is, and the ``request``, which it
    # is not given and reads as the current one - a middleware below ``routing()`` may have read or
    # replaced the body, which only the request made after it tells. The same channel keeps the
    # request it has, which may hold a body read already. ``None`` without the middleware
    current: _Routing | None = _known_routing()
    if current is None:
        return None

    known: Request | WebSocket = current.connection
    same: bool = (
        isinstance(known, Request)
        and known.scope is request.scope
        and known.receive is request.receive
    )
    return current.updating(connection=known if same else request, screen=screen)


def _routing_state(*, outside: str, subject: str) -> _Routing:
    # ``outside`` words the failure outside a request, ``subject`` what is not known without the
    # routing middleware; the remedy is the same for both
    try:
        return ctx.state(_Routing)

    except ContextMissing as exc:
        raise MarkupError(outside) from exc

    except ContextStateMissing as exc:
        raise MarkupError(
            f"{subject}: the application has no routing middleware, or this runs above it, as an "
            "application's own exception_handler does (answer there with "
            "error_response(request, status_code)). Make the application with "
            "paive.application(context, routes=routes), which adds the middleware, or add it to "
            "one made otherwise: application(context, routes=routes, middleware=[routing()])"
        ) from exc


def current_request() -> Request:
    """The request being served.

    The Starlette ``Request`` of the request the handler serves, for the rare reads a handler does
    not get through its own ``request`` - the headers, the body of a form - from code which is
    not given it. It is one ``Request`` for the whole request: every call returns the same, so its
    body is read once and kept, as Starlette keeps it.

    Read the body through this request or through the one given to the handler, never both: the
    body is sent once, so the second gets only what the first left unread - and once the first read
    all of it, the second waits until the client disconnects (and then raises Starlette's
    ``ClientDisconnect``). In a declared handler, which is given no request, it is the request as
    the middleware of the application passed it on; a middleware which reads the body does so from
    the request it is given, not from this one. For any other handler the ``max_body_size`` of a
    ``Route`` or a ``Mount`` limits a body read through ``current_request()`` only when the
    application sets a ``max_body_size`` of its own. Read a body with a limit of its own -
    ``read_body``, ``read_form``, ``read_multipart``.

    Returns
    -------
    Request
        The request being served.

    Raises
    ------
    MarkupError
        Outside a request, without the routing middleware (``routing()``, which
        ``paive.application`` adds), or while a websocket is served.
    """
    connection: Request | WebSocket = _routing_state(
        outside="No request is being served: page() and current_request() read the request being "
        "served, so they work only while it is, within its handler",
        subject="The request being served is not known",
    ).connection

    match connection:
        case Request():
            return connection

        case WebSocket():
            raise MarkupError("A websocket is being served, not a request")


def routing() -> Middleware:
    """The middleware which lets handlers be used as addresses.

    It keeps the routes of the application in the context of the request, so ``address`` and the
    components which take an ``Address`` find the address of a handler. ``paive.application``
    adds it itself; give it only to an application made with the constructor of Haiway or of
    Starlette, within the context of each request:
    ``application(context, routes=routes, middleware=[routing()])``.

    Returns
    -------
    Middleware
        The Starlette middleware to give as ``middleware``.
    """
    return Middleware(RoutingMiddleware)


@final
class Resolved(State):
    """What a handler resolves to: its address and the methods its route takes.

    Parameters
    ----------
    address : str
        The address from the root of the site, with the query.
    methods : Sequence[str] | None
        The lowercase methods of the routes at that address, without ``head``; ``None`` where a
        route does not tell them (a class based endpoint).
    """

    address: str
    methods: Sequence[str] | None


_PLACEHOLDER: Final = re.compile(r"\{([a-zA-Z_][a-zA-Z0-9_]*)\}")


def _written(
    route: Route, handler: Handler, params: Mapping[str, str | int], /
) -> tuple[str, str | None] | None:
    # the path of the route with the values in it, and why it is no address of them if it is none;
    # ``None`` where the route takes other parameters
    if set(route.param_convertors) != set(params):
        return None

    texts: MutableMapping[str, str] = {}
    segments: MutableMapping[str, str] = {}
    for name, value in params.items():
        convertor = route.param_convertors[name]
        try:
            # the convertor decides on the value itself (no ``/`` in a text, no sign in an
            # integer), before it is written as a segment
            text: str = convertor.to_string(value)

        except (AssertionError, ValueError, TypeError) as exc:
            raise MarkupError(
                f"{_name_of(handler)} cannot take {value!r} as the path parameter {name!r} of the "
                f"route {route.path!r}: {exc or 'not a valid value'}"
            ) from exc

        texts[name] = text
        # a character which would end the path or start a query is written escaped - the server
        # decodes the path before it is matched, so the route sees the value as given
        segments[name] = quote(text, safe="/" if isinstance(convertor, PathConvertor) else "")

    return (
        _PLACEHOLDER.sub(lambda found: segments[found.group(1)], route.path_format),
        # a declared handler is refused by ``resolve``, which says how its address is written
        None if isinstance(handler, DeclaredHandler) else _misread(route, texts),
    )


def _misread(route: Route, texts: Mapping[str, str], /) -> str | None:
    # why the path with the ``texts`` in it does not lead to the route with them, if it does not
    path: str = _PLACEHOLDER.sub(lambda found: texts[found.group(1)], route.path_format)
    if leads_elsewhere(path):
        return (
            "a browser reads a host after a leading '//' and resolves the segments '.' and '..', "
            "so the address would lead elsewhere"
        )

    read: re.Match[str] | None = route.path_regex.match(path)
    if read is None:
        return "the route does not match the address with them"

    if read.groupdict() != texts:
        return f"the route reads the address as other values, {_given(read.groupdict())}"

    return None


def _verbs(route: Route, /) -> Set[str] | None:
    if route.methods is None:
        return None

    return frozenset(method.lower() for method in route.methods) - {"head"}


def _given(params: Mapping[str, str | int], /) -> str:
    return ", ".join(f"{name}={value!r}" for name, value in params.items()) or "none"


def _refused(
    handler: Handler,
    params: Mapping[str, str | int],
    found: Mapping[str, Set[str] | None],
    searched: _Search,
    /,
) -> MarkupError:
    named, reserved = searched.named, searched.reserved
    under, hosted = searched.under, searched.hosted
    given: str = _given(params)
    if found:
        return MarkupError(
            f"{_name_of(handler)} is routed at more than one address taking the path parameters "
            f"({given}): {', '.join(sorted(found))}. The routes cannot be told apart by path "
            "parameters: route the handler once, or write the address as text"
        )

    if reserved:
        return MarkupError(
            f"The route {sorted(reserved)[0]!r} of {_name_of(handler)} has a path parameter named "
            "'handler', 'params' or 'query', which are the names of an Endpoint: rename the path "
            "parameter, or write the address as text"
        )

    if under is not None:
        return MarkupError(
            f"{_name_of(handler)} is routed under the mount {under!r}, which has path parameters "
            "of its own, so no address can be made for it. Mount without path parameters, or "
            "write the address as text"
        )

    if hosted is not None:
        return MarkupError(
            f"{_name_of(handler)} is routed under the Host {hosted!r}: routes below a Host are "
            "not supported, as their address is on another host. Write the address as text"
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
        "WebSocketRoute is not found, and a declared handler, routed by declared(...), is found by "
        "itself, not by its function or the endpoint of its route. Write the address as text"
    )


@final
class _Search(State):
    # what the routes of a handler came to for the given path parameters
    found: Mapping[str, Set[str] | None]  # the addresses with the methods taken there
    misread: Mapping[str, str]  # why one of them does not lead to the route, by the address
    named: Set[str]  # the path parameters of every route of the handler
    reserved: Set[str]  # the routes with a path parameter named as an ``Endpoint`` field
    under: str | None  # a mount with path parameters of its own
    hosted: str | None  # a host the routes are below


def _search(
    entries: Sequence[_Entry], handler: Handler, params: Mapping[str, str | int], root: str, /
) -> _Search:
    found: MutableMapping[str, Set[str] | None] = {}
    misread: MutableMapping[str, str] = {}
    named: MutableSet[str] = set()
    reserved: MutableSet[str] = set()
    under: str | None = None
    hosted: str | None = None
    for entry in entries:
        route: Route = entry.route
        if RESERVED & set(route.param_convertors):
            # no candidate, though another route of the handler may be one
            reserved.add(route.path)
            continue

        named.add(", ".join(sorted(route.param_convertors)))
        written: tuple[str, str | None] | None = _written(route, handler, params)
        if written is None:
            continue

        if entry.parametrised is not None:
            under = entry.parametrised
            continue

        if entry.hosted is not None:
            hosted = entry.hosted
            continue

        path, refusal = written
        full: str = root + entry.prefix + path
        if refusal is not None:
            misread[full] = f"of the route {route.path!r}: {refusal}"

        verbs: Set[str] | None = _verbs(route)
        if full in found:
            # one address with more routes, one for each method
            previous: Set[str] | None = found[full]
            verbs = None if previous is None or verbs is None else previous | verbs

        found[full] = verbs

    return _Search(
        found=found, misread=misread, named=named, reserved=reserved, under=under, hosted=hosted
    )


def _below(
    handler: Handler, found: Mapping[str, Set[str] | None], scope: Scope, /
) -> Mapping[str, Set[str] | None]:
    # mounted more than once: the one below the mount which handles the request - the router has
    # extended the root path of the scope by every mount it went through to the handler
    here: str = mount_base_of(scope)
    below: Mapping[str, Set[str] | None] = {
        path: verbs for path, verbs in found.items() if path.startswith(here)
    }
    if not below:
        raise MarkupError(
            f"{_name_of(handler)} is routed at more than one address ({', '.join(sorted(found))}), "
            f"none of them below the mount {here!r} which serves this request. Write the address "
            "as text"
        )

    return below


def _located(handler: Handler, params: Mapping[str, str | int], /) -> tuple[str, Set[str] | None]:
    # the path of the route of the handler with the values in it, and the methods taken there
    current: _Routing = _routing_state(
        outside=f"{_name_of(handler)} cannot be resolved to an address outside a request: a "
        "handler is resolved only while a request is served; build this inside the handler, or "
        "pass text",
        subject=f"{_name_of(handler)} cannot be resolved to an address",
    )

    entries: Sequence[_Entry] = _index_of(current.provider).entries.get(_key(handler), ())
    searched: _Search = _search(entries, handler, params, current.root)
    found: Mapping[str, Set[str] | None] = searched.found
    if len(found) > 1:
        found = _below(handler, found, current.connection.scope)

    if len(found) != 1:
        raise _refused(handler, params, found, searched)

    ((path, verbs),) = found.items()
    # only of the route which was chosen: another one of the handler may misread the values
    if path in searched.misread:
        raise MarkupError(
            f"{_name_of(handler)} cannot take the path parameters ({_given(params)}) "
            f"{searched.misread[path]}"
        )

    return path, verbs


def resolve(target: Handler | Endpoint, /) -> Resolved:
    """The address of a handler, and the methods of its route - see ``address``.

    Raises
    ------
    MarkupError
        As ``address`` does.
    """
    handler: Handler
    params: Mapping[str, str | int]
    query: Mapping[str, QueryValue]
    if isinstance(target, DeclaredHandler):
        target = _endpoint(target, target.parameters.write_bare())

    match target:
        case Endpoint():
            handler, params, query = target.handler, target.params, target.query

        case _:
            handler, params, query = target, {}, _NO_QUERY

    path, verbs = _located(handler, params)
    encoded: str = urlencode(carried_query(handler, query), doseq=True)
    if isinstance(handler, DeclaredHandler) and not handler.parameters.reads(
        {name: str(value) for name, value in params.items()}, QueryParams(encoded)
    ):
        # written by hand, as ``.at`` refuses it: a ``404``, or an address which leads elsewhere
        raise MarkupError(
            f"{_name_of(handler)} does not read the address given as an Endpoint "
            f"({_given(params)}; query {dict(query)!r}): write it with .at(...), which takes "
            "what the function takes"
        )

    return Resolved(
        address=f"{path}?{encoded}" if encoded else path,
        methods=None if verbs is None else tuple(sorted(verbs)),
    )


def _served_screen() -> _ServedScreen | None:
    current: _Routing | None = _known_routing()
    return None if current is None else current.screen


def _if_any[Value](made: Callable[[], Value], /) -> Value | None:
    # a screen without an address - routed below a ``Host``, or served with what no address is
    # written with - is one no item leads to, not an error
    try:
        return made()

    except MarkupError:
        return None


def served_item(items: Sequence[Sequence[Link]], /) -> int | None:
    """Which of the ``items`` leads to the screen being served (internal).

    An item is the addresses it leads to. The one whose path is that of the screen, else that of
    its nearest ancestor which an item has; of more with that path the one with its query too, and
    ``None`` unless it is one. ``None`` as well when no declared screen serves the request.
    """
    served: _ServedScreen | None = _served_screen()
    while served is not None:
        path: str | None = _if_any(served.path)
        leading: Sequence[int] = [
            index for index, links in enumerate(items) if any(link.path == path for link in links)
        ]
        if len(leading) == 1:
            return leading[0]

        if leading:
            endpoint: Endpoint | None = _if_any(served.endpoint)
            if endpoint is None:
                return None

            shown = Link.to(endpoint, f"{path}?{urlencode(endpoint.query, doseq=True)}")
            exact: Sequence[int] = [
                index
                for index in leading
                if any(
                    link.path == path and link.query(shown.own) == shown.query(link.own)
                    for link in items[index]
                )
            ]
            return exact[0] if len(exact) == 1 else None

        served = _if_any(served.parent)

    return None


def parent_screen() -> Endpoint:
    """The address of the parent of the screen being served (internal).

    Raises
    ------
    MarkupError
        When no declared screen is served, or it has no parent.
    HTTPException
        ``404`` when the request has a value no address of the parent holds, such as ``..`` in the
        path: one made by hand, which names nothing.
    """
    served: _ServedScreen | None = _served_screen()
    if served is None:
        raise MarkupError(
            "There is no parent screen to lead back to, as no declared screen is being served: a "
            "fragment, an action and a handler of a Route are none, and the routing() middleware "
            "has to be there. Give the address, href="
        )

    parent: ParentScreen | None = served.screen.parent
    if parent is None:
        raise MarkupError(
            f"There is no parent screen to lead back to, as {_name_of(served.screen)} has none: "
            "declare it, @screen(path, parent=...), or give the address, href="
        )

    parameters: Parameters = parent.screen.parameters
    try:
        given: Mapping[str, Any] = parameters.derived(parent.names, served.arguments)
        return _endpoint(parent.screen, parameters.write(given))

    except MarkupError as exc:
        raise HTTPException(status_code=404) from exc


def checked_method(target: Handler | Endpoint, resolved: Resolved, method: str, /) -> None:
    """Refuse a ``method`` which the route ``target`` resolved to does not take (internal)."""
    methods: Sequence[str] | None = resolved.methods
    if methods is None or method in methods:
        return

    refused: str = (
        f"The route {resolved.address!r} takes {', '.join(methods) or 'no method'}, not {method!r}"
    )
    match _handler_of(target):
        case DeclaredHandler(method="get") as handler:
            raise MarkupError(
                f"{refused}: {handler!r} only shows something, a change is declared with @action"
            )

        case DeclaredHandler() as handler:
            raise MarkupError(
                f"{refused}: {handler!r} is a change, sent by a button or a form with the method "
                "it declares, Action(endpoint=...)"
            )

        case _:
            raise MarkupError(refused)


def _handler_of(target: Handler | Endpoint, /) -> Handler:
    return target.handler if isinstance(target, Endpoint) else target


def address_for(target: Address, method: str, /) -> str:
    """The address of ``target`` for a request of ``method``, refusing a route without it.

    Internal. As ``address``, and for a handler or an ``Endpoint`` whose route tells its methods,
    one of them has to be ``method``: a link or a ``hx-get`` of a ``POST`` only route would answer
    ``405``.

    Raises
    ------
    MarkupError
        As ``address`` does, or when the route takes no ``method``.
    """
    if isinstance(target, str):
        return target

    resolved: Resolved = resolve(target)
    checked_method(target, resolved, method)
    return resolved.address


def download_address(target: Address, /) -> CheckedDownload:
    """The address of a download: ``address_for`` a ``GET``, of this site or of a download source.

    Internal. The one rule of ``ui.download_button`` and of the ``Download`` of ``update``: the
    page saves what its own site sends, and what the origins of the ``DownloadSources`` of the
    context send - any other absolute address is refused, see ``checked_download``.

    Raises
    ------
    MarkupError
        As ``address_for`` does, or when the address is of another origin than the sources allow.
    """
    return checked_download(address_for(target, "get"))


def page_address(target: Handler | Endpoint, /) -> str:
    """The address of the page of ``target``, which the browser goes to with a ``GET`` (internal).

    The address of ``update(navigate=handler)``: as ``address``, and a route known to take no
    ``GET`` is refused, naming the handler - the browser would be answered ``405`` -, and so is a
    declared fragment or action, whatever its route takes.

    Raises
    ------
    MarkupError
        As ``address`` does, when the route takes no ``GET``, or for a declared handler which is no
        screen.
    """
    handler: Handler = _handler_of(target)
    if isinstance(handler, DeclaredHandler) and not isinstance(handler, ScreenHandler):
        raise MarkupError(
            f"{handler!r} is no page to navigate to: give the screen which "
            + (
                "shows it, place its content with update(view(...)), or save the file it sends "
                "with navigate=Download(endpoint=...)"
                if handler.method == "get"
                else "shows what changed; the action itself is sent by a button or a form, "
                "Action(endpoint=...)"
            )
        )

    resolved: Resolved = resolve(target)
    try:
        checked_method(target, resolved, "get")

    except MarkupError as exc:
        raise MarkupError(f"{_name_of(handler)} is no page to navigate to: {exc}") from exc

    return resolved.address


def address(target: Address, /) -> str:
    """The address a request is sent to - for a handler, the address of its route.

    A text is returned as it is. For a handler, or an ``Endpoint`` (a handler with the values of
    its path parameters and a query), the routes of the application serving the current request are
    searched for the one made with that very handler, and its path is written with the values of
    the path parameters, below the mount prefix of the application and the root path of the server,
    followed by the query. The result is an address from the root of the site, which works from any
    page. It can be given where an address of text is taken, such as ``Redirect`` or ``href``.
    Within an application with a ``Localization`` the query also holds the parameter of the
    language of the request when it is not the default one, unless the query of the ``Endpoint``
    sets it itself or a declared handler has a parameter of that name; a text is never changed.

    The application must use the ``routing()`` middleware. A handler routed more than once is found
    by the names of its path parameters, and by the mount which serves the current request; routed
    under a mount with path parameters of its own or a ``Host``, wrapped when routed, or by
    ``static_route``, it is not found. The routes are read when first needed, and again when the
    routes of the application itself change. A handler routed as a bound method (``obj.handle``) is
    found by the object and the method.

    Handlers are resolved while a request is served: the ``ui`` component functions resolve when
    called, so they are built inside the handler; a ``State`` value such as ``NavItem`` or
    ``Action`` keeps the handler and resolves it only when a component writes it.

    Parameters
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
        one, is mounted with path parameters, or the application has no ``routing()`` middleware;
        when the values of the path parameters lead a browser elsewhere (a path which starts with
        ``//``, a segment ``.`` or ``..``), or are read by the route as others; or when a declared
        handler does not read the address of an ``Endpoint`` written by hand.
    """
    match target:
        case str():
            return target

        case _:
            return resolve(target).address
