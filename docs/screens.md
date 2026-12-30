# Screens

A screen is a page of the application, declared where it is written: an async function with its path
and its typed parameters. Two more kinds of handler complete it: a fragment is anything else a page
asks for, and an action changes something. Together they are the application: given a module,
`declared` serves every handler in it, so there is no list of routes to keep in step.

```python
from collections.abc import Sequence
from typing import Annotated, Literal

from haiway import State
from haiway.starlette import ServerContext
from starlette.responses import Response

from paive import Action, Bounds, action, application, declared, page, screen, ui, update


class Query(State):
    q: str = ""
    page: Annotated[int, Bounds(min=1)] = 1
    tags: Sequence[str] = ()


@screen("/")
async def tasks(query: Query) -> Response:  # /?q=release&page=2
    return page("Tasks", ui.link("History", href=task_page.at(task_id=7, tab="history")))


@screen("/tasks/{task_id}")
async def task_page(task_id: int, *, tab: Literal["details", "history"] = "details") -> Response:
    return page("Task", ui.button("Delete", Action(endpoint=delete_task.at(task_id=task_id))))


@action("/tasks/{task_id}", method="delete")
async def delete_task(task_id: int) -> Response:
    return update(navigate=tasks)


app = application(ServerContext(), routes=declared(tasks, task_page, delete_task))
```

Every address in it is a handler. `task_page.at(task_id=7, tab="history")` is
`/tasks/7?tab=history`, and a type checker refuses `task_page.at(id=7)`.

## The three kinds

| Declared with     | What it is                                                               | Method                                           | Answers with                                                                                    |
| ----------------- | ------------------------------------------------------------------------ | ------------------------------------------------ | ----------------------------------------------------------------------------------------------- |
| `@screen(path)`   | A page, which a link leads to and which a reload shows again             | `GET`                                            | `page(...)`                                                                                     |
| `@fragment(path)` | What a page asks for and is no page: a part of it, a live stream, a file | `GET`                                            | `update(...)`, `fragment_response(...)`, `event_stream_response(...)`, `download_response(...)` |
| `@action(path)`   | A change, or a request with a body                                       | `POST`, or `method="put"`, `"patch"`, `"delete"` | `update(...)`, `event_stream_response(...)`                                                     |

- The kind says the method and the role, not what the answer holds: a live feed is a fragment, and a
    chat message which is answered with a stream is an action
- The decorators make a `ScreenHandler`, a `FragmentHandler` and an `ActionHandler`: the types to
    annotate with where a function takes or returns a handler
- Every handler returns a `Response`. An element alone is not accepted, as it could be placed in
    more than one way: [`update(...)`](frontend.md#answering-with-update) places it by its id, the
    one a `@view` has
- A page and the change of what it shows can share an address: `@screen("/tasks/{task_id}")` and
    `@action("/tasks/{task_id}", method="put")`
- The function is given no request: `current_request()` is the one being served

## Parameters

A parameter which the path names is read from the path, any other from the query.

- One of the path is written `{name}`, its type being the annotation (`{name:path}` for a `str` with
    `/`: what the client sent, `..` included, not a safe path of a file), and has no default
- One of the query is required without a default, and `X | None` needs `= None`. The types and the
    rules are those of [`bind_form`](components.md#forms-and-validation): a blank text is absent, a
    sequence is a repeated key, `Length` and `Bounds` apply, and a `bool` is `True` when it is in
    the query and `False` when not, whatever its default
- One which is a `State` is the query read as a form, for a filter form or a list with many
    settings, as `query` above
- One marked `Sensitive` (of haiway, for a password) is refused, as an address is kept in histories
    and logs

A value which does not fit is answered `404`, as a page or a toast; other keys of the query are
ignored. A `State` can refuse values which do not go together in its `__init__`: a `FieldError` is a
`404` too, while a plain `ValueError` is taken for a failure of the application, a `500`. A handler
can [answer the `404` itself](#an-answer-of-its-own-to-a-refusal).

## Addresses

`handler.at(...)` takes what the function takes and is an address wherever paive takes one: `href`,
`endpoint`, `current`, `update(navigate=...)`. The handler itself is one when nothing has to be
given. Where only a text is taken, as by the `push_url` of an `Action`, give `address(...)` of it.
See [Addresses](frontend.md#addresses) for how an address is found.

- What equals its default is left out of the address, but for a `bool` which is `True`: one left out
    is read as `False`
- The address is read back as the values given, or is refused with a `MarkupError`: an address holds
    no blank text, no empty list where the default has items, no `datetime` without a time zone (one
    with a zone is written in UTC). Validate the text of a user before it is written into one
- An `Endpoint` of a declared handler written by hand is refused when the handler would not read it:
    write it with `.at(...)`

## Serving

`declared(...)` makes the routes, for `routes=` or a `Mount`. In an application of more than one
module give it the modules, `declared(task_screens, people_screens)`. Plain routes stand beside
them: `routes=[Route("/health", health), *declared(task_screens, people_screens)]`.

- A module gives every handler defined in it, not one it imports, nor one made by a factory of
    another module: give that one by its name
- The narrower of two paths which match is tried first (`/tasks/new` before `/tasks/{task_id}`),
    whatever the order of the declarations. Two handlers of one method at one path are refused
- Both hold within one call of `declared`. Between two calls, and beside plain routes, the first
    route of the list which matches answers, so give all the handlers of an application to one call,
    and put a plain route before a declared path which matches it too
- Declaring serves nothing by itself: a handler which is not given to `declared` has no address

## The screen above

A screen can name the screen it is below, `parent=`. From it the navigation of the application marks
the right item, and a link leads back:

```python
from haiway.starlette import ServerContext
from starlette.responses import Response

from paive import Node, application, declared, page, screen, ui
from paive.components import NavItem


def shell(title: str, *content: Node, leading: Node = None) -> Response:
    main = ui.nav_list(  # no current=: the screen being served tells it
        NavItem(label="Projects", href=projects),
        NavItem(label="Reports", href=reports),
        label="Main",
    )
    return page(title, main, ui.header_bar(title, leading=leading), *content)


@screen("/")
async def projects() -> Response:
    return shell("Projects", ui.link("Project 7", href=project.at(project_id=7)))


@screen("/reports")
async def reports() -> Response:
    return shell("Reports")


@screen("/projects/{project_id}", parent=projects)
async def project(project_id: int) -> Response:  # "Projects" is marked
    return shell("Project", leading=ui.back_link())


@screen("/projects/{project_id}/tasks/{task_id}", parent=project)
async def project_task(project_id: int, task_id: int) -> Response:  # back to the project
    return shell("Task", leading=ui.back_link("Project"))


app = application(
    ServerContext(), routes=declared(projects, reports, project, project_task)
)
```

- `ui.nav_list` and `ui.nav_tabs` without `current=` mark the item whose path is that of the screen
    being served, with its path parameters; else the item of its nearest ancestor. Of more items
    with that path the one with the same query is marked, or none. A `current=` which is given wins.
    Nothing is marked by itself while a fragment, an action or a handler of a `Route` answers
- A parameter the address of the parent cannot do without is a parameter of the child too: of the
    same name and type, with the same limits, and in the path of the child when it is in the path of
    the parent. Else the declaration is a `TypeError`. The other parameters of the parent have their
    defaults
- A request made by hand may have a value which no address of the parent holds, such as `..` in the
    path: `ui.back_link()` answers it `404`
- `ui.back_link()` without a parent to lead to is a `MarkupError`; `ui.back_link(href=...)` leads
    anywhere, from any handler
- Breadcrumbs are not made from it, as a screen declares no title: write `ui.breadcrumbs`

## Forms

An action which is sent a form takes it as its first parameter, a `Submitted` of the `State` it is
read as, and says with `limit` how many bytes it reads:

```python
from collections.abc import Mapping, Sequence

from haiway import State
from haiway.starlette import ServerContext
from starlette.responses import Response

from paive import (
    FormErrors,
    Node,
    Submitted,
    action,
    application,
    declared,
    page,
    screen,
    ui,
    update,
    view,
)


class TaskForm(State):
    title: str


@view
def task_form(task_id: int, values: Mapping[str, Sequence[str]], error: str | None) -> Node:
    return ui.form(
        ui.field("Title", name="title", value=" ".join(values.get("title", ())), error=error),
        ui.button("Save"),
        endpoint=save_task.at(task_id=task_id),
        method="put",
    )


@screen("/")
async def first_task() -> Response:
    return page("Task", task_form(1, {}, None))


@action("/tasks/{task_id}", method="put", limit=65_536, messages={"title": "Enter a title"})
async def save_task(submitted: Submitted[TaskForm], task_id: int) -> Response:
    match submitted.result:
        case FormErrors() as errors:
            form = task_form(task_id, submitted.values, errors.fields.get("title"))
            return update(form, status_code=422)

        case task:
            return update(ui.toast(f"{task.title} saved", tone="success"))


app = application(ServerContext(), routes=declared(first_task, save_task))
```

- `submitted.result` is what `bind_form` made of the form: the `State`, or the `FormErrors` which
    the handler answers itself, with `422`. `submitted.values` are the texts as sent, to write the
    form again, and `submitted.files` the files of a `multipart/form-data` form by the name of their
    field. `strip` and `messages` of `bind_form` are given to `action`; `messages` may be a function
    without arguments, called for each form, for messages in the language of the request:
    `messages=lambda: {"title": ctx.state(AppTexts).title_missing}`, `AppTexts` being the words of
    the application, see [Localization](localization.md)
- `limit` is required with a `Submitted` and refused without one. A body above it is answered `413`
    and one which is no form `400`, as a page or a toast, before the handler is called; a bad
    address is a `404` before the body is read. An action can
    [answer them itself](#an-answer-of-its-own-to-a-refusal)
- `save_task.at(...)` leaves the form out, and a call takes it first:
    `await save_task(Submitted(values={}, files={}, result=TaskForm(title="A")), task_id=7)`
- The body is read once: `current_request()` still has the headers, but no body. An action without a
    `Submitted` reads none, and may read it itself with the readers of `paive.serving`
- An action with the method `"delete"` takes no `Submitted`: htmx sends the fields of a `DELETE` in
    the query, so read them as parameters, or as one which is a `State`

## An answer of its own to a refusal

What is refused before the function is called has the standard answer: the error page, or a toast.
`refused=` of `screen`, `fragment` and `action` takes an async function which answers it instead, as
here where the message belongs beside the files:

```python
from haiway import State
from haiway.starlette import ServerContext
from starlette.exceptions import HTTPException
from starlette.responses import Response

from paive import (
    Node,
    Submitted,
    action,
    application,
    declared,
    page,
    screen,
    ui,
    update,
    view,
)


class ReportForm(State):
    title: str = ""


@view
def files_field(error: str | None) -> Node:
    field = ui.drop_zone("Files", name="files", max_files=4, error=error)
    return ui.region(field, id=files_field.target(), live="off")


@screen("/")
async def new_report() -> Response:
    return page(
        "Report",
        ui.form(
            ui.field("Title", name="title"),
            files_field(None),
            ui.button("Save"),
            endpoint=add_report,
            multipart=True,
        ),
    )


async def files_refused(exc: HTTPException) -> Response | None:
    if exc.status_code != 413:
        return None  # the standard answer

    return update(files_field("The files are too large."), status_code=413)


@action("/reports", limit=5_000_000, refused=files_refused)
async def add_report(submitted: Submitted[ReportForm]) -> Response:
    return update(ui.toast("Report saved", tone="success"))


app = application(ServerContext(), routes=declared(new_report, add_report))
```

- It is given the `HTTPException`, whose `status_code` is `404` for a value of the address which
    does not fit, `413` for a body above the `limit` and `400` for one which is no form. It returns
    the answer, with the status it is to have, or `None` for the standard one
- It runs in the context of the request: `current_request()`, the texts and the addresses of
    handlers work. It is not given the parameters, as those of a `404` are none; what the address
    says is in `current_request().path_params` and `.query_params`
- Nothing of the form is known, as its body was not read, and it must not be read here. Answer with
    the part which says what is wrong, not with the whole form: what the user typed stays in the
    page. A field of files placed anew holds no files
- Only what is refused before the function is called comes here. What the function raises, the plain
    `ValueError` of a `State`, a request of another origin and an address which no route matches (a
    text where the path has an `int`) are answered as they are without it

## Streams and files

A live stream is a fragment which answers `event_stream_response(...)`, see
[Server-Sent Events](frontend.md#server-sent-events). A file is one which answers
`download_response(...)`: a `ui.download_button` leads to it, and an action which makes a file
answers with a `Download` of its address, see [Downloads](frontend.md#downloads).

```python
from haiway.starlette import ServerContext
from starlette.responses import Response

from paive import (
    Action,
    Download,
    action,
    application,
    declared,
    download_response,
    fragment,
    page,
    screen,
    ui,
    update,
)


@screen("/")
async def reports() -> Response:
    return page(
        "Reports",
        ui.download_button("Download", endpoint=report_file.at(year=2026)),
        ui.button("Create", Action(endpoint=create_report)),
    )


@fragment("/reports/{year}.csv")
async def report_file(year: int) -> Response:
    return download_response("month,total\n", filename=f"report-{year}.csv", media_type="text/csv")


@action("/reports")
async def create_report() -> Response:
    # the page stays, and the browser saves the file
    return update(
        ui.toast("Report created.", tone="success"),
        navigate=Download(endpoint=report_file.at(year=2026)),
    )


app = application(ServerContext(), routes=declared(reports, report_file, create_report))
```

## What is refused

A mistake in a declaration is a `TypeError` or a `ValueError` when the module is imported or
`declared` is called. Two show only at a request: a `messages` function which names an unknown
field, and a `parent=` which is not served, once its address is needed.

| Written                            | Refused, as                                                                       | Instead                                 |
| ---------------------------------- | --------------------------------------------------------------------------------- | --------------------------------------- |
| `@screen(path, parent=a_fragment)` | Only a screen is above a screen                                                   | The screen which holds the fragment     |
| `Route("/tasks", a_screen)`        | A declared handler has its own path; a `MarkupError` when the application is made | `*declared(a_screen)` beside the routes |

An address used for something its handler is not is a `MarkupError` when it is written:

| Written                                    | Refused, as                             | Instead                                                                                                                           |
| ------------------------------------------ | --------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------- |
| `update(navigate=a_fragment)`              | The browser would show a part as a page | Navigate to the screen which shows it, place it with `update(view(...))`, or save the file with `navigate=Download(endpoint=...)` |
| `update(navigate=an_action)`               | An action is sent, not visited          | Navigate to the screen which shows what changed                                                                                   |
| `NavTab(push_url=a_fragment)`              | A reload would show a part as a page    | Push the address of the screen which shows it; the same for `Action(endpoint=a_fragment, push_url=True)`                          |
| `ui.link("Save", href=an_action)`          | A link asks with `GET`                  | `ui.button("Save", Action(endpoint=an_action))`                                                                                   |
| `Action(endpoint=a_screen, method="post")` | A screen changes nothing                | Declare the change with `@action`                                                                                                 |

## From routes to declarations

The two work side by side, in either direction: an address of a handler of a `Route` and one of a
declared handler are given in the same places. So an application can move one handler at a time:

1. Put the decorator on the function, with the path of its `Route` and without the convertors but
    `:path` (`{task_id:int}` is `{task_id}` with `task_id: int`, `{name:path}` stays)
1. Replace `request` by the parameters which were read from `path_params` and `query_params`, and by
    a `Submitted` when it read a form. What is left of it is `current_request()`
1. Replace the `Route` by `*declared(handler)`, and each `Endpoint(handler, ...)` by
    `handler.at(...)`
1. Once all of them are moved, join the calls into one `declared(module)`

A handler which answers more methods becomes one for each, and the two may call a function they
share.

## Testing

A declared handler is called as the function it is, `await save_task(submitted, task_id=7)`, or
asked for through the application. The [testing recipe](recipes.md#testing) shows both.
