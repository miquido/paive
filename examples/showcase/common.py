"""What the modules of the application share and which names no handler: the leaf of the imports."""

from os import environ

from paive import static_version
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

# The origin the showcase saves files from besides its own site, as `DownloadSources` lists it: the
# same server under another name (`localhost` where the pages are at `127.0.0.1`), which stands for
# a file server of its own. `make examples` serves on port 8000; the browser tests set the variable
# for the port they use.
FILES_ORIGIN = environ.get("SHOWCASE_FILES_ORIGIN", "http://localhost:8000")
