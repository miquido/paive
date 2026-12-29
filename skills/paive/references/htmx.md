# htmx 4 through typed attributes

paive uses [htmx 4](https://four.htmx.org) for interactivity, vendored and pinned (4.0.2) and linked
by every full page (`<script src=".../paive.js?v=...">`): nothing to load or configure. The server
answers with HTML fragments, not JSON. htmx 4 differs from 2 in ways that break code written from
memory - do not write htmx 2.

## Differences from htmx 2 that matter

- Events are `htmx:phase:action` (`htmx:config:request`, `htmx:after:swap`, `htmx:response:error`),
    not camelCase.
- `hx_disable` is now "disable these elements while the request runs" (htmx 2 called it
    `hx-disabled-elt`); stopping htmx processing is `hx_ignore` (htmx 2 called it `hx-disable`).
- **4xx and 5xx responses are swapped**; only 204 and 304 are not. There is no `responseHandling`.
- Inheritance is explicit: a parent attribute reaches its children only with the `_inherited`
    suffix: `hx_target_inherited="#out"` is `hx-target:inherited`. Without it, put the attribute on
    the element that sends the request.
- `hx_config` replaces `hx-request`; `hx-vars` and `hx-prompt` do not exist.
- Requests use `fetch`. paive bundles exactly one extension, the official `hx-sse` (in `paive.js`);
    no other can be added (`HtmxLoading` of `paive.pages` takes no `extensions` setting), so write
    attributes and answers, not extensions.
- `HX-Trigger` as a request header is gone; the source element is `HX-Source` (`HtmxRequest.source`,
    as `tag#id`).

## Requests and triggers

`hx_get`, `hx_post`, `hx_put`, `hx_patch`, `hx_delete` (and `hx_query`) take a relative URL, checked
like any URL attribute. Defaults: `click` for most elements, `change` for inputs, selects and
textareas, `submit` for forms. Override with `hx_trigger`:

```python
from paive.markup import htmx
from paive.pages import ON_READY

search = htmx.input(
    type="search",
    name="q",
    hx_get="search",
    hx_trigger=htmx.trigger("input", changed=True, delay="300ms"),
    hx_target="#results",
)
poll = htmx.div(hx_get="status", hx_trigger=htmx.every("5s"), id="status")
first = htmx.div(hx_get="panel", hx_trigger=ON_READY, hx_target="this")
lazy = htmx.div(hx_get="more", hx_trigger="load")
```

- `htmx.trigger(event, **modifiers)`: flags `once`, `changed`, `prevent`, `stop`, `consume`, `halt`,
    `capture`, `passive`; values `delay`, `throttle` (`"500ms"`), `from_` (the `from:` modifier,
    such as `"document"` or `"body"`), `target`.
- `root`, `root_margin` and `threshold` are options of the `intersect` and `revealed` events, so
    they are given in the event itself, an `Intersection` of `paive.markup`:
    `htmx.trigger(Intersection(event="revealed", threshold="0.5"), once=True)`. Values check
    themselves when made: `htmx.swap`, `htmx.trigger` and `htmx.every` raise `MarkupError`;
    `Swap(...)`, `Trigger(...)`, `Intersection(...)`, `Poll(...)`, `Redirect(url=)` and
    `Location(url=)` made directly raise `ValidationError` for an invalid field. The text of the
    whole value is checked again on an element.
- `htmx.every("2s")` polls, at a whole interval from 100ms to 60m (`"1.5s"` is refused: htmx would
    read it as 1ms). A plain string also works: `"load"`, `"revealed"`,
    `"input changed delay:300ms"`, `"change, submit"`.
- **Filter expressions** (`click[ctrlKey]`) and `hx-on` do not exist: htmx evaluates them with
    `Function`, which the policy blocks.
- Values added to a request: `hx_include="#filters"` (selector), `hx_vals={"page": 2}`,
    `hx_headers={"X-A": "b"}`; `js:`-prefixed values are refused. Non-GET requests include the
    values of the enclosing form automatically.
- `hx_confirm="Delete?"` asks first. `hx_sync="this:drop"` drops a repeat of the request while one
    runs, which stops a double submit without disabling anything. `hx_disable="this"` disables the
    element (or a selector) meanwhile, but a disabled button loses the focus.
    `hx_indicator="#spinner"` marks an element during the request: `base.css` ships the indicator
    rules (`.htmx-indicator` is hidden until `.htmx-request`), so give the element
    `class_="htmx-indicator"`. `includeIndicatorCSS` stays off, as the library already ships the
    rules. `when` keys cannot hold class selectors (`.x`), but `[class~="htmx-request"]` is an
    attribute selector and is accepted, so a style can react to the class htmx adds.
- `hx_boost=True` upgrades links and forms inside to htmx requests - the body is swapped and the
    head dropped, so the page's own `script` does not run and a guarded page is not shown: never
    boost a link to a guarded page, see `pages.md`; `hx_push_url=True` or a string and
    `hx_replace_url` change the history (addresses of this site, relative or root-relative; an
    absolute URL is refused), as does a response with `htmx.respond(..., navigate=...)`
    (`PushUrl(url=...)`, `ReplaceUrl(url=...)`, or `"keep"` to suppress a push; see `markup.md`);
    `hx_sync` coordinates requests between elements; `hx_encoding="multipart/form-data"` and
    `hx_validate` are typed as well.

## Targets and swaps

`hx_target` is a selector: `"#id"`, `this`, `closest li`, `find .x`, `next`, `previous`. Relative
selectors avoid ids in repeated markup. Default target: the element itself; default swap:
`innerHTML`. Components take a `Target` instead of a selector so the id is written once.

`hx_swap` takes a style, `htmx.swap(style, **modifiers)` or the text of one, checked the same
(`"outerHTML transition:true"`):

```python
from paive.markup import htmx

row = htmx.tr(
    htmx.td("..."),
    hx_get="row/7",
    hx_target="this",
    hx_swap=htmx.swap("outerHTML", transition=True, swap_delay="100ms"),
)
```

Styles: `innerHTML`, `outerHTML`, `outerSync`, `innerMorph`, `outerMorph`, `textContent`,
`before`/`beforebegin`, `after`/`afterend`, `prepend`/`afterbegin`, `append`/`beforeend`, `delete`,
`none` (out-of-band and header handling still run). Modifiers of `htmx.swap`: `swap_delay`,
`settle_delay`, `transition`, `ignore_title`, `scroll`, `show` (`"top"`, `"bottom"` or
`ScrollTo(edge, target)` for another element than the target), `strip`, `focus_scroll`,
`swap_empty`, `target`.

## Updating several places

1. **Expand the target**: wrap both regions in one element, target it, and answer with both.
2. **Out of band**: extra elements in the response with `hx_swap_oob`, e.g.
    `htmx.div(content, hx_swap_oob="beforeend:#toasts")` (this is what `ui.toast` does). In htmx 4
    the out-of-band swaps run after the main swap, and the wrapper element is dropped.
3. **Partials**: `htmx.place(target, *children, swap="innerHTML")` is an `hx-partial` element: the
    response may carry several, each placed into its own `target` with its own `swap` after the
    main swap, and `swap="delete"` removes the target
    (`htmx.fragment(view, htmx.place("#count", "3"), htmx.place("#row-3", swap="delete"))`).
    Preferred over out-of-band for explicit targeting; `htmx.partial(...)` is the bare element.
    `update(...)` of `paive` writes the partials for an application: each element with an `id`
    replaces the element of that id (`outerHTML`), with `HX-Reswap: none` - see `serving.md`.
4. **Events**: a response announces `htmx.respond(..., trigger="name")` and elements listen with
    `hx_trigger="name from:document"` - paive wraps this as `changed(key)` and `on_changed(key)`
    (`pages.md`).

## Server-sent events

`hx_sse_connect="updates"` (`hx-sse:connect`) opens a stream from an endpoint answered with
`event_stream_response` (`serving.md`); a file the page saves is `download_response` (`serving.md`), never a plain link or `HX-Redirect`; the official `hx-sse` extension is bundled into `paive.js`,
so there is nothing to load and no `extensions` setting. An unnamed message (a node) is swapped into
the target of the connected element by its `hx_swap` (`"beforeend"` for a feed); a named
`ServerEvent` is fired as an event on that element and swaps nothing, so other elements react with
`hx_trigger="name from:#feed"`. `hx_sse_close=STREAM_END` closes a finite stream on the event the
library writes when it ends (without it the extension replays it); the extension reconnects on its
own whenever a stream ends. The connection opens on `load`: on a guarded page use
`hx_trigger=ON_READY`. Recipe: `recipes.md`.

## Status handling

Answer with real status codes and an error fragment as the body
(`fragment_response(view, status_code=422)`); htmx 4 swaps it into the target. To place an error
elsewhere, retarget it from the server
(`htmx.respond(view, status_code=422, retarget="#errors", reswap="innerHTML")`) or per status in
markup: `hx_status={422: "target:#errors select:#validation-errors", "5xx": "swap:none"}`
(`hx-status:422`, `hx-status:5xx`; options `swap:`, `target:`, `select:`, `push:`, `replace:`,
`transition:`). `hx_select` picks a part of a response, `hx_select_oob` pulls elements out of it for
an out-of-band swap.

## Constraints under the content security policy

- No `on*` handlers, no `hx-on:*`, no `js:` prefixes in `hx-vals`, `hx-confirm`, `hx-headers` or
    `hx-status`, no filter expressions in `hx-trigger`: they are refused when the element is built.
    If JavaScript has to influence a request, hook `htmx:config:request` in an `htmx.inline_script`
    and change `evt.detail.ctx.request.body` (a `FormData`) or headers; to react to a swap hook
    `htmx:after:swap` (`evt.detail.ctx.target`).
- `page(..., htmx_config=HtmxLoading(config=...))` (also `page_head`; `HtmxLoading` is in
    `paive.pages`) is the only configuration of htmx: `defaultSwap`, `defaultTimeout`,
    `defaultSettleDelay`, `defaultFocusScroll`, `history`, `implicitInheritance`, `logAll`,
    `transitions` and `includeIndicatorCSS` (only `False`: the indicator styles are in `paive.css`),
    typed as `HtmxSettings`, also in `paive.pages`. `defaultSettleDelay` is `0` by default (htmx: 1 ms), so
    swapped content is wired and focused in the task which inserts it. `history` is `"reload"` by
    default: addresses are pushed, Back and Forward load the page whole; `True` swaps the body,
    which runs no inline script of the page. `logAll=True` is for debugging only; never commit it.
- `hx_config` takes only safe `fetch` options per element (`timeout`, `credentials`, `cache`,
    `redirect`, `keepalive`, `priority`, `referrerPolicy`). The `timeout` (else `defaultTimeout`,
    60 seconds) of a request which sends the files of a `ui.drop_zone` or a `ui.chat_composer`
    starts again whenever more of it was sent: do not raise it for large files. Only a request left
    to `fetch` (an option above other than `timeout`, a `ctx.fetch` of its own, another origin) has
    the one limit.
- `data-hx-*` attributes are refused as `data` keys: htmx would read them as `hx-*`.
- `connect-src 'self'` limits requests to the origin of the page, and `form-action 'self'` limits
    forms. A request URL to another origin is accepted by the markup but blocked by the browser.
- Build DOM from your own scripts with `textContent` and `replaceChildren`, never `innerHTML`.

## Debugging a request or swap

Work through these in order:

1. **Does the element exist as built?** Render it and read the attributes: `render(node)`.
2. **Is the trigger what you think?** Defaults above. A `div` needs an explicit `hx_trigger` for
    anything but click.
3. **Is the target found?** A selector that matches nothing is a silent no-op (`htmx:error`).
    `hx_target` is not inherited without `_inherited`.
4. **What status did the server send?** 4xx and 5xx are swapped. A 200 with an error body, or an
    error status swapped over a success target, is the usual surprise.
5. **Is the URL right?** URLs are relative to the page address: a page served without the trailing
    slash of its mount resolves `hx_get="items"` one level up.
6. **Is the browser blocking it?** The console reports policy violations. An inline handler, a `js:`
    value or a script of another origin are never allowed.
7. **Is it htmx 2 code?** Old event names (`htmx:afterSwap`) and attributes (`hx-disabled-elt`) do
    nothing in htmx 4.

Turn on `page(..., htmx_config=HtmxLoading(config={"logAll": True}))` temporarily to see
every event in the console. In the console, `monitorEvents(htmx.find("#id"))` shows what an element
fires.
