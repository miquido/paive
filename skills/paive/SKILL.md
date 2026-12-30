---
name: paive
description: Write, review and refactor Python code that uses the paive library (`from paive import ...`, `from paive.markup import htmx`) - server-rendered pages and fragments written in Python with htmx 4 on Haiway and Starlette - ready-made components through the `ui` namespace (buttons and icons, text, menus, forms and fields with live validation, layout and containers, lists and navigation, tables, tabs, charts, markdown, chat, toasts, dialogs, sheets, paging and inline editing), views and answers with `@view` and `update`, regions that refresh and lazy content, pages, styles in code (`htmx.style`, `Styles`), `Branding` and the `--pv-*` design tokens, serving under the hash-based content security policy, and the typed `htmx` markup namespace as the lower level. Use whenever a project imports paive, when asked to add a page, fragment, form, component or style in such a project, or when building server-rendered pages and fragments with it.
---

# Writing code with paive

paive (Python 3.15+) is an opinionated library for server-rendered frontends: pages and fragments
are Python values built from ready-made components (`ui`) over a strict, typed, immutable markup
DSL, answered by Starlette routes with `update` and made interactive by htmx 4. There are no templates, no inline styles or handlers, and no JavaScript
to write for the common cases. State and dependencies come from Haiway (`State`, `ctx`).

Runtime: Python 3.15 or newer, the GIL build (haiway's native extension needs it: not the
free-threaded `3.15t`); run the application with any ASGI server, e.g. `uvicorn app:app`. Browsers:
Chrome and Edge 135, Firefox 144, Safari 26.2 (macOS and iOS or iPadOS) or newer - dialogs and menus
use invoker commands and have no fallback without them.

Follow the existing code of the project first; use this skill for what it does not already settle.
When unsure about an API, read the installed package (`paive.__all__`, `paive.markup.__all__`,
docstrings, `help(...)`) rather than guessing - names change between versions. The type checker
knows every element, attribute and CSS property: let it correct you.

## Principles to design by

1. **Markup is data, never a string.** Build pages from the `ui` components; where none fits, write
    HTML only through the `htmx` namespace. Text is escaped, URLs and attributes are validated, so a mistake is a `MarkupError`, not an injection.
2. **No inline code.** The content security policy allows only inline scripts and styles whose hash
    is in the page. Styles live in code (`htmx.style`) and are served in the stylesheet of the
    library; behaviour is what the components do and what the server answers (`update`), with htmx
    attributes as the lower level.
3. **One name, written once.** Targets, events and styles are values (`Target`, `changed(key)`,
    module-level `Style` constants) shared by both sides that need them, so a rename cannot leave
    one side behind.

## Rules that are easy to get wrong

**Components**

- Components are written through the namespace `ui`: `from paive import ui`, then `ui.button(...)`,
    `ui.field(...)`. `ui.nav_tabs` is server-loaded navigation, `ui.tabs` an in-page tab widget,
    `ui.filters` a `GET` form of choices (`ui.filter_button`) and `ui.toolbar` a row of controls.
- What an element asks the server for is an `Action` (`endpoint`, an `Address`, and `method`, which
    a handler as `endpoint` infers from its route), given as `action` (`ui.button(label, action)`,
    `MenuAction(action=)`, `confirm_dialog(action=)`). A
    Starlette `Request` is a different type: import it from `starlette.requests`.
- Root `paive` exports only its `__all__`: `page`, `ui`, `update`, `view`, `View`, `KeyedView`, `Remove`, `Append`, `Prepend`, `Open`, `Close`,
    `Action`, `Target`, `Paging`, `TOASTS`,
    `Node`, `Child`, `LightDark`, `Address`, `Endpoint`, `Handler`, `address`, `current_request`, `routing`, `application`, `same_origin`, `SameOrigin`,
    `error_response`, `refusal`, `error_handlers`, `server_error`, `ErrorText`, `ErrorWording`, `Theme`, `Guard`, `Branding`, `Logo`,
    `PageMeta`, `PageSide`, `SideCollapse`, `bind_form`, `form_values`, `FormErrors`,
    `FieldError`, `Length`, `Bounds`, `Control`, `Formats`, `Language`, `Localization`, `language_address`, `localization_middleware`,
    `Texts`, `BindingText`, `ServerEvent`, `STREAM_END`, `Download`, `DownloadSources`, `MediaSources`, `download_response`, `event_stream_response`, `MultipartForm`, `UploadedFile`, `CSS`,
    `JS`, `MAIN_CSS`, `MAIN_JS`, `changed`, `on_changed`, `HtmxLoading`, `HtmxSettings`, `PageWidth`, `fragment_response`, `page_response`, `page_policy`, `shared_routes`, `static_route`,
    `static_version`, `main_css_src`, `main_js_src`, `mount_base`, `mount_base_of`, `no_store`,
    `read_body`, `read_form`, `read_form_values` and `read_multipart`. The other types and constants
    (`Tab`, `Series`, `Column`, `Option`, `MenuAction`, `Gap`, `STYLES`...) come from
    `paive.components`; `page_head`, `HtmxLoading`, `READY`, `ON_READY`, `RELEASE`, `changed`,
    `on_changed` from `paive.pages` (`changed`, `on_changed`, `HtmxLoading` also from `paive`); `Document`, `Style`, `Styles`, `render`, `MarkupError` from
    `paive.markup`. Never import the private modules (`paive.components._x`).
- The `State` types of the components are keyword-only: `Tab(key=..., label=..., content=...)`.
- `Paging` raises for a page beyond the last one (`ValidationError` for a bad field, `ValueError`
    for a number beyond the count): catch it and answer `404`.
- `ui.open_dialog(label, target=..., load_endpoint=...)` loads the answer of a `GET` request into
    the body of the dialog itself. A dialog the page does not hold is opened and closed by answers:
    `update(Open(dialog=ui.dialog(...)))`, `update(record_view(...), Close(target=...))`.
- Every id a component writes is a letter or `_` first, then letters, digits, `-` and `_`; a
    component's own id is `id` (a `str` or a `Target`). A text `target` is a CSS selector, a `Target` an element id.
- A field with `validate_endpoint=` is answered with the same field and `value=` echoed; a control id (`name`
    twice, two menus, two composers, a chart shown twice) must be unique in the page. See
    `references/overlooked.md`.

**Placing answers**

- A handler decides where its answer goes, and application code writes no element id and no swap.
    `@view` (`.keyed(...)` for a repeated one, `name=` to pin the id) gives a function returning
    one element an id of its own; `update(*changes, status_code=200, navigate=None, changed=None, transition="default")`
    replaces the element of each id it is given, wherever it is in the page, takes out each
    `Remove(target=view.target(key))`, adds the nodes of `Append(target=, content=[...])` at the end
    and of `Prepend(...)` at the start of an element (a list which grows sends only what is new),
    opens a dialog with `Open(dialog=...)` and closes one with `Close(target=...)`,
    passes a toast on and leaves the element which asked alone. An element without an id, an id
    changed twice the same way, an id replaced, removed, opened or closed and changed otherwise too, and
    nothing to change are a `MarkupError` (an `Append` of nothing, a `ValidationError` when made);
    a refused form is
    `update(form_view(...), status_code=422)`.
- `update(..., transition=0.33)` fades what it places in and a `Remove`d element out (seconds;
    `None` or `0` none); the default `"default"` is the `Motion(transition=...)` of the context,
    off unless the application sets it. Only `update` follows it (`ui.lazy`, load more, tab
    panels, chat streams and morphs never fade); reduced motion moves and waits for nothing; a
    negative, infinite or NaN time, a `bool` and a time above 2147483.647 s are a `MarkupError`.
- A region which other answers change refreshes itself:
    `ui.region(..., refresh=Refresh(endpoint=..., on="key"))` (`paive.components`) asks `endpoint`
    on each `changed("key")` (announced by `update(..., changed="key")`), the newest replacing a
    running request, and its handler answers `update(region_view(...))`; do not write
    `hx_trigger=on_changed(...)` for it by hand. `ui.lazy(*placeholder, endpoint=)` asks once as soon
    as it is in the page; the answer (the content alone, `fragment_response`) replaces it.
- Pin the id of a view with `name=` where it must outlive a rename or a move of the function: a
    derived id (`greeting-2fd13b`) changes with them, and a page loaded before a deploy then holds
    the old id, so the answers stop updating it.
- The root of a view is made again with its id when it is a component with an optional `id`
    (`ui.section`); a component which needs one (`ui.region`) takes `id=view.target()`; another
    root gets the id set. `Action(busy=view.target())` marks the region which the answer replaces
    while the request runs; `Row(id=)` names a table row for `Remove`.

**Navigation, actions and forms**

- With `paive.application` (it adds `routing()`; by hand, `middleware=[routing()]`) pass route
    handlers as addresses (`Action(endpoint=items)`, `ui.link("Tasks", href=tasks)`), or
    `Endpoint(task_detail, task_id=7, query={"tab": "history"})` for path parameters and a query:
    every `Address` (`str | Handler | Endpoint`) is resolved from the request to a root-absolute
    address, right under any mount point and from any depth. To move on to a page answer with
    `update(navigate=handler)` or `update(navigate=Endpoint(...))`. `Action` infers its `method` from
    the route of a handler; with a text `endpoint` it is required. `address(target)` is only the
    text for what stays text (`Redirect`, `Location`, `PushUrl`, `ReplaceUrl`, raw `hx_*`
    attributes). Static assets stay text, built from `mount_base(request)`.
- Declare handlers rather than list `Route`s: `@screen("/tasks/{task_id}")` (a page),
    `@fragment(path)` (any other `GET`), `@action(path, method="put")` on an async function whose typed parameters
    are the path and the query, served by `routes=declared(module, handler)` and addressed by
    `task_page.at(task_id=7)`, see [serving](references/serving.md). They make a `ScreenHandler`,
    `FragmentHandler` or `ActionHandler` (exported by `paive`), to annotate with. An action takes
    its form as `submitted: Submitted[TaskForm]`, first, with `@action(path, limit=<bytes>)`.
    `@screen(path, parent=tasks)` names the screen above: the navigation marks its item and
    `ui.back_link()` leads to it. `update(navigate=)` takes a screen, never a fragment or an action.
- Text addresses still work. A relative one (`hx_get="items"`) resolves against the page URL
    (`tasks` from `/tasks/3` is `/tasks/tasks`): use it only between pages at the same depth.
- Read forms and bodies with `read_form(request, limit=...)` / `read_body(request, limit=...)`. They
    return `None` above the limit - answer `413` yourself. Do not use `request.form()`. `read_form`
    keeps the last value of a repeated key: use `read_form_values` for a `checkbox_group` and
    `read_multipart` (a `MultipartForm` of `fields` and `files`) for `form(multipart=True)`.
    `bind_form(State, values)` turns what they return into a `State`, or into `FormErrors` with
    every error at once (`*errors.messages` is what `ui.error_summary` takes). The form itself can be
    made from the `State`: `ui.model_form(State, ...)`, or its controls by field name with
    `ui.fields_of(State, ...)`; `form_values(state)` is what a form showing `state` sends. A field typed as a `State` is a nested form read from dotted keys (`address.street`).
- A file to save is `download_response(content, filename=)` (bytes, str, an async iterable or a `Path`),
  reached by `ui.download_button(label, endpoint=handler)` for what the page lists, or - after the
  handler validated - by `update(..., navigate=Download(endpoint=Endpoint(handler, ...)))`; never by
  a plain link or a redirect, which stops the live streams of the page in WebKit. A refusal behind a
  link is not shown. A file of another origin (an object store) needs the origin in the context as
  `DownloadSources(origins=("https://files.example.com",))`; its absolute address is then the
  `endpoint`, the page saves it through a hidden frame and `page_policy` adds `frame-src`.

**Pages and serving**

- A page is written with `page(title, *content)`: head, a skip link, a `main` holding the
    content, then a toast region, answered under the policy. A document of another shape is a
    `Document` from `page_head` and `htmx.document(head, body, lang=...)` (`lang` is required;
    `page_head` takes `base=mount_base(request)`) and leaves only through `page_response`. The
    answer to a request of htmx leaves through `update(...)`; `fragment_response` and
    `htmx.respond` are the lower level. All of them are `no-store` (`htmx.respond` unless its
    `headers` give `Cache-Control`).
- Build the application with `paive.application(ServerContext(...), routes=[...], ...)`: Haiway's
    application with `shared_routes()`, `routing()`, `same_origin()` and the error answers added -
    give it none of those yourself (a `routing()` or `same_origin()` in `middleware` or a shared
    route in `routes` is a `ValueError`). `origin_check=` is the `same_origin()` (a
    `SameOrigin`, any other is a `ValueError`) it adds:
    `same_origin(trusted_origins=[...])` lists other sites whose requests may change something and
    `None` leaves the check out. `exception_handler=` replaces `server_error`, `exception_handlers=`
    is merged with `error_handlers()` (an `Exception` or `500` key is refused: use
    `exception_handler=`), a `lifespan` is refused (what starts and stops with the server belongs to
    the `ServerContext`), and `debug` is `False` unless given (while it is on, Starlette's debug
    page answers a failure, not `server_error`).
- `paive.application` serves the assets at the root only: a router mounted below it, and a
    Starlette application put together by hand, include `shared_routes()` in every router serving
    pages. It serves `assets/paive.css` (the font faces of the bundled Fira Sans and Fira Code - the
    default `--pv-font` and `--pv-mono`, never fetched when `Branding` overrides both - the
    `Branding` tokens, base and component styles and the application's `Styles`) and
    `assets/paive.js` (htmx, its `hx-sse` extension and the client script). Without it the page is
    unstyled and does nothing.
- htmx 4 swaps 4xx and 5xx responses: answer an error with its real status and an error fragment as
    the body. `refusal(text, status_code=404)` is that for a request of htmx with no place in the
    page to say so (an error toast, `HX-Reswap: none`, nothing swapped); `error_response(request,
    status_code, /, *, text=None)` (`400` to `599`) picks an error page or that toast by the request
    headers, and `error_handlers()` and `server_error` (which `application` registers) answer
    `HTTPException` and unhandled failures with it. The words are `Texts.errors` (an `ErrorText`
    of `ErrorWording`s; the page is in `Texts.lang`), those of the `ServerContext`.
- Several languages: `application(localization=Localization(languages=[Language(texts=Texts()),
    Language(texts=Texts(lang="pl"), formats=..., content=[AppTexts(...)])], default="en"))` (every
    language has the same `content` types). The query parameter (`lang` by default) chooses the
    language; a plain htmx request (not a boosted link or form, nor a restore of history) inherits that
    of `HX-Current-URL`; its `Texts`, `Formats` and `content` enter the request
    context (`ctx.state(Texts).lang`, `ctx.state(Localization).tags`, `ctx.state(AppTexts)`) and
    override the `ServerContext`'s. Handler addresses keep it in a non-default language, text addresses do not;
    `language_address(request, tag)` makes a switch. Recipe: "Another language".
- `same_origin(trusted_origins=())` refuses an unsafe request which another site sent (`403`; the
    check of Go's `http.CrossOriginProtection`, no token): `Sec-Fetch-Site`, else `Origin` against
    `Host`; with neither header the request passes.
- Live updates are a stream: `event_stream_response(messages)` answers with nodes (swapped into the
    connected element) and `ServerEvent`s (fired on it), the page connects with `hx_sse_connect=`
    (`hx_trigger=ON_READY` on a guarded page); a finite stream puts `hx_sse_close=STREAM_END` on
    that element, or the extension replays it. `PageMeta` as `meta=` of `page` has the fields
    `description`, `icon`, `canonical`, `image`, `site_name` and `indexed` (`indexed=False` writes
    `noindex, nofollow`).

**Styles**

- A `Style` of the application that is not declared in `Styles` state is silently missing from the
    page. Declare the application's own styles as **one** `Styles` - a second `Styles` in the same
    scope replaces the first, so combine them with `.merged(...)`. The styles of the components are
    always in the stylesheet: do not declare them.
- The cascade follows the order of declaration in `Styles`, never the order of `css=[...]`.
- Use the `--pv-*` tokens in values (`var(--pv-accent)`); `Branding` overrides only tokens.
- **Customizing the look**: only through `Branding` (token overrides, light and dark) and the
    application's own declared `Styles` (class rules appended after the library's, applied with
    `css=` on its elements). The library offers no way to replace its base or component styles, and
    pages have no stylesheet parameter.

**Lower level: markup and answers placed by hand**

The escape hatch, for what no component or `update` covers; it stays supported.

- `htmx.<element>(*children, **attributes)`: children are positional (nodes, text, numbers, `None`,
    lists and tuples of them - flattened; never a generator, unpack it:
    `htmx.ul(*(htmx.li(n) for n in names))`), attributes keywords with underscores for hyphens and
    a trailing underscore for Python keywords (`class_`, `for_`, `aria_label`, `hx_swap`). `None`
    and `False` leave an attribute out; `True` writes it bare.
- Never build HTML from strings, f-strings or files, and do not use `htmx.unsafe(...)`: it is the
    one escape hatch around escaping and is not for application code. Refusals (`on*` handlers,
    `style=`, `hx-on`, `js:` values, `javascript:` URLs, unknown attributes) are by design: do not
    work around them, change the approach.
- `htmx.script(...)` takes `src` only, and a script of another origin does not run on a page
    (`script-src` is `'self'` and hashes). Page scripts are `htmx.inline_script(text, data=...)`,
    passed as `page(..., script=...)` (an inline script or style inside a fragment is
    refused with `MarkupError`: the policy is hashes only); read the text of a file packaged with
    the application with `importlib.resources`.
- `Action(target=, swap=)`, `htmx.place`, `htmx.respond` and `fragment_response` put an answer
    where the request names; `address(target)` and `hx_*` attributes are written by hand here. See
    `references/serving.md` and `references/recipes.md`.

## Don't reinvent - check before writing

paive already ships helpers agents tend to hand-write: `Target`/`Action`, `@view` and
`update(...)`, `ui.region(refresh=)` and `ui.lazy`, `ui.form` and `ui.field`
with errors and live validation, `ui.error_summary`, `ui.table`, `ui.nav_tabs`/`ui.tabs`,
`ui.filters` with `ui.filter_button`, `ui.menu`, `ui.vstack`/`ui.hstack`/`ui.grid`,
`ui.section`/`ui.split_view`/`ui.header_bar`, `ui.list_view`/`ui.list_row`/`ui.nav_list`,
`ui.icon`/`ui.icon_button`/`ui.copy_button`/`ui.copy_value`, `ui.avatar`/`ui.tag`, `ui.message`, `ui.badge`, `ui.toast`,
`ui.dialog`/`ui.sheet`/`ui.confirm_dialog`/`ui.popover`/`ui.tooltip`, `ui.search`/`ui.segmented`,
`Paging` and `ui.pagination`/`ui.load_more`, `ui.editable`/`ui.edit_form`, `ui.markdown`,
`ui.json_view`, `ui.bar_chart`/`ui.line_chart`, `ui.chat_log`, `ui.timeline` (a dated activity list,
paged and live), `ui.graph` (a directed graph of nodes with any content, laid out by the server,
drawn by the script, live; `viewport=` frames it to scroll and zoom), `ui.waterfall` (nested spans of time on one axis - traces; a row opens or sends an action; spans still running, live), `ui.number_field`, `ui.date_field`/`ui.time_field`/`ui.datetime_field`/`ui.month_field`/`ui.week_field`, `ui.value_list` (an editable list of values, one input for each, sent as a repeated key), `ui.model_form`/`ui.fields_of`, `ui.drop_zone`,
`paive.application`, `refusal`, `changed`/`on_changed`,
`read_form`/`read_form_values`/`read_multipart`, `bind_form`, `event_stream_response`,
`PageMeta`, `PageSide` (`page(side=...)`: the main navigation, outside `main`; `collapse=SideCollapse()`
for a column which collapses to its icons),
`static_route`/`static_version`, `check_url`, and `paive.formatting`; at the lower level `htmx.respond`
(with `navigate=PushUrl(...)`, `ReplaceUrl(...)` or `"keep"` for the address) and `htmx.place`. Scan
`references/overlooked.md` before writing a form widget, a refresh mechanism, an inline script, a
body parser or a URL check.

## Workflow

1. Look at how the project already builds pages and names styles; match it. A route returns a
    `Response`; a view is a function from data to a `Node`.
2. Build the view from the `ui` components first, with the `htmx` namespace as the fallback for
    markup no component covers; define `Style` constants at module level, next to the markup that
    uses them.
3. Declare the application's own styles in the one `Styles`; provide `Branding` next to it.
4. Answer with `page` and `update` (`update(navigate=handler)` to move on to a page), with
    `fragment_response` and `htmx.respond` as the lower level; serve them with `paive.application`
    (by hand, add the routes of `shared_routes()`).
5. Test by rendering: `render(node)` and assert on the string, the `Content-Security-Policy` header
    of a page response (or `page_policy(document)`) for the policy, no browser needed for the
    server side. Open the page in a real browser for the interactive parts.
6. Run the project's formatter, linter and type checker (pyright strict) and fix findings instead of
    silencing them: most mistakes with the markup are type errors.

## Reviewing paive code - checklist

- HTML in a string, `htmx.unsafe`, an `on*` handler, `style=`, `hx_on`, a `js:` value, a linked
    `script`?
- A `Style` of the application used by `css=` but not declared in `Styles`, or two `Styles` in one
    scope? An attempt to replace the library's styles or give a page a stylesheet?
- An application assembled by hand without `shared_routes()`, `routing()`, `same_origin()` or the
    error handlers, where `paive.application` fits?
- Text addresses (relative or hand-prefixed) where a handler or `Endpoint` fits?
- An error answered with `200`, a body read with no limit, or a refusal of a request of htmx with an
    empty body (which htmx swaps in) instead of `refusal`?
- A `Target` id repeated as a string on both sides, an event name typed twice? An element id and
    `swap="outerHTML"` written by hand where a `view` and `update` fit?
- `htmx.respond` given a `Cache-Control` which caches user data?
- A page-shaped answer to an htmx request, or a fragment sent as a page?
- A `style=` where `ui.vstack`/`ui.hstack`/`ui.grid` fit, a repeated id (field names, menus,
    composers, charts), a live `validate_endpoint` answer without `value=`?

## References

Read the one that matches the task; each is self-contained.
- `references/components.md` - the `ui` namespace: buttons, icons, text, menus, forms and fields
    (live validation, the error summary, search), layout, containers, lists and navigation, tables,
    tabs, load more, timeline, graph, waterfall, date and time fields, drop zone, feedback, toasts, dialogs, sheets, popovers, tooltips, paging, inline editing,
    markdown, JSON, chat, charts; formatting helpers. Read it before building a widget.
- `references/recipes.md` - preferred solutions with code: an application, a form with errors, a
    validated form with live checks and an error summary, a table with filters and paging, a chat, a
    markdown editor with a preview, an activity timeline, a graph, examining spans (a waterfall), a dashboard of stats and charts, an app screen with a side
    navigation, a list and a confirmed delete, row menus, bulk actions on a table, choosing from many, an infinite list, live refresh, page
    scripts, testing.
- `references/pages.md` - `page`, `page_head`, guarded pages, `pv:ready`/`pv:release`, `changed` and
    `on_changed`, the client script. Read it when writing a page or refreshing a view after a
    change.
- `references/serving.md` - `application`, `same_origin`, the error answers, `page_response`,
    `fragment_response`, the content security policy, the
    two shared assets, `shared_routes`, `static_route`, `read_form`, `mount_base`, the telemetry the
    library records. Read it when wiring routes.
- `references/styles.md` - `htmx.style`, `Style`, `Rule`, `Styles`, how styles combine, `Branding`
    and the `--pv-*` tokens. Read it before adding styles or changing the look.
- `references/overlooked.md` - "instead of X use Y" table. Read it before writing any helper.
- `references/markup.md` - the `htmx` namespace, the lower level: elements, attributes, children,
    inline script and style, URL policy, `htmx.respond`, reading htmx requests, what is refused and why. Read it
    before writing any markup.
- `references/htmx.md` - htmx 4 through typed attributes, the lower level: triggers, targets, swaps,
    out-of-band, inheritance, status handling, and its constraints under the policy. Read it when a
    request or a swap misbehaves.
- Runnable applications written with paive (the quick start and a showcase using every component):
    <https://github.com/miquido/paive/tree/main/examples>.
