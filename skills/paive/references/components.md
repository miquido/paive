# Components - the `ui` namespace

Ready-made pieces written with the markup library, styled by styles in code. They are written
through one namespace, as the elements are through `htmx`: `ui.button(...)`, `ui.card(...)`. Their
styles (`paive.components.STYLES`) are always in the stylesheet of the pages, nothing is declared
for them - see `styles.md`.

```python
from paive import ui  # the namespace (also `from paive.components import ui`)
from paive.components import Action, Target, Tab, Series  # the types and constants
from paive.formatting import decimal, duration, number, percent, moment, time_of
```

The package `paive.components` is made of private modules by area; never import
`paive.components._x`. The top-level `paive` exports `ui`, `Action`, `Target`, `Paging`, `TOASTS`, `update`, `Remove`,
`Append`, `Prepend`, `Open`, `Close`, `view`, `View` and `KeyedView`.

Every component is a function returning a `Node`. Texts a reader sees (labels, hints, errors, the
words of buttons, `empty` and `loading` texts) are parameters, to be given in the language of the
page. Options with a fixed set of values are `Literal`s: a value outside of it is a type error and a
`MarkupError`. There is no `style=`: a look of your own is a `Style` constant (`styles.md`).

## `Target` and `Action`

`Target(id="notes")` is an element that receives a response: `.id` for the element, `.selector`
(`#notes`) for the request. Define it once and give it to both sides, so renaming it cannot leave
one behind.

**Ids.** One rule covers every id a component writes: a letter or `_` first, then letters, digits,
`-` and `_`; anything else is refused. A component's own id is its `id` argument, a `str` or a
`Target` (the same text either way), and it derives the ids of its parts from
it. A `target` given as text is always a CSS selector (`"#list"`, `"closest li"`), a `Target` always
the id of an element.

`Action(*, endpoint, method=None, target=None, swap=None, confirm=None, include=None, disable=None,
push_url=None, trigger=None, busy=None)`
is what an element asks the server for, keyword arguments only:

- `endpoint` is an `Address`: a route handler, an `Endpoint(handler, task_id=7, query=...)` (with
    `routing()` on the application) or a text relative to the page (validated like any URL
    attribute). `method` is `get`, `post`, `put`, `patch` or `delete`: inferred from the route of a
    handler when it takes exactly one (`HEAD` ignored), required for a text `endpoint`.
- `target` is a `Target` or a selector (`"#list"`, `"this"`, `"closest li"`); left out, the element
    itself receives the answer. `swap` is a swap style or `htmx.swap(...)`, `innerHTML` by default.
- `confirm` asks first; `include` is a selector of more elements whose values are sent; `push_url`
    puts an address in the history (`True` or a string, a relative or root-relative address; an absolute URL is refused); `trigger` is what sends it, the natural
    event of the element by default.
- `disable` is what is disabled while the request runs: a selector, `"this"`, `None` for nothing.
    Left out, nothing is disabled: a disabled control loses the focus. `ui.button`, `ui.form`,
    `ui.menu` and the action of `ui.open_dialog` drop a repeat while a request runs
    (`hx_sync="this:drop"`) by themselves.
- `busy` is the `Target` of the element marked `aria-busy` while the request runs, in place of the
    target of the request (the sender when there is none): for an answer made with `update`, which
    has no target - name the region which it replaces.
- `Action.attributes()` returns the `hx_*` attributes, to put a request on an element of your own:
    `htmx.div(**action.attributes())`. It sets no `hx_sync`: an element of your own adds it itself.
    It is an `ActionAttributes` (`paive.components`), which also holds `data` (`data-busy`) when
    `busy` is set: merge it with a `data` of your own.
- Answered with `update`, an `Action` needs no `target` and no `swap`: the handler places the
    answer (see `serving.md`); `target` and `swap` are the lower-level way.

A component takes an `Action` as `action` (`button(label, action)`, `segmented(action=)`, `switch(action=)`,
`MenuAction.action`, `confirm_dialog(action=)`), and a sortable `Column` as `sort.action`.

The types `State` values of the library are made of are keyword-only:
`Tab(key="a", label="A", content=...)`, `Series(name="Sales", values=[1, 2])`, `Option(value="x")`,
`Column(name="User")`, `MenuAction(label="Edit", action=...)`.

## Buttons

| Component                                          | Parameters (after the positional ones, keyword-only)                                                                                                                                                                                                                                      |
| -------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `ui.button(label, action=None, ...)`               | `variant="primary"`, `size="medium"`, `block=False`, `id=None`, `data=None`, `disabled=False`, `icon=None` (a decorative icon before the label). `action` is an `Action` (sends it; repeats are dropped while it runs, the button is not disabled), `"submit"`, `"reset"` (a native reset button of its form; `button` only) or left out |
| `ui.link_button(label, *, href, ...)`              | `variant="secondary"`, `size="medium"`, `block=False`, `id=None`, `data=None`, `icon=None`. A link that looks like a button, for leaving the page                                                                                                                                                  |
| `ui.copy_button(*, value, label=None, copied_label=None, variant="secondary", size="medium", id=None)` | `value` is the text to copy, or a `Target`: the element (by id, no selector) whose text content is copied. Announces `copied_label` politely; without the script it does nothing |
| `ui.copy_value(value, *, label=None, copied_label=None, id=None)` | A value in monospace with an icon button beside it which copies it; `label` is `Texts.copy_value_label` (`Copy {value}`) when not given |
| `ui.download_button(label, *, endpoint, ...)`      | `variant="secondary"`, `size="medium"`, `block=False`, `id=None`, `data=None`, `icon="download"`, `disabled=False` (a disabled button without the address). A link with `download` that looks like a button and saves what a `GET` route sends with `download_response`, without leaving the page; a refusal behind it is not shown, so link only to what the page listed (a validated export is `update(navigate=Download(...))`). `endpoint` may be an absolute address of an origin listed in `DownloadSources` (saved through a hidden frame) |
| `ui.icon_button(icon, label, action=None, *, ...)` | `variant="ghost"`, `size="medium"`, `id=None`, `data=None`, `disabled=False`. A square button with an icon alone; `label` (not empty) is its accessible name and `title`                                                                                                                  |
| `ui.button_group(*buttons, label)`                 | Buttons that belong together in a row, a named group for assistive technology                                                                                                                                                                                                             |
| `ui.menu(label, *items, id, ...)`                | `variant="secondary"`, `size="medium"`, `align="start"` or `"end"`. A menu button over a popover. `items` are `MenuAction(label=, action=, variant="default", disabled=False, shortcut=None, icon=None)`, `MenuLink(label=, href=, variant="default", disabled=False, shortcut=None, icon=None)` (`shortcut` is a text shown at the end of the entry and written as `aria-keyshortcuts`: it binds no key; `icon` an `IconName` before the label, decoration) and `"separator"`                                                |

Variants: `primary`, `secondary`, `ghost`, `danger`, `subtle-danger` (a soft red fill for a destructive action which should not shout). Sizes: `small`, `medium`.

- `ui.menu`: `id` is required and the prefix of the ids of its button (`<id>-button`) and list, so
    every menu of a page - each row of a table too - needs its own. At least one entry; no separator
    first, last or doubled. The keyboard is handled by the client script (arrows, `Home`, `End`,
    `Escape`, focus back to the button). A dangerous entry should say so in words: the colour is a
    hint. A disabled entry stays focusable and sends nothing.
- A button with an icon or a symbol only needs words for assistive technology: use `ui.icon_button`,
    whose `label` is required, or give a symbol a `label` that says what it does.

## Forms and fields

| Component                                                   | Parameters                                                                                                                                                                                                                                                                                                                                                                                                        |
| ----------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `ui.form(*children, endpoint, ...)`                         | `method="post"` (`post`, `put`, `patch`, `delete`), `target=None`, `swap=None`, `disable=None`, `label=None`, `id=None`, `reset=False`, `multipart=False`, `native_validation=True`, `data=None`                                                                                                                                                                                                   |
| `ui.filters(*children, endpoint, target, label)`            | `trigger=` (a text, a `Trigger` or a `Poll`; replaces the default), `clear_label=None` (`filters_clear_label`: "Clear all", the button which clears every `ui.filter_button` in it with one request, shown while one is applied; without one a `MarkupError`). A `GET` form, `role="search"`: a choice (select, checkbox, radio, range) sends as soon as it changes, a text or number field on `submit` (Enter) only, a date, a time or a `datetime_field` once it was changed and left or on Enter (half of a `datetime_field` is sent blank), a text area nothing by itself (its text goes along with the next request of another control); the newest request replaces a running one                                                                                                                                                         |
| `ui.filter_button(label, *, name, options, ...)` | `value=None`, `id=None`, `disabled=False`, `any_text=None` (`filter_button_any_text`: "Any", the choice of nothing), `clear_label=None` (`filter_button_clear_label`: "Clear {label} filter"). A filter in `ui.filters` drawn as a button over a native `select`: `label` and a chevron, or `label: value` and a button which clears it. A cleared one is sent blank (`status=`), as an empty option is: make the field optional or give it a default. The button follows the choice in the browser, so the answer need not hold the filters |
| `ui.fieldset(legend, *children, ...)`                       | `id=None`, `hint=None`, `error=None`; a `hint` or `error` needs an `id` (else `MarkupError`)                                                                                                                                                                                                                                                                                                                      |
| `ui.form_actions(*buttons, align="start", sticky=False)` | The row of the buttons of a form; `align` is `start`, `end` or `between`; `sticky=True` pins it to the bottom of what scrolls (a `scroll_area`, a `sheet`, the page) on the surface with a divider above - the last child of the form; flush with the edges of a `card`, `scroll_area`, `dialog`, `sheet` or the page `main` whose last child is the form |
| `ui.unsaved_status(text=None, *, form=None, changed_text=None)` | A `role="status"` line of the changes of a form which are not saved, always in the page but empty (showing nothing) while there are none and without script: `text` with `{count}` (`Texts.unsaved_status_text`), `form` the `Target` of a form it is not in. Counts the named, enabled, not hidden controls which differ from what the page wrote (a radio group once, a file input never); a changed checkbox or radio gets a dot after its label, its name saying `changed_text` (`Texts.unsaved_status_changed_text`). A reset empties it; a 2xx answer to the form's own request makes what was sent the new start (not for a `reset=True` form which is reset; one edited while sent is not) |
| `ui.error_summary(errors, ...)`                             | `*errors`: a `FieldMessage(field=, message=)` each (`*form_errors.messages`); `title=None`, `heading_level=2`, `ids=None` (field name to the id or `Target` of the control), `id=None` (`pv-error-summary`; its title is `<id>-title`; not a view root). Renders nothing for no errors; one per page, or one with an `id` for each                                                                                                                                                                                                                                          |
| `ui.field(label, *, name, ...)`                             | `id`, `type="text"` (`text`, `password`, `email`, `search`, `url`, `tel`), `required`, `autocomplete`, `autofocus`, `placeholder`, `value`, `hint`, `error`, `min_length`, `max_length`, `pattern`, `input_mode`, `readonly`, `disabled`, `suggestions` (not for a password), `validate_endpoint`, `counter: int \| None` (the most characters the server takes, shown with those typed, `62 / 280`; it counts as a `Length` and cuts nothing). Text only: numbers, dates and times have fields of their own |
| `ui.password_field(label, *, name, ...)`                    | A password input with a button which reveals what was typed: `id`, `autocomplete`, `autofocus`, `placeholder`, `min_length`, `required`, `disabled`, `hint`, `error`, `reveal_label`, `hide_label`; no `value` |
| `ui.number_field(label, *, name, ...)`                      | `value`, `min`, `max` (`int \| float`, written plain: `0.5`, no exponent), `step` (above zero or `"any"`; without one the browser takes whole numbers), `id`, `required`, `autocomplete`, `autofocus`, `placeholder`, `hint`, `error`, `readonly`, `disabled`, `validate_endpoint`; a `min` above the `max` or a value which is not a finite number is a `MarkupError` |
| `ui.select(label, *, name, options, ...)`                   | `options` are strings, `Option(value=, label=None, disabled=False)` or `OptionGroup(label=, options=)`; `id`, `value`, `required`, `autocomplete`, `autofocus`, `placeholder=None` (the text of the empty first option, empty when `None`), `disabled`, `hint`, `error`, `validate_endpoint`                                                                                                                                                                               |
| `ui.text_area(label, *, name, ...)`                         | `id`, `value`, `rows=4`, `required`, `autocomplete`, `autofocus`, `mono=False`, `hint`, `error`, `max_length`, `min_length`, `placeholder`, `readonly`, `disabled`, `autogrow=False`, `validate_endpoint`, `counter` (as of `ui.field`)                                                                                                                                                                                                                                          |
| `ui.checkbox(label, *, name, ...)`                          | `id`, `checked=False`, `value="true"`, `required=False`, `disabled=False`, `hint`, `error`. Sends `value` only while checked: an absent name means unchecked                                                                                                                                                                                                                                                                                          |
| `ui.switch(label, *, name, ...)`                            | As `checkbox` plus `role="switch"` and `action=None` (an `Action` sent as it changes; `GET`/`DELETE` send the switch alone, `POST`/`PUT`/`PATCH` the form around it; the newest request replaces a running one): a setting which applies at once                                                                                                                                                                                                                                                                                                                                   |
| `ui.checkbox_group(legend, *, name, options, ...)`          | `values=()` (the checked ones), `id`, `required` (the mark, and `required_text` said to assistive technology - the server checks "at least one"), `hint`, `error`, `layout="stack"` or `"inline"`. Options `str`, `Option` or `DescribedOption`. Sends one `name` per checked option, and `name` under `pv-lists` (a hidden input), so `bind_form` reads none checked as an empty list, not as absent. A `DescribedOption(value=, description=, label=None, disabled=False)` shows its required `description` under its label and describes the box with it - taken only by `checkbox_group`, `radio_group` and `checkbox_set`, the other controls refuse it by type |
| `ui.radio_group(legend, *, name, options, ...)`             | `value=None`, `id`, `required` (native), `hint`, `error`, `layout`                                                                                                                                                                                                                                                                                                                                                |
| `ui.checkbox_set(legend, *, name, options, ...)`            | As `checkbox_group` (no `required`, `layout`), drawn as a tile with a head box in the legend which checks or clears every enabled option and shows all, some (mixed) or none checked, and a count: `values=()`, `id`, `all_label=None` (the head box), `count_text=None` (`{checked}`, required, and `{total}`, the enabled options), `mono=False` (option labels in the monospace font), `disabled=False` (the whole set; it then sends nothing), `hint`, `error`. The head box sends nothing and is hidden without script |
| `ui.slider(label, *, name, min, max, ...)`                  | `step`, `value`, `id`, `disabled`, `hint`, `error`, `min_label`, `max_label` (texts at the ends of the track); the value is shown beside the label and follows the thumb                                                                                                                                                                                                                                                                                                     |
| `ui.date_field(label, *, name, ...)`                        | `value: date \| None`, `min`, `max` (`date`s), `step` (whole days), `id`, `required`, `autocomplete`, `autofocus`, `hint`, `error`, `readonly`, `disabled`, `validate_endpoint`. An input of type `date` with the values written as `2026-01-31`; a `datetime` value is read on the `Formats.time_zone` wall clock (no time zone is UTC); a `min` after the `max` or a `step` which is not above zero is a `MarkupError`. `picker="calendar"` puts paive's calendar in place of the browser's picker, with a mouse and the client script (on touch, in Firefox and without the script the browser's stays); the words are `Texts.calendar`, the first weekday `Formats.week_start`, today the server's day in the `Formats.time_zone` |
| `ui.time_field(label, *, name, ...)`                        | As `date_field` with `time`s and `step` in seconds. Written `HH:MM`, `HH:MM:SS` when the `step` is below a minute or a value has seconds; a time zone and fractions are dropped; a `min` after the `max` is a range over midnight (22:00 to 06:00), allowed |
| `ui.datetime_field(label, *, name, ...)`                    | A date and a time under one label, for a `datetime`: sent as `<name>-date` and `<name>-time`, which `bind_form` joins (one alone is a field error saying what is missing). Written as the wall clock of the `time_zone` of the `Formats` of the context (no time zone is UTC), which `bind_form` reads it back in. `value` is a `datetime` or the submitted mapping (`submitted.values`), which shows a refused half as typed. `min` and `max` are compared as moments and limit the date, the time only when both are on one day; `step` in seconds, whole days step the date; `picker` as for `date_field`. `id` is the group's, the inputs are `<id>-date` and `<id>-time`; `validate_endpoint` is asked once both are left |
| `ui.month_field(label, *, name, ...)`                       | As `date_field` with the month of each `date` (`2026-03`) and `step` in whole months; a `min` after the `max` (as months) is a `MarkupError` |
| `ui.week_field(label, *, name, ...)`                        | As `date_field` with the ISO week of each `date` (`2026-W10`, the ISO year: 2026-12-31 and 2027-01-01 are both `2026-W53`) and `step` in whole weeks; a `min` after the `max` (as weeks) is a `MarkupError` |
| `ui.file_field(label, *, name, ...)`                        | `accept` (extensions and types: a hint to the dialog, never a check), `multiple`, `required`, `disabled`, `id`, `hint`, `error`. The form needs `multipart=True`                                                                                                                                                                                                                                                  |
| `ui.drop_zone(label, *, name, ...)`                         | `accept` (as `file_field`), `max_size` (bytes of one file, above 0), `max_files: int \| None = 1` (`1` a single file, replaced when chosen again unless the choice is refused; `n > 1` up to `n`; `None` any number; `0`, a negative number and a `bool` are refused), `required`, `disabled`, `id`, `hint`, `error`, `prompt`, `remove_label`, `cancel_label`, `drop_text` (shown while files are held over the zone, `drop_zone_drop_text`; beside a prompt of your own only once worded); `{browse}` in the prompt is `drop_zone_browse_text`, drawn as a link (in the labels `{name}` is the file; `None` is `drop_zone_prompt`, `drop_zone_remove_label` and `drop_zone_cancel_label` of `Texts`). A real file input in a box files are dragged to, the files chosen listed below it with a button which removes each, and while a request of the form which sends the files is in flight `drop_zone_uploading`, a bar of how much of the request was sent (the same for each file, named by `drop_zone_progress_label`; `drop_zone_processing` and a stripe once all of it was) and a button which cancels that request, which is sent by an `XMLHttpRequest` - a replaced `window.fetch` does not see it, and a proxy which buffers it makes the measure run ahead of the server; meanwhile no other file is taken (the input is `aria-disabled`, still sent; an attempt is told in the error, `drop_zone_busy`), a request which gets no answer (network, timeout; not a cancel) is told there (`drop_zone_not_sent`), as is one whose answer broke off (`drop_zone_not_received`), and the htmx `timeout` starts again whenever more was sent, so it ends a stalled upload, not a long one; the script refuses a file which is not of `accept`, above `max_size` or beyond `max_files`, says why in the error (`drop_zone_wrong_type`, `drop_zone_too_large`, `drop_zone_too_many`) and lists each refused file with its reason and a dismiss button - a help, never a check. A size is written as a `ChatAttachment`'s: `file_size_*_text` of `Texts`, the marks of the `Formats`. The form needs `multipart=True`; without the script it is the input as it is |
| `ui.combobox(label, *, name, options=(), suggestions=None, ...)` | `value: str \| Option \| None`, `custom=False` (any text is the value: the native control is an input with a `datalist`), `id`, `required` (the mark and `aria-required` only - the server checks it), `placeholder`, `disabled`, `hint`, `error`, `validate_endpoint`, `empty` (`combobox_empty`: "No results"). One of many `options` (`str`, `Option`, `OptionGroup`), searched by typing: the native `select` owns the value and works without script; with it a text input and a listbox popup (ARIA combobox) stand in for it. A value which is none of the options needs `custom=True` or `suggestions`; `Option` carries its label. The input shows the label of the chosen option; a `custom` one sends the option's value, or the text typed (a hidden input the script adds; without script the value is shown and sent). `suggestions=Suggestions(endpoint=, delay=0.3)` asks the endpoint with `GET`, the text in `QUERY_PARAM` (`query`), and the endpoint answers `ui.suggested(*options, empty=None)`. `custom` takes either `suggestions` or `validate_endpoint` |
| `ui.multi_select(label, *, name, options=(), suggestions=None, ...)` | `values: Sequence[str \| Option] = ()`, `custom=False` (Enter adds the typed text), `id`, `placeholder=None`, `required`, `disabled`, `hint`, `error`, `empty`, `remove_label` (`multi_select_remove_label`: "Remove {label}"), `added_text`, `removed_text` (`multi_select_added_text`, `multi_select_removed_text`: "{label} added", "{label} removed"). A `select multiple` which sends a repeated `name` (`read_form_values`, a `Sequence` field of `bind_form`), shown with script as chips and a listbox popup with a checkbox before each option, which stays open while options are picked and taken back (a click, Enter; Escape, Tab and a click elsewhere close it); Backspace in the empty input removes the last chip |
| `ui.value_list(label, *, name, ...)`                        | `values: Sequence[str] = ()` (one empty row without), `type: InputType = "text"` (`"number"`, `"date"`, `"time"`, `"datetime-local"`, `"month"`, `"week"` too: that of every input), `id`, `required` (the mark only - HTML cannot require one value, the server checks; `required_text`, `value_list_required_text` of `Texts`, says it), `placeholder`, `step`, `autocomplete`, `hint`, `error`, `add_label`, `remove_label`, `item_text` (`value_list_add_label`: "Add"; `value_list_remove_label`: "Remove {label} {number}"; `value_list_item_text`: "{label} {number}"; the last two are templates which need `{number}`, the place of the row from 1). A `fieldset` of one input for each value, all sharing `name`, so a form sends the key once for each row, in order (`read_form_values`, a `Sequence` field of `bind_form`); with the script a button removes a row and one adds an empty row, without it the rows shown are sent; a hidden input outside the rows sends `name` under `pv-lists`, so `bind_form` reads every row removed as an empty list, not as absent |
| `ui.suggested(*options, empty=None)`                      | The answer of the endpoint of `Suggestions`: the options (`str` or `Option`) as the content of the list; none says `empty` (`suggested_empty`) |
| `ui.search(label, *, name, endpoint, target, ...)`          | `value=""`, `placeholder=None`, `delay=0.3` (seconds, 0 to 5). A live `GET` search form (`role="search"`, a decorative search icon in the input): sends after `delay` and on Enter (the delayed request still waiting at Enter is dropped), a newer request replaces a running one; make `target` a live region (`aria-live="polite"`). The input is `pv-<name>`; `label` is visible to assistive technology only |
| `ui.segmented(label, *, name, options, ...)`                | `options` as for `select` (`str` or `Option`); `value=None` (an enabled option), `action=None`. A radio group (`fieldset`) shown as a segmented track, ids `pv-<name>`, `pv-<name>-0`...; an `action` is sent on change with the choice (a `GET` alone, else the form around it)                                                                                                                                     |
| `ui.hidden(*, name, value)`                                 | A hidden input                                                                                                                                                                                                                                                                                                                                                                                                    |
| `ui.field_target(control_id)`                               | The `Target` (`<control id>-field`) of a field with `validate_endpoint`                                                                                                                                                                                                                                                                                                                                                    |
| `ui.json_editor(label, *, name, ...)`                       | `value` (text as typed, or any JSON value written with indent 2), `id`, `rows=12`, `required`, `hint`, `error`, `invalid=None`, `format_label=None`                                                                                                                                                                                                                                     |
| `ui.markdown_editor(label, *, name, preview_endpoint, ...)` | `preview_endpoint` is the endpoint (`POST`) rendering the text; `value`, `id`, `rows=10`, `required`, `hint`, `error`, `write_label`, `preview_label`, `loading`, `bold_label`, `italic_label`, `link_label`, `list_label`, `code_label` (the buttons of its toolbar)                                                                                                                                                                                                                                                  |

- **Ids and labels.** A control has an id: `id`, or `pv-<name>` (other characters of the name become
    `-`: `user.email` is `pv-user-email`). The same `name` twice in a page, or two names that derive
    the same id, need an explicit `id`. The label is connected by `for`, `hint` and `error` by
    `aria-describedby`; groups are a `fieldset` with the legend, their options `<id>-0`, `<id>-1`...
    A `hint` is the place to say what a limit is (`max_length`, `pattern`, `min`...): the attributes
    write none (`ui.model_form` and `ui.fields_of` write a default hint from `Length` and `Bounds`).
- **Each field takes what its control has**: `ui.field` is text (`pattern`, `min_length`,
    `max_length`), `ui.number_field` a number, and `date_field`, `time_field`, `datetime_field`,
    `month_field` and `week_field` take `date`, `time` and `datetime` values with `min`, `max` and
    `step`. `suggestions` is a `datalist` (not for a password). `Option(value="")` and an empty
    `OptionGroup` are refused; a `select` without a chosen value always shows the empty option, so a
    `required` one fails until chosen; a `value` which is not an enabled option is an error.
- **Errors are plain text** described by the control, not alerts (the error summary announces the
    list), except the error of a field with `validate_endpoint`, which is a `role="alert"`.
- **`ui.form`** sends its fields; a second submit is dropped while it runs, nothing is disabled
    unless `disable` names it. A form that is itself the target of its answer takes that `Target` as
    `id`. `reset=True` clears the form once its own submit succeeded (2xx); a refused answer keeps
    what was typed, and a request of a control inside it (live `validate_endpoint`, an editor preview, a
    button with a request) never resets it, nor does a value edited while the request ran. htmx 4
    checks the native constraints first and sends nothing while a field is invalid;
    `native_validation=False` (`novalidate`) leaves the server the only check, answering with the
    `error` of each field. `multipart=True` for a `file_field` or a `drop_zone`: a form holding a file
    input without it raises `MarkupError`.
- **Live validation `validate_endpoint="endpoint"`** (`field`, `select`, `text_area`): on `change`, never
    while typing, the control is sent to the endpoint with the form around it (always as
    `application/x-www-form-urlencoded`, also inside `form(multipart=True)`, so `read_form` reads
    it), and the answer
    replaces the whole field (`<control id>-field`, `outerHTML`; a newer request replaces a running
    one). The endpoint answers the same field, built with the same `validate_endpoint=` and `id`, **echoing
    the submitted `value=`** and with an `error` when it is wrong - `ui.field_target(control_id)`
    names the wrapper. Without the echo the field comes back empty.
- **`ui.error_summary`** goes above the form, inside the element the form's answer replaces, so a
    refused submit (answer `422`) re-renders the summary and the form together. It is rendered with
    `autofocus`, so the client script focuses it once swapped in; the client script handles the click on a link,
    which focuses the control (`ids` for the names whose control id is not `pv-<name>`; for a group
    it is the `id` of the fieldset).
- **`bind_form(State, values)`** (`paive`) reads the submitted values into a `State` or answers
    `FormErrors`; a `datetime` field sent without an offset (by `ui.datetime_field`, or in one text)
    is the wall clock of the `Formats.time_zone` of the context and is bound aware, in that zone (a
    time which the clocks of the zone show twice or never is a field error: `BindingText`
    `ambiguous_datetime`, `nonexistent_datetime`); pass `*errors.messages` to `ui.error_summary` and
    `errors.form` to `ui.message`; the answer is the refused form with `422` (recipe in
    `recipes.md`). To show a form from an object use `ui.model_form` / `ui.fields_of` (below), or the
    `value=` of each field.
- **`ui.model_form(kind, *children, endpoint, labels, submit_label=None, value=None, errors=None, autofocus=None, method="post",
  label=None, actions=None, id=None)`** writes the form `bind_form(kind, ...)` reads: `errors.form` as
  a `ui.message`, `ui.error_summary(*errors.messages)`, a control for each field, the `children` (before the buttons) and the
  submit button (`Texts.model_form_submit_label`, "Save", unless `submit_label`); native validation off. No
  `target`/`swap`: the handler places the answer by id with `update` (recipe in `recipes.md`). With an `id`
  the controls are `<id>-<key>` and the summary `<id>-error-summary`. **`ui.fields_of(kind, *, labels,
  value=None, errors=None, autofocus=None, prefix=None)`** is the `{field name: control}` mapping, ids `pv-<key>` (`<prefix>-<key>`
  with a `prefix`: give each such form of a page its own, and its `ui.error_summary` the matching `ids=` and an `id=`).
  `labels` is `{field
  name or form key: str | FieldText(label=, hint=None, placeholder=None, options=None)}` (words only), covering every
  field, never taken from attribute names. Controls: `str`/`UUID` text (required without a default),
  `Sensitive` `str` a password input which never holds a value, `int`/`float` number, `bool` checkbox,
  `date`/`time` their inputs, `datetime` a `ui.datetime_field`, `Literal` and enumerations `select` (checkbox group for a
  `Sequence`/`Set`), `str`/`int`/`UUID` with `options` a `select`, `Sequence[str]` with `options` a
  checkbox group, a `Sequence`/`Set` of `str`/`UUID`/`int`/`float`/`date`/`time`/`datetime` without `options` a `ui.value_list` (the inputs of a single such field; no `autofocus`). `value` is `None` (defaults), an instance (`form_values(instance)`) or the raw submission,
  shown as typed. `TypeError` for what `bind_form` cannot read, a sequence of anything but texts and choices given options,
  `Sensitive` on anything but one text, options which are not the choices of a `Literal`/enumeration, a
  marker (`Length`, `Bounds`, `Control`) which does not fit its field (a `Control` only for `fields_of`). A blank is the default: an optional field with a non-`None` default cannot be cleared, a `Sensitive` left blank
  becomes its default - use `Annotated[str | None, Sensitive] = None` and read `None` as "keep". A `Sequence`/`Set` is
  cleared by its control whatever its default: a value list or checkbox group sends its key under `pv-lists`, and
  `bind_form` reads a list so named which sent no value but blanks as empty (one without a default is still missing;
  without the key the list is absent, so its default). A list sent empty is shown empty.
  Markers go on the type, `Annotated` outermost (`Annotated[str | None, Length(max=3)]`, haiway
  refuses `Annotated[str, ...] | None`): `Annotated[str, Length(min=, max=)]` (a single `str`, a
  password too) and `Annotated[int, Bounds(min=, max=)]` (`int`, `float`, `date`, `time`,
  `datetime`, bounds of the field's kind) - `bind_form` refuses a value outside them
  (`BindingText.too_short`/`too_long`; `too_small`/`too_large` for `int`/`float`,
  `too_early`/`too_late` for `date`/`time`/`datetime`; a `Length` is checked before the verifiers,
  `Bounds` after) and the control gets `minlength` (no `maxlength`: the browser would cut a longer text, where `bind_form`
  refuses it with `too_long`) and `min`/`max`;
  `from paive import Bounds, Control, Length` (keyword-only haiway `State`s, `Length(max=80)`; a
  wrong value raises haiway's `ValidationError`, neither end, `min` above `max` or `Bounds` of different kinds a `ValueError`);
  `Annotated[str, Control(lines=4)]` is a text area, `Control(autocomplete="email")` goes to an
  input, a text area or a select, `Annotated[date, Control(picker="calendar")]` (or a `datetime`) has the calendar of
  `ui.date_field`, `Annotated[str, Length(max=280), Control(counter=True)]` counts the characters; a `Control` the control cannot take (`lines` on anything but a text area,
  `autocomplete` on a checkbox or a group, `picker` on anything but a single `date` or `datetime`, `counter` on
  anything but a text with a `max`) is a `TypeError` of `fields_of`, and
  `bind_form` does not read it. A field with a `Length` or `Bounds` and no `hint` in its `FieldText`
  gets a default hint from the limits (`BindingText.hint_length_min`/`hint_length_max`/
  `hint_length_range`/`hint_length_exact`, `hint_number_min`/`hint_number_max`/`hint_number_range`
  for `int`/`float`, `hint_earliest`/`hint_latest`/`hint_period` for `date`/`time`/`datetime`; bounds
  in the `Formats` as the refusals write them; also for a password; never for a select made by `options`); a
  field without limits (or only a `Length` of `min=0`) gets none, a given `hint` wins whole and is never merged. `autofocus="<field name or form key>"` of `fields_of`/`model_form`
  gives the focus to the one control of that field (an input, a password, a text area or a select;
  a name which matches no field, a checkbox, a group or a value list is a `TypeError`; a `ui.error_summary` with
  errors of fields, placed before the controls as `model_form` does, takes the focus instead). `bind_form(..., strip=True)` strips the texts of the `str` fields which are not
  `Sensitive` (the server then counts the stripped text, the browser's `minlength` what was
  typed). `Length` counts UTF-16 code units, as the browser.
  A field typed as a `State` (or `State | None`) is a nested form: `bind_form` reads it from dotted keys
  (`address.street`; the alias of each level else its name), `fields_of` returns one control for each leaf by its
  dotted name (id `pv-address-street`; none for the group) and `labels`, `messages`, `autofocus` and `FormErrors.fields`
  use the dotted names or keys. A nested field whose default is `None` (`billing: Address | None = None`) is `None`
  when all its fields are blank, else fails on its missing required fields; below one whose default is an instance
  (`prefs: Prefs = Prefs()`) a blank field is its value in that instance (a checkbox is `False` unchecked, as
  everywhere); one without a default fails on its required fields. The leaves of a nested field with a default are
  never `required` in the HTML. At most 8 levels below the form, no cycles, no `Sequence` of `State`s, no name of a
  field which is the key of another (`TypeError`). `form_values` writes the dotted keys; a nested `State` of which
  nothing is sent reads back as `None` under a default of `None`, a blank field below a default instance as its value
  there. It writes the key of every list which is not `Sensitive` under `pv-lists` (dotted when nested), so an empty
  list reads back empty and an optional list holding `None` reads back empty too; a field sent under `pv-lists` is a
  `TypeError`.
- **`ui.json_editor`** parses the text in the browser shortly after typing stops and marks it
    invalid (a server `error` stays until the first edit); the browser is a help, the server the authority: read the field with
    `parse_json_field(text)` (`paive.components`), which raises `ValueError` (message: reason and
    place, in English) - show it as the `error` and give the typed text back as `value=`.
- **`ui.markdown_editor`** has Write and Preview tabs; every time the preview is shown the text (and
    the other fields of the form) is posted to `preview_endpoint` (always urlencoded, also inside
    `form(multipart=True)`; the `label` is shown above the tabs), which answers the rendered content,
    usually `ui.markdown(text)`. A `required` area cannot be reported while Preview is shown. Its
    toolbar (in Write; `role="toolbar"`, one tab stop, arrow keys; needs the client script, hidden
    without it) edits the selection: Bold `**`, Italic `_`, Code a backtick pair or a fenced block,
    Link `[text](https://)` with the address selected, List a dash and a space before each line; one undo step,
    an `input` event, the focus back in the area.

```python
from paive import Action, Node, ui, view


@view
def new_note(error: str | None = None) -> Node:
    # an answer of `update(new_note(...))` replaces the form, wherever it was sent from
    return ui.form(
        ui.field("Title", name="title", required=True, error=error, max_length=80),
        ui.button("Add", "submit"),
        endpoint="notes",
        reset=True,
        label="New note",
    )


delete = ui.button(
    "Delete",
    Action(endpoint="notes/7", method="delete", target="#list", confirm="Delete the note?"),
    variant="danger",
)
```

## Layout

| Component                                                      | Parameters                                                                                                                                   |
| -------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------- |
| `ui.vstack(*children, ...)`                                    | `gap="medium"`, `align="stretch"`, `element="div"`, `label=None`. Children one above another                                                 |
| `ui.hstack(*children, ...)`                                    | `gap="medium"`, `align="center"`, `justify="start"`, `wrap=False`, `collapse="never"` (`"narrow"`: a column under 640px), `element`, `label` |
| `ui.flow(*children, ...)`                                      | `gap="small"`, `align="center"`, `justify="start"`, `element`, `label`. A wrapping line of tags, badges, buttons                             |
| `ui.grid(*children, ...)`                                      | `min="medium"` (`small`, `medium`, `large`: 10, 16, 24rem), `gap="medium"`, `element`, `label`. As many equal columns as fit                 |
| `ui.spacer()`                                                  | Takes the free space of an `hstack`: what follows is at the end                                                                              |
| `ui.scroll_area(*children, label, height="medium")`            | A bordered, scrolling, focusable region of its own height (`small`, `medium`, `large`); the `label` is required                              |
| `ui.card(*children, title=None, heading_level=3)` | An `article` surface; the title is a heading of level `heading_level` (2 to 6, default 3): pass the one matching the page outline                                                               |
| `ui.region(*children, id, label=None, live="polite", refresh=None)` | The element a request swaps into (the `target` of a `search`, a list a filter replaces); `live` is `"polite"`, `"assertive"` or `"off"` (no `aria-live`); a `label` makes it a named `role="region"`; `refresh=Refresh(endpoint=, on="key")` sends a `GET` on each `changed("key")` (a newer one replaces a running one), answered with `update` and the region again |
| `ui.columns(*children, layout="sidebar")`                      | Columns side by side (`sidebar` or `even`), stacked when narrow                                                                              |
| `ui.stats(*tiles)`, `ui.stat(label, *, value)`                 | A row of figures                                                                                                                             |

- Options are `Gap` (`none`, `xsmall`, `small`, `medium`, `large`, `xlarge`: multiples of
    `--pv-gap`), `Align` (`start`, `center`, `end`, `stretch`, `baseline`), `Justify` (`start`,
    `center`, `end`, `between`, `around`, `evenly`) and `LayoutElement` (`div`, `section`, `ul`,
    `ol`, `nav`, `header`, `footer`); all exported from `paive.components`.
- `element="ul"` or `"ol"`: give the children as `htmx.li(...)`. A `label` names the element for
    assistive technology: a landmark on `section`, `nav`, `header` and `footer`, `role="group"` on a `div`.
    Every layout component and container takes `id=None` (`str | Target`), checked by the one rule of ids (the containers below too).
- The shared `Style`s `MONO`, `LIST`, `PANEL`, `MUTED` and `VISUALLY_HIDDEN` (text for assistive
    technology only) are in `paive.components`: monospace identifiers, a plain list with gaps, a
    column with gaps, secondary text.

## Containers

| Component                                             | Parameters                                                                                                                                                                                                                                   |
| ----------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `ui.section(*children, title, ...)`                   | `heading_level=2`, `description=None`, `actions=None`, `id=None`. With an `id` it is a landmark named by its title (`<id>-title`); without, a plain `section`                                                                                |
| `ui.disclosure(summary, *children, ...)`              | `open=False`, `name=None`, `id=None`. Native `details`; disclosures with the same `name` are exclusive                                                                                                                                                  |
| `ui.accordion(*items, name=None, heading_level=None)` | `items` are `AccordionItem(title=, content=, open=False)`; with a `name` at most one is open; `heading_level` puts each title in a heading of that level inside its summary (an outline, not the WAI-ARIA accordion pattern)                 |
| `ui.toolbar(*children, label, actions=None)`                | A `role="group"` row which wraps (not `role="toolbar"`: no arrow keys); `actions` are pushed to the end                                                                                                                                 |
| `ui.header_bar(title, *, ...)`                        | `heading_level=1`, `leading=None` (a back link), `actions=None`, `description=None`, `sticky=False` (sticks only within its parent: a direct child of `main`, not of a short section; give the content `scroll-margin-top` of the bar's height) |
| `ui.back_link(label=None, *, href=None)`              | For the `leading` of a `header_bar`: a chevron and the label (`Texts.back_link_label`), to the parent of the declared screen being served (`@screen(path, parent=...)`) or to `href`; without either a `MarkupError` |
| `ui.split_view(side_content, *content, label, ...)`   | `width="medium"` (`small`, `medium`, `large`: 14, 18, 24rem), `position="start"` or `"end"`, `collapse="narrow"` (one above another under 900px) or `"never"`. The side pane is an `aside` named `label`, first in the DOM only at `start`   |

`page(title, *content, width="normal")` takes `"normal"` (72rem), `"wide"` (96rem) or
`"full"` (the whole window): use `"full"` with a `split_view`. A `split_view` is a side pane within
the content; the main navigation of an application goes to `page(side=)`, which keeps it outside the
`main` and behind a Menu button on narrow screens.

## Text, media and icons

| Component                                     | Parameters                                                                                                                                                                                                                              |
| --------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `ui.heading(text, *, ...)`                    | `level=2` (the outline), `size=None` (`small`, `medium`, `large`, `xlarge`: the look only), `id=None`                                                                                                                                   |
| `ui.text(*content, ...)`                      | `size="medium"` (`small`, `large`), `tone="default"` (`muted`, `accent`, or a `Tone`: `info`, `success`, `warning`, `error`), `weight="normal"` (`medium`, `bold`), `mono=False`, `inline=False` (`True` is a `span`), `truncate=False` |
| `ui.link(label, *, href, ...)`                | `external=False` (new tab, `noopener noreferrer`, said in `new_tab_text=None`, a small icon)                                                                                                                          |
| `ui.code(text)`                               | A short piece of code in running text, the look of a Markdown code span; lines of code are `ui.code_block` |
| `ui.kbd(keys)`                                | Keys in the `aria-keyshortcuts` syntax (`"Control+E"`, `"Control+K Meta+K"`), each a boxed `kbd`; binds no key |
| `ui.visually_hidden(*content)`                | A `span` only assistive technology reads; not for focusable content |
| `ui.divider(label=None)`                      | A line, or a labelled separator                                                                                                                                                                                                         |
| `ui.tag(text, *, ...)`                        | `tone="info"`, `remove=None` (an `Action`: adds a button; to remove the element answer with `update(Remove(target=...))`, or use `target` and `swap="delete"`), `remove_label=None` (followed by a string text; for other children name what is removed)                         |
| `ui.avatar(name, *, ...)`                     | `image=None` (else initials on a tinted pair, one of four, which follows the name), `size="medium"` (`small`, `large`), `decorative=False` (hidden from assistive technology; else an image named `name`)                                                    |
| `ui.avatar_group(*avatars, label, id=None)`   | A `role="group"` named `label` of avatars which overlap by `0.5rem`, ringed in `--pv-surface`; give avatars which are not `decorative` (they keep their names); at least one, no "+N" count                                                                   |
| `ui.image(src, alt, *, ...)`                  | `width=None`, `height=None` (give both), `ratio="auto"` (`square`, `video`, `wide`), `fit="cover"` or `"contain"`, `rounded=False`, `lazy=True`. `alt=""` marks decoration                                                              |
| `ui.logo(*, ...)`                             | `href=None` (a link named by the logo's `alt`), `size="medium"` (`small`, `large`: `1.5`, `2`, `3rem` high), `id=None`. Shows `Branding.logo`: not lazy; with a `dark_src` one image per scheme (the other `display: none`, one `alt` read); nothing without a logo. Fits `header_bar(leading=)` |
| `ui.icon(name, *, label=None, size="medium")` | `name` is one of the 85 in `ICON_NAMES` (`IconName`); `size` `small`, `medium`, `large` (`1rem`, `1.25rem`, `1.5rem`, fixed). Decoration unless given a `label`                                                                                   |

## Lists

| Component                           | Parameters                                                                                                                                                                                           |
| ----------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `ui.list_view(*rows, ...)`          | `label=None`, `divided=True`, `inset=False`, `id=None`. A `ul` with `role="list"`; give it `ui.list_row`s or any `li`                                                                                           |
| `ui.list_row(title, *, ...)`        | `description=None`, `leading=None` (an avatar, an icon - no controls), `trailing=None` (a badge, controls), `href=None`, `current=False` (needs `href`)                                                 |
| `ui.nav_list(*entries, label, ...)` | `current=None` (the `href` of the current item; `None` finds the one of the declared screen being served, or of its nearest ancestor), `orientation="vertical"` or `"horizontal"`, `id=None`. Entries are `NavItem(label=, href=, icon=None, badge=None)` (a text or number badge in a quiet box, a `ui.badge` or `ui.tag` as it is) and `NavSection(title=, items=)` |
| `ui.steps(*labels, current, ...)`   | `current` is the index from 0, or `"finished"` (every step done); a `bool` or an index outside the steps is a `MarkupError`; `label=None`, `done_text=None`                                                                                                                           |
| `ui.timeline(*entries, label, ...)` | `entries` are `TimelineEntry(title=, at=, description=None, actor=None, icon=None, tone="info", content=None)` (`at` a `datetime`, no time zone is UTC), newest first; `id=None`, `heading_level=3` (2 to 6), `more_endpoint=None` (an `Address` of older entries: the list ends in a `load_more`), `live_endpoint=None` (an `Address` of an event stream: its messages go at the top). An `ol` grouped by day (the days of `Formats.time_zone`), a heading before each day's first entry; a marker per entry (its `icon` or a dot, coloured by `tone`) |
| `ui.timeline_entries(*entries, more_endpoint=None)` | The entries alone, for the answer of `more_endpoint` (with its own `more_endpoint`, none at the end) and for each message of `live_endpoint` |
| `ui.waterfall(*spans, label, current=None, ...)` | `spans` are `WaterfallSpan(label=, start=, duration=, key=None, tone="info", description=None, detail=None, marks=(), children=())`: `start` and `duration` are finite seconds (duration not negative) from one shared origin - for traces use offsets from the trace start, not epoch seconds; `children` is the nesting (siblings sorted by `start`); `detail` is a node (the row opens to it) or an `Action` (the row is a button sending it; answer with `update(...)`); `key` (unique; 1 to 32 letters, digits, `_`, `-`) gives the row control the id `<id>-<key>` so the focus returns after `update(...)`; `current` is the key being examined (highlight, `aria-current`; an unknown key, or one left out by `max_spans`, is a `MarkupError`); `marks` are `WaterfallMark(label=, at=)` events (`at` finite, drawn as a tick at the nearer end of a span it lies outside): said after the row to assistive technology, a tip on hover and focus of the row, and an `Events` list at the end of its details (marks alone make the row openable; an `Action` row has the tip only; `Texts.waterfall_events_text`, `waterfall_mark_text` with `{label}` and `{time}`); `tone` is also said in words (`Texts.waterfall_*_text`), and a warning or error row draws an icon before its `description` in the tone's text colour; under 640px the description text leaves the row, the icon stays (first line of the details, or for assistive technology only without them); row buttons sync with `replace`. `max_spans=500` (`None` all; at least 1; the axis covers cut spans too, the `more` note follows), `format=duration` (`formatting.duration`), `span_text=None` (`{start}` and `{duration}`, both required), `more=None` (`{shown}` `{total}`), `id=None`, `live_endpoint=None` (an `Address` of an event stream, as `ui.graph`: each message is the whole waterfall, the same call, morphed in; `id` required unless a view root gives it; a row keeps its focus, and a keyed row stays open when the reader opened it; 500 spans are some 330 to 400 kB a message, so keep `max_spans` modest for a live trace). A span which has not ended has `duration=WaterfallRunning(elapsed=)`: drawn to `start + elapsed` with an open end which fades out over its last 24px, its duration followed by the muted word `Texts.waterfall_running`, said as `running_text` (`{start}` only, no elapsed time, so a focused row is not read again with each message; `None` is `Texts.waterfall_running_text`). Each keyed row `li` has the id `<id>_row-<key>`. An `ol` of rows with `aria-level`, any depth, no script but for keeping opened rows of a live one open |
| `ui.graph(*nodes, links=(), label, ...)` | `nodes` are `GraphNode(key=, label=, content=None, status=None, description=None, line="solid", action=None)` (an `action` makes the title a button sending it, `aria-current` when the node is `current`; a click elsewhere in the node, not on a control of its own nor ending a text selection, goes to it; `key` 1 to 32 letters, digits, `_` or `-`; `content` any node, the label when left out; a `status` - `GraphStatus(text=, tone="info")`, a badge - or a `description` makes the label the title, then the badge, a muted line, then the content; `line="dashed"` draws a dashed edge for a skipped node); `links` are `GraphLink(start=, end=, label=None, tone="info", line="solid")` (`line` is `GraphLine`: `"solid"` or `"dashed"`) naming the keys of two nodes; `id=None` (each node has the id `<id>-<key>`), `direction="down"` or `"right"` (`GraphDirection`), `live_endpoint=None` (an `Address` of an event stream, `id` required unless a view root gives it), `links_label`, `link_text`, `link_labelled_text` (`None` is the `Texts` field), `current=None` (the key of the picked node: a 2px accent edge and `aria-current`, on its title button or, without an `action`, on the node; a key of no node is a `MarkupError`), `legend=()` (`GraphLegendItem(label=, tone="info", line="solid")`s: a list under the graph, below the frame of a `viewport`, with a sample for each tone and line some link has; named by `Texts.graph_legend_label`), `viewport=None` (a `GraphViewport(height="medium", zoom_in_label=None, zoom_out_label=None, fit_label=None)`, `height` a `Size`: `"small"`, `"medium"`, `"large"`; a fixed-height frame which scrolls and zooms, with a toolbar; `None` for a label is the `Texts` field; no viewport: no frame, no zoom). A directed graph laid out by the server in ranks (cycles broken for ranking only, waypoints for links which skip ranks); the client script (`GRAPH`) draws the arrows over the measured nodes |

- A `list_row` with an `href` is one big target: the title link is stretched over the row and the
    `trailing` content stays above it, clickable. `current` marks it `aria-current="page"`.
- `ui.nav_list` is a `nav`: `current` is the `href` of the item shown (`aria-current="page"`; a
    `current` no item has, or more than one does, is a `MarkupError`), the `icon` is hidden from
    assistive technology. A `NavSection` title is plain text, not a heading, and names its group by
    `<id>-section-<index>`: `id` is required with a section.
- `ui.steps`: the current step is `aria-current="step"`; a done step shows a check and says
    `done_text` to assistive technology.
- `ui.graph`: a duplicate key, a link to no node or of a node to itself, a `current` which names no
    node, and a `live_endpoint` without an `id` are a `MarkupError`. A node with an `action` is picked
    by its title button (id `-select-<id>-<key>`, described by the status and meta line, synced with `replace`; its group has no name): answer
    `update(view(...))` of the graph with `current=<key>`, and the focus returns to the button. `update(view(...))` replaces the graph whole and the script
    draws it again; the stream of `live_endpoint` (`event_stream_response`) yields the same
    `ui.graph(...)` with the same `id` and the same `live_endpoint` (without it the morph closes the connection), which is morphed onto the root
    (`outerMorph`: the root and the connection stay, a node keeps its focus and inputs; a whole
    `update(view(...))` keeps the focus only on a control with an id, so give the buttons in nodes
    ids); a finite stream ends with `STREAM_END`. The graph is a `region` named by its
    `label` (the focusable `data-graph-view`; the root has no role), each node a `group`; `{end}` is required in `link_text` and `link_labelled_text`; a hidden list in each node says where its links lead (the `Texts`
    fields `graph_links_label`, `graph_link_text`, `graph_link_labelled_text`), so use a `tone` or a dashed `line` only as a hint: the label carries the meaning.
    With a `viewport` the graph opens fitted (never beyond 100%, nor below the step which keeps
    each node with an `action` 24 by 24 pixels), is fitted again on every redraw
    until the user zooms, and has a toolbar (zoom out, level, zoom in, fit; steps 10 to 200%); Ctrl
    or Cmd with the wheel, the pinch, and `+`/`=`, `-`, `0` on the focused scrolling area zoom too.
    The zoom is kept across redraws, stream messages and `update(view(...))` when the graph has an
    `id`. Structure: root > `data-graph-view` (focusable, scrolls) > layer and `data-graph-canvas`;
    with a viewport also `data-graph-tools`; the script writes `data-graph-zoom` on the root.
- `ui.timeline`: the address `more_endpoint` answers `ui.timeline_entries(*older,
    more_endpoint=...)`, the stream of `live_endpoint` (`event_stream_response`) yields `ui.timeline_entries(entry)`; entries have their day and
    no heading, the client script puts the day headings right after each swap (a day which goes on
    gets no second one). The list is no `aria-live` region: a hidden `status` beside it (the list is
    then in a `div`) announces the title of the newest live entry. Pass the entries newest first. A
    handler as `more_endpoint` or `live_endpoint` needs the `routing()` middleware and a request, a text does not.

## Data and content

| Component                                                                                              | Purpose                                                                                                                                                                                                                                                                                                                  |
| ------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `ui.table(head, rows, *, label, empty=None, row_headers=False, selection=None, ...)`                         | `head` is names or `Column(name=, numeric=False, sort=None)`; `rows` are `Row(cells=, current=False, data=None, key=None, id=None)` (`id`: the id of the row element, for `Remove`) or sequences of cells, one per column (else `MarkupError`). Scrolls sideways, in a focusable `role="region"` which the required `label` names (the table has no name of its own); `row_headers=True` makes the first cell of each row a `th scope="row"` |
| `ui.table_rows(head, rows, *, row_headers=False, selection=None, select_label=None)` | The `tr` rows of a table alone, for an answer which adds rows to its `tbody` (`load_more(container="tr")`); the same cells and checkboxes as `ui.table` |
| `ui.bulk_actions(*actions, selection, label=None, status=None, clear_label=None)` | The bar of actions on the selected rows of a table: the form `selection.form.id`, with a polite count and a button for each `BulkAction(label=, action=, variant="secondary", icon=None)` (`icon` an `IconName` before the label, decoration); see below |
| `ui.code_block(text, *, label=None, language=None, copy=False, copy_label=None, copied_label=None)`            | Preformatted text; a long one scrolls, with a `label` it is a focusable region; `copy=True` adds a button (`copy_label`) which copies the text, `copied_label` is announced politely                                                                                                                      |
| `ui.json_view(value, *, label=None, expanded=1, max_items=200, max_depth=32, more=..., truncated="…")` | A read-only tree of a JSON value (keys show no quotes, a copied selection has them; `more` takes `{count}` only; `max_items` members are listed, the rest are behind a link which opens them in place; the folds of the whole value hold a thousand rows together, the members beyond them are only counted)                                                                                                                                                                                                                                                           |
| `ui.json_block(value, *, label=None)`                                                                  | Indented JSON in a `code_block`                                                                                                                                                                                                                                                                                          |
| `ui.key_values(*terms, layout="rows")`                                                                 | A description list from `Term(name=, value=)` items (a name may repeat); `layout` is `rows` or `columns`                                                                                                                                                                                                                                              |
| `ui.markdown(text, *, heading_offset=1, images=False, breaks=False, max_length=200_000, table_label=None, copy=False)`               | Renders a safe subset of CommonMark and GFM from a string you give it (`PROSE` style, declared with `STYLES`)                                                                                                                                                                                                            |
| `ui.text_diff(old, new, *, label=None, context=3, ...)`                                                | Two texts side by side, each with its line numbers; added, removed and changed lines marked; unchanged runs fold                                                                                                                                                                                                           |
| `ui.badge(text, *, tone="info")`                                                                       | A short status label; `tone` is a `BadgeTone`: a `Tone` or `"accent"`                                                                                                                                                                                                                                                    |

- `Selection(form=Target, name="selected", selected=frozenset(), scope="shown"|"all")` gives a
    `ui.table` a first column of checkboxes (a select-all box in the head, one per row, named
    "Select" and the text of the first cell). Every row is then a `Row(key=...)`: a row without a
    key, a bare sequence or a repeated key is a `MarkupError`. The checkbox sends `name=<key>` to the
    form `selection.form.id` (by `form=`), which `ui.bulk_actions` is. Keys in `selected` with no
    row shown are hidden inputs of the same form, so the server alone can keep a selection across
    pages. A `POST`, `PUT` or `PATCH` button sends the form (the keys are a repeated field:
    `read_form_values`, `bind_form` field `Sequence[str]`); a `GET` or `DELETE` button gets
    `[form="<id>"]` added to its `include`. A form of the server holds at most 1000 fields
    (`read_form_values` refuses more): one bulk action takes at most that many rows. With nothing
    selected the buttons are `aria-disabled` (not `disabled`) and the client script drops their
    requests. The client script also keeps the count, the select-all box (partly checked), the
    Shift range, and puts the selection back on a replaced table: keys without a row are kept as
    hidden inputs for `scope="all"`, dropped for `"shown"`. Answer a bulk action with the table
    again and nothing selected - the selection of a request of the bar which succeeded is not
    restored, and a bar outside the swapped table is cleared (kept inputs removed, rows unchecked). `Row.current` marks the current row (`aria-current`); it was `Row.selected`.

- `ui.markdown`: raw HTML is shown as text, links are checked as any URL (text where refused,
    `rel="nofollow noopener noreferrer"`), images only with `images=True` (from `https` or the
    site's own addresses), a `#` is an `h2` by default (`heading_offset`), `breaks=True` makes a
    soft break a `br`. Over `max_length` is refused (`MarkupError`): check user text before. Not
    supported: indented code, setext headings, reference links, entities, bare addresses.
- `ui.text_diff(old, new, *, label=None, old_label=None, new_label=None, context=3,
      same=..., folded=..., added_text=..., removed_text=..., changed_text=..., gutter=...)`:
    each side has its line number, a marker (`−`, `+`, `~`) and its text. Changed words in a changed line
    are `del`/`ins`; a pair of lines which is mostly different, or longer than 500 tokens, is marked
    whole. Unchanged runs fold around `context` lines (`None` shows all) and open without
    JavaScript. Equal texts, or texts which differ only in line endings or a final newline, show
    `same`. `gutter` is a `DiffGutter(old=, change=, new=)`, the visually hidden headings of the
    old-number and new-number columns and of the markers of both sides (default `Line before`,
    `Line after`, `Change`). With a `label` it is a
    keyboard-reachable region. `folded` takes `{count}` only (else `MarkupError`); a negative
    `context` is a `MarkupError`.
- Values for `json_view` and `json_block` are JSON data; anything else is a `MarkupError`.
- A sortable table: give a `Column` a `sort=ColumnSort(action=Action(...), order="none")`. Its head
    becomes a button sending the action; `order` is `"ascending"`, `"descending"` or `"none"` (not
    sorted by this column) and sets `aria-sort` and a chevron. The server answers with the table
    sorted the other way, usually into an element around it.
- `Method`, `ButtonSize`, `Tone`, `Variant` and `Heading` are the literal types of the arguments.

## Feedback

| Component                                                                               | Purpose                                                                                                                 |
| --------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------- |
| `ui.message(text, *, tone="info", id=None)`                                                      | A notice; tones `info`, `success`, `warning`, `error`; errors and warnings are `role="alert"`, the rest `role="status"` |
| `ui.loading(label=None)`                                                          | Placeholder (`role="status"`) of a fragment that loads when it appears                                                  |
| `ui.lazy(*placeholder, endpoint, id=None)`                                        | Asks `endpoint` (`GET`) once, as soon as it is in the page (also on a guarded page before its release); the answer, the content alone (`fragment_response`), replaces it; `placeholder` until then, a `loading` notice when none; never answer with the same `lazy` |
| `ui.spinner(label=None)`, `ui.skeleton(lines=3, label=None)`                | A turning ring or grey blocks standing for text on its way; the label is what is read                                   |
| `ui.progress(label, *, value=None, max=1.0, show_value=True)`                           | A bar of how far something has got; no `value` is indeterminate                                                         |
| `ui.meter(label, *, value, min=0, max=1, low=None, high=None, optimum=None, format=None)`            | A gauge in a known range (not progress); the thresholds are as in HTML; the written value is `format(value)`, by default a percentage for 0 to 1, else the number; a value in a bad region has a warning or error icon, and its word for assistive technology (`Texts.meter_warning_text`, `meter_error_text`) |
| `ui.empty_state(*children, title, heading_level=3, icon=None, actions=None, id=None)`             | What a list or panel shows when it has nothing: what is missing and what to do (`actions` are buttons or links; `icon` an icon tile above the title) |
| `ui.toast(text, *, title=None, action=None, tone="info", target=TOASTS, dismiss_label=None, duration=None)` | A `title` above the text and an `action` (a `ui.link`, say) before the dismiss button. See below                                                                                                               |

- Tone is never the only carrier: write the outcome in words ("failed", "saved"), the colour is a
    hint. The spinner and the pulse of a typing indicator keep moving under
    `prefers-reduced-motion` (a loader which stood still looks stuck); a skeleton does not pulse.
- **Toasts** are a stack of notices in a corner. Every `page(...)` holds one region
    (`ui.toast_region()` is for a document built by hand; one per page, as every region is fixed in
    the same corner and a second would overlap it); any htmx response may carry a
    `ui.toast(...)`, which moves into the region out of band. `duration=None` is the default of the
    tone: status tones (`info`, `success`) fade away after 8 seconds and carry no role (the polite
    live region inside the toast region announces them); errors and warnings are `role="alert"`, put
    into the region itself beside that one (no live region is nested), and stay until dismissed. A
    number of `duration` seconds (1 to 600, else `MarkupError`) sets the fade of a status toast and
    is a `MarkupError` for an error or warning. `duration="persistent"` keeps a toast of any tone
    until it is dismissed, with a dismiss icon button (`dismiss_label` or `action` for a toast which fades is a `MarkupError`). A `target` given as text must be a `ui.toast_region` (a status toast sent to another element is dropped) and must not hold a `:` or a `,`
    (htmx 4 cuts the out-of-band swap there; a status toast goes to a child of the target): a `MarkupError`, use a `Target`. `TOASTS` is the default `Target(id="toasts")`. To
    answer with a toast only, answer `update(ui.toast(...))`: the sender is left alone. With
    `fragment_response` make the request `swap="none"` and answer `ui.toast(...)` alone: htmx
    places no main content and still moves the toast. To remove an element and say so, answer
    `update(Remove(target=...), ui.toast(...))`; or send the request with the element as `target`
    and `swap="delete"` (htmx deletes the target whatever the response holds) and answer with the
    toast alone; the default swap with only an out-of-band toast in the response leaves the target
    in place.

```python
from paive import Node, ui
from paive.markup import htmx


def saved() -> Node:
    return htmx.fragment(ui.message("Saved."), ui.toast("Note saved.", tone="success"))
```

## Navigation

| Component                                                                             | Purpose                                                                                                                                                                                                                                                                                                                              |
| ------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `ui.nav_tabs(*items, target, label, current=None, size="medium")`                                 | `items` are `NavTab(label=, endpoint=, push_url=None, icon=None, count=None)` (`icon` is an icon before the label and `count` the number of items behind the tab, a badge after the label and a part of the name of the tab, both as on `Tab` and `LazyTab`; `endpoint` is a `GET`; a `push_url` address is pushed into the history on choosing the tab, and its route must render the whole page with that tab `current`); `target` is a `Target` (not a selector); the tab whose `endpoint` or `push_url` is `current` is `aria-current` (none matching raises; without `current` the tab of the declared screen being served or of its nearest ancestor); each loads its panel into `target`: answer every endpoint with the tabs and the panel together. Tab `i` has the id `<target id>-tab-<i>` |
| `ui.tabs(*items, label, id, current=None, loading=None, size="medium")`                     | An in-page WAI-ARIA tab widget; `items` are `Tab(key=, label=, content=, icon=None, count=None)` and `LazyTab(key=, label=, endpoint=, placeholder=None, icon=None, count=None)`; `id` prefixes every id of the widget                                                                                                                                                                 |
| `ui.breadcrumbs(*items, label=None, id=None, more_label=None)`              | `items` are `Crumb(label=, href=None)`; the last is the current page, not a link (its `href` may be `None`; every earlier item needs one). With an `id`, more than four items fold the middle ones into a menu behind a "more" button (`more_label` names it); without one every item is shown                                                                                                                                                                                            |
| `ui.pagination(paging, *, endpoint, target, ...)`                                   | `id=None` (written on the `nav`; the button ids come from it, one per pagination of a target), `param=PAGE_PARAM`, `previous_label`, `next_label`, `label`, `status=None`                                                                                                                                                                                                                                     |
| `ui.load_more(*, endpoint, label=None, auto=True, container="div", columns=1)` | See below                                                                                                                                                                                                                                                                                                                            |
| `ui.open_dialog`, `ui.dialog`, `ui.dialog_body`                                       | See Dialogs                                                                                                                                                                                                                                                                                                                          |
| `ui.editable`, `ui.edit_form`                                                         | See Inline editing                                                                                                                                                                                                                                                                                                                   |

- `size` of `ui.tabs` and `ui.nav_tabs` is `"medium"` (34px tabs) or `"small"` (26px tabs with 12px text, for the toolbar of a card).
- `ui.tabs` switches panels in the page without the server (arrows, `Home`, `End`; only the selected
    tab is in the tab order; a panel is a Tab stop only while it holds nothing focusable). Keys are unique and hold only ASCII letters, digits, `-` and `_`. A `LazyTab`
    fetches (`GET` of its `endpoint`) its panel the first time it is shown and keeps it. Content swapped into a
    panel has missed `pv:ready`. The client script dispatches `pv:show` (`SHOW`, bubbling) on the
    panel it shows: `hx_trigger=f"{SHOW} from:#panel"` runs a request each time.
- `ui.load_more(*, endpoint, ...)` sits in a wrapper that the answer replaces: `container="div"` after
    the items of a `div`, `"li"` as the last child of a `ul` or `ol`, `"tr"` (with `columns`
    spanning) at the end of a table body. The endpoint answers the next items **followed by a new
    `load_more`**, or only the items at the end. It loads on click and, with `auto=True`, when
    scrolled into view (`auto=False` for a click alone); the client script moves the focus to the
    first new item after a click.
- `Paging(total=, per_page=, number=1)` (`paive`, `paive.components`) has `count`, `slice(items)`,
    `previous`, `next`; it raises for a page beyond the last one (`ValidationError` for a bad field,
    `ValueError` for a number beyond `count`): answer `404`. `pagination` sends a `GET` of
    `endpoint` with the page as `param` (after the query the endpoint already holds) into `target`;
    the end is a disabled button; `status` takes `number` and `count` only. Its buttons have the ids
    `<id>-previous` and `<id>-next` (`<id>` the id of a `Target`, or of a `#id` selector, as `target`)
    so the focus stays on the one used - on the last page, which disables Next, it goes to Previous.
    Two paginations of one target repeat the ids, which rendering refuses: give each its own `id`
    (`<id>-previous`, `<id>-next`).

```python
from collections.abc import Sequence

from haiway import ValidationError
from starlette.requests import Request
from starlette.responses import Response

from paive import Paging, Target, fragment_response, refusal, ui
from paive.components import PAGE_PARAM
from paive.markup import htmx

LIST = Target(id="orders")
ORDERS: Sequence[str] = [f"order-{index}" for index in range(95)]


async def orders(request: Request) -> Response:
    try:
        paging = Paging(
            total=len(ORDERS), per_page=20, number=int(request.query_params.get(PAGE_PARAM, 1))
        )

    except ValueError, ValidationError:
        return refusal("No such page.", status_code=404)

    # the content of the element `#orders`, which the default `innerHTML` swap fills; the page holds
    # `htmx.div(..., id=LIST.id)` around the same content
    return fragment_response(
        htmx.fragment(
            ui.table(["Order"], ([name] for name in paging.slice(ORDERS)), label="Orders"),
            ui.pagination(paging, endpoint="orders", target=LIST),
        )
    )
```

## Dialogs

- `ui.dialog(*content, id, title, close_label=None, heading_level=2)`: a modal native `dialog`
    with a title (a heading of level `heading_level`), an icon button which closes it (`close_label` is its accessible name) and its content in
    `ui.dialog_body(id)`. The browser does focus, the backdrop and Escape.
- `ui.open_dialog(label, *, target, load_endpoint=None, variant="primary", size="medium", id=None, data=None)`: the button that opens it, with
    the same `Target` as the dialog's `id`. With
    `load_endpoint=...` the content is loaded first, by a `GET` request whose answer fills the body
    of the dialog. The opening button is never disabled while loading.
- Answer the load request with the content only.
- `update(Open(dialog=ui.dialog(...)))` (`paive`; also a `ui.sheet` or a `ui.confirm_dialog`) opens a
    dialog the page does not hold, `update(..., Close(target=...))` closes one: for a dialog whose
    content the server decides, or one for each row of a list. See "Placing answers" in
    `serving.md`.
- `ui.sheet(*content, id, title, side="end", close_label=None, heading_level=2)`: a dialog docked
    to an edge (`end`, `start`: a panel of the full height, from 23.75 to 30rem, filling a narrow screen;
    `bottom`: the full width, at most 85% of the window). Opened by `open_dialog`, content in
    `dialog_body(id)`.
- `ui.confirm_dialog(*, id, title, message, action, confirm_label=None,
      cancel_label=None, close_label=None, confirm_icon=None, variant="danger", heading_level=2)`:
    an alert dialog opened by `open_dialog`, with a × close button (`close_label`, by default `Texts.dialog_close_label`) and an optional icon before the confirm text. Confirm sends `action` and closes; Cancel only closes.
    With the `danger` or `subtle-danger` variant the focus starts on Cancel. `action` may have no `target` (answered
    by `update(...)`: the confirm button swaps nothing; a swap
    other than `none` without a `target` is a `MarkupError`). The click closes the dialog before
    the answer comes and takes no `confirm` and no `disable`
    (each a `MarkupError`). To remove an element, answer `update(Remove(target=...),
    ui.toast(...))`; or make
    the `action` target it with `swap="delete"` and answer with a `ui.toast(...)` alone: the default
    swap would leave it.
- `ui.popover(label, *content, id, variant="secondary", size="medium", align="start", title=None)`:
    a button which opens a non-modal panel next to it (Escape and a click outside close it), lined
    up with the `start` or `end` edge of the button like `ui.menu(align=)`; the button has
    `aria-expanded` and the focus moves into the panel on opening; the content may hold controls.
    `id` is the panel's and prefixes `<id>-button` and the title.
- `ui.tooltip(label, text, *, id, placement="top", action=None, variant="ghost", size="small")`:
    makes the button itself, tied to `text` by `aria-describedby`; the tip is a manual popover in
    the top layer (never clipped), shown by the client script on hover and focus, placed on the
    `placement` side, hidden by Escape until pointer and focus leave; without the script it is never
    shown. A description in plain text, never something to act on.

```python
from paive import Target, ui

DETAILS = Target(id="details")

opener = ui.open_dialog(
    "Details",
    target=DETAILS,
    load_endpoint="details",
)
modal = ui.dialog(ui.loading(), id=DETAILS, title="Details")
```

## Inline editing

- `ui.editable(display, *, id, endpoint, edit_label=None)`: the value (`display`) with an Edit
    button that loads `endpoint` (a `GET`) in place of the whole element, which carries `id`.
- `ui.edit_form(*fields, id, endpoint, cancel_endpoint, method="put", save_label=None,
      cancel_label=None)`:
    the form that replaces it. Save sends to `endpoint` (`put`, `patch` or `post` by `method`),
    Cancel loads `cancel_endpoint` (a `GET`). It needs at least one field. Both replace the whole
    element.
- Answer the `endpoint` of `editable` with `edit_form`; answer the `endpoint` of the form with
    `editable` again, or with `edit_form` showing the errors; answer `cancel_endpoint` with
    `editable`. Keep `id` one constant.

```python
from paive import Node, Target, ui

NAME = Target(id="name")


def shown(value: str) -> Node:
    return ui.editable(value, id=NAME, endpoint="name/edit")


def editing(value: str, error: str | None = None) -> Node:
    return ui.edit_form(
        ui.field("Name", name="name", value=value, error=error),
        id=NAME,
        endpoint="name",
        cancel_endpoint="name",
    )
```

## Chat

- `ui.chat_log(*messages, label, id, live_endpoint=None, empty=None)`: a named, focusable
    `role="log"` (`id` is a string or a `Target`). The client script shows its end when it appears
    and keeps it in view as messages arrive, only while the reader is at the end; to a reader
    scrolled up a floating button tells how many arrived (`Texts.chat_log_new_text`, `"New
    messages: {count}"`, hook `data-chat-new`) and scrolls to the end. `empty` is a
    `ChatEmpty(title, description=None)` (exported by `paive.components`): a spark, the title and a
    muted line, shown only while the log holds no item, the spark glinting once as it appears
    (never under reduced motion). With `live_endpoint` (an address) it
    connects to a stream of server-sent events once the page is ready and puts each message of the
    stream - a `chat_message`, `chat_step` or `chat_notice` - at its end; a finite stream ends with
    `STREAM_END`.
- `ui.chat_earlier(*, endpoint, loading=None)`: the first item of a log with earlier messages: it
    asks `endpoint` (`GET`) when scrolled into view (again after a load which
    failed, which `Texts.chat_earlier_failed` says meanwhile) and is
    replaced by the answer - the earlier messages, oldest first, led by another `chat_earlier` while
    more remain; the log is `aria-busy` meanwhile (`Texts.chat_earlier_loading`) and what the reader
    sees stays in place.
- `ui.chat_closed(text, *, id=None)`: in place of the composer of a conversation which takes no
    more messages, a lock icon and the reason; a blank `text` is a `MarkupError`.
- `ui.chat_message(content, *, author, side="incoming", at=None, status=None, id=None,
      attachments=(), retry=None)`: the author
    is always written (not told by side or colour alone); `content` is any node, such as
    `ui.markdown(...)`; `at` is a `datetime`, shown as `14:01` when it is of today and as
    `2026-12-12 14:01` else (of a step and a notice too; by the `Formats`, without the zone, decided
    as the item is written); `status` is `ChatStatus(text=, tone="info")` (exported
    by `paive.components`), whose `tone` colours it and puts the icon of the tone before it: write
    the outcome in words too, or `ChatPending(text=None)`: still being written, `aria-busy` with the
    hook `CHAT_PENDING`, shown as the pulsing dots with the text (`Texts.typing_text`, "Writing…")
    and a caret at the end of the bubble; send the message again when done. With a status and no
    content a message has no bubble. `retry` is an `Action`:
    a small Retry button after the status (`Texts.chat_message_retry_label`), named with the
    start of the message, whose handler answers with `update` of the message; it needs an `id`,
    and a pending message takes none. `side` is
    a `Side` (exported by `paive.components`). `attachments` are `ChatAttachment(name=, size=None,
    endpoint=None)` (exported by `paive.components`): chips under the bubble with the name, the
    size in bytes and, with an `endpoint`, a button which saves the file by the one rule of a
    download, as `ui.download_button(endpoint=)` (never a plain link: it stops event streams in
    WebKit); a message with attachments and no content has no bubble; no thumbnails.
- `ui.chat_step(title, *details, description=None, status=None, at=None, id=None)`: a compact row
    of the log for an action on the way to a reply (a lookup, a search, a computation), never a
    bubble; `status` is a `ChatStatus`, a `ChatPending` (`Texts.chat_step_pending_text`,
    "Working…") or a `ChatApproval(prompt=, approve=, reject=, approve_label=None,
    reject_label=None, text=None)` (exported by `paive.components`): the step waits for the reader,
    written open with the question and Reject then Approve, and needs an `id`; each button sends its
    `Action`, whose handler answers with `update` of the step by its id, with
    `ChatStatus(text="Approved", tone="success")` (or Rejected) and `at`, and refuses a step decided
    already; the focus goes to its summary. With `details` it is a native `details` which opens to them. A blank `title` or
    `description` is a `MarkupError`.
- `ui.chat_notice(text, *, tone="info", at=None, id=None)`: one muted line for what is no message,
    the icon of a `tone` other than `info` before it and the time after a dot; a blank `text` or an
    unknown `tone` is a `MarkupError`.
- `ui.chat_composer(*, endpoint, target, name="message", label=None, placeholder=None,
      autofocus=False, send_label=None, stop_label=None, hint=None, error=None, id=None, attachments=None)`:
    one row (at most 720px) of a field holding a growing text area (and the attach button and chips)
    and a Send button beside it, secondary while the composer holds no message and primary once it
    does, never disabled; `label` names the area for assistive technology only. It posts the text as `name`, puts the answer
    (`chat_message`s) at the end of `target` (a CSS selector such as `"#chat"`, or the `Target` of
    the log; `swap="beforeend"`). The text area is cleared as soon as the request is built. A message
    which failed (4xx, 5xx, no answer, one which broke off) is given back whole, its text with the
    caret at its end and its files, only into a composer which is still empty: once anything was
    typed or attached meanwhile, neither comes back. No answer at all also shows
    `Texts.chat_composer_not_sent_text` under the field (hook `data-chat-not-sent`), and an answer
    which broke off `Texts.chat_composer_not_received_text` (hook `data-chat-not-received`), as the
    server may have the message. A stream which broke off before a reply was begun says that too,
    and leaves the composer empty when the reader's own `side="outgoing"` message was shown; one
    which ends without `STREAM_END` (`event_stream_response` writes it) counts as broken. Enter
    sends, Shift+Enter writes a new line; a composer holding no message (blank text, no file) sends
    nothing. While the area holds a text the keys are told under it in place of `hint`
    (`Texts.chat_composer_keys_text`): do not write them in `hint`. The server refuses a message (an empty one) with a 4xx and the error text as the
        body: `fragment_response(htmx.fragment("Write a message first."), status_code=422)`. The body of
    any 4xx or 5xx answer goes into the error element of the text area (`<area id>-error`), never
    into the log or over the text, so what was typed stays; `error=` fills that element from the
    start. The answer of `server_error` to a failure of the server is a toast alone: it is shown, the
    error element stays empty and the area is not marked invalid. Two composers in one page need an
    `id` each. With `attachments=ChatAttachments(name="attachments", accept=None, max_size=None,
    max_files=None, attach_label=None)` (exported by `paive.components`) the form is multipart and
    an attach button (`Texts.chat_composer_attach_label`) chooses files, with the limits of
    `ui.drop_zone` (`max_files=None` no limit, `1` a single file a new choice replaces; `name` is
    the name of a control, else a `ValidationError`); files dropped anywhere on the composer or
    pasted into the text area are added - a paste holding a text of its own is the text's, though
    it holds files too, while a text of only their names, one a line, is not - and told, with those
    put back, in a polite status
    (`Texts.chat_composer_attached_text`, `"{names} attached"`); Enter sends files with a blank
    text; the files of a message on their way stay as chips marked `Texts.drop_zone_uploading` with
    a bar of how much was sent, then `Texts.drop_zone_processing` until the answer comes, no other
    file is taken meanwhile, and the cancel button of a chip
    (`Texts.drop_zone_cancel_label`) aborts the whole message and gives its text and files back;
    they go when the answer comes and are put back with the text when it fails (not 2xx, no answer,
    or a stream which placed no item). A refused file is a red-edged chip with one word of its
    cause (`Texts.chat_composer_wrong_type`, `chat_composer_too_large`, `chat_composer_too_many`),
    the reason in full under the field. The file input is `<area id>-attachments`, its client
    error `<area id>-attachments-error`. A size, of a file held and of a sent chip alike, is
    written by the `file_size_*_text` words of `Texts` and the marks of the `Formats`, which
    the server puts on the composer. Read the body with `read_multipart(request, limit=...)`,
    the limit low (memory is 3-4 times the body), and check count, size and type on the server:
    names and types are untrusted (recipe: "A chat with files").
- `ui.chat_stream(items, /)`: the answer of a composer as an event stream,
    `return event_stream_response(ui.chat_stream(reply()))`, for a reply which grows (recipe: "A
    reply which streams"). `items` is an async iterable yielding a `chat_message`, `chat_step` or
    `chat_notice` with an `id` each time one changes, whole as it is now. The first sight of an id
    puts the item at the end of the composer's `target`, later ones morph it in place (`outerMorph`),
    keeping focus, selection and an opened step. An item without an id, or a toast inside one, is a
    `MarkupError`; that or an error of `items` is recorded by its class
    (`paive.chat_stream.failed`), adds a `chat_notice` of `Texts.chat_interrupted_text` (error tone)
    and ends the stream with `STREAM_END`; a cancellation passes
    through and `items` is always closed. Send a few changes a second at most (a 20 kB Markdown
    reply in 200 whole-item changes is about 3.5 MB), cleanup of `items` must not await unshielded
    (an `await` in its `finally` is cancelled again), a reply is one open connection (HTTP/1.1
    browsers allow six per origin), and on a reconnecting `chat_log(live_endpoint=)` feed yield new
    items only. While it streams the composer shows Stop (`stop_label`,
    `Texts.chat_composer_stop_label`) in place of Send; Stop aborts the request, which cancels
    `items` on the server (no stop endpoint; on uvicorn and other servers of ASGI spec below 2.4 -
    elsewhere `items` runs on until it next sends); item ids are made on the server, unique in the
    page and new for each reply; Enter sends nothing and typed text stays. An item
    still pending when the stream ends is finished by the client script: `Texts.chat_stopped_text`
    (`"Stopped"`, warning) after Stop, else `Texts.chat_interrupted_text` (`"Interrupted"`, error).
- `ui.typing(text=None)`: a status that the other side is writing; wrap it in an element of
    yours with an id to take it out when the reply arrives.

## Charts

`ui.bar_chart(title, *, data, ...)` (`data` is `Datum(label=, value=)` items; `show_share=False`),
`ui.grouped_bar_chart(title, *, labels, series, ...)` (`stacked=False`),
`ui.line_chart(title, *, labels, series, ...)` (`area=False`, `markers=None`),
`ui.donut_chart(title, *, data, ...)` (`center=None`, `center_description=None`; at most 6 parts, no
negatives) and `ui.sparkline(*values, label, size="medium", ...)` (`"small"` is 64x20px, in text).
`series` are `Series(name=, values=)`, one value per label.

- Common to the four figure charts: `description=None` (the muted line under the title),
    `summary=None` (the description of the drawing),
    `data_label=None`, `empty=None` and `id=None`. Also `format=` (a function
    `float -> str`; `decimal` of `paive.formatting` is a good one) and `text=None` (a `ChartText`, `Texts.chart`
    when not given: the table heads and the generated summaries, templates with known
    placeholders only - refused when the `ChartText` is made - in the language of the page), which the sparkline takes too (with its own `empty`, `sparkline_empty` of `Texts`, `-`); `orientation="vertical"` or
    `"horizontal"` for bars. The client script adds a tip of the values (the bar, slice or point
    under the pointer or the finger, or reached by the arrow keys, `Home` and `End` on the drawing,
    which the script makes one tab stop; `show_share=True` of a bar chart adds
    the share of the total, for counts and not averages, no negatives; lines get a crosshair and the
    tip below the plot; a polite
    live region says it; Escape hides it); without it the drawing takes no focus, and the legend
    and the table say everything.
- Every chart but the sparkline is a `figure`: a caption, an SVG named and described for assistive
    technology, a legend (the bar charts only with several series) and the data as a table under
    "Show data". Data on the way is `ChartPending(labels=(), text=None)` as `data` (bar, donut) or
    `series` (grouped bar, line): grey placeholders, `aria-busy`, no table (`labels`, for
    `bar_chart` only, names the bars to come); no data keeps the plot and says
    `empty` in it. A stacked `grouped_bar_chart` writes the total above each stack, a `line_chart`
    names each line at its end when the ends are far apart. The `title` is required and names the drawing. Series are told apart by colour,
    dash and marker shape (a line has markers at its first and last point by default,
    `markers=True` at every point, `markers=False` at none). At most 6 series and 2000 points (200 categories for bars); more is a `MarkupError`.
- **`id`** is the base of the ids of the drawing's name and description: a page that shows one chart
    twice (a fragment loaded many times, the same chart for two periods) gives each its own `id`.
    The sparkline has no `id` and no table: show the values next to it.
- Colours are the `--pv-chart-1` to `--pv-chart-6` tokens (override them in `Branding`; in the
    dark scheme all six keep 3:1 against `--pv-bg` and `--pv-surface`, in the light one the first,
    third and fifth do, so a chart names every series in text: a legend and the data table). A drawing fills its
    place up to 520px and shrinks with its text where the place is narrower (no scrolling; its text
    is 18px at 520px, 10px at 300px).

## Formatting

`paive.formatting`: `number(1234567)` is `1 234 567` (spaces), `decimal(1234.5678)` is `1 234.568`
(`places=3`: up to that many decimals, trailing zeros dropped, no `-0`), `percent(0.125)` is `13%` (halves away from zero, finite only, `places=1` for a decimal; also what `ui.progress`, `ui.meter` and the charts write), `duration(seconds)` is `40 µs`, `412 ms`, `1.24 s`, `2 min 05 s`, `1 h 02 min` (finite, not negative), `moment(at)` writes a
moment in UTC to the minute (`2026-01-31 08:05 UTC`; to the second with `seconds=True`), `time_of(at)` is a `time` element holding
`moment(at)` with a machine-readable `datetime` to whole seconds (`2026-01-31T08:05:03+00:00`). A
`datetime` without a time zone is taken as UTC.

## Hooks and other constants

`paive.components` also exports the `data-` markers the client script reads, for components built
elsewhere: `FORM_RESET`, `ERROR_SUMMARY`, `SLIDER_OUTPUT`, `JSON_EDITOR`, `JSON_INVALID`,
`JSON_FORMAT`, `COPY`, `COPY_TEXT`, `COPY_FROM`, `COPY_CODE`, `CHAT_LOG`, `CHAT_PENDING`, `CHAT_COMPOSER`, `EDIT_FORM`, `EDIT_CANCEL`, `TABS`, `MENU`,
`LOAD_MORE`, `TOAST`, `TOAST_DISMISS`, `TOOLTIP`, `POPOVER`, `SEARCH`, `COMBOBOX`, `TIMELINE`, `GRAPH` and `DROP_ZONE`; `QUERY_PARAM` (`"query"`); the event
name `SHOW` (`pv:show`) and `PAGE_PARAM` (`"page"`); `STYLES` (all the styles of the components,
always served) and `PROSE`. The literal types of arguments are also exported: `Method`, `ButtonSize`,
`Tone`, `Variant`, `Heading`, `Align`, `Gap`, `Justify`, `Layout`, `LayoutElement`, `Anchor`,
`Side`, `PageWidth`, `SplitPosition`, `TitleHeading`, `Size`, `HeadingSize`,
`TextTone`, `TextWeight`, `TextType`, `InputMode`, `InputType`, `FormMethod`, `EditMethod`,
`ActionsAlign`, `ImageRatio`, `ImageFit`, `IconName`, `SheetSide`,
`SortOrder`, `StepState`, `WaterfallSpan`, `WaterfallMark`, `WaterfallRunning`, `GraphDirection`, `GraphLine`, `GraphStatus`, `GraphLegendItem`, `GraphViewport`, `BadgeTone`, `Separator`, `MenuVariant`, `TooltipPlacement` and `Orientation`. Application code seldom needs them.
