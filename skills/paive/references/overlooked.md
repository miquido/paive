# Easily overlooked features - check here before writing it yourself

paive ships small pieces that agents tend to reimplement with strings, JavaScript or hand-rolled
helpers. If you are about to write the thing in the left column, use the right one instead. Names
live in `paive` unless a module is given in the row (components are `ui.<name>`, their types and
constants are in `paive.components`); verify signatures with `help(...)`.

## Instead of ... use ...

| About to write                                                                | Use                                                                                                                                                                                           |
| ----------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| HTML in a string, an f-string or a template file                              | the `htmx` namespace of `paive.markup`; text is escaped for you                                                                                                                               |
| `htmx.unsafe(...)` to get raw HTML in                                         | build the nodes; if the markup really is trusted static text, ask first - it is the one bypass                                                                                                |
| `onclick=`, `style=`, `hx-on`, `js:` values, filter expressions               | htmx attributes plus a server answer; `htmx.style` for looks; `htmx.inline_script` when script is unavoidable                                                                                 |
| a `<style>` block or CSS file for the app's looks                             | `htmx.style(...)` constants, declared in `Styles`; a page has no stylesheet parameter and the library's base and component styles cannot be replaced - adjust `Branding` tokens               |
| a colour or spacing literal that repeats                                      | the `--pv-*` tokens: `var(--pv-accent)`, `var(--pv-gap)`; override them in `Branding(variables=...)`                                                                                          |
| a dark mode switch                                                            | `Branding(variables={token: LightDark(light=, dark=)})` and `page(theme="dark")` (`data-theme` on `html`); the theme already follows `prefers-color-scheme`                                   |
| a `<script src=...>` or CDN script                                            | `htmx.inline_script(text, data=...)` through `page(script=...)`, the text read from a packaged file with `importlib.resources`; a script of another origin does not run under the policy      |
| a hand-written `Content-Security-Policy` header                               | `page(...)` (or `page_response(document)`, `page_policy(document)`); it is derived from the page                                                                                              |
| `Response(htmx_string, media_type="text/html")`                               | `fragment_response(node)` (or `htmx.respond(...)` of `paive.markup`); a `Document` goes through `page_response` only, and a page is `page(...)`                                               |
| `Cache-Control: no-store` and `nosniff` by hand                               | `no_store(response)`; `page`, `page_response`, `fragment_response` and `htmx.respond` already apply it                                                                                        |
| `HX-Trigger`, `HX-Redirect`, `HX-Retarget`, `HX-Push-Url` headers by hand     | `htmx.respond(node, trigger=, navigate=Redirect(...)/Location(...)/"refresh"/PushUrl(...)/ReplaceUrl(...)/"keep", retarget=, reswap=, reselect=)` (all in `paive.markup`)                     |
| `<meta>` and `<link>` tags for description, favicon, canonical, link previews | `PageMeta(...)` as `meta=` of `page(...)` / `page_head(...)`                                                                                                                                  |
| `request.headers.get("HX-Request")`                                           | `htmx.request(request)` (`paive.markup`): `None` or an `HtmxRequest` with `partial`, `boosted`, `target`...                                                                                   |
| a custom event name for refreshing a view                                     | `changed(key)` in the response and `on_changed(key)` in the trigger (`paive.pages`); for a region, `ui.region(..., refresh=Refresh(endpoint=, on=key))` (`paive.components`)                    |
| `target=` and `swap="beforeend"` / `"afterbegin"` to add to a list              | `update(Append(target=view.target(), content=[...]))` or `Prepend(...)` (`paive`): only the new nodes travel                                                                                   |
| an element with `hx_get` and `hx_trigger="load"` for content which comes later | `ui.lazy(*placeholder, endpoint=)`: asked once, replaced by the answer                                                                                                                        |
| a plain link, `Redirect` or `Response(..., headers={"Content-Disposition": ...})` for a file | `download_response(content, filename=)` (the one writer of the disposition) reached by `ui.download_button(endpoint=)` or, after validation, `update(navigate=Download(endpoint=))`: a plain link to an attachment stops the live streams of the page in WebKit |
| a polling loop or a hand-written `EventSource` for live updates               | `event_stream_response(messages)` with `ServerEvent`, and `hx_sse_connect` / `hx_sse_close` on an element (`hx_trigger=ON_READY` on a guarded page)                                           |
| a loading trigger for page content                                            | `hx_trigger=ON_READY` (`paive.pages`), and `"load"` for content swapped in later                                                                                                              |
| a form written field by field for a `State`, and filled from an instance by hand | `ui.model_form(State, ...)` (or `ui.fields_of(State, ...)` for your own layout), `form_values(state)` |
| hand-written parsing of a form into a typed object, one error at a time       | `bind_form(State, values)`: every error at once as `FormErrors` (`*messages` goes to `ui.error_summary`), `FieldError` for your own messages                                                     |
| `request.form()`, `await request.body()`                                      | `read_form(request, limit=...)` / `read_form_values` / `read_multipart` / `read_body(request, limit=...)`, `None` above the limit                                                             |
| `request.base_url` or a hand-prefixed absolute URL                            | `routing()` and a handler or `Endpoint` as the address; `address(...)` for text; `mount_base(request)` for static assets                                                                                          |
| a route serving a CSS or JS string                                            | `static_route(path, content, media_type)` (`CSS`, `JS`) with ETag and caching; the stylesheet and script of the pages come from `shared_routes()`                                             |
| reading a packaged asset with `open()`                                        | `importlib.resources.files(package).joinpath(name).read_text(encoding="utf-8")`                                                                                                               |
| a regex over URLs coming from data                                            | `check_url(value, policy)` (`paive.markup`) with `"link"`, `"resource"`, `"image"`, `"icon"` or `"local"`                                                                                     |
| a regex over CSS declarations or identifiers                                  | `check_declaration(name, value)`, `check_identifier(value)` (`paive.markup`)                                                                                                                  |
| a button that fires a request with attributes by hand                         | `ui.button(label, Action(endpoint=..., method=..., target=...))`; a form is `ui.form(...)` with `ui.field`, `ui.checkbox`, `ui.select`, `ui.text_area` (`Action` and `Target` are in `paive`) |
| an element id repeated as `"#x"` and `"x"`                                    | `Target(id="x")` (`paive`, `paive.components`): `.id` on the element, the `Target` itself as `target=`                                                                                        |
| an element id and `swap="outerHTML"` written to place an answer             | `@view` and `update(...)` (`paive`): the id comes from the view, the swap from `update`; `Remove` takes an element out                                                                      |
| a `<label>` plus `<input>` plus error span                                    | `ui.field(label, name=..., error=...)`, `ui.checkbox`, `ui.select`, `ui.text_area`, `ui.checkbox_group`, `ui.radio_group`, `ui.switch`, `ui.slider`, `ui.file_field`                          |
| a date picker written in JavaScript                                           | `ui.date_field(label, name=..., picker="calendar")`, in the language of `Texts.calendar`                                                                                                      |
| a script or button which shows a password                                     | `ui.password_field(label, name=...)`                                                                                                                                                          |
| a filter chip with a dropdown, a "Clear all" link | `ui.filter_button(label, name=..., options=..., value=...)` in `ui.filters`, which writes "Clear all" by itself |
| a double-submit guard                                                         | `form(...)` and `button(...)` drop a repeat while the request runs (`hx_sync`); `Action(disable=...)` disables something                                                                      |
| a table, tabs, filter bar, stat tiles                                         | `ui.table`, `ui.nav_tabs`, `ui.tabs`, `ui.filters`, `ui.stats`/`ui.stat`, `ui.columns`, `ui.code_block`, `ui.card`, `ui.message`, `ui.badge`                                                  |
| a flash message or a toast script                                             | `ui.toast(text, tone=...)` in any response, `ui.toast_region()` (part of every `page(...)`)                                                                                                   |
| a modal                                                                       | `ui.dialog(..., id=target)` and `ui.open_dialog(label, target=target, load_endpoint=...)`                                                                                                      |
| a script which opens a dialog with an answer, or closes it once a form is saved | `update(Open(dialog=ui.dialog(...)))` and `update(record_view(...), Close(target=...))` (`paive`) |
| page arithmetic (`ceil`, offsets, previous/next)                              | `Paging(total=, per_page=, number=)`: `count`, `slice(items)`, `previous`, `next`; `ui.pagination(...)` draws it; `ui.load_more(...)` for a list that grows                                   |
| an edit-in-place swap of a value and a form                                   | `ui.editable(...)` and `ui.edit_form(...)` of one `Target`                                                                                                                                    |
| `f"{n:,}"`, a timestamp `strftime` in views                                   | `paive.formatting`: `number`, `decimal`, `percent`, `moment`, `time_of`                                                                                                                                  |
| a flexbox `style=` or a CSS grid for layout                                   | `ui.vstack`, `ui.hstack` (`ui.spacer`), `ui.flow`, `ui.grid`, `ui.scroll_area`, `ui.button_group`                                                                                             |
| a dropdown of actions, a kebab menu                                           | `ui.menu(label, MenuAction(...), MenuLink(...), "separator", id=...)`                                                                                                                 |
| per-field "is this valid" JavaScript                                          | `validate_endpoint="endpoint"` on `ui.field`/`ui.select`/`ui.text_area` and `ui.error_summary` for a refused submit                                                                                    |
| a "load more" button or an intersection observer                              | `ui.load_more(endpoint=..., container="li")`                                                                                                                                                      |
| wiring `shared_routes()`, `routing()` and the error handlers into every application | `paive.application(ServerContext(...), routes=[...])`: Haiway's application with those, `same_origin()` and `server_error` added                                                                  |
| a CSRF token, or a check of `Origin` by hand                                  | `same_origin(trusted_origins=...)` (added by `paive.application`): `Sec-Fetch-Site`, else `Origin` against `Host`, no token                                                                       |
| a 404 or 500 page, or a refusal of a request of htmx with an empty body       | `error_response(request, status_code)` and `error_handlers()`/`server_error` (what `application` registers); `refusal(text, status_code=...)` in a handler; the words are `Texts.errors`          |
| an `input type=number`, `date`, `time`, `datetime-local`, `month` or `week` with the value written as text| `ui.number_field` with numbers, `ui.date_field`, `ui.time_field`, `ui.datetime_field`, `ui.month_field`, `ui.week_field` with `date`, `time` and `datetime` values; `bind_form` reads a `datetime` in the `Formats.time_zone`                                        |
| a drag-and-drop file uploader                                                 | `ui.drop_zone(label, name=..., accept=, max_size=, max_files=)` in a `ui.form(multipart=True)`, read with `read_multipart`                                                                        |
| a list of events grouped by day, a feed which pages and streams               | `ui.timeline(*entries, label=, more_endpoint=, live_endpoint=)` with `TimelineEntry` and `ui.timeline_entries(...)` for the answers                                                                                 |
| a diagram of nodes and arrows, a pipeline or a dependency graph               | `ui.graph(*nodes, links=, label=, direction=, live_endpoint=)` with `GraphNode(key=, label=, content=)` and `GraphLink(start=, end=, label=, tone=, line=)`: the server lays it out, the script draws the arrows |
| comparing two versions of a text                                              | `ui.text_diff(old, new, label=...)`: side by side, changed words marked (a mostly different line whole), unchanged runs folded                                                                |
| Markdown, JSON or code rendering with a package                               | `ui.markdown`, `ui.json_view`, `ui.json_block`, `ui.key_values`, `ui.code_block(copy=True)`; `ui.json_editor` with `parse_json_field`; `ui.markdown_editor`                              |
| a charting library or hand-drawn SVG for bars and lines                       | `ui.bar_chart`, `ui.grouped_bar_chart`, `ui.line_chart`, `ui.donut_chart`, `ui.sparkline`; `paive.markup.svg` for drawings of your own                                                        |
| a chat widget, a progress bar, a spinner, an empty list                       | `ui.chat_log`/`ui.chat_message`/`ui.chat_step`/`ui.chat_notice`/`ui.chat_composer`/`ui.typing`; `ui.progress`, `ui.meter`, `ui.spinner`, `ui.skeleton`, `ui.empty_state`                                                      |
| a `try`/`except` around an unchecked attribute value                          | none: values are checked when the element is built, and `MarkupError` is a programming error to fix, not to catch (except for data you pass to `check_url`)                                   |

## Features people forget

- **The type checker is part of the API.** Elements, attributes, CSS properties and swap/trigger
    modifiers are typed; a pyright error on `htmx.div(...)` is the library refusing something.
- **`css=` takes a list** of styles, so variants are `css=[BASE, DANGER]`; `None` and `False` mean
    no style.
- **`class_=` takes a list** too and skips `None` and `False`: `class_=["row", selected and "on"]`.
- **`htmx.fragment(...)`** answers with siblings and no wrapper: a view and its toast.
- **`hx_swap_oob`** (as `ui.toast` uses it) places a part of a response elsewhere;
    `htmx.place(target, *children, swap=...)` does it with its own target and swap (`swap="delete"`
    removes), and is preferred.
- **`htmx.json_script(id, data)`** hands JSON to a script of the page without building script text.
- **`Document.inline_sources()`** lists the hashes the policy of a page is made of, for tests.
- **`paive.components.STYLES`** is always in the stylesheet: do not declare or merge it, declare
    only your own `Styles`.

## Pitfalls of the components

- **A live `validate_endpoint=` answer echoes `value=`.** The answer replaces the whole field with
    `outerHTML`; built without the `value=` that was sent, the field comes back empty. Build it with
    the same function, `validate_endpoint=` and `id` as the page does, with an `error=` when wrong.
- **Ids are unique in a page**: the same `name` in two fields, two chat composers (`id=`), two menus
    (`id` is required: one per row), two `ui.tabs`, and a figure chart shown twice (`id=`; the
    sparkline has none) - or the labels, hints and descriptions point at the same control.
    Rendering refuses a repeated id with a `MarkupError` which names both elements.
- **Every accessible name must be filled**: a `label`, `legend`, `title` or button text which is empty
    or blank is a `MarkupError` (an optional one is checked only when given; leave it out instead).
    The name of an item (`Option`, `NavItem`, `Tab`, `Crumb`, `BulkAction`, `AccordionItem`,
    `MenuAction`...) is checked by its type: a blank one cannot be built. A text override for a
    part which is not written (`copy_label` without `copy=True`, `new_tab_text` without
    `external=True`, `remove_label` without `remove`, `select_label` without a `selection`,
    `required_text` without `required=True`, `dismiss_label` of a fading toast) is a `MarkupError`.
- **A toast-only answer needs `swap="none"`** on the request: the answer is then just
    `ui.toast(...)` and nothing is swapped into the target. Otherwise the toast moves out of band
    and the rest of the answer is swapped as usual.
- **`reset=True` resets only after the form's own successful submit** of what was sent: not after a
    live `validate_endpoint=` check, an editor preview or a button's request inside it, not after a refused
    (4xx) answer, and not when the user edited the form while the request ran.
- **`bind_form` reads a form into a `State`; `ui.model_form` / `ui.fields_of` write it.** A blank value
    (empty or whitespace only) is absent and a `bool` is a checkbox (`False` when absent, never
    `bool | None`); every error is collected. A form built from a `State` is the `State`: an optional
    field with a default other than `None` cannot be cleared back to `None`, and a `Sensitive` field
    left blank on editing becomes its default - declare `Annotated[str | None, Sensitive] = None` and
    read `None` as "keep". A `Sequence`/`Set` shown as a `ui.value_list` or a checkbox group can be
    cleared whatever its default: the control sends its key under `pv-lists`, and a list so named
    with no value binds empty - a list written by hand without that key reads as absent, so its
    default. Its words are `labels` (`FieldText`), never the names of the attributes.
    An error of the form as a whole (`FieldError` without `field` from `__init__`) is `errors.form`,
    not in `errors.fields`. Limits are `Annotated[str, Length(...)]` / `Annotated[int, Bounds(...)]` on the
    type (`Annotated` outermost, as haiway requires; `Control(...)` is the marker for a text area
    and `autocomplete`; the focus is the `autofocus=` of the call), not verifiers: a `Length` is checked before the verifiers, and
    `bind_form(..., strip=True)` is the way to drop surrounding whitespace. A field with a limit and
    no `hint` of its own gets a default hint ("Characters: at most 80"; `BindingText.hint_*`; a
    given `hint` replaces it whole).
- **`read_form` keeps the last value of a repeated key.** A `checkbox_group` (or any repeated
    `name`) is read with `read_form_values`; a form with a `file_field` is `ui.form(multipart=True)`
    read with `read_multipart` (`fields` and `files`), never `read_form`.
- **A refused form is answered with `422` and the form again**, `error_summary` included, with
    `native_validation=False` when the server's errors must be seen (the browser would otherwise
    stop the submit first).
- **The error of a field is plain text**, only a `validate_endpoint=` field's is an alert: do not add
    `role="alert"` of your own.

## Before adding a dependency

- A template engine (Jinja2...): paive is the template engine. Pages are Python.
- A CSS-in-JS or utility CSS framework: `htmx.style` and the tokens are the styling system.
- A JavaScript widget library (toasts, modals, pagination, inline edit): the components cover them
    with htmx and native elements.
- A form-parsing package for urlencoded or multipart bodies: `read_form`, `read_form_values`,
    `read_multipart`.
- A Markdown renderer, a JSON viewer, a charting library: `ui.markdown`, `ui.json_view`, the `ui`
    charts.
