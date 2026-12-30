# Examples

Two runnable applications, both written only with paive, haiway and Starlette. They are not part of
the package: the wheel and the source distribution do not ship them.

## `hello.py`

The quick start of the main README, verbatim: a page, a view replaced by `update` and the shared
assets. From the root of the repository:

```bash
uv run --with uvicorn uvicorn examples.hello:app
```

With paive installed from PyPI (`pip install paive uvicorn`), copy the file as `hello.py` and run
`uvicorn hello:app`.

## `showcase/`

A small admin of tasks, kept in memory, which uses every component of the `ui` namespace at least
once and the main features of the library:

- navigation: `nav_list` in the side column of the page (`page(side=PageSide(...))`, collapsed
    behind a Menu button on narrow screens, and to its icons by its button from 900px:
    `collapse=SideCollapse()`), `breadcrumbs`, `nav_tabs`, a `search` above the header with the theme
    and language links (content which does not fit the strip of a collapsing side column), and a
    member row (`list_row` with an `avatar`) at the bottom of the side column
- a list with `filters` of `filter_button`s, a sortable `table`, `pagination`, and an activity
    `timeline` grouped by day, with older entries paged in (`more_endpoint`) and new ones streamed (`live_endpoint`)
- `/activity` also exports: `download_button` saves the whole activity as CSV (`download_response`) while
  the live feed goes on, and a form with a number of rows answers with `Download` - or a toast when
  the number is refused, and nothing is downloaded
- `/activity` also saves files of another origin, listed in the `DownloadSources` of the context
    (`common.FILES_ORIGIN`: the same server under another name, which stands for a file server - the
    environment variable `SHOWCASE_FILES_ORIGIN`, `http://localhost:8000` by default, as `make
    examples` serves on port 8000 and the pages are at `127.0.0.1`; the browser tests set it for
    their port): a `download_button` and a `Download` answer to it, a missing file (a toast, as the
    frame the file is saved through fires `load`), and an origin which is not listed (refused by the
    server)
- `/flow`: a `graph` of a release pipeline (branches, a retry which closes a cycle, a link which
    skips a rank, dashed links, two links between the same stages) whose buttons (with ids of their own, so the focus returns) answer with
    `update(view(...))`, a link back over several ranks, and whose stages are picked by their title
    or a click in them (`GraphNode(action=)`, answered with the graph with `current=`), a second
    graph, laid out left to right, which a stream (`live_endpoint`) morphs in place, with a field for
    a note which the messages keep and the Build stage current in each, the last of them changing
    only a link, a graph of jobs in a viewport whose jobs are picked (one holds a graph of its own,
    a click in which picks the job),
    and a third graph, "Services", which the user changes: a form adds a service (with the one it
    depends on) and a button in each node removes it, the form answered again with the choices of the
    services there are (`update(views.services(), views.service_form(...))`, a refused name in the
    field), the graph with no nodes when the last one is gone. The form is built from a `State`
    (`ui.model_form(ServiceForm, ...)`, its words in both languages, its choices the services there
    are)
- `/lab`: a sound of the own site (`htmx.audio`; the files origin is listed as `MediaSources`), a
    `waterfall` of a request (nested spans, an error, a row which opens), and a trace built from flat
    records (a span whose parent is missing becomes a root) whose rows are buttons: a click answers with
    `update(trace(key), span_panel(key))`, the span current and its attributes and events in a panel,
    the profile form, which lays out the controls of `ui.fields_of(Profile, ...)` by hand (a `Length` and an
    `autocomplete` on its name, a text area for the bio by `Control(lines=3)`, a `Bounds` on the
    age), and the notes form, a `ui.model_form` whose
    saved answer is `update(notes_view(), note_form())` and whose refusal is the form with a `422`,
    and a contact edited in a dialog an answer opens (`Open`), which the answer of a saved form closes
    (`Close`), with a `confirm_dialog` opened above it, and a `sheet` at each side whose refused form
    answers with a toast
- the handlers are declared: a page is a `@screen` with its `parent=`, from which the side navigation
    marks its item, and what a page asks for is a `@fragment`, their parameters typed (the query of
    the list of tasks is the `State` `data.Query`) and their addresses written with `.at(...)`
- what changes something is an `@action`, its form a `Submitted` with a `limit=`: the page and the
    live check of a field share one `State`. The message of the chat is read by hand, as its composer
    shows why it was refused
- one handler is not declared, `lab.chosen`, which answers a `GET` and a `DELETE`: `app.py` lists it
    as a plain `Route`, the fallback for what a declaration does not say
- `/lab/handbook`: three screens, a
    `nav_list` which marks the item of the screen, or of its parent, without `current=`, and a
    `back_link` in a `header_bar`
- `/authorization` (`authorization.py`, its in-memory data `roles.py`): `nav_tabs` of whole pages (Roles,
    Bindings, Effective permissions, each with an icon and an address of its own), a `table` of roles
    with a live `search` filter and the open role current, and an editor which is a `form` of one
    `checkbox_set` for each group of permissions (`DescribedOption`, a head box and a count), a
    sticky `form_actions` with a `confirm_dialog` to delete, an `unsaved_status` and a Discard button,
    saved as a `Submitted` and answered with `update(...)` of the list and the editor
- a form answered with a `422` of a summary and the form (`bind_form`), a field checked live
    (`validate_endpoint`), a due date (`date_field`), attachments dragged in (`drop_zone`,
    `read_multipart`), a title edited in place (`editable`, `edit_form`)
- dialogs, sheets and confirmations, a `menu` for every row, a `popover` and a `tooltip`
- tabs with a lazily loaded one, toasts and a list refreshing itself on `changed`
- answers placed by `update`: the list of tasks and the task form are `@view`s which the handlers
    replace whole, a deleted task's row (`Row(id=)`) is taken out with `Remove`, and `Action(busy=)`
    marks the list while a sort or a bulk action runs
- charts, a text diff, Markdown with a preview, a JSON editor and viewer
- a chat with a composer, and live feeds of server-sent events
- `application` with its error pages, `page(theme=...)`, `Guard`, `PageMeta`, `static_route` with
    `static_version`, own `Styles`

Open `/lab` for the components no other page has use for - among them `time_field`,
`datetime_field`, `month_field` and `week_field`, a `date_field` with the calendar of paive
(`picker="calendar"`), a maintenance planned from two moments, whose refused form shows each date
and time as it was sent, `load_more` in a list, and an action which
`refusal` answers with a toast - and from there `/guarded`, a page rendered hidden which shows
itself with its own script. Add `?theme=dark` to any page, or use the links of the side menu: the
theme lasts for that request only, it is not stored.

From the root of the repository:

```bash
make examples   # runs the showcase only
# or
uv run uvicorn examples.showcase.app:app --reload
```

then open <http://127.0.0.1:8000> (`uvicorn` is a development dependency of the repository). With
paive installed from PyPI, copy the `showcase` directory and run `pip install paive uvicorn` and
`uvicorn showcase.app:app --reload`.

The modules are short on purpose: `app.py` holds the application and its routes
(`declared(pages, actions, authorization, lab)`, one plain `Route` and the static files), `pages.py`
and `actions.py` the handlers (what is read, what changes), `views.py` what several pages share,
`data.py` the tasks and `roles.py` the roles (the handlers and views of that page are
`authorization.py`), and `lab.py` the rest of the components.

## Browser tests

The showcase is also what the browser tests drive: `e2e/` holds the Playwright specs (focus after
swaps, toasts, dialogs, menus, tabs, forms, nested links, and axe checks of every page in both
colour schemes). From the root of the repository, once:

```bash
npm ci
npx playwright install chromium webkit
```

and then `make e2e`, which starts the showcase on port 8765 itself (or reuses one already running
there, outside CI) and runs Chromium and WebKit against it. The tasks are kept in memory, so the
tests run one at a time and each asserts only on the tasks it made. CI runs them in the `browser`
job and keeps `playwright-report/` and `test-results/` as artifacts.
