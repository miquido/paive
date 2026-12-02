import re
from collections.abc import Mapping
from http import HTTPStatus
from typing import Any, Final

from starlette.exceptions import HTTPException
from starlette.requests import Request
from starlette.responses import PlainTextResponse, Response

from paive._assets import _NOSNIFF, no_store
from paive._context import state_of
from paive.components import ui
from paive.markup import htmx
from paive.texts import ErrorText, Texts

__all__ = (
    "error_handlers",
    "error_response",
    "refusal",
    "server_error",
)

# answered without a body, whatever the exception says
_BODILESS: Final = frozenset({HTTPStatus.NO_CONTENT, HTTPStatus.NOT_MODIFIED})
_FIRST_ERROR: Final = 400
_FIRST_SERVER_ERROR: Final = 500
_LAST_ERROR: Final = 599
# the ``HX-Target`` header of a request which replaces the body
_BODY_TARGET: Final = re.compile(r"body(?:#.*)?")


def refusal(text: str, /, *, status_code: int) -> Response:
    """The answer to a request of htmx which was refused and has no place in the page to say so.

    htmx 4 swaps an error response like any other, so an empty body would wipe the target (the
    table of a bulk action, the form being typed in). The answer is an error toast with
    ``HX-Reswap: none``: nothing is swapped, and the toast is moved out of band into the toast
    region of the page. Never cached.

    Parameters
    ----------
    text : str
        What the toast says.
    status_code : int
        The status of the response, the one of the failure - ``404``, ``413``.

    Returns
    -------
    Response
        The response to return from a handler.
    """
    response: Response = htmx.respond(
        ui.toast(text, tone="error"), status_code=status_code, reswap="none"
    )
    response.headers.update(_NOSNIFF)
    return response


def _wording(status_code: int, errors: ErrorText, /) -> tuple[str, str]:
    # the title and the message of a failure
    match status_code:
        case 403:
            return errors.forbidden_title, errors.forbidden_message

        case 404:
            return errors.not_found_title, errors.not_found_message

        case 405:
            return errors.method_not_allowed_title, errors.method_not_allowed_message

        case 413:
            return errors.too_large_title, errors.too_large_message

        case _ if status_code < _FIRST_SERVER_ERROR:
            return errors.client_error_title, errors.client_error_message

        case _:
            return errors.server_error_title, errors.server_error_message


def _whole_page(request: Request, /) -> bool:
    # a request of htmx replaces a part of a page, unless it is boosted or replaces the body. htmx
    # says "full" also of a request whose ``hx-select`` picks a part of the answer for any
    # target, so the target decides: ``HX-Target`` is the tag name of it with ``#id`` when it has
    # one - ``body`` or ``body#main`` for the body
    headers = request.headers
    return (
        headers.get("hx-request") != "true"
        or headers.get("hx-boosted") == "true"
        or (
            headers.get("hx-request-type") == "full"
            and _BODY_TARGET.fullmatch(headers.get("hx-target", "")) is not None
        )
    )


def error_response(request: Request, status_code: int, /, *, text: str | None = None) -> Response:
    """The answer to a request which failed, in the shape the request can take.

    A request which is not made by htmx, a boosted one (``HX-Boosted: true``) and one which
    replaces the body (``HX-Request-Type: full`` with ``HX-Target`` of ``body``, or ``body#<id>``)
    is answered with an error page: ``page`` with the
    title of the failure as its heading, the message and a link to the start of the application
    (the mount base of the request). Any other request of htmx - a partial one, also one which only
    selects a part of the answer with ``hx-select`` - is answered with ``refusal``: a toast,
    nothing is swapped, as a page would be placed into the element it asked to update.
    Both carry ``status_code`` and are never cached.

    The words are the ``errors`` of the ``Texts`` of the context, see ``ErrorText``: ``403``,
    ``404``, ``405`` and ``413`` have their own, any other ``4xx`` the ones of a client error, and
    ``5xx`` the ones of a server error.

    Parameters
    ----------
    request : Request
        The request which failed.
    status_code : int
        The status of the response, ``400`` to ``599``.
    text : str | None
        What the message says, for the failure at hand ("The title is too long."); the message of
        the ``ErrorText`` for the status when not given.

    Returns
    -------
    Response
        The error page or the toast.

    Raises
    ------
    ValueError
        When ``status_code`` is not an error status.
    """
    if not _FIRST_ERROR <= status_code <= _LAST_ERROR:
        raise ValueError(f"{status_code} is not the status of an error")

    errors: ErrorText = state_of(Texts).errors
    title, message = _wording(status_code, errors)
    if not _whole_page(request):
        return refusal(text or message, status_code=status_code)

    # these two import what imports this module (``serving`` is built from it)
    from paive.pages import page
    from paive.serving import mount_base

    return page(
        request,
        title,
        ui.vstack(
            ui.header_bar(title, description=text or message),
            ui.link(errors.home_label, href=mount_base(request)),
        ),
        lang=errors.lang,
        status_code=status_code,
    )


async def _http_exception(request: Request, exc: Exception) -> Response:
    if not isinstance(exc, HTTPException):  # only given to the handler of ``HTTPException``
        raise exc

    if exc.status_code in _BODILESS or exc.status_code < _FIRST_ERROR:
        # a status which has no body, or none which is an error
        return Response(status_code=exc.status_code, headers=exc.headers)

    response: Response = error_response(request, exc.status_code)
    if exc.headers:
        # what the exception adds, such as ``Allow`` of a ``405``
        response.headers.update(exc.headers)

    return response


def error_handlers() -> Mapping[Any, Any]:
    """The exception handlers which answer with ``error_response``, for ``exception_handlers``.

    One for ``starlette.exceptions.HTTPException``, which is what the router raises for ``404``
    and ``405``, the readers of a body for ``400`` (another content type, a malformed multipart
    body), Starlette for ``413`` when a body is above the ``max_body_size`` of the route, and what
    a handler raises with ``raise HTTPException(status_code=...)``. It answers
    ``error_response(request, exc.status_code)`` - the detail of the exception is not shown -
    keeping the headers of the exception (``Allow`` of a ``405``). A status without a body
    (``204``, ``304``) is answered without one.

    Give them as ``exception_handlers`` to ``Starlette``; ``application`` does. Do not register
    ``Exception`` or ``500`` there: the framework would install such a handler above the context
    of the request - use ``server_error`` for that, as the ``exception_handler`` of the
    application.

    Returns
    -------
    Mapping[Any, Any]
        The handler by the exception class, to be merged with those of the application.
    """
    return {HTTPException: _http_exception}


async def server_error(request: Request, exc: Exception) -> Response:
    """The answer to a failure nothing handled, for the ``exception_handler`` of the application.

    It answers ``error_response(request, 500)``: an error page or a toast, never the exception or
    its trace. Should the answer itself fail - the page cannot be written, the texts of the context
    are broken - the answer is a plain text ``500``, so a failure of the error page never hides the
    failure it was written for. The exception is raised again by the server after the response is
    sent, which is where it is reported.

    The application of Haiway keeps the debugging response of Starlette in place of this one while
    ``debug`` is on, which is the default unless the interpreter runs optimized; give
    ``debug=False`` to the application for this answer.

    Parameters
    ----------
    request : Request
        The request which failed.
    exc : Exception
        The failure; not shown.

    Returns
    -------
    Response
        The error page or toast, or the plain text response.
    """
    try:
        return error_response(request, HTTPStatus.INTERNAL_SERVER_ERROR)

    except Exception:
        return no_store(
            PlainTextResponse(
                HTTPStatus.INTERNAL_SERVER_ERROR.phrase,
                status_code=HTTPStatus.INTERNAL_SERVER_ERROR,
            )
        )
