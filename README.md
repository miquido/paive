# 🧩 paive

[![PyPI](https://img.shields.io/pypi/v/paive)](https://pypi.org/project/paive/)
![Python Version](https://img.shields.io/badge/Python-3.15+-blue)
![License](https://img.shields.io/badge/License-MIT%20AND%200BSD%20AND%20OFL--1.1-green)
[![Docs](https://img.shields.io/badge/Documentation-yellow)](https://miquido.github.io/paive/)

An opinionated library for server-rendered frontends: pages and fragments written in Python, htmx 4
for interactivity, on [Haiway](https://github.com/miquido/haiway) and Starlette.

Pages are built from typed, immutable values, styles live next to the markup they style, and the
content security policy of every page is derived from the page itself.

## ✨ Why paive

- **Ready-made pieces**: the `ui` namespace of components - layout and containers, text and icons,
    lists and navigation, forms with live validation, tables, tabs, menus, dialogs and sheets,
    toasts, paging, Markdown, JSON, chat, charts, graphs and waterfalls - with no handlers in the
    markup.
- **Views and updates**: `@view` gives a function an element id of its own, and `update(...)`
    answers by replacing, removing or adding to the elements of those ids wherever they are in the
    page, moving on to another page, or announcing a change which a `ui.region(refresh=...)`
    refreshes itself on. Application code writes no element id and no swap.
- **No templates**: HTML is written only through the typed `paive.markup` library. Text is escaped,
    URLs and attributes are validated, and inline handlers do not exist (inline scripts and styles
    are allowed only by the hash of their body).
- **Styles in code**: `htmx.style(...)` defines CSS in Python, becomes a generated `pv-<hash>` class
    and is served in the one stylesheet of the library. Design tokens are `--pv-*` variables set
    through `Branding`, which also holds the favicon and the logo (`ui.logo`).
- **Hash-based CSP**: inline scripts and styles are allowed by the hash of their body, never by
    `'unsafe-inline'`.
- **htmx 4, vendored and typed**: htmx ships inside the package and its attributes, triggers and
    swaps are typed.
- **Built on Haiway and Starlette**: nothing else to install, no new runtime to learn.

## 🖥️ Install

```bash
pip install paive
```

or

```bash
uv add paive
```

An application also needs an ASGI server to run on, for example `pip install uvicorn`.

## ✅ Requirements

- **Python 3.15 or newer, the GIL build.** haiway's native extension does not load on the
    free-threaded interpreter (`3.15t`)
- **A current browser:** Chrome and Edge 135, Firefox 144, Safari 26.2 (macOS, also on Sonoma and
    Sequoia, and iOS and iPadOS 26.2) or newer. The floor is set by invoker commands (`command` and
    `commandfor`), which the dialogs and menus use and for which there is no fallback; everything
    else paive relies on - the Popover API, `<dialog>`, `:has()`, `:focus-visible` - is older

## 🚀 Quick start

A page, an update of it and the shared assets, served as one Starlette application:

```python
from haiway.starlette import ServerContext
from starlette.responses import Response

from paive import (
    Action,
    Branding,
    Child,
    LightDark,
    Node,
    application,
    declared,
    fragment,
    page,
    screen,
    ui,
    update,
    view,
)


@view
def greeting(*content: Child) -> Node:
    return ui.section(*content, title="Greeting")


@screen("/")
async def home() -> Response:
    return page(
        "Hello",
        ui.header_bar("Hello", description="A page and its updates, written in Python"),
        ui.card(
            greeting(ui.text("Nothing loaded yet.", tone="muted")),
            ui.button("Greet", Action(endpoint=greet)),
        ),
    )


@fragment("/greet")
async def greet() -> Response:
    return update(greeting(ui.message("Hello from the server.", tone="success")))


# a green accent: the fill of a primary button and its hover, the accent as a text, its tint
# and the focus ring
BRANDING = Branding(
    variables={
        "--pv-accent": "#15803d",
        "--pv-accent-hover": "#166534",
        "--pv-accent-fg": LightDark(light="#166534", dark="#4ade80"),
        "--pv-accent-soft": LightDark(light="#dcfce7", dark="rgb(21 128 61 / 0.2)"),
        "--pv-focus": LightDark(light="#166534", dark="#4ade80"),
    }
)

app = application(ServerContext(BRANDING), routes=declared(home, greet))
```

Save it as `app.py` and run it with `uvicorn app:app`.

![The quick start page after a click on Greet](https://raw.githubusercontent.com/miquido/paive/main/docs/assets/quick-start.png)

- `Branding` and `Styles` are state of the context, and both are optional: `Branding` overrides
    design tokens, `Styles` holds the application's own styles. `paive.application` serves the two
    assets every page loads under `assets/`: `paive.css` (font faces, tokens, base styles, the
    styles of every component and the application's own) and `paive.js` (htmx, its `hx-sse`
    extension and the client script, shipped built: no Node or JavaScript tooling is needed), and
    the bundled Fira Sans and Fira Code fonts. It serves them at the root only: a router mounted
    below it which serves pages includes `shared_routes()` itself
- `ui` is the namespace of every component (`ui.card`, `ui.button`, `ui.field`...), see
    [Components](https://miquido.github.io/paive/components/); `Action` says what a button or form
    asks the server for. `@view` gives the function `greeting` an element id of its own, and
    `update` answers by replacing the element of each id it is given, wherever it is in the page:
    the `section` which the answer of `/greet` returns replaces the `section` of the page, and the
    button, which asked, is left as it is. Application code writes no element id and no swap; see
    [Answering with `update`](https://miquido.github.io/paive/frontend/#answering-with-update)
- `@screen` declares a page and `@fragment` what a page asks for, each with its path; `@action`
    declares a change, such as a form which is saved. `declared` makes their routes, and a handler
    stands for its address: `Action(endpoint=greet)` asks for `/greet`, under any mount point. See
    [Screens](https://miquido.github.io/paive/screens/); a plain Starlette `Route` works beside them
- `page(title, *content)` answers with a whole page: the head, a `main` holding the content, then a
    toast region, under the content security policy derived from it. `update` answers a request of
    htmx
- Lower level, for what no component or `update` covers: `htmx.*` markup from `paive.markup`, and
    `fragment_response` for a handler which places the answer itself
    (`Action(target=..., swap=...)`)

## 🧭 Stability

paive is `0.x` and alpha: the public API may change between minor versions. Every change of a public
name - anything exported by a package, a design token, an event, the address of an asset - is
recorded in the [changelog](https://github.com/miquido/paive/blob/main/CHANGELOG.md).

## 📚 Documentation

Read the [paive documentation](https://miquido.github.io/paive/) for the full picture:

- [Overview](https://miquido.github.io/paive/): what paive is, how to run it and a complete page.
- [Components](https://miquido.github.io/paive/components/): the `ui` namespace by area, with
    accessibility notes and endpoint contracts.
- [Screens](https://miquido.github.io/paive/screens/): declaring pages, fragments and actions with
    their typed addresses and forms.
- [Pages, Serving and Styling](https://miquido.github.io/paive/frontend/): answering with `update`,
    addresses, page helpers, `Branding` and design tokens, styles in code, serving, telemetry and
    the content security policy, and last the lower level with the hooks of the client script.
- [HTML Markup Library](https://miquido.github.io/paive/markup/): the `paive.markup` API, everything
    it refuses and why, and how it is generated and tested.
- [Recipes](https://miquido.github.io/paive/recipes/): common problems and the preferred paive
    solution, as complete examples.
- [API reference](https://miquido.github.io/paive/reference/paive/): every exported name, with its
    signature and docstring.
- [Changelog](https://miquido.github.io/paive/changelog/): what each release changed.
- [Examples](https://github.com/miquido/paive/tree/main/examples): runnable applications - the quick
    start and a showcase using every component (`make examples` in a clone runs the showcase only).

## 🤖 Coding agents

The repository ships an [Agent Skill](https://agentskills.io) teaching coding agents how to write
paive code - its patterns, APIs and gotchas, verified against the library - and
[`llms.txt`](https://github.com/miquido/paive/blob/main/llms.txt), a usage guide for LLMs. Copy
[`skills/paive`](https://github.com/miquido/paive/tree/main/skills/paive) into the skills directory
of your agent (for example `.claude/skills/paive` in your project) to make it available.

## 👷 Development

Python 3.15 or newer and [uv](https://docs.astral.sh/uv/) are needed. Node.js is needed too, for
[Biome](https://biomejs.dev), which checks the JavaScript of the library, and for esbuild, which
bundles the client script (`client/`) into `src/paive/paive.min.js` (`make assets`), which is served
as `assets/paive.js`. Applications using paive need neither: the built script ships in the package.

```bash
make venv         # prepare the environment (uv, .env, npm ci)
make format       # format Python and JavaScript
make lint         # Ruff, Bandit, Pyright and Biome
make test         # run the tests with coverage
make docs-server  # serve the documentation locally
```

## License

paive is released under the MIT License, Copyright (c) 2026 Miquido. It bundles two third-party
components, which keep their own licences:

- [htmx](https://htmx.org), under the 0BSD licence (`src/paive/htmx.LICENSE`)
- Fira Sans and Fira Code, under the SIL Open Font License 1.1 (the text of each family ships next
    to the font files in `src/paive/fonts/`)

The licence expression of the package is `MIT AND 0BSD AND OFL-1.1`. See
[LICENSE](https://github.com/miquido/paive/blob/main/LICENSE).
