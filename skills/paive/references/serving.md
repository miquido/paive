# Serving - responses, the content security policy and shared assets

Everything here is in `paive` (defined in `paive.serving`, apart from `application`,
`same_origin` and `SameOrigin`, and `ErrorText` and `ErrorWording`, which are in `paive.texts`), except `htmx.respond` and `html_response`, which are in `paive.markup` (see `markup.md`). Routes are plain
Starlette routes; the context (`Branding`, `Styles`, `Texts`, all optional) comes from Haiway, as in
`haiway.starlette.application`, which `paive.application` wraps.

## Responses

| Helper                                     | Answers with                                                                                                                                             |
| ------------------------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `page(title, *content, ...)`      | A whole page (head, `main`, toast region) under the content security policy derived from it, `Referrer-Policy: no-referrer`, `no-store` - see `pages.md` |
| `page_response(document, status_code=200)` | A `Document` of another shape, answered the same way                                                                                                     |
| `update(*changes, status_code=200, navigate=None, changed=None, transition="default")` | The answer to a request of htmx: each element with an `id` replaces the element of that id in the page, `Remove(target=)` deletes one, `Append(target=, content=)` / `Prepend(...)` add nodes at its end / start, `Open(dialog=)` / `Close(target=)` open and close a dialog, a toast is passed on; `HX-Reswap: none`, so the sender is left alone, see "Placing answers" |
| `fragment_response(node, status_code=200)` | A fragment for htmx to place where the request asked (`Action(target=, swap=)`), never cached                                                                                                               |
| `htmx.respond(node, ...)`                  | A fragment that steers htmx (retarget, trigger, redirect), see `markup.md`                                                                               |
| `download_response(content, *, filename)`  | A file the browser saves (`bytes`, `str`, an async iterable of `bytes` or a `Path`), named by the server; see Downloads below                              |
| `event_stream_response(messages)`          | A stream of server-sent events from an async iterable of nodes and `ServerEvent`s, see below                                                             |
| `no_store(response)`                       | The same response marked `Cache-Control: no-store` and `nosniff`                                                                                         |
| `refusal(text, status_code=)`              | An error toast with `HX-Reswap: none`, for a request of htmx which a handler refuses; nothing is swapped                                                 |
| `error_response(request, status_code, /, *, text=None)` | An error page, or `refusal` for a partial request of htmx, see "Error answers"                                                                           |

- A page is rendered completely before anything is sent, so a failure is an error and never a half
    page.
- A fragment holding an inline script or style (`fragment_response`, `html_response`,
    `htmx.respond`) raises `MarkupError`: the policy of the page would block it. Put inline code in
    `page(script=...)`.
- Nothing here is cached. `htmx.respond` and `html_response` are `no-store` too, with a strict
    fragment policy; only a plain Starlette response is not, so wrap one that can carry user data in
    `no_store`.
- One route, two representations when needed: `htmx.request(request)` is `None` for a plain
    navigation (answer a page) and an `HtmxRequest` for htmx (answer a fragment).
- Errors keep their status: htmx 4 swaps 4xx and 5xx bodies (only 204 and 304 are not), so answer
    `fragment_response(error_view, status_code=404)`, not `200` - and for a refusal with no place in
    the page, `refusal("No such task.", status_code=404)`, which swaps nothing.

```python
from starlette.requests import Request
from starlette.responses import Response

from paive import fragment_response, ui


async def not_found(request: Request) -> Response:
    return fragment_response(ui.message("No such item.", tone="error"), status_code=404)
```

## Placing answers

`update` (`paive`) is the way to answer a request of htmx: the handler says where the answer goes,
application code writes no element id and no swap.

- `update(*changes, status_code=200, navigate=None, changed=None)`: an element with an `id` replaces
    the element of that id in the page (htmx 4 `hx-partial`, `outerHTML`), `Remove(target=)` takes
    one out, `Append(target=, content=[...])` and `Prepend(...)` add nodes at the end (`beforeend`)
    or the start (`afterbegin`) of one, `Open(dialog=)` and `Close(target=)` open and close a dialog, an element which places itself (`ui.toast`) is passed on. The sender is left alone
    (`HX-Reswap: none`), also with a `target` of its own. The changes are placed whatever the
    `status_code` is, so a refused form is `update(form_view(...), status_code=422)`. `navigate`
    is as in `htmx.respond`, or a handler or an `Endpoint`: the page of its route, which has to
    take `GET` (`update(navigate=Endpoint(task_page, task_id=7))`, as
    `Redirect(url=address(...))`); `changed="key"` announces `changed(key)`. The changes are placed
    in order. Nothing to change, an id changed twice the same way, an id replaced, removed, opened or closed and
    changed otherwise too (one `Append` and one `Prepend` of an id are fine), a toast in an
    `Append`/`Prepend`/`Open`, an element without an id, a text or a fragment are a `MarkupError` (an
    `Append`/`Prepend` which renders nothing, or an `Open` of no dialog with an id, is a
    `ValidationError` when made). The
    response is never cached.
- `Open(dialog=ui.dialog(...))` (or `ui.sheet`, `ui.confirm_dialog`, also as the root of a view) shows
    a modal dialog which the answer brings and which leaves the page once closed. `Close(target=)`
    closes the dialog of an id; one the page wrote stays in the page, one which is not open is no
    error. A form in it: refused `update(form_view(...), status_code=422)`, the dialog stays
    open, and opens again when the reader closed it before the answer;
    saved `update(record_view(...), Close(target=EDITOR), ui.toast("Saved."))`. Use `Open` when the
    server decides what is asked, and instead of a dialog for each row; `ui.open_dialog` for a dialog
    of the page, with `load_endpoint=` to open at once with a placeholder. An `Open` replaces a
    dialog of the same id, also one the page wrote: give it an id of its own. The focus returns to
    what had it, else to the sender of the request which opened it, by its `id` when it was replaced
    (give an opener in a view one), else to the `main`. `transition` never fades a dialog.
- `@view(name=None)` makes a function returning one element a `View` with an id of its own
    (`greeting-2fd13b`: the name of the function and a short hash of its module and qualified
    name); a repeated view is keyed in a second step, `_row.keyed(lambda item: item.id)` over a
    `@view` function (the key function gets its first argument; a key is an `int`, a `str` or a
    tuple of them, any other is a `MarkupError`; a text which is no id is hashed from its bytes).
    `View.target()` is the `Target` of the element, `KeyedView.target(key)` takes the key; `View`
    and `KeyedView` are exported types. `name=` pins the id: a derived id changes
    when the function is renamed or moved, and a page loaded before a deploy then holds the old id,
    so the new answers stop updating it.
- The root of a view: a component with an optional `id` (`ui.section`, `ui.card`) is made again with
    the id, so what it derives from it is right; a component which needs one (`ui.region`) takes
    `id=view.target()`; another root gets the id set; one with a different id is a `MarkupError`.
    A component whose `id` names its control (the fields, the choice groups, the selects, the
    editors, `switch`, `slider`, `drop_zone`, `chat_composer`; the list is in `docs/frontend.md`,
    "Answering with `update`") cannot be a root: put it in a container such as `ui.vstack(...)`.
    `update` refuses a toast
    nested inside a changed element: pass it as a change of its own.
- `Action(busy=view.target())` marks the region which the answer replaces `aria-busy` meanwhile,
    in place of the target of the request (the sender when there is none); it may be combined with
    a `target`. `Row(id=)` names a table
    row for `Remove`.
- When the focus was in what a form refused by `update(..., status_code=422)` replaced, the client
  script moves it to the error summary (`autofocus`) or else to the first invalid field. It warns
  in the console when an element to replace is not in the page.
- `Action(target=, swap=)`, `htmx.place`, `htmx.respond` and `fragment_response` remain as the
    lower-level way.

## Server-sent events

`event_stream_response(messages)` answers with a `text/event-stream` which the page receives through
htmx 4's official `hx-sse` extension (vendored as `hx-sse.min.js` and bundled into `paive.js`).
`messages` is an `AsyncIterable[Node | ServerEvent]`; each item is sent as it is produced and the
stream ends when the iterable does.

- A `Node` is rendered on its own - escaped, within the limits of `render` - and sent as an unnamed
    message: the extension swaps it into the target of the connected element by its `hx_swap`.
- `ServerEvent(name=, data="")` is a named message: it is fired on the connected element as an event
    (`event.detail.data` holds `data`, which may have newlines) and swaps nothing. The name is
    checked as an event name, so never CR, LF or NUL.
- Only `event:` and `data:` are written: no `id:` and no `retry:`.
- The page connects with `htmx.div(hx_sse_connect="updates", hx_swap="beforeend")` - a URL relative
    to the page. It opens on `load`; on a guarded page use `hx_trigger=ON_READY`.
    `hx_sse_close=STREAM_END` (`"pv:end"`, written when the stream ends or a message does not
    render) closes it; without it the extension reconnects and replays a finite stream. An error of
    the iterable writes nothing and the client reconnects, so the endpoint may be asked again at any
    time.
- A message which does not render, or holds an inline script or style, ends the stream cleanly (the
    error is recorded, nothing of that message is written, the status has been sent already). An
    error raised by `messages` itself is not caught.
- The response is a haiway `StreamResponse`: `no-store`, `nosniff`, `X-Accel-Buffering: no`, under
    the policy of a fragment.

See `recipes.md` for a live feed.

## Downloads

`download_response(content, *, filename, media_type=None)` answers with a file. `content` is `bytes`
(with a length), `str` (UTF-8, written in the type; a `media_type` naming another charset is a
`MarkupError`), an async iterable of `bytes` (streamed, in the scope of the request, and closed when
the transfer ends) or a `Path` (sent by Starlette, which answers ranges, not conditional requests; a
`Path` which is no file is a `404` when the function is called).

- Always an attachment, with the one `Content-Disposition` the library writes: a plain ASCII name and
    the whole one as `filename*`. Quotes, `;` and `%` are `_` in the plain name and encoded in
    `filename*`; an empty, blank or only-dots name, control or invisible formatting characters, `/`
    and `\` are a `MarkupError`. No `inline`, no `headers=`.
- The type is `media_type`, else the one of the extension of `filename`, else
    `application/octet-stream`.
- Never cached, never sniffed, under `default-src 'none'; sandbox` (it protects the response as
    served, not the file saved to disk). A `HEAD` request runs the handler of a `bytes`, `str` or
    streamed download - the export - and only drops the body.
- `ui.download_button(label, endpoint=handler)` is a link with `download` for a `GET` route: it
    leaves the page and its event streams as they are (a plain link or a redirect to an attachment
    stops the streams in WebKit). A refusal behind a link is not shown to the user, so link only to
    what the page has just listed.
- An export which has to be validated is an action whose handler answers
  `update(ui.toast("Export ready"), navigate=Download(endpoint=Endpoint(export, query=...)))`: the
    route must take `GET` and be of this site; the answer carries the address in a header which the
    script of the page reads (`changed=` is kept) to save the file. A refusal is a toast
    (`refusal(...)`) and nothing downloads. `update(navigate=...)` alone is fine.
- A file of another origin: list the origin in the context, `DownloadSources(origins=("https://files.example.com",))`
    (a `State`, as `Branding`; exactly `scheme://host[:port]`, no path or wildcard, `https` or `http`
    for `localhost`, `127.0.0.1`; a host name, no IPv6 address; duplicates kept once). Its absolute address is then the
    `endpoint` of `ui.download_button` and of `Download` - otherwise a `MarkupError` - and the page
    script saves it through a hidden `iframe sandbox="allow-downloads"`, which keeps the page and its
    streams. `page_policy` adds `frame-src` of those origins. The source must answer
    `Content-Disposition: attachment` (for S3, `response-content-disposition` on the presigned URL);
    otherwise, or when the file is missing, the frame fires `load`, is removed and the toast of
    `Texts.download_failed_text` shows - the only failure it can tell. A source which forbids framing
    fails in Safari: proxy it with `download_response` and an async iterable. A route of this site
    which redirects to the source is not supported: answer with a `Download` of its address.

See `recipes.md` for an export with validation.

## The content security policy

`page_policy(page)` derives the policy from the document, so nothing is listed by hand and nothing
that is not in the page is allowed:

- `script-src` is `'self'` (the linked `assets/paive.js`) plus the `'sha256-...'` hashes of the
    page's inline scripts; `style-src` is `'self'` (the linked `assets/paive.css`) plus the hashes
    of its inline styles.
- The rest is fixed: `default-src 'none'`, `img-src 'self' https: data:`, `font-src 'self'`,
    `media-src 'self'` (plus the origins of the `MediaSources` of the context), `connect-src 'self'`,
    `form-action 'self'`, `base-uri 'none'`, `frame-ancestors 'none'`; and `frame-src` of the origins
    of the `DownloadSources` of the context, when it lists any.
- Audio and video: paive has no component; write `htmx.audio(..., src=...)`, `htmx.video` or
    `htmx.source` (their `src` is checked by the URL policy for resources, `http` or `https`). List
    the other origins the media come from in the context,
    `MediaSources(origins=("https://media.example.com",))` (a `State`, as `DownloadSources`, one rule
    for the origins; a wrong one is a `ValidationError`). No `blob:` or `data:` media.
- `'unsafe-inline'` is never used. A `script` of another origin does not run, since `script-src`
    allows only `'self'` and hashes; frames, and fonts of other origins, are blocked by
    `default-src 'none'` and `font-src 'self'`; media of other origins, by `media-src`. Images may
    be `https:` or `data:`.
- `page_response` is `document_response` of the markup library with this policy, the only way to
    send a `Document`, so a full page cannot leave without one; `page` goes through it. In tests
    read the `Content-Security-Policy` header of the response, or `page_policy(document)`.

## Shared assets

- `shared_routes()` returns the routes of the two assets every page loads: `/assets/paive.css` and
    `/assets/paive.js`, and one route per bundled font file (`/assets/fonts/<file>.woff2`, Fira Sans
    and Fira Code, the defaults of `--pv-font` and `--pv-mono`; a `Branding` overriding both never
    downloads them). `paive.application` includes them at its root only; by hand, and in a router
    mounted below the application, include them in every router that serves pages, so each stays
    mountable on its own (a top-level duplicate in `routes` of `paive.application` is refused, one
    in a mounted router is not). Pages link them below the mount base, as `page_head(base=...)` does
    (`main_css_src(base)` and `main_js_src(base)` give the addresses, versioned by content;
    `MAIN_CSS` and `MAIN_JS` without).
- `paive.css` is the `@font-face` rules of the bundled fonts, the `Branding` tokens of the context,
    `base.css`, the styles of every component, then the application's own `Styles`, last. It follows
    the context, so a changed `Branding` or `Styles` is a new address. `paive.js` is the vendored
    htmx and its `hx-sse` extension followed by the client script. `base.css` also holds the htmx
    indicator styles (`.htmx-indicator` is hidden until `.htmx-request`). A request with the `?v=`
    of the current content is cached for a year and `immutable`, any other is `no-cache`; the `ETag`
    makes asking again a `304`. Both are compressed once and sent as gzip when accepted
    (`Vary: Accept-Encoding`, an `ETag` per encoding). Pages and fragments are not: add Starlette's
    `GZipMiddleware` to the application. The library's styles cannot be replaced: adjust `Branding`
    and add `Styles`.
- `static_route(path, content, media_type)` is a route for fixed content (`CSS` and `JS` are the
    media types). Browsers ask for it again each time and the `ETag` of the content makes that a
    `304` without a body; linked as `f"{path}?v={static_version(content)}"` (`static_version` is the
    first 12 hex characters of the sha256 of the content), it is kept for a year. Do not rely on it
    for code the page must run - that is `htmx.inline_script`.

A setup by hand (with `paive.application` leave `*shared_routes()` out: it adds them):

```python
from collections.abc import Sequence

from paive import CSS, shared_routes, static_route, static_version
from starlette.routing import BaseRoute

PRINT_CSS = "body { color: black }"
PRINT_SRC = f"assets/print.css?v={static_version(PRINT_CSS)}"  # the address to link the file by

ROUTES: Sequence[BaseRoute] = [
    static_route("/assets/print.css", PRINT_CSS, CSS),
    *shared_routes(),
]
```

## Mounting

Pages work under any mount point because their addresses resolve from the request (see Addresses)
and `page` links its assets below the mount base. `mount_base(request)` and `mount_base_of(scope)`
return the prefix the router is mounted at with a trailing slash (`/app/`, `/` when not mounted),
for static assets. Note the page itself must be served at an address whose relative URLs resolve as
intended: a page served without the trailing slash of its mount resolves `hx_get="items"` one level
up.

Mounting a haiway application inside another Starlette application: `Mount` does not run the
lifespan of the mounted application, and haiway needs its `ServerContext` lifespan, so pass it on -
`Starlette(routes=[Mount("/app", app=inner)], lifespan=inner.router.lifespan_context)`. A host with
a lifespan of its own (any API server; FastAPI's `lifespan=`) enters the one of paive inside it:
`async with inner.router.lifespan_context(inner): yield`. Build the paive application with
`paive.application` and mount it (`Mount("/ui", app=inner)`, FastAPI `api.mount("/ui", inner)`):
the host's JSON routes then stay outside `same_origin()` and the paive error pages. Merging paive
into the host's own routes instead must add everything `application` adds (the
`ContextMiddleware` of the `ServerContext` outermost - without it `Branding`, `Texts` and `Styles`
silently take their defaults - then `routing()`, `same_origin()`, `error_handlers()` with
`Exception: server_error` among the `exception_handlers`, `shared_routes()` and the `ServerContext`
lifespan), and then `same_origin()` and the error pages apply to the host's routes too. Prefer mounting. A bare `/ui` is redirected to `/ui/`.

Element ids derived from field names (`pv-<name>`) must be unique in a page: two fields named `q` in
one page (a side search and a filter) give two elements the id `pv-q`; give one another name or an
`id`. Rendering refuses a repeated id with a `MarkupError` naming both elements.

## Addresses

With the `routing()` middleware on the application (`paive.application` adds it; by hand, below
haiway's context middleware), anywhere paive takes an address (`Address = str | Handler | Endpoint`)
the route handler may be passed instead of text, or `Endpoint(handler, task_id=7, query={"tab":
"history"})` for a route with path parameters and a query (values: text, number, or a sequence for a
repeated key). It resolves from the current request to the root-absolute address: root path, current
mount, route path. That is right from a page at any depth and under any mount point.
`Action(endpoint=handler)` infers the `method` when the route takes exactly one (`HEAD` ignored) and
refuses one it does not take; with a text `endpoint` `method` is required. The `current` of
`ui.nav_list` and `ui.nav_tabs` may be a handler: it is compared as text with the `href`s after both
are resolved, so it matches the same handler or the root-absolute address (with mount and root
path), never a relative text address. Links, `ui.filters`, `ui.pagination`, `NavTab` and `LazyTab`
send `GET`: a handler whose route lacks it is refused. A bound method (`Route("/x", obj.handle)`) is
found; resolve while a request is served.

`address(target)` returns the text, for what stays text: `Redirect`, `Location`, `PushUrl`,
`ReplaceUrl` and raw attributes (`hx_get=address(handler)`). Static assets (`ui.image` `src`,
`Branding` and `Logo` sources, the favicon) and the URLs of `PageMeta` stay text: build the assets
from `mount_base(request)`.

Not resolvable, with a `MarkupError` naming why: a handler without a route, one wrapped when routed
(`Route("/x", guard(handler))`), `static_route`, a route below a parametrised mount
(`Mount("/{tenant}")`) or a `Host`, an ambiguous match, path parameters which make a path starting
with `//` or a segment `.` or `..` (a browser would go elsewhere). A path parameter named `query`, `handler` or
`params` cannot be given to an `Endpoint`. Nor can values which the route splits otherwise
(`kind="tar.gz"` of `/{name}.{kind}`). A missing `routing()` raises, naming the fix.

A text address still works. A relative one resolves against the URL of the page, so it is right
only between pages at the same depth: `tasks` from `/tasks/3` is `/tasks/tasks`. A text address to a
page at another depth is built from the mount base, `f"{mount_base(request)}tasks/{id}"`; a
root-absolute `/tasks` is right only for an application which is never mounted.

### Declared handlers

`@screen(path)` (a page), `@fragment(path)` (any other `GET`: a part, a stream, a file) and
`@action(path, method="post")` (or `"put"`, `"patch"`, `"delete"`) declare an async function with its
address; its parameters are read from it, so it takes no `request` (`current_request()` has it).

```python
from typing import Literal

from haiway.starlette import ServerContext
from starlette.responses import Response

from paive import application, declared, page, screen, ui


@screen("/")
async def home() -> Response:
    return page("Home", ui.link("History", href=task_page.at(task_id=7, tab="history")))


@screen("/tasks/{task_id}")
async def task_page(task_id: int, *, tab: Literal["details", "history"] = "details") -> Response:
    return page("Task", ui.link("Home", href=home))


app = application(ServerContext(), routes=declared(home, task_page))
```

- `declared(*sources)` makes the routes, of modules (the handlers defined in them, not imported ones)
    and of single handlers, for `routes=` or a `Mount`, mixed with plain `Route`s as wanted. The
    narrower path is tried first; one method and path declared twice is a `ValueError`. Never
    `Route(path, declared_handler)`, which is refused.
- `{name}` in the path takes its type from the annotation and has no default (`{name:path}` for a
    `str` with `/`, as the client sent it: no safe file path); every other parameter is the query, by the
    types and rules of `bind_form`: a default makes it optional, `X | None` needs `= None`, a sequence is a repeated key, a `bool` is
    `False` when absent whatever its default. A `State` parameter is the query as a form. What
    does not fit is a `404`, unknown keys are ignored. `Sensitive`, `*args`, `**kwargs`,
    positional-only and unannotated parameters are a `TypeError` when declared.
- `handler.at(...)` takes what the function takes and is an `Endpoint` for any `Address`, defaults
    left out (a `bool` which is `True` is written); the handler alone is an address when nothing has to be given. A value no address is
    read back as is a `MarkupError`: a blank text, an empty list where the default has items, a
    `datetime` without a time zone, `"/"`, `"."` or `".."` in the path.
- `@screen(path, parent=tasks)` names the screen above this one. `ui.nav_list` and `ui.nav_tabs`
    without `current=` mark the item with the path of the screen being served, else of its nearest
    ancestor (of more with one path, the one with the same query, or none); `ui.back_link()` leads to
    the parent. What the parent requires is a parameter of the child of the same name, type and
    limits, in the path of the child when it is in the path of the parent: else a `TypeError`. A fragment, an action and a plain `Route` mark nothing: give `current=` there.
- `update(navigate=)` takes a screen: a fragment (place it with `update(view(...))`, or save its file
    with `navigate=Download(endpoint=...)`) and an action are a `MarkupError`, as is a link to an
    action (`ui.button(label, Action(endpoint=...))`).
- In a test call it, `await save_task(submitted, task_id=7)`; a `page` and an answer with addresses need the
    application, see the testing recipe.

The form of an action is its first parameter, a `Submitted` of the `State` which `bind_form` reads:

```python
from haiway import State
from starlette.responses import Response

from paive import FormErrors, Submitted, action, ui, update


class TaskForm(State):
    title: str


@action("/tasks/{task_id}", method="put", limit=65_536, strip=True)
async def save_task(submitted: Submitted[TaskForm], task_id: int) -> Response:
    match submitted.result:
        case FormErrors() as errors:  # answer the form again, from submitted.values
            return update(ui.error_summary(*errors.messages, id="errors"), status_code=422)

        case task:
            return update(ui.toast(f"{task.title} saved", tone="success"))
```

- `limit` (bytes of the whole body) is required with a `Submitted` and refused without one; `strip`
    and `messages` are those of `bind_form`; `messages` may be a function without arguments, called
    for each form, for texts in the language of the request. Urlencoded and multipart forms are both read, by the
    content type. Above the limit is a `413`, no form a `400`, a bad address a `404` with the body
    unread, all without the handler.
- `refused=` of `screen`, `fragment` and `action` answers those three itself:
    `async def files_refused(exc: HTTPException) -> Response | None`, `None` being the standard page
    or toast. It runs in the context of the request (`current_request()`, `Texts`, addresses). The
    body is unread, so answer with the view of the one field, not of the form, and the status:
    `update(files_field("Too large."), status_code=exc.status_code)`. What the function raises, and
    an address no route matches (a text for an `int` in the path), do not come to it.
- `submitted.values` are all the texts as sent (blank ones too), `submitted.files` the files by field.
- `save_task.at(task_id=7)` leaves the form out; a call takes it first:
    `await save_task(Submitted(values={}, files={}, result=TaskForm(title="A")), task_id=7)`.
- Do not read the body again. Without a `Submitted` nothing is read: use `current_request()`.
- `method="delete"` with a `Submitted` is a `TypeError`: htmx sends the fields in the query, so take
    a `State` parameter instead.

## Reading requests

- `current_request()` is the Starlette `Request` of the request being served, the same one for every
    call within it, for code which is not given the handler's `request`. Read its body through it
    or through the handler's `request`, never both: the second gets only what the first left
    unread, and waits until the client disconnects once the first read all of it. A route's `max_body_size` limits it only when the application sets its own `max_body_size`:
    read with a `limit` (`read_body`, `read_form`, `read_multipart`).
    `MarkupError` outside a request, without `routing()` or in a websocket.
- `read_form(request, limit=..., keep_blank_values=False)` reads an urlencoded form into a
    `Mapping[str, str]`, `None` when larger than `limit`. Invalid UTF-8 is replaced, the last value
    wins when a key repeats, fields without a value are dropped unless `keep_blank_values`.
- `read_form_values(request, limit=...)` is the same with every value of a repeated key
    (`checkbox_group`): `Mapping[str, Sequence[str]]`. `read_form` and `read_form_values` answer 400
    (`HTTPException`) for more than 1000 fields and for a body which is not
    `application/x-www-form-urlencoded` (parameters like `charset` are ignored; a body of
    `form(multipart=True)` is read with `read_multipart`).
- `read_multipart(request, limit=...)` reads the body of `form(multipart=True)` with the standard
    library into a `MultipartForm`: `fields` (every value by name) and `files` (`UploadedFile` with
    `name`, `filename`, `content_type`, `data`). `None` when larger than `limit` (which bounds the
    files too). Starlette's `HTTPException` 400 answers a body which is not multipart, has no
    boundary, is malformed, holds a nested multipart or a part with a transfer encoding other than
    `7bit`, `8bit` or `binary`, a part without a name, or more than 1000 parts. A part's header
    block is limited to 8 KiB and all of a body's to 64 KiB; names and filenames are read as UTF-8,
    as browsers send them (a quoted value ends at the next `"`, a backslash is an ordinary
    character, only `%22` is read back as `"`); a bare CR or LF line end, control characters in a
    name or filename and a repeated `name` or `filename` parameter are refused (400). Of `filename*`
    and `filename` the former wins when it decodes to a non-empty name; an empty file input is left
    out of `files`. Parsing runs on the
    event loop and holds about 3 times the body in memory for a file part and about 4 times for a
    text field: choose `limit` for the largest upload accepted.
- `read_body(request, limit=...)` returns the raw bytes, `None` when larger. Use it when the raw
    bytes matter.
- Both refuse a declared `Content-Length` over the limit, or one that is not a non-negative number,
    without reading; otherwise they stream and stop as soon as the limit is exceeded. They return
    `None` and raise nothing for it: the caller answers `413` itself, for instance with
    `refusal("The form is too large.", status_code=413)`.
- Starlette's `request.form()` needs `python-multipart`; for `application/x-www-form-urlencoded` use
    `read_form`.

```python
from http import HTTPStatus

from starlette.requests import Request
from starlette.responses import Response

from paive import fragment_response, read_form, ui
from paive.markup import htmx


async def rename(request: Request) -> Response:
    form = await read_form(request, limit=8_192)
    if form is None:
        return fragment_response(
            ui.message("The form is too large.", tone="error"),
            status_code=HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
        )

    return fragment_response(htmx.p(form.get("name", "")))
```

## Telemetry

paive records into the haiway scope of the request (with `haiway.starlette.application`, the
`server` scope, which already holds route, status and duration); it opens no scope of its own and
records only bounded values: served assets, the kind of every response, an event stream message that
fails to render and a refused body. The names and values are public API and listed in
<https://miquido.github.io/paive/frontend/#telemetry>. Application endpoints get the request
telemetry of haiway; add their own records with `ctx.record_info(...)` inside the handler.

## Error answers

`error_response(request, status_code, /, *, text=None)` (`status_code` 400 to 599, else
`ValueError`) answers a failed request in the shape it can take, never cached:

- a request not made by htmx, a boosted one (`HX-Boosted: true`) or one which replaces the body
    (`HX-Request-Type: full` with an `HX-Target` of `body` or `body#<id>`) gets an error page:
    `page` with the title of the failure, the message and a link to the start of the application
    (`mount_base`), in the `lang` of the `Texts`
- any other request of htmx (one which only selects with `hx-select` too) gets `refusal(text,
    status_code=...)`: an error toast, `HX-Reswap: none`, moved into the toast region of the page
    (htmx 4 swaps an error body like any other, so an empty one would wipe the target)

The words are `Texts.errors`, an `ErrorText`: `not_found` (404), `forbidden` (403),
`method_not_allowed` (405), `too_large` (413), `client_error` (other 4xx), `server_error` (5xx),
each an `ErrorWording(title=, message=)`, and `home_label`; an error page is in the `Texts.lang` of
the context (`"en"`: set it with the translation). `text` replaces the message. The answers use the `Texts` of
the `ServerContext` (a middleware's for the 404 and 405 of the router); the cross-origin `403` is
answered before the middleware of the application, so it has only those of the `ServerContext`.
`error_handlers()` is a mapping for `exception_handlers`: one handler for `HTTPException` (what the
router raises for 404 and 405, the readers of a body for 400, Starlette's `max_body_size` for 413;
a body above the `limit` of a reader is `None`, not an exception) answering
`error_response(request, exc.status_code)` - the detail is not shown, the headers of the exception
(`Allow`) are kept, 204 and 304 get no body. `server_error(request, exc)` is the `exception_handler`
for an unhandled failure: `error_response(request, 500)`, or a plain text 500 should that fail. Do
not register `Exception` or `500` in `exception_handlers` (it would run above the context): that is
what `server_error` is for. While `debug` is on Starlette's debug page replaces `server_error`;
`paive.application` leaves it off unless given.

## Cross-origin protection

`same_origin(*, trusted_origins=())` is a middleware refusing a request which changes something and
which another site sent, with no token (the check of Go's `http.CrossOriginProtection`). It answers
`403` through `error_response`. A request passes when its method is `GET`, `HEAD` or `OPTIONS` (or
it is not HTTP); otherwise by `Sec-Fetch-Site` when present (`same-origin` and `none` pass, any
other value only for a trusted `Origin`), else by `Origin` when present (its host and port equal
those of `Host`, the scheme is not compared, or it is trusted; `null` is refused), and with neither
header (no browser) it passes. `trusted_origins` are `https://app.example.com` or
`http://localhost:3000`: scheme, host and optional port, nothing else, else `ValueError` for an
origin which can never match (a wildcard, an empty label, a port with a leading zero or none, an
IPv6 address not bracketed and written as a browser writes it, an IPv4 address not in dotted
decimal) - also for the default port of the scheme (`https://x:443`) and a host which is not ASCII
(write punycode). Behind a proxy over plain HTTP the proxy has to forward the original `Host`.

## Wiring an application

Provide `Branding` (and the one `Styles` of the application, if it has styles of its own) as state
of the context, and build the application with `paive.application`:

```python
from haiway.starlette import ServerContext
from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Route

from paive import Branding, application, page
from paive.markup import htmx


async def home(request: Request) -> Response:
    return page("Home", htmx.h1("Home"))


app = application(
    ServerContext(Branding()),
    routes=(Route("/", home),),
)
```

`application(context=None, /, *, routes=(), middleware=(), origin_check=same_origin(),
exception_handler=None, **extra)` is `haiway.starlette.application` with the routes of
`shared_routes()` (after `routes`), the `routing()` middleware, the `origin_check` (`same_origin()`;
`same_origin(trusted_origins=[...])` to trust other sites, `None` to leave it out), then the
`middleware` given, and `error_handlers()` merged with the `exception_handlers` given (the
application's own win) and `server_error` as the `exception_handler`. `extra` (`debug`,
`max_body_size`...) goes to Starlette unchanged; `debug` is `False` unless given. It raises
`ValueError` for an `origin_check` which is not a `SameOrigin` (what `same_origin(...)` returns) or
`None`, a `routing()` or `same_origin()` in `middleware`, a route of `shared_routes()` in `routes`, an `Exception` or `500` key in
`exception_handlers` (use `exception_handler=`), and a `lifespan` (the context owns it: put what
starts and stops with the server into the `ServerContext`). For a setup of your own, wire the same
parts into Haiway's application by hand:
`routes=(*routes, *shared_routes())`, `middleware=[routing(), same_origin()]`,
`exception_handlers=error_handlers()`, `exception_handler=server_error`.

`ServerContext` state is propagated into every request scope; `ctx.state(Branding)` and
`ctx.state(Styles)` read it inside handlers.
