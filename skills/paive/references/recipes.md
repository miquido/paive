# Recipes - common problems and the preferred paive solution

Each recipe is the approach to reach for first; adapt names to the project. Imports are shown so the
examples stand alone.

## An application: page, fragments and assets

Put `Branding` and, when the application has styles of its own, one `Styles` in the context, and
build the application with `paive.application`, which adds the shared assets, `routing()`, the
cross-origin protection and the error pages. The styles of the library need no declaring.

```python
from haiway.starlette import ServerContext
from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Route

from paive import Action, Branding, Node, application, page, ui, update, view
from paive.markup import Styles, htmx

NOTE = htmx.style(color="var(--pv-muted)", font_style="italic")

STYLES = Styles.of(NOTE)


@view
def greeting(text: str) -> Node:
    return htmx.p(text, css=NOTE)


async def home(request: Request) -> Response:
    return page(
        "Hello",
        htmx.h1("Hello"),
        ui.card(
            greeting("Nothing loaded yet."),
            ui.button("Greet", Action(endpoint=greet)),
        ),
    )


async def greet(request: Request) -> Response:
    return update(greeting("Hello from the server."))


app = application(
    ServerContext(Branding(), STYLES),
    routes=(Route("/", home), Route("/greet", greet)),
)
```

`page` writes the head, a `main` holding the content, then a toast region, so the content is only
what is inside `main`.

`@view` gives `greeting` an element id of its own (`greeting-` and a short hash of where the
function is defined), and `update` replaces the element of that id in the page with the one the
answer holds. The handler decides where its answer goes: the `Action` names no target and no swap,
and the button which asked is left as it is. A view calls like the function it decorates. Pin the
id with `@view(name="greeting")` where it has to outlive a rename or a move of the function: a page
loaded before a deploy holds the old id, and the answers of the new code stop finding it.
`Action(target=..., swap=...)` with `fragment_response` is the lower-level way, which names the
element and the swap itself.

`application` is Haiway's application with the routes of `shared_routes()`, the `routing()`
middleware, `same_origin()` and the error handlers wired in: a request which changes something and
came from another site is refused with `403` (`origin_check=same_origin(trusted_origins=[...])`
lets one through, `origin_check=None` leaves the check out), and a failed request gets an error
page, or a toast for a request of htmx, in the `Texts` of the context. `debug` is `False` unless
given: with it on, Starlette's own debug page answers an unhandled failure. A `lifespan` is refused:
what starts and stops with the server belongs to the `ServerContext`. A Starlette setup of your own
wires the same parts by hand: `shared_routes()` in the routes, `routing()` and `same_origin()` as
middleware, `error_handlers()` and `server_error`.

## A form with validation errors

Answer a refused form with its status and the form again, carrying the errors; answer a success with
the new state and a toast.

```python
from starlette.requests import Request
from starlette.responses import Response

from paive import Child, Node, read_form, refusal, ui, update, view
from paive.markup import htmx


@view
def signup_panel(*content: Child) -> Node:
    return htmx.div(*content)


def signup_form(email: str = "", error: str | None = None) -> Node:
    return ui.form(
        ui.field("Email", name="email", type="email", required=True, value=email, error=error),
        ui.button("Sign up", "submit"),
        endpoint="signup",
        label="Sign up",
    )


async def signup(request: Request) -> Response:
    values = await read_form(request, limit=4_096)
    if values is None:
        return refusal("The form is too large.", status_code=413)

    email = values.get("email", "")
    if "@" not in email:
        return update(signup_panel(signup_form(email, "Enter an email address.")), status_code=422)

    return update(
        signup_panel(htmx.p(f"Welcome, {email}.")), ui.toast("Signed up.", tone="success")
    )
```

The page holds `signup_panel(signup_form())`. Both answers replace the panel, whichever way the form
went: a refused one with the same form carrying the input and the error, and `status_code=422`, a
success with the new state. When the focus was in the replaced panel, it goes to the error summary
of the form (`autofocus`) or else to the first invalid field. The toast
rides along, so it needs no place of its own in the answer.

## A form bound to a `State`

`bind_form` builds a `State` from the submitted values, or answers every error at once, as the
`FieldMessage`s `ui.error_summary` takes. A blank value is absent, a `bool` is a checkbox, a sequence takes
every value of a repeated key (so read with `read_form_values`).

```python
from collections.abc import Mapping, Sequence
from typing import Annotated, Literal

from haiway import State, Verifier
from starlette.requests import Request
from starlette.responses import Response

from paive import (
    FieldError,
    FieldMessage,
    FormErrors,
    Node,
    Target,
    bind_form,
    fragment_response,
    read_form_values,
    ui,
)
from paive.markup import htmx


def _adult(value: int) -> int:
    if value < 18:
        raise FieldError("You must be 18 or older")

    return value


class Signup(State):
    email: str
    age: Annotated[int, Verifier(_adult)]
    plan: Literal["free", "team"] = "free"
    newsletter: bool = False
    topics: Sequence[str] = ()


SIGNUP = Target(id="signup")


def signup_form(values: Mapping[str, Sequence[str]], errors: Mapping[str, str]) -> Node:
    # the content of #signup: the summary above the form, which a refusal replaces together
    def sent(name: str) -> str:
        return next(iter(values.get(name, ())), "")

    def sent_number(name: str) -> int | None:
        # a number input empties a value which is no number, so a text which is no whole number
        # is shown as none - the error under the field says what was wrong with it
        try:
            return int(sent(name))
        except ValueError:
            return None

    return htmx.fragment(
        ui.error_summary(*(FieldMessage(field=name, message=text) for name, text in errors.items())),
        ui.form(
            ui.field(
                "Email", name="email", type="email", value=sent("email"), error=errors.get("email")
            ),
            ui.number_field("Age", name="age", value=sent_number("age"), error=errors.get("age")),
            ui.button("Sign up", "submit"),
            endpoint="signup",
            target=SIGNUP,
            label="Sign up",
            native_validation=False,  # the server answers with every error, summary included
        ),
    )


async def signup(request: Request) -> Response:
    values = await read_form_values(request, limit=16_384)
    if values is None:
        return fragment_response(ui.toast("The form is too large.", tone="error"), status_code=413)

    match bind_form(Signup, values, messages={"email": "Enter your email address"}):
        case FormErrors() as errors:
            return fragment_response(signup_form(values, errors.fields), status_code=422)

        case form:
            return fragment_response(htmx.p(f"Welcome, {form.email}."))
```

The form is the content of `#signup` and targets it (the default `innerHTML` swap): a refused
answer replaces the summary and the form together, carrying the typed values, and a success
replaces them with the welcome.

- Supported: `str`, `int`, `float`, `bool`, `date`, `datetime`, `time`, `UUID`, enumerations and
    `Literal` of `str` or `int` (and a union of these two alone, `Status | Literal["all"]`, the
    choices of each in their order), each optional too, and `Sequence` or `Set` of them (not of `bool`);
    another type raises `TypeError`, as does a key of `messages` which is no field.
- `ui.datetime_field("Starts", name="starts")` sends `starts-date` and `starts-time`, read as the one
    `datetime` `starts`; one of them alone is refused, saying what is missing. Give the refused form
    the submitted values as they are, `value=values`, and the field shows its half as typed.
- The message of a failed field is, first that applies: the `FieldError` of its verifier, `messages`
    of its name (the form key or the field name), else a default by type ("Enter a value", "Enter a
    whole number", "Enter a date", "Choose one of the options"...).
- A `FieldError(message, field=...)` raised by the `__init__` of the `State` is an error of that
    field, without `field` (or naming no field) an error of the form as a whole: `errors.form`, not
    in `errors.fields`. Other exceptions propagate.
- It does not write the form: pass `value=` to each field, as above, or build the form from the
    `State` (next recipe).

## A form built from a `State`

`ui.model_form` writes the form `bind_form` reads, `ui.fields_of` its controls by field name for a
layout of your own. The words are the application's: `labels` covers every field, a text is the
label and a `FieldText` adds a hint, a placeholder and the options of a `str`, `int`, `UUID` or
`Sequence[str]` (the choices of a `Literal` or an enumeration are worded by them too). A refused
form is the same form again with the raw submission as `value` and the `FormErrors`, which shows the
`errors.form` message, the summary and each message under its control; a secret (`Sensitive`) is
never written into a page. With an `id` the controls are `<id>-<key>`, so two forms never share one.
Declare limits on the type - `Annotated[str, Length(max=80)]`,
`Annotated[int, Bounds(min=0, max=150)]` - and `bind_form` refuses a value outside them while the
control gets `minlength`, `min` and `max` (no `maxlength`: `bind_form` says a text is too long) and,
without a `hint` in its `FieldText`, a default hint of the limits ("Characters: at most 80", "From 0
to 150"; `BindingText.hint_*`; a `hint` of your own replaces it whole); `Annotated[str, Control(lines=3)]` makes a `str` a text
area (`Control` also takes `autocomplete`, for an input, a text area or a select, and
`picker="calendar"`, for a `date` or a `datetime`, and `counter=True`, which counts the characters of a text against
the `max` of its `Length`). The
`autofocus="<field>"` of `model_form` and `fields_of` gives the control of one field the focus (a
`ui.error_summary` with errors of fields, placed before the controls, takes it instead). `Annotated` is always the outermost
annotation: `Annotated[str | None, Length(max=80)] = None`. `model_form(State, *children, ...)`
puts `children` before the buttons; it has no `target`: the handler places the answer with
`update` (below).

```python
from collections.abc import Mapping, Sequence
from typing import Annotated, Literal

from haiway import Sensitive, State

from paive import FormErrors, Node, bind_form, read_form_values, refusal, ui, update, view
from paive.components import FieldText


class Account(State):
    email: str
    plan: Literal["free", "team"] = "free"
    seats: int = 1
    # None keeps the password: a blank Sensitive field is its default, so the default says "keep"
    password: Annotated[str | None, Sensitive] = None


LABELS: Mapping[str, str | FieldText] = {
    "email": FieldText(label="Email", hint="Where the invoices go"),
    "plan": FieldText(
        label="Plan",
        options=["free", "team"],
        placeholder="Choose a plan",
    ),
    "seats": "Seats",
    "password": "New password",
}


@view(name="account-form")
def account_form(
    value: Account | Mapping[str, Sequence[str]] | None = None,
    errors: FormErrors | None = None,
) -> Node:
    return ui.model_form(
        Account,
        endpoint="account",
        labels=LABELS,
        submit_label="Save account",
        value=value,
        errors=errors,
    )


async def save_account(request):
    values = await read_form_values(request, limit=16_384)
    if values is None:
        return refusal("The form is too large.", status_code=413)

    match bind_form(Account, values):
        case FormErrors() as errors:
            return update(account_form(values, errors), status_code=422)

        case account:
            return update(account_form(account))
```

- `form_values(account)` is the mapping a form showing `account` sends, what `bind_form` reads back;
    a `Sensitive` field is left out, a `bool` is `"true"` while it is `True`, a `datetime` the wall
    clock of the `time_zone` of the `Formats` (the fractions of a second are lost), and the keys of
    the lists are under `pv-lists`, as their controls send them, so an empty list reads back empty.
- `fields_of(Account, labels=LABELS)` returns `{"email": node, ...}` in the order of the `State`:
    `ui.form(columns(fields["email"], fields["seats"]), ...)` lays them out; put `ui.error_summary`
    above them yourself, its links go to `pv-<key>`. Two such forms in one page each get a
    `prefix=` (ids `<prefix>-<key>`) and their summary the matching `ids=` and an `id=`.
- A field which `bind_form` cannot read (a mapping, a union of anything but choices, a nested `State` which holds itself, is nested over 8 deep or is in a sequence), a sequence of
    something which is neither a text nor a choice given `options`, a `Sensitive` which is not a single text, and
    `options` which are not exactly the choices of a `Literal` or an enumeration, and a marker which
    does not fit its field (`Length` on anything but a single `str`, `Bounds` of another kind, a
    `Control` the field cannot take - `fields_of` only -, a marker twice) raise `TypeError`.

## A table with filters and paging

One element holds the filters, the table and the pagination. Every control targets it with the
default `innerHTML` swap and the route answers with all three, so they stay consistent.

```python
from collections.abc import Sequence
from urllib.parse import urlencode

from haiway import ValidationError
from starlette.requests import Request
from starlette.responses import Response

from paive import Node, Paging, Target, fragment_response, refusal, ui
from paive.components import PAGE_PARAM, Column
from paive.markup import htmx

PANEL = Target(id="users")
USERS: Sequence[str] = [f"user-{index}" for index in range(95)]


def users_view(paging: Paging, shown: Sequence[str], query: str) -> Node:
    # the content of the panel: what each request replaces it with
    endpoint = f"users?{urlencode({'q': query})}" if query else "users"
    return htmx.fragment(
        ui.filters(
            ui.field("Search", name="q", type="search", value=query),
            endpoint="users",
            target=PANEL,
            label="Filter users",
        ),
        ui.table([Column(name="User")], ([name] for name in shown), label="Users"),
        ui.pagination(paging, endpoint=endpoint, target=PANEL),  # carries the filter along
    )


async def users(request: Request) -> Response:
    query = request.query_params.get("q", "")
    matching = [name for name in USERS if query in name]
    try:
        paging = Paging(
            total=len(matching),
            per_page=20,
            number=int(request.query_params.get(PAGE_PARAM, 1)),
        )

    except ValueError, ValidationError:
        return refusal("No such page.", status_code=404)

    return fragment_response(users_view(paging, paging.slice(matching), query))


def users_panel() -> Node:
    # in the page: the same content, inside the element that is the target
    paging = Paging(total=len(USERS), per_page=20)
    return htmx.div(users_view(paging, paging.slice(USERS), ""), id=PANEL.id)
```

Build the query string with `urlencode`, never by hand, when the filter comes from a user. A page
number that is not a number raises `ValueError` from `int(...)`, which the same `except` answers.

## Refreshing a view after a change

Name the data once by a key; the response that changes it announces the event (`changed=` of
`update`) and every view of it listens (`on_changed(key)`).

```python
from starlette.requests import Request
from starlette.responses import Response

from paive import Node, ui, update
from paive.markup import htmx
from paive.pages import on_changed

COUNT = "count"


def counter() -> Node:
    return htmx.div(hx_get="counter/value", hx_trigger=f"load, {on_changed(COUNT)}", id="counter")


async def increment(request: Request) -> Response:
    return update(ui.toast("Counted.", tone="success"), changed=COUNT)
```

`update` leaves the element which sent the request alone, while the toast and the event still run;
`changed=` is the key of `changed(key)`.

## Updating several parts of a page from one answer

Give each part of the page a view, and name the parts the answer changes: each replaces the element
of its id, wherever it is. Toasts ride along, and `Action(busy=...)` marks the region which changes
while the request runs (the button which sent it has no target to mark).

```python
from starlette.requests import Request
from starlette.responses import Response

from paive import Action, Child, Node, page, ui, update, view


@view
def summary(*content: Child) -> Node:
    return ui.section(*content, title="Summary")


@view
def history(*content: Child) -> Node:
    return ui.section(*content, title="History")


async def board(request: Request) -> Response:
    return page(
        "Board",
        summary(ui.text("0 orders")),
        history(ui.text("Nothing yet.", tone="muted")),
        ui.button("Order", Action(endpoint=order, busy=summary.target())),
    )


async def order(request: Request) -> Response:
    return update(
        summary(ui.text("1 order")),
        history(ui.text("Ordered just now.")),
        ui.toast("Ordered.", tone="success"),
    )
```

An element without an id, the same id twice and an answer with nothing in it are a `MarkupError`.
A view whose id is not in the page is warned of in the browser console, naming the selector
(`#id`).

## Removing a row

Give the row an id and answer with `Remove`. A keyed view (`_row.keyed(lambda item: item.id)`)
gives each row its own id, and `KeyedView.target(key)` names it again in the handler; `Row(id=...)`
does the same for a row of a
`table`, with one function which gives the `Target`.

```python
from collections.abc import MutableMapping

from starlette.requests import Request
from starlette.responses import Response

from paive import Action, Node, Remove, Target, page, ui, update, view
from paive.components import Row

ORDERS: MutableMapping[int, str] = {1: "Tea", 2: "Coffee"}


def row_target(number: int) -> Target:
    # one place which names the row of a table: `Row(id=...)` and `Remove(target=...)` use it
    return Target(id=f"order-{number}")


@view
def _order_line(number: int, item: str) -> Node:
    return ui.list_row(
        item,
        trailing=ui.button(
            "Delete",
            Action(endpoint=f"orders/{number}", method="delete", confirm=f"Delete {item}?"),
            variant="danger",
        ),
    )


order_line = _order_line.keyed(lambda number: number)


async def orders(request: Request) -> Response:
    return page(
        "Orders",
        ui.list_view([order_line(number, item) for number, item in ORDERS.items()], label="Orders"),
    )


async def delete_order(request: Request) -> Response:
    number = int(request.path_params["number"])
    ORDERS.pop(number, None)
    return update(Remove(target=order_line.target(number)), ui.toast("Deleted.", tone="success"))


def table_of(rows: MutableMapping[int, str]) -> Node:
    # a table row is not a view: it takes its id as a field
    return ui.table(
        ["Order"],
        [Row(cells=[item], id=row_target(number)) for number, item in rows.items()],
        label="Orders",
    )
```

A row of a table is named by its `Row.id`: `Remove(target=row_target(2))`.

## Page scripts and styles from packaged files

The policy allows only inline code by hash, so a script that is a file in your package is read as
text and written into the page. Pass data to the script as `data` attributes (text values), not by
building the script text. A page has no stylesheet parameter: styles of your own are `Styles`.

```python
from functools import cache
from importlib.resources import files

from starlette.requests import Request
from starlette.responses import Response

from paive import page
from paive.markup import htmx


@cache
def script_text(package: str, name: str) -> str:
    return files(package).joinpath(name).read_text(encoding="utf-8")


def dashboard(request: Request, user_label: str) -> Response:
    script = htmx.inline_script(
        script_text("myapp", "dashboard.js"),  # read from the package `myapp`, once
        data={"label": user_label},  # read as document.currentScript.dataset.label
    )
    return page("Dashboard", htmx.h1("Dashboard"), script=script)
```

A script runs where it is written, so it runs once per full page; htmx has already loaded. A script
written into a fragment does not run: the policy allows hashes only, so keep page scripts in
`page(script=...)`. For structured data use `htmx.json_script("config", {...})` in the body and read
it with `JSON.parse(document.getElementById("config").textContent)`. Ship the files with the package
(`importlib.resources` needs them in the wheel).

## Tabs with a panel

`ui.nav_tabs` loads each endpoint into `target` (`innerHTML`), and the tabs are inside it: answer
every tab endpoint with the tabs and the panel together, so the `aria-current` mark follows. For
panels which are already in the page (or are fetched once, `LazyTab`) use `ui.tabs`, which switches
without the server and takes `Tab(key=..., label=..., content=...)`.

```python
from starlette.requests import Request
from starlette.responses import Response

from paive import Node, Target, fragment_response, ui
from paive.components import NavTab
from paive.markup import htmx

VIEW = Target(id="view")
SECTIONS = [
    NavTab(label="Overview", endpoint="overview"),
    NavTab(label="Activity", endpoint="activity"),
]


def view(current: str) -> Node:
    # the content of #view: the tabs with `current` selected, then its panel
    return htmx.fragment(
        ui.nav_tabs(*SECTIONS, current=current, target=VIEW, label="Sections"),
        htmx.p(f"This is {current}."),
    )


def page_body() -> Node:
    return htmx.div(view("overview"), id=VIEW.id)


async def overview(request: Request) -> Response:
    return fragment_response(view("overview"))
```

## A validated form with live validation and an error summary

Three answers share one set of fields: the field alone (live check), the whole form refused (`422`)
and the success. The form is built by one function from the values and the errors, so every answer
is the same markup.

```python
from collections.abc import Mapping

from starlette.requests import Request
from starlette.responses import Response

from paive import FieldMessage, Node, Target, fragment_response, read_form, refusal, ui
from paive.markup import htmx

REGISTER = Target(id="register")
TAKEN = {"ada@example.com"}


def email_error(email: str) -> str | None:
    if "@" not in email:
        return "Enter an email address."

    return "This address is taken." if email in TAKEN else None


def name_error(name: str) -> str | None:
    return None if name.strip() else "Enter your name."


def email_field(email: str = "", error: str | None = None) -> Node:
    # one function for the page, the live answer and the refused form: the same `validate_endpoint` and id
    return ui.field(
        "Email",
        name="email",
        type="email",
        required=True,
        value=email,
        error=error,
        validate_endpoint="register/email",
    )


def register_form(values: Mapping[str, str], errors: Mapping[str, str]) -> Node:
    # the content of `#register`: the summary above the form, which a refusal replaces together
    return htmx.fragment(
        ui.error_summary(*(FieldMessage(field=name, message=text) for name, text in errors.items())),
        ui.form(
            email_field(values.get("email", ""), errors.get("email")),
            ui.field(
                "Name",
                name="name",
                required=True,
                value=values.get("name", ""),
                error=errors.get("name"),
            ),
            ui.form_actions(ui.button("Register", "submit")),
            endpoint="register",
            target=REGISTER,
            label="Register",
            native_validation=False,  # the server answers with every error, summary included
        ),
    )


async def check_email(request: Request) -> Response:
    values = await read_form(request, limit=4_096)
    if values is None:
        return refusal("The email is too long.", status_code=413)

    email = values.get("email", "")
    # the whole field again, echoing what was sent - or it comes back empty
    return fragment_response(email_field(email, email_error(email)))


async def register(request: Request) -> Response:
    values = await read_form(request, limit=4_096)
    if values is None:
        return refusal("The form is too large.", status_code=413)

    errors = {
        name: message
        for name, message in (
            ("email", email_error(values.get("email", ""))),
            ("name", name_error(values.get("name", ""))),
        )
        if message is not None
    }
    if errors:
        return fragment_response(register_form(values, errors), status_code=422)

    return fragment_response(
        htmx.fragment(
            ui.message("Registered.", tone="success"), ui.toast("Welcome!", tone="success")
        )
    )


def register_panel() -> Node:
    # in the page, around the same content
    return htmx.div(register_form({}, {}), id=REGISTER.id)
```

Wire `register/email` and `register` as routes. The live answer replaces the field wrapper
(`ui.field_target("pv-email")`, id `pv-email-field`) and its error is a `role="alert"`; the errors
of a refused submit are plain text, so the summary, which takes the focus, is what is announced.
Names of the summary are the field names (`email`, `name`); pass `ids=` for a control with another
id.

## A chat with a composer

The composer posts the text and puts the answer at the end of the log, so the answer is the new
messages: the sender's own and the reply.

```python
from datetime import UTC, datetime
from urllib.parse import urlencode

from starlette.requests import Request
from starlette.responses import Response

from paive import Node, Target, fragment_response, read_form, ui
from paive.components import ChatStatus
from paive.markup import htmx

LOG = Target(id="support-log")


def chat_page() -> Node:
    return ui.vstack(
        ui.chat_log(
            ui.chat_message("Hello! How can we help?", author="Support", at=datetime.now(UTC)),
            label="Conversation with support",
            id=LOG,
        ),
        ui.chat_composer(
            endpoint="chat/send",
            target=LOG,
            label="Your message",
            hint="Enter sends, Shift+Enter adds a line.",
        ),
    )


async def send(request: Request) -> Response:
    values = await read_form(request, limit=8_192)
    if values is None:
        return fragment_response(htmx.fragment("The message is too long."), status_code=413)

    text = values.get("message", "").strip()
    if not text:
        # an answer which is not 2xx goes into the error of the composer, nothing into the log
        return fragment_response(htmx.fragment("Write a message first."), status_code=422)

    now = datetime.now(UTC)
    return fragment_response(
        htmx.fragment(
            ui.chat_message(
                text, author="You", side="outgoing", at=now, status=ChatStatus(text="Sent")
            ),
            # the reply in the same answer; for a slow one answer with a placeholder which asks
            # for it when it appears, and is replaced by it
            htmx.div(
                ui.typing(),
                hx_get=f"chat/reply?{urlencode({'to': text})}",
                hx_trigger="load",
                hx_swap="outerHTML",
            ),
        )
    )


async def reply(request: Request) -> Response:
    asked = request.query_params.get("to", "")
    return fragment_response(
        ui.chat_message(f"You said: {asked}", author="Support", at=datetime.now(UTC))
    )
```

The log keeps the reader's place: it follows new messages only while they are at the end, and
goes to its end when the reader sends one. The
composer's text area has its own id (`id=`) when two composers share a page; the text area is
cleared as soon as the request is built, and put back when the request fails (an answer which is
not 2xx, one which broke off, or none) while the composer is still empty; the body of such an answer is the error of the
composer, shown under the text area, and the text is kept.

## A chat with files

Give the composer `ChatAttachments` and it sends files with the text, as one `multipart/form-data`
form; the message shows them as `ChatAttachment` chips. The server reads the body with
`read_multipart` and checks the files itself: the limits of the composer are a help for the user,
and the names and types of the files are what the browser sent.

```python
from haiway import ValidationError
from starlette.requests import Request
from starlette.responses import Response

from paive import Node, Target, fragment_response, read_multipart, ui
from paive.components import ChatAttachment, ChatAttachments
from paive.markup import htmx

LOG = Target(id="support-log")
FILES = ChatAttachments(accept=[".csv", "image/*"], max_size=100_000, max_files=3)
# the text, the files and the headers of the parts: the body is held three to four times over
# while it is read, so the limit is what the files need and no more
LIMIT = 8_192 + 3 * 100_000 + 16_384


def chat_page() -> Node:
    return ui.vstack(
        ui.chat_log(
            ui.chat_message(
                "The export you asked for",
                author="Support",
                attachments=[
                    ChatAttachment(name="activity.csv", size=2_048, endpoint="chat/files/activity")
                ],
            ),
            label="Conversation with support",
            id=LOG,
        ),
        ui.chat_composer(endpoint="chat/send", target=LOG, id="chat-message", attachments=FILES),
    )


async def send(request: Request) -> Response:
    form = await read_multipart(request, limit=LIMIT)
    if form is None:
        return fragment_response(htmx.fragment("The message is too large."), status_code=413)

    text = (form.fields.get("message") or [""])[0].strip()
    files = form.files.get(FILES.name, ())
    if len(files) > 3 or any(len(file.data) > 100_000 for file in files):
        return fragment_response(htmx.fragment("Too many files, or too large."), status_code=422)

    if not text and not files:
        return fragment_response(htmx.fragment("Write a message first."), status_code=422)

    try:
        chips = [ChatAttachment(name=file.filename, size=len(file.data)) for file in files]

    except ValidationError:
        # a chip needs a name, which the browser may have sent blank
        return fragment_response(htmx.fragment("A file has no name."), status_code=422)

    return fragment_response(
        ui.chat_message(text or None, author="You", side="outgoing", attachments=chips)
    )
```

The files are taken out of the composer when the message is sent and put back with the text when the
send fails (an answer which is not 2xx, or a stream which placed no item), unless anything was typed
or attached meanwhile; Enter sends files
with a blank text. A chip has a button only with an `endpoint`, a `GET` route answering with
`download_response` (saved by the one rule of a download, as `ui.download_button(endpoint=)`, never
a plain link: it stops event streams in WebKit). A message of files alone has no bubble, and there
are no thumbnails. A paste which holds a text of its own is the text's, though it holds files too;
files are taken from a paste whose text is empty or only their names (a file manager's). The files
a drop or a paste adds, and those put back, are told in a polite status. A size is written by one
rule, the `Texts` words and the `Formats` marks, on a sent chip and on a file held alike. Texts:
`chat_composer_attach_label`, `chat_composer_attached_text` (`{names}`),
`chat_attachment_download_label` (`{name}`), `file_size_bytes_text`,
`file_size_kilobytes_text` and `file_size_megabytes_text` (`{size}`).

## A reply which streams into the chat

For a reply which takes time, answer the composer with `ui.chat_stream`: the one request stays open,
and the items are added to the log and then changed in place. Each item has an `id`, unique in the
page, and is yielded whole every time it changes.

```python
import asyncio
from collections.abc import AsyncIterator
from uuid import uuid4

from starlette.requests import Request
from starlette.responses import Response

from paive import Node, event_stream_response, read_form, ui
from paive.components import ChatPending, ChatStatus


async def answer(text: str) -> AsyncIterator[Node]:
    key = uuid4().hex  # the ids of this reply, apart from those of every other
    step, reply = f"step-{key}", f"reply-{key}"
    yield ui.chat_message(text, author="You", side="outgoing", id=f"sent-{key}")  # the message sent
    yield ui.chat_step("Searched the help articles", status=ChatPending(), id=step)
    await asyncio.sleep(0.5)
    yield ui.chat_step(
        "Searched the help articles", status=ChatStatus(text="Done", tone="success"), id=step
    )
    words = f"You asked: {text}".split(" ")
    for shown in range(1, len(words)):
        # a few changes a second at most: each one sends the whole item again
        yield ui.chat_message(" ".join(words[:shown]), author="Support", status=ChatPending(), id=reply)
        await asyncio.sleep(0.25)

    yield ui.chat_message(" ".join(words), author="Support", id=reply)  # no status: done


async def send(request: Request) -> Response:
    values = await read_form(request, limit=8_192) or {}
    return event_stream_response(ui.chat_stream(answer(values.get("message", ""))))
```

- The composer is the one of "A chat with a composer"; only its endpoint answers with a stream.
    While the reply streams it shows Stop in place of Send. Stop closes the connection, which
    cancels `answer` where it waits (on uvicorn, and any server of ASGI spec below 2.4): do not
    await unshielded in a `finally` of it
- An item still pending when the stream ends (Stop, an error of `answer`, a lost connection) is
    ended by the page: it says "Stopped" after Stop, else "Interrupted", and is no longer busy. An
    error of `answer` also adds an "Interrupted" notice to the log; a stream which placed no item
    gives the message back to the composer, so yield the message sent first, with
    `side="outgoing"`: a connection lost before a reply was begun is then told under the field
- An item without an `id` is a `MarkupError`. For a log which reconnects (`live_endpoint=`) yield
    new items only, as a connection which starts again adds the items it knows a second time

## A live feed with server-sent events

The page connects an element to an endpoint; each node the endpoint yields is swapped into the
element, here appended. A named `ServerEvent` is fired on the element instead, and `hx_sse_close`
ends the stream on an event; the library ends a finite stream with `STREAM_END`.

```python
from collections.abc import AsyncIterator

from starlette.requests import Request
from starlette.responses import Response

from paive import STREAM_END, Node, ServerEvent, event_stream_response, page, ui
from paive.markup import htmx
from paive.pages import ON_READY


async def activity(request: Request) -> Response:
    return page(
        "Activity",
        htmx.h1("Activity"),
        htmx.div(
            ui.message("Waiting for news."),
            id="feed",
            hx_sse_connect="activity/events",
            hx_trigger=ON_READY,  # not the default "load": it waits for a guarded page to be released
            hx_swap="beforeend",
            hx_sse_close=STREAM_END,  # without it the extension replays a finite stream
        ),
    )


async def news() -> AsyncIterator[Node | ServerEvent]:
    for text in ("Build started.", "Tests passed.", "Deployed."):
        yield ui.message(text, tone="success")  # swapped in at the end of #feed

    # the stream ends here: pv:end is written and #feed closes it


async def events(request: Request) -> Response:
    return event_stream_response(news())
```

- Every node is rendered whole and escaped, and sent as it is produced. The extension reconnects on
    its own whenever the stream ends, so `events` may be asked again and must start from what is
    current.
- A named event swaps nothing: other elements react with `hx_trigger="name from:#feed"`, and
    `event.detail.data` holds the `data` of the `ServerEvent` (its line breaks are `\n`).
- If `news` raises, nothing is added and the client reconnects.
- No `id:` and no `retry:` are written.

## An activity feed with `ui.timeline`

A list of dated entries, newest first, grouped by day: older ones are paged in by `more_endpoint`,
new ones arrive on a stream by `live_endpoint`. The first page and the older pages are slices of
the same list.

```python
import asyncio
from collections.abc import AsyncIterator, Sequence
from datetime import UTC, datetime, timedelta

from starlette.requests import Request
from starlette.responses import Response

from paive import (
    Endpoint,
    Node,
    ServerEvent,
    event_stream_response,
    fragment_response,
    page,
    refusal,
    ui,
)
from paive.components import TimelineEntry

START = datetime(2026, 3, 2, 9, 0, tzinfo=UTC)
PAGE = 10
ACTIVITY: Sequence[TimelineEntry] = tuple(
    TimelineEntry(
        title=f"Change {number}",
        at=START - timedelta(hours=7 * number),
        actor="Ada",
        icon="check" if number % 3 == 0 else None,
        tone="success" if number % 3 == 0 else "info",
    )
    for number in range(35)
)


def older_than(shown: int) -> Endpoint | None:
    # where the entries after the `shown` ones are, none at the end
    return Endpoint(activity_more, query={"after": shown}) if shown < len(ACTIVITY) else None


async def activity(request: Request) -> Response:
    return page(
        "Activity",
        ui.timeline(
            *ACTIVITY[:PAGE],
            label="Activity",
            id="activity",
            heading_level=2,
            more_endpoint=older_than(PAGE),
            live_endpoint=activity_events,
        ),
    )


async def activity_more(request: Request) -> Response:
    try:
        after = int(request.query_params.get("after", 0))

    except ValueError:
        return refusal("No such entries.", status_code=404)

    following = after + PAGE
    return fragment_response(
        ui.timeline_entries(*ACTIVITY[after:following], more_endpoint=older_than(following))
    )


async def news() -> AsyncIterator[Node | ServerEvent]:
    for number in range(3):
        await asyncio.sleep(1)
        yield ui.timeline_entries(
            TimelineEntry(title=f"News {number}", at=datetime.now(UTC), actor="CI")
        )

    # the stream ends here: `pv:end` is written and the list closes it


async def activity_events(request: Request) -> Response:
    return event_stream_response(news())
```

- `more_endpoint` and `live_endpoint` are addresses: a handler, an `Endpoint` (with the `after` query here) or text.
    Handlers and `Endpoint`s need `paive.application` (or `routing()`) and are resolved while the
    page is rendered.
- The entries which `more_endpoint` and `live_endpoint` answer carry their day and no heading: the client script puts
    the day headings in order after every swap, so a day which goes on gets no second heading, and
    a new entry at the top of a day already shown moves the heading up to it. Do not write headings
    yourself.
- The days are those of the `time_zone` of the `Formats` of the context; a `datetime` without a
    time zone is UTC. The list is no `aria-live` region (it would read the older entries as well): a
    hidden `status` beside it gets the title of the newest entry the stream brings.
- The stream of `live_endpoint` is as in the recipe above: it may be asked again at any time, so start from
    what is current; a finite one ends with `STREAM_END`, which the list closes on.

## A graph with `ui.graph`

Nodes which hold any components, and the arrows between them. The server lays them out in ranks;
the client script draws the arrows. A button inside a node answers with the whole graph through
`update(view(...))`, and `live_endpoint` streams the graph again and again. A graph too large for
its place gets `viewport=GraphViewport(height="small")` (or `"medium"`, `"large"`): a frame of a fixed height in which it
scrolls and zooms (a toolbar, Ctrl or Cmd with the wheel, the keys `+`, `-` and `0`), kept across
redraws when the graph has an `id`.

```python
import asyncio
from collections.abc import AsyncIterator, MutableMapping, Sequence

from starlette.requests import Request
from starlette.responses import Response

from paive import (
    Action,
    Endpoint,
    Node,
    ServerEvent,
    event_stream_response,
    page,
    refusal,
    ui,
    update,
    view,
)
from paive.components import GraphLink, GraphNode

STAGES: Sequence[tuple[str, str]] = (("build", "Build"), ("test", "Test"), ("ship", "Ship"))
LINKS: Sequence[GraphLink] = (
    GraphLink(start="build", end="test", label="built"),
    GraphLink(start="test", end="build", label="retry", tone="warning"),
    GraphLink(start="test", end="ship", label="approved", tone="success", line="dashed"),
)
DONE: MutableMapping[str, bool] = dict.fromkeys((key for key, _ in STAGES), False)


@view(name="pipeline")  # what a button answers with, whole
def pipeline() -> Node:
    return ui.graph(
        *(
            GraphNode(
                key=key,
                label=label,
                content=ui.vstack(
                    ui.text(label, weight="medium"),
                    ui.badge(
                        "done" if DONE[key] else "waiting",
                        tone="success" if DONE[key] else "info",
                    ),
                    ui.button(
                        "Finish",
                        Action(endpoint=Endpoint(finish, key=key), method="post"),
                        id=f"finish-{key}",  # the focus returns to it after the swap
                        variant="secondary",
                        size="small",
                    ),
                    gap="small",
                    align="center",
                ),
            )
            for key, label in STAGES
        ),
        links=LINKS,
        label="Pipeline",
    )


def live_build(finished: int, /) -> Node:
    # the same call for the page and for each message: the morph must not change the connection
    return ui.graph(
        *(
            GraphNode(
                key=key,
                label=label,
                content=f"{label}: {'done' if index < finished else 'waiting'}",
            )
            for index, (key, label) in enumerate(STAGES)
        ),
        links=LINKS,
        label="Build",
        id="build",
        direction="right",
        live_endpoint=build_events,
    )


async def overview(request: Request) -> Response:
    return page("Pipeline", pipeline(), live_build(0))


async def finish(request: Request) -> Response:
    key = request.path_params["key"]
    if key not in DONE:
        return refusal("No such stage.", status_code=404)

    DONE[key] = True
    return update(pipeline())


async def stages() -> AsyncIterator[Node | ServerEvent]:
    for finished in range(1, len(STAGES) + 1):
        await asyncio.sleep(1)
        yield live_build(finished)  # morphed over the graph of the page

    # the stream ends here: `pv:end` is written and the graph closes it


async def build_events(request: Request) -> Response:
    return event_stream_response(stages())
```

- A `GraphNode` has a `key` (1 to 32 letters, digits, `_` or `-`), a `label` (its accessible name)
    and a `content`, any node; a `GraphLink` names the keys of its `start` and `end`. A duplicate
    key, a link to no node or of a node to itself, and a `live_endpoint` without an `id` are a
    `MarkupError`.
- The layout is the library's: ranks (a link which closes a cycle, `retry` here, does not move a
    node), waypoints for links which skip ranks, the same order every time for the same graph.
    `direction` is `"down"` or `"right"`. Do not position nodes yourself.
- Each node has the id `<id>-<key>` when the graph has an `id`, so a morphed graph keeps its
    focus and inputs. `live_endpoint` is as in the recipes above: the stream may be asked again at
    any time, so start from what is current; a finite one ends with `STREAM_END`, which the graph
    closes on. A message is the same `ui.graph(...)` with the same `id` and the same `live_endpoint` (one without it closes the connection);
    it is morphed onto the root, which carries the connection (no wrapper).
- `update(view(...))` replaces the whole graph and keeps the focus only on a control with an id:
    give the button in a node an id from its key (`id=f"advance-{key}"`).
- What the arrows show is also text: a hidden list in each node says where its links lead (words of
    `Texts`; `{end}` is required in them). Say the meaning in the labels of the nodes and the links, not in a tone or a dashed
    line alone.

## Examining spans with `ui.waterfall`

A trace as bars on one axis, nested as a tree, where a click on a span shows its attributes and
events in a panel and keeps the span marked in the list. A trace is stored as flat records which
name their parent; the nesting is built from them, a span whose parent is missing (a partial trace)
becomes a root.

```python
from collections.abc import Mapping, MutableMapping, MutableSequence, Sequence

from haiway import Default, State
from starlette.requests import Request
from starlette.responses import Response

from paive import Action, Endpoint, Node, refusal, ui, update, view
from paive.components import Term, WaterfallMark, WaterfallSpan


class Event(State):
    name: str
    at: float  # seconds from the start of the trace
    attributes: Mapping[str, str] = Default(factory=dict[str, str])


class Record(State):
    span_id: str
    parent_id: str | None
    name: str
    service: str
    start: float  # seconds from the start of the trace: (start_ns - trace_start_ns) / 1e9
    duration: float
    failed: bool = False  # the status ERROR; UNSET and OK are not
    attributes: Mapping[str, str] = Default(factory=dict[str, str])
    events: Sequence[Event] = ()


TRACE: Sequence[Record] = (
    Record(span_id="a", parent_id=None, name="POST /chat", service="web", start=0, duration=1.8),
    Record(
        span_id="b",
        parent_id="a",
        name="llm.chat",
        service="llm",
        start=0.2,
        duration=1.4,
        attributes={"gen_ai.request.model": "large-1"},
        events=(Event(name="first.token", at=0.6),),
    ),
    Record(
        span_id="c",
        parent_id="b",
        name="tool.search",
        service="search",
        start=0.7,
        duration=0.5,
        failed=True,
    ),
)


def spans_of(records: Sequence[Record], /) -> Sequence[WaterfallSpan]:
    known = {record.span_id for record in records}
    children: MutableMapping[str | None, MutableSequence[Record]] = {}
    for record in records:
        # an orphan is promoted to a root
        parent = record.parent_id if record.parent_id in known else None
        children.setdefault(parent, []).append(record)

    def build(record: Record, /) -> WaterfallSpan:
        return WaterfallSpan(
            key=record.span_id,  # the row gets the id <view id>-<key>: the focus comes back to it
            label=record.name,
            # the outcome in words as well as in the tone
            description=f"{record.service} - error" if record.failed else record.service,
            start=record.start,
            # clock skew can end a span before it starts; a duration is never negative
            duration=max(0, record.duration),
            tone="error" if record.failed else "info",
            marks=[WaterfallMark(label=event.name, at=event.at) for event in record.events],  # outside the span: drawn at its end
            detail=Action(endpoint=Endpoint(examine, key=record.span_id), method="get"),
            children=[build(child) for child in children.get(record.span_id, ())],
        )

    return [build(root) for root in children.get(None, ())]


@view(name="trace")
def trace(selected: str | None = None) -> Node:
    return ui.waterfall(*spans_of(TRACE), label="A trace", current=selected, max_spans=500)


@view(name="span")
def span_panel(selected: str | None = None) -> Node:
    record = next((item for item in TRACE if item.span_id == selected), None)
    if record is None:
        return ui.card(ui.text("Choose a span.", tone="muted"), title="Span")

    return ui.card(
        ui.key_values(
            Term(name="Service", value=record.service),
            *(Term(name=name, value=value) for name, value in record.attributes.items()),
        ),
        ui.table(
            ["Event", "At"],
            [[event.name, f"+{event.at:.2f} s"] for event in record.events],
            label="Events",
            empty="No events.",
        ),
        title=record.name,
    )


async def examine(request: Request) -> Response:
    key = request.path_params["key"]
    if not any(record.span_id == key for record in TRACE):
        return refusal("No such span.", status_code=404)

    # the waterfall again with the span selected, and the panel: each is placed by its id
    return update(trace(key), span_panel(key))
```

- Put `trace()` and `span_panel()` in the page (`ui.vstack(trace(), span_panel())`, or side by
  side in a `ui.grid`) and the route `/spans/{key}` for `examine` in the application. The row is a
  button sending its `Action`: no `target` or `swap`, the answer places each view by its id. Each
  span has a `key` (its `span_id`) and the waterfall is a view, so the control of a row has the id
  `<view id>-<key>`: after the answer replaced the waterfall the focus is on the same row, and a
  keyboard user goes on with the next. `current=key` marks the examined row: highlighted, and
  `aria-current="true"` on its button. Row buttons are synced with `replace`: of several clicks
  the last one wins.
- Times are float seconds. OpenTelemetry timestamps are nanoseconds since the epoch, more than a
  float holds: take offsets from the start of the trace, `(span.start_ns - trace_start_ns) / 1e9`.
  A skewed clock can end a span before it starts, so the duration is `max(0, ...)`; an event may
  lie outside its span, and its mark is drawn at the nearer end of it. Tone is also said in words
  (`Texts.waterfall_*_text`): `ERROR` is `tone="error"`, `UNSET` and `OK` the default, and the
  outcome is said in the `description` too ("search - error").
- Spans which are parents of each other in a cycle never reach a root, so `spans_of` drops them;
  check the records first if the source cannot be trusted.
- A tree of any depth is written without recursion, but the `build` above is recursive: a trace
  deeper than the recursion limit of Python needs the tree made with a stack, or its deepest spans
  cut. Show what a person reads: `max_spans` bounds the rows (the axis still covers the cut spans,
  and a note says how many were left out); thousands of spans are written quickly but make a heavy
  page.
- A row can also open to a node instead (`detail=ui.key_values(...)`, a native `details`) - the
  right choice for a little detail which needs no request.

## A markdown editor with a preview

`ui.markdown_editor` posts the text to the `preview_endpoint` every time Preview is shown; the
endpoint renders it with `ui.markdown` (the library does not guess what is Markdown) and answers the
content. Save is an ordinary form, validated by the server.

```python
from starlette.requests import Request
from starlette.responses import Response

from paive import Node, fragment_response, read_form, refusal, ui, update, view
from paive.markup import htmx

LIMIT = 20_000


@view
def post_form(body: str = "", error: str | None = None) -> Node:
    return ui.form(
        ui.markdown_editor(
            "Body", name="body", preview_endpoint="posts/preview", value=body, error=error
        ),
        ui.form_actions(ui.button("Save", "submit")),
        endpoint="posts",
        label="Post",
        native_validation=False,  # a `required` area cannot be reported while Preview is shown
    )


async def preview(request: Request) -> Response:
    values = await read_form(request, limit=65_536)
    if values is None:
        return refusal("The text is too large.", status_code=413)

    body = values.get("body", "")
    if len(body) > LIMIT:  # ui.markdown refuses text over its max_length
        return fragment_response(ui.message("Too long to preview.", tone="error"), status_code=422)

    return fragment_response(ui.markdown(body))


async def save(request: Request) -> Response:
    values = await read_form(request, limit=65_536)
    if values is None:
        return refusal("The form is too large.", status_code=413)

    body = values.get("body", "")
    if not body.strip():
        return update(post_form(body, "Write something."), status_code=422)

    # the saved post takes the place of the form: the element of the same id
    return update(htmx.div(ui.markdown(body), id=post_form.target().id))
```

## An export with validation and a download

A file the page just listed is a `ui.download_button` (a link with `download`: the page, and its live
streams, stay as they are). An export which depends on what the user chose is an action: the handler
validates, then answers with `Download`, which makes the page save the file - or refuses with a
toast and nothing is downloaded, which a link cannot show.

```python
import csv
import io

from starlette.requests import Request
from starlette.responses import Response

from paive import (
    Download,
    Endpoint,
    download_response,
    page,
    read_form,
    refusal,
    ui,
    update,
)

ROWS = [("2026-01", 12), ("2026-02", 15), ("2026-03", 14)]


async def report(request: Request) -> Response:
    # a link, for what the page lists
    return download_response("month,total\n2026-01,12\n", filename="report.csv")


async def sales_csv(request: Request) -> Response:
    try:
        rows = int(request.query_params.get("rows", len(ROWS)))

    except ValueError:
        return refusal("There is no such number of rows.", status_code=404)

    out = io.StringIO()
    csv.writer(out).writerows(ROWS[:rows])
    return download_response(out.getvalue(), filename="sales.csv")


async def export(request: Request) -> Response:
    values = await read_form(request, limit=4_096)
    try:
        rows = int("" if values is None else values.get("rows", ""))

    except ValueError:
        rows = 0

    if not 1 <= rows <= len(ROWS):
        return refusal(f"Choose between 1 and {len(ROWS)} rows.", status_code=422)

    return update(
        ui.toast("Export ready", tone="success"),
        navigate=Download(endpoint=Endpoint(sales_csv, query={"rows": rows})),
    )


async def sales(request: Request) -> Response:
    return page(
        "Sales",
        ui.download_button("Download the report", endpoint=report),
        ui.form(
            ui.number_field("Rows", name="rows", value=len(ROWS)),
            ui.button("Export", "submit"),
            endpoint=export,
            swap="none",
            label="Export",
        ),
    )
```

A `Download` leads to a route which takes `GET` and is of this site, or to an absolute address of an
origin listed in the context as `DownloadSources(origins=(...))` (the same for `ui.download_button`);
the file is named by the
server (`download_response` writes the one `Content-Disposition`). A file too large for memory is an
async iterable of `bytes` or a `Path`.

## A dashboard: stats, charts and layout primitives

Layout is `vstack`, `hstack`, `grid` and `flow`, never `style=`. Every chart takes a title, its data
and an `id` when the page shows several of one kind; `format` writes values as text.

```python
from paive import Node, ui
from paive.components import Datum, Series
from paive.formatting import decimal
from paive.markup import htmx

MONTHS = ["Jan", "Feb", "Mar", "Apr"]


def dashboard() -> Node:
    return ui.vstack(
        ui.hstack(
            htmx.h1("Sales"),
            ui.spacer(),
            ui.link_button("Export", href="sales/export"),
            wrap=True,
        ),
        ui.stats(
            ui.stat("orders", value="1 204"),
            ui.stat("revenue", value=decimal(48210.5)),
            ui.stat("trend", value=ui.sparkline(3, 5, 4, 8, 9, label="Orders per day")),
        ),
        ui.grid(
            ui.card(
                ui.line_chart(
                    "Revenue",
                    labels=MONTHS,
                    series=[
                        Series(name="2026", values=[12, 15, 14, 19]),
                        Series(name="2025", values=[10, 11, 13, 12]),
                    ],
                    format=decimal,
                    id="revenue",
                )
            ),
            ui.card(
                ui.bar_chart(
                    "Orders by region",
                    data=[
                        Datum(label="North", value=420),
                        Datum(label="South", value=310),
                        Datum(label="West", value=474),
                    ],
                    orientation="horizontal",
                    id="orders-by-region",
                )
            ),
            ui.card(
                ui.donut_chart(
                    "Share by plan",
                    data=[
                        Datum(label="Free", value=70),
                        Datum(label="Pro", value=25),
                        Datum(label="Team", value=5),
                    ],
                    id="plans",
                )
            ),
            min="large",
        ),
    )
```

The charts draw with `paive.markup.svg`, run no JavaScript, and put their data in a table under
"Show data". A card around a chart needs no title of its own: the chart has a caption.

## Choosing from many

A `select` is too long past a dozen options and a group of checkboxes past a handful.
`ui.combobox` (one) and `ui.multi_select` (any number, shown as chips) are native controls the
client script enhances, so the form is the same with or without it: the `select` owns the value and
a `multi_select` sends a repeated key. The options of the page are offered at once; with
`Suggestions` the rest comes from the server as the user types, in `?query=` (`QUERY_PARAM`), and
the endpoint answers `ui.suggested`. A value the user types (`custom=True`) or one the server
suggested is added to the `select` as a selected option, so what the form sends is only ever the
native control.

```python
from collections.abc import Sequence

from haiway import State
from starlette.requests import Request
from starlette.responses import Response

from paive import FormErrors, Node, bind_form, fragment_response, read_form_values, refusal, ui
from paive.components import QUERY_PARAM, Option, Suggestions

PEOPLE = ("Ada Lovelace", "Grace Hopper", "Linus Torvalds", "Margaret Hamilton")


class Assignment(State):
    assignee: str
    labels: Sequence[str] = ()


def assignment_form(
    assignee: str | Option = PEOPLE[0], labels: Sequence[str] = (), error: str | None = None
) -> Node:
    return ui.form(
        ui.combobox(
            "Assignee",
            name="assignee",
            options=PEOPLE[:2],  # offered before anything is typed
            suggestions=Suggestions(endpoint="assignees"),  # everyone else, by the server
            value=assignee,
            required=True,  # the mark only: the server checks it
            error=error,
        ),
        ui.multi_select(
            "Labels",
            name="labels",
            options=["bug", "docs"],
            values=labels,
            custom=True,  # Enter adds a label which is not listed
        ),
        ui.form_actions(ui.button("Save", "submit")),
        endpoint="assignment",
        label="Assignment",
        native_validation=False,
    )


async def assignees(request: Request) -> Response:
    text = request.query_params.get(QUERY_PARAM, "").casefold()
    return fragment_response(ui.suggested(*[name for name in PEOPLE if text in name.casefold()]))


async def save(request: Request) -> Response:
    values = await read_form_values(request, limit=65_536)
    if values is None:
        return refusal("The form is too large.", status_code=413)

    match bind_form(Assignment, values):
        case FormErrors() as refused:
            # echo what was sent: a value which is none of the options is fine here, the user
            # may have picked it from the suggestions
            return fragment_response(
                assignment_form(
                    values.get("assignee", ("",))[0],
                    values.get("labels", ()),
                    refused.fields.get("assignee"),
                ),
                status_code=422,
            )

        case Assignment():
            return fragment_response(ui.message("Saved.", tone="success"))
```

Keep the text input in view of the user's words: `placeholder`, `empty`, `remove_label`, `added_text`
and `removed_text` (or the `Texts` fields `combobox_empty`, `multi_select_empty`, `suggested_empty`,
`multi_select_remove_label`, `multi_select_added_text`, `multi_select_removed_text`) are the words of the
widget. An `Option(value="u-7", label="Ada")` carries the label of a value which is none of the
options. The enhancement keeps the focus in the input; do not move it from the answer of the
suggestions.

## Bulk actions on a table

A `Selection` gives the table checkboxes; `ui.bulk_actions` is the form they belong to. A `POST`
sends the keys as a repeated field, which `bind_form` reads as a `Sequence[str]`. A `GET` or
`DELETE` has `[form="<id>"]` added to its `include`, so its keys arrive in the address or the body.
Answer the action with the table again and nothing selected. A form of the server holds at most
1000 fields: one bulk action takes at most that many rows.

```python
from collections.abc import MutableMapping, Sequence

from haiway import State
from starlette.requests import Request
from starlette.responses import Response

from paive import (
    Action,
    FormErrors,
    Node,
    Target,
    bind_form,
    fragment_response,
    read_form_values,
    refusal,
    ui,
)
from paive.components import BulkAction, Row, Selection
from paive.markup import htmx

ORDERS = Target(id="orders")  # what the actions replace
BAR = Target(id="orders-bar")  # the form of the bar, which the checkboxes join
TOTALS: MutableMapping[str, str] = {"7": "12.50", "8": "8.00", "9": "3.20"}


class Chosen(State):
    order: Sequence[str] = ()


def orders_view(notice: str | None = None) -> Node:
    selection = Selection(form=BAR, name="order", scope="all")
    return htmx.fragment(
        ui.message(notice, tone="success") if notice else None,
        ui.bulk_actions(
            BulkAction(
                label="Delete",
                action=Action(
                    endpoint="orders/delete",
                    method="post",
                    target=ORDERS,
                    confirm="Delete the selected orders?",
                ),
                variant="danger",
            ),
            selection=selection,
        ),
        ui.table(
            ["Order", "Total"],
            (Row(key=key, cells=[f"#{key}", total]) for key, total in TOTALS.items()),
            label="Orders",
            row_headers=True,
            selection=selection,
        ),
    )


async def delete_orders(request: Request) -> Response:
    values = await read_form_values(request, limit=65_536)
    if values is None:
        return refusal("The form is too large.", status_code=413)

    match bind_form(Chosen, values):
        case FormErrors():
            chosen: Sequence[str] = ()

        case Chosen(order=chosen):
            pass

    for key in chosen:
        TOTALS.pop(key, None)  # a key of a row which is gone is skipped

    return fragment_response(orders_view(f"Deleted: {len(chosen)}."))


def orders_panel() -> Node:
    return htmx.div(orders_view(), id=ORDERS.id)
```

`scope="all"` keeps the keys of rows which are not shown (another page, a filter) as hidden inputs
while the client script replaces the table; `"shown"` drops them. Rows which a request adds to the
end of the table are `ui.table_rows(head, rows, selection=selection)`.

## A menu of actions for each row of a table

A menu needs an `id` of its own and, repeated in rows, a label that says whose row it is (the extra
words are visually hidden). An action is an `Action`; a destructive one says so in words and
confirms.

```python
from collections.abc import Mapping, MutableMapping

from starlette.requests import Request
from starlette.responses import Response

from paive import Action, Node, Target, fragment_response, ui
from paive.components import VISUALLY_HIDDEN, MenuAction, MenuLink, Row
from paive.markup import htmx

USERS = Target(id="users")
NAMES: MutableMapping[int, str] = {1: "Ada", 2: "Grace"}


def users_table(names: Mapping[int, str]) -> Node:
    return ui.table(
        ["User", "Actions"],
        (
            Row(
                cells=[
                    name,
                    ui.menu(
                        ("Actions", htmx.span(f" for {name}", css=VISUALLY_HIDDEN)),
                        MenuLink(label="Open profile", href=f"users/{uid}"),
                        "separator",
                        MenuAction(
                            label="Delete user",
                            action=Action(
                                endpoint=f"users/{uid}",
                                method="delete",
                                target=USERS,
                                confirm=f"Delete {name}?",
                            ),
                            variant="danger",
                        ),
                        id=f"user-{uid}-menu",
                        size="small",
                        align="end",
                    ),
                ]
            )
            for uid, name in names.items()
        ),
        label="Users",
    )


async def delete_user(request: Request) -> Response:
    NAMES.pop(int(request.path_params["uid"]), None)
    return fragment_response(
        htmx.fragment(users_table(NAMES), ui.toast("User deleted.", tone="success"))
    )


def users_panel() -> Node:
    return htmx.div(users_table(NAMES), id=USERS.id)
```

## An infinite list with `load_more` in a `ul`

Put `ui.load_more(..., container="li")` as the last child of the list. The endpoint answers the next
`li` items followed by a new `load_more`, or the items alone at the end; the answer replaces the
button's wrapper. By default it also loads when scrolled into view; the button stays for the
keyboard, and the focus moves to the first new item after a click.

```python
from urllib.parse import urlencode

from starlette.requests import Request
from starlette.responses import Response

from paive import Node, fragment_response, refusal, ui
from paive.markup import htmx

EVENTS = [f"Event {index}" for index in range(95)]
SIZE = 20


def events_after(start: int) -> Node:
    end = start + SIZE
    return htmx.fragment(
        [htmx.li(name) for name in EVENTS[start:end]],
        ui.load_more(endpoint=f"events?{urlencode({'after': end})}", container="li")
        if end < len(EVENTS)
        else None,
    )


async def events(request: Request) -> Response:
    try:
        start = int(request.query_params.get("after", 0))

    except ValueError:
        return refusal("No such events.", status_code=404)

    if start < 0:
        return refusal("No such events.", status_code=404)

    return fragment_response(events_after(start))


def events_list() -> Node:
    return htmx.ul(events_after(0), id="events")
```

Items and the next `load_more` are the same kind (`li` here); for a table body use `container="tr"`
with `columns=` and answer `tr` rows.

## An app screen: navigation, header, list and a confirmed delete

A screen is a `page` with `side=PageSide(content=...)` holding a `nav_list` (the main navigation, a
column beside the `main`, behind a Menu button under 900px; any `width` works, the `main` fills the
column; its links should be full or boosted navigations, so the drawer closes), and in the `main` a
`header_bar` (the page's `h1`) and a `section` of a `list_view`. A `sheet` or a
`confirm_dialog` is opened by `open_dialog`; its `Action` needs no `target` when the answer is an
`update`; the click closes the dialog before the answer comes. A delete answers with
`update(Remove(...), toast)`,
naming the row by its view. Give each repeated button a name which says whose row it is (the extra
words are visually hidden), and each dialog an id of its own.

```python
from collections.abc import Mapping, MutableMapping

from starlette.requests import Request
from starlette.responses import Response

from paive import Action, Node, PageSide, Remove, Target, page, ui, update, view
from paive.components import VISUALLY_HIDDEN, NavItem, NavSection, Option
from paive.markup import htmx

PEOPLE = Target(id="people")
FILTERS = Target(id="people-filters")
NAMES: MutableMapping[int, str] = {1: "Ada Lovelace", 2: "Grace Hopper"}


@view
def _person_row(uid: int, name: str) -> Node:
    removal = Target(id=f"delete-{uid}")  # made once: the opener, the dialog and its id agree
    return ui.list_row(
        name,
        description="Engineer",
        leading=ui.avatar(name, decorative=True),
        trailing=ui.hstack(
            ui.tag("active", tone="success"),
            ui.open_dialog(
                ("Delete", htmx.span(f" {name}", css=VISUALLY_HIDDEN)),
                target=removal,
                variant="danger",
            ),
            ui.confirm_dialog(
                id=removal,
                title=f"Delete {name}?",
                message="The person and their assignments are removed for good.",
                # no `target`: the answer removes the row by `update` and tells so; the click
                # closes the dialog before it comes
                action=Action(endpoint=f"people/{uid}", method="delete"),
                confirm_label="Delete",
            ),
            gap="small",
        ),
        href=f"people/{uid}",
    )


person_row = _person_row.keyed(lambda uid: uid)


def people_list(names: Mapping[int, str]) -> Node:
    return ui.list_view(
        [person_row(uid, name) for uid, name in names.items()], label="People", inset=True
    )


async def people(request: Request) -> Response:
    return page(
        "People",
        ui.header_bar(
            "People",
            description="Everyone on the team",
            actions=ui.hstack(
                ui.icon_button(
                    "refresh",
                    "Reload the list",
                    Action(endpoint="people/list", method="get", target=PEOPLE),
                ),
                ui.open_dialog("Filter", target=FILTERS, variant="secondary"),
            ),
        ),
        ui.section(
            htmx.div(people_list(NAMES), id=PEOPLE.id),
            title="Team",
            id="team",
            description="Open a person to see their assignments",
        ),
        ui.sheet(
            ui.filters(
                ui.filter_button(
                    "Status", name="status", options=[Option(value="active", label="Active")]
                ),
                endpoint="people/list",
                target=PEOPLE,
                label="Filter people",
            ),
            id=FILTERS,
            title="Filter people",
        ),
        side=PageSide(
            content=ui.nav_list(
                NavItem(label="Home", href=".", icon=ui.icon("home")),
                NavSection(
                    title="Team",
                    items=[NavItem(label="People", href="people", icon=ui.icon("users"))],
                ),
                label="Main",
                id="main-nav",
                current="people",
            ),
        ),
    )


async def delete_person(request: Request) -> Response:
    uid = int(request.path_params["uid"])
    NAMES.pop(uid, None)
    return update(Remove(target=person_row.target(uid)), ui.toast("Person deleted.", tone="success"))
```

## Redirect after an action

A form submit that succeeds and moves on answers with `update(navigate=...)`: a handler or an
`Endpoint` for a full navigation to its page (its route has to take `GET`), `Redirect(url=...)` for
one to a text address, `Location(url=...)` for one without a full page load, `"refresh"` to reload.
`htmx.respond(..., navigate=...)` is the lower level, which takes no handler.

```python
from starlette.requests import Request
from starlette.responses import Response

from paive import Endpoint, page, ui, update


async def order(request: Request) -> Response:
    return page("Order", ui.text(f"Order {request.path_params['order_id']}"))


def done(order_id: int) -> Response:
    # Route("/orders/{order_id:int}", order): the browser goes to /orders/7
    return update(navigate=Endpoint(order, order_id=order_id))
```

Not a `303`: htmx sends with `fetch`, which follows a redirect on its own and places the page it
lands on into the target.

## Conventions of a user: time zone, number and date formats

`paive.formatting` writes by a `Formats` read from the context - `Formats()` is `UTC`, `1 234.5`,
`2026-01-31 08:05 UTC`. Set one per request from the preference of the user and every number,
date and time the request renders follows it, in the library's components too. There are no named
locales (no CLDR without a dependency): the convention is spelled out from its fields.

```python
from datetime import UTC, datetime

from haiway import ctx

from paive import Formats, ui
from paive.formatting import day, decimal, moment
from paive.markup import render

EUROPEAN = Formats(
    time_zone="Europe/Warsaw",
    decimal_mark=",",
    group_mark=" ",
    date_order="dmy",
    date_mark=".",
)


def formats_of(preference: str | None) -> Formats:
    # the preference is the application's own - a setting, a cookie; here it is a name
    return EUROPEAN if preference == "europe" else Formats()


async def report(preference: str | None) -> str:
    at = datetime(2026, 7, 1, 8, 5, tzinfo=UTC)
    async with ctx.scope("request", formats_of(preference)):
        return render(
            ui.vstack(
                decimal(1234.5),  # 1 234,5
                moment(at),  # 01.07.2026 10:05 UTC+02:00
                ui.meter("Disk", value=1234.5, min=0, max=5000),
            )
        )
```

A `formats=` given to one call wins over the context (`moment(at, formats=Formats())`). The
`datetime` attribute of `time_of` stays UTC. A zone other than `UTC` is read from the time zone
database - on Windows, install the `tzdata` package. `week_start` (`"sunday"`) is the first day of
the week in the calendar of a date (`picker="calendar"`). Equal decimal and group marks and an unknown
zone are refused when the `Formats` is made, so a bad preference fails where it is read, not in
the middle of a page.

## Another language

Every default text of the library is a field of `Texts` - `Nothing to show.`, `Close`, `Page 2 of 5`,
the skip link of a page, the messages of `bind_form` - and is English. Put a `Texts` of the language
in the context, per request, and every text you did not give to a component yourself follows it. A
field is named by the component and the parameter (`ui.table(empty=)` is `table_empty`); the texts
of the charts are the `chart` field (a `ChartText`), those of the calendar of a date, with
the names of the months and weekdays, the `calendar` field (a `CalendarText`), those of the form
binding the `binding` field (a `BindingText`), and those of the error answers the `errors` field (an `ErrorText` of
`ErrorWording`s). `lang` of `Texts` is the language of the texts: the default `lang` of a page and
of an error page. Only the fields you give change; the others stay English.

```python
from haiway import ctx
from starlette.requests import Request
from starlette.responses import Response

from paive import BindingText, ErrorText, ErrorWording, Texts, page, ui
from paive.components import ChartText

POLISH = Texts(
    lang="pl",
    table_empty="Brak danych.",
    dialog_close_label="Zamknij",
    toast_dismiss_label="Odrzuć",
    pagination_previous_label="Poprzednia",
    pagination_next_label="Następna",
    pagination_status="Strona {number} z {count}",
    tag_remove_label="Usuń {label}",
    page_skip_label="Przejdź do treści",
    chart=ChartText(
        category_head="Kategoria", value_head="Wartość", categories="{count} kategorii"
    ),
    binding=BindingText(missing="Podaj wartość", invalid_int="Podaj liczbę całkowitą"),
    errors=ErrorText(
        not_found=ErrorWording(title="Nie znaleziono strony", message="Pod tym adresem nic nie ma."),
        home_label="Wróć na start",
    ),
)


def texts_of(language: str) -> Texts:
    # the language is the application's own - a header, a setting; here it is a name
    return POLISH if language == "pl" else Texts()


async def tasks(request: Request) -> Response:
    async with ctx.scope("request", texts_of(request.query_params.get("lang", "en"))):
        return page(
            "Zadania",
            ui.table(["Zadanie"], [], label="Zadania"),  # Brak danych.
        )  # lang="pl" of the Texts
```

A text given to one call wins over the context (`ui.table(..., empty="Pusto.")`), and the context
wins over the default; where there is no `Texts` the English ones apply. A text with placeholders
(`{count}`, `{number}`, `{label}`, `{reason}`) may use only those its field documents - another is
refused when the `Texts` is made, so a bad translation fails where it is loaded, not in the middle
of a page. For a whole server, put the `Texts` in the `ServerContext` next to `Branding`. `lang` of
`page` is the language of the document itself, which the browser reads: the `Texts.lang` of the
context when not given. The details of the `HTTP`
errors the readers of a body raise are not part of a page and stay English. The error answers use
the `Texts` of the `ServerContext` (a middleware's for the `404` and `405` of the router); the
cross-origin `403` is answered before the middleware of the application, so it has only those of the
`ServerContext` - unless the application has a `Localization`, which chooses the language first.

Several languages in one application: give `application` a `Localization` instead of choosing the
`Texts` yourself. Each `Language` is a `Texts` (its `lang` is the tag), a `Formats` and `content`,
the application's own `State` for the language (the same types in every language, or the
application does not start), read with `ctx.state(Type)`. The request chooses the language by the
query parameter (`lang` by default, case-insensitive; a request of htmx which is not a navigation - a
boosted link or form, a restore of history - inherits the one of its page, `HX-Current-URL`; else the
default); there is no cookie, no `Accept-Language` and no path prefix.
Its `Texts`, `Formats` and `content` override those of the `ServerContext`, also for the
cross-origin `403` and the `500` page. Handlers used as addresses keep `?lang=` in a language other
than the default; text addresses and plain `GET` forms submitted without htmx do not (add a `ui.hidden` field with the language). `ctx.state(Texts).lang` is the
current tag, `ctx.state(Localization).tags` all of them, and `language_address(request, tag)` the
address of the current page in another language, for a switch (it always names the language,
the default one too, so it also works over `HX-Location`).

```python
from haiway import State, ctx
from haiway.starlette import ServerContext
from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Route

from paive import Language, Localization, Texts, application, language_address, page, ui


class AppTexts(State):
    title: str


LOCALIZATION = Localization(
    languages=[
        Language(texts=Texts(), content=[AppTexts(title="Tasks")]),
        Language(texts=Texts(lang="pl", table_empty="Brak danych."), content=[AppTexts(title="Zadania")]),
    ],
    default="en",
)


async def tasks(request: Request) -> Response:
    title = ctx.state(AppTexts).title
    return page(
        title,
        ui.table([title], [], label=title),
        ui.flow(
            *(ui.link(tag, href=language_address(request, tag)) for tag in ctx.state(Localization).tags),
            label="Language",
        ),
    )


app = application(ServerContext(), routes=[Route("/", tasks)], localization=LOCALIZATION)
```

Without `paive.application`, add `localization_middleware(config)` as the first of the `middleware`, within the
context of each request, and localize your own `exception_handler`. See the Localization page of the
documentation.

## Testing

Render and assert; no browser or network for the server side. Provide the context the way the
application does when a function reads `Branding` or `Styles`. A page is a `Response`: read its
`Content-Security-Policy` header. `page` reads the request being served, so a test serves it
through the application.

```python
import pytest
from haiway import ctx

from paive import Branding, main_css_src, ui
from paive.markup import Styles, htmx, render


def test_a_message_is_an_alert_when_it_is_an_error() -> None:
    assert 'role="alert"' in render(ui.message("Broken", tone="error"))


def test_text_stays_text() -> None:
    assert "<script>" not in render(htmx.p("<script>alert(1)</script>"))


@pytest.mark.asyncio
async def test_the_stylesheet_address_follows_the_context() -> None:
    async with ctx.scope("test", Branding()):
        before = main_css_src("/")

    async with ctx.scope("test", Branding(), Styles.of(htmx.style(color="red"))):
        assert main_css_src("/") != before
```

A declared handler is the function it was: a test calls it with its parameters, and an action with
its `Submitted` first. This is enough for an answer which writes no address and is no `page`, as those
need the request being served.

```python
import pytest
from haiway import State
from starlette.responses import Response

from paive import FormErrors, Submitted, action, ui, update


class TaskForm(State):
    title: str


@action("/tasks/{task_id}", method="put", limit=65_536)
async def save_task(submitted: Submitted[TaskForm], task_id: int) -> Response:
    match submitted.result:
        case FormErrors():
            return update(ui.toast("Not saved", tone="error"), status_code=422)

        case task:
            return update(ui.toast(f"{task.title} saved", tone="success"))


@pytest.mark.asyncio
async def test_a_task_is_saved() -> None:
    submitted = Submitted(values={}, files={}, result=TaskForm(title="Release"))
    answer = await save_task(submitted, task_id=7)
    assert answer.status_code == 200
    assert b"Release saved" in answer.body
```

Everything else is asked for through the application, with Starlette's `TestClient` (it needs
`httpx2`): a page and its policy, the reading of the address and of the form, the navigation. The
application of a test serves only the handlers it needs - those whose addresses are written too.

<!-- not-run -->
```python
from starlette.responses import Response
from starlette.testclient import TestClient

from paive import application, declared, page, screen, ui


@screen("/tasks")
async def tasks() -> Response:
    return page("Tasks", ui.link("Release", href=task_page.at(task_id=7)))


@screen("/tasks/{task_id}", parent=tasks)
async def task_page(task_id: int) -> Response:
    return page(f"Task {task_id}", ui.header_bar("Task", leading=ui.back_link()))


def test_a_task_leads_back_and_has_no_unsafe_inline_policy() -> None:
    with TestClient(application(routes=declared(tasks, task_page))) as client:
        answer = client.get("/tasks/7")
        assert client.get("/tasks/first").status_code == 404

    assert 'href="/tasks"' in answer.text
    policy = answer.headers["content-security-policy"]
    assert "'unsafe-inline'" not in policy
    assert "default-src 'none'" in policy
```
