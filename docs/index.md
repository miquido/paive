# paive

An opinionated library for server-rendered frontends: pages and fragments written in Python, htmx 4
for interactivity, on [haiway](https://github.com/miquido/haiway) and Starlette.

- **No templates.** HTML is written with `paive.markup`, a strict, typed, immutable DSL. Text is
    escaped, URLs and attributes are validated, and inline handlers do not exist (inline scripts and
    styles are allowed only by the hash of their body)
- **Styles in code.** `htmx.style(...)` defines CSS next to the markup it styles, and the
    application serves its declared styles in the one stylesheet of the library
- **Hash-based CSP.** The content security policy of a page is derived from the page: inline scripts
    and styles are allowed by the hash of their body, never by `'unsafe-inline'`
- **Ready-made pieces.** Design tokens with `Branding` and the `ui` namespace of components - layout
    and containers, text and icons, lists and navigation, forms with live validation, tables, tabs,
    menus, dialogs and sheets, toasts, paging, Markdown, JSON, chat, charts, graphs and waterfalls -
    all working with htmx and no handlers in the markup

## Installation

paive is published on PyPI:

```bash
pip install paive
```

or

```bash
uv add paive
```

It depends only on `haiway` and `starlette`. An application also needs an ASGI server to run on, for
example `pip install uvicorn`.

## Requirements

- **Python 3.15 or newer, the GIL build.** haiway's native extension does not load on the
    free-threaded interpreter (`3.15t`)
- **A current browser:** Chrome and Edge 135, Firefox 144, Safari 26.2 (macOS, also on Sonoma and
    Sequoia, and iOS and iPadOS 26.2) or newer. The floor is set by invoker commands (`command` and
    `commandfor`), which the dialogs and menus use and for which there is no fallback; everything
    else paive relies on - the Popover API, `<dialog>`, `:has()`, `:focus-visible` - is older

## A Page

A page and a fragment, served as one application with the shared assets:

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

Save it as `app.py` and run it with an ASGI server:

```bash
uvicorn app:app
```

![The quick start page after a click on Greet](assets/quick-start.png)

- `Branding` and `Styles` are state of the context, and both are optional: `Branding` overrides
    design tokens, `Styles` holds the application's own styles. `paive.application` serves the two
    assets every page loads under `assets/`: `paive.css` (font faces, tokens, base styles, the
    styles of every component and the application's own) and `paive.js` (htmx, its `hx-sse`
    extension and the client script, shipped built: no Node or JavaScript tooling is needed), and
    the bundled Fira Sans and Fira Code fonts. It serves them at the root only: a router mounted
    below it which serves pages includes `shared_routes()` itself
- `ui` is the namespace of every component (`ui.card`, `ui.button`, `ui.field`...), see
    [Components](components.md); `Action` says what a button or form asks the server for. `@view`
    gives the function `greeting` an element id of its own, and `update` answers by replacing the
    element of each id it is given, wherever it is in the page: the `section` which the answer of
    `/greet` returns replaces the `section` of the page, and the button, which asked, is left as it
    is. Application code writes no element id and no swap; see
    [Answering with `update`](frontend.md#answering-with-update)
- `@screen` declares a page and `@fragment` what a page asks for, each with its path; `@action`
    declares a change, such as a form which is saved. `declared` makes their routes, and a handler
    stands for its address: `Action(endpoint=greet)` asks for `/greet`, under any mount point. See
    [Screens](screens.md); a plain Starlette `Route` works beside them
- `paive.application` wires what this needs (`routing()`), and adds the
    [cross-origin protection](frontend.md#cross-origin-protection) of requests which change
    something and the [error pages and toasts](frontend.md#error-pages-and-toasts); it is Haiway's
    application with these added, see [Application](frontend.md#application)
- `page(title, *content)` answers with a whole page: the head, a `main` holding the content, then a
    toast region, under the content security policy derived from it. `update` answers a request of
    htmx; `fragment_response` is the lower-level way, for a handler which places the answer itself
    (`Action(target=..., swap=...)`)

## Stability

paive is `0.x` and alpha: the public API may change between minor versions. Every change of a public
name - anything exported by a package, a design token, an event, the address of an asset - is
recorded in the [changelog](changelog.md).

## Guides

- [HTML Markup Library](markup.md): the `paive.markup` API, everything it refuses and why, how the
    element tables are generated and how it is tested
- [Components](components.md): the `ui` namespace by area, with what each component does for
    accessibility, what the application supplies and the endpoint contracts
- [Screens](screens.md): declaring pages, fragments and actions with their typed addresses and forms
- [Pages, Serving and Styling](frontend.md): `Branding` and design tokens, styles in code, the hooks
    of the client script, page helpers, serving, the [application](frontend.md#application) with its
    [cross-origin protection](frontend.md#cross-origin-protection) and
    [error pages](frontend.md#error-pages-and-toasts), [telemetry](frontend.md#telemetry), the
    content security policy and the `pv:ready` and `pv:release` events
- [Localization](localization.md): several languages in one application - the `Localization` of
    `paive.application`, how a request chooses its language, what is in it and how addresses keep it
- [Recipes](recipes.md): common problems and the preferred paive solution, as complete examples
- [API reference](reference/paive.md): every exported name, with its signature and docstring
- [Changelog](changelog.md): what each release changed
- [Examples](https://github.com/miquido/paive/tree/main/examples): runnable applications - the quick
    start and a showcase using every component (`make examples` in a clone runs the showcase only)

## Coding agents

The repository ships an [Agent Skill](https://agentskills.io) teaching coding agents how to write
paive code, and [`llms.txt`](https://github.com/miquido/paive/blob/main/llms.txt), a usage guide for
LLMs. Both describe the public API: see
[`skills/paive`](https://github.com/miquido/paive/tree/main/skills/paive).
