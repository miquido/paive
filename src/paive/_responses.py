from collections.abc import Mapping, Sequence
from typing import Any

from starlette.requests import Request
from starlette.responses import Response

from paive._context import state_of
from paive._download_sources import DownloadSources
from paive._media_sources import MediaSources
from paive.markup import Document, InlineSources, Node, document_response, html_response

__all__ = (
    "fragment_response",
    "mount_base",
    "mount_base_of",
    "page_policy",
    "page_response",
)


def _policy(sources: InlineSources, /) -> str:
    scripts: str = " ".join(("'self'", *sources.scripts))
    styles: str = " ".join(("'self'", *sources.styles))
    # the files of other origins are saved through a hidden frame, which `default-src` blocks
    origins: Sequence[str] = state_of(DownloadSources).origins
    frames: str = f"frame-src {' '.join(origins)}; " if origins else ""
    media: str = " ".join(("'self'", *state_of(MediaSources).origins))
    return (
        f"default-src 'none'; script-src {scripts}; style-src {styles}; "
        f"img-src 'self' https: data:; font-src 'self'; media-src {media}; connect-src 'self'; "
        f"{frames}form-action 'self'; base-uri 'none'; frame-ancestors 'none'"
    )


def page_policy(page: Document, /) -> str:
    """The content security policy of a page: inline code only by the hash of what it holds.

    The sources come from the document itself, so nothing is listed by hand and nothing which is
    not in the page is allowed. The main script and stylesheet are linked, hence ``'self'``.

    It reads the ``DownloadSources`` of the context: with origins listed there the policy has a
    ``frame-src`` of exactly those origins, which the page needs to save a file of another origin
    through a hidden frame, and without any it has no ``frame-src`` and frames are blocked. It reads
    the ``MediaSources`` too: ``media-src`` is ``'self'`` and the origins listed there. Call it in
    the context the page is answered in.

    The whole page is rendered to find its inline code (``Document.inline_sources``), so writing
    the page as well renders it twice; ``page_response`` renders it once.
    """
    return _policy(page.inline_sources())


def page_response(page: Document, /, *, status_code: int = 200) -> Response:
    """Answer with a whole page, under the content security policy of the library.

    The page is rendered completely first, so a failure is an error and never a half page.
    """
    return document_response(
        page,
        policy=_policy,
        status_code=status_code,
        headers={"Referrer-Policy": "no-referrer", "Cache-Control": "no-store"},
    )


def fragment_response(fragment: Node, /, *, status_code: int = 200) -> Response:
    """Answer with a fragment for htmx to place in a page. Never cached - it may carry secrets."""
    return html_response(fragment, status_code=status_code)


def mount_base_of(scope: Mapping[str, Any], /) -> str:
    """Path prefix an application is mounted at, with a trailing slash - ``/app/auth/``."""
    return str(scope.get("root_path", "")).rstrip("/") + "/"


def mount_base(request: Request) -> str:
    """Path prefix a router is mounted at, with a trailing slash - ``/app/auth/``."""
    return mount_base_of(request.scope)
