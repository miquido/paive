from collections.abc import Iterable, Mapping, Sequence
from http import HTTPStatus
from typing import Any

from haiway.starlette import ServerContext
from haiway.starlette.application import application as haiway_application
from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.routing import BaseRoute

from paive._assets import shared_routes
from paive._errors import ExceptionHandler, error_handlers, server_error
from paive._localization import (
    Localization,
    LocalizationMiddleware,
    localization_middleware,
    localized_handler,
)
from paive._origin import SameOrigin, SameOriginMiddleware, same_origin
from paive._routing import RoutingMiddleware, index_routes, routing

__all__ = ("application",)


def application(
    context: ServerContext | None = None,
    /,
    *,
    routes: Sequence[BaseRoute] = (),
    middleware: Iterable[Middleware] = (),
    origin_check: SameOrigin | None = same_origin(),  # noqa: B008 - read-only, see SameOrigin
    exception_handler: ExceptionHandler | None = None,
    localization: Localization | None = None,
    **extra: Any,
) -> Starlette:
    """A Starlette application made for paive: Haiway's application with the parts paive needs.

    It is ``haiway.starlette.application`` with these added, so that none of them is forgotten:

    - the routes of the shared assets (``shared_routes``), after the ``routes`` given;
    - with ``localization``, the ``localization_middleware()`` middleware, first of all: it
      chooses the language of each request and puts its ``Texts``, ``Formats`` and content into
      the context, which the middleware and the handlers after it, the origin check included,
      then see. The ``500`` page is above the middleware: the ``exception_handler`` chooses the
      language itself, so that it is in it too;
    - the ``routing()`` middleware, which lets a handler be used as an address;
    - the ``same_origin`` middleware, which refuses a request changing something that came from
      another site (see ``origin_check``), then the ``middleware`` given;
    - the answers to a failed request of paive (``error_handlers`` as ``exception_handlers``,
      ``server_error`` as ``exception_handler``): an error page or a toast, in the ``Texts`` of
      the context.

    Everything else is Haiway's, and Starlette's: the context is entered for each request, the
    middleware run within it, and ``extra`` (``debug``, ``max_body_size`` and the rest) is given to
    ``Starlette`` unchanged. The one difference from Haiway is ``debug``, which is ``False`` unless
    given: while it is on Starlette answers an unhandled failure with its own debugging response,
    which shows the traceback, not with ``server_error``, and Haiway turns it on by default.
    ``lifespan`` is Haiway's, to enter the context: it cannot be given - put what must start and
    stop with the server (connections, pools) into the ``ServerContext``.

    Parameters
    ----------
    context : ServerContext | None
        Declaration of the request context, as in Haiway. Put the ``Texts`` and the ``Branding``
        of the application there. With ``localization`` the ``Texts`` and the ``Formats`` of each
        request come from the language chosen for it, and override those given here.
    routes : Sequence[BaseRoute]
        The routes of the application. Not those of ``shared_routes``: they are added.
    middleware : Iterable[Middleware]
        The middleware of the application, after the ones above; each runs within the context of
        its request. Not ``routing()``: it is added.
    origin_check : SameOrigin | None
        The check of the origin of a request, ``same_origin()`` by default; give
        ``same_origin(trusted_origins=(...))`` to let other sites change something, or ``None``
        to leave it out, for an application which checks the origin of a request itself or sits
        behind something which does. It is added before the ``middleware`` given, which must not
        hold one.
    exception_handler : Callable[[Request, Exception], Awaitable[Response] | Response] | None
        The answer to a failure nothing handled; ``server_error`` when not given. With
        ``localization`` it is run in the language of the request.
    localization : Localization | None
        The languages of the application, see ``Localization``; ``None`` for an application in
        one language. Not ``localization_middleware()``: the middleware is added.
    **extra : Any
        Given to ``Starlette``, but not ``lifespan``. The ``exception_handlers`` are merged with
        ``error_handlers``, the ones of the application winning - except those of ``Exception``
        and ``500``, which are refused: use ``exception_handler``. ``debug`` is ``False`` unless
        given.

    Returns
    -------
    Starlette
        The application.

    Raises
    ------
    ValueError
        When ``origin_check`` is not a ``SameOrigin`` or ``None``, when ``routes`` or
        ``middleware`` hold what the application adds itself (including a ``same_origin`` or a
        ``localization_middleware()``) or a declared handler given to a ``Route``, when
        ``exception_handlers`` hold ``Exception`` or ``500``, or when
        ``lifespan`` is given.

    Examples
    --------
    >>> app = application(
    ...     ServerContext(Texts(), Branding()),
    ...     routes=[Route("/", home)],
    ...     debug=False,
    ... )
    """
    if "lifespan" in extra:
        raise ValueError(
            "The lifespan of the application is the one of its context: put what must start and "
            "stop with the server into the ServerContext"
        )

    if origin_check is not None and not isinstance(origin_check, SameOrigin):  # pyright: ignore[reportUnnecessaryIsInstance]
        # a security control: refused also where no type checker is
        raise ValueError("origin_check has to be same_origin(...) or None")

    middleware = tuple(middleware)
    if any(item.cls is SameOriginMiddleware for item in middleware):
        raise ValueError(
            "The application adds the same_origin() middleware itself: remove it from middleware, "
            "and give it as origin_check= to set its trusted origins"
        )

    if any(item.cls is RoutingMiddleware for item in middleware):
        raise ValueError(
            "The application adds the routing() middleware itself: remove it from middleware"
        )

    if any(item.cls is LocalizationMiddleware for item in middleware):
        raise ValueError(
            "The application adds the localization_middleware() itself: remove it from "
            "middleware, and give the Localization as localization="
        )

    shared: Mapping[str, BaseRoute] = {
        path: route for route in shared_routes() if (path := getattr(route, "path", None))
    }
    duplicates: Sequence[str] = sorted(
        path for route in routes if (path := getattr(route, "path", None)) in shared
    )
    if duplicates:
        raise ValueError(
            f"The application adds the routes of shared_routes() itself, {duplicates[0]!r} is "
            "given too: remove them from routes"
        )

    # refuses here what the index of the routes refuses, not at the first address
    index_routes(routes)

    own: Mapping[Any, Any] = extra.pop("exception_handlers", None) or {}
    if Exception in own or HTTPStatus.INTERNAL_SERVER_ERROR in own:
        raise ValueError(
            "The framework installs a handler of Exception or 500 above the context of the "
            "request: give it as exception_handler= instead"
        )

    handlers: Mapping[Any, Any] = {**error_handlers(), **own}
    handler = exception_handler or server_error
    if localization is not None:
        # the answer is written above the middleware, so it chooses the language itself
        handler = localized_handler(localization, handler)

    return haiway_application(
        context,
        routes=(*routes, *shared.values()),
        middleware=(
            *((localization_middleware(localization),) if localization is not None else ()),
            routing(),
            *((origin_check,) if origin_check is not None else ()),
            *middleware,
        ),
        exception_handler=handler,
        exception_handlers=handlers,
        **{"debug": False, **extra},
    )
