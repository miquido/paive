# Localization

An application in several languages gives `paive.application` a `Localization`. Each request is
served in one of its languages: the words of the library, the number and date conventions and the
application's own strings are those of that language.

## Languages

A `Language` is what one language needs:

- `texts`: the `Texts` of the language. Its `lang` is the tag of the language (`"en"`, `"pl"`);
    there is no other tag, so the two cannot disagree
- `formats`: the `Formats` of the language, how numbers and moments are written. A language without
    `formats=` uses the defaults of `Formats()` (see [Formatting](frontend.md#formatting)), not
    conventions taken from its `Texts`
- `content`: the application's own `State` for the language - its page strings, its labels - which a
    handler reads with `ctx.state(Type)`, or `language.content_of(Type)` from a `Language` (a
    `ValueError` when it has none of that type). At most one of a type, and neither `Texts` nor
    `Formats`: they have their own fields

paive ships only English `Texts`. A `Texts(lang="pl", ...)` which sets some fields is complete: the
fields you leave out stay English, see [Texts and translation](frontend.md#texts-and-translation).

A `Localization` holds the `languages`, the tag of the `default` one (compared without regard to
case, and kept as its language spells it), and the `parameter` which chooses a language (`"lang"` by
default; letters, digits and `_ . ~ -`).

```python
from haiway import State, ctx
from haiway.starlette import ServerContext
from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Route

from paive import (
    Formats,
    Language,
    Localization,
    Texts,
    application,
    language_address,
    page,
    ui,
)


class AppTexts(State):
    tasks: str
    language: str


ENGLISH = Language(texts=Texts(), content=[AppTexts(tasks="Tasks", language="Language")])
POLISH = Language(
    texts=Texts(lang="pl", table_empty="Brak danych."),
    formats=Formats(decimal_mark=",", group_mark=" "),
    content=[AppTexts(tasks="Zadania", language="Język")],
)
LOCALIZATION = Localization(languages=[ENGLISH, POLISH], default="en")
NAMES = {"en": "English", "pl": "Polski"}


async def tasks(request: Request) -> Response:
    words = ctx.state(AppTexts)
    return page(
        words.tasks,
        ui.table([words.tasks], [], label=words.tasks),
        ui.flow(
            *(
                ui.link(NAMES[tag], href=language_address(request, tag))
                for tag in ctx.state(Localization).tags
            ),
            label=words.language,
        ),
    )


app = application(
    ServerContext(),
    routes=[Route("/", tasks)],
    localization=LOCALIZATION,
)
```

`/` is in English, `/?lang=pl` in Polish. The `Texts`, the `Formats` and the `content` of the chosen
language are in the context of the request, and the `Texts` and `Formats` override the ones of the
`ServerContext`. `ctx.state(Texts).lang` is the tag of the language of the request,
`ctx.state(Localization).tags` the tags of all of them.

## Choosing the language

The language of a request is the first that applies:

1. The query parameter of the request, when its value is the tag of a language. The tag is compared
    without regard to case, and the spelling you configured is used (`?lang=PL` is `pl`)
1. For a request of htmx which is not a navigation, the same parameter in the `HX-Current-URL` of
    the page it comes from, so that a fragment or an action is in the language of the page. This
    holds also for a request with `hx-select` or one aimed at the body. A navigation is a boosted
    link or form, or a restore of history: its own URL is the page, and an address without the
    parameter is the default language
1. The `default`

A value which is no tag is passed over, never an error: `?lang=xx` is the default language. This is
the whole mechanism. There is no cookie, no `Accept-Language` and no prefix of the path.

## What is in the language

Everything the request writes: the page and its components, and also the answers which come before
the handler runs or after it fails. The `403` of a refused cross-origin request and the `500` page
are in the language of the request, and so is the `exception_handler` of the application when it
runs.

## Labels of a form from a State

`ui.model_form` and `ui.fields_of` write the controls of a `State`, but never its words: the label,
hint and placeholder of each field are the application's (only a field with a limit and no hint,
other than a select, gets a default hint, worded by `BindingText` as below), taken from a mapping by
field name (or form key) as `FieldText`, so they are in the language of the request like any other
`content`. The text of the submit button is `submit_label`, or `model_form_submit_label` of `Texts`.
The messages of a limit declared with `Length` or `Bounds` are `too_short`, `too_long`, `too_small`,
`too_large`, `too_early` and `too_late` of `BindingText`, each with its placeholder (`{count}`,
`{min}`, `{max}`): `too_small` and `too_large` are for an `int` or a `float`, `too_early` and
`too_late` for a date, a time or a datetime. The same limits give a field without a `hint` of its
own a default hint, in the words of `hint_length_min`, `hint_length_max`, `hint_length_range` and
`hint_length_exact` (a `Length`), `hint_number_min`, `hint_number_max` and `hint_number_range` (an
`int` or a `float`) and `hint_earliest`, `hint_latest` and `hint_period` (a date, a time or a
datetime) of `BindingText`, each with its placeholder (`{count}`, `{min}`, `{max}`); a `hint` of the
application replaces the default whole. A `datetime` of which only the date or only the time was
filled in is refused with `missing_time` or `missing_date`, and its two inputs are named after the
label of the field by `datetime_field_date_label` and `datetime_field_time_label` of `Texts`, each
with the required `{label}`.

```python
from haiway import State, ctx

from paive import Node, ui
from paive.components import FieldText


class Profile(State):
    name: str
    newsletter: bool = False


class ProfileWords(State):
    name: str
    name_hint: str
    newsletter: str
    save: str


def profile_form() -> Node:
    words = ctx.state(ProfileWords)
    return ui.model_form(
        Profile,
        endpoint="profile",
        labels={
            "name": FieldText(label=words.name, hint=words.name_hint),
            "newsletter": words.newsletter,
        },
        submit_label=words.save,
    )
```

Every field needs words: a key missing from `labels` is a `TypeError` when the form is written, not
a bare attribute name on the page.

## Addresses

A handler used as an address (`address(handler)`, `Action(endpoint=handler)`, `Endpoint(...)`, a
component which takes an `Address`) keeps the language of the page: in a language other than the
default it carries the parameter (`/tasks?lang=pl`). The default language is never written, so its
addresses stay clean. A parameter the `Endpoint` sets itself in `query` is kept as given, and one
which a declared handler has itself (`lang: str`) is never added.

An address written as text (`"/tasks"`) is not changed: where that matters, use a handler as the
address. An `hx-push-url` or a `Location` to a text address renders in the language of the page but
pushes a URL without the parameter, which opens in the default language when it is reloaded. The
home link of an error page keeps the language. A plain `GET` form which the browser submits without
htmx replaces the query of its action with its fields (the HTML rule for a `GET` form), so a handler
address does not help there. Add a `ui.hidden` field with the name of the parameter and the tag of
the language to the form. `ui.form` and `ui.filters`, which submit through htmx, keep the language.

`language_address(request, tag)` is the address of the page being served in another language: the
path and the query of the page with the parameter set to `tag`. It always names the language, the
default one too (`/tasks?lang=en`): an address without the parameter, followed over htmx without a
navigation (`HX-Location`, a request aimed at the body), would stay in the language of the page it
comes from. Other parameters stay. The page is the URL of the request itself, except for a request
of htmx which is not a navigation: there it is the `HX-Current-URL`, so a language switch in a
fragment links to the page, not to the fragment. A page answered to a `POST` has the address of the
`POST`. A `tag` which is none of the languages raises `ValueError`, and outside an application with
a `Localization` it raises `MarkupError`. The example above uses it for a language switch.

## Checked at start

A `Localization` refuses what cannot work when it is made, so it fails at start, not in a request:

- no language, or a tag given twice (compared without regard to case)
- a `default` which is not the tag of a language
- a language whose `content` has other types than the content of the default language. A language is
    never filled in from the default, so a half-translated set does not start

A `Language` refuses a `content` which holds two values of a type, a `Texts` or a `Formats`.

## Without `paive.application`

`paive.application` adds the middleware itself and refuses a `localization_middleware()` in
`middleware`. An application made with the constructor of Haiway or of Starlette adds it by hand,
first of the `middleware`, within the context of each request:

```python
from haiway.starlette import ServerContext, application
from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Route

from paive import Language, Localization, Texts, localization_middleware, page, routing

LOCALIZATION = Localization(
    languages=[Language(texts=Texts()), Language(texts=Texts(lang="pl"))], default="en"
)


async def tasks(request: Request) -> Response:
    return page("Tasks")


app = application(
    ServerContext(),
    routes=[Route("/", tasks)],
    middleware=[localization_middleware(LOCALIZATION), routing()],
)
```

The `exception_handler` of such an application answers outside the middleware, in the `Texts` of the
context, not of the language of the request. Localize it yourself.

## Caching

The answer to a request of htmx depends on its `HX-Current-URL` as well as on its address. The
responses of paive are `no-store`; an application which caches fragments itself must vary on that
header (and on the query parameter).
