"""What the modules of the application share and which names no handler: the leaf of the imports."""

from starlette.responses import Response

from paive import static_version, ui
from paive.markup import htmx

# The application's own style: declared in `Styles` by `views`, applied with `css=`.
MUTED_NOTE = htmx.style(color="var(--pv-muted)", font_style="italic")

# A fixed asset, served by `static_route` and linked with a version so it is cached for good.
FAVICON = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16">'
    '<rect width="16" height="16" rx="3" fill="#2264d7"/>'
    '<path d="M4 8.5l3 3 5-6" fill="none" stroke="#fff" stroke-width="2"/></svg>'
)
FAVICON_PATH = f"favicon.svg?v={static_version(FAVICON)}"  # below the base, like a static file


def refusal(text: str, status_code: int) -> Response:
    """The answer to a request which was refused and has no place in the page to say so.

    htmx 4 swaps an error response like any other, so an empty body would wipe the target (the
    table of a bulk action, the form being typed in): the refusal is a toast, and nothing is
    swapped.
    """
    return htmx.respond(ui.toast(text, tone="error"), status_code=status_code, reswap="none")
