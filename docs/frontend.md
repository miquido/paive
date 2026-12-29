# Pages, Serving and Styling

The frontend half of paive: the behaviour of the components in the client script (bundled into
`assets/paive.js`; the components themselves are in [Components](components.md)), answering with
`update` and views, addresses, pages, design tokens and `Branding`, styles written in code, and the
helpers which serve pages, fragments and event streams under a strict content security policy, with
their telemetry. The last section is the lower level: markup and answers placed by hand, and the
hooks of the client script for components built elsewhere. Everything is written with
[`paive.markup`](markup.md).

## Components

The components are documented in [Components](components.md): the `ui` namespace (layout,
containers, typography and media, icons, actions, feedback, overlays and menus, lists, navigation,
forms and validation, data and content, editors, chat, charts and graphs), the value types they
take, and what an application has to supply for each. Their styles are always in `assets/paive.css`,
nothing is declared for them.

### Accessibility

The base styles keep the current tab, row and focus visible in forced colors, and the base font size
is relative (`--pv-size` is a percentage, `100%`: the root is the font size the reader chose, 16px
by default, and the text of a page `0.875rem`), so the font size of the browser is respected. Font
sizes and spacing are in `rem`.

### Formatting

`paive.formatting` formats what views show alike: `number(value)` separates the thousands of a whole
number (`1 234 567`), `decimal(value, places=3, grouped=True)` writes a number with up to `places`
decimals, trailing zeros dropped (`1 234.5`, `0.25`, `-3`), `percent(fraction, places=0)` a
percentage with halves rounded away from zero, from the decimal the fraction is written as (`0.125`
is `13%`, `0.285` is `29%`; with `places=1`, `0.1225` is `12.3%` in the marks of the `Formats`): the
rule of `ui.progress`, `ui.meter` and the charts, `day(date)` a date (`2026-11-24`), `moment(at)` a
moment (`2026-11-24 09:30 UTC`, to the second with `seconds=True`) and `time_of(at)` a `time`
element holding `moment(at)`, its `datetime` attribute written to whole seconds in UTC
(`2026-11-24T09:30:00+00:00`) whatever the conventions, and `duration(seconds)` a length of time in
the unit which suits it (`40 µs`, `412 ms`, `1.24 s`, `2 min 05 s`, `1 h 02 min`, the decimal mark
of the `Formats`; a negative or not finite value is refused). A `datetime` without a time zone is
taken as UTC.

The conventions are a `Formats` value (`from paive import Formats`):

| Field          | Values                                                                 | Default  |
| -------------- | ---------------------------------------------------------------------- | -------- |
| `time_zone`    | an IANA key, `Europe/Warsaw`                                           | `UTC`    |
| `decimal_mark` | `.` or `,`                                                             | `.`      |
| `group_mark`   | space, no-break space, narrow no-break space, `,`, `.`, `'` or nothing | space    |
| `date_order`   | `ymd`, `dmy`, `mdy`                                                    | `ymd`    |
| `date_mark`    | `-`, `.`, `/`                                                          | `-`      |
| `clock`        | `24h` (`17:30`), `12h` (`5:30 PM`)                                     | `24h`    |
| `week_start`   | `monday`, `friday`, `saturday`, `sunday`                               | `monday` |
| `zone_shown`   | write the zone after a moment                                          | `True`   |

Put one into the context and every function above, with the components which write numbers and times
(`ui.progress`, `ui.meter`, the default value format and the shares of the charts, the time of
`ui.chat_message`, the week and the today of the calendar of `ui.date_field`), follows it; a
`formats=` given to a call wins over the context, and outside a context the defaults apply. The
defaults write exactly what paive always wrote. For an application in several languages the
`Formats` belongs to the `Language`, see [Localization](localization.md). The decimal and the group
mark must differ, and the `time_zone` must load, or the value is refused when it is made. The
numbers of an SVG path are never formatted by it.

A moment is converted to the `time_zone` with the offset of that moment, so both sides of a change
of summer time are right. The zone shown after it is `UTC` for UTC and the offset (`UTC+01:00`) for
any other: an abbreviation (`CET`, `IST`) is ambiguous and the time zone database does not always
have one. `UTC` is `datetime.UTC` and needs no database; any other zone is read from the system's,
which Windows does not have - an application which sets another zone there installs the `tzdata`
package itself. The `12h` clock writes `AM`/`PM`.

There are no named locales and no names of months or weekdays: they come from CLDR, which paive
cannot carry without a dependency. Write the convention out of the fields, and the words in the
application's own language (see the recipe "Conventions of a user").

### Texts and translation

Every default text of the library - the label of a close button, `Nothing to show.`, `Page 2 of 5`,
the messages `bind_form` shows, the skip link of a page - is a field of `Texts`
(`from paive import Texts`), in English. Put one in the context, per request or for the whole
server, and every component which was given no text of its own writes the text of it:

```python
from haiway import ctx

from paive import BindingText, ErrorText, ErrorWording, Texts, ui
from paive.components import ChartText
from paive.markup import render

texts_pl = Texts(
    lang="pl",
    table_empty="Brak danych.",
    dialog_close_label="Zamknij",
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


async def tasks(language: str) -> str:
    async with ctx.scope("request", texts_pl if language == "pl" else Texts()):
        return render(ui.table(["Zadanie"], [], label="Zadania"))  # Brak danych.
```

A field is named `<component>_<parameter>`: `ui.table(empty=...)` is `table_empty`,
`ui.dialog(close_label=...)` is `dialog_close_label`. The text parameters of the components are
`str | None`, and `None` - the default - means the field; a text given to a call always wins, and
where the context holds no `Texts` (or there is no context) the English defaults apply, written as
they always were. The texts of the charts are the `chart` field (a `ChartText`, also taken by
`text=` of a chart), those of the calendar of `ui.date_field` the `calendar` field (a `CalendarText`
of `paive.components`, with the names of the months and weekdays) and those of `bind_form` the
`binding` field (a `BindingText`, one message by what went wrong) and those of the answers to a
failed request the `errors` field (an `ErrorText`, see
[Error Pages and Toasts](#error-pages-and-toasts)); `page_skip_label` is the skip link of `page`,
`page_menu_label` its Menu button (the one of `PageSide`), `page_side_label` the button of a
`SideCollapse` and `guard_no_script` the notice of a `Guard`. The message of a field of `bind_form`
is, first that applies: the `FieldError` of its verifier, `messages=` of the call, then
`Texts.binding`.

A text with placeholders in braces (`{count}`, `{number}`, `{label}`) is a template: it may use only
the names its field documents, and nothing else of the format syntax; `{{` and `}}` write braces.
One which does not is refused with a `ValidationError` naming the field when the `Texts` is made,
not when a page is rendered. The client script has no texts of its own: it reads them from the
`data-` attributes the components write. The details of the `HTTPException`s of `read_form` and the
other readers stay English, as they are not part of a page: `error_handlers` (and so `application`)
does not show them, an error answer says what `Texts.errors` says. The language of the page itself
is `page(lang=)`, which defaults to `Texts.lang` (an error page uses that default), so set
`Texts.lang` with the translation. An application which serves several languages gives a `Language`
for each to `application(localization=...)`, which puts the `Texts` and `Formats` of the language of
each request into its context: see [Localization](localization.md).

## Answering with `update`

A handler of a request of htmx decides where its answer goes, and application code writes no element
id and no swap.

The element which holds an id is the one a view writes. `@view` turns a function which returns one
element into a `View`, which is called as the function is, and returns the element with an `id` of
its own:

```python
from starlette.requests import Request
from starlette.responses import Response

from paive import Action, Child, Node, Remove, page, ui, update, view


@view
def summary(*content: Child) -> Node:
    return ui.section(*content, title="Summary")


@view
def _order_row(number: int) -> Node:
    return ui.card(
        f"Order {number}",
        ui.button("Cancel", Action(endpoint=f"orders/{number}", method="delete")),
    )


order_row = _order_row.keyed(lambda number: number)


async def orders(request: Request) -> Response:
    return page(
        "Orders",
        summary(ui.text("2 orders")),
        order_row(1),
        order_row(2),
    )


async def cancel(request: Request) -> Response:
    # the key is in the address, `orders/{number}`; one answer, three parts: the summary is
    # replaced, a row goes, a toast tells it
    number = int(request.path_params["number"])
    return update(
        summary(ui.text("1 order")),
        Remove(target=order_row.target(number)),
        ui.toast(f"Order {number} cancelled.", tone="success"),
        changed="orders",
    )
```

- The id of a view is the name of the function and a short hash of the module and the qualified name
    of the function, as in `summary-2fd13b`, so it is the same in every request and every process of
    the same code. A view for the elements of a list is made in two steps: `@view` over the
    function, then `.keyed(...)` with a function of the first argument of the view, as
    `_order_row.keyed(lambda number: number)` above (a type checker infers the type of the argument,
    and refuses a view with no first positional parameter). The key is written after the id
    (`order-row-1a2b3c-2`). It is an `int` (not a `bool`), a `str` or a tuple of them, joined with
    `-`; a text of letters, digits, `-` and `_` up to 32 characters is written as it is, any other
    text as a short hash of its bytes, the same in every process. Any other key is a `MarkupError`.
    A view rendered more than once in a page needs distinct keys: the same id twice is a
    `MarkupError`. `View` and `KeyedView` are types for annotations; only `view()` and `.keyed()`
    make them
- `view(name="...")` pins the id. Leave the derived id to what lives for one request; pin it where
    it must outlive a change of the code. The derived id changes when the function is renamed or
    moved to another module, and a page loaded before a deploy then holds the old id: the answers of
    the new code find no element in it and stop updating it (the console of the browser warns of it)
    until the page is loaded again
- `View.target()` is the `Target` of the element, for `Remove`, `Action(busy=...)` and a `target`;
    `KeyedView.target(key)` takes the key itself (what the key function returns), typed
- The root of a view takes the id as the component allows. A root component with an optional `id`
    (every other `ui` component with an optional `id`, such as `ui.section` and `ui.card`) is made
    again with the id of the view, so what it derives from its id is right: the `<id>-title` of a
    `ui.section` and its `aria-labelledby`, the ids of a field. The function of the view still runs
    once. A component which needs an `id` (`ui.region`) is given `id=view.target()` in the function;
    any other root element has the id set. A root which already has another id is a `MarkupError`,
    and so is a function which returns anything but one element. The components inside the root are
    not touched. A component whose `id` names its control and not its element cannot be the root,
    and a view with one at its root is a `MarkupError`: `ui.field`, `ui.number_field`,
    `ui.text_area`, `ui.date_field`, `ui.time_field`, `ui.datetime_field`, `ui.month_field`,
    `ui.week_field`, `ui.checkbox`, `ui.checkbox_group`, `ui.radio_group`, `ui.select`,
    `ui.combobox`, `ui.multi_select`, `ui.value_list`, `ui.switch`, `ui.slider`, `ui.file_field`,
    `ui.drop_zone`, `ui.json_editor`, `ui.markdown_editor` and `ui.chat_composer`. Put it inside a
    container such as `ui.vstack(...)`
- A view is a function of its arguments, so what an answer replaces is built from the same arguments
    as the page was: have one function write the page's part and the answer's part

`update(*changes, status_code=200, navigate=None, changed=None, transition="default")` takes the
changes of the page and answers with them:

- an element with an `id` replaces the element of that id in the page (`outerHTML`), wherever it is
    and whichever element sent the request
- `Remove(target=...)` takes an element out of the page
- `Append(target=..., content=[...])` and `Prepend(target=..., content=[...])` add nodes at the end
    or at the start of an element, the others in it left as they are
- `Open(dialog=...)` opens a dialog the answer brings, `Close(target=...)` closes one, see
    [Dialogs of an answer](#dialogs-of-an-answer)
- an element which places itself, as `ui.toast` does (`hx-swap-oob`), is passed on as it is
- the element which sent the request is left alone, unless it is one of those replaced: the response
    carries `HX-Reswap: none`, also for a control with a `target` of its own
- `status_code` is the status of the response, and the changes are placed whatever it is: a refused
    form is answered with `status_code=422` and the form again. When the focus was in what the
    answer replaced, it goes to what asks for it (`autofocus`, as the error summary of a form does),
    or else to the first invalid field of the new form
- `navigate` moves the browser on: a handler or an `Endpoint` - the page of its route, which has to
    take `GET`, resolved when `update` is called (`update(navigate=tasks)`, see
    [Addresses](#addresses)) - or a [`Download`](#downloads), the file the browser saves while the
    page stays, or `"refresh"`, `"keep"` (the address stays) or the redirect, location or history
    change of `htmx.respond` for a text address; `changed` is the key of a `changed` event: the
    regions with `refresh=Refresh(on=key)` refresh. The response is never cached and carries
    `X-Content-Type-Options: nosniff`, as with `fragment_response`
- `transition` is the seconds the changes fade for, see [Fading the changes](#fading-the-changes)

The changes are placed in the order given. An id is replaced, removed, opened or closed once, and
then has no other change in the same answer: what is added to an element which is also replaced
would land in the old or the new one by the order alone, so give the new element with what it holds
instead. An `Append` and a `Prepend` may add to the same element, one of each. An `update` which has
nothing to change and no `navigate`, changes an id twice in the same way, replaces, removes, opens
or closes an id it also adds to, or holds an element without an `id`, a text or a fragment is a
`MarkupError`, and so is one which holds an element placed out of band (a toast) inside a changed
element, in an opened dialog or in the content of an `Append` or a `Prepend`: pass the toast as a
change of its own. An `Append` or a `Prepend` whose content renders nothing, and an `Open` of
anything but a dialog with an `id`, is a `ValidationError` when it is made.

The client script warns in the console, naming the selector, when an element which an answer
replaces is not in the page. While a request is in flight, the element which sent it is marked
`aria-busy`, or its `target` when it has one. An `update` has no target to mark, so
`Action(busy=...)` names the element to mark instead: the region the answer will replace. It may be
combined with a `target`.

```python
from starlette.requests import Request
from starlette.responses import Response

from paive import Action, Child, Node, page, ui, update, view


@view
def totals(*content: Child) -> Node:
    return ui.section(*content, title="Totals")


async def dashboard(request: Request) -> Response:
    return page(
        "Dashboard",
        totals(ui.text("Not counted yet.")),
        ui.button("Recount", Action(endpoint=recount, busy=totals.target())),
    )


async def recount(request: Request) -> Response:
    return update(totals(ui.text("Counted.")))
```

`Action.attributes()` gives `ActionAttributes`, an `HxAttributes` which also holds `data` where
`busy` is set (`data-busy`, which the client script reads). Spread into an element which has a
`data` of its own, merge the two: the element is given `data` twice otherwise, and a type checker
refuses it.

When an answer replaces several views, the focus returns to the view which held it.

### Adding to an element and refreshing a region

A list which grows - a log, a feed, rows loaded on request - is answered with what is new alone:
`Append` adds its nodes after the last child of the element of its `target` (`beforeend`), `Prepend`
before the first (`afterbegin`), in the order given. What is added is set up by the client script as
a replaced element is (a combobox, a menu, a tooltip in it work at once).

```python
from starlette.requests import Request
from starlette.responses import Response

from paive import Action, Append, Node, page, ui, update, view


@view
def messages() -> Node:
    return ui.list_view(ui.list_row("Welcome"), label="Messages")


async def inbox(request: Request) -> Response:
    return page(
        "Inbox",
        messages(),
        ui.button("Load newer", Action(endpoint=newer, busy=messages.target())),
    )


async def newer(request: Request) -> Response:
    # only the new rows travel; the ones in the page stay as they are
    rows = [ui.list_row("Hello"), ui.list_row("See you")]
    return update(Append(target=messages.target(), content=rows))
```

A region which shows data that other answers change refreshes itself:
`ui.region(..., refresh=Refresh(endpoint=..., on="key"))` (`Refresh` is exported by
`paive.components`) sends a `GET` to `endpoint` whenever an answer announces `changed("key")` -
`update(..., changed="key")` - and the handler answers with `update` and the region again, made by
the same view. A change which comes while a refresh still runs replaces it, so the newest answer is
the one shown, and the region is marked `aria-busy` meanwhile.

```python
from starlette.requests import Request
from starlette.responses import Response

from paive import Node, page, ui, update, view
from paive.components import Refresh


@view
def open_orders(count: int) -> Node:
    return ui.region(
        ui.text(f"{count} open orders"),
        id=open_orders.target(),
        refresh=Refresh(endpoint=orders_count, on="orders"),
    )


async def orders(request: Request) -> Response:
    return page("Orders", open_orders(2))


async def orders_count(request: Request) -> Response:
    return update(open_orders(3))
```

`ui.lazy` is the content of a page which comes later: it asks its `endpoint` once, as soon as it is
in the page, and the answer takes its place, see [the components](components.md).

### Dialogs of an answer

`Open(dialog=...)` opens a dialog which is not in the page before: what `ui.dialog`, `ui.sheet` or
`ui.confirm_dialog` writes, also as the root of a `@view`. `Close(target=...)` closes the dialog of
an id, beside whatever else the answer changes. A form in a dialog is the common case: the answer of
a button opens it, a refused form is answered with the form again while the dialog stays open, and a
saved one with the view of what was saved, the `Close` and a toast.

```python
from collections.abc import Mapping, Sequence
from typing import Annotated

from haiway import State
from starlette.requests import Request
from starlette.responses import Response

from paive import (
    Action,
    Close,
    FormErrors,
    Length,
    Node,
    Open,
    Target,
    bind_form,
    page,
    read_form_values,
    refusal,
    ui,
    update,
    view,
)

EDITOR = Target(id="team-editor")


class Team(State):
    name: Annotated[str, Length(min=1, max=40)]


@view
def team_view(team: Team) -> Node:
    return ui.section(
        ui.button("Rename", Action(endpoint=edit_team), id="rename-team"), title=team.name
    )


@view
def team_form(
    value: Team | Mapping[str, Sequence[str]], errors: FormErrors | None = None
) -> Node:
    return ui.model_form(
        Team, endpoint=save_team, labels={"name": "Name"}, value=value, errors=errors
    )


async def team(request: Request) -> Response:
    return page("Team", team_view(Team(name="Platform")))


async def edit_team(request: Request) -> Response:
    form = team_form(Team(name="Platform"))
    return update(Open(dialog=ui.dialog(form, id=EDITOR, title="Rename the team")))


async def save_team(request: Request) -> Response:
    values = await read_form_values(request, limit=4_096)
    if values is None:
        return refusal("The form is too large.", status_code=413)

    match bind_form(Team, values):
        case FormErrors() as refused:
            return update(team_form(values, refused), status_code=422)

        case saved:
            return update(team_view(saved), Close(target=EDITOR), ui.toast("Saved."))
```

- `Open` or `open_dialog`: use `Open` when the server has to decide what is asked, or whether
    anything is - a form filled from the current data, a confirmation which depends on it, the next
    step of a dialog - and for dialogs of many rows, as the page holds none of them until one is
    asked for. The dialog appears when the answer arrives. Use `ui.open_dialog(target=...)` for a
    dialog the page holds, which opens without a request, and with `load_endpoint=` when it should
    open at once and show a placeholder while its content loads
- An opened dialog is the last element of the body, modal, and fades as any dialog does
    (`--pv-duration`), never by `transition`. Once it is closed, by Escape, a button or a `Close`,
    it leaves the page after its fade
- A dialog of the same id which is in the page is replaced, without a fade. That is how a whole
    dialog is changed while it is open; a view inside it is changed as any other view. An `Open`
    with the id of a dialog the page wrote replaces that one as well, and it is gone once closed:
    give a dialog opened by answers an id of its own
- `Close` also closes a dialog the page wrote, which stays in the page and can be opened again. A
    dialog which is not in the page or not open is no error: the reader may have closed it while the
    request ran. The dialog closes whatever the status of the answer is
- The focus starts on what asks for it (`autofocus`), else on the first invalid field, else where
    the browser puts it. When the dialog closes, the focus goes back to what had it, else to the
    element which sent the request that opened the dialog - found by its `id` when an answer
    replaced it, so give an opener inside a view an `id` - else to the dialog around it or to the
    `main`
- A dialog may open another one above it. An answer may open the next one and close the one before
    (`update(Open(dialog=second), Close(target=FIRST))`)
- A request of a dialog which was closed meanwhile is not stopped, and what its `update` changes in
    the page is still placed. A refused form has no place left then, as it went with the dialog: add
    an error toast to the refusal when the reader has to know that nothing was saved
- Close a dialog with `Close`, not with a `Remove`, which does not give the focus back

### Fading the changes

An answer of `update` can fade what it changes. `transition` is the duration in seconds of each
change: what the answer places fades in as it is placed (an element which replaces another, the
nodes of an `Append` or a `Prepend`), and an element a `Remove` takes out fades out and leaves after
it. `None` or `0` places every change at once. The default, `"default"`, is the `transition` of the
`Motion` of the context, which is none unless the application sets it: nothing fades after an
upgrade, until `Motion` says so.

```python
from haiway import ctx

from paive import Motion


async def serve() -> None:
    async with ctx.scope("app", Motion(transition=0.33)):
        ...
```

`Motion` is read from the context as `Branding` and `Texts` are; outside a context it is `Motion()`,
which moves nothing. An `update(..., transition=0.5)` gives its own time and
`update(..., transition=None)` none, whatever the `Motion` says. A negative, infinite or
not-a-number `transition`, a `bool` and a value above 2147483.647 s (the longest a browser timer
waits) are a `MarkupError` (in `Motion`, a `ValidationError`). The time is written in whole
milliseconds, so less than half of one is none.

- The answer is complete once what leaves has left: the busy mark of the request goes and `changed`
    is announced after the fade out. What leaves is `inert` meanwhile, so no click or key reaches
    it, and as its fade begins it trades its id for one of its own and loses the ids inside it: a
    later answer sees it as gone, as after an instant delete - it finds none of those ids, a morph
    does not reuse the element for new content, and the answer to a request of the element itself (a
    `ui.lazy` still loading) places nothing, nor does a later change of the same answer aimed at it
    or into it. A change an application's own `htmx:before:swap` listener adds or retargets is not
    checked: aimed by reference at an element which fades out, or into one, htmx swaps it as usual.
    A swap the application cancels leaves it as it was; what comes in is set up at once, so it can
    be used while it fades in
- Only the answers of `update` follow `Motion`. What a component places by itself - `ui.lazy`, the
    items of "load more", a loaded tab panel, the items of a chat stream - and a morph never fade
- Nothing moves, and nothing waits, for a reader who asks the system for reduced motion. A toast
    never fades through this
- The easing is `--pv-ease`, for what comes in and for what leaves, see [Motion](#motion)

`update` writes the fade as the `pvFade:<ms>` modifier of the swap (`outerHTML pvFade:200ms`), which
the page script reads. At the lower level the same is `htmx.swap("outerHTML", fade="200ms")` and
`Swap(fade=...)`, see [Lower level](#lower-level-markup-and-answers-placed-by-hand).

## Addresses

`paive.application` adds the `routing()` middleware itself; with `haiway.starlette.application(...)`
add `middleware=[routing()]`. Then anywhere paive takes an address (the `Address` type,
`str | Handler | Endpoint`) you may pass the handler of a route instead of text. paive resolves it
from the current request to the root-absolute address of its route: the root path, the mount the
request came through and the path of the route, so it is right from a page at any depth and under
any mount point. A route with path parameters or a query is given as an `Endpoint`: the handler, a
keyword for each path parameter, and `query` (values are a text, a number or a sequence of them for
a repeated key).

```python
from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Route

from paive import Action, Endpoint, page, ui, update


async def tasks(request: Request) -> Response:
    return page("Tasks", ui.text("All tasks"))


async def task_detail(request: Request) -> Response:
    return page("Task", ui.text("One task"))


async def done(request: Request) -> Response:
    return update(navigate=tasks)  # the browser goes to /tasks


ROUTES = (
    Route("/tasks", tasks),
    Route("/tasks/{task_id}", task_detail),
    Route("/done", done, methods=["POST"]),
)


async def overview(request: Request) -> Response:
    history = Endpoint(task_detail, task_id=7, query={"tab": "history"})  # /tasks/7?tab=history
    return page(
        "Overview",
        ui.link("All tasks", href=tasks),
        ui.link("History", href=history),
        ui.button("Done", Action(endpoint=done)),
    )
```

- `Action(endpoint=handler)` takes the method of the route when it takes exactly one (`HEAD` is
    ignored); a method the route does not take is refused. With a text `endpoint` the `method` is
    required
- `update(navigate=handler)` and `update(navigate=Endpoint(...))` take the browser to the page of
    that route, resolved when `update` is called; a route known to take no `GET` is a `MarkupError`
    naming the handler
- `address(target)` returns the address as text, for the places which stay text: `Redirect`,
    `Location`, `PushUrl`, `ReplaceUrl` and the raw attributes of `htmx.*` elements, see
    [the lower level](#lower-level-markup-and-answers-placed-by-hand). It returns a text as it is
- The `current` of `ui.nav_list` and `ui.nav_tabs` may be a handler: it is compared as text with the
    `href`s after both are resolved, so a handler matches the same handler or the root-absolute
    address it resolves to (with mount and root path) - never a relative text address, which the
    error says when it may be the cause. On a page of a [declared screen](#declared-handlers) the
    current item is found without it
- A link (`href`), `ui.filters`, `ui.pagination`, `NavTab` and `LazyTab` request with `GET`: a
    handler whose route is known not to take it is refused when rendered. A handler is resolved
    while a request is served, so the `ui` functions are called inside the handler
- Static assets stay text: the `src` of `ui.image`, the sources of `Branding` and `Logo`, the
    favicon, and the absolute URLs of `PageMeta`. Build them below the mount base,
    `f"{mount_base(request)}logo.svg"`, as in [Icon and logo](#icon-and-logo)

Some routes are not addresses, and `address` and the components raise a `MarkupError` which names
why: a handler without a route; a handler wrapped when it was routed
(`Route("/x", guard(handler))`); `static_route`, which is a text address; a route below a `Mount`
with path parameters (`Mount("/{tenant}")`) or a `Host`; a handler with several matching routes. A
path parameter named `query`, `handler` or `params` cannot be given to an `Endpoint`: rename it.
Without `routing()` in the application, or outside a request, a handler as an address raises a
`MarkupError` which says so. A handler routed as a bound method (`Route("/x", obj.handle)`) is found
as well.

An address as text still works, and then the rules of the URL apply. A relative address
(`hx_get="items"`, `href="items"`) resolves against the URL of the page, so it points at the same
place only from pages at the same depth: `tasks` from `/tasks/3` is `/tasks/tasks`, from `/tasks` it
is `/tasks`. A text address to a page at another depth is built from the mount base,
`f"{mount_base(request)}tasks/{id}"`, which keeps the application working under any mount point
(`/app/tasks/3`, not `/tasks/3`). A root-absolute address (`/tasks`) is right only for an
application which is never mounted anywhere but the root; the examples of this documentation write
`/...` addresses for brevity. Prefer handlers, which have none of these limits.

A host server which mounts an application is covered in
[Inside Another Server](#inside-another-server). Element ids derived from field names (`pv-<name>`)
must be unique in a page: two fields named `q` in one page (a side search and a filter) give two
elements the id `pv-q`; give one another name or an `id`. Rendering refuses a repeated id with a
`MarkupError` naming both elements.

### Declared handlers

A handler can declare its own address instead of being listed in a `Route`. `@screen` is a page,
`@fragment` anything else a page asks for with `GET` - a part of it, a live stream, a file - and
`@action` a change, sent with `POST` or the `method` given (`"put"`, `"patch"`, `"delete"`). The
parameters of the function are the address, and `handler.at(...)` writes it, checked by the type
checker:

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

- `declared` takes modules too: `declared(pages, actions)` serves every handler defined in them, not
    one they import, nor one made by a factory of another module: give that one by its name. It
    returns routes, for `routes=` or a `Mount`, and plain `Route`s can stand beside them. The
    narrower of two paths which match is tried first (`/tasks/new` before `/tasks/{task_id}`); two
    handlers of one method at one path are refused, and so is a declared handler given to a `Route`
- A parameter which the path names is written `{name}`, its type being the annotation (`{name:path}`
    for a `str` with `/`: what the client sent, `..` included, not a safe path of a file), and has
    no default. Any other is read from the query: without a default it is required, and `X | None`
    needs `= None`. The types and the rules are those of `bind_form`: a blank text is absent, a
    sequence is a repeated key, `Length` and `Bounds` apply, and a `bool` is `True` when it is in
    the query and `False` when not, whatever its default. A parameter which is a `State` is the
    query read as a form, for a filter form or a list with many settings. A `Sensitive` one is
    refused
- A value which does not fit is answered `404`, as a page or a toast; other keys of the query are
    ignored
- `handler.at(...)` is an `Endpoint`, which leaves out what equals its default. Its address is read
    back as the values given, or is refused with a `MarkupError`: an address holds no blank text, no
    empty list where the default has items, no `datetime` without a time zone (one with a zone is
    written in UTC), so validate the text of a user first. An `Endpoint` of a declared handler
    written by hand is refused when the handler would not read it. The handler itself is an address
    when nothing has to be given
- The function is given no request: `current_request()` is the one being served. In a test call the
    handler as the function it is, `await task_page(task_id=7)`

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
    `messages=lambda: {"title": ctx.state(AppTexts).title_missing}`
- `limit` is required with a `Submitted` and refused without one. A body above it is answered `413`
    and one which is no form `400`, as a page or a toast, before the handler is called; a bad
    address is a `404` before the body is read
- `save_task.at(...)` leaves the form out, and a call takes it first:
    `await save_task(Submitted(values={}, files={}, result=TaskForm(title="A")), task_id=7)`
- The body is read once: `current_request()` still has the headers, but no body. An action without a
    `Submitted` reads none, and may read it itself with the readers of `paive.serving`
- An action with the method `"delete"` takes no `Submitted`: htmx sends the fields of a `DELETE` in
    the query, so read them as parameters, or as one which is a `State`

## Pages

`paive.pages` has what every page needs:

- `page(title, *content, script=None, guard=None, lang=None, ...)` answers with a whole page, and is
    the way to write one (every parameter is in the [API reference](reference/pages.md)). The
    addresses of the assets are made from the mount base of the request being served, so a page is
    written only within a handler, under the routing middleware (`paive.application` adds it;
    `routing()` otherwise). The page has the head of `page_head`, a `main` holding `content`, which
    the base styles lay out, and after it a toast region (so `ui.toast` can be sent to any page; it
    comes last for a keyboard user to reach the content first, and stays fixed in a corner). It is
    sent under the content security policy derived from it. `script` is an
    `htmx.inline_script(text, data=...)` whose `data` becomes its `data-*` attributes. A guarded
    page - one given `guard=Guard()` - is rendered `hidden` for its script to show it and holds
    `no_script_notice(guard.no_script)`; `Guard(no_script=...)` (exported by `paive` and
    `paive.pages`) carries the text of the notice (not blank). `htmx_config` configures htmx,
    `status_code` is the status of the response, `lang` the language of the page (the `Texts.lang`
    of the context when not given), `meta` what the page tells about itself (`PageMeta`, below),
    `width` the widest the `main` grows: `"normal"` 72rem, `"wide"` 96rem or `"full"`, the whole
    window, for a page of a `split_view`. `theme` is the colour scheme: `"system"` (the default)
    follows the user's system, `"light"` and `"dark"` write `data-theme` on the `html` element to
    force one. Every page starts with a skip link, the first focusable element of the body, which
    leads to `main#main` and shows only while it has the focus; `skip_label` is its text, in the
    language of the page. `side=PageSide(content=..., menu_label=None)` is the side column of the
    page, the place for the main navigation: written before the `main`, outside it, in a
    `header#side`, the banner landmark (so the ids `main` and `side` are taken by the page), where a
    `ui.nav_list` is the `nav` landmark itself. From 900px it is a sticky column of 16rem beside the
    `main`; under 900px it is hidden behind a Menu button (the text is `menu_label`,
    `page_menu_label` of `Texts` by default), written after the skip link, which opens it as a
    drawer from the start edge - a native popover, so Escape and a click outside close it, with
    `aria-expanded` and the focus handled by the page script. `PageSide` (exported by `paive` and
    `paive.pages`) refuses empty `content` (`None`, a blank text, a fragment or sequence of such)
    and an empty `menu_label`. The links of the side are meant to be full or boosted navigations: a
    boosted swap of the body replaces the side and so closes the drawer, while a link which swaps
    only a part of the page leaves an open drawer open. Any `width` works with a side: the `main`
    fills the column beside it, up to that width. `PageSide(collapse=SideCollapse(label=None))`
    (`SideCollapse` is exported by `paive` and `paive.pages`; `collapse=None`, the default, is a
    column which does not collapse) puts a button at the top of the side which collapses the column
    from 900px to 3.5rem: an item of a `ui.nav_list` shows its icon alone and a `ui.list_row` its
    leading content, the label staying the accessible name and shown in a tip beside the item on
    hover and on keyboard focus (Escape hides it), and the titles of the groups are dividers; the
    button shows its icon and `label` in the same tip. Give every item an icon (a row its leading
    content): collapsed, an item without one shows nothing but its tip. The current link of a
    `ui.nav_list` (`aria-current`) is marked by a bar on the start edge of the strip. The browser
    keeps the choice in its local storage, under the key `paive:page-side-collapsed` for the origin,
    and the page script applies it on each page and after a boosted swap of the body; a storage
    which refuses (a private window) keeps nothing. The button's name is `label` (`page_side_label`
    of `Texts` by default; not blank), the same in both states: it is the visible text while
    expanded and the tip collapsed, and `aria-expanded` carries the state. The button is not shown
    under 900px, where the drawer stays as it is, nor without scripting, where the side stays
    expanded. Other content of the side (a search field, links) is not collapsed and is clipped to
    the strip of 3.5rem and made `inert` while it is collapsed (the keyboard does not reach what
    cannot be seen; the trailing parts of an item, as the controls of a row, are `inert` too), so it
    belongs outside a side which collapses. Without `side` the page has neither the side column nor
    the Menu button. `ui.split_view` is for a side pane within the content
- `page_head(title, *, base, script=None, guard=None, htmx_config=HtmxLoading(), meta=PageMeta())`
    is the `head` alone, for a document of another shape which is built with `htmx.document` and
    sent with `page_response`: `meta charset`, `meta viewport`, `title`, the tags of `meta`,
    `link rel="icon"` with the icon of `meta`, else the `icon` of the `Branding` of the context,
    else `data:,` (no favicon request), the link to `assets/paive.css`, the `htmx-config` meta, the
    blocking script `assets/paive.js` and the page's `script`. `base` is `mount_base(request)`: the
    assets are linked by absolute paths below it, so the addresses are the same from a page at any
    depth and under any mount point. The script is loaded blocking, neither deferred nor async, so
    the inline scripts of the page find htmx ready. `page_head(guard=Guard())` unhides a guarded
    page without scripting, for the notice
- `PageMeta(...)` (`paive` and `paive.pages`), given as `meta=` to `page` or `page_head`, is what a
    page tells browsers, search engines and link previews: `description`
    (`<meta name="description">` and `og:description`), `icon` (the address of the favicon; it wins
    over `Branding.icon`, and without either the icon is the empty `data:,` one), `canonical` (an
    absolute `http` or `https` address: `<link rel="canonical">` and `og:url`), `image` (an absolute
    `https` address: `og:image` and `twitter:image`, read by the services which show a link preview,
    never by the page), `site_name` (`og:site_name`) and `indexed` (`False` writes
    `noindex, nofollow`). The OpenGraph tags (with `og:type` and `og:title` of the title, and a
    Twitter card) are written when any of `description`, `canonical`, `image` or `site_name` is
    given. A text or address which the checks refuse is haiway's `ValidationError`, raised when the
    `PageMeta` is made
- `HtmxLoading(config=...)`, given as `htmx_config=`, sets how htmx is configured, see
    [Content Security Policy](#content-security-policy)
- `no_script_notice(text=...)` is the notice a browser without JavaScript sees
- `changed(key)` is the event a response announces that the data of `key` changed with,
    `update(..., changed=key)`, and `on_changed(key)` the trigger part of an element which refreshes
    on it (`"<key>:changed from:document"`) - one name written once, so a typo cannot make a view
    stop refreshing silently. `ui.region(refresh=Refresh(...))` writes the listening for a region,
    see [Adding to an element and refreshing a region](#adding-to-an-element-and-refreshing-a-region)
- `READY`, `ON_READY` and `RELEASE` are the event contract below

```python
from paive import page, ui
from starlette.requests import Request
from starlette.responses import Response


async def orders(request: Request) -> Response:
    return page("Orders", ui.header_bar("Orders"), ui.text("Nothing yet."))
```

`current_request()` is the Starlette `Request` of the request being served, for the rare reads of
code which is not given the handler's `request` (a header, the body of a form). Every call within
one request returns the same `Request`, so its body is read once and kept. Read the body through
`current_request()` or through the handler's own `request`, never both: the body is sent once, so
the second gets only what the first left unread, and once the first read all of it, the second waits
until the client disconnects (then Starlette raises `ClientDisconnect`). The `max_body_size` of a
`Route` or a `Mount` limits a body read through it only when the application sets a `max_body_size`
of its own: read it with a `limit`, see [Reading Bodies](#reading-bodies). Outside a request,
without the routing middleware or in a websocket it raises `MarkupError`.

A page loads two assets, both served by `shared_routes()`: `assets/paive.css` and `assets/paive.js`.
They are linked, not embedded, so the browser keeps them; fragments are not affected. Only the
page's own inline scripts and styles are written into it, and a guarded page also holds the
library's own inline style, in a `noscript` in the head, which shows its notice without scripting.

### Events

`READY` is `"pv:ready"`, the name of the event the client script fires on `body` once, and
`ON_READY` is `"pv:ready from:body"`, the trigger of whatever loads data into a page
(`hx_trigger=ON_READY`). A page without a `guard` gets the event as soon as the document is loaded.
A guarded page (`guard=Guard()`), rendered `hidden`, waits for `RELEASE`, `"pv:release"`: the page's
own script dispatches it on `document` once the page may load its data (for example once the
application has settled who the user is), and `pv:ready` follows. Content which is swapped in later
has missed `pv:ready` and loads with `load`. A page without the client script can wait for
`pv:release from:document` itself.

A guarded page needs a script of its own that shows it, or it stays hidden: nothing else removes
`hidden` or dispatches `pv:release`. The script runs in the head as the page is parsed, so it waits
for the body, runs the application's own check, shows the body and releases the page:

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

The client script listens for `pv:release` on `document`; `pv:ready` follows it and the `div` loads
its summary. Reach the page with a link which is not boosted (see below), so the browser loads it
whole and runs the script. Without scripting the page shows only the notice of the guard.

#### History and boosted navigation

htmx 4 swaps the whole `body` for a boosted navigation (`hx_boost`) and for Back and Forward after a
restore, and it drops the `head` of the page it loads (the body is swapped as `outerSync`, which
keeps the element and replaces its attributes and children). So a boosted navigation runs **no
page-level inline script** (`page(script=...)`), and a guarded page's body stays `hidden`, as the
`pv:release` its script sends never comes. The client script announces `pv:ready` again for a body
swapped in - at once when the new body is not hidden, otherwise after a `pv:release` - so what loads
with `ON_READY` loads again; nothing else the page's script set up is repeated.

- Back and Forward are not swapped: the library default is `history="reload"` of `HtmxSettings`,
    with which htmx still pushes the address of a navigation but restores a page by loading it
    whole, so every script of the page runs. Setting `history=True` brings the swap back, and with
    it the above; `history=False` would stop htmx pushing addresses at all
- A guarded page cannot be made safe to reach by boosting - its script is the only thing which shows
    it. Reach it with a link which is not boosted (`hx_boost=False` on it, or outside any
    `hx_boost`), so the browser loads it whole
- A page which is not guarded and needs no `script` is fine to reach by boosting

## Customizing the Look

Applications adjust the look in two ways, and only these:

- `Branding`: overrides of the design tokens, for every scheme and for the dark one, and the icon
    and the logo of the application
- their own `Styles`: the rules of the application's own `Style` values, appended to the stylesheet
    after the library's and applied with `css=` on the application's elements

The library offers no way to replace its base or component styles, and a page has no parameter for a
stylesheet of its own.

## Branding

`Branding` holds the design tokens of the pages. It is a `State`, provided to the application
context:

```python
from paive import Branding, LightDark

Branding(
    variables={
        "--pv-radius": "4px",  # every scheme
        # the accent: the fill and its hover, the accent as a text and a mark, its tint and the
        # focus ring
        "--pv-accent": "#15803d",
        "--pv-accent-hover": "#166534",
        "--pv-accent-fg": LightDark(light="#166534", dark="#4ade80"),  # one value per scheme
        "--pv-accent-soft": LightDark(light="#dcfce7", dark="rgb(21 128 61 / 0.2)"),
        "--pv-focus": LightDark(light="#166534", dark="#4ade80"),
    }
)
```

| Field       | Meaning                                                           | Default |
| ----------- | ----------------------------------------------------------------- | ------- |
| `variables` | Overrides of design tokens: a text, or a `LightDark` of two texts | none    |
| `icon`      | Address of the favicon                                            | none    |
| `logo`      | The `Logo` which `ui.logo` shows                                  | none    |

A text is the value of the token in every scheme. `LightDark(light=..., dark=...)` gives each scheme
its own value; both are required and checked as CSS values when it is made. An application which
overrides a colour keeps the [contrast promise](#design-tokens) of the tokens in both schemes, so a
colour readable only on the light surfaces is given as a `LightDark`. The accent is four tokens
overridden together: `--pv-accent` is a fill (the primary button, the skip link, a done step) with
`--pv-accent-text` on it (override that one too when white is not readable on the fill),
`--pv-accent-hover` the fill under the pointer, `--pv-accent-fg` the accent as a text, a link, an
indicator or a mark, and `--pv-accent-soft` the tint of a selected or current item and of a date
range band. The ring of the keyboard focus is `--pv-focus`, a token of its own: override it with the
accent, or the ring stays in the default purple. Overriding `--pv-accent` alone changes only the
primary button and the other fills above, and leaves the links and the ring in the default accent.

Invalid variable names or values are rejected when the value is created. `Branding.stylesheet()`
renders the stylesheet of the tokens, which follows the font faces in `assets/paive.css`. The base
and component styles are not customizable.

### Icon and logo

`Branding.icon` is the favicon: every page writes it as `<link rel="icon">`, unless the page gives
its own `PageMeta.icon`, which wins. With neither, the page declares the empty icon, so browsers do
not request `/favicon.ico`. No `type` is written - browsers read the type of an icon from its
response - and the address is checked as the icon of a page is (relative, `http` or `https`).

`Branding.logo` is a `Logo` (`paive` and `paive.branding`), which `ui.logo` renders (see
[Components](components.md#typography-and-media)):

| Field      | Meaning                                                                          | Default  |
| ---------- | -------------------------------------------------------------------------------- | -------- |
| `src`      | Address of the image for the light scheme: `https` or relative, as for any image | required |
| `alt`      | The name of the application, as assistive technology reads it; not blank         | required |
| `dark_src` | Address of the image for the dark scheme                                         | none     |
| `width`    | Intrinsic width in CSS pixels, to reserve the space; given with `height`         | none     |
| `height`   | Intrinsic height in CSS pixels                                                   | none     |

A `Logo` which breaks a rule (a blank `alt`, a size which is not positive, an address the policy of
images refuses) raises haiway's `ValidationError`, and one with only one of `width` and `height` a
`ValueError`, when it is made.

Both are addresses of files which the application serves itself, with `static_route` and linked with
`static_version`, so a browser keeps them for good until they change. They stay text, as static
assets do ([Addresses](#addresses)): absolute below `mount_base(request)`, which is known only per
request; an application mounted under a prefix gives the `Branding` of its pages there, with
`ctx.updating(branding)`, taken from the one of its context so the token overrides stay:

```python
from haiway import ctx
from starlette.requests import Request

from paive import Branding, Logo, mount_base, static_route, static_version

# the content of the files of the application, read from where it keeps them
LOGO = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 4 1"><rect width="4" height="1"/></svg>'
)
LOGO_DARK = LOGO.replace("<rect", '<rect fill="#fff"')
ROUTES = (
    static_route("/logo.svg", LOGO, "image/svg+xml"),
    static_route("/logo-dark.svg", LOGO_DARK, "image/svg+xml"),
)


def branding_of(request: Request) -> Branding:
    base = mount_base(request)
    return ctx.state(Branding).updating(
        icon=f"{base}logo.svg?v={static_version(LOGO)}",
        logo=Logo(
            src=f"{base}logo.svg?v={static_version(LOGO)}",
            dark_src=f"{base}logo-dark.svg?v={static_version(LOGO_DARK)}",
            alt="Acme",
            size=(120, 32),
        ),
    )


# in the view which builds a page, `home` being the handler of the route of the first page:
#     with ctx.updating(branding_of(request)):
#         return page("Title", ui.header_bar("Title", leading=ui.logo(href=home)))
```

An application served at the root gives the `Branding` once, in its context, with its token
overrides. The dark image is shown by the stylesheet of the component, with the rules of the tokens:
the system preference, unless `data-theme` forces a scheme. A logo of a single image is shown in
both.

`htmx.inline_style` and `htmx.inline_script` are no third way to adjust the look: they write the
page's own style or script into one page, allowed by its hash, for the application's own elements.
An application which keeps that code in packaged files reads it with `importlib.resources`.

## Design Tokens

The `TOKENS` table in `paive/branding.py` is the only definition of them: each token with its light
value and, where the dark scheme differs, its dark one. `Token` is the type of their names, so
`Branding` accepts nothing else. The stylesheet is derived from the table, never kept as a file, and
built for each distinct combination of token overrides and `Styles`, not on every request: the 16
most recently used combinations are kept. It holds the light scheme, the dark one for the system
setting and for `data-theme="dark"`. `Branding.variables` overrides tokens: a text in every scheme,
a `LightDark` with its `light` value in the light scheme and its `dark` value in the dark one, for
any token. The tokens which have a dark value of their own (the colours other than the chart ones,
`--pv-bg` to `--pv-message-own` in the table, and the chart colours `--pv-chart-1` to
`--pv-chart-6`) are always written in the dark scheme, as their dark value or the override. A token
without one (`--pv-font`, `--pv-mono`, `--pv-size`, the radii, `--pv-gap`, `--pv-shadow` and the
motion tokens) is written there only when a `LightDark` gives it a dark value, and the light value
holds otherwise.

| Token                        | Light                                                                   | Dark                      |
| ---------------------------- | ----------------------------------------------------------------------- | ------------------------- |
| `--pv-font`                  | `"Fira Sans", system-ui, -apple-system, "Segoe UI", Roboto, sans-serif` | same                      |
| `--pv-mono`                  | `"Fira Code", ui-monospace, SFMono-Regular, Menlo, Consolas, monospace` | same                      |
| `--pv-size`                  | `100%`                                                                  | same                      |
| `--pv-radius`                | `6px`                                                                   | same                      |
| `--pv-radius-sm`             | `4px`                                                                   | same                      |
| `--pv-radius-md`             | `8px`                                                                   | same                      |
| `--pv-radius-lg`             | `12px`                                                                  | same                      |
| `--pv-radius-full`           | `999px`                                                                 | same                      |
| `--pv-gap`                   | `1rem`                                                                  | same                      |
| `--pv-bg`                    | `#f7f7f7`                                                               | `#090909`                 |
| `--pv-surface`               | `#ffffff`                                                               | `#171717`                 |
| `--pv-surface-2`             | `#eeeeee`                                                               | `#262626`                 |
| `--pv-border`                | `#e2e2e2`                                                               | `#404040`                 |
| `--pv-border-strong`         | `#737373`                                                               | `#737373`                 |
| `--pv-fill`                  | `rgb(9 9 9 / 0.08)`                                                     | `rgb(255 255 255 / 0.1)`  |
| `--pv-fill-hover`            | `rgb(9 9 9 / 0.12)`                                                     | `rgb(255 255 255 / 0.15)` |
| `--pv-fill-pressed`          | `rgb(9 9 9 / 0.18)`                                                     | `rgb(255 255 255 / 0.22)` |
| `--pv-fill-ghost-hover`      | `rgb(9 9 9 / 0.04)`                                                     | `rgb(255 255 255 / 0.05)` |
| `--pv-fill-ghost-pressed`    | `rgb(9 9 9 / 0.1)`                                                      | `rgb(255 255 255 / 0.12)` |
| `--pv-fill-disabled`         | `rgb(9 9 9 / 0.05)`                                                     | `rgb(255 255 255 / 0.07)` |
| `--pv-fill-subtle`           | `rgb(9 9 9 / 0.04)`                                                     | `rgb(255 255 255 / 0.06)` |
| `--pv-backdrop`              | `rgb(0 0 0 / 0.45)`                                                     | `rgb(0 0 0 / 0.65)`       |
| `--pv-focus`                 | `#461db8`                                                               | `#a498fe`                 |
| `--pv-focus-danger`          | `#9b2219`                                                               | `#fa796f`                 |
| `--pv-text`                  | `#090909`                                                               | `#ffffff`                 |
| `--pv-muted`                 | `#525252`                                                               | `#c6c6c6`                 |
| `--pv-text-tertiary`         | `#737373`                                                               | `#a3a3a3`                 |
| `--pv-text-disabled`         | `#a3a3a3`                                                               | `#525252`                 |
| `--pv-icon`                  | `#525252`                                                               | `#a3a3a3`                 |
| `--pv-accent`                | `#5524df`                                                               | `#5524df`                 |
| `--pv-accent-hover`          | `#461db8`                                                               | `#461db8`                 |
| `--pv-accent-text`           | `#ffffff`                                                               | `#ffffff`                 |
| `--pv-accent-fg`             | `#461db8`                                                               | `#a498fe`                 |
| `--pv-accent-soft`           | `#ecebff`                                                               | `rgb(85 36 223 / 0.2)`    |
| `--pv-ok`                    | `#17803d`                                                               | `#17a34a`                 |
| `--pv-ok-soft`               | `#dcfce7`                                                               | `#052e16`                 |
| `--pv-warn`                  | `#9d530f`                                                               | `#ffbf38`                 |
| `--pv-warn-soft`             | `#fff7d4`                                                               | `#442106`                 |
| `--pv-bad`                   | `#bb251a`                                                               | `#fa796f`                 |
| `--pv-bad-soft`              | `#fef3f2`                                                               | `#460d09`                 |
| `--pv-bad-soft-hover`        | `#fee4e2`                                                               | `#80231c`                 |
| `--pv-bad-soft-pressed`      | `#ffcdc9`                                                               | `#9b2219`                 |
| `--pv-bad-soft-text`         | `#9b2219`                                                               | `#ffcdc9`                 |
| `--pv-bad-soft-text-pressed` | `#80231c`                                                               | `#fee4e2`                 |
| `--pv-bad-fill`              | `#bb251a`                                                               | `#bb251a`                 |
| `--pv-avatar`                | `#0c66cc`                                                               | `#cce4ff`                 |
| `--pv-avatar-soft`           | `#ebf4ff`                                                               | `#00438f`                 |
| `--pv-message-own`           | `#ecebff`                                                               | `rgb(85 36 223 / 0.3)`    |
| `--pv-chart-1`               | `#5524df`                                                               | `#8469fb`                 |
| `--pv-chart-2`               | `#f79009`                                                               | `#f79009`                 |
| `--pv-chart-3`               | `#0c66cc`                                                               | `#0c66cc`                 |
| `--pv-chart-4`               | `#a498fe`                                                               | `#a498fe`                 |
| `--pv-chart-5`               | `#166534`                                                               | `#17a34a`                 |
| `--pv-chart-6`               | `#4da0ff`                                                               | `#4da0ff`                 |
| `--pv-shadow`                | `none`                                                                  | same                      |
| `--pv-duration-fast`         | `0.1s`                                                                  | same                      |
| `--pv-duration`              | `0.33s`                                                                 | same                      |
| `--pv-duration-slow`         | `0.5s`                                                                  | same                      |
| `--pv-ease`                  | `ease-in-out`                                                           | same                      |
| `--pv-ease-enter`            | `cubic-bezier(0, 0, 0.38, 0.9)`                                         | same                      |
| `--pv-ease-exit`             | `cubic-bezier(0.2, 0, 1, 0.9)`                                          | same                      |

What the tokens are for, where the table does not say: `--pv-surface-2` is for fields, the segmented
track and tonal groups; `--pv-text-tertiary` is for helpers on white, not on grey fills; `--pv-fill`
to `--pv-fill-pressed` are the secondary button at rest, under the pointer and pressed,
`--pv-fill-ghost-hover` and `--pv-fill-ghost-pressed` the ghost button (it has no fill at rest) and
`--pv-fill-disabled` every disabled button with a fill (the `subtle-danger` button is
`--pv-bad-soft`, an opaque fill, with `--pv-bad-soft-text` as its text; `--pv-bad-soft-hover` and
`--pv-bad-soft-pressed` are its fill under the pointer and pressed, `--pv-bad-soft-text-pressed` its
text pressed); `--pv-fill-subtle` is a recessed area (a read-only field, a stat, an editor gutter, a
drop zone at rest) and `--pv-backdrop` the backdrop behind a modal dialog, a sheet and the side
drawer; the fills listed before them are translucent, so they lie over the page or the surface, and
a subtle fill differs from whatever it sits on, which `--pv-bg` used as a fill does not. The corners
are one scale: `--pv-radius` for controls, `--pv-radius-sm` for small parts (menu items, tags,
chips, small buttons inside controls), `--pv-radius-md` for panels (popovers, menus, messages, cards
inside content), `--pv-radius-lg` for the larger boxes (a dialog, a drop zone) and
`--pv-radius-full` for pills (badges, switch tracks). `--pv-focus` is the ring of the keyboard focus
of every control (2px, with a 2px gap) and the focus bar of the fields, `--pv-focus-danger` the ring
of a destructive button and the error bar of a field, `--pv-bad-fill` the fill of that button
(`--pv-accent-text` on it), and `--pv-avatar` on `--pv-avatar-soft` the text and the background of
the blue avatar.

Motion has six tokens. The durations are `--pv-duration-fast` (a state changing colour: hover,
press, selection), `--pv-duration` (something appearing or leaving: an overlay, a menu, a toast, a
busy area dimming) and `--pv-duration-slow` (larger moves: the side column changing width, a sheet);
the easings are `--pv-ease` (state changes and moves, and the fades of `update`), `--pv-ease-enter`
(decelerating, for what appears) and `--pv-ease-exit` (accelerating, for what leaves). Under
`prefers-reduced-motion: reduce` every duration is `0s`: `Branding.stylesheet()` (part of
`paive.css`) ends with one block which sets them, after the tokens, so an override does not undo it.
An application turns the motion of the components off with:

```python
from paive import Branding

Branding(variables={"--pv-duration-fast": "0s", "--pv-duration": "0s", "--pv-duration-slow": "0s"})
```

The durations cover the motion of the components: state colour changes, the fades of overlays, the
toast entrance, the width of the side column and of the measure of an upload, the dim of a busy area
and the htmx indicator. They do not cover the fades of `update`, whose time comes from `transition=`
or `Motion` (leave them unset, or `Motion(transition=None)`), the loaders (`spinner` 0.8 s,
`skeleton` 1.4 s, `typing` 1.2 s, the stripe of an upload 1.2 s), which keep moving under reduced
motion by their own rule (a loader which stood still would look stuck; the stripe at half speed, the
`skeleton` not pulsing), and the fade out of a status toast (8 s, a timer), which steps instead of
fading under reduced motion.

The contrast promise of the tokens, kept in both schemes and checked by the tests of the library, is
the pairs the design writes text and marks in. At 4.5:1 or more: `--pv-text`, `--pv-muted` and
`--pv-accent-fg` on `--pv-bg`, `--pv-surface`, `--pv-surface-2` and `--pv-accent-soft`;
`--pv-text-tertiary`, a grey for helper text, on `--pv-surface` only (the library writes
`--pv-muted` for the helper text of its components); `--pv-accent-text` on `--pv-accent` and on
`--pv-bad-fill`; `--pv-avatar` on `--pv-avatar-soft`; `--pv-text` on `--pv-fill`, `--pv-fill-hover`
and `--pv-fill-pressed`; `--pv-bad-soft-text` on `--pv-bad-soft` and `--pv-bad-soft-hover`,
`--pv-bad-soft-text-pressed` on `--pv-bad-soft-pressed`; `--pv-ok`, `--pv-warn` and `--pv-bad` each
on `--pv-surface`, `--pv-bg` and its own soft token (`--pv-ok-soft`...). At 3:1 or more, for what is
not text: `--pv-border-strong`, the boundary of form controls, and `--pv-icon`, `--pv-focus` and
`--pv-focus-danger` on `--pv-bg`, `--pv-surface` and `--pv-surface-2`. A translucent colour, as the
dark `--pv-accent-soft`, is checked over the page and the surface it sits on. Other pairs are not
promised: the colour of a tone on `--pv-surface-2`, for one, may fall below 4.5:1. The box of a
field, `--pv-surface-2` without a border, is 1.08:1 to 1.32:1 against the page and the card: a gap
the design accepts, which the 2px `--pv-focus` bar of a focused field and the `--pv-focus-danger`
bar of an invalid one make up for in state, not in boundary. The skeleton bars, `--pv-fill` (about
1.2:1), are decoration and promised nothing.

The chart colours are the categorical palette of the charts, in a fixed order: a series keeps its
colour when others are hidden, and red is left for errors. In the dark scheme each is at least 3:1
against `--pv-bg` and `--pv-surface`; in the light one only `--pv-chart-1`, `--pv-chart-3` and
`--pv-chart-5` are, while the second, fourth and sixth are lighter (2.2 to 2.7:1). Charts therefore
name every series in text beside its colour, by a legend and the data as a table, and lines differ
by dash patterns and marker shapes too. An override should keep neighbours distinguishable.

Styles in code cannot hold at-rules, so the `@keyframes` are written in `base.css` with the other
base styles, and the public ones are named by constants of `paive.branding`: `TOAST_FADE`
(`pv-toast-fade`, a status toast fading out), `ENTER` (`pv-enter`, a toast fading in), `SPIN`
(`pv-spin`, the ring of `spinner`) and `PULSE` (`pv-pulse`, the blocks of `skeleton` and the dots of
`typing`). The styles which use `SPIN` and `PULSE` keep them under `prefers-reduced-motion`, but for
the blocks of a `skeleton`, which do not pulse then; `ENTER` runs over `--pv-duration`, which is
`0s` then, and `TOAST_FADE` steps instead of fading. The keyframes `pv-slide`, which runs the stripe
of the bar of an upload across it while it has no measure (by `translate`, in the direction of the
text), have no exported constant: they are internal.

### Motion

The components move a little, with the motion tokens above. An application changes or switches off
the durations through `Branding`, and under `prefers-reduced-motion: reduce` they are `0s`, so the
motion of the components below does not run for those readers.

- States change colour over `--pv-duration-fast`: buttons, menu items, tabs, list and table rows,
    fields and the other controls
- Overlays fade in over `--pv-duration`: a dialog, a sheet, a popover, a menu, the list of a
    combobox, a tooltip and the side drawer of a narrow page. They fade out on closing too where the
    browser supports it (Chromium); WebKit closes them at once
- An accordion stays still. The side column changes its width over `--pv-duration-slow`, the measure
    of an upload over `--pv-duration`
- A busy area - an element which carries `aria-busy` while a request runs - dims to 60% after 0.2 s,
    so an answer which comes at once shows nothing. Buttons, form controls, the page body and the
    chat log with its pending reply do not dim. An area which holds a loader (a `spinner` ring, a
    `progress`, the bar of an upload) does not dim as a whole, so the loader stays at full strength:
    what is around it dims. Under reduced motion it switches to the dim state after the same delay,
    without fading
- The loaders keep moving under reduced motion, since one which stood still would look stuck: the
    `spinner` and `typing` as they are, the stripe of the bar of an upload at half speed. Only the
    `skeleton` does not pulse then
- The change of an answer of `update` is a motion of its own, off unless the application sets
    `Motion`, see [Fading the changes](#fading-the-changes)

## Styles in Code

`htmx.style(...)` defines CSS next to the markup it styles. It returns a `Style`, which any element
takes as `css=` (one, or a list, merged with `class_`):

```python
from paive.markup import htmx

card = htmx.style(
    padding="1rem",
    background="var(--pv-surface)",
    when={":hover": {"box-shadow": "var(--pv-shadow)"}, " > :last-child": {"margin-bottom": 0}},
    media={"(max-width: 900px)": {"padding": "0.5rem"}},
)

htmx.div("...", css=card)
```

- Properties are keywords with underscores for hyphens (a trailing underscore for a Python keyword,
    `continue_`); the type checker knows them all. `declarations` (the positional argument) takes
    the ones which are not valid keywords, such as `--custom`. The mappings of `declarations`,
    `when` and `media` take names as CSS writes them, `"box-shadow"`. A property given both in
    `declarations` and as a keyword, or by two keywords which CSS writes the same (`font_size` and
    `font_size_`), raises `MarkupError`
- `htmx.style(declarations=None, /, *, when=None, media=None, starting=None, **properties)` returns
    the `Style`. `when` maps what follows the class in the selector to declarations, `media` maps a
    media condition to declarations, `starting` the values a newly shown element starts its
    transitions from (see [Markup](markup.md))
- A `Style` is a plain value named by a hash of its content (`pv-<hash>`), so equal styles are one
    rule and a style may be a module constant. There is no global registry
- The content security policy allows no inline styles, so the application declares the styles it
    uses as `Styles` state: `Styles.of(style, [more, styles])`, combined with `Styles.merged(...)`.
    `shared_routes()` serves them at the end of `assets/paive.css`, which every page links (the
    address carries a hash of the content, which is the cache busting). **A style which is not
    declared is missing from the page.** Only the application's own styles are declared: the styles
    of the components are always in the stylesheet. An application which has no styles of its own
    declares none

### What Is Accepted

| Part       | Accepted                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                  | Refused                                                                                                                                                                                                                       |
| ---------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Properties | Standard CSS properties which are not deprecated (from the MDN snapshot), custom properties `--name`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      | Typos (`colour`), deprecated and non standard ones, uppercase                                                                                                                                                                 |
| Numbers    | Unitless properties (`opacity`, `z-index`, `line-height`, `font-weight`, `flex-grow`, `order`...), custom properties, and `0` anywhere                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    | `width=100` - write `width="100px"`; `NaN`, infinities, booleans                                                                                                                                                              |
| Values     | Any text: keywords, lengths, `var(--pv-accent)`, `calc(...)`, colors, quoted strings                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      | Braces, `;`, backslashes, `@`, `<`, `>`, comments, the functions `url()`, `image()`, `image-set()`, `expression()`, `src()` and `element()`, unbalanced brackets or quotes, over 512 characters                               |
| `when`     | States `:hover`, `:focus-visible`, `:nth-child(2n+1)`; attributes `[disabled]`, `[type=checkbox]`, `[aria-expanded="true"]`; descendants `" p"`, `" > li"`, `" + li"`, `" ~ p"` (the key starts with a space: a bare `p` is refused); `:not()`, `:is()`, `:where()`, `:has(> img)` one level deep; a final pseudo-element `::before`, or one of the vendor pseudo-elements of a range, a progress bar, a meter and a date input: `::-webkit-slider-thumb`, `::-webkit-slider-runnable-track`, `::-moz-range-thumb`, `::-moz-range-track`, `::-moz-range-progress`, `::-webkit-progress-bar`, `::-webkit-progress-value`, `::-moz-progress-bar`, `::-webkit-meter-bar`, `::-webkit-meter-optimum-value`, `::-webkit-meter-suboptimum-value`, `::-webkit-meter-even-less-good-value`, `::-webkit-calendar-picker-indicator` | Classes and ids (`.x`, `#x`), nested functional pseudo-classes, `[data-x=1]` (unquoted values are identifiers), any other vendor pseudo-element (`::-webkit-scrollbar`), anything after a pseudo-element, over 200 characters |
| `media`    | Conditions such as `(max-width: 600px)`, `(prefers-color-scheme: dark)`, `print`, `(min-width: 40rem)`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    | Empty conditions, braces, `;`, `@`, quotes, the same functions as in values, unbalanced brackets, over 200 characters                                                                                                         |
| `starting` | The same keys as `when`, or `""` for the class itself; the values are read as in a base rule (properties, numbers and values as above)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    | Whatever `when` refuses in a key, and what a base rule refuses in a value                                                                                                                                                     |

Limits: 128 declarations in a rule, 32 rules in a style. Refusals raise `MarkupError` naming the
property, selector or condition. Values may use the design tokens.

### How They Combine

- The cascade follows the **order of declaration** in `Styles`, never the order of `css=[...]`. When
    two styles set the same property, the one declared later wins, also when styles are merged
- `when` rules are more specific than the base rule (`.pv-x:hover` over `.pv-x`), so states win over
    the base of any style
- A `media` rule is as specific as a base rule and comes right after its own style - it wins over
    its own base, but not over the base of a style declared after it. Give overrides which must win
    their own style, declared later, or put them in the same style
- `starting` rules are written after all the others, inside `@starting-style`, which adds no
    specificity: they give the values a newly shown element starts its transitions from, and an
    earlier rule of the same specificity would override them, so they come last
- Variants are separate small styles listed after the base one, as the components do:
    `css=[_BUTTON, _BUTTON_DANGER]`

## Serving

`paive.serving` answers pages and fragments and serves the shared assets; `paive.application` wires
them up, see [Application](#application):

| Helper                                           | Purpose                                                                                                                                                               |
| ------------------------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `page_response(page, status_code=)`              | A whole `Document` under the content security policy, `Referrer-Policy: no-referrer`, no-store                                                                        |
| `page_policy(page)`                              | The content security policy of a page, with the hashes of its inline code                                                                                             |
| `shared_routes()`                                | Routes for `assets/paive.css`, `assets/paive.js` and the bundled `assets/fonts/*`                                                                                     |
| `main_css_src(base)`, `main_js_src(base)`        | The addresses of the two assets below the mount base, versioned by their content                                                                                      |
| `static_route(path, content, media_type)`        | A route serving fixed content, cacheable                                                                                                                              |
| `static_version(content)`                        | The version of content, 12 hex characters of its hash - the `?v=` of the assets: link `f"{path}?v={static_version(content)}"` to a `static_route`                     |
| `no_store(response)`                             | Marks a response uncacheable and not sniffable                                                                                                                        |
| `mount_base(request)`, `mount_base_of(scope)`    | The path prefix a router is mounted at, with a trailing slash                                                                                                         |
| `read_body(request, limit=)`                     | The body of a request, `None` when above the limit - never held whole                                                                                                 |
| `read_form(request, limit=, keep_blank_values=)` | An urlencoded form as a mapping, `None` when above the limit                                                                                                          |
| `read_form_values(request, limit=, ...)`         | The same with every value of a repeated key: `Mapping[str, Sequence[str]]`                                                                                            |
| `read_multipart(request, limit=)`                | A `multipart/form-data` body as `MultipartForm` (`fields`, `files` of `UploadedFile`), `None` above the limit; `HTTPException` 400 when it is not one or is malformed |
| `event_stream_response(messages)`                | A stream of server-sent events (haiway's `StreamResponse`) from an async iterable of nodes and `ServerEvent`s, see [Server-Sent Events](#server-sent-events)          |
| `error_response(request, status_code, text=)`    | An error page, or a toast for a partial request of htmx, see [Error Pages and Toasts](#error-pages-and-toasts)                                                        |
| `refusal(text, status_code=)`                    | An error toast with `HX-Reswap: none`: for a handler which refuses a request of htmx                                                                                  |
| `error_handlers()`, `server_error`               | The `exception_handlers` and the `exception_handler` answering with `error_response`                                                                                  |

`CSS` and `JS` are the media types for `static_route`, `MAIN_CSS` and `MAIN_JS` the unversioned
addresses of the two assets (`assets/paive.css`, `assets/paive.js`). `page` is the usual way to
answer a page; `page_response` sends a `Document` built by hand. `update` (exported by `paive`, see
[Answering with `update`](#answering-with-update)) is the usual way to answer a request of htmx. For
a fragment placed where the request asked for it, `fragment_response` is described in
[Lower level](#lower-level-markup-and-answers-placed-by-hand).

### Application

`paive.application` is the one call which sets an application up. It is
`haiway.starlette.application` with what paive needs added, so that none of it is forgotten:

```python
from haiway.starlette import ServerContext
from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Route

from paive import Branding, Texts, application, page, same_origin, ui


async def start(request: Request) -> Response:
    return page("Start", ui.header_bar("Start"))


app = application(
    ServerContext(Texts(), Branding()),
    routes=[Route("/", start)],
    origin_check=same_origin(trusted_origins=["https://app.example.com"]),
    debug=False,
)
```

- the routes of `shared_routes()`, after the `routes` given
- the `routing()` middleware, so a route handler can stand for its address, see
    [Addresses](#addresses)
- the `origin_check` middleware, `same_origin()` by default, which refuses a request changing
    something that came from another site, see [Cross-Origin Protection](#cross-origin-protection);
    `same_origin(trusted_origins=[...])` lets other sites through, and `None` leaves the check out
    (for an application which checks the origin itself, or sits behind something which does)
- the answers to a failed request, see [Error Pages and Toasts](#error-pages-and-toasts):
    `error_handlers()` merged into the `exception_handlers` (those given by the application win) and
    `server_error` as the `exception_handler`, unless `exception_handler=` gives another

The context is a `ServerContext` as in Haiway: put the `Texts` and the `Branding` of the application
there. `middleware` is the application's own, and runs after the ones above, within the context of
each request. Everything else (`debug`, `max_body_size`...) is given to Starlette unchanged, except
`lifespan`: Haiway uses it to enter the context, so it cannot be given. What must start and stop
with the server (connections, pools) belongs to the `ServerContext`. `debug` is `False` unless
given, where Haiway turns it on by default: while it is on Starlette answers an unhandled failure
with its own debugging response, which shows the traceback, not with `server_error`.

The `origin_check` is a `SameOrigin` (what `same_origin(...)` returns) or `None`. The application
refuses with a `ValueError` any other `origin_check`, a `routing()` or a `same_origin()` in
`middleware` (the application adds the first, and `origin_check` is the second), a route of
`shared_routes()` in `routes` at the top level, a `lifespan` in the keywords for Starlette, and a
handler of `Exception` or `500` in `exception_handlers` (use `exception_handler=`).

The application serves the assets at the root only. A router mounted below it which serves pages
includes `shared_routes()` itself, so that the page finds its stylesheet and script below the mount
point; that is allowed, only a top-level duplicate is refused.

For a Starlette setup of your own, wire the same parts by hand into Haiway's application:

```python
from haiway.starlette import ServerContext
from haiway.starlette import application as haiway_application
from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Route

from paive import (
    Branding,
    Texts,
    error_handlers,
    page,
    routing,
    same_origin,
    server_error,
    shared_routes,
    ui,
)


async def start(request: Request) -> Response:
    return page("Start", ui.header_bar("Start"))


custom = haiway_application(
    ServerContext(Texts(), Branding()),
    routes=(Route("/", start), *shared_routes()),
    middleware=[routing(), same_origin()],
    exception_handlers=error_handlers(),
    exception_handler=server_error,
    debug=False,
)
```

Register no handler for `Exception` or `500` among the `exception_handlers`: the framework would
install it above the context of the request, where the `Texts` are not known. `server_error` is for
that.

### Inside Another Server

An application can also run as add-on routes of a server which already exists: a Starlette API
server, or FastAPI, which subclasses Starlette. Build the paive application with `application` and
mount it below a prefix of the host:

```python
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from haiway.starlette import ServerContext
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Mount, Route

from paive import Branding, Texts, application, page, ui


async def start(request: Request) -> Response:
    return page("Start", ui.header_bar("Start"))


paive_app = application(
    ServerContext(Texts(), Branding()),
    routes=[Route("/", start)],
    debug=False,
)


async def health(request: Request) -> Response:
    return JSONResponse({"status": "ok"})


@asynccontextmanager
async def lifespan(app: Starlette) -> AsyncIterator[None]:
    async with paive_app.router.lifespan_context(paive_app):
        yield


host = Starlette(
    routes=[
        Route("/api/health", health),
        Mount("/ui", app=paive_app),
    ],
    lifespan=lifespan,
)
```

Below the mount the application works as it does alone: the pages, the assets with their `?v=`
versions, the fonts, the addresses of route handlers (`Action(endpoint=greet)` becomes `/ui/greet`),
the answers of `update`, the cross-origin check and the error pages. It also works nested, below two
mounts (`/admin/ui`).

- `Mount` does not run the lifespan of the application it mounts, and Haiway prepares the
    `ServerContext` in that lifespan. Without it every request to paive fails with a `500`. A host
    which has no lifespan of its own passes `lifespan=paive_app.router.lifespan_context`; a host
    which has one (any API server which opens a pool or a client) enters the one of paive inside its
    own, as above. FastAPI takes the same function as `FastAPI(lifespan=lifespan)` and mounts with
    `api.mount("/ui", paive_app)`.
- Mounting keeps the two apart. The routes of the host do not pass through `same_origin()`, their
    `404` answers stay the host's own and not paive's error pages, and the error handlers of paive
    apply only below the mount.
- A bare `/ui` is redirected with `307` to `/ui/` by Starlette, which is the address the page
    resolves its relative addresses from.
- An address as text is built from `mount_base(request)`, see [Addresses](#addresses); the address
    of a route handler needs nothing.

Merging the routes of paive into the routes of the host, without `application`, also works, but then
the host has to add everything `application` adds, in this order:

- `Middleware(ContextMiddleware, context=ServerContext(...))` from `haiway.starlette.middleware`,
    outermost
- `routing()` and `same_origin()` as middleware
- the handlers of `error_handlers()` among the `exception_handlers` and, where the host has no
    handler of its own for it, `server_error` for `Exception`
    (`exception_handlers={**error_handlers(), Exception: server_error}`; Starlette installs that one
    outermost, above the context, which is where `server_error` belongs)
- `*shared_routes()` among the routes, and `lifespan=` the lifespan of that `ServerContext`

The `same_origin()` and the error handlers then apply to the routes of the host too: a cross-site
write to a JSON route is refused with an HTML `403`, and an `HTTPException` of the host is answered
with a paive error page. Leaving out the context middleware raises no error: `Branding`, `Texts` and
`Styles` silently take their defaults. Prefer mounting.

### Cross-Origin Protection

A page of another site can make the browser of a user send a request to the application, with the
cookies of the user. `same_origin(*, trusted_origins=())` is the middleware which refuses such a
request when it changes something, with no token and no state - the check of Go's
`http.CrossOriginProtection`. `application` adds it as its `origin_check`: `same_origin()` by
default, `same_origin(trusted_origins=[...])` to trust other sites, `None` to leave it out. A
request passes or is refused by the first of these which applies:

- the method is `GET`, `HEAD` or `OPTIONS` (these must not change anything), or the request is not
    HTTP (a lifespan, a WebSocket): it passes
- there is a `Sec-Fetch-Site` header (an empty header counts as absent): `same-origin` and `none`
    (the user typed the address) pass; any other value is refused unless the `Origin` is one of the
    `trusted_origins`
- there is an `Origin` header: it passes when its host and port are those of the `Host` header (the
    scheme is not compared, as it may differ behind a proxy which ends TLS) or when it is one of the
    `trusted_origins`; `Origin: null` and any other is refused
- neither header: the request does not come from a browser, and passes

`trusted_origins` are the origins of other sites which may send such requests, as
`https://app.example.com` or `http://localhost:3000`: a scheme (`http` or `https`), a host and
optionally a port, no path, query or trailing slash, compared without regard to case. One which can
never be the `Origin` of a request is a `ValueError` when the middleware is made, since it would
never match: a wildcard or an empty label in the host, an IPv4 address not in dotted decimal, an
IPv6 address not bracketed and written as a browser writes it (`http://[::1]:8000`,
`[::ffff:102:304]`), a port with a leading zero, empty or outside 1 to 65535. So is one with the
default port of its scheme (`https://x:443`, which a browser never sends - write it without the
port) or a host which is not ASCII (write it in punycode). Behind a proxy over plain HTTP the proxy
has to forward the original `Host`, else an unsafe request is refused. A refused request is answered
with `403` by [`error_response`](#error-pages-and-toasts): an error page, or a toast for a partial
request of htmx. The answer is written before the middleware of the application runs, so its words
are those of the `ServerContext` only.

### Error Pages and Toasts

A failed request is answered in the shape the request can take, by
`error_response(request, status_code, /, *, text=None)`:

- a request which is not made by htmx, a boosted one (`HX-Boosted: true`) and one which replaces the
    body (`HX-Request-Type: full` with an `HX-Target` of `body` or `body#<id>`) is answered with an
    error page: `page` with the title of the failure as its heading, the message, and a link to the
    start of the application (the mount base of the request), in the `lang` of the `Texts`
- any other request of htmx replaces a part of a page - one which only selects a part of the answer
    with `hx-select` too - and a page would be placed into the element it asked to update. It is
    answered with `refusal(text, /, *, status_code)`: an error toast with `HX-Reswap: none`, so
    nothing is swapped and the toast is moved into the toast region of the page

Both carry `status_code` (`400` to `599` for `error_response`, a `ValueError` otherwise) and are
never cached. `text` is what the message says for the failure at hand, the message of the status
when not given. Use `refusal` directly where a handler of a request of htmx refuses it and has no
place in the page to say so: htmx 4 swaps an error response like any other, so an empty body would
wipe the target (the table of a bulk action, the form being typed in).

The words are `Texts.errors`, an `ErrorText`: an `ErrorWording`, a `title` (the heading of the page)
and a `message` (the text under it, and the text of the toast), for `404` (`not_found`), `403`
(`forbidden`, also the answer to a refused cross-origin request), `405` (`method_not_allowed`),
`413` (`too_large`), any other `4xx` (`client_error`) and `5xx` (`server_error`), and `home_label`,
the text of the link of the page. None has a placeholder or is blank. The language of these texts is
`Texts.lang`, a language tag, and the `lang` of an error page.

The answers use the `Texts` of the `ServerContext` of the application, or those of a middleware
which enters its own `Texts` for the `404` and `405` of the router. The `403` of a refused
cross-origin request is answered before the middleware of the application runs, so it has only the
`Texts` of the `ServerContext`; with a `Localization`, that `403` and the `500` page are both in the
language of the request, see [Localization](localization.md).

```python
from paive import ErrorText, ErrorWording, Texts

texts_pl = Texts(
    lang="pl",
    errors=ErrorText(
        not_found=ErrorWording(
            title="Nie znaleziono strony", message="Pod tym adresem nic nie ma."
        ),
        home_label="Wróć na początek",
    ),
)
```

`error_handlers()` is the mapping to give as `exception_handlers`. It holds one handler for
`starlette.exceptions.HTTPException`, which is what the router raises for `404` and `405`, what the
readers of a body raise for `400` (another content type, a malformed multipart body), what Starlette
raises for `413` when a body is above the `max_body_size` of the route, and what a handler raises
with `raise HTTPException(status_code=...)`. The readers answer a body above their `limit` with
`None`, not an exception: answer that yourself, with `refusal(..., status_code=413)`, for instance.
It answers `error_response(request, exc.status_code)`: the detail of the exception is not shown. The
headers of the exception are kept (`Allow` of a `405`), and a status with no body (`204`, `304`) is
answered without one.

`server_error(request, exc)` is the `exception_handler` of the application, for a failure nothing
handled: it answers `error_response(request, 500)`, never the exception or its trace. Should that
fail too - the page cannot be written, the `Texts` of the context are broken - the answer is a plain
text `500`, so a failure of the error page never hides the failure it was written for. The server
raises the exception again after sending the response, which is where it is reported. While `debug`
is on, Starlette's own debugging response is given instead, see [Application](#application).

### Reading Bodies

`read_body`, `read_form`, `read_form_values` and `read_multipart` read at most `limit` bytes, and
answer `None` for a body above it, so choose `limit` for the largest body the route should take. A
`Content-Length` which is no non-negative number is refused the same way. Each records the refusal,
see [Telemetry](#telemetry).

- `read_form` and `read_form_values` answer `HTTPException` 400 for more than 1000 fields and for a
    body whose `Content-Type` is not `application/x-www-form-urlencoded` (parameters such as
    `charset` are ignored; no type is accepted for an empty body) -
    `Malformed form: not urlencoded`, which is what a `form(multipart=True)` sends, so read that
    with `read_multipart`
- `read_multipart` answers 400 for more than 1000 parts, a body which is not `multipart/form-data`
    with a boundary, a malformed part or header, a nested multipart, a part with a transfer encoding
    other than `7bit`, `8bit` or `binary`, a filename with control characters and a part without a
    name. paive splits the parts itself. The header block of a part is limited to 8 KiB and all the
    header blocks of a body to 64 KiB. Names and filenames are read as UTF-8, as browsers send them;
    a quoted value ends at the next `"`, a backslash is an ordinary character and only `%22` is read
    back as `"`. A bare CR or LF line end, control characters in a name or filename and a repeated
    `name` or `filename` parameter are refused as well. A part is a file only when its
    `Content-Disposition` has `filename` or `filename*`. Where a part has both `filename` and
    `filename*`, the latter is used when it decodes to a non-empty name. A file input left empty by
    the user is left out of `files`
- The multipart parser runs on the event loop and holds about 3 times the body in memory at its peak
    for a file part and about 4 times for a text field: a `limit` of 10 MB can take 40 MB at once.
    Keep `limit` as low as the largest upload allows

### Server-Sent Events

`event_stream_response(messages)` answers with a `text/event-stream`, which the page receives
through the official `hx-sse` extension of htmx 4 (vendored as `hx-sse.min.js` and part of
`assets/paive.js`; nothing to load). `messages` is an async iterable, and each item is sent as it is
produced:

- a `Node` is rendered on its own, escaped and within the limits of `render`, and sent as an unnamed
    message: the extension swaps it into the target of the connected element, by its `hx_swap`
- a `ServerEvent(name=, data="")` is a named message: it is fired as an event on the connected
    element and swaps nothing. `data` is available to listeners as `event.detail.data`; the name is
    checked as any event name. Another element reacts with `hx_trigger="name from:#feed"`

The page connects with `hx_sse_connect` (`hx-sse:connect`), a URL relative to the page like any
other. The connection opens on `load` unless `hx_trigger` says otherwise: on a guarded page use
`hx_trigger=ON_READY`, as for any content which loads data. `hx_sse_close` (`hx-sse:close`) names an
event which closes the stream when it arrives. The extension reconnects on its own when the stream
ends, so the endpoint may be asked again at any time. The stream starts with an empty comment, which
opens it before the first message; after it only `event:` and `data:` are written - no `id:` and no
`retry:`. The line breaks of `ServerEvent.data` reach listeners as `\n`.

A stream which is finite ends with the event `STREAM_END` (`"pv:end"`, exported from `paive`),
written when `messages` ends and when a message does not render. Put `hx_sse_close=STREAM_END` on
the connected element: without it the extension reconnects and replays the stream forever. If
`messages` raises, or the response is cancelled (the server shuts down, the client is gone), nothing
is added and the client reconnects, which is right for a live feed.

```python
from collections.abc import AsyncIterator

from paive import STREAM_END, Node, ServerEvent, event_stream_response, ui
from paive.markup import htmx
from paive.pages import ON_READY


def feed() -> Node:
    return htmx.div(
        id="feed",
        hx_sse_connect="feed/events",
        hx_trigger=ON_READY,
        hx_swap="beforeend",
        hx_sse_close=STREAM_END,
    )


async def entries() -> AsyncIterator[Node | ServerEvent]:
    yield ui.message("Started.", tone="info")
    ...


async def events(request):
    return event_stream_response(entries())
```

A message which does not render, or which holds an inline script or style (a fragment cannot), ends
the stream (with `STREAM_END`): the error is recorded and nothing of that message is written, as the
status has been sent already. An error of `messages` itself is not caught. The response is
`no-store`, `nosniff` and not buffered by a proxy (`X-Accel-Buffering: no`), under the policy of a
fragment.

A stream may also be the answer of a form. `ui.chat_stream` does that for `ui.chat_composer`: the
POST of the composer is answered with `event_stream_response(ui.chat_stream(reply()))`, and the
items of the reply are added to the log, then morphed in place as they change (see
[Chat](components.md#chat)). The stream of such an answer is that of one finite request. Three
things follow from it:

- A reader who leaves, or presses Stop, closes the connection: the response is cancelled, and the
    cancellation reaches the async iterable the stream reads, where it waits - on a server which
    reports a closed connection by cancelling the response (ASGI spec below 2.4, as uvicorn does
    today); elsewhere the iterable runs on until it next sends. Cleanup of that iterable must not
    await unshielded: an `await` in its `finally` is cancelled again, so what follows it does not
    run. Shield the cleanup that has to finish
- The source is closed however the stream ends, and an error of it is recorded by its class and ends
    the stream with `STREAM_END` instead of breaking it
- A stream is one open connection for as long as it lasts, and a browser on HTTP/1.1 holds six to
    one origin. A page with several live feeds and replies streaming at once can use them all, and
    the next request waits

### Downloads

`download_response(content, *, filename, media_type=None)` answers with a file the browser saves.
`content` is `bytes` (sent whole, with a length), a `str` (UTF-8, written as such in the type; a
`media_type` naming another charset is a `MarkupError`), an async iterable of `bytes` (streamed as
it is produced, in the scope of the request, as the stream of `event_stream_response` is, and closed
when the transfer ends for any reason, a client which went away included) or a `Path` (sent by
Starlette, which answers range requests, not conditional ones). A `Path` which is not a file is a
`404` when `download_response` is called - an error of the application, not a failure while the
response is sent.

- The response is always an attachment, never shown by the browser, and it is the one place which
    writes `Content-Disposition`: a plain ASCII name for old clients and the whole name as
    `filename*` (RFC 6266), so a name in any language arrives as it is. Quotes, semicolons and
    percent signs in a name are replaced by `_` in the plain name and encoded in `filename*`; an
    empty, blank or only-dots name, a control or invisible formatting character (the joiners of
    scripts and emoji stay), `/` and `\` are a `MarkupError`. There is no `inline` disposition and
    no `headers=`
- The type is `media_type` when given, else the one of the extension of `filename` (never read from
    the system's files, so the same on every machine), else `application/octet-stream`
- It is never cached, never sniffed, and sent under `default-src 'none'; sandbox`: an SVG or an HTML
    file opened from the response runs nothing. The policy protects the response as it is served,
    not the file once the browser has saved it to disk
- A `HEAD` request to a `bytes`, `str` or streamed download runs the handler - the export included -
    and only drops the body

Two ways lead the page to a download, and both keep it where it is, with its live
[streams](#server-sent-events): a plain link or a redirect to an attachment stops every event stream
of the page in WebKit, a link with the `download` attribute does not. Both save a file of this site,
or of another origin which the application lists, see
[Files of other origins](#files-of-other-origins).

- `ui.download_button(label, endpoint=export)` is a link with `download` which looks like a button,
    for a route which answers `GET`. A browser takes the status of a link as the whole answer, so a
    refusal behind it is not shown (some browsers save the error page as the file): write it only
    for what the page has just listed
- `update(..., navigate=Download(endpoint=Endpoint(export, query={"year": 2026})))` is the answer of
    an action which validates first. The address is resolved as any other (the route has to take
    `GET`), has to be of this site or of a listed origin (a text address is checked when the
    `Download` is made, and again when `update` is called), and travels in a header (`HX-Trigger`,
    beside the event of `changed=`) which the script of the page reads, to save the file as a link
    would. A refusal is an answer like any other - a toast - and nothing is downloaded. An `update`
    may be a `navigate` alone

```python
from starlette.requests import Request
from starlette.responses import Response

from paive import Download, Endpoint, download_response, read_form, refusal, ui, update


def year_of(text: str, /) -> int | None:
    try:
        year = int(text)

    except ValueError:
        return None

    return year if 1900 <= year <= 2100 else None


async def export(request: Request) -> Response:
    year = year_of(request.query_params.get("year", ""))
    if year is None:
        return refusal("Choose a year.", status_code=404)

    return download_response(f"year,total\n{year},0\n", filename=f"sales-{year}.csv")


async def request_export(request: Request) -> Response:
    values = await read_form(request, limit=4_096)
    year = year_of("" if values is None else values.get("year", ""))
    if year is None:
        return refusal("Choose a year.", status_code=422)

    return update(
        ui.toast("Export ready", tone="success"),
        navigate=Download(endpoint=Endpoint(export, query={"year": year})),
    )
```

#### Files of other origins

A file kept elsewhere - an object store, a file server - is saved by the same two ways, with its
absolute address as the `endpoint`, once its origin is listed in the context:

```python
from haiway.starlette import ServerContext
from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Route

from paive import DownloadSources, application, page, ui


async def reports(request: Request) -> Response:
    return page(
        "Reports",
        ui.download_button("Report", endpoint="https://files.example.com/reports/2026.csv"),
    )


app = application(
    ServerContext(DownloadSources(origins=("https://files.example.com",))),
    routes=[Route("/", reports)],
)
```

`DownloadSources(origins=...)` lists origins exactly - a scheme, a host and an optional port, no
path or query, no default port, a host name (no wildcard, no IPv6 address, which a policy cannot
name), kept in lower case; `https` only, except `http` for `localhost` and `127.0.0.1`. An origin
listed twice is kept once. By default none is listed: an absolute address is a `MarkupError`, from
`ui.download_button` and from the `Download` alike, which apply one rule - a relative address, or an
absolute `http` or `https` one whose origin, as a browser writes it (lower case, the default port
left out), is listed. An address with a user, no host or another scheme is never accepted.

A link to another origin ignores `download` and navigates, which replaces the page by an error
answer and stops the event streams of WebKit. So the script of the page saves such a file through a
hidden `iframe` with `sandbox="allow-downloads"` and `referrerpolicy="no-referrer"`, which keeps the
page and its streams; the click on the link of a `download_button` to another origin, which the
button marks (`data-download-frame`) once it checked the address, is taken over for it - a link of
any other kind is left as it is, and without the script the link remains a plain link. The page
needs the policy to allow the frame: `page_policy` writes `frame-src` with exactly the listed
origins - and no `frame-src` while none is listed, as `default-src 'none'` blocks frames. Every
redirect of the file has to lead to a listed origin.

- The frame stays in the page - hidden - until the answer ends, as removing it earlier cancels the
    transfer: a browser fires no event for a file which is saved, so the frame of a saved file stays
    until the page is left. An answer which is no attachment (a refusal, a missing file, a page)
    fires the `load` of the frame: the frame is removed, nothing is saved, the page stays, and the
    toast of `Texts.download_failed_text` is shown - written into the page by `ui.toast_region`,
    only while origins are listed. That is all a failure can tell: the reason is not readable
- The source has to answer with `Content-Disposition: attachment`: a file it would show in the
    browser is a failure. For an object store that is a setting of the signed address, such as the
    `response-content-disposition` of an S3 presigned URL
- A source which forbids framing (`X-Frame-Options: DENY`, `frame-ancestors 'none'`) fails in
    Safari, which then saves nothing and shows the toast. Proxy the file through `download_response`
    with an async iterable instead, a file of this site
- A route of this site which redirects to the other origin is not supported - in WebKit the
    navigation stops the event streams. Answer with a `Download` of the address of the file instead
- A network failure in WebKit fires nothing, so it shows nothing

### Audio and video

paive has no audio or video component: an application writes `htmx.audio`, `htmx.video` and
`htmx.source`, whose `src` is checked by the URL policy for resources (`http` or `https`). The
policy of a page allows `media-src 'self'`, so media of this site play; the media of another origin
need the origin in the `MediaSources` of the context, which `page_policy` writes after `'self'`, in
the order listed. No `blob:` or `data:` media is allowed.

```python
from haiway.starlette import ServerContext
from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Route

from paive import MediaSources, application, page
from paive.markup import htmx


async def talk(request: Request) -> Response:
    return page(
        "Talk",
        htmx.audio(src="https://media.example.com/talk.mp3", controls=True),
    )


app = application(
    ServerContext(MediaSources(origins=("https://media.example.com",))),
    routes=[Route("/", talk)],
)
```

`MediaSources(origins=...)` lists origins by the rule of `DownloadSources` (see "Files of other
origins"); a wrong origin is a `ValidationError` when the `MediaSources` is made.

### Assets

`shared_routes()` serves the two assets every page loads, and the fonts they use, below the mount
base of the router including the routes, so it is mountable anywhere:

- `assets/paive.css` is, in this order: the `@font-face` rules of the bundled fonts, the design
    tokens of the `Branding` of the context, `base.css` (box-sizing, the body font and colours from
    the tokens, headings, the layout of `body > main`, the keyframes, the htmx indicator styles:
    `.htmx-indicator` is hidden until `.htmx-request`, so indicators work without
    `includeIndicatorCSS`), the styles of every component, and the application's own `Styles` of the
    context, last. It follows the context, so a changed `Branding` or `Styles` is a new address
- `assets/paive.js` is the vendored htmx and its `hx-sse` extension followed by the minified client
    script (`client/`)
- `assets/fonts/<file>.woff2` is one route per bundled font file, served as `font/woff2` by the same
    rules as the assets: the `@font-face` rules point at `fonts/<file>.woff2?v=...`, relative to the
    stylesheet, so they hold below any mount base

Pages link them as `main_css_src(base)` and `main_js_src(base)`, with `base` being
`mount_base(request)`; they add `?v=` and a hash of the content. A request carrying the `?v=` of the
current content is cached for a year and `immutable`; any other gets the current content with
`no-cache`. In both cases the `ETag` makes asking again cost a `304` without a body.

The bundled fonts are Fira Sans (weights 400, 500 and 600) and Fira Code (400), without italics, in
the `latin` and `latin-ext` subsets, under the SIL Open Font License 1.1 - the text of each family
ships next to the files. They are the default of `--pv-font` and `--pv-mono`, and nothing is ever
fetched from another origin. A browser downloads a face only while text uses it, so an application
which overrides both tokens through `Branding` never downloads the fonts - that is how to opt out of
them. `make fonts` re-fetches the files, pinned by version and sha256.

The assets (and every `static_route`) are compressed once, when they are made, and sent as gzip to a
browser which accepts it when that makes the body smaller (the fonts, WOFF2, are sent as they are) -
`Vary: Accept-Encoding`, and each encoding has its own `ETag`. Pages and fragments are not
compressed by the library: add Starlette's `GZipMiddleware` to the application, which leaves the
already compressed assets alone. Compression is most of what a page weighs on the wire - a page with
a 1,000-row table of seven columns, a badge and a button per row, is about 250 KB as it is and about
15 KB gzipped.

A page is built and rendered synchronously, in the request's handler, so a large one holds the event
loop: a table of 10,000 rows of seven columns (a badge and a button per row) takes about 0.4 seconds
to build and render on a development machine; more on a slower one. A document longer than 8,388,608
characters is a `MarkupError`. Page long lists (`ui.pagination`, `ui.load_more`) rather than
rendering them whole.

### Telemetry

paive records into the haiway scope of the request, so its records reach whatever `Observability`
the application set up - with `haiway.starlette.application`, the `server` scope of each request,
which already holds the route, the status and the duration. paive adds only what that cannot see,
and opens no scope of its own. Every value is bounded: never a path, a query, a header or anything
of the user. Outside a context nothing is recorded.

| Where                                                                          | Recorded                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                            |
| ------------------------------------------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Asset routes (`shared_routes()`, `static_route`), every request                | The attributes `paive.asset.kind` (`stylesheet`, `script`, `font` or `static`), `paive.asset.version` (`current` for the `?v=` of the current content, `stale` for another one - a page linking an old address - `none` without `?v=`), `paive.asset.encoding` (`gzip` or `identity`) and `paive.asset.revalidated` (`true` when answered with a `304`); and the counter `paive.asset.requests`, unit `{request}`, value 1, with the same attributes                                                                                |
| Every response the library makes                                               | The attribute `paive.response.kind`, on every page, fragment and event-stream response (an asset response has none): `page` for `page`, `page_response` and `document_response`, `fragment` for `fragment_response`, `html_response` and `htmx.respond`, `event_stream` for `event_stream_response`                                                                                                                                                                                                                                 |
| `event_stream_response`, a message which fails to render or holds inline code  | The error event `paive.event_stream.render_failed` with `paive.error.type` (the class name of the exception) and `paive.response.kind`                                                                                                                                                                                                                                                                                                                                                                                              |
| `read_body`, `read_form`, `read_form_values`, `read_multipart` refusing a body | The warning event `paive.body.rejected` with `paive.body.reason` - `too_large` (the declared or the read length is above the limit), `invalid_length` (a `Content-Length` which is no non-negative number), `not_multipart` (another content type given to `read_multipart`), `not_urlencoded` (another content type, or none with a body, given to `read_form` or `read_form_values`) or `malformed` (a body which does not parse) - and `paive.body.limit`, the `limit` given in bytes, for `too_large` and `invalid_length` only |

The names are public: a change of one is recorded in the [changelog](changelog.md).

### Content Security Policy

The policy is not a constant. `page_policy(page)` derives it from the document:
`Document.inline_sources()` lists the `'sha256-...'` hash of every inline script and style, and
these become the `script-src` and `style-src` sources, each next to `'self'`, which allows the two
linked assets. The rest of the policy is `default-src 'none'`, `img-src 'self' https: data:`,
`media-src 'self'` followed by the origins of the `MediaSources` of the context, `font-src 'self'`,
`connect-src 'self'`, `form-action 'self'`, `base-uri 'none'` and `frame-ancestors 'none'`, and a
`frame-src` of the origins of the `DownloadSources` of the context when there are any (both are read
when the policy is made: build the page in the context of the request). `'unsafe-inline'` is never
used, so only code which is in the page can run, and `page_response` applies the policy through
`document_response` of the markup library, the only way to send a `Document`. Scripts of the same
origin, linked with `src`, run (`script-src 'self'`); scripts of other origins do not, and neither
do inline handlers or an inline script inside a fragment, as the policy allows only hashes: the
scripts of a page go through `page(script=...)`.

`HtmxLoading(config=...)` of `paive.pages` is the only setting of how htmx is configured, taken by
`page` and `page_head`, typed as `HtmxSettings` (a `TypedDict` of `paive.pages`);
`includeIndicatorCSS` cannot be enabled, as the library already ships the styles of indicators in
`assets/paive.css`. The default is `{"includeIndicatorCSS": False, "history": "reload"}`, see
[History and boosted navigation](#history-and-boosted-navigation). The settings are checked when
`HtmxLoading(config=...)` is built, once, never when a page is made: an unknown key, a value of the
wrong type or range, or `includeIndicatorCSS=True` raises `ValidationError` there.

## Lower level: markup and answers placed by hand

Answers above are written with `update`; streams, guarded pages and styles use `htmx` markup where
no component exists. What follows is the escape hatch, for what no component or `update` covers:
markup written through `paive.markup` (see [HTML Markup Library](markup.md)), `fragment_response`
and `htmx.respond`, `Action(target=, swap=)` and the `hx_*` attributes. It stays supported.

- `fragment_response(node, status_code=)` answers with a fragment for htmx to place where the
    request asked for it (`Action(target=, swap=)`); it is never cached. A node holding an inline
    script or style is a `MarkupError`, as the policy would block it, and so it is for
    `html_response` and `htmx.respond` of [`paive.markup`](markup.md)
- `Action(target=..., swap=...)`, `htmx.place`, `htmx.respond` and `fragment_response` put an answer
    into the place the request names, with the swap it names, for the cases `update` does not cover,
    such as an answer placed inside its target (`innerHTML`)
- `htmx.respond(..., trigger=changed(key))` announces a change from an answer placed by hand, and an
    element of your own listens with `hx_trigger=on_changed(key)`; a `ui.region` takes `refresh=`
    instead, see
    [Adding to an element and refreshing a region](#adding-to-an-element-and-refreshing-a-region)
- `address(target)` gives a handler as text for the raw attributes of an element written by hand

```python
from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Route

from paive import Endpoint, address, fragment_response
from paive.markup import htmx


async def task_detail(request: Request) -> Response:
    return fragment_response(htmx.div("Task"))


async def overview(request: Request) -> Response:
    history = Endpoint(task_detail, task_id=7, query={"tab": "history"})  # /tasks/7?tab=history
    return fragment_response(htmx.div(hx_get=address(history)))


ROUTES = (
    Route("/tasks/{task_id:int}", task_detail),
    Route("/overview", overview),
)
```

### Client Script Hooks

The client script (a few small modules bundled into `assets/paive.js`, which ships built in the
package: an application needs no Node or JavaScript tooling; the sources are `client/` in the
repository, not in the installed package) adds what the components cannot do in markup: the
components mark their elements with `data-` attributes and the script finds them by those. The names
are exported by `paive.components` for components built elsewhere which want the same behaviour;
each is the name of the attribute without `data-`:

| Constant            | Attribute           | What the client script does with it                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                         |
| ------------------- | ------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `FORM_RESET`        | `reset-on-success`  | Clears the form once its request succeeded (`form(reset=True)`)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                             |
| `TOAST`             | `toast`             | Marks every toast element; a fading status toast carries its duration in ms and is removed once its fade (CSS, paused while hovered or focused) ended; empty on alerts and persistent toasts                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                |
| `TOAST_DISMISS`     | `dismiss-toast`     | The dismiss button of a toast which stays (an alert, or a toast with `duration="persistent"`); the focus goes to the dismiss button of the first other toast, else back to the element focused before, else to `main`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       |
| `TABS`              | `tabs`              | A tab list: arrow keys, `Home`, `End`; sends `SHOW` to the panel it shows                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                   |
| `MENU`              | `menu`              | Marks the list (the popover) of a `menu`, its value the alignment (`align`); its button carries `command="toggle-popover"`: focus, arrow keys, closing; positions the list where CSS anchor positioning is missing                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                          |
| `LOAD_MORE`         | `load-more`         | The button of `load_more`: moves the focus into the loaded items after a click                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              |
| `SLIDER_OUTPUT`     | `slider-output`     | On a range input, the id of the `output` which follows its value; the script also keeps the fill of the track (`--slider-value`), without it Chromium and WebKit draw the track without a fill                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              |
| `ERROR_SUMMARY`     | `error-summary`     | A click on a link of the summary focuses the control (the summary takes the focus itself, by its `autofocus`)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                               |
| `JSON_EDITOR`       | `json-editor`       | On a text area, the id of the message which tells whether it parses                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                         |
| `JSON_FORMAT`       | `json-format`       | On the Format button, the id of the text area to format                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                     |
| `JSON_INVALID`      | `json-invalid`      | On the message, the `{reason}` template of the text of an invalid JSON                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| `CHAT_LOG`          | `chat-log`          | A log which is kept scrolled to its end while the reader is there                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                           |
| `CHAT_COMPOSER`     | `chat-composer`     | Sends on Enter, a new line on Shift+Enter; clears the area when it sends and puts the text back after a failed send; marks the area `aria-invalid` after an answer which is not `2xx`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       |
| `CHAT_PENDING`      | `chat-pending`      | A chat message or step which is still being produced (`aria-busy` says it to assistive technology); the script ends one which the stream of a `chat_composer` leaves pending, and removes the mark                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                          |
| `CHAT_PENDING_LINE` | `chat-pending-line` | The pending line (the dots and their text) of a pending chat item: the script removes it when the stream which placed the item ends with the item still pending                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                             |
| `CHAT_END`          | `chat-end`          | A hidden text of a pending chat item, by its value `CHAT_STOPPED` (`stopped`: Stop was pressed) or `CHAT_INTERRUPTED` (`interrupted`: the stream ended otherwise): the script shows the one which fits when it ends the item                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                |
| `CHAT_STOP`         | `chat-stop`         | The Stop button of a `chat_composer`: shown, in place of Send, while the answer streams; a click aborts the request                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                         |
| `CHAT_STREAM`       | `chat-stream`       | Written by the script on the element which holds Send and Stop while the answer of the composer streams: `CHAT_STREAMING` (`streaming`), or `stopped` once Stop was pressed. The style shows Stop and hides Send by it, and Enter sends nothing meanwhile                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                   |
| `EDIT_FORM`         | `edit-form`         | Escape in an `edit_form` activates its Cancel button (`EDIT_CANCEL`, `edit-cancel`)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                         |
| `COPY_CODE`         | `copy-code`         | The copy button of a `code_block`; its value is the text announced once copied                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              |
| `COPY`              | `copy`              | The `copy_button`; its value is the text announced once copied, and `COPY_TEXT` (`copy-text`, the text) or `COPY_FROM` (`copy-from`, the id of the element whose text content is copied) says what it copies                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                |
| `TOOLTIP`           | `tooltip`           | Marks the wrapper of a `tooltip`, its value the side (`placement`): the script shows the tip (a manual popover) on hover and focus, places it, and hides it on Escape                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       |
| `POPOVER`           | `popover`           | Marks the panel of a `popover`, its value the alignment (`align`): the script keeps `aria-expanded` of its buttons, moves the focus into it, and positions it where CSS anchor positioning is missing                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       |
| `COMBOBOX`          | `combobox`          | Marks the wrapper of a `combobox` or `multi_select`, its value the kind (`select`, `multiple`, `input`): the script puts the widget (input, listbox popup, chips) in place of the native control, which keeps the value; its parts are `data-combobox-part`, `<hook>-custom`, `<hook>-empty`, `<hook>-added` and `<hook>-removed` the options and texts, `<hook>-label` the label of the value of a `custom` one (whose hidden `value` part the script adds and which takes the `name` from the text input, so an `hx-include` of the text input's id sends nothing: include the wrapper or the form); `QUERY_PARAM` (`query`) is the only parameter in which the text typed is sent to the endpoint of the `Suggestions`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                   |
| `SEARCH`            | `live-search`       | Marks the form of a `search`: the script drops a request which repeats the query of one still running, or of the Enter just sent                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                            |
| `TIMELINE`          | `timeline`          | Marks the list of a `timeline`: after every swap into it the script puts the day headings right (one before the first entry of each day, at the level the list holds as `data-heading-level`), and the title of an entry which its live stream put at the top is announced politely in the hidden `status` beside the list (`data-timeline-status`)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                         |
| `DROP_ZONE`         | `drop-zone`         | Marks the wrapper of a `drop_zone`: the script takes files dropped on it, lists the chosen ones below it with a button which removes each, refuses a file of a type, a size or beyond a number the zone does not take, saying why in the error of the field and listing it with a dismiss button, and marks the wrapper `data-drop-zone-uploading` while a request of its form is in flight (`sending` while a part of it was sent, `processing` once all of it was, else empty), its files showing the upload and a button which aborts that request; the limits and texts it reads are `data-drop-zone-accept`, `-max-size`, `-max-files`, `-wrong-type`, `-too-large` and `-too-many`, its parts `data-drop-zone-part`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                   |
| `GRAPH`             | `graph`             | Marks the root of a `graph`, its value the direction (`down` or `right`, `GRAPH_DOWN` and `GRAPH_RIGHT` internally): the script draws the arrows, arrowheads and labels of the links as SVG over the measured nodes, after every swap, whenever the graph or a node changes size, and once the fonts have loaded, from the hidden list of links in each node, and while a node is hovered or has the focus it marks the root `data-graph-focus` and the node, its neighbours and the links which touch the node `data-graph-near`; the other nodes and drawn parts of that graph are marked `data-graph-far`, the hovered node wins over the focused one; the root holds `data-graph-view` (the scrolling area, the named `region` which takes the focus, and holds the layer and `data-graph-canvas`), and with a viewport `data-graph-tools` (the buttons `-zoom-in`, `-zoom-out` and `-fit` and the text `-level`) and `data-graph-steps` (the zoom steps, in percent): the script writes the zoom as `data-graph-zoom` on the root, applies it from the keys `+`, `=`, `-` and `0` on the view and from Ctrl or Cmd with the wheel and the pinch, and keeps it by the id of the root across redraws and replacements; the nodes carry `data-graph-node` (their key), the links `data-graph-link` (the end), `-via`, `-tone` and `-line` (the layer, waypoints, link labels, paths, heads, texts and `-from`/`-to` the script writes are internal parts) |

Two more hooks of the toast region are internal (no constant): `data-toast-region` marks the
container `toast_region` writes, which the script searches from a toast for the dismiss buttons to
hand the focus to, and `data-toast-statuses` marks its polite live region, where status toasts are
put (a `toast` of a status tone is sent to `<target>>[data-toast-statuses]`, an alert to the
target).

`SHOW` is the event `pv:show` (it bubbles) sent to a tab panel when `tabs` shows it, which the lazy
panels and the Markdown preview load on. Besides the hooks, the script marks the target of a request
in flight `aria-busy="true"` until the request ends, however it ends, and keeps the focus. htmx
gives it back to the element with the same id as the one which had it. When the swap removed the
control that sent the request and had the focus, and the focus fell to the body, the script moves it
to an `[autofocus]` element of what was swapped in (see below), else to an invalid control, else to
the first focusable element of it; when that holds no control, to the source of the request while it
is in the page and not disabled, else to the swap target (or what replaced it). When nothing was
swapped in, it goes to the source or the target, and to `main` when neither can take it. The
`autofocus` of content which is swapped in is not left to the browser and htmx, which would focus it
twice - on insertion and after the swap settled - and take the focus from whatever was focused in
between: the script takes the attribute off the content before it goes in and focuses the first such
element once, when the swap has settled, whether or not the focus was in the source of the request
(a page answered whole keeps the native `autofocus`). A focus which the user moved elsewhere
meanwhile is never taken back, and a request without an element of its own, one which swaps the
body, a poll and a background load never move it. It fires `pv:ready` and waits for `pv:release` on
a guarded page, see [Events](#events).
