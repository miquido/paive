# Pages - the head, events and refreshing

`paive.pages` has what every page needs. Import from it directly: `from paive.pages import ...`.

## `page`

```python
from starlette.requests import Request
from starlette.responses import Response

from paive import page
from paive.markup import htmx


async def orders(request: Request) -> Response:
    return page(
        "Orders",
        htmx.h1("Orders"),
        script=htmx.inline_script(
            "console.debug(document.currentScript.dataset.page)", data={"page": "orders"}
        ),
    )
```

`page(title, *content, script=None, guard=None, lang=None, htmx_config=HtmxLoading(),
meta=PageMeta(), status_code=200, width="normal", theme="system", skip_label=None, side=None)`
answers with a whole page: the head of `page_head`, a skip link, a `main` holding `content` (the
base styles lay it out; `width` is the widest it grows: `"normal"` 72rem, `"wide"` 96rem, `"full"`
the window, for a `ui.split_view`; with a `side` any `width` works: the `main` fills the column
beside it, up to that width), then a toast region, sent under the content security policy
derived from it. The addresses of the assets are made from the mount base of the request being
served, so a page is written only within a handler, under the routing middleware
(`paive.application` adds it; `routing()` otherwise). It is the way to write a page.

- Every page starts with a skip link, the first focusable element of the body, which leads to
    `main#main` and is shown only while it has the focus; `skip_label` is its text, in the language
    of the page.
- `side=PageSide(content=, menu_label=None)` (`PageSide` is in `paive` and `paive.pages`; it
    refuses empty content and an empty label) is the side column for the main navigation, outside
    the `main`: a `header#side` (the banner landmark) written before it (the ids `main` and `side` are taken by the page), in
    which a `ui.nav_list` is the `nav` landmark. From 900px it is a sticky 16rem column beside the
    `main`; under 900px it is hidden behind a Menu button (after the skip link; `menu_label`,
    default `page_menu_label` of `Texts`) which opens it as a drawer - a native popover.
    Its links are meant to be full or boosted navigations (a boosted body swap replaces the side and
    closes the drawer; a link which swaps only part of the page leaves an open drawer open). Put the
    main navigation there, not in a `ui.split_view`, which is for a side pane within the content.
    `PageSide(collapse=SideCollapse())` (`SideCollapse` is in `paive` and `paive.pages`; the default
    `None` does not collapse) adds a button at the top of the side which collapses the column to
    3.5rem from 900px: the icons of a `ui.nav_list` and the leading content of a `ui.list_row` only,
    the label in a tip on hover and focus, the group titles as dividers. The browser's local storage
    keeps the choice for the origin under `paive:page-side-collapsed` (nothing where it refuses); the page script applies it on each
    page and after a boosted swap. `label` (the button's name in both states, `aria-expanded`
    carries the state) defaults to `page_side_label` of `Texts` (not blank). The button is not
    shown under 900px (the drawer) nor without scripting; collapsed, it shows its icon and says
    `label` in the same tip. An item without an icon shows nothing but its tip, so give every item one; other
    content of the side (a search field, links) is not collapsed, is clipped to the strip and is
    `inert` while collapsed, so keep it out of a side which collapses. The current link of a
    `ui.nav_list` has a bar on the start edge.
- `theme` is `"system"` (follows the preference of the user's system), `"light"` or `"dark"`; the
    last two write `data-theme` on `<html>`.
- `script` is an `htmx.inline_script(text, data=...)`, written after the library's. There is no
    other script: the policy allows only `'self'` and hashes, so a script of another origin does not
    run, and an inline script inside a fragment is refused with `MarkupError`. Page scripts go
    through `page(script=...)`. Keep script text in a packaged file and read it with
    `importlib.resources`.
- There is no stylesheet parameter. The look is adjusted through `Branding` and the application's
    own `Styles`; the base and component styles cannot be replaced.
- `guard=Guard()` (`Guard` is in `paive` and `paive.pages`) makes a guarded page: it is rendered
    `hidden` for its script to show it, with `no_script_notice(guard.no_script)` in it;
    `Guard(no_script="...")` sets the text of that notice (not blank). See the events below.
    `htmx_config=HtmxLoading(config=...)` (from `paive.pages`) configures htmx.
- `meta` is a `PageMeta` (below).
- Needs `shared_routes()` to be served for the stylesheet and script to load: `paive.application`
    adds them at its root, a router mounted below it which serves pages includes them itself.
- **A boosted navigation (`hx_boost`) runs no page-level inline script.** htmx 4 swaps the body and
    drops the head of the page it loads, so `page(script=...)` does not run, a `guarded` page stays
    `hidden` (the `pv:release` of its script never comes), and nothing but `pv:ready` (announced
    again for the new body) is repeated. A guarded page must not be reached by boosting: link to it
    with `hx_boost=False`, so the browser loads it whole. Back and Forward do load a page whole, as
    `page` sets `history="reload"` by default (`HtmxLoading(config={"history": True})` brings the
    swap back, and the above with it).

## `page_head`

`page_head(title, *, base, script=None, guard=None, htmx_config=HtmxLoading(), meta=PageMeta())`
returns the `Head` alone, for a document of another shape built with `htmx.document` and sent with
`page_response`. `base` is `mount_base(request)`. In order: `meta charset`, `meta viewport`,
`title`, the tags of `meta`, an empty icon (`data:,`, so no favicon request, unless `meta` gives
one), the link to `assets/paive.css` (`main_css_src(base)`), the `htmx-config` meta, the script
`assets/paive.js` (`main_js_src(base)`: htmx, its `hx-sse` extension and the client script) and the
page's `script`.

- The assets are linked by absolute paths below `base`, so the addresses are the same from a page at
    any depth and under any mount point.
- `paive.js` is a blocking script, neither deferred nor async, so the inline scripts of the page
    find htmx ready. Linked, not embedded: the browser keeps both assets; fragments are not
    affected.
- `page_head(guard=Guard())` makes a guarded page show without scripting.

```python
from starlette.requests import Request
from starlette.responses import Response

from paive import mount_base, page_response
from paive.markup import htmx
from paive.pages import page_head


async def orders(request: Request) -> Response:
    return page_response(
        htmx.document(
            page_head("Orders", base=mount_base(request)),
            htmx.body(htmx.main(htmx.h1("Orders"))),
            lang="en",
        )
    )
```

## `PageMeta`

`PageMeta(...)` (in `paive` and `paive.pages`), passed as `meta=` to `page` or `page_head`, is what
the page tells browsers, search engines and link previews. All fields are optional:

| Field         | Writes                                                                                             |
| ------------- | -------------------------------------------------------------------------------------------------- |
| `description` | `<meta name="description">` and `og:description`                                                   |
| `icon`        | `<link rel="icon">` with the address given; the default stays the empty `data:,` icon              |
| `canonical`   | `<link rel="canonical">` and `og:url`; an absolute `http` or `https` address                       |
| `image`       | `og:image` and `twitter:image`; an absolute `https` address, read by the services of link previews |
| `site_name`   | `og:site_name`                                                                                     |
| `indexed`     | `False` writes `<meta name="robots" content="noindex, nofollow">`; `True` by default               |

The OpenGraph tags (with `og:type` and `og:title` of the title, and a Twitter card) are written when
any of `description`, `canonical`, `image` or `site_name` is given. A text or address which the
checks refuse is haiway's `ValidationError`, raised when the `PageMeta` is made.

```python
from starlette.requests import Request
from starlette.responses import Response

from paive import PageMeta, page
from paive.markup import htmx


async def orders(request: Request) -> Response:
    return page(
        "Orders",
        htmx.h1("Orders"),
        meta=PageMeta(
            description="Your open orders.",
            canonical="https://example.com/orders",
            image="https://example.com/orders.png",
            indexed=False,
        ),
    )
```

## The client script and the events

The client script is small and does these things for every page:

- fires `pv:ready` on `body`;
- marks the target of a request in flight `aria-busy="true"` until the request ends, however it
    ends;
- clears a form made with `ui.form(reset=True)` after its own submit succeeded (a refused request
    keeps what was typed, and so does a form edited meanwhile; the live check of a field or the
    preview of an editor inside it never clears it);
- keeps the focus: htmx restores it to the element with the same id as the one which had it; when
    the swap removed the control that sent the request and had the focus, and the focus fell to the
    body, the script moves it to an `[autofocus]` element of what was swapped in, else to an invalid
    control, else to its first focusable element; when that holds no control, to the source of the
    request while it is in the page and not disabled, else to the swap target (or what replaced
    it); when nothing was swapped in, to the source or the target, and to `main` when neither can
    take it. A focus the user moved elsewhere meanwhile is never taken back, and a request without
    an element of its own, one which swaps the body, a poll and a background load never move it;
- handles the Dismiss button of a toast that stays (an error or warning, or any toast with
    `duration="persistent"`): when the focus was in the toast or on the body, it goes to the next
    toast's dismiss button, else to the element focused before (if still connected), else to `main`;
    then the toast is removed;
- removes a status toast once its fade ended; a duration other than the default is applied from the
    toast's `data-toast` value;
- shows a `ui.tooltip` (a top-layer popover) on hover and focus, places it and hides it on Escape
    until the pointer and the focus have left it; keeps `aria-expanded` of a `ui.popover` button,
    moves the focus into its panel, and positions a `ui.popover` or `ui.menu` list by script where
    CSS anchor positioning is missing;
- drops the delayed request of a `ui.search` which repeats the query Enter just sent;
- activates the Cancel button of a `ui.edit_form` on Escape;
- drives the widgets of `ui`: the arrow keys and `pv:show` of `ui.tabs`, the keyboard of `ui.menu`,
    the links of `ui.error_summary` and the focus of the first item after `ui.load_more`, the value
    of `ui.slider`, the parsing of `ui.json_editor`, copying of `ui.code_block`, the end of a
    `ui.chat_log` and Enter in `ui.chat_composer`.

It is part of `assets/paive.js`.

- `READY` is `"pv:ready"`, the name of the event, like `RELEASE`; `ON_READY` is
    `"pv:ready from:body"`, the trigger of whatever loads data into a page:
    `htmx.div(hx_get="panel", hx_trigger=ON_READY, hx_target="this")`. The client script fires
    `pv:ready` once; a page that is not guarded gets it as soon as the document is loaded. A boosted
    navigation which swaps the body announces it again for the new body.
- A **guarded** page (`guard=Guard()` of `page` or `page_head`) is rendered `hidden`
    (`htmx.body(..., hidden=True)`) and stays hidden until **its own script** removes `hidden` from
    the body and dispatches `RELEASE` (`"pv:release"`) on `document` once the page may load its
    data, for example after the application's own check; `pv:ready` follows. The client script
    never does either. Without scripting the page shows only `no_script_notice()`.
- `no_script_notice(text=...)` is the notice a browser without JavaScript sees:
    `page(guard=Guard())` holds it, put it in the body of a guarded document built by hand.
- Content swapped in later missed `pv:ready`; it loads with `hx_trigger="load"`.
- A page without the client script can wait for `pv:release from:document` itself.

```python
from starlette.requests import Request
from starlette.responses import Response

from paive import Guard, page
from paive.markup import htmx
from paive.pages import ON_READY

SHOW = """
document.addEventListener("DOMContentLoaded", () => {
  // the application's own check goes here: whether the page may load its data
  document.body.hidden = false;
  document.dispatchEvent(new CustomEvent("pv:release"));
});
"""


async def dashboard(request: Request) -> Response:
    return page(
        "Dashboard",
        htmx.div(hx_get="summary", hx_trigger=ON_READY, hx_target="this"),
        guard=Guard(),
        script=htmx.inline_script(SHOW),
    )
```

The script runs in the head, so it waits for `DOMContentLoaded` before it touches the body; the
client script listens for `pv:release` on `document`. Reach the page with a link which is not
boosted.

## Refreshing a view after a change: `changed` and `on_changed`

`changed(key)` is the event name a response announces that the data of `key` changed with
(`"<key>:changed"`); `on_changed(key)` is the trigger part of an element that refreshes on it
(`"<key>:changed from:document"`). One name, written once, so a typo cannot make a view stop
refreshing silently.

```python
from starlette.requests import Request
from starlette.responses import Response

from paive import Node, ui
from paive.markup import htmx
from paive.pages import changed, on_changed


def items_panel() -> Node:
    # refreshes itself whenever any response announces that "items" changed
    return htmx.div(hx_get="items/list", hx_trigger=f"load, {on_changed('items')}", id="items")


async def add_item(request: Request) -> Response:
    return htmx.respond(ui.message("Added.", tone="success"), trigger=changed("items"))
```

`on_changed` is a trigger part, so combine it with others by joining with a comma
(`f"load, {on_changed('items')}"`) or use it alone as `hx_trigger`. For a region written by a view,
`ui.region(..., id=view.target(), refresh=Refresh(endpoint=..., on="items"))` (`Refresh` from
`paive.components`) writes the request, the trigger and the replacing of a running refresh; its
handler answers `update(view(...))`.
