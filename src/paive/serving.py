from collections.abc import Mapping
from typing import Any

from starlette.requests import Request
from starlette.responses import Response

from paive._assets import (
    CSS,
    JS,
    MAIN_CSS,
    MAIN_JS,
    main_css_src,
    main_js_src,
    no_store,
    shared_routes,
    static_route,
    static_version,
)
from paive._bodies import (
    MultipartForm,
    UploadedFile,
    read_body,
    read_form,
    read_form_values,
    read_multipart,
)
from paive._errors import error_handlers, error_response, refusal, server_error
from paive._streams import STREAM_END, ServerEvent, event_stream_response
from paive.markup import Document, InlineSources, Node, document_response, html_response

__all__ = (
    "CSS",
    "JS",
    "MAIN_CSS",
    "MAIN_JS",
    "STREAM_END",
    "MultipartForm",
    "ServerEvent",
    "UploadedFile",
    "error_handlers",
    "error_response",
    "event_stream_response",
    "fragment_response",
    "main_css_src",
    "main_js_src",
    "mount_base",
    "mount_base_of",
    "no_store",
    "page_policy",
    "page_response",
    "read_body",
    "read_form",
    "read_form_values",
    "read_multipart",
    "refusal",
    "server_error",
    "shared_routes",
    "static_route",
    "static_version",
)


def _policy(sources: InlineSources, /) -> str:
    scripts: str = " ".join(("'self'", *sources.scripts))
    styles: str = " ".join(("'self'", *sources.styles))
    return (
        f"default-src 'none'; script-src {scripts}; style-src {styles}; "
        "img-src 'self' https: data:; font-src 'self'; connect-src 'self'; form-action 'self'; "
        "base-uri 'none'; frame-ancestors 'none'"
    )


def page_policy(page: Document, /) -> str:
    """The content security policy of a page: inline code only by the hash of what it holds.

    The sources come from the document itself, so nothing is listed by hand and nothing which is
    not in the page is allowed. The main script and stylesheet are linked, hence ``'self'``.
    """
    return _policy(page.inline_sources())


def page_response(page: Document, /, *, status_code: int = 200) -> Response:
    """Answer with a whole page, under the content security policy of the library.

    The page is rendered completely first, so a failure is an error and never a half page.
    """
    response: Response = document_response(
        page,
        policy=_policy,
        status_code=status_code,
        headers={"Referrer-Policy": "no-referrer"},
    )
    return no_store(response)


def fragment_response(fragment: Node, /, *, status_code: int = 200) -> Response:
    """Answer with a fragment for htmx to place in a page. Never cached - it may carry secrets."""
    return html_response(fragment, status_code=status_code)


def mount_base_of(scope: Mapping[str, Any], /) -> str:
    """Path prefix an application is mounted at, with a trailing slash - ``/app/auth/``."""
    return str(scope.get("root_path", "")).rstrip("/") + "/"


def mount_base(request: Request) -> str:
    """Path prefix a router is mounted at, with a trailing slash - ``/app/auth/``."""
    return mount_base_of(request.scope)
