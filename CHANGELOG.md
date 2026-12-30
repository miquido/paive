# Changelog

## 0.9.0

Declared screens, fragments and actions, dialogs opened by the server, upload progress and a word
about an upload or a chat message which was lost, a calendar, and the final design of forms, chat,
charts and data. Changes which need work in an application are marked **Breaking** under Changed.

### Added

- Declared handlers: `@screen(path)` (a page), `@fragment(path)` (what a page asks for with `GET`: a
    part of it, a stream, a file) and `@action(path, method="post")` (a change; `"put"`, `"patch"`
    and `"delete"` too) make an async function a `ScreenHandler`, `FragmentHandler` or
    `ActionHandler`. Its parameters are the address: those the path names (`"/tasks/{task_id}"`) are
    read from it, the others from the query, a `State` parameter as the query read by `bind_form`,
    with the types and the rules of a form; a value which does not fit is a `404`.
    `handler.at(task_id=7, tab="history")` is its address, checked by the type checker, wherever
    paive takes one, and so is the handler itself when nothing has to be given.
    `declared(*sources)` makes the routes of the handlers of modules, and of single handlers, for
    `routes=` or a `Mount`, beside plain `Route`s.
- `Handler`, and so `Address`, includes the declared handlers. `update(navigate=)` takes a declared
    screen, and refuses a fragment or an action, and so do the `push_url` of a `NavTab` and
    `push_url=True` of an `Action`, as a reload would not show the page.
- `@screen(path, parent=other_screen)`: the screen a screen is below. What the address of the parent
    cannot do without is given by the parameters of the child of the same names, checked at the
    declaration.
- `ui.back_link(label=None, *, href=None)`: a link with a chevron pointing back, for
    `ui.header_bar(leading=)`, to the parent of the declared screen being served or to `href`. New
    text: `Texts.back_link_label` (`Back`).
- `Submitted[F]`, the form of a declared action, its first parameter: `@action(path, limit=65_536)`
    on `async def save(submitted: Submitted[TaskForm], ...)`. It has the `values` as sent, the
    `files` and the `result`, the `TaskForm` or the `FormErrors` of `bind_form`, whose `strip` and
    `messages` `action` takes too, `messages` also as a function called for each form (for the
    language of the request). `limit`, the most bytes of the body, is required with it; a larger
    body is a `413`, one which is no form a `400`. It is refused with `method="delete"`, whose
    fields htmx sends in the query.
- `refused=` of `@screen`, `@fragment` and `@action`: an async function given the `HTTPException` of
    a request refused before the function is called - the `404` of the address, the `413` and the
    `400` of the form -, which returns the answer, or `None` for the standard page or toast. An
    upload which is too large can be told beside its field.
- The [Screens](https://miquido.github.io/paive/screens/) guide, and a recipe for testing declared
    handlers. The quick start is written with them.
- `Open(dialog=...)` and `Close(target=...)` (exported by `paive`), changes of `update`: an answer
    opens a dialog which the page does not hold - what `ui.dialog`, `ui.sheet` or
    `ui.confirm_dialog` writes - and closes one, beside its other changes. An opened dialog replaces
    one of its id, gives the focus back and leaves the page once it is closed. The answer of
    `update` to a request of such a dialog is placed also when the dialog was closed meanwhile.
- The files of a `ui.drop_zone` and the chips of a `ui.chat_composer` show how much of their request
    was sent: the bar, now a `progressbar`, fills with it, the same for every file of the request.
    Once all of it was sent they say so until the server answers, over the running stripe. New
    texts: `Texts.drop_zone_processing` (`Processing`) and `Texts.drop_zone_progress_label`
    (`Upload of {name}`), the name of the bar.
- `ui.date_field(picker="calendar")`: a calendar drawn by paive in place of the browser's picker,
    with the look and the language of the application, and `ui.datetime_field(picker="calendar")` for
    its date; `Control(picker="calendar")` is the same for a `date` or a `datetime` of
    `ui.fields_of` and `ui.model_form`. The input stays a date input, and the browser's
    picker stays on touch, in Firefox and without the client script. New: `Texts.calendar` (a
    `CalendarText` of `paive.components`: the names of the months and weekdays and the words of the
    buttons) and `Formats.week_start` (`"monday"`).
- `value` of `ui.datetime_field` takes the submitted values as well (`Submitted.values`, what
    `read_form` answers), so a refused form shows a date without its time as it was typed. New
    texts: `Texts.datetime_field_date_label` (`{label}: date`) and `datetime_field_time_label`
    (`{label}: time`), the names of its inputs, and `BindingText.missing_date` (`Enter the date
    too`) and `missing_time` (`Enter the time too`).
- `ui.password_field(label, *, name, ...)`: a password input with a button which reveals what was
    typed, hidden again when the form is sent or reset; without the client script it is a plain
    password input. It takes `autofocus` and `placeholder` as `ui.field` does. New texts:
    `Texts.password_field_reveal_label` (`Show {label}`) and `password_field_hide_label`
    (`Hide {label}`).
- `counter` of `ui.field` and `ui.text_area`: the characters typed and the most the server takes
    (`62 / 280`), counted as a `Length` of `bind_form` counts them. Nothing is cut; a screen reader
    is told once as the limit nears and once as it is passed. `Control(counter=True)` shows it in
    `ui.fields_of` and `ui.model_form`, against the `max` of the `Length`. New texts:
    `Texts.field_counter_text` (`{count} / {limit}`), `Texts.field_counter_left_text` (`Characters
    left: {count}`) and `Texts.field_counter_over_text` (`Characters over the limit: {count}`).
- `ui.filter_button(label, *, name, options, value=None, id=None, disabled=False, any_text=None,
    clear_label=None)`, a filter of `ui.filters` drawn as a button: its name and a chevron, or
    `name: value` and a button which clears it with one request. It is a native `select`, whose
    value is sent as that of any select, a cleared one blank, and it follows the choice without an
    answer of the server. `ui.filters` with one in it writes a button which clears them all, shown
    while one is applied (`clear_label=`). New texts: `Texts.filter_button_any_text` (`Any`),
    `Texts.filter_button_clear_label` (`Clear {label} filter`) and `Texts.filters_clear_label`
    (`Clear all`).
- `min_label` and `max_label` of `ui.slider`: texts at the ends of the track.
- `count` on `Tab`, `LazyTab` and `NavTab`: the number of items behind the tab, shown as a badge
    after its label, in the colours of the accent on the chosen tab, and read as a part of its name.
- `show_share=` of `ui.bar_chart`: the tip of a bar adds its share of the total (`share_head` of
    `ChartText`), for values which are parts of a whole. A negative value is then a `MarkupError`.
- `labels` of `ChartPending`: the names of the bars to come, written beside the grey bars of a
    `ui.bar_chart`. The other charts take `labels` of their own and refuse these.
- `ui.code(text)`: a short piece of code in running text, with the look of a span of code of
    `ui.markdown`.
- `ui.kbd(keys)`: keys to press, in the `aria-keyshortcuts` syntax (`Control+K Meta+K`), each drawn
    as a small key.
- `ui.visually_hidden(*content)`: a `span` only assistive technology reads.
- `disabled` of `ui.download_button`: a disabled button in place of the link, without the address.
- The token `--pv-ok-soft-text`, the text of a success, beside `--pv-bad-soft-text`, now the text of
    every error.
- `htmx.style(when=)` takes the pseudo-elements `::-webkit-calendar-picker-indicator` and
    `::-webkit-search-cancel-button`, the button which clears a search.

### Changed

- **Breaking:** a request which carries files chosen in a `ui.drop_zone` or a `ui.chat_composer` is
    sent by an `XMLHttpRequest`, as `fetch` does not tell how much was sent: a `window.fetch` which
    the application replaced does not see it. To keep such a request on a `fetch` of your own, set
    `ctx.fetch` in a listener of `htmx:config:request`. One with an `hx_config` option only `fetch`
    has, or to another origin, is sent as before. A proxy which buffers the body of a request makes
    the measure run ahead of the server.
- **Breaking:** an event stream of your own which answers a `ui.chat_composer`, not written by
    `event_stream_response`, has to end with the event `STREAM_END` (`pv:end`), or it is taken for a
    broken one: the composer may say the answer was not received. Send that event last.
- **Breaking:** `ui.chat_message`, `ui.chat_step` and `ui.chat_notice` show an entry of today by its
    time alone (`14:01`) and an older one by its date and time (`2026-12-12 14:01`), in the time
    zone of the `Formats`, which is not written any more. A test which reads the shown time has to
    follow; the `datetime` of the `time` is unchanged.
- **Breaking:** `ui.fields_of` and `ui.model_form` write the input of a `Sensitive` field with the
    button of `ui.password_field`, which reveals what was typed. Where it must not be revealed, use
    `ui.field(type="password")` in place of that control of `ui.fields_of`.
- **Breaking:** `ui.datetime_field`, also as `ui.fields_of` and `ui.model_form` write it, is two
    inputs under one label, a date and a time, in place of one `datetime-local`. A field `at` is
    sent as `at-date` (`2026-01-31`) and `at-time` (`08:05`):
    - `bind_form`, `Submitted` and a declared handler read them as the one `datetime` `at`, so an
        application which uses these has nothing to do. The one text `at` (`2026-01-31T08:05`) is
        read as before, and `form_values` and the addresses of handlers write it. Code which reads
        `at` from the submitted values has to read the two keys, or the `State`.
    - The id of the field, `pv-at`, is the one of the group of the two, `pv-at-date` and `pv-at-time`
        are the inputs: a script, a style or a test which looks for the input has to follow.
    - Only one of the two filled in is a field error, which says what is missing.
    - `min` and `max` limit the time in the browser only when both are on one day. `Bounds` checks
        the whole moment, as before.
    - Several `ui.datetime_field`s of one name are not read as a `Sequence[datetime]` any more: use
        `ui.value_list(type="datetime-local")`.
    - A `State` with a `datetime` `at` and a field aliased `at-date` or `at-time` is a `TypeError`.
- **Breaking:** `ui.text_diff` has the line numbers and the marks of each text at its own left,
    where they were in the middle, between the texts; a changed line is marked on both sides, and
    the place of a line which one side does not have has no fill. The names and the arguments are
    the same; `change` of `DiffGutter` is the heading of the marks of both sides. Its table has
    other cells: a style or a test of an application which counts or picks them has to follow. A row
    has three cells for each side (number, mark, text), and one cell over all three for a side
    without the line.
- **Breaking:** the marks of the accent - a ticked checkbox, radio and switch, a slider, the bar of
    a progress and of an upload, the line under the selected tab, the bar of the current row of a
    list - are `--pv-accent` in the light theme, the purple of the primary button, and
    `--pv-accent-hover` under the pointer. So are the bars and the mark of the current row of
    `ui.waterfall` and the mark of the current row of `ui.table`; the dark theme has
    `--pv-accent-fg` for these. An application which overrides only `--pv-accent-fg` has to override
    `--pv-accent` and `--pv-accent-hover` too, with a `--pv-accent` of 3:1 or more on the light
    surfaces.
- **Breaking:** the texts of a success and of an error (a badge, a message, the error of a field)
    are `--pv-ok-soft-text` and `--pv-bad-soft-text`, no longer mixed from `--pv-ok` and `--pv-bad`:
    an application which overrides those has to override these as well.
- **Breaking:** in the dark scheme `ui.code_block`, `ui.json_block`, `ui.json_view`,
    `ui.copy_value`, the details of a row of `ui.waterfall` and the canvas of a `ui.graph` with a
    `viewport` are lighter than a card (`--pv-surface-2`) and no longer nearly black. The light
    scheme is as it was. 0.8.0 had `--pv-bg` for these in both schemes: an application which
    overrides the dark `--pv-bg` or `--pv-surface-2` has to set the dark `--pv-surface-2`, the fill
    of the fields too, to a ground which suits these panels as well. In a chat bubble `ui.json_view`
    and `ui.copy_value` stand on `--pv-surface`, as code does.
- `ui.nav_list` and `ui.nav_tabs` without `current=` mark, on a page of a declared screen, the item
    which leads to the screen, else to its nearest ancestor; anywhere else none, as before.
    `current` of `ui.nav_tabs` is optional for it. `current=` of both tells the addresses of a
    declared handler apart by a parameter of its own which is named as the one of the language and
    has its value.
- A `ui.drop_zone` has its label above the box, and in it an icon, the invitation and the hint; the
    whole box opens the dialog of the files. The default of `Texts.drop_zone_prompt` is `Drop files
    here or {browse}`, where `{browse}` is `Texts.drop_zone_browse_text` (`browse`), drawn as a
    link. While files are held over the zone `drop_text`, by default `Texts.drop_zone_drop_text`
    (`Drop to upload`), takes the place of the prompt. Beside a prompt of your own that default is
    not shown: word that text too.
- A `ui.drop_zone` takes no other file while a request with its files is in flight: its input is
    `aria-disabled` and the zone has the look of a disabled one. An attempt to add one is told by
    `Texts.drop_zone_busy` (`Files can be added once the upload has ended.`). A file added meanwhile
    used to be shown as sent, though the request did not carry it.
- The limit of time of a request which carries files chosen in a `ui.drop_zone` or a
    `ui.chat_composer` (`timeout` of `hx_config`, else `defaultTimeout`) starts again whenever more
    of it was sent, so it ends an upload which stands still and not one which takes long. A request
    sent by `fetch` has the one limit as before.
- `event_stream_response` writes an empty comment (`:`) before the first message, so the page knows
    at once that the stream is open.
- A failed message of a `ui.chat_composer` comes back whole or not at all: once anything was typed
    or attached meanwhile, neither its text nor its files are put back. Its files used to be held
    beside the new text, and were sent with it.
- The chat has the look of the final design: a file held in the composer has a file icon, an empty
    log one star, Stop a smaller square; code in an open `ui.chat_step` is 12/18 in the full colour
    of a text, and the rail of a waiting step and the star are lighter in the dark scheme.
- A combobox and a multi-select have the chevron of a `ui.select`, and the fields of a date and a
    time a calendar or a clock where the browser drew its own; a search shows the button which
    clears it whenever it has a text. The empty option of a `ui.select` is drawn as a placeholder.
- The text typed in a `ui.combobox` or a `ui.multi_select` is bold in the options which hold it.
- The list of a `ui.multi_select` shows a checkbox before each option and stays open while options
    are picked, by a click or by Enter; the chosen ones stay in it, checked, and picking one again
    takes the choice back. Escape, Tab and a click elsewhere close it. It used to close at each
    choice and to leave out the chosen ones.
- The hint and the error of a checkbox and a switch stand under the label, the list of
    `ui.error_summary` has no bullets, and the current row of a `ui.list_view` keeps the weight of
    its text.
- `ui.tabs` and `ui.nav_tabs` stay on one line: where the tabs do not fit the list scrolls sideways,
    with the chosen tab in view.
- The legend of `ui.grouped_bar_chart` and `ui.line_chart` is a row over the plot, which takes the
    whole width; it stood beside the plot. The tip of a line chart is below the plot. The tip of a
    bar of one series has the value beside its head, as the tip of a slice has.
- `ui.json_view` shows its keys without quotes. A selection which is copied still has them.
- A table of `ui.markdown` is as wide as its content.
- The legend of a `ui.graph` with a `viewport` is below the frame of the graph; it stood inside it.
- `ui.form_actions` in a `ui.form` stands 24px below the last field (was 16px). A `sticky` one is
    where it was.
- The ring of a button which waits for its answer is 14px (was 16px); the button keeps its width.
- The bars of a `ui.waterfall` have both ends rounded, the name of a row stands 4px further from its
    chevron, and a pressed row is lighter.
- The shortcut shown by a `ui.menu` entry is written as `kbd` elements, one for each key. Its look
    is unchanged.

### Fixed

- An `Endpoint` whose path parameters make a path which a browser takes elsewhere is refused: one
    which starts with `//` (`Endpoint(files, rest="/other.example")` of `/{rest:path}` led to
    another site), or has a segment `.` or `..`. A value a user gave could lead the browser away.
- So is one whose values the route splits otherwise (`kind="tar.gz"` of `/{name}.{kind}`), which led
    to another page of the application or to none.
- A form of a dialog which the server refused after the reader had closed the dialog seemed saved:
    nothing was shown. The dialog now opens again, with the form as the answer places it, whether
    the page wrote the dialog or `Open` opened it.
- A toast is shown above an open modal dialog and can be used there: it was dimmed, under the
    backdrop and out of reach. It goes on after the dialog closed, with the time it had left, and a
    toast sent with a `Close` or an `Open` is placed so that it is announced once. The page script
    holds the toast region in the topmost dialog meanwhile, and at the end of the `body` afterwards.
    In a `ui.sheet` the toasts are at the top, off its close button and the buttons at its end.
- The button of a popover or a menu says it is closed (`aria-expanded`) also when a modal dialog
    closed it, which Safari does not tell of.
- An upload of a `ui.drop_zone` which got no answer (the network failed, its time ran out, the
    browser stopped it) was not told. The error of the zone now says so until its files are sent
    again or changed: `Texts.drop_zone_not_sent` (`The files were not sent. Try again.`). An answer
    which broke off has a text of its own, as the server may have taken the files:
    `Texts.drop_zone_not_received` (`The answer was not received. Check whether the files were
    saved.`).
- A message of a `ui.chat_composer` whose answer began and broke off, or whose time ran out while it
    was read, was gone without a word. It is given back with its files, and the composer says so, as
    the server may have taken it: `Texts.chat_composer_not_received_text` (`The answer was not
    received. Check whether the message was sent.`). An answer which is an event stream says the
    same when it broke off before anything but the reader's own message was shown; the composer then
    stays empty if that message is in the log.
- A long file name no longer makes a `ui.chat_composer` wider than a phone, which moved Send off the
    screen, nor a message of a `ui.chat_log` wider than the log: it is cut short.
- A `ui.chat_step` whose words wrap keeps its height in a full log: the next entry lay over it.
- A `ui.chat_message` with a status and no content (`ui.markdown("")` included) shows the status
    alone: it had an empty bubble.
- A button in a `ui.chat_log` (Approve, Reject, Retry) pressed while a reply streams gets its click:
    the log no longer scrolls to its end under a pressed pointer, and catches up at the release,
    unless the reader scrolled up meanwhile.
- `bind_form`, `form_values`, `ui.fields_of` and `ui.model_form` take a union of enumerations and
    `Literal`s (`Status | Literal["all"]`, optional or in a `Sequence` or `Set` too) as the choices
    of each, in their order. Such a field was refused as one no form can hold.
- A checkbox, a radio and a switch have one focus ring; the browser drew its own beside it.
- `ui.date_field` and the other fields of a date and a time show the focus in Safari.
- A choice of a `ui.multi_select` longer than the box wraps in its chip; it ran out of it.
- The icon of the error of a field and of `ui.error_summary` is drawn in forced colours.
- `ui.progress` keeps its fill in forced colours (the high contrast of the system), where the bar
    was empty at any value, and its track has an outline there, and so has the one of `ui.meter`.
- A `ui.waterfall` lines the description of a span with an icon up with its name (it stood up to 3px
    off), and centres the times of the scale on their gridlines (the inner ones were up to 11px
    off).
- A chart whose data is on the way (`ChartPending`) is no longer dimmed as a busy area, which left
    its title and its bars hard to see. The `labels` it was given are written.
- The values at the bars of a chart keep their contrast while another bar is hovered: only the bars
    fade. The tip of a horizontal bar stands beside it and covers no other bar.
- `ui.line_chart` always labels its last point, and the label of its first point is no longer cut
    off at the left.
- A long label of a button without a place to break no longer widens a phone page: on a narrow
    screen the label wraps, but not in a `ui.table`, which scrolls. In a `ui.hstack` a button is at
    least as wide as its longest word, and a `ui.icon_button` keeps its size beside a long text.
- A date, a time, a month or a week in `ui.filters` could not be applied by itself: neither leaving
    it nor Enter sent anything. It now sends once it was changed and left, or on Enter, and so does
    a `ui.datetime_field`, whose half alone is sent blank.
- A field with a `validate_endpoint` which was checked counts as an unsaved change still, and a
    reset of the form (`reset=True` after a success too) empties it: the value which was checked
    became what the form goes back to. An answer which comes after a reset no longer undoes it.
- A touch of an option of a `ui.combobox` or a `ui.multi_select` chooses it in WebKit on Linux too,
    which sent no click for it.
- The details of a row of `ui.waterfall` are indented on the right side of a right-to-left page.
- The control which shows the data of a chart has the focus ring of the other controls.
- A long title of a chart, or name in its legend, without a place to break no longer widens the
    page.
- A row of `ui.json_view` has its hover and its focus ring over the whole width of the view.

## 0.8.0

Restyle to revision 3 of the design: the fields, the tabs, the waterfall and the graph, the chat, the
code and data views and the charts. Changes of the look which applications notice are marked
**Breaking** under Changed.

### Added

- `autofocus=` on `ui.chat_composer` (default `False`): the text area takes the focus when the page
    opens or the composer is swapped in, as the `autofocus` of a field does.
- `WaterfallMark(label=, at=)` (exported by `paive.components`) and `Texts.waterfall_running`,
    `waterfall_events_text`, `waterfall_events_spoken_text` (`Events: {events}`) and
    `waterfall_mark_text`: the events of a waterfall span are named. They are said after the row to
    assistive technology in the words of `waterfall_events_spoken_text`, shown as a tip on hover and focus of the row
    and listed at the end of its details (a row with marks and no `detail` opens to the list).
    A warning or error row draws an icon before its description in the readable colour of the tone.
- `GraphNode(status=, description=, line=)`: a status badge (`GraphStatus(text, tone)`) and one muted
    line under the title of a node, and a dashed edge for a skipped node; `ui.graph(legend=)` with
    `GraphLegendItem(label, tone, line)`: a legend under the graph of the styles of link in use. New
    text: `Texts.graph_legend_label` (`Legend`).
- `GraphNode(action=)` and `ui.graph(current=)`: a node with an `Action` is picked by the button of
    its title, which sends it (reached by Tab in the order of the ranks; a click elsewhere in the node
    goes to it, except on a control of the node or at the end of a text selection), with the focus ring
    round the node; the handler answers with the graph again with `current` set to the key of the
    node, whose button is `aria-current="true"` and which gets a 2px edge in the accent without
    moving. A `current` node without an action is `aria-current` itself; a `current` which names no
    node is a `MarkupError`. With an `id` the button has the id `-select-<id>-<key>` and is described
    by the status and the meta line of its node (`-status-<id>-<key>`, `-meta-<id>-<key>`); the
    group of a node with an action has no name, as the button says the label. A graph with a
    viewport is never fitted below the step at which each node with an action is 24 by 24 pixels.
    The toolbar of a `GraphViewport` has a row of its own above the view, before it in the order of
    Tab, so it never covers a node.
- `"accent"` is a badge tone, on `ui.badge` and `GraphStatus` (`BadgeTone`, a `Tone` or `"accent"`).
- The token `--pv-message-own`: the fill of an own (outgoing) chat message, `#ecebff` in light and
    `rgb(85 36 223 / 0.3)` in dark. `chat_message` draws outgoing bubbles in it.
- `size=` on `ui.tabs` and `ui.nav_tabs`: `"small"` tabs are 26px high with 12px text, for toolbars of
    a card; `"medium"` (the default) is unchanged.
- Charts: `description=` on `bar_chart`, `grouped_bar_chart`, `line_chart` and `donut_chart`, a muted
    line under the title (the period, the unit; the `summary` still describes the drawing);
    `size="small"` on `sparkline` (64 by 20px, `"medium"` is the 96 by 28px it was);
    `center_description=` on `donut_chart`, a second muted line under the value in the hole (a
    `MarkupError` with `center=""`); the net total of each stack above a stacked `grouped_bar_chart`
    when its columns are few; the name of each line at its end in `line_chart`, when the ends are
    far enough apart, else the legend alone. `ChartPending(text=None)` (exported from
    `paive.components`), as the `data` of `bar_chart` and `donut_chart` and the `series` of
    `grouped_bar_chart` and `line_chart`: grey placeholder bars (a grey ring) with no values and
    no table, `aria-busy`, announced by the text or `loading` of `ChartText` (`Loading`, a new
    field).

- Charts show their values on hover and from the keyboard (with the client script): the bar, stack
    or slice under the pointer stays and the others fade to 35%, a line chart draws a dashed
    crosshair with a marker of each line at the nearest point, and one tip, filled from the row of
    the data table, gives the values there - for the lines above the plot, on the side of the
    crosshair towards the middle, off the legend - and a tap shows it as well. The script makes the
    drawing one tab stop, a `group` named by the title (without the script it takes no focus): the
    arrow keys (left and up back, right and down on), `Home` and `End` move between the marks, a
    polite live region says the values (only the last of a held key), Escape hides the tip until
    the pointer reaches another mark or leaves the chart. Off its mark the tip stays for 300 ms,
    and while the pointer is on it, so the pointer can reach it; a morph of the chart keeps what it
    shows. New text: `ChartText.key_hint` (`Arrow keys move between the values.`), the description
    of the drawing.

- `ui.copy_value(value, *, label=None, copied_label=None, id=None)`: an ID or a key in monospace with
    an icon button beside it which copies it. New texts: `Texts.copy_value_label` (`Copy {value}`).
- `Texts.json_view_keys`, `json_view_one_key`, `json_view_items` and `json_view_one_item`: the size
    of an object or an array of `json_view` in words.
- `retry=` on `ui.chat_message`: an `Action` sent by a small ghost Retry button after the status
    (`Texts.chat_message_retry_label`, "Retry"), named with the start of the message (its first
    words, about 40 characters); the handler answers with `update` of the message. A message with
    `retry` needs an `id`, else a `MarkupError` (unless it is the root of a view), and cannot be
    pending (`ChatPending`, a `MarkupError`).
- `ChatApproval(prompt=, approve=, reject=, approve_label=None, reject_label=None, text=None)`, a
    status of `ui.chat_step` only: the step waits for the reader, written open with an accent rail,
    the status "Waiting for you" after a clock icon (`Texts.chat_step_waiting_text`) and a panel of
    the question with Reject (secondary) and Approve (primary) small buttons
    (`Texts.chat_step_reject_label`, `Texts.chat_step_approve_label`). It needs an `id`; the
    handlers answer with `update` of the step, a `ChatStatus` saying who decided, and refuse a
    second decision; while the request of one button runs the other sends nothing. The client script
    keeps such a step open when a stream morphs a step into it, and gives the focus to the summary
    of the step which replaced it after the choice.
- A pending `ui.chat_message` (`ChatPending`) with content ends its bubble with a 2px caret, after
    its text or its last paragraph, list item, heading or block of code.
- The status of a `ui.chat_message` or `ui.chat_step` and a `ui.chat_notice` of a tone other than
    `info` show the icon of the tone before the text (also the Stopped and Interrupted ends of a
    pending item); the time of a notice follows its text after a dot, in the muted plain look.
- `ui.chat_closed(text, *, id=None)`: the line which stands in place of the composer of a
    conversation which takes no more messages, a lock icon and the reason (required, not blank).
- `ui.chat_earlier(*, endpoint, loading=None)`: the first item of a `chat_log`, which asks for the
    earlier messages when it is scrolled into view and is replaced by them (and by another
    `chat_earlier` while more remain); a load which failed is asked again the next time it is
    scrolled into view. The log is `aria-busy` meanwhile and what the reader sees stays in place;
    the earlier messages are not read out as they go in.
    New texts: `Texts.chat_earlier_loading` (`Loading earlier messages`) and
    `Texts.chat_earlier_failed` (`Couldn't load earlier messages. Scroll up to retry.`), which the
    item says after a load which failed, until the next one begins.
- `chat_log(empty=)` with `ChatEmpty(title, description=None)` (exported by `paive.components`):
    what an empty log shows, a centred spark, a title and a muted line, gone as soon as the log
    holds an item. The spark glints once each time it appears, never under reduced motion.
- A `chat_log` tells of the messages which arrive while the reader is scrolled up with a floating
    button at its bottom (`Texts.chat_log_new_text`, `New messages: {count}`), which scrolls to
    the end; it goes when the end is reached. It counts the messages added at the end, is not read
    out as a message, and a message the reader sends takes the log to its end first.
- The chat composer keeps the files of a message on their way as chips marked `Uploading` with a
    bar (`Texts.drop_zone_uploading`) and a button which cancels the whole message
    (`Texts.drop_zone_cancel_label`) and gives its text and files back; it takes no other file
    meanwhile. A refused file is a chip with a red edge, the error icon and one word of its cause
    (`Texts.chat_composer_wrong_type`, `chat_composer_too_large`, `chat_composer_too_many`: `Not
    supported`, `Too large`, `Too many`); the reason in full is the error under the field.
- The chat composer says a message which got no answer at all (the connection failed) was not sent:
    `Texts.chat_composer_not_sent_text` in the error under the field, with the text given back.
- The chat composer tells the keys under the field while it holds a message
    (`Texts.chat_composer_keys_text`, `Enter sends, Shift+Enter adds a line`), in place of its
    `hint`.
- The icon `"arrow-down"`.
- `Texts.meter_warning_text` (`warning`) and `Texts.meter_error_text` (`critical`): what a `meter` says
    of a value in a bad region (see Changed).

### Changed

- **Breaking:** `ui.json_view` writes the size of an object or array in words (`{ 4 keys }`,
    `[ 3 items ]`, was `{4}` and `[3]`) and mutes the colon of a key, which stays in its text.
    `max_items` now means the members listed before the fold: the others are behind a closed
    `<details>` whose summary is the `more` link with a chevron of its state (no script); the folds
    of the whole value hold a thousand rows together, at every depth, and the members beyond them are counted as plain text; `Texts.json_view_more` is `{count} more` (was `… {count} more`).
- The copy button of `ui.code_block(copy=True)` has the copy icon, as `ui.copy_button` has, and the
    "Copied" status of the copy buttons clears after 2 seconds (was 3).
- **Breaking:** `WaterfallSpan.marks` is a `Sequence[WaterfallMark]`, not a `Sequence[float]`.
    Migrate `marks=[1.2]` to `marks=[WaterfallMark(label="retry", at=1.2)]`.
- The waterfall writes a running span's duration with the muted word `Texts.waterfall_running`
    (`250 ms · running`) in place of an ellipsis, in a duration column of up to 9rem (was 7rem); under
    640px the text of the description of a row leaves it, and is the first line of the details of a
    row with inline details, or for assistive technology only; the icon of a warning or an error
    stays in the row. The bar of a running span fades out over its last 24px (was closed by a
    dashed tick), as steps which lie one over another, so no seam shows at a fractional pixel; every
    span starts with a tick, so a running one shorter than its fade keeps its start whole. Under
    640px the name moves a quarter of what it does elsewhere per level, up to 4 levels, and a
    description without an icon takes no room of the row.
- **Breaking:** the default words of a pending chat item: `Texts.typing_text` is "Writing…" (was
    "Typing…") and `Texts.chat_step_pending_text` is "Working…" (was "In progress…"); an
    application which shows the old words sets them in its `Texts`.
- Markdown and code inside a chat bubble: inline code and blocks of code stand on `--pv-surface`
    (4px and 8px corners), a block in Fira Code 12/18 wraps and never scrolls sideways, lists indent
    20px and paragraphs stand 8px apart.
- **Breaking:** the chart palette `--pv-chart-1` to `--pv-chart-6` is new, in a fixed order and
    without red (left for errors): light `#5524df`, `#f79009`, `#0c66cc`, `#a498fe`, `#166534`,
    `#4da0ff`; dark `#8469fb`, `#f79009`, `#0c66cc`, `#a498fe`, `#17a34a`, `#4da0ff`. Every chart
    changes colour. In the light scheme only the first, third and fifth reach 3:1 against the page
    and the surface (the promise and its test are narrowed to them; in dark all six do), and
    neighbours are no longer kept apart by luminance in the dark scheme: charts name every series
    in text (a legend, the data table) and part segments and slices by a gap.
- **Breaking:** the charts are redrawn: text 18px at 520px and 10px at 300px (was 17px and
    10px), horizontal bars 16 thick in rows of 34 (vertical ones at most 56 wide) with a 4px
    radius at the data end, a 2px gap between segments, bars and slices instead of
    dashed outlines (kept under forced colors), gridlines on the value axis only, no baseline,
    lines 2px with markers ringed by the surface, an area at 8%, a donut 12.5rem wide (was 14rem)
    with a ring 20 thick and no percentage on its slices (the legend gives value and share), a sparkline 28px high with a dot
    at its last point, and a "show data" summary drawn as a small ghost button with a chevron.
- **Breaking:** `line_chart(markers=None)` draws markers at the first and the last point of a line
    (was: at every point up to 12 points, else none); `markers=False` draws none but the one of the
    hovered point. The lines are `<polyline>`s (were `<path>`s), and bars, segments, slices and
    lines lose their `<title>` (the native hover text), which the tip of the values replaces.
- A chart with no data keeps its plot (the gridlines without numbers, and the labels of the
    categories where it has them) and says its `empty` text in the middle of it, in a muted line,
    where it was a line of text in place of the chart; a donut is a grey ring with the text in its
    hole.
- **Breaking:** the focus bar of every field box (text fields and areas, the typed inputs, select,
    multi-select, combobox, search, value list, the editors) is now drawn as a 2px bar at the very
    bottom of the field, clipped by its corners, which grows from the centre on focus (200ms) and
    hides on blur (50ms), with no motion under reduced motion; the error bar is drawn the same way,
    in `--pv-focus-danger` everywhere (the multi-select drew it in `--pv-bad`). The states of a
    field set `background-color`, so a `Styles` of an application which sets the `background`
    shorthand on a field hides the bars.
- Tabs are 34px high (were 36px): 8px above and below the label.
- The waterfall: rows 32px high in a grid of name, track and duration, a 12px bar with 2px
    corners on gridlines at a quarter, half and three quarters, info bars in `--pv-accent-fg`,
    marks as lines of the surface, the current row with the accent tint and a 3px bar, details on
    the page ground.
- The graph: the canvas of a viewport on the page ground with 12px corners and no visible border,
    nodes 13rem (208px) wide, dashed links 4 4, zoom buttons 28px. While a node is hovered or
    focused, the nodes and the labels which do not touch it fade to 85% (was 35% and 20%), so their
    text keeps 4.5:1, the labels muted; the strokes still fade to 20%.
- The arrows of `ui.graph` are routed as the design draws them: out of the far edge of a node and
    into the near edge of the next, along the ranks, with one step across between two ranks and
    8px rounded corners (they were curves), an 8 by 8 arrowhead (was 9 by 9) with its tip on the
    edge of the node, and the label on a straight part. A link back to an earlier node leaves and
    enters by a side and runs round the nodes between. The links at one edge of a node are 40px
    apart where it has room (they were spread over the middle of it), and links between the same
    two nodes run side by side instead of bowing apart.
- The chat: bubbles with no visible border, 12px corners but the one at the author's side, the own
    one in `--pv-message-own`, the incoming one in `--pv-surface-2`, at most 520px or 85% of the
    log wide; the author's name at weight 500; steps as rows with a 2px rail, a hover fill and the
    focus ring inside; notices between two lines; smaller typing dots in a wave; the composer
    without attachments in one row with a 40px field and a Send button 40 high and at least 88
    wide.
- **Breaking:** the chat composer is one row at most 720px wide: the field (on `--pv-surface-2`,
    with the focus and error bars of the fields) holds the attach button and the chips of the files,
    and Send, 40 by at least 88, stands beside it at the bottom of the row. Its `label` names the
    field for assistive technology only (no longer shown). Send is never disabled: secondary while
    the field holds no message, primary as soon as it does; Send and Stop show icons. A blank
    message (no text, no file) is no longer sent at all: the client script cancels it, so a
    handler no longer sees one (it still refuses one sent without the script). The keys are told
    by the composer itself (see Added): an application which wrote them in its `hint` should drop
    them. The files of a message on their way stay in the composer as chips (were taken out at
    once), and the attach button is disabled until the answer comes.
- The file chips of a `chat_message` start with a file icon and are 32px high with a 1px edge.
- After Retry of a `chat_message`, the focus goes to the message which replaced it (to its Retry
    button when it has one again).
- The code and data views: `code_block`, `json_block` and `json_view` on the page ground with 8px
    corners, `json_view` rows 24px with keys in the accent, numbers in `--pv-warn` and literals
    italic and muted; `text_diff` in a bordered frame with red and green line fills, tinted changed
    words and 22px lines; `markdown` with 8px between blocks, quieter table
    cells, inline code on `--pv-surface-2` and quotes with a 3px rail; the status of `copy_button`
    with a check.
- **Breaking:** a `meter` no longer tells a value in a bad region of its thresholds by the colour of
    its bar alone: the icon of a warning or an error stands before the value, and the value text
    (`aria-valuetext`) ends with a word of `Texts` (`86%, warning`, `95%, critical`).
- A `checkbox` and a `radio`, alone or in a group, draw the red edge of an invalid `switch` while
    they are `aria-invalid`; in the forced-colors mode all three keep the edge of the system.
- The close button of a `toast`, `dialog` and `sheet` and the remove button of a `value_list` show
    their icon at 1rem, the size of an `icon_button`.
- **Breaking:** haiway `~=0.75.1` is required (was `~=0.74.2`), so applications move to haiway
    0.75.1 or a later 0.75 release with paive. paive uses none of the APIs whose breaking changes
    0.75.0 and 0.75.1 bring, and needed no change for it; see the changelog of haiway for the
    migration of an application.

### Fixed

- `ui.columns(layout="even")` kept its two columns on a narrow screen: they now stack below the
    wide breakpoint, as the sidebar layout does.
- The mark of a changed choice (`ui.unsaved_status`) stays the same element when content elsewhere in
    the page is swapped: every swap took each mark out and wrote it again.
- In a right-to-left text the chevrons of `pagination` point back and on, and those of what opens in
    place (`accordion`, `disclosure`, `json_view`, `text_diff`, `waterfall`, the steps of a chat, the
    data of a chart) point to the end while closed and down while open: they were the wrong way.
- A file of 999 950 to 999 999 bytes is written `1 MB`, not `1 000 kB`, by the server and the
    script alike (`chat_message`, `chat_composer`, `drop_zone`).
- `drop_zone`: the files being uploaded keep saying so, with their cancel button, when an answer
    morphs the zone meanwhile, and two zones of one `name` are told apart: only the ones whose files
    the request sends show the upload. Files the browser puts back in it (Back) are listed.
- A file dropped on a `chat_log`, beside the composer, no longer opens in place of the page. What the
    log holds (a drop zone, a file input) still takes one.
- Files pasted into a `chat_composer` are taken when the clipboard writes their names in another
    Unicode form than the files do (`é` as one character or as two).
- A `slider` whose value the browser puts back (Back) shows it in its output and its fill, and a swap
    refills only the sliders which changed.

## 0.7.1

Dependency updates: paive requires haiway 0.74.2.

### Changed

- **Breaking:** haiway `~=0.74.2` is required (was `~=0.74.0`), so applications move to haiway
    0.74.2 or a later 0.74 release with paive. paive needed no change for it. starlette stays
    `~=1.10`; the vendored htmx stays 4.0.2.
- The package is built with `uv_build` 0.14 (`>=0.14.0,<0.15.0`, was 0.13), and the development
    tooling moves to uv 0.14.0 and Node 26.

## 0.7.0

Dependency updates: paive requires haiway 0.74.

### Changed

- **Breaking:** haiway `~=0.74.0` is required (was `~=0.73.0`), so applications move to haiway
    0.74 with paive. paive uses none of the jobs API whose breaking changes 0.74.0 brings, and
    needed no change for it. starlette stays `~=1.10`; the vendored htmx stays 4.0.2.

## 0.6.0

Motion: the components move a little (states, overlays, a busy area), on tokens an application can
tune, and `update` can fade what it changes. Nothing fades in a view update unless the
application sets `Motion` or an `update` gives a `transition`. Breaking changes of the API and of
the look which applications notice are marked **Breaking** under Changed.

### Added

- `update(..., transition=)`: the seconds each change of the answer fades for. What the answer
    places (an element which replaces another, the nodes of an `Append` or a `Prepend`) fades in; an
    element a `Remove` takes out is `inert`, fades out and leaves after it, and the busy mark and
    `changed` of the answer wait for that. `None` or `0` is no fade; the default `"default"` is the
    `transition` of `Motion`. A negative, infinite or not-a-number `transition`, a `bool` and a
    value above 2147483.647 s (the longest a browser timer waits) are a `MarkupError`. The element
    a faded `Remove` takes out trades its id for one of its own, and loses the ids inside it, as its
    fade begins, so a later answer sees it as gone, as after an instant delete: it finds none of
    those ids, a morph does not reuse the element, and the answer to a request of the element
    itself (a `ui.lazy` still loading) places nothing, nor do the later changes of the same
    answer aimed at it or into it; a swap an application cancels leaves it as it was. The fade in
    and out use `--pv-ease`. Nothing moves or waits under `prefers-reduced-motion`.
- `paive.Motion(transition=)`, a `State` of the context like `Branding` and `Texts`: the default
    `transition` of every `update`, off (`None`) unless the application sets it (0.33 matches
    `--pv-duration`); it refuses a `bool` and a value above 2147483.647 s like `update`. Only the
    answers of
    `update` follow it: what `ui.lazy`, "load more", a loaded tab panel and a chat stream place, and
    a morph, never fade.
- `htmx.swap(..., fade="200ms")` and `Swap.fade`: how long what a swap places fades in, or an
    element a `delete` takes out fades out first. Written as the `pvFade:<ms>` modifier of
    `hx-swap`, which the page script reads.
- `htmx.style(..., starting=)`, `define_style(starting=)` and `Rule.starting`: the values a newly
    shown element starts its transitions from (`@starting-style`, keyed as `when=`, `""` for the
    class itself), written after the other rules. With a `transition` an element fades in when it is
    added or opened; the closing of a dialog or a popover animates in Chromium only
    (`allow-discrete`), WebKit closes them at once.
- Motion tokens `--pv-duration-fast` (0.1s), `--pv-duration` (0.33s), `--pv-duration-slow` (0.5s),
    `--pv-ease` (`ease-in-out`), `--pv-ease-enter` and `--pv-ease-exit`. Under
    `prefers-reduced-motion: reduce`
    `Branding.stylesheet()` ends with one block which sets the three durations to `0s`, after every
    override. The tokens cover the motion of the components: state colour changes, the fades of
    overlays, the toast entrance, the width of the side column, the dim of a busy area and the htmx
    indicator. Not covered: the fades of `update`, which take their time from `transition=` or
    `Motion` (leave them unset, or `Motion(transition=None)`); the loaders (the spinner 0.8 s, the
    skeleton 1.4 s, the typing dots and the upload stripe 1.2 s), which each stand still under
    reduced motion by their own rule; and the fade out of a status toast (8 s, a timer), which
    steps instead of fading under reduced motion.
- Design tokens `--pv-radius-sm` (4px), `--pv-radius-md` (8px) and `--pv-radius-full` (999px), which
    with `--pv-radius` and `--pv-radius-lg` are the one scale of corners the components use;
    `--pv-fill-subtle` (a recessed area) and `--pv-backdrop` (behind a modal dialog, a sheet and the
    side drawer). All in `Token` and `TOKENS`.
- Design tokens `--pv-bad-soft-hover` and `--pv-bad-soft-pressed` (the fill of the `subtle-danger`
    button under the pointer and pressed) and `--pv-bad-soft-text` and `--pv-bad-soft-text-pressed`
    (its text at rest and pressed), so an application's `Branding` reaches the hover, pressed and
    dark states of that button and not only its rest fill. Their defaults are the design file's
    colours and keep 4.5:1 on their fills in both schemes. All in `Token` and `TOKENS`.
- `paive.branding.ENTER` (`pv-enter`), the keyframes of a toast fading in: every toast fades in
    over `--pv-duration` (the entrance is listed after the fade, so it shows), and the page script times only the fade out of a status toast, so it writes no
    `style` attribute; under reduced motion that fade keeps its time but ends in one step. The toast
    region and the toast use logical properties, so they sit at the end edge in right-to-left text.
- `MenuAction.icon` and `MenuLink.icon`: an `IconName` drawn before the label, decoration.
- `BulkAction.icon`: an `IconName` drawn before the label of a bulk action button, decoration.
- `ui.confirm_dialog(confirm_icon=)`, an `IconName` before the confirm text, and a × close button in
    the dialog, named by `close_label` (a new keyword, as `ui.dialog` has it; by default
    `Texts.dialog_close_label`).
- The showcase list of tasks exports the selected tasks or one task as CSV (a bulk action and a row
    menu entry, saved with `Download`), duplicates a task from its row menu, and its rows with an
    avatar are 39px tall as on the design's board.

### Changed

- The components move. States (buttons, menu items, tabs, rows, fields and the other controls)
    change colour over `--pv-duration-fast`. A dialog, a sheet, a popover, a menu, the list of a
    combobox, a tooltip and the side drawer fade in over `--pv-duration`, and out on closing where
    the browser animates it (Chromium; WebKit closes them at once). The side column changes its
    width over `--pv-duration-slow`; an accordion stays still.
- **Breaking:** a busy area (an element which carries `aria-busy` while a request runs) dims to 60%
    after 0.2 s, so an answer which comes at once shows nothing. Buttons, form controls, the page
    body and the chat log with its pending reply do not dim; a loader inside it (a `spinner` ring,
    a `progress`, the bar of an upload) stays at full strength, and what is around it dims. Under
    reduced motion it switches without fading after the delay.
- The indeterminate loaders keep moving under `prefers-reduced-motion`, since one which stood still
    looks stuck: the ring of `ui.spinner` and of a busy button, and the dots of `ui.typing` and of a
    pending chat step turn and pulse as before, and the stripe of the upload bar of `ui.drop_zone`
    runs at half speed (2.4 s). The `skeleton` does not pulse then, and nothing else moves. The
    stripe of the bar moves by `translate`, not by a margin, in the direction of the text.
- The wrapper of `ui.menu` is `inline-flex`, aligned to the middle of the line, so its button adds
    no height of a line of text: a table row with a menu button is as tall as one without.
- **Breaking:** a field's `error` replaces its `hint`: with an error only the error is shown and
    named by `aria-describedby`.
- **Breaking:** the dark `--pv-warn` is `#ffbf38` (was `#f79009`).
- **Breaking:** one set of breakpoints, `639.98px`, `899.98px` and `1099.98px` (the layout with
    `collapse="narrow"`, 640 before; the waterfall, 600 before; key values, `40rem` before;
    `split_view`, 900 before, and two columns, 1100 before), so no width falls in two of them.
- **Breaking:** dialogs and sheets have an edge (`--pv-border`) and are as high as the dynamic
    viewport (`dvh`); the danger-subtle colours follow the design; the table cells of `ui.table` are
    centred vertically, aligned to the start and end of the text direction (not left and right), and
    the bar of the current row is on the start side. The label of a menu item does not wrap: the
    panel grows to fit it.
- **Breaking:** the collapsed side column marks the current item of a `ui.nav_list` with a bar on
    the start edge and makes the content of the side which is not an item or a title `inert`, and
    the trailing parts of an item (the controls of a row, a badge) too, so the keyboard does not
    reach what is clipped.
- **Breaking:** the button of `SideCollapse` has one name in both states, `aria-expanded` carrying
    the state: `SideCollapse(label=)` and `Texts.page_side_label` (`"Sidebar"`) replace
    `collapse_label`, `expand_label`, `Texts.page_side_collapse_label` and
    `Texts.page_side_expand_label`. The label is the visible text while the side is expanded and
    the text of the tip while it is collapsed.
- **Breaking:** the components take their corners from the radius scale: `--pv-radius-sm` for small parts (menu
    items, tags, chips), `--pv-radius-md` for panels (popovers, menus, messages) and
    `--pv-radius-full` for pills (badges, switch tracks).
- An error the script of `ui.drop_zone` writes (too many files, too large, a wrong type) replaces
    the hint of the field, as an error the server writes does: the hint is hidden and no longer
    names the input until the error clears.
- The dependencies are unchanged in their floors: haiway `~=0.73.0` (tested with 0.73.1) and
    starlette `~=1.10`; the vendored htmx stays 4.0.2. The bundled fonts are pinned to
    `@fontsource` 5.3.1, whose files are the same as those of 5.3.0.

### Fixed

- A click on a "Remove" button of `ui.drop_zone` was lost when an answer to a request elsewhere on
    the page was swapped between the press and the release of the button: the list of files is now
    left in place when it already shows the files held.

## 0.5.0

A redesign of the look: new design tokens, a 16 px root with 14 px body text, the accent split
into a fill and a foreground, and new icons.

New: `ui.checkbox_set` with `DescribedOption`, `ui.unsaved_status` and `form_actions(sticky=)`,
`ui.avatar_group`, a collapsible page side (`SideCollapse`), a toolbar in `ui.markdown_editor`,
upload rows in `ui.drop_zone`, the `subtle-danger` variant and `button(label, "reset")`, icons on
tabs, shortcuts on menu items, folding breadcrumbs, `empty_state(icon=)` and
`toast(title=, action=)`.

Breaking changes of the API and of the look are marked **Breaking** under Changed.

### Added

- Design tokens `--pv-text-tertiary` (helper text on `--pv-surface`), `--pv-text-disabled`,
    `--pv-icon`, `--pv-accent-fg` (the accent as a text, a ring or a mark), `--pv-accent-hover`,
    `--pv-ok-soft`, `--pv-warn-soft`, `--pv-bad-soft` and `--pv-radius-lg` (12px); the fills of
    buttons `--pv-fill`, `--pv-fill-hover`, `--pv-fill-pressed`, `--pv-fill-ghost-hover`,
    `--pv-fill-ghost-pressed` and `--pv-fill-disabled` (translucent over what is under them);
    `--pv-focus` (the focus ring of every control and the focus bar of a field) and
    `--pv-focus-danger` (the ring of a destructive button); `--pv-bad-fill` (the danger button);
    `--pv-avatar` and `--pv-avatar-soft` (a blue avatar). All in `Token` and `TOKENS`.
- 38 icons of `ui.icon`: `sliders` (the drawing of `settings`, which stays) and 37 drawn after
    Lucide (ISC licence; `database`, `square`, `command` and `code`, derived from Feather, and `list`, after Feather's
    drawing, also MIT; shipped
    as `paive/components/lucide.LICENSE`): `scroll-text`, `brain`,
    `database`, `message-square-code`, `scan-search`, `activity`, `flask`, `shield-check`,
    `app-window`, `code-xml`, `bot`, `workflow`, `route`, `wrench`, `cpu`, `sparkles`, `plug`,
    `key-round`, `play`, `pause`, `square`, `loader-circle`, `history`, `git-branch`, `rotate-ccw`,
    `thumbs-up`, `thumbs-down`, `gauge`, `panel-left-close`, `panel-left-open`, `chevrons-up-down`,
    `command`, `arrow-up-down`, `grip-vertical`, `tag`, `list`, `code`. The package licence is now
    `MIT AND 0BSD AND OFL-1.1 AND ISC`.
- `htmx.style(when=)` accepts the vendor pseudo-elements of a range, a progress bar and a meter,
    a closed list: `::-webkit-slider-thumb`, `::-webkit-slider-runnable-track`,
    `::-moz-range-thumb`, `::-moz-range-track`, `::-moz-range-progress`, `::-webkit-progress-bar`,
    `::-webkit-progress-value`, `::-moz-progress-bar`, `::-webkit-meter-bar`,
    `::-webkit-meter-optimum-value`, `::-webkit-meter-suboptimum-value`,
    `::-webkit-meter-even-less-good-value`. No other vendor pseudo-element is accepted.
- The `subtle-danger` button variant (a `--pv-bad-soft` fill with `--pv-bad` drawn toward
    `--pv-text` as its text - darker in the light scheme, lighter in the dark one - and a
    `--pv-focus-danger` ring), accepted wherever `Variant` is; a `confirm_dialog` with it starts its
    focus on Cancel, as with `danger`.
- `ui.button(label, "reset")`: `action` also takes `"reset"`, a native reset button of its form.
- `icon=` on `Tab`, `LazyTab` and `NavTab`: an icon before the label of the tab.
- `shortcut=` on `MenuAction` and `MenuLink`: a text shown at the end of the entry and written as
    `aria-keyshortcuts` (display only, the library binds no key).
- `ui.breadcrumbs(id=, more_label=)`: with an `id`, more than four items fold the middle ones into
    a menu behind a "more" button, named by `more_label` (`Texts.breadcrumbs_more_label`, "Show
    hidden levels"); without an `id` every item is shown, as before.
- `ui.empty_state(icon=)`: an icon tile above the title.
- `ui.toast(title=, action=)`: a title above the text and an action (a `ui.link`, say) before the
    dismiss button; a toast which fades takes no `action`, as it is gone before a keyboard or
    screen-reader reader can reach it (a `MarkupError`).
- `SideCollapse` (`paive`, `paive.pages`) and `PageSide(collapse=)`: a button at the top of the side
    column collapses it to a 3.5rem strip of icons from 900px, with the label of a collapsed item
    (and the expand label of the button) shown in a tip beside it; the choice is kept in the
    browser's local storage under the key `paive:page-side-collapsed`, for every page of the origin.
    Its words are `collapse_label` and `expand_label`, `Texts.page_side_collapse_label` ("Collapse
    sidebar") and `Texts.page_side_expand_label` ("Expand sidebar") when not given. Without
    `collapse` the side is as before.
- `ui.checkbox_set`: a group of checkboxes under a head box which checks or clears every enabled
    option and shows a mixed state when some are checked, with a count of the checked options. Its
    words are `all_label` and `count_text` (`{checked}`, `{total}`), `Texts.checkbox_set_all_label`
    ("Select all") and `Texts.checkbox_set_count_text` ("{checked} of {total}") when not given;
    `mono` writes the option labels in the monospace font. The head box changes the options before
    its own `change`, so a listener of that event finds them in step.
- `DescribedOption`: an option with a required `description`, a line under its label which
    describes its input (`aria-describedby`), taken only by `ui.checkbox_group`, `ui.radio_group`
    and `ui.checkbox_set`.
- `ui.unsaved_status(text=None, *, form=None, changed_text=None)`: a status which says how many
    controls of its form (the one it is in, or the one whose id is the `Target` `form`) differ from
    the values the page wrote, an empty live region which draws nothing while none do; a changed
    checkbox or radio button gets a dot after its label. A reset empties it, and a successful
    request of the form makes what it sent the new start (also for a `form(reset=True)` edited while
    its request was in flight, which is then not cleared). Its words are `Texts.unsaved_status_text`
    ("Unsaved changes: {count}") and `Texts.unsaved_status_changed_text` ("unsaved change") when not
    given.
- `ui.form_actions(sticky=)`: the row stays at the bottom of what scrolls, on `--pv-surface` with
    a `--pv-border` divider above, as a sticky `header_bar` stays at the top.
    In a `card`, `scroll_area`, `dialog`, `sheet` or the page `main` whose last child is its form,
    the row lies flush with their bottom and side edges (across their padding, pinned past the end
    padding of what scrolls), so nothing scrolls into view below or beside it.
- `ui.avatar_group(*avatars, label, id=None)`: avatars in a row named as a group, overlapping by
    0.5rem, each ringed in `--pv-surface`.
- A toolbar in `ui.markdown_editor` (Bold, Italic, Link, Bulleted list, Code), which edits the
    selection of the text area, keeps the browser's undo and sends an `input` event; its buttons
    are named by the new `bold_label`, `italic_label`, `link_label`, `list_label` and `code_label`,
    `Texts.markdown_editor_bold_label` ("Bold"), `_italic_label` ("Italic"), `_link_label`
    ("Link"), `_list_label` ("Bulleted list") and `_code_label` ("Code") when not given.
- `ui.drop_zone(cancel_label=)`: while a request of its form which sends the files is in flight,
    each file listed shows "Uploading" with an indeterminate bar and a button which cancels the
    request (the files stay held; the button is disabled once the answer arrives);
    `Texts.drop_zone_cancel_label` ("Cancel upload {name}") and `Texts.drop_zone_uploading`
    ("Uploading"). No progress is measured.

### Changed

- **Breaking:** `ui.drop_zone` lists its files below the dashed zone, no longer inside it, as
    `--pv-bg` rows with the size and a bin-icon Remove button; a file the script refuses is listed
    too, on `--pv-bad-soft` with its reason and a button which dismisses the row (the error text of
    the zone stays as before). The chips of `ui.chat_composer` are unchanged.
- **Breaking:** the Write and Preview tabs of `ui.markdown_editor` are drawn as a segmented control;
    its text area is at least 6rem high.
- **Breaking:** `ui.meter` is drawn as `ui.progress` is: a 4px `--pv-border` track with a 2px
    radius, filled by where the value falls (optimum `--pv-ok`, suboptimum `--pv-warn`,
    even-less-good `--pv-bad`); Firefox draws the same track with its own fill colours. The value
    beside the label of a progress bar and a meter is in `--pv-text`, 6px above the bar.
- `NavItem.badge`: a text or a number keeps its quiet box; an element (`ui.badge`, `ui.tag`) is
    placed as it is, without a second box around it.
- **Breaking:** the items of `ui.nav_list` write their label in a `span` marked `data-side-label`,
    their link marked `data-side-item`, and the group titles `data-side-title`; `ui.list_row` marks
    its item `data-side-item` and its title `data-side-label`. A collapsed side hides by these
    marks.
- **Breaking:** new default values of the colour tokens (`--pv-bg`, `--pv-surface`,
    `--pv-surface-2`, `--pv-border`, `--pv-border-strong`, `--pv-text`, `--pv-muted`, `--pv-accent`
    `#5524df`, `--pv-accent-text` (white in dark too), `--pv-accent-soft` (translucent in dark),
    `--pv-ok`, `--pv-warn`, `--pv-bad`); `--pv-shadow` is `none` in both schemes; the panels of
    menus, popovers and the list of a combobox have a radius of `0.5rem` (8px), no longer
    `--pv-radius`. The chart tokens are unchanged.
- **Breaking:** `--pv-size` is `100%` (was `93.75%`), so `1rem` is 16px by default and every size
    in `rem`, the application's own included, grows by about 7%. The text of a page is `0.875rem`
    (14px) on a 20/14 line height, the headings follow a new type scale (h1 24/32, h2 20/28,
    h3 16/24 at weight 500; h4 to h6 14/20 at 600), the main area has new paddings and gap, and the
    side column no border.
- **Breaking:** `--pv-accent` is a fill only (the primary button, the skip link, a done step).
    Links, indicators, the bars of current items, outlines, borders and the `accent-color` of
    checkboxes, switches, sliders and gauges use `--pv-accent-fg`; focus rings use `--pv-focus`. An
    application which overrides only `--pv-accent` keeps the default accent on those: rebrand with
    `--pv-accent`, `--pv-accent-hover`, `--pv-accent-fg`, `--pv-accent-soft` and `--pv-focus` (and
    `--pv-accent-text` where white is not readable on the fill).
- **Breaking:** the contrast promise of the tokens is narrowed to the pairs the design uses (see
    Design tokens in `docs/frontend.md`): `--pv-ok`, `--pv-warn` and `--pv-bad` are readable on
    `--pv-surface`, `--pv-bg` and their own soft token, no longer on `--pv-surface-2` or
    `--pv-accent-soft`; the new `--pv-text-tertiary` is promised on `--pv-surface` only.
- **Breaking:** the sizes of `ui.icon` are fixed: `small`, `medium` and `large` are `1rem`,
    `1.25rem` and `1.5rem` (were `1em`, `1.25em` and `1.5em`, following the text around them), and
    an icon in a line of text is centred on its lowercase letters (`vertical-align: middle`).
- **Breaking:** the chart colours are promised 3:1 against `--pv-bg` and `--pv-surface` only, no
    longer against `--pv-surface-2`; the colours are unchanged.
- **Breaking:** the look of the buttons: the primary button fills with `--pv-accent-hover` under the
    pointer; the secondary button is a `--pv-fill` (hover `--pv-fill-hover`, pressed
    `--pv-fill-pressed`) with `--pv-text` and no visible border; the ghost button has no fill at rest
    and `--pv-fill-ghost-hover` and `--pv-fill-ghost-pressed` under the pointer; the danger button
    fills with `--pv-bad-fill`, writes its label in `--pv-accent-text` and has a `--pv-focus-danger`
    focus ring; a disabled button is flat (`--pv-fill-disabled`, `--pv-text-disabled`, no opacity)
    and does not change under the pointer. No button brightens with a filter any more: the pressed
    primary and the hovered and pressed danger button are darker fills. A button has no visible edge
    on any variant; `medium` is 2rem high and `small` 1.5rem (14/16 and 12/16 text at weight 500),
    an `icon_button` a 2rem or 1.5rem square (was 2.25rem and 2rem), and a button with a request in
    flight shows a spinner ring in place of its icon (before the label when it has none), no longer
    dimmed to 70% opacity. The status text of `copy_button` is 12/16.
- **Breaking:** `ui.badge` and `ui.tag` of the `success`, `warning` and `error` tones sit on their tone's soft
    token (`--pv-ok-soft`, `--pv-warn-soft`, `--pv-bad-soft`), not on `--pv-surface-2`.
- **Breaking:** the look of the fields: a borderless `--pv-surface-2` box 2rem high, with a 2px
    `--pv-focus` bar at the bottom on focus and a `--pv-bad` bar on error; labels, hints and errors
    12/16 (an error shows an icon); checkboxes and radios drawn (a 16px box on a 24px target), the
    switch 40x20, the slider drawn through the range pseudo-elements (a 4px track, a 20px thumb; the
    page script keeps the fill of the track, `--slider-value`, and without it Chromium and WebKit
    draw the track without a fill), a
    chevron icon on the select, form fields 1rem apart, fieldset legends 12/16. The segmented control
    is a track of ghost segments, the chosen one a surface fill at weight 500 (no bar), and a filter
    select looks like a filter button (an accent edge and the value when one is chosen). The combobox
    and the multi-select take the field box with its bars, 2rem options and 1.5rem chips; the drop
    zone is 8rem high with a dashed `--pv-border-strong` edge on `--pv-radius-lg` and its file rows
    are `--pv-bg` tiles; the file input of `file_field` and `drop_zone` is drawn as a secondary
    button with the file name beside it; the error summary is an 8% tint of `--pv-bad-fill`
    without an edge, with the error icon; the JSON editor and the text of the markdown editor sit
    on `--pv-bg`; the selection boxes of a table and the task boxes of `markdown` are the drawn
    checkbox; the submit buttons of a form with a request in flight show the spinner ring instead
    of dimming.
- **Breaking:** the markup of some components changed, for the selectors and tests of
    applications: `ui.select` wraps its `select` in a `div` with the chevron; the group error of
    `checkbox_group`, `radio_group`, `fieldset` and `value_list` follows the options; the close
    button of a dialog and a sheet and the dismiss button of a toast are icon buttons, so
    `close_label`, `dialog_close_label`, `sheet_close_label` and `toast_dismiss_label` are now their
    accessible name and tooltip, no longer a visible text; `ui.stat` writes the label before the
    value; `ui.message` writes its tone icon and wraps the text in a `span`; a tab button carries a
    `data-label`; `ui.markdown_editor` wraps its tabs in one more `div`.
- **Breaking:** the look of the navigation: tabs and `nav_tabs` (muted text, a selected tab at
    weight 500 with a 2px `--pv-accent-fg` indicator, the focus ring inside); menu items 2rem high
    with a ghost hover; breadcrumbs 14/20 with a `--pv-text-disabled` "/"; `pagination` as small
    ghost buttons with chevrons; `load_more` a full-width secondary button; the current item of
    `nav_list` a `--pv-accent-soft` tint with bold `--pv-accent-fg` text and no bar, its group titles
    12/16 at weight 500 (not uppercase); list rows and steps on the type scale.
- **Breaking:** the look of data and feedback: `badge` a 1.25rem pill; `tag` 1.5rem on `--pv-fill`
    without an edge; `table` with 7x10 cells, a 12/16 head and the sort chevron before the label of
    a numeric column; `card` without an edge on `--pv-radius-lg`, padded 1.5rem; `stat` on `--pv-bg`;
    `message` a tint with its tone icon; `progress` a 4px track; `timeline` a 1px line and a 0.5rem
    dot; `ui.text(tone=)` a darker tone text. The `avatar` colour comes from four tinted pairs
    (accent, blue, green, yellow) without a border, so the same name may get another colour than in
    0.4.0. Its initials are 10, 12 and 16px (small, medium, large), weight 600. Headings and texts follow the type scale (`heading(size="xlarge")` stays 1.6rem). Skeleton
    bars are the faint `--pv-fill` (about 1.2:1), no longer promised 3:1 against the page and the
    surface: they are decoration, hidden from assistive technology.
- **Breaking:** the look of overlays: dialogs without an edge on `--pv-radius-lg`, 1.5rem padding,
    25 to 35rem wide, the cancel of a `confirm_dialog` a secondary button; a sheet 23.75 to 30rem
    wide (was at most 28rem) with a divided header; a popover padded 0.75rem; the tooltip inverted
    (`--pv-text` background, `--pv-surface` text); a toast 22.5rem wide with a tone icon and one
    `--pv-border` edge, no longer a tone-coloured one.
- **Breaking:** chat, charts, graph, waterfall, diff and markdown follow the type scale (diff code 13/20, inline
    code 12/16, markdown headings 24/20/16 and a body line height of 20/14, was 1.6); the gutter of
    a diff sits on `--pv-bg`; the drag-over outline of the chat and the focus ring of the skip link
    use `--pv-focus`.

## 0.4.0

An API pass toward an application-like API, and new chat, media and waterfall features.

The API pass: `ui.field` split into text, number, month and week fields, one `Size`, items of the
main content as separate arguments (with `FieldMessage` and `FormErrors.messages` for
`ui.error_summary`), `open_dialog(load_endpoint=)`, `page(title, ...)` without the request and
`current_request()`, `update(navigate=)` with a handler, `Append` and `Prepend`,
`ui.region(refresh=)` and `ui.lazy`, `Node` and `Child` from `paive`, and `class_` removed.

New: `MediaSources`, the other origins a page plays audio and video from; `ui.waterfall` with
running spans and live updates (`live_endpoint=`); chat items which are not messages
(`ui.chat_step`, `ui.chat_notice`, `ChatPending`) and a live chat log; a streamed reply with a Stop
control (`ui.chat_stream`); files attached to chat messages (`ChatAttachments`,
`ChatAttachment`), with file sizes worded by `Texts` in the chat and in `ui.drop_zone`; forms of
nested `State`s (`bind_form`, `form_values`, `ui.fields_of`, `ui.model_form`); and `ui.value_list`,
an editable list of values, which `ui.fields_of` shows for a sequence without options.

Breaking changes of the API are marked **Breaking** under Changed.

### Added

- Nested `State` forms: a field typed as a `State` (or `State | None`) is bound by `bind_form` from
    dotted keys (`address.street`, the alias of each level else its name), written by `form_values`
    and shown by `ui.fields_of` and `ui.model_form` as one control for each of its fields, by its
    dotted name (id `pv-address-street`). A nested field whose default is `None`
    (`billing: Address | None = None`) is `None` when its fields are all blank; below one whose
    default is an instance a blank field is its value in that instance (a checkbox `False`); one
    without a default fails on its required fields. `FormErrors.fields` and `messages` are keyed by the dotted key, and
    `messages`, `labels` and `autofocus` take dotted names or keys. At most 8 levels below the
    form, no cycles, no `Sequence` of `State`s and no name of a field which is the key of another:
    a `TypeError`.
- `MediaSources(origins=)` (`paive`, `paive.serving`): a `State` of the context, read as `DownloadSources`
    is, which lists the other origins the audio and video of a page are played from, each exactly
    `scheme://host[:port]` by the same rule; `page_policy` adds them to `media-src`.
- `ui.number_field(label, *, name, id=None, required=False, autocomplete=None, autofocus=False,
    placeholder=None, value: int | float | None = None, hint=None, error=None, step: int | float |
    Literal["any"] | None = None, min: int | float | None = None, max: int | float | None = None,
    readonly=False, disabled=False, validate_endpoint=None)`: a number input with its values
    written plain (`0.5`, `1000000`: no exponent, no trailing zeros). A `min` above the `max`, a
    `value`, `min` or `max` which is not a finite number (an infinity, not-a-number, a `bool`) and a
    `step` which is neither a number above zero nor `"any"` are a `MarkupError`.
- `ui.month_field` and `ui.week_field`, with the parameters of `ui.date_field`: `value`, `min` and
    `max` are a `date` (a `datetime` is read on the wall clock of the `time_zone` of the `Formats`,
    as by `date_field`), written as its month (`2026-03`) or as the ISO week which holds it
    (`2026-W10`, in the ISO year: the 31st of December 2026 and the 1st of January 2027 are both
    `2026-W53`); `step` is a whole number of months or weeks. A `min` whose month or week is after
    the one of the `max` is a `MarkupError`.
- The showcase uses `ui.number_field` for the rows of the export of the activity, and its lab a
    `ui.month_field` and a `ui.week_field`.
- `FieldMessage(field, message)` (exported by `paive` and `paive.components`): the error of one form
    field, the item of `ui.error_summary`; and `FormErrors.messages`, the `fields` of the errors as a
    `FieldMessage` each, in their order.
- `Texts.sparkline_empty` (`"-"`): what `ui.sparkline` says without values.
- `current_request()` (exported by `paive`): the Starlette `Request` of the request being served,
    the same one for every call within it, for code which is not given the handler's `request`. Its
    body is read through it or through the handler's `request`, never both: the second gets only
    what the first left unread, and waits until the client disconnects once the first read all. A `MarkupError` outside a request, without the
    routing middleware or in a websocket.
- `update(navigate=...)` also takes a handler or an `Endpoint`: the browser goes to the page of its
    route, resolved when `update` is called into the `Redirect` written by hand as
    `Redirect(url=address(...))`. A route known to take no `GET` is a `MarkupError` naming the
    handler, and a handler which cannot be resolved is the `MarkupError` of `address`.
- `Node` and `Child` are exported by `paive` too (still by `paive.markup`), so an application
    writes its views without importing `paive.markup` for them.
- `Append(target=, content=)` and `Prepend(target=, content=)` (exported by `paive`), changes of
    `update` next to `Remove`: the nodes of `content` are added at the end (`beforeend`) or at the
    start (`afterbegin`) of the element of `target`, in order, the rest of it left as it is, and
    set up by the client script as a replaced element is. The changes of an `update` are placed in
    the order given; an id is replaced or removed once and then not added to in the same answer,
    and takes one `Append` and one `Prepend` at most. A `content` which renders nothing is a `ValidationError` when the
    `Append` or `Prepend` is made; a toast in it, a second `Append` (or `Prepend`) of an id and an
    id both replaced or removed and added to are a `MarkupError` of `update`.
- `ui.region(refresh=Refresh(endpoint=, on=))`, with `Refresh` exported by `paive.components`: the
    region sends a `GET` to `endpoint` whenever an answer announces `changed(on)`, a newer one
    replacing a request which still runs, and the handler answers with `update` and the region
    again. A key of `Refresh.on` with whitespace or a comma, or an empty one, is a
    `ValidationError`.
- `ui.lazy(*placeholder, endpoint, id=None)`: content asked for once (`GET`), as soon as it is in
    the page; the answer replaces it. The `placeholder` shows until then, a `ui.loading` notice
    (`Texts.loading_label`) when none is given or it renders nothing. It fetches on `load`, so on a
    guarded page it asks before the page is released, as `LazyTab` does.
- `Texts.waterfall_success_text` (`"succeeded"`), `Texts.waterfall_warning_text` (`"with a
    warning"`) and `Texts.waterfall_error_text` (`"failed"`): the tone of a `WaterfallSpan` is said
    to assistive technology, after the start and the duration of its row (`starts at +0 s, lasts
    1.2 s, failed`); `info` says nothing.
- The label and the description of a `ui.waterfall` row, which are cut with an ellipsis when they
    do not fit, carry their full text as a `title`.
- `WaterfallRunning(elapsed=)` (exported by `paive.components`) and `WaterfallSpan.duration: float |
    WaterfallRunning`: a span which has not ended, drawn from `start` to `start + elapsed` with an
    open end (square, closed by a dashed tick) and its duration followed by an ellipsis;
    the axis and the marks take it as ending there. `elapsed` is finite and not negative.
- `Texts.waterfall_running_text` (`"starts at +{start}, still running"`, `{start}` required and the
    only placeholder) and `ui.waterfall(running_text=None)`, its per-call replacement: what the row
    of a running span says to assistive technology in place of `span_text`. It says no elapsed
    time, so the text of a focused row stays the same from one message of a live waterfall to the
    next; a `running_text` with another placeholder, without `{start}` or blank is a `MarkupError`.
- `ui.waterfall(live_endpoint=None)`: the waterfall connects to a server-sent event stream once the
    page is ready, and each message (the whole waterfall again, the same call) is morphed onto it,
    as `ui.graph(live_endpoint=)` does; an `id` is required with it, unless the waterfall is the root
    of a view. The row of a span with a `key` has the id `<id>_row-<key>`, by which a message
    matches it: its control keeps the focus, and a `details` the reader opened stays open across
    the messages, which have it closed (rows of spans without a `key` are matched by position and
    close).
- The showcase lab has a live trace: spans appear, run and end, streamed with
    `event_stream_response`.
- `ChatPending(text=None)` (exported by `paive.components`): the status of a chat item which is
    still being produced. `ui.chat_message(status=)` takes a `ChatStatus`, a `ChatPending` or none;
    a pending item is `aria-busy`, has the hook `CHAT_PENDING` (`data-chat-pending`, exported by
    `paive.components`) and shows the pulsing dots with its text: `Texts.typing_text` for a
    message, the new `Texts.chat_step_pending_text` (`"In progress…"`) for a step. A blank `text` is
    a `ValidationError`.
- `ui.chat_step(title, *details, description=None, status=None, at=None, id=None)`: a compact,
    muted row of a `ui.chat_log` for an action taken on the way to a reply (a lookup, a search, a
    computation, a piece of reasoning), never a bubble. With `details` it is a native `details`
    which opens to them. A blank `title` or `description` is a `MarkupError`.
- `ui.chat_notice(text, *, tone="info", at=None, id=None)`: one muted line across the log for what
    is no message (earlier messages were archived, someone joined). A blank `text` and an unknown
    `tone` are a `MarkupError`.
- `ui.chat_log(..., live_endpoint=None)`: once the page is ready the log connects to the stream of
    server-sent events at that address and puts each message it brings at its end (`beforeend`); a
    finite stream ends with `STREAM_END`, which closes the connection. The showcase uses it in place
    of the connecting `div` it wrote by hand, and shows a step and a notice.
- `ui.chat_stream(items: AsyncIterable[Node], /) -> AsyncGenerator[Node]`: the answer of a
    `ui.chat_composer` as an event stream, `event_stream_response(ui.chat_stream(reply()))`. `reply`
    yields a `chat_message`, `chat_step` or `chat_notice` with an `id` each time one changes, whole
    as it is now: the first sight of an id appends the item to the log, each later one morphs it in
    place (`outerMorph`), keeping the focus, a selection and an opened step. An item without an id,
    or a toast inside one, is a `MarkupError`. That, or an error of `items`, is recorded by its
    class (`paive.chat_stream.failed`), adds a `chat_notice` of `Texts.chat_interrupted_text` (error
    tone) to the log, so the failure shows also when no item was pending, and ends the stream
    cleanly, with `STREAM_END`; a
    cancellation passes through, and `items` is always closed. The docstring tells to send a few
    changes a second at most, as each one sends the whole item.
- `ui.chat_composer(stop_label=None)`: while the answer streams, a Stop button
    (`Texts.chat_composer_stop_label`, `"Stop"`) takes the place of Send. It aborts the request,
    which cancels the generator on the server (on a server of ASGI spec below 2.4, as uvicorn is;
    elsewhere it runs on until it next sends): there is no stop endpoint. Enter sends nothing
    meanwhile, and what is typed stays. A stream which placed no item (it failed, was stopped
    first or had nothing to say) puts the sent text back, as a refusal does. The new hooks are `CHAT_STOP`, `CHAT_STREAM` and
    `CHAT_STREAMING` (`_hooks.py`, not exported by `paive.components`).
- `ChatAttachments(name="attachments", accept=None, max_size=None, max_files=None,
    attach_label=None)` and `ui.chat_composer(attachments=None)` (`ChatAttachments` exported by
    `paive.components`): a composer which sends files with the message. The form is
    `multipart/form-data` and an attach button (`Texts.chat_composer_attach_label`,
    `"Attach files"`) chooses them, with the limits of `ui.drop_zone` (`max_files=None` is no limit,
    `1` a single file which a new choice replaces); the files held are listed above the actions,
    and files dropped anywhere on the composer or pasted into the text area are added - a paste
    which holds a text of its own is the text's, though it holds files too, while one whose text is
    only the names of its files (as a file manager writes it) is not. The files a drop or a paste
    adds, and those put back, are told in a polite status (`Texts.chat_composer_attached_text`,
    `"{names} attached"`). A `name` which is no name of a control is a `ValidationError`. The file
    input is `<area id>-attachments` and its client error `<area id>-attachments-error`. Enter
    sends files with a blank text. The files are taken when the message is sent and put back when
    the send fails (an answer which is not `2xx`, or a stream which placed no item), as the text
    is. The server reads the body with `read_multipart(request, limit=...)`, a low limit, and
    checks the count, size and type of the files itself: their names and types are those the
    browser sent.
- `ChatAttachment(name, size=None, endpoint=None)` (exported by `paive.components`) and
    `ui.chat_message(attachments=())`: a row of chips under the bubble, each with the name, the size
    and, with an `endpoint`, a button which saves the file by the one rule of a download (as
    `ui.download_button(endpoint=)`, never a plain navigation: a plain link to a file stops the
    event streams of the page in WebKit). A message with attachments and no content has no bubble.
    There are no thumbnails. A blank `name` and a negative `size` are a `ValidationError`.
- New `Texts` fields `chat_composer_attach_label`, `chat_composer_attached_text`,
    `chat_attachment_download_label` (`"Download {name}"`) and `file_size_bytes_text`,
    `file_size_kilobytes_text` and
    `file_size_megabytes_text` (`"{size} byte"`, `"{size} kB"`, `"{size} MB"`, the number
    written by the `Formats`; the one rule of a size, by which the chips of the files a composer
    holds and the files of a `ui.drop_zone` are written too), and a
    `"paperclip"` icon in `IconName` and `ICON_NAMES`.
- The showcase chat takes files (`.txt`, `.md`, `.csv`, `.pdf` and images, 1 MB each, three at
    most): `/chat/send` reads the multipart body and checks the count, size, type and name of each
    file again (a refusal is a `422`), a sent message shows its files as chips, and the
    initial log has a message with a chip of a downloadable `activity.csv`.
- The client script ends the items a `ui.chat_stream` left pending when the stream ends: the
    pending line and `aria-busy` go, and the item says `Texts.chat_stopped_text` (`"Stopped"`,
    warning tone) after Stop, else `Texts.chat_interrupted_text` (`"Interrupted"`, error tone). Both
    texts are written hidden next to the pending line of a `ChatPending` item (the hooks
    `CHAT_PENDING_LINE`, `CHAT_END`, `CHAT_STOPPED`, `CHAT_INTERRUPTED`). Only the items of that
    stream are ended.
- A `ui.chat_step` which the reader opened or closed keeps that state when a morph of the log
    replaces it.
- The showcase answers its chat with a stream: the message sent, a step which is pending and then
    done, and a reply which grows as Markdown; a message with "slow" in it is answered slowly, one
    with "fail" breaks the reply off, one with "broken" breaks before anything is answered. Its
    `/chat/reply` route is gone.
- `ui.value_list(label, *, name, values=(), type="text", id=None, required=False, required_text=None,
    placeholder=None, step=None, autocomplete=None, hint=None, error=None, add_label=None,
    remove_label=None, item_text=None)`: an editable list of values, a `fieldset` of one input for
    each, sharing `name`, so a form sends the key once for each row, in order (`read_form_values`, a
    `Sequence` field of `bind_form`). With the script a button removes a row and one adds an empty
    row from a template in the page, with no request; without it the form sends the rows shown.
    `required` writes the mark only, as for `ui.checkbox_group`. New texts: `value_list_add_label`
    (`"Add"`), `value_list_remove_label` (`"Remove {label} {number}"`), `value_list_item_text`
    (`"{label} {number}"`), each of the last two with the required `{number}`, the place of the row
    counted from 1, and `value_list_required_text` (`"required"`). `InputType`, the type of its
    `type`, is exported by `paive.components`.
- The key `pv-lists`, which tells a list sent empty from one not in the form: `ui.value_list` and
    `ui.checkbox_group` write a hidden input which sends their `name` under it (outside the rows,
    so neither a removal nor a reset takes it), and `form_values` writes there the key of every
    `Sequence` and `Set` field which is not `Sensitive`. `bind_form` reads a list it names (dotted
    for a nested one) which sent no value but blanks as empty, whatever its default; a list without
    a default still fails as missing, a `Sensitive` one keeps its default, a text naming no list is
    ignored, and a field sent under `pv-lists` is a `TypeError`. Any request can name a list there,
    so a list which must not be empty says so with a `Verifier`, which runs on the empty one too.

### Changed

- paive requires haiway `~=0.73.0` (was `~=0.71.0`). paive follows it with no change to its own
    API. Haiway 0.72 checks the arguments of a generic type alias as declared, and refuses an alias
    given the wrong number of arguments or one outside a bound, which matters for the `State` of a
    `bind_form` or `ui.fields_of` form only where its fields use such an alias. Haiway 0.73 records
    the tries of the jobs of the `ServerContext` given to `paive.application` through its
    `observability`, as its requests are; they logged through a logger named after the job before.
- `bind_form`, `form_values`, `ui.fields_of` and `ui.model_form`: a field typed as a `State`, which
    raised `TypeError`, is now read as a nested form (see Added).
- **Breaking:** `ui.checkbox_group` writes one more input, a hidden one sending its `name` under
    `pv-lists` (a key `read_form_values` returns, and the query of a form sent by `GET`), and
    `bind_form` reads a `Sequence` or `Set` sent with its key there and no value as empty instead of
    its default: a list shown with a non-empty default can now be cleared, by removing every row of
    its value list or unchecking every box of its group, and an optional list so sent is empty, not
    `None` (see Added). `form_values` writes `pv-lists`, so an empty list reads back empty. A field
    sent under the key `pv-lists` is now a `TypeError`.
- `ui.fields_of` and `ui.model_form`: a `Sequence` or `Set` of `str`, `UUID`, `int`, `float`, `date`,
    `time` or `datetime` given no `options` is shown as a `ui.value_list` (one input of the kind of a
    single such field for each value) instead of raising `TypeError`; the `TypeError` remains for a
    sequence of anything but texts and choices given `options`.
- `ui.drop_zone`: the client script gives each listed file name a `title` with the whole name, as a
    long one is cut short.
- `ui.drop_zone`: the size of a file listed, and the `{limit}` of `drop_zone_too_large`, are written
    by the one rule of a size, the one of a `ChatAttachment` - the words of
    `file_size_bytes_text`, `file_size_kilobytes_text` and
    `file_size_megabytes_text` of `Texts` and the marks of the `Formats` of the context,
    rounded half up (`7 byte`, `1 000 kB`, `1.2 MB`) - in place of the browser's formatting in the
    language of the page (`7 B` in Polish, `1,000 kB` in English). The zone carries them for the
    script as new data attributes (`data-drop-zone-kilobyte`, `-megabyte`, `-bytes-text`,
    `-kilobytes-text`, `-megabytes-text`, `-decimal-mark` and `-group-mark`), so the markup the
    server writes changes by these.
- The policy of every page has `media-src 'self'`, so audio and video of the own site play (before,
    `default-src 'none'` blocked them), and the origins of the `MediaSources` of the context after it.
- **Breaking:** `ui.waterfall(current=)` naming a span which `max_spans` leaves out of the rows is a
    `MarkupError`; it highlighted nothing before.
- The showcase navigates by handler: `update(navigate=Endpoint(pages.task_page, task_id=...))` and
    `update(navigate=pages.tasks)` in place of `Redirect(url=address(...))`; the examples and the
    documentation import `Node` and `Child` from `paive`.
- The showcase and the documentation use what the API already offers: answers are `update(...)`
    (`update(navigate=...)` to move on, in place of `htmx.respond(htmx.fragment(), navigate=...)`),
    text is `ui.text` in place of hand-written paragraphs, and an `Action` of a handler with one
    method leaves out `method=` and, answered by `update` or `refusal`, `swap="none"`.
- **Breaking:** `ui.field` takes only the text types (`TextType`: `text`, `password`, `email`,
    `search`, `url`, `tel`) and no longer `step`, `min` or `max`, which are not parameters of it
    at all (an input type outside `TextType` is refused by the type checker, not at run time).
    Replace `ui.field(type="number", ...)` with `ui.number_field(...)` (numbers instead of texts
    for `value`, `min` and `max`), `type="date"` with `ui.date_field`, `type="time"` with
    `ui.time_field`, `type="datetime-local"` with `ui.datetime_field`, `type="month"` with
    `ui.month_field` and `type="week"` with `ui.week_field` (each with `date`, `time` or `datetime`
    values instead of texts).
- **Breaking:** the fields of numbers, dates, times, months and weeks take no `suggestions` (a
    list of values offered as the user types) and `ui.number_field` takes no `input_mode`, which
    `ui.field` took with `type="number"` and the other ranged types.
- **Breaking:** `RangedType` is removed from `paive.components`: no public field takes those types
    as a `type` any more.
- **Breaking:** `IconSize`, `TextSize`, `AvatarSize`, `LogoSize`, `SplitWidth` and `GraphHeight` are
    replaced by one `Size` (`"small"`, `"medium"` or `"large"`, as before), exported by
    `paive.components`; the `height` of `ui.scroll_area` and the `min` of `ui.grid` are typed
    `Size` too. Import `Size` where the removed names were used.
- **Breaking:** the `class_` parameter of `ui.button`, `ui.icon_button`, `ui.link_button`,
    `ui.download_button`, `ui.open_dialog`, `ui.card` and `ui.form` is removed: an application
    styles them through `Branding` and its own `Styles`.
- **Breaking:** `ui.open_dialog(load=Action(...))` is replaced by `ui.open_dialog(load_endpoint=...)`:
    the dialog sends the request to its own body, so the request can no longer name another
    target (which was a `MarkupError`), and `confirm`, `include` and `trigger` of that request
    are gone. Before: `ui.open_dialog("Details", target=DETAILS, load=Action(endpoint=details,
    target=ui.dialog_body(DETAILS)))`; after: `ui.open_dialog("Details", target=DETAILS,
    load_endpoint=details)`. The request is a `GET`; the behaviour in the browser is the same.
- **Breaking:** the items of `ui.breadcrumbs`, `ui.nav_tabs`, `ui.tabs`, `ui.bulk_actions`,
    `ui.suggested` and `ui.menu` are separate positional arguments, as the children of the other
    components are, in place of a list: `ui.breadcrumbs([Crumb(...), Crumb(...)])` becomes
    `ui.breadcrumbs(Crumb(...), Crumb(...))` and `ui.menu("Actions", id=..., items=[...])` becomes
    `ui.menu("Actions", *items, id=...)`. A list in hand is passed with `*`
    (`ui.nav_tabs(*tabs, ...)`). The rows of a table stay sequences.
- **Breaking:** the values of `ui.sparkline` are separate positional arguments, in place of a list:
    `ui.sparkline([3, 5, 4], label=...)` becomes `ui.sparkline(3, 5, 4, label=...)`. A list in hand
    is passed with `*` (`ui.sparkline(*values, label=...)`).
- **Breaking:** the items of `ui.key_values` are separate `Term`s, in place of a list, and the
    mapping form is removed: `ui.key_values({"Status": "open"})` becomes
    `ui.key_values(Term(name="Status", value="open"))`.
- **Breaking:** the errors of `ui.error_summary` are separate `FieldMessage`s, in place of a mapping:
    `ui.error_summary(errors.fields)` becomes `ui.error_summary(*errors.messages)` and
    `ui.error_summary({"email": "..."})` becomes
    `ui.error_summary(FieldMessage(field="email", message="..."))`. `ids=` is still a mapping from the
    name of a field to an id.
- **Breaking:** `ui.text_area(monospace=)` is `ui.text_area(mono=)`.
- **Breaking:** `ui.tabs(selected=)` is `ui.tabs(current=)`, the key of the tab shown first.
- **Breaking:** `page(request, title, *content, ...)` is `page(title, *content, ...)`: the mount base
    of its assets comes from the request being served. A page is therefore written only while a
    request is served through the routing middleware, which `paive.application` adds (`routing()`
    for an application made otherwise); elsewhere it raises `MarkupError`. An application's own
    `exception_handler` runs above the middleware, so it answers with
    `error_response(request, status_code)` instead of `page`. Code which needs the
    request reads it with `current_request()`. `error_response(request, status_code)` keeps its
    `request`, and its error page works where it did.
- The `orientation` of `ui.bar_chart` and `ui.grouped_bar_chart` is typed `Orientation`, as that
    of `ui.nav_list`; the values are the same.
- `ui.sparkline(empty=)` is `None` by default, which writes `Texts.sparkline_empty` (`"-"`, as
    before); a text given is written as it is.
- The showcase refreshes its list of tasks with `ui.region(refresh=Refresh(...))` in place of a
    hand-written element listening with `on_changed`; its lab adds fields with `Append` and
    `Prepend`, loads a part with `ui.lazy`, and answers its regions with `update` and views in
    place of `Target` constants and `fragment_response`.

## 0.3.0

A viewport for `ui.graph` (zoom, fit to view and scrolling), limits and controls of forms built
from a `State` (`Length`, `Bounds`, `Control` and their default hints), `Intersection` and
`LightDark`, stricter markup and haiway 0.71.0. Breaking changes of the API are marked
**Breaking** under Changed.

### Added

- `ui.graph(..., viewport=None)`, the exported `GraphViewport` and `GraphHeight`: `GraphViewport`
    is a `State` - `height: GraphHeight = "medium"` (`"small"`, `"medium"` or `"large"`: `20rem`,
    `32rem` or `max(32rem, 80dvh)`) and the optional `zoom_in_label`, `zoom_out_label` and
    `fit_label` (not blank when given; `None` is the `Texts` field) - which makes a graph a frame
    of a fixed height, bordered as `ui.scroll_area` is, in which it scrolls both ways, for a graph
    too large for its place (`ui.graph(..., viewport=GraphViewport(height="large"))`). It opens
    fitted to the view (the largest zoom step up to 100% which shows all of it) and is fitted again
    whenever it is drawn again until the user zooms. A toolbar in a corner of the frame has the
    buttons zoom out and zoom in, the zoom as a percentage (a polite live region, in the language
    of the page) and fit to view; a button which can go no further is `aria-disabled`, does nothing
    and keeps the focus. The zoom goes in the steps 10, 15, 20, 25, 30, 40, 50, 60, 70, 80, 90, 100,
    110, 125, 150, 175 and 200 percent, keeps the point under the pointer (the centre of the view
    for the buttons and the keys) in place, also on a right-to-left page and inside another zoomed
    graph, and is kept for the `id` of the graph across `update(view(...))` and live morphs. Ctrl or
    Cmd with the wheel (over the view or the toolbar) and the pinch of a trackpad in WebKit zoom as
    well; with the focus on the view, `+` (or `=`) zooms in, `-` zooms out and `0` fits. The strokes
    of the links keep their width at any zoom. Without a `viewport` a graph is as it was: no frame,
    no buttons and no zoom.
- The `Texts` fields `graph_zoom_in_label` ("Zoom in"), `graph_zoom_out_label` ("Zoom out") and
    `graph_fit_label` ("Fit to view"), not empty.
- The icon `"fit"` (four corner brackets) of `ui.icon` and `ui.icon_button`.
- The data hooks of a graph (`paive._hooks`, read by the client script): `GRAPH_VIEW`
    (`data-graph-view`), `GRAPH_CANVAS` (`data-graph-canvas`), and, with a viewport, `GRAPH_STEPS`,
    `GRAPH_FULL` (the step which shows the graph at its own size), `GRAPH_ZOOM` (written by the script on the root), `GRAPH_TOOLS`, `GRAPH_ZOOM_IN`,
    `GRAPH_ZOOM_OUT`, `GRAPH_FIT` and `GRAPH_LEVEL`.
- The showcase has a graph of 36 plain nodes in a viewport.
- `Length(min=None, max=None)` and `Bounds(min=None, max=None)`, also `paive.Length` and
    `paive.Bounds` (`paive.binding`): limits declared on a field of a `State` with `Annotated`,
    which has to be the outermost annotation of the field (`Annotated[str | None, Length(max=80)]
    = None`), a `type` alias of an `Annotated` included.
    `Length` is the number of characters of a single `str` (a `Sensitive` one too), `Bounds` the
    smallest and largest value of an `int`, `float`, `date`, `time` or `datetime`, of the kind of
    the field (a `datetime` bound without a time zone is UTC). Both are haiway `State`s with
    keyword-only fields (`Length(max=80)`; `Length(80)` is a `TypeError`), and every way of making
    one checks it: the constructor, `updating`, `copy.replace`, `validate`, `from_mapping`. A field
    which is wrongly typed or out of range raises haiway's `ValidationError`, which is not a
    `ValueError` (a `Length` with a negative `min`, a `max` below 1, a non-integer or a `bool`;
    `Bounds` with a `bool`, a `float` which is not finite, a `time` or `datetime` with a fraction
    of a second, a `time` with a time zone); what spans the fields is a `ValueError` (neither end;
    `min` above `max`; `Bounds` of different kinds). A marker on another field, of another kind,
    given twice, or given as its class (`Annotated[str, Length]`), is a `TypeError` of `bind_form`,
    `form_values` and `fields_of`.
    `bind_form` refuses a text outside its `Length` - counted as the browser counts `minlength` and
    `maxlength`, in UTF-16 code units (an emoji is two) with a `"\r\n"` as one, and checked before
    the verifiers - and a value outside its `Bounds` after the verifiers; `ui.fields_of` and
    `ui.model_form` give the control `minlength` from a `Length` and `min` and `max` from `Bounds`
    (a `datetime` as the wall clock of the `time_zone` of the `Formats`; a bound with seconds sets
    `step=1`). A `Length` writes no `maxlength`: the browser would cut a longer text as it is typed
    or pasted, where `bind_form` refuses it with `too_long` and the user sees why.
- The `BindingText` fields `too_short` ("Characters: at least {count}"), `too_long` ("Characters: at
    most {count}"), `too_small` ("Enter a value of at least {min}"), `too_large` ("Enter a value of
    at most {max}"), `too_early` ("Enter {min} or later") and `too_late` ("Enter {max} or
    earlier"): each has to use its one placeholder. `too_small` and `too_large` are the messages of
    an `int` or a `float` outside its `Bounds`, `too_early` and `too_late` of a `date`, `time` or
    `datetime`. `{count}` is written as a whole number and `{min}` and `{max}` as a number, a date,
    a time or a datetime in the `Formats` of the context (a time on its clock - `8:00 AM` under
    `clock="12h"`, `08:00` on the 24-hour clock - with the seconds when it has some). They come
    after a `FieldError` of a verifier and `messages=`.
- A default hint for a field of `ui.fields_of` and `ui.model_form` which declares a limit, where its
    `FieldText` gives no `hint`: a `Length` on a single `str` (a password too) is written as
    "Characters: at least 2", "Characters: at most 80", "Characters: 2 to 80" or, when `min` equals
    `max`, "Characters: exactly 8", and a `Bounds` on an `int` or a `float` as "At least 0", "At most
    150" or "From 0 to 150", on a `date`, a `time` or a `datetime` as "Earliest: ...", "Latest: ..."
    or "From ... to ...". Counts are written by the number format, the bounds in the `Formats` of
    the context exactly as `too_small`, `too_large`, `too_early` and `too_late` write them. A field
    without a limit gets no default hint, and a `hint` of the application always wins and is never
    merged with the default. The default is the same muted line under the control as a given
    `hint`, connected by `aria-describedby`; a select (a field given `options`) gets none, as it
    offers only what the limits take, and still shows a `hint` of the application. A
    `Length` with a `min` of 0 has no lower end to state. The text fields have no `maxlength`, so
    the hint is how a user learns the maximum before a refusal.
- The `BindingText` fields of those hints, with the placeholders each requires: `hint_length_min`
    ("Characters: at least {min}"), `hint_length_max` ("Characters: at most {max}"),
    `hint_length_range` ("Characters: {min} to {max}"), `hint_length_exact` ("Characters: exactly
    {count}"), `hint_number_min` ("At least {min}"), `hint_number_max` ("At most {max}"),
    `hint_number_range` ("From {min} to {max}"), `hint_earliest` ("Earliest: {min}"), `hint_latest`
    ("Latest: {max}") and `hint_period` ("From {min} to {max}"); none is blank. `Bounds` with the
    same `min` and `max` use the range text.
- `bind_form(..., strip=False)`: with `strip=True` every text of a `str` field which is not
    `Sensitive` is stripped of its surrounding whitespace before the `Length` and the verifiers.
- `Control(lines=None, autocomplete=None)`, also `paive.Control`: the third marker, for how
    `ui.fields_of` and `ui.model_form` write the control of a field where that is no word. A haiway
    `State` with keyword-only fields, checked in every way of making one, like `Length` and
    `Bounds`: a `lines` below 1 or not whole and a blank `autocomplete` raise haiway's
    `ValidationError`. `lines` makes a single `str` which is not `Sensitive` a `ui.text_area` of
    that many rows; `autocomplete` goes to an input (a text, a password, a number, a `UUID`, a date,
    a time or a datetime), a text area and a select (one made by `FieldText(options=...)` or of a
    single `Literal` or enumeration). `Control()` with nothing set changes nothing. A `Control`
    which does not fit its field - `lines` on anything but a text area (a select made by `options`
    included), `autocomplete` on a checkbox or a group of checkboxes - is a `TypeError` of
    `ui.fields_of` and `ui.model_form`, the only place which knows the control; `bind_form` and
    `form_values` do not read a `Control`. One given twice to a field is a `TypeError` of all of
    them. `fields_of` also refuses an option which the `Length` or `Bounds` of its field always
    refuse (`MarkupError`). `FieldText` stays the words: the label, the hint, the placeholder and
    the options.
- `ui.fields_of(..., autofocus=None)` and `ui.model_form(..., autofocus=None)`: the name of the one
    field whose control takes the focus, by its field name or its form key as `labels` and `errors`
    are keyed. An input, a password, a text area and a select (one made by `options` included)
    take it. A name which matches no field, or a field whose control is a checkbox or a group of
    checkboxes, is a `TypeError`. The focus is chosen per call, so it is no part of the `State`.
    A `ui.error_summary` with errors of fields, placed before the controls (`ui.model_form` places
    it there), takes the focus instead; a refusal of the form alone has no summary.
- `ui.text_area` and `ui.select` gain the keyword-only `autocomplete: str | None = None` and
    `autofocus: bool = False`, written to the control as `ui.field` writes them to its input.
- `ui.model_form(kind, *children, ...)`: `children` follow the generated controls, before the
    buttons.
- `formatting.moment(..., seconds=False)`: with `seconds=True` the time of day is written to the
    second (`2026-01-31 08:05:30 UTC`), in the 24-hour and the 12-hour clock.
- `ui.fields_of(..., prefix=None)`: the ids of the controls are `<prefix>-<key>`, as the ones of
    `ui.model_form(id=)`; give each `fields_of` form of one page its own, and its `ui.error_summary`
    the matching `ids=` and an `id=`.
- The showcase has a form of notes with limits (`Length`, `Bounds`) which adds to a list, and the
    profile form of `/lab` a text area and limits.
- `Intersection`, exported from `paive.markup`: the options of an intersection observer as one
    value, `Intersection(event="intersect" | "revealed", root=..., root_margin=..., threshold=...)`,
    given as the event of a trigger (see Changed).
- `LightDark`, exported from `paive` and `paive.branding`: the value of a design token in each
    colour scheme, `LightDark(light=..., dark=...)`, both required and checked as CSS values when it
    is made (`ValidationError`). It may be given for any token, also those without a dark default
    of their own (`--pv-font`, `--pv-mono`, `--pv-size`, `--pv-radius`, `--pv-gap`).

### Changed

- paive requires haiway `~=0.71.0` (was `~=0.68.1`). Haiway 0.70 requires `Annotated` to be
    the outermost annotation of a `State` field: `Annotated[str, Length(max=80)] | None` is a
    `TypeError`, write `Annotated[str | None, Length(max=80)]` - it matters for the `State` of
    every `bind_form` and `ui.fields_of` form which marks a field (`Sensitive`, `Alias`,
    `Verifier`, `Length`...).
- The element of a `ui.graph` which scrolls and takes the focus (`tabindex="0"`, the focus ring and
    the `overflow`) is now the inner `data-graph-view` element, no longer the root `data-graph`
    element, and it is also the `region` with the name of the graph (`role` and `aria-label` moved
    from the root to the view); the root keeps its `id` and the connection of a live graph, and has
    no role. The
    ranks (and the padding of the graph) are in a `data-graph-canvas` element inside the view, beside
    the layer: an application which styles or scripts the root of a graph (its padding, its scroll position, its
    focus) now meets the view and the canvas instead.
- **Breaking:** `Branding.dark_variables` is removed: the value of a token in `Branding.variables`
    is `str | LightDark`. A text applies to both schemes, as before; a `LightDark` gives each
    scheme its own. `Branding(variables={"--pv-accent": "#007652"},
    dark_variables={"--pv-accent": "#3dc9a0"})` is now
    `Branding(variables={"--pv-accent": LightDark(light="#007652", dark="#3dc9a0")})`, and a dark
    value alone, `dark_variables={"--pv-bg": "#000"}`, is
    `variables={"--pv-bg": LightDark(light=TOKENS["--pv-bg"][0], dark="#000")}` with
    `from paive.branding import TOKENS` (the light default). `dark_variables=` raises `TypeError`.
- **Breaking:** a mapping given where a node or a `Child` is typed is refused: `validate` and
    `from_mapping` of a node raise `MarkupError` ("A mapping is never made into a node"), a field
    typed with one raises haiway's `ValidationError`, and `from_json` haiway's `ValueError`. This
    covers the fields of `Element`, `Fragment`, `Comment`, `Raw`, `Document` and of every component
    `State` with such a field, and their `validate`, `from_mapping` and `from_json`. A set and the
    views `dict.keys()`, `dict.values()` and `dict.items()` are refused there as well, being no
    sequence (see `Child` below). A mapping, a set or a view given as a child of an element function
    is a `MarkupError` ("<type> is not a valid child"). haiway used to read a mapping as the fields of
    the node, so data could become an element or unescaped markup (`Raw`), or, for a `Child`, the
    tuple of its keys. Trees which hold nodes can no longer be rebuilt with `from_mapping` or
    `from_json`.
- **Breaking:** `Child` is a node or a sequence (a list, a tuple) of children, at any depth:
    `type Child = Node | Sequence[Child]`, no longer any iterable. A generator or an iterator given
    as a child is a type error and a `MarkupError` ("generator is not a valid child") of the element
    function, and a `State` field typed `Child` (also one of an application's own) refuses it with
    haiway's `ValidationError`, as it does a mapping, a set or a view of a mapping at any depth.
    `PageSide(content=...)` no longer takes a generator unchecked. Unpack a comprehension,
    `htmx.ul(*(htmx.li(n) for n in names))`, or give a list, `htmx.ul([htmx.li(n) for n in names])`.
- **Breaking:** the options of an intersection observer are an `Intersection` given as the event:
    `htmx.trigger(Intersection(event="revealed", threshold="0.5"), once=True)` instead of
    `htmx.trigger("revealed", threshold="0.5", once=True)`, and
    `Trigger(event=Intersection(event="intersect", root="#a"))`. `htmx.trigger` and `Trigger` no
    longer take `root`, `root_margin` or `threshold`, and `Trigger.event` is
    `str | Intersection`; the plain events `"intersect"` and `"revealed"` stay valid without
    options. `Trigger` no longer takes arbitrary keywords: a misspelt one is a type error and a
    `TypeError`. An invalid option is refused when the `Intersection` is made, as a
    `ValidationError` caused by a `MarkupError`. The `hx-trigger` text written is unchanged.
- **Breaking:** the `nonce` keyword is removed from every element (`GlobalAttributes.nonce`); inline
    code is allowed by the hash of its body only.
- **Breaking:** the text of `hx-vals`, `hx-headers` and `hx-config` where it is given as text (an
    element read from its attributes) and the `content` of the `htmx-config` meta must start with
    `{` (htmx reads any other text as `name:value` pairs, not as JSON), and JSON text holding
    `NaN`, `Infinity` or `-Infinity` is refused there and in `htmx.json_script`. The keywords
    `hx_vals`, `hx_headers` and `hx_config` take a mapping, as before.
- **Breaking:** the accessibility rules of the attributes are stricter. `aria-hidden="true"` is
    refused also on `summary`, `iframe`, an element with `contenteditable` (other than `"false"`)
    and `audio` or `video` with `controls`, and allowed on a `button`, `input`, `select` or
    `textarea` which is `disabled`. `aria-label` and `aria-labelledby` are refused on the roles
    which prohibit a name (`none`, `presentation`, `generic`, `caption`, `code`, `deletion`,
    `emphasis`, `insertion`, `paragraph`, `strong`, `subscript`, `superscript`), and on the
    elements whose own role prohibits one when no `role` is given: `p`, `code`, `em`, `strong`,
    `del`, `s`, `ins`, `sub`, `sup`, `caption` and the generic `b`, `bdi`, `bdo`, `body`, `data`,
    `div`, `i`, `pre`, `q`, `samp`, `small`, `span`, `u`, where only `div` and `span` were refused
    before.
- **Breaking:** `htmx.style` raises `MarkupError` when a property is given twice - in the mapping and
    as a keyword, compared by the name CSS writes (`{"font-size": ...}` with `font_size=`), or as
    two keywords writing the same name (`font_size` and `font_size_`). One of the values used to be
    dropped silently.
- `Styles(styles=...)` declares equal styles once, at the place of the first, as `Styles.of`
    already did. A repeated style used to be written again later in the stylesheet, which could
    change which of two styles setting the same property wins.
- The JSON of `hx_vals`, `hx_headers` and `hx_config` is written ASCII-escaped (`\uXXXX` for
    text outside ASCII), so a lone surrogate or a control character in the data of `hx_vals` no
    longer fails the page (a browser sends a lone surrogate as U+FFFD). A header (`hx_headers`)
    still refuses one, as a header cannot carry it.
- `hx_vals`, the details of `HX-Trigger`, `htmx.json_script`, `ui.json_block` and
    `ui.json_editor` write any mapping and sequence `JsonValue` allows (a `MappingProxyType`, a
    `range`), which they used to refuse.
- `check_identifier` takes its value by keyword as well.
- A refused `srcset` names the attribute and no longer quotes the address (which may carry a
    signature or a token) in the message.
- The custom properties `base.css` uses for itself are prefixed `--pvi-` (`--pvi-side-width`,
    `--pvi-scroll-fade-start`, `--pvi-scroll-fade-end`, `--pvi-scroll-edge`, `--pvi-scroll-to`;
    they were `--side-width` and `--scroll-fade-*`), so they cannot be taken for the `--pv-*`
    tokens or meet a property of an application. They are not part of the API.
- The light scheme's `--pv-muted` (`#5f6874`), `--pv-ok` (`#1b7a44`), `--pv-warn` (`#915f18`)
    and `--pv-border-strong` (`#808996`) are a little darker: muted, ok and warn text reach 4.5:1
    on `--pv-accent-soft` (4.83, 4.59, 4.66) and the border of the controls 3:1 on
    `--pv-surface-2` (3.15). The outgoing bubble of `ui.chat_message` no longer gives `--pv-muted`
    a colour of its own.
- An image or a drawing narrower than its `width` keeps its proportions: `base.css` gives `img`
    and `svg` `height: auto` (at no specificity, so every class wins). A `height` attribute of an
    application's `img` or `svg` no longer sets its height on its own: give the height in a style,
    or both `width` and `height` (or a `viewBox`) for the ratio.
- `SPIN`, `PULSE` and `TOAST_FADE` are owned by one module; `paive.branding` still exports all
    three.
- The quick start (and the branding examples of the documentation and the skill) gives an accent
    for each scheme, `LightDark(light="#007652", dark="#3dc9a0")`, which pass WCAG AA on every
    surface; `#0a7` did not in the light scheme.

### Fixed

- In forced colours every current item and row (`aria-current` other than `"false"` and empty,
    not only `"true"`) and the selected tab are marked by a dashed inset outline in `CanvasText`,
    which takes no layout space (a row on its first cell); a focused item or tab shows its focus
    ring instead of the mark, so the focus stays visible on it.
- A long word breaks where it would overflow its line (`overflow-wrap: break-word` on `body`),
    and a `pre` scrolls sideways instead of overflowing.
- The fade of a scrolling region follows a right-to-left page.
- `ui.json_editor` refuses `NaN` and the infinities with a `MarkupError`, as `parse_json_field`
    and the browser refuse them, instead of writing them.
- JSON scripts and the details of `HX-Trigger` are held to the 64-level limit on the JSON actually
    written, as attributes already were, so a mapping or sequence which reads differently when
    read again cannot get a deeper value past it. A `JsonScript` built directly with `data`
    nested more than 64 levels is refused (a `ValidationError` caused by a `MarkupError`).
- `ui.json_view` refuses text which is not a `str` (a `UserString`, an `array` of characters) and
    a `memoryview` with a `MarkupError`, as `ui.json_block` does, instead of showing them as
    letters or numbers.
- The focus ring of a scrolling region (a wide table, a diff) is no longer faded by its mask.
- The check of an `hx-trigger` text splits the triggers in linear time; it was quadratic in the
    length of the text. The cuts are unchanged: where htmx makes them.
- `ui.datetime_field` no longer raises `OverflowError` for a `min` or `max` whose wall clock in the
    `time_zone` of the `Formats` is past an end of the calendar (years 1 to 9999): the two are
    compared as moments, and such an end is not written to the control.

## 0.2.0

Placement (`update(view(...))`) and route handlers as addresses, localization, error answers and
`same_origin`, new components (`ui.graph`, `ui.timeline`, `ui.waterfall`, `ui.drop_zone`, the
combobox and multi-select, typed date and time fields, `ui.copy_button`, `ui.download_button`),
forms built from a `State`, file downloads (also from other origins) and haiway 0.68.1. Breaking
changes of the API are marked **Breaking** under Changed.

### Added

- `ui.waterfall` and `WaterfallSpan`: spans of time as bars on one shared axis, nested as a tree -
    a trace, a build, a plan. A `WaterfallSpan` has a `label`, a `start` and a `duration` in
    seconds (finite, the duration not negative), a `tone`, a `description` (muted, after the label),
    `children` (the nesting is the tree; siblings are sorted by `start`), a `key` (1 to 32 letters,
    digits, underscores or hyphens, unique in the waterfall: the control of its row gets the id
    `<id>-<key>`, so the focus returns to it after an answer replaced the waterfall), a `detail`
    which is a node (the row opens to it, a native `details`) or an `Action` (the row is one button
    which sends it; the row buttons are synced with `replace`) and `marks`, finite moments drawn as
    ticks on its bar, at the nearer end of the span when they lie outside it.
    `waterfall(*spans, label, current=None, max_spans=500, format=duration, span_text=None,
    more=None, id=None)` - `current` is the key of the span being examined: highlighted, with
    `aria-current="true"` on the button of its row or on the row; a key no span has is refused -
    writes an `ol` with an `li` for each span, depth first, each with its `aria-level`; the axis runs
    from the earliest start to the latest end of every span, also of those cut by `max_spans`, with
    a scale of five marks, from left to right also on a right-to-left page. It is written without
    recursion, so a tree of any depth is shown, and without script. Exported: `WaterfallSpan`. It
    fits OpenTelemetry spans: the status is the `tone`, the events are the `marks`, the times
    offsets from the start of the trace.
- `paive.formatting.duration(seconds, *, formats=None)`: a length of time in the unit which suits it -
    `40 µs`, `412 ms`, `1.24 s`, `2 min 05 s`, `1 h 02 min` - with the decimal mark of the `Formats`;
    halves are rounded away from zero, zero is `0` and less than half a microsecond `<1 µs`; a
    negative or not finite value is a `ValueError`. It is what `ui.waterfall` writes by default.
- The `Texts` fields `waterfall_span_text` (what a row of `ui.waterfall` says to assistive
    technology in place of its bar - `{start}` and `{duration}`, both required) and `waterfall_more` (the note when
    rows are left out - `{shown}` and `{total}`), checked as the other templates are when the `Texts`
    is made.
- `ui.copy_button(value=, label=, copied_label=, variant=, size=, id=)`: a button which copies a
    text (`value` a `str`) or the text content of an element (`value` a `Target`, found by its id)
    to the clipboard and announces `copied_label` politely in a muted status beside it (the row of the copy button of `code_block`, now shared).
    A form control is copied by its value, any other element by its text content; an empty text or
    an element which is not in the page copies and announces nothing.
    Where the clipboard is not available, a text is copied through the copy command of the browser
    and an element is selected for the user to copy. Without the script it does nothing, as
    `code_block(copy=True)`. New `Texts` fields `copy_button_label` and `copy_button_copied_label`;
    exported: `COPY`, `COPY_TEXT` and `COPY_FROM`, the `data-` attributes of the client script.
- `ui.markdown(copy=True)`: each fenced code block gets the copy button of `code_block(copy=True)`,
    in the words of `Texts.code_block_copy_label` and `Texts.code_block_copied_label`.
- `download_response(content, *, filename, media_type=None)` (`paive`, `paive.serving`): a file the
    browser saves, from `bytes`, a `str`, an async iterable of `bytes` or a `Path`. It is always an
    attachment and the one writer of `Content-Disposition` (a plain name and the whole one as
    `filename*`; an empty, blank or only-dots name, control or invisible formatting characters and
    path separators are refused), types the file by its name, and is never cached or sniffed and
    sent under `default-src 'none'; sandbox`. An async iterable is closed when the transfer ends.
    Telemetry records the response kind `download`.
- `ui.download_button`: a link with `download` which looks like a button, for a route which answers
    `GET` with a download. The page and its event streams stay as they are, which a plain link to an
    attachment does not in WebKit. A refusal behind a link is not shown, so it is for what the page
    just listed.
- `Download(endpoint=)` (`paive`) as the `navigate` of `update`: the answer of an action which
    validates first makes the page save a file the same way (a header which the page script reads;
    `changed=` is kept). The address is resolved as any other, has to take `GET` and be of this
    site: a text is checked when the `Download` is made, as a `Redirect`'s is. `update` accepts a `navigate` alone; with neither a
    change nor a navigation it is still refused.
- `DownloadSources(origins=)` (`paive`, `paive.serving`): a `State` of the context, read as `Branding`
    is, which lists the other origins the page saves files from - each exactly `scheme://host[:port]`
    (no path, no default port, a host name in punycode - no wildcard, no IPv6 address, which a
    policy cannot name; `https`, or `http` for `localhost` and `127.0.0.1`; duplicates kept once, a `ValidationError` for any other). An absolute
    address of a listed origin is then accepted as the `endpoint` of `ui.download_button` and of
    `Download`, by one rule: a relative address, or an `http(s)` one whose origin as a browser writes
    it is listed; without the State (the default) an absolute address is a `MarkupError` as before,
    now naming `DownloadSources`. A `Download` made from text is checked in the context it is made
    in, and again by `update`. The script of the page saves such a file through a hidden
    `iframe sandbox="allow-downloads"` (the click on the link of a `download_button` to another
    origin is taken over), which keeps the page and its event streams where a navigation would stop
    them in WebKit and replace the page by an error answer; `page_policy` adds `frame-src` of exactly
    the listed origins (none while there are none, and it reads the State from the context). The
    source has to answer `Content-Disposition: attachment`; an answer which is not one removes the
    frame and shows a toast, the new `Texts.download_failed_text`, which `ui.toast_region` carries
    (a `template`, only while origins are listed). A route of the site which redirects to the source
    is not supported, and a source which forbids framing fails in Safari - see Downloads of the
    documentation.
- Exported from `paive`: `on_changed` and `changed`, `HtmxLoading` (`page(htmx_config=)`),
    `HtmxSettings` (the type of `HtmxLoading.config`), `PageWidth` (`page(width=)`), `MAIN_CSS` and
    `MAIN_JS`.
- `ui.drop_zone`: a file field to which files are dragged, over a real `<input type="file">` - the
    files go with the form as with `ui.file_field` (`form(..., multipart=True)`, `read_multipart`),
    and without the script it is exactly that. With the script the chosen files are listed with
    their size and a button which removes each (also the files a browser restores in the input on
    Back/Forward), and a file of a type `accept` does not list, above `max_size`
    bytes or beyond `max_files` is refused with the reason in the error of the field.
    `max_files` is the number of files: `1`, the default, a single-file input (choosing again
    replaces the file, unless the choice is refused, which keeps it), `n > 1` an input which takes
    several, up to `n`, and `None` several without a limit; `0`, a negative number and a `bool` are
    refused. Texts: `prompt` and `remove_label` and the new `Texts` fields `drop_zone_prompt`,
    `drop_zone_remove_label`, `drop_zone_wrong_type`, `drop_zone_too_large` and
    `drop_zone_too_many`, whose placeholders are checked when the `Texts` is made (a literal
    `{{name}}` is refused, as in `json_editor_invalid`). Exported: `DROP_ZONE`, the `data-`
    attribute of the client script.
- Localization. `paive.application(localization=Localization(languages=[...], default="en"))`
    serves an application in several languages: the language of each request is chosen by a query
    parameter (`lang` by default, `parameter=`), else - for a request of htmx which is not a
    navigation (a boosted link or form, a restore of history) - by the same parameter of the page it
    comes from (`HX-Current-URL`), else the default; there is no cookie,
    no `Accept-Language` and no prefix of the path. A `Language` is the `Texts` of the language
    (its `lang` is the tag), its `Formats` and `content`, the application's own `State` of that
    language, which a handler reads with `ctx.state(Type)`; paive ships English only. The chosen
    language's `Texts` and `Formats` override those of the `ServerContext`, and it is in the context
    of the origin check's `403`, the error pages and the `500` page (`exception_handler` is run in
    it too). `Localization` refuses at start duplicate tags (any case), a `default` which is no
    tag, and a language whose `content` has other types than the default's. A handler resolved to
    an address (`Action(endpoint=handler)`, `address`) carries the parameter unless the language
    is the default or the `Endpoint` sets it; addresses as text are not changed.
    `language_address(request, tag)` is the address of the current page in another language, for
    a language switch; it always names the language, the default one too. `Language.content_of(Type)`
    reads one of its `content` states. `ui.nav_list` and `ui.nav_tabs` compare addresses without
    the parameter of the language, and the home link of an error page keeps it. Exported: `Localization`, `Language`, `language_address` and
    `localization_middleware` (the middleware, for an application not made by `paive.application`).
- Route handlers as addresses. Where paive takes an address, an application may pass the handler of
    a route instead of text: `Action(endpoint=greet)` for `Route("/greet", greet)`, or
    `Endpoint(task_detail, task_id=7, query={"tab": "history"})` for `Route("/tasks/{task_id}",
    task_detail)`. The new `routing()` middleware (`paive.application` adds it itself; an
    application built with `haiway.starlette.application` gives `middleware=[routing()]`) keeps the
    routes of the request in its context, and `address(target)` resolves a handler or an `Endpoint`
    to the path of its route - below the mount prefix and the root path - with the query encoded,
    refusing with a `MarkupError` a handler without a route (a wrapped one, for instance), routed
    more than once with the same path parameters, mounted with path parameters, or an application
    without `routing()`. Exported: `Endpoint`, `Address` (`str | Handler | Endpoint`, the type of
    every address parameter), `Handler`, `address` and `routing`. `Action` and `Suggestions` take an
    `Address` as `endpoint`; the `method` of an `Action` is inferred from the route of a handler or
    an `Endpoint` when it takes exactly one (`HEAD` apart), and is still required for an address as
    text - now refused by a `MarkupError` where it was a `ValidationError`, and for a text a type
    checker refuses it as before. Addresses as text work as before. A `Handler` is a coroutine
    function, a function (which Starlette runs in a thread) or a class based endpoint. The `query`
    of an `Endpoint` is a mapping, empty for none, whose values are a text, a number or a sequence
    of them for a repeated key (`{"tag": ["a", "b"]}` is `?tag=a&tag=b`);
    `Endpoint.updating(name=...)` replaces a path parameter. A path parameter is written as one
    segment - a text with a `/` is refused - and a route with a path parameter named `handler`,
    `params` or `query` is not an address. The same handler routed under several mounts is resolved
    below the mount serving the request; routes below a `Host` are refused.
- Every address parameter of the components is an `Address`: it takes a handler or an `Endpoint`
    as well as text, resolved through the `routing()` middleware where the attribute is written.
    The `endpoint` of `ui.form`, `ui.filters`, `ui.search`, `ui.pagination`, `ui.load_more`,
    `ui.chat_composer` and `ui.editable`, the `endpoint` and `cancel_endpoint` of `ui.edit_form`,
    the `preview_endpoint` of `ui.markdown_editor`, the `validate_endpoint` of `ui.field`, `ui.select`,
    `ui.text_area`, `ui.combobox` and the other fields, the `href` of `ui.link`, `ui.link_button`,
    `ui.list_row`, `ui.logo`, `NavItem`, `Crumb` and `MenuLink`, the `endpoint` of `NavTab` and
    `LazyTab`, and the `current` of `ui.nav_list` and `ui.nav_tabs`, which is compared as text with the
    `href`s as resolved: a handler matches the same handler or the root-absolute address it
    resolves to (with mount and root path), and never a relative text address such as `"tasks"` -
    a `current` no item leads to is refused with a hint when that may be the cause. Text works as
    before; the
    `method` of a `form` is still given. The showcase uses handlers for its addresses. Left as
    text: static assets (`ui.image`'s `src`, the `src` and `icon` of `Branding` and `Logo`), the
    URLs of `Redirect`, `Location`, `PushUrl` and `ReplaceUrl` (`address(...)` writes one from a
    handler), `Action.push_url` and the absolute URLs of `PageMeta`.
- A handler is checked against the method its request uses: besides `Action`, the `endpoint` of
    `ui.filters` and `ui.pagination`, the `endpoint` of `NavTab` and `LazyTab` and every
    `href` (`ui.link`, `ui.link_button`, `ui.list_row`, `ui.logo`, `NavItem`, `Crumb`, `MenuLink`)
    are `GET`s, and a handler whose route is known not to take `GET` (a `POST` only one) is refused
    with a `MarkupError` when rendered, not answered with `405` at the click. A handler routed as a
    bound method (`Route("/x", obj.handle)`) is found by `address`. Outside a request a handler
    says it is resolved only while a request is served; without the `routing()` middleware it
    names the middleware. `ui.nav_list` resolves each item once.
- A page-level side column for the main navigation: `page(side=PageSide(...))` and `PageSide`
    (exported by `paive` and `paive.pages`; `content`, `menu_label`). Applications had to put
    their main navigation in the side pane of a `ui.split_view`, which is inside `<main>`, so the
    `nav` landmark was nested in `main`, and on a phone hundreds of pixels of links came before the
    content. `side` is now written before the `main`, outside it, in a `header#side`, the banner landmark (the id `side` is
    taken by the page, as `main` is); from 900px it is a sticky 16rem column beside the `main`,
    under 900px it is collapsed behind a Menu button, written after the skip link, which opens it as
    a drawer (a native popover; the page script only keeps `aria-expanded` of the button and moves the focus into the drawer). `PageSide.menu_label` is the text of the
    button, the new `page_menu_label` of `Texts` (`"Menu"`) by default; empty content and an empty
    label are refused. The links of the side are meant to be full or boosted navigations. Without
    `side` a page is written as before. `ui.split_view` stays for a side pane within the content.
- Accessible combobox and multi-select, as progressive enhancement of native controls.
    `ui.combobox(label, *, name, options=(), suggestions=None, value=None, custom=False, ...)` is
    one of many options and `ui.multi_select(label, *, name, options=(), suggestions=None,
    values=(), custom=False, ...)` any number of them, shown as chips. The native control owns the
    value and is what a form sends (a `select`; an input with a `datalist` for a `custom`
    combobox; a `select multiple`, which sends a repeated key for `read_form_values` and `bind_form`
    `Sequence` fields), so without the script it works as it is. With the new client module
    `combobox.js` a text input and a listbox popup (the WAI-ARIA combobox: `role="combobox"`,
    `aria-expanded`, `aria-controls`, `aria-activedescendant`; the focus stays in the input;
    `ArrowDown` and `ArrowUp` open and move, `Enter` chooses, `Escape` closes then clears,
    `Backspace` in an empty multi-select removes the last chip) stand in for it, and a form reset
    puts the widget back. `value` and `values` are texts or `Option`, which carries the label of a
    value which is none of the options - allowed with `custom=True` (typed) or `suggestions`,
    otherwise a `MarkupError` - and such a value is added to the `select` as a selected option.
    `Suggestions(endpoint=, delay=0.3)` makes the input ask an endpoint with `GET` as the typing
    pauses, the text in the parameter `QUERY_PARAM` (`"query"`), and the endpoint answers
    `ui.suggested(options, *, empty=None)`. `required` writes the mark and `aria-required` only (a
    hidden native `required` would stop the form silently), so the server checks it. The label
    belongs to the control the user sees: the script gives the widget input the `id` of the field.
    New texts: `combobox_empty`, `multi_select_empty`, `suggested_empty` ("No results"),
    `multi_select_remove_label` ("Remove {label}"), `multi_select_added_text` and
    `multi_select_removed_text` ("{label} added", "{label} removed"); new constants `COMBOBOX` and
    `QUERY_PARAM`, new value `Suggestions`. A value given twice to `multi_select(values=)` is chosen
    once, the first counting, as in a `checkbox_group`. The script moves `aria-invalid` and
    `aria-describedby` from the hidden native control to the input of the widget, and the focus
    after a refused form skips hidden controls, so it never lands on the native one.
    A combobox always shows the label of an option, its value only when it has none: in the
    `custom` mode too, where the script adds a hidden input which takes the `name` and sends the
    value of the chosen option, or the text typed. Without the script a `custom` combobox shows and
    sends the value. The text input of a `custom` combobox carries `data-combobox-label`, the
    label of its value. With the script that text input has no `name` (the hidden input has it):
    an `hx-include` aimed at its id sends nothing - include the wrapper or the form - and the
    request for suggestions sends the text as `query` only. Typing the label of an enabled option
    (in any case) or its value chooses that option, as in `ui.multi_select(custom=True)`; the
    hidden input follows the `disabled` state of the text input. The widget does not act on Enter,
    Escape or the arrow keys while an input method composes text (Safari reports those keys with a
    key code of 229).
- Row selection with bulk actions for `ui.table`. `Selection(form=, name="selected", selected=,
    scope="shown"|"all")` makes the table's first column checkboxes (a select-all box in the head,
    one per row, named "Select" and the text of the row's first cell), each sending `name=<key>` to
    the form of the new `ui.bulk_actions(actions, *, selection, label=, status=, clear_label=)` by
    its `form` attribute; `BulkAction(label=, action=, variant=)` is a button of the bar. `Row`
    gets a `key`, required with a selection (a row without one, a bare sequence of cells or a
    repeated key is a `MarkupError`). The keys of `Selection.selected` with no row shown are hidden
    inputs of the same form, so a server can keep a selection across pages without a script. A
    `POST`, `PUT` or `PATCH` button sends the keys as a repeated field (`read_form_values`,
    `bind_form` as a `Sequence[str]`); a `GET` or `DELETE` button gets `[form="<id>"]` in its
    `include`. Nothing selected makes the buttons `aria-disabled` and the client script drops their
    requests. The new client module `selection.js` keeps the count (a polite status), the select-all
    box (partly checked), Shift ranges (click and Shift+Space) and puts the selection back on a
    table which was sorted, filtered or paged. A form holds at most 1000 fields, so a bulk action
    takes at most that many rows. `ui.table_rows(...)` writes the rows alone, for a fragment which
    adds rows to a table. The checkbox of a row has the id `<form id>-row-<key>` and its first cell
    `<form id>-cell-<key>`, so the keys `x` and `x-cell` never meet. The keys of
    `Selection.selected` are checked as `Row.key` is. After a request of the bar which succeeded,
    a bar which the answer did not replace (outside the swapped table) has its kept inputs removed
    and its rows unchecked, so the keys acted on are not sent again; with the scope `shown` the
    script drops only the keys it restored itself, never a kept input the server wrote. New texts: `table_select_label`, `table_select_all_label`,
    `bulk_actions_label`, `bulk_actions_status` and `bulk_actions_clear_label`; new constants
    `SELECTION` and `SELECTION_SCOPE`, new type `SelectionScope` (`"shown"` or `"all"`, exported by
    `paive.components`).
- `Branding` gets an `icon` and a `logo`, which the library uses. `Branding(icon=)` is the address
    of the favicon, written as `<link rel="icon">` by every page which gives no `PageMeta.icon` of
    its own (which still wins; with neither, the empty icon stays). `Branding(logo=Logo(src=, alt=,
    dark_src=None, size=None))` (`Logo` is exported by `paive` and `paive.branding`)
    describes the logo of the application: `alt`, its name for assistive technology, is required
    and not blank, `size` is the `(width, height)` of the image, both positive, the addresses follow the
    policy of images (https or relative). The new `ui.logo(*, href=None, size="medium", id=None)`
    renders it as an image loaded at once (never lazily) with the size reserved, `small`, `medium`
    or `large` being a height of `1.5`, `2` or `3rem`; with a `dark_src` there are two images and a
    stylesheet rule shows one per scheme, by the same rules as the tokens (the system preference
    unless `data-theme` forces a scheme), the other being `display: none`, so only one `alt` is
    read; with `href` it is a link named by the `alt`; without a logo in the branding it renders
    nothing. New type `LogoSize`. Neither changes `assets/paive.css`.
- `ui.pagination` takes an `id`: written on its `nav`, with the ids of its buttons derived from it
    (`<id>-previous` and `<id>-next`) instead of from the `target`, so two paginations of one
    target (above and below a list) render. Without an `id` nothing changes, including the refusal
    of repeated ids.

- `paive.formatting.percent(fraction)`: a whole percentage, halves rounded up, finite values only.
- `paive.formatting.Formats` (also `paive.Formats`): the conventions numbers, dates and moments are
    written in - `time_zone` (an IANA key, checked when made; `UTC` needs no time zone database,
    another zone needs `tzdata` on Windows), `decimal_mark`, `group_mark`, `date_order`,
    `date_mark`, `clock` (`24h`/`12h`) and `zone_shown` (the zone as `UTC` or `UTC+01:00`). Equal
    decimal and group marks are refused. It is read from the context (`ctx.scope(..., Formats(...))`),
    the default being today's output exactly (`2026-01-31 08:05 UTC`, `1 234.5`), and a
    `formats=` of a call wins. There are no named locales and no names of months or weekdays:
    they need CLDR data, a dependency paive does not have.
- `number`, `decimal`, `moment` and `time_of` take `formats=`; `decimal` takes `grouped=` as well;
    `paive.formatting.day(date)` writes a date by `date_order` and `date_mark`. The `datetime` of
    `time_of` stays UTC whatever the formats are. `percent` has no decimals and takes none.
- `ui.progress`, `ui.meter`, the default value format and the shares of the charts and the time of
    `ui.chat_message` follow the `Formats` of the context. The numbers of an SVG path never do.
- `paive.texts.Texts` (also `paive.Texts`): every default text the components, `page`, `Guard` and
    `bind_form` write, one field each, named `<component>_<parameter>` (`table_empty`,
    `dialog_close_label`, `pagination_status`...), with `chart` (a `ChartText`) and `binding` (a new
    `BindingText`, also `paive.BindingText`: `missing`, `missing_choice`, `invalid`, `invalid_int`,
    `invalid_float`, `invalid_date`, `invalid_datetime`, `invalid_time` and `invalid_choice`). Put
    one in the context (`ctx.scope(..., Texts(...))`), per request or for a server, to write the
    library in another language. A template (`{count}`, `{number}`, `{label}`, `{reason}`) is checked
    when the `Texts` is made: only the placeholders its field documents, no format specification.
    `Texts.lang` (`"en"`) is the language of the texts: the default `lang` of a page and the
    language of an error page.
- `formatting.percent` takes `places` (0 by default), so a percentage may have decimals, written
    by `decimal` (not grouped) with the decimal mark of the `Formats` of the context. The charts use
    it (`places=1`), so every percentage paive writes follows one rule.

- `ui.checkbox` takes `required` (the native attribute and the mark of a `ui.field`) and
    `disabled`; `ui.switch` takes `required` and `action`: a change sends the request with the
    switch, the newest request replacing a running one, as for `ui.segmented`.
- `ui.multi_select` takes `placeholder`, as `ui.combobox` does.
- `ui.icon_button` takes `class_`, and `ui.link_button` takes `id` and `data`, so the three buttons
    offer the same keywords where HTML allows; `ui.open_dialog` takes `size`, `class_`, `id` and
    `data`, as the other buttons do - no `disabled`, as a disabled invoker would never open the
    dialog.
- `ui.filters(trigger=)` takes a `Trigger` or a `Poll`, as `Action.trigger` does, and
    `ui.error_summary(ids=)` takes a `Target` as well as an id.
- `Term(name, value)`, the item of `ui.key_values` for a name which repeats, and
    `DiffGutter(old, change, new)`, the headings of the gutter of `ui.text_diff`, both exported;
    `Texts.code_block_copy_label` (`"Copy"`).
- `ui.region(*children, id, label=None, live="polite")`: the element a request swaps into (the
    `target` of a `ui.search`, a list a filter replaces) - a `div` with the id and `aria-live` (none
    for `"off"`), a named `role="region"` only when given a `label`. `Collapse` (`"never"` or
    `"narrow"`), the type of `collapse`, is exported.
- The containers take an `id` of their own (`str | Target | None`, checked by the one rule of
    ids): `card`, `columns`, `stats`, `button_group`, `scroll_area`, `vstack`, `hstack`, `flow`,
    `grid`, `disclosure`, `accordion`, `toolbar`, `header_bar`, `split_view`, `list_view`, `message`
    and `empty_state`.
- `ui.steps(current="finished")`: a finished process, every step done. `current` is
    `int | Literal["finished"]`; a `bool`, or an index outside of the steps, is a `MarkupError`.
- `NavTab(push_url=)`: the page address of a tab, pushed into the history when the tab is chosen,
    so the tab survives a reload and Back and Forward; the route at that address renders the whole
    page with the tab current. `ui.nav_tabs(current=)` matches a tab by its `push_url` as well as by
    its `endpoint`.
- Error answers. `error_response(request, status_code, /, *, text=None)` is the one place which
    decides how a failed request is answered: a request which is not made by htmx, a boosted one
    (`HX-Boosted: true`) or one which replaces the body (`HX-Request-Type: full` with an `HX-Target`
    of `body` or `body#<id>`) gets an error page (`page` with a heading, the message and a link to
    the start of the application), any other request of htmx - a partial one, also one which only
    selects with `hx-select` - gets `refusal(...)`, and both carry the status and are never cached.
    `refusal(text, /, *, status_code)` is an error toast answered with `HX-Reswap: none`, so htmx 4
    swaps nothing and the toast lands in the toast region of the page. `error_handlers()` is what to
    give as `exception_handlers`: one for `starlette.exceptions.HTTPException`, keeping the headers
    of the exception (`Allow` of a `405`); `server_error(request, exc)` is for the
    `exception_handler` of Haiway's application, answering `500` without the exception and with a
    plain text `500` should the error page itself fail. The words are `Texts.errors`, the new
    `ErrorText` (an `ErrorWording` - `title` and `message` - for `not_found` `404`, `forbidden`
    `403`, `method_not_allowed` `405`, `too_large` `413`, `client_error` any other `4xx` and
    `server_error` `5xx`, and `home_label`); an error page is in the `Texts.lang` of the context.
    Exported: `ErrorText`, `ErrorWording`, `error_response`, `refusal`, `error_handlers` and
    `server_error` (the last four also from `paive.serving`).
- `same_origin(*, trusted_origins=())`, a middleware which refuses a request which changes
    something and which another site sent - the check of Go's `http.CrossOriginProtection`:
    `GET`, `HEAD` and `OPTIONS` pass; otherwise `Sec-Fetch-Site` decides (`same-origin` and `none`
    pass, anything else only for a trusted `Origin`), else `Origin` must have the host and port of
    `Host` or be trusted, and a request with neither header (not a browser) passes. A refusal is a
    `403` answered by `error_response`. A malformed trusted origin is a `ValueError` when the
    middleware is made, as is one with the default port of its scheme (`https://x:443`, which a
    browser never sends) or a host which is not ASCII (write it in punycode). Behind a proxy over
    plain HTTP the proxy has to forward the original `Host`. It returns `SameOrigin`, a
    `starlette.middleware.Middleware` of its own type (exported), which is what `application` takes
    as `origin_check`.
- `application(context, /, *, routes, middleware, origin_check=same_origin(), exception_handler,
    **extra)`, Haiway's application with what paive needs wired in: the `shared_routes()`, the
    `routing()` middleware and the `origin_check: SameOrigin | None`
    (`same_origin(trusted_origins=(...))` to trust
    other sites, `None` to leave the check out), `error_handlers()` merged with the
    `exception_handlers` given (the application's own win) and `server_error` as the
    `exception_handler`. `debug` is `False` unless given - Haiway turns it on by default, and
    Starlette's debugging response shows the traceback. It refuses with a `ValueError` an
    `origin_check` which is not a `SameOrigin` (or `None`), `routes` or `middleware` which already hold `routing()`, `same_origin()` or a route of `shared_routes()`, `exception_handlers` of
    `Exception` or `500` (use `exception_handler`), and a `lifespan` (the context owns it: put
    what starts and stops with the server into the `ServerContext`).
- Typed date and time fields: `ui.date_field(label, *, name, value: date | None, min, max, step: int
    | None, ...)`, `ui.time_field(..., value: time | None, min, max, step: float | None)` and
    `ui.datetime_field(..., value: datetime | None, min, max, step: float | None)`. They are
    `ui.field(type="date" | "time" | "datetime-local")` with the values written for you
    (`2026-01-31`, `09:05`, `2026-01-31T09:05`), and take the `id`, `required`, `autocomplete`,
    `autofocus`, `hint`, `error`, `readonly`, `disabled` and `validate_endpoint` of `ui.field`.
    `step` is in days for a date and in seconds for the others; seconds are written when the `step`
    is below a minute or a value has some. A `datetime` without a time zone is UTC and one with a
    time zone is converted, both written as the wall clock of the `time_zone` of the `Formats` of
    the context, as `datetime-local` has no zone, and `date_field` writes the date on that wall
    clock too. A `min` after the `max` (compared as moments, so an hour which the clocks repeat is
    no reversed range) and a `step` which is not above zero are refused with a `MarkupError`; a
    `value` outside the range is written as it is. A `time_field` takes a `min` after its `max`: a
    range over midnight (22:00 to 06:00). `ui.field(type="date")` with text values works as before.
    The showcase uses them: a due date of a task, and the lab.
- `ui.graph`: an interactive display of a directed graph. The application gives the nodes
    (`GraphNode`: `key` - 1 to 32 letters, digits, underscores or hyphens, `label`, the accessible
    name, and `content`, any node, the label as text when left out) and the links (`GraphLink`:
    `start` and `end`, the keys of two nodes, an optional `label` drawn on the arrow, a `tone` and
    a `line`, `GraphLine`: `"solid"` or `"dashed"`); the library lays them out in ranks, `direction`
    (`GraphDirection`: `"down"` or `"right"`) the way they run, and the new client module `graph.js`
    draws the arrows, with arrowheads, over the nodes - a link back to an earlier node is drawn too,
    and, while a node is hovered or has the focus, steps back everything but the node, its
    neighbours and the links which touch it. A hidden list in each node says where its links lead
    (the new `Texts` fields `graph_links_label`, `graph_link_text` and `graph_link_labelled_text`),
    and is what the script draws from. A duplicate key, a link to no node or to its own node, and a
    `live_endpoint` without an `id` (unless the graph is the root of a view, which gives one) are
    refused with a `MarkupError`. `live_endpoint` connects it to a server-sent event stream whose
    messages, each the very same `ui.graph(...)` call, `live_endpoint` included, are morphed onto the root
    (`outerMorph`; the root carries the connection, no wrapper); `update(view(...))` replaces it
    whole and keeps the focus only on controls with an id. The graph is a focusable `region`, so
    it scrolls by the keyboard; links at one edge of a node are spread along it; `{end}` is
    required in `graph_link_text` and `graph_link_labelled_text`, and the link texts can be given
    as the parameters `links_label`, `link_text` and `link_labelled_text`. Exported:
    `GraphNode`, `GraphLink`, `GraphDirection`, `GraphLine` and `GRAPH`, the `data-` attribute of
    the client script. The rule of the keys of a view (`[A-Za-z0-9_-]{1,32}`) is now shared with the
    keys of the nodes.
- `ui.timeline` and `ui.timeline_entries`, with `TimelineEntry` (`title`, `at`, `description`,
    `actor`, `icon`, `tone` - a `Tone`, `"info"` by default - and `content`) and the `TIMELINE`
    constant: a list of dated entries, newest first, grouped by day (the days of the time zone of
    the `Formats` in the context), with a heading of `heading_level` before the first entry of each
    day. `more_endpoint` ends the list in a `ui.load_more` which pages in older entries - the
    address answers with `ui.timeline_entries(..., more_endpoint=...)` - and `live_endpoint`
    connects it to a server-sent event stream whose messages, each a `ui.timeline_entries(entry)`,
    are put at the top; the new client module `timeline.js` keeps the day headings right after every
    swap and announces the newest live entry through a hidden polite status beside the list. The
    showcase `/activity` page uses it in place of its hand built feed.
- Placement: a handler decides where its answer goes, and application code writes no element id and
    no swap. `update(*changes, status_code=200, navigate=None, changed=None)` answers with
    `<hx-partial>` elements: each element with an `id` replaces the element of that id
    (`outerHTML`), `Remove(target=...)` takes one out, and an element which places itself (a
    `ui.toast`, `hx-swap-oob`) is passed on at the top level. The response carries `HX-Reswap:
    none`, so the element which asked, with a target of its own or without, is left alone, and the
    headers of `fragment_response`; `changed` is the key of `changed(key)`, announced as the event
    `on_changed` listens to. Nothing to change, an id twice, an element without an id, a text and a
    fragment are a `MarkupError`. `@view` (or `@view(name=...)`) turns a function returning one
    element into a `View`, callable as the function is (the types of its parameters are kept) and
    returning the element with its `id` set: the name of the function and a short hash of its
    module and qualified name (`greeting-2fd13b`), `name` where the id has to be pinned.
    `View.keyed(key)` makes a `KeyedView`: `key` computes the key from the first argument of the
    view (`task_row.keyed(lambda task: task.id)`; its type is taken from the parameter), and the id
    has the key after it (`task-row-1a2b3c-7`) - a number, or a text of letters, digits,
    `-` and `_` (32 at most), as it is, and any other text the hash of its bytes (the same in every
    process); a tuple of numbers and texts is joined with `-`, anything else is a `MarkupError`, as
    is keying a view without a first positional parameter. `KeyedView.target(key)` takes the key
    itself, of the type `key` returns.
    A component which is the root of a view is
    made again with the id of the view (every other `ui` component with an optional `id` does it),
    so
    what it derives from its id is written for it - `ui.section` as a root has its `<id>-title`
    and `aria-labelledby` - and the function of the view runs once; a component which must have an
    `id` (`ui.region`) is given `id=view.target(...)`, and any other root gets the id set. An
    element with another id, or not an element, is a `MarkupError`; so is a component whose `id`
    names its control and not its root (`ui.field`, `checkbox`, `select`, `combobox`, the editors
    and the other fields), which goes inside a container instead. `update` refuses an element
    placed out of band inside a changed element. `View.target()` and `KeyedView.target(key)` give
    the `Target` of the element, for `Remove`, `Action(busy=...)` and the like. Exported: `update`,
    `Remove`, `view`, `View`, `KeyedView`. A partial whose target is not in the page is warned of in
    the console, naming the selector.
- `Action(busy=Target)`: the element which is marked `aria-busy` while the request runs, instead of
    the target of the request - for an answer which places its parts by itself. Written as
    `data-busy` of the control; `Action.attributes()` gives it as `data`, so it returns the new
    `ActionAttributes` (exported by `paive.components`), a `HxAttributes` with `data`.
- `Row(id=...)` of `ui.table`: the `id` of the row element (`str | Target`, by the one rule of ids),
    so an answer can take a row out with `Remove(target=...)`.
- A form built from a `State`. `form_values(state)` (exported from `paive`) is the other direction
    of `bind_form`: the keys and texts a form showing `state` sends, exactly what `bind_form` reads
    (a `Sensitive` field is left out). `ui.fields_of(kind, labels=, value=, errors=)` writes one
    control for each field, by field name, in the order of the `State`: a text input, a password
    input for a `Sensitive` text, number inputs, a checkbox, the date, time and datetime inputs, a
    `select` for a `Literal` or an enumeration (a group of checkboxes for a `Sequence` or `Set` of
    them), and a `select` or a group of checkboxes for a `str`, `int`, `UUID` or `Sequence[str]`
    which is given options. The words are `labels`, by field name or form key, every field one -
    a text or the new `FieldText(label=, hint=, placeholder=, options=)` (exported by
    `paive.components`), never taken from the attributes. `value` is `None` (the defaults), an
    instance or the raw submission, redisplayed as typed. `ui.model_form(kind, endpoint=, labels=,
    ...)` is the whole form: the message and the summary of a `FormErrors`, the controls and a
    submit button (`submit_label`, else the new `Texts.model_form_submit_label`, "Save"); with an
    `id` its controls are `<id>-<key>`, so two forms in one page never share an id. `FormErrors` is
    also exported by `paive.components`, as `model_form` takes it. The showcase builds its service
    form with `model_form` and a profile form of the lab with `fields_of`.
- `ui.error_summary(id=)`: the id of the summary, `pv-error-summary` when not given (its title is
    `<id>-title`), for two forms in one page.

### Changed

- paive requires haiway `~=0.68.1` (was `~=0.65.0`). haiway 0.66 refuses a mutable default of a
    `State` attribute, reads no number from a text in validation and runs every `Verifier` of an
    attribute; haiway 0.68 binds a jobs runtime in the lifespan of `ServerContext`, which has to be
    left in the task it was entered in, as a server does. paive follows them with no change to its
    own API - `bind_form` reads `int` and `float` fields as before.
- `bind_form` refuses with a `TypeError` a `Literal` or an enumeration whose choices a form sends
    as the same text (`Literal[1, "1"]`) or as a blank (`Literal["", "a"]`), as it does any type it
    cannot read. A key of `messages` which names a field twice, by its name and by its alias, is a
    `TypeError` too.
- A swap no longer leaves a gap between inserting new content and wiring it. The default of htmx's
    `defaultSettleDelay` is now `0` in the `htmx-config` of a page (htmx: 1 ms; an application may
    still set it with `HtmxLoading(config=...)`): with 1 ms, content which shares ids with what it
    replaces was visible but not wired for a task - a click on its button was a native submit -
    and the focus moved a second time after it. A side effect: htmx no longer carries `class`,
    `style`, `width` and `height` over to an element of the same id while settling.
- The focus of swapped-in content is owned by the client script: the `autofocus` of content which
    is swapped in (the error summary after a refused form) is taken off before it goes in, and the
    first such element is focused once, when the swap has settled, whether or not the focus was in
    the source of the request. The browser's own autofocus and htmx's second focus used to take
    the focus from what a user or a test had focused in between, so the text typed into a refused
    form could be lost. A page answered whole keeps the native `autofocus`.

- `page(lang=)` is `str | None`: `None`, the new default, is the `Texts.lang` of the context (`"en"`
    unless set), so a page written with `lang="en"` or without it is unchanged. An explicit value
    wins.
- **Breaking:** `Action.attributes()` returns `ActionAttributes`, a `HxAttributes` which may also hold
    `data` (the `busy` hint), where it returned `HxAttributes`. Code which spreads it into an
    element together with a `data` of its own, as in
    `htmx.button(data={"k": "v"}, **action.attributes())`, is refused by a type checker whether
    or not the action has `busy` (pyright: "Parameter data is already assigned"), and fails at
    runtime (the keyword is given twice) when it has `busy`. Migrate by merging:
    `attributes = action.attributes()`, then `htmx.button(**{**attributes, "data": {"k": "v",
    **attributes.get("data", {})}})`, or pass the `data` of the action and your own as one
    mapping. An `Action` without `busy` gives no `data`, so only code which uses `busy` and its
    own `data` together fails at runtime; the type checker asks for the merge in every case.
- `ui.confirm_dialog` accepts an `Action` without a `target`, to be answered with `update(...)`:
    its confirm button then asks for no swap (`hx-swap="none"`), so nothing of an answer is written
    into the dialog, which the click closes. An action without a target which asks for a swap
    other than `"none"` is a `MarkupError`.
- The client script treats the content which an answer placed by partials brings as it does the
    main swap's: when the focus was in what the answer replaced, it goes to what asks for it
    (`autofocus`: the error summary of a refused form) or else to the first invalid field, as
    for a form answered with `update(..., status_code=422)`, and the selection of a table is kept
    when the answer replaces
    the table by a partial. The new module `partials.js` warns of a partial without a target.
- **Breaking:** `bind_form` reads a `datetime` field sent without an offset (what `datetime-local`
    and `ui.datetime_field` send) as the wall clock of the `time_zone` of the `Formats` of the
    context, and binds an aware `datetime` in that zone - it was a datetime without a time zone
    before. With the default `Formats` (UTC) the value is the same moment, now aware; a text with
    an offset is kept as it was sent. A text without an offset which the clocks of that zone show
    twice (they go back) or never (they go forward) is refused as a field error, with the new
    `BindingText` messages `ambiguous_datetime` and `nonexistent_datetime`, not guessed.
- A failure of the server answered by `server_error` to a request of `ui.chat_composer` is a toast
    now (an error `refusal` with `HX-Reswap: none`): the toast is shown, the error under the text
    area is left empty and the area is not marked invalid, where the body of such an answer was put
    into that error and the area marked invalid.
- The fields `NavItem.href`, `Crumb.href` and `MenuLink.href`, and `NavTab.endpoint` and
    `LazyTab.endpoint` (see below), are typed `Address`: code which reads them gets a handler or an
    `Endpoint` where one was given, and turns it into text with `address(...)`.
- **Breaking:** the addresses of the components follow one rule - the main address is `endpoint`,
    others `<what>_endpoint`. `validate` of `ui.field`, `ui.select` and `ui.text_area` is
    `validate_endpoint` (so is the one of the new `ui.combobox`); `NavTab.href` is `NavTab.endpoint` (the tab is a button
    sending a `GET`, not a link) and `LazyTab.load` is `LazyTab.endpoint`.
- **Breaking:** one size scale, `"medium"` in the middle. `Size` (`"normal"`, `"small"`) is
    `ButtonSize` (`"small"`, `"medium"`), the type of `size` of `ui.button`, `ui.icon_button`,
    `ui.link_button`, `ui.menu`, `ui.popover` and `ui.tooltip`, whose default is `"medium"` (`"small"` for
    `ui.tooltip`, as before); the
    export `Size` is gone. `TextSize` is `"small"`, `"medium"`, `"large"` (it was `"normal"` in the
    middle) and the default of `ui.text(size=)` is `"medium"`.
- **Breaking:** the muted line under a title is `description`: `ui.header_bar(subtitle=)` and
    `ui.list_row(subtitle=)` are `description=`, as `ui.section(description=)` is.
- **Breaking:** a reference to another element is `target`: `ui.toast(region=)` is
    `ui.toast(target=)`, a `str | Target` - a text is a CSS selector, a `Target` the element with
    its id - where it took only a `Target`. A text which holds a `:` (`#a:not(.b)`) is a
    `MarkupError`: htmx 4 splits the out-of-band swap at the last colon and would misroute the toast;
    give the element as a `Target`.
- **Breaking:** what is destructive is the `"danger"` variant, no flag: `ui.confirm_dialog(danger=)`
    is `ui.confirm_dialog(variant=)` (a `Variant`, `"danger"` by default: the look of the confirm
    button, and the focus starts on Cancel for `"danger"` only - `danger=False` is
    `variant="primary"`), and `MenuAction.danger` and `MenuLink.danger` are `variant`, a
    `MenuVariant` (`"default"` or `"danger"`, exported).
- **Breaking:** the controls at the end of a header are one name and type, `actions: Child`, as of
    `ui.section` and `ui.header_bar`: `ui.empty_state(action=)` is `actions=` and
    `ui.toolbar(end=)` (a sequence) is `actions=` (a child, still at the end of the row).
- `ui.select(placeholder=)` is `str | None = None`, as of `ui.field`, `ui.text_area` and
    `ui.combobox`; `None` is the empty first option written as before.
- A table (`ui.table`, a Markdown table, `ui.text_diff`) which scrolls sideways fades at an edge
    with more content beyond it, so on a phone the columns past the edge no longer look cut off. A
    mask on the scrolling region driven by a scroll-driven animation (`base.css`, the
    `data-scroll-cue` attribute): no script, and a browser without scroll-driven animations keeps
    the plain region.
- **Breaking:** `Row.selected` is `Row.current` - it marked the current row (`aria-current`), not a
    selected one; "selected" now means the row selection above.
- **Breaking:** `ui.pagination`'s buttons have ids derived from the `target` (`<id>-previous` and
    `<id>-next`, where `target` is a `Target` or a `#id` selector), so the focus stays on the button
    which was used after the page is swapped; where the end of the pages disables the button, the
    focus goes to the enabled one beside it. They had no ids, and the focus moved to the first
    control of the list. A page with two paginations of the same `target` (one above the list, one
    below) now repeats the ids, which rendering refuses with a `MarkupError`; a `target` selector
    which is not `#<id>` derives none; an `id` of the pagination (see Added) is the way to have two.
- Rendering refuses a document or fragment in which an `id` occurs twice, with a `MarkupError` which
    names the id, both elements and where they are - and, for an id derived from a field name
    (`pv-<name>`), that two fields share a name. It applies to `render`, `page`,
    `document_response`, `html_response`, `htmx.respond`, `fragment_response` and each message of an
    event stream; ids inside inline SVG count, the content of a `template` does not. A page which
    repeated an id (and broke its labels and focus) now fails when it is rendered.
- Charts (`ui.bar_chart`, `ui.grouped_bar_chart`, `ui.line_chart`) scale to the room they have, up
    to 520px wide, and their text shrinks with the drawing (16 units of a drawing 480 wide: 10px at
    300px, 17px at 520px) instead of keeping its size and scrolling sideways. The
    scrolling `role="region"` wrapper with `tabindex="0"` around the drawing is gone; the figure,
    its text alternative and the "Show data" table stay.
- **Breaking:** `ui.table` needs a `label` (`label: str`, no longer optional). The scrolling
    wrapper is always a `role="region"` named by it - the table inside has no name of its own, so
    it is announced once - and keeps `tabindex="0"`.
- Every request of a control built with an `Action` (buttons, menu entries, the remove of a chip,
    overlays, `segmented`, sortable columns) is sent as `application/x-www-form-urlencoded`, also
    inside a `form(multipart=True)`, whose own submit stays multipart. They were multipart there,
    which `read_form` read as junk.
- `read_form` and `read_form_values` refuse a body whose `Content-Type` is not
    `application/x-www-form-urlencoded` (parameters such as `charset` are ignored; no type is
    accepted for an empty body) with a 400, `Malformed form: not urlencoded`. The warning event
    `paive.body.rejected` has the new reason `not_urlencoded`.
- `ui.progress` and `ui.meter` give the text which is shown as the `aria-valuetext` of the element,
    and write the same percentage for the same fraction (halves up: `0.125` is `13%`, where
    `ui.meter` wrote `12%`).
- A panel of `ui.tabs` is a Tab stop only while it holds nothing focusable: the client script
    removes its `tabindex` once it holds a focusable element (also after a `LazyTab` loaded it).
- The client script removes a toast, and times it by its `data-toast`, only at the end and the
    start of its fade (`pv-toast-fade`), not of any animation of the toast.
- Every text parameter of the components with an English default is `str | None = None`, and
    `None` means the text of `Texts` in the context (English where there is none) - the written
    defaults are byte for byte what they were. A text given to a call still wins. It covers the
    `label`, `empty`, `loading`, `title`, `status`, `more`, `invalid`... parameters of `table`,
    `code_block`, `json_view`, `json_editor`, `markdown_editor`, `editable`, `edit_form`, `link`,
    `tag`, `toast`, `steps`, `text_diff`, `chat_composer`, `typing`, `dialog`, `sheet`,
    `confirm_dialog`, `pagination`, `tabs`, `breadcrumbs`, `load_more`, `error_summary`, `loading`,
    `spinner`, `skeleton` and the four charts (`data_label`, `empty`, `text`, which is
    `ChartText | None` and takes `Texts.chart`), and `page(skip_label=)`, `Guard.no_script` and
    `no_script_notice(text=)`. The default of a parameter is no longer in its signature.
- `bind_form` words a failing field, when no `FieldError` and no `messages=` entry does, with
    `Texts.binding` (a `BindingText`) by what went wrong, instead of fixed English texts.
- **Breaking:** the `remove_label` of `ui.tag` is a template in which `{label}` stands for the text
    of the tag (`Remove {label}`; a name without `{label}` is followed by the text as before). A
    name with other braces must double them (`{{`, `}}`), and one with another placeholder is a
    `MarkupError`.
- **Breaking:** a template of `ChartText` which uses another placeholder than its own, and an empty
    head, are refused when the `ChartText` is made - a `ValidationError` naming the field - not when
    a chart is drawn (a `MarkupError`).
- **Breaking:** `Guard().no_script` is `None` (the text of `guard_no_script` of `Texts` where the
    page is rendered) - it was the English text, so a `Guard` compared with or read for it differs.
- The fields of `Texts` which name a control or are a message (every `*_label` which names a
    control, among them `table_select_label`, `table_select_all_label`, `dialog_close_label`,
    `sheet_close_label`, `pagination_label` and `breadcrumbs_label`, and every `BindingText`
    message) refuse a blank text, a `ValidationError` naming the field.
- **Breaking:** a template given to a call (`bulk_actions(status=)`, `json_view(more=)`, `text_diff(folded=)`,
    `pagination(status=)`, the `remove_label` of `ui.tag`, the texts of `multi_select`, the
    `invalid` of `json_editor`) is checked exactly as the field of `Texts` is, by one function: only
    the plain `{name}` placeholders, no specification or conversion (`{count:d}` is refused, where
    `bulk_actions(status=)` accepted it and the script left it unfilled). The `MarkupError` words
    it as the `ValidationError` of `Texts` does.
- `ChartText` is defined in `paive.texts`; `from paive.components import ChartText` still works.
- **Breaking:** `ui.field(step=)` is typed `int | float | Literal["any"] | None`, as
    `ui.slider(step=)` is, and checked the same way (above zero, finite): a step as text or a `bool`
    is refused; a subclass of a number (an `IntEnum`) is taken.
- **Breaking:** `ui.key_values` takes a mapping or a sequence of `Term`; the sequence of
    `(name, value)` tuples is gone.
- **Breaking:** `ui.text_diff(gutter=)` and `Texts.text_diff_gutter` are a `DiffGutter`, not a tuple
    of three texts. `ui.text_diff(added=, removed=, changed=)` are `added_text=`, `removed_text=` and
    `changed_text=`, and the `Texts` fields `text_diff_added`, `text_diff_removed` and
    `text_diff_changed` are `text_diff_added_text`, `text_diff_removed_text` and
    `text_diff_changed_text`.
- **Breaking:** the copy button of `ui.code_block` is switched on by `copy=True`; `copy_label=None`
    no longer means "no button" but the text of `Texts.code_block_copy_label`.
- **Breaking:** a text override given for a part which is not written is a `MarkupError`, no
    longer ignored: `copy_label` and `copied_label` of `ui.code_block` without `copy=True`,
    `new_tab_text` of `ui.link` without `external=True`, `remove_label` of `ui.tag` without `remove`,
    `select_label` and `select_all_label` of `ui.table` (and `select_label` of `ui.table_rows`)
    without a `selection`, `required_text` of `ui.checkbox_group` without `required=True`,
    `dismiss_label` of a `ui.toast` which fades, and `folded` of `ui.text_diff` with `context=None`.
- A negative `context` of `ui.text_diff` is a `MarkupError` (it was a `ValueError`), and so is a
    chart whose values span too small a range to draw (such as `5e-324`).
- `ui.json_block` and `ui.json_view` refuse `NaN` and the infinities with a `MarkupError`, as their
    documentation said, instead of writing them.
- The data table of a chart names its rows: its first column is `th scope="row"`. A numeric row
    header of a `ui.table` gets the tabular digits of a numeric cell.
- **Breaking:** every accessible name a component writes is refused with a `MarkupError` when it
    is empty or only whitespace, with one wording ("<what> needs a name, not an empty text"): the
    labels of groups, toolbars, regions, tables, lists, navigations and fields, the legends, the
    titles of cards, sections, dialogs and charts, and the texts of icon-only, close, remove, copy
    and send buttons. Before, some components refused an empty name each in its own words and
    others wrote an empty `aria-label` or `<label>`, leaving the element unnamed;
    `ui.card(title="")` raises where it dropped the heading. An optional name is checked only when
    given: leave it out instead of passing an empty text. The name of an item is checked where it
    is owned, by its type, so a blank one cannot be built (a `ValidationError`): `Option.label`,
    `OptionGroup.label`, `NavItem.label`, `NavSection.title`, `Crumb.label`, `Tab.label`,
    `LazyTab.label`, `NavTab.label`, `BulkAction.label`, `AccordionItem.title`, and the `label` of
    `MenuAction` and `MenuLink` (when a text). The label of `ui.button`, `ui.link_button`,
    `ui.menu`, `ui.popover`, `ui.open_dialog` and `ui.tooltip`, the title of `ui.header_bar`, the
    summary of `ui.disclosure` and the text of a `ui.tooltip`, the labels of `ui.spinner`,
    `ui.skeleton` and `ui.loading` are refused when they are a blank text; a node is not looked into.
- **Breaking:** a refused message of `ui.chat_composer` is an error of the composer, not an answer
    in the log: `ui.chat_composer` takes `error`, and the body of any answer which is not `2xx`
    (`4xx` and `5xx`) is put into the error element of its text area (`<area id>-error`,
    `hx-status:4xx` and `hx-status:5xx`), never into the log or over
    the text typed. Answer a refusal with
    `fragment_response(htmx.fragment("Write a message first."), status_code=422)`. The composer is
    now the `form` itself (it was a `div` around it) and always writes the empty error element,
    which the text area is described by; the page script marks the area `aria-invalid` after an
    answer which is not `2xx`, and after a `2xx` empties the element and removes the mark. A failed send (an answer which is not
    `2xx`, no answer) puts the sent text back into the area when it is still empty, the caret at its
    end.
- **Breaking:** `ui.toast_region` is no longer one polite live region: an alert (`role="alert"`)
    inside it was a live region nested in another, which browsers announce inconsistently. The
    region is a container with no `aria-live`, holding one polite live region
    (`data-toast-statuses`, present from the start) where status toasts go; alerts are put into the
    container itself, beside it. `ui.toast` sends a status to `<target>>[data-toast-statuses]` and
    an alert to the target, so a `target` given as text must hold no `,` as well as no `:` (a
    `MarkupError`); a `Target` always works. The `target` has to be a `ui.toast_region`: a status
    toast sent to any other element is dropped. Styles and scripts of an application which relied on
    the region being the live element (a `#toasts[aria-live]` selector) need the new structure.
- `ui.chat_composer` shows the answer of a `5xx` as its error too (`hx-status:5xx`), as it does a
    `4xx`: a server failure is never appended to the log as a message.
- The example showcase uses `paive.refusal(text, status_code=...)` in place of its own helper.
- **Breaking:** any absolute URL in `hx_push_url`, `hx_replace_url` and the `push:`/`replace:`
    settings of `hx-status` is now refused, one of the site itself too - the `local` policy allows
    no scheme, and browsers refuse an address of another origin. 0.1.0 accepted an absolute
    `http(s)` URL there, so an `Action(push_url=)` with one is refused too.
    Only a relative or root-relative address is accepted (and `true`/`false` where they apply), as
    `PushUrl` and `ReplaceUrl` already did.
- **Breaking:** a trigger (`hx_trigger`, `htmx.trigger`) is refused when `js:` or `javascript:` appears anywhere
    inside a part, in any case. A part which started with either was refused before, in any case;
    inside a part only a lower-case `js:` was, and `javascript:` was not.

### Fixed

- `same_origin` refuses a trusted origin which can never be the `Origin` of a request, and which
    before silently never matched: a port with a leading zero or none (`https://x:08443`,
    `https://x:`), an empty label (`https://a..b`), a wildcard (`https://*.example.com`), an IPv6
    address not written as a browser writes it (`http://[0:0::1]`, `http://[::ffff:1.2.3.4]` - write
    `[::ffff:102:304]`), an IPv4 address not in canonical dotted form (`https://01.2.3.4`,
    `https://0x7f.0.0.1`), a character other than a letter, a digit, a hyphen or an underscore in
    the host (`https://a~b.example`). An IPv6 origin as a browser writes it (`http://[::1]:8000`) is accepted,
    and the error names what is wrong.
- A field of a plain `Enum` (not a `StrEnum` or an `IntEnum`) never bound with `bind_form`, though
    enumerations were supported: its options are now read by the text of the value
    (`str(member.value)`), as those of a `Literal`.
- `event_stream_response` closes the `messages` it was given when the stream ends before they do
    (the client went away, a message did not render), so an async generator which holds a
    connection or a scope runs its cleanup at once instead of when it is collected.
- The parts of a `ui.card` which have no margin of their own - a stack, a button group - touched
    each other. A card now sets its parts apart by `--pv-gap`, as a stack does; a paragraph keeps
    its own margin, which collapses with it, and the part under the title keeps the title's spacing.
- In Safari (WebKit) a mouse click did not focus the control, so the focus was not moved after a
    swap (edit in place, an invalid field after a save, paging), and a dialog which was closed did
    not give the focus back to its opener. The page script now focuses the clicked control where the
    browser does not, so every browser behaves alike.
- `ui.markdown_editor` hid every `label` in its panels, so the task list items of a preview
    vanished, and its visible label could not be clicked. The label is now one real `label` above
    the tabs, for the text area, and no style hides anything.
- The Format button of `ui.json_editor` no longer drops an error of the server which formatting did
    not resolve (only an edit of the text does), and the check which follows the typing does not run
    for an editor which has left the page.
- Positioned panels (tooltips, menus, popovers, combobox lists) no longer trip the content security
    policy or lose their place when htmx swaps the region around them.
- A popover closed by Escape gives the focus back to its button in WebKit too, which does not
    focus a button on a click and so had no element to restore the focus to.
- `ui.select` and `ui.radio_group` raised a `MarkupError` on `value=""`, which is what a refused
    form echoes for a control left at its placeholder. An empty text is now no value for every
    single-choice control (`ui.select`, `ui.radio_group`, `ui.combobox`, `ui.segmented`), by one rule.
- `ui.checkbox_group` and `ui.radio_group` accepted a selected value whose option is disabled and
    wrote it `checked disabled`, which a browser does not submit, so the value was lost on save.
    They refuse it with a `MarkupError`, as `ui.select` and `ui.combobox` do; a locked choice which
    has to be sent goes in a hidden input.
- `ui.open_dialog(load=...)` opens the dialog at once while the request is still running, so a
    reused dialog showed its previous content until the answer arrived (and its docstring said the
    dialog is filled before it opens). The page script now puts the content the dialog was written
    with (its `ui.loading()`) back when the request starts, the body stays `aria-busy` until the
    answer is swapped in, and the docstring says so.
- Escape in an open popover, menu or dialog within a `ui.edit_form` cancelled the whole edit. It
    now closes the layer only.
- A required `ui.checkbox_group` was never announced as required, as its mark is hidden from
    assistive technology and HTML cannot require one of several checkboxes. Its legend now also says
    the new `required_text` (`checkbox_group_required_text` of `Texts`, `"required"`) to a screen
    reader. A `ui.radio_group` has the native `required` and says nothing more.
- The inputs of a `ui.checkbox_group` or `ui.radio_group` with an `error` are now `aria-invalid`,
    as the control of every other field is.
- Long texts no longer break a chart. The margins for tick texts and for the value labels beside
    horizontal bars are limited to a third of the drawing's width, and longer texts are cut with an
    ellipsis. Before, `ui.bar_chart` with a long `format` raised a `MarkupError`, and
    `ui.line_chart` drew outside its viewBox. The tables still hold the whole values.
- The `id` of a chart is now the `id` of its `figure`, so a `Target` of it points at an element.
    Before, only `<id>-title` and `<id>-desc` were written; they still derive from it.
- `formatting.percent` rounds the decimal number the fraction is written as, so `percent(0.285)`
    is `29%` and no longer `28%` by the error of a float. A negative half is rounded away from zero
    (`-0.125` is `-13%`).
- Percentages in the charts followed their own rule (`12.25` gave `12.2%`); they now follow
    `percent` (`12.3%`). The `ui.donut_chart` docstring no longer claims the shown percentages add
    up to 100.
- `ui.vstack`, `ui.hstack`, `ui.flow` and `ui.grid` with `element="ul"` or `"ol"` are written with
    `role="list"`: Safari drops the list semantics of a list without bullets.
- `ui.text_diff` named both its table and its region, so a screen reader announced the name twice.
    The name is now on the region only.
- A table of `ui.markdown` can be scrolled with the keyboard: it is wrapped in a focusable, named
    region, as `ui.table` is - named by the new `table_label` (`markdown_table_label` of `Texts`,
    `"Table"`), the tables after the first numbered (`"Table 2"`, `"Table 3"`).
- In a menu, ArrowUp with no entry focused goes to the last entry (it went to the one before it).

## 0.1.0

First public release.

### Added

#### Markup

- `paive.markup`: typed HTML elements and attributes with htmx 4 (`htmx.<element>(...)`), checked
    when built. Text is escaped; URLs, attributes, `hx-*` values and CSS are validated; inline
    handlers and `js:` values do not exist, and no module of paive outside `paive.markup` uses
    `htmx.unsafe`.
- Typed htmx values (`htmx.swap`, `htmx.trigger`, `htmx.every`), `htmx.place(...)` (an `hx-partial`
    element), `htmx.request(request)` and `htmx.respond(...)` with `navigate=` (`Redirect`,
    `Location`, `"refresh"`, `PushUrl`, `ReplaceUrl`, `"keep"`), `retarget`, `reswap`, `reselect`
    and `trigger`.
- `html_response`, `htmx.respond` and `fragment_response` raise `MarkupError` for a node holding an
    inline script or style, which the policy of a page would block; `document_response` is the one
    way to send a `Document`.
- `paive.markup.svg`: a checked subset of SVG for charts and icons drawn on the server.
- A document is refused above 128 levels or 8,388,608 characters; paginate long lists with
    `ui.pagination` or `ui.load_more`.

#### Styles and branding

- `htmx.style(...)`: styles in code, named `pv-<hash>`, declared by the application as `Styles`
    state and served at the end of the one stylesheet. Properties, values, selectors and media
    conditions are checked.
- `Branding(variables=, dark_variables=)` overrides the `--pv-*` design tokens (`TOKENS`, `Token`),
    for every scheme and for the dark one. The base and component styles are not customizable.
- Fira Sans (400, 500, 600) and Fira Code (400), `latin` and `latin-ext`, bundled under the SIL Open
    Font License 1.1 and served from `assets/fonts/`; they are the default of `--pv-font` and
    `--pv-mono`.
- The package licence is `MIT AND 0BSD AND OFL-1.1`: the library, vendored htmx and the fonts.

#### Pages and serving

- `page(...)` answers with a whole page under a content security policy derived from it: the hashes
    of its inline scripts and styles, never `'unsafe-inline'`. It takes `script`, `guard`
    (`Guard(no_script=)`), `lang`, `htmx_config`, `meta` (`PageMeta`), `status_code`, `width`,
    `theme` and `skip_label`, and starts with a skip link to `main#main`. `page_head`,
    `page_response`, `page_policy` and `no_script_notice` build pages of another shape.
- `shared_routes()` serves `assets/paive.css`, `assets/paive.js` and the fonts, versioned by `?v=`,
    cached for a year when current and sent as gzip when that shrinks the body (the fonts are sent
    as they are). `static_route` and `static_version` serve and version fixed content of the
    application; `main_css_src`, `main_js_src`, `mount_base` and `mount_base_of` make the addresses;
    `MAIN_CSS` and `MAIN_JS` name the assets, `CSS` and `JS` are media types.
- `fragment_response` and `no_store`.
- `htmx_config=HtmxLoading(config=...)` (`HtmxSettings`) configures htmx; pages default to
    `history="reload"`.
- Events `READY` (`pv:ready`), `RELEASE` (`pv:release`) and `STREAM_END` (`pv:end`); the trigger
    `ON_READY` (`pv:ready from:body`); `changed(key)` and `on_changed(key)` for refreshing a view
    after a change.
- Server-sent events: `event_stream_response(messages)` answers a stream (haiway's `StreamResponse`)
    of nodes and `ServerEvent(name=, data=)`, received through the vendored `hx-sse` extension
    (`hx_sse_connect`, `hx_sse_close`).
- `paive.formatting`: `number`, `decimal`, `moment` and `time_of`; a `datetime` without a time zone
    is taken as UTC, and `time_of` writes whole seconds.

#### Forms and body reading

- `read_body`, `read_form`, `read_form_values` and `read_multipart` (`MultipartForm`,
    `UploadedFile`) read at most `limit` bytes and answer `None` above it. They answer 400 for more
    than 1000 fields or parts, and `read_multipart` also for a body which is not multipart, a nested
    or malformed part or header, a transfer encoding other than `7bit`, `8bit` or `binary`, a bare
    CR or LF line end, control characters in a name or filename and a repeated `name` or `filename`
    parameter. `read_multipart` reads names and filenames as UTF-8, as browsers send them (a quoted
    value ends at the next `"`, only `%22` is read back as `"`), and limits a part's headers to 8
    KiB and all of a body's to 64 KiB. Its parser holds about 3 times the body in memory for a file
    part and about 4 times for a text field.
- `bind_form(State, values, messages=)` builds a `State` from submitted values, or answers
    `FormErrors` with every failed field; `FieldError` raised by a verifier or a `State` names the
    message.

#### Components

- The `ui` namespace of `paive` and `paive.components`, with the value types and literal types they
    take (`Action`, `Target`, `Paging`, `Option`, `Column`, `ColumnSort`, `Row`, `Tab`, `NavTab`,
    `Crumb`, `NavItem`, `MenuAction`, `Datum`, `Series` and the others) and the shared styles
    `MONO`, `LIST`, `PANEL`, `MUTED`, `VISUALLY_HIDDEN` and `PROSE`. `Action(endpoint=, method=)`
    says what a button or form asks the server for.
- Layout and containers: `vstack`, `hstack`, `flow`, `grid`, `spacer`, `columns`, `card`, `stats`
    (with `stat(label, *, value)`), `scroll_area`, `section`, `disclosure`, `accordion`, `toolbar`,
    `header_bar`, `split_view`.
- Text, media and icons: `heading`, `text`, `link`, `divider`, `tag`, `avatar`, `image`, `icon` (45
    icons).
- Actions and feedback: `button`, `icon_button`, `link_button`, `button_group`, `message`, `badge`,
    `progress`, `meter`, `spinner`, `skeleton`, `loading`, `empty_state`, `toast_region` and `toast`
    (status toasts fade after 8 seconds or `duration=`; alerts stay; `duration="persistent"` keeps
    any).
- Overlays and menus: `dialog`, `sheet`, `confirm_dialog`, `open_dialog`, `dialog_body`, `popover`,
    `tooltip` and `menu`, built on invoker commands and the Popover API.
- Lists and navigation: `list_view`, `list_row`, `nav_list`, `steps`, `tabs` (with `LazyTab`),
    `nav_tabs`, `breadcrumbs`, `pagination` and `load_more`.
- Forms: `form`, `form_actions`, `fieldset`, `field`, `text_area`, `select`, `checkbox`, `switch`,
    `checkbox_group`, `radio_group`, `slider`, `file_field`, `hidden`, `error_summary`, `filters`,
    `search` and `segmented`; live validation with `validate=` and `field_target`;
    `form(multipart=)`.
- Data and content: `table` (sortable columns, row headers), `key_values`, `code_block`,
    `json_view`, `json_block`, `markdown` (a safe subset of CommonMark and GFM), `text_diff`,
    `editable` and `edit_form`.
- Editors, chat and charts: `json_editor` with `parse_json_field`, `markdown_editor`, `chat_log`,
    `chat_message` (`ChatStatus`), `chat_composer`, `typing`, and `bar_chart`, `grouped_bar_chart`,
    `line_chart`, `donut_chart` and `sparkline` drawn without JavaScript.
- Every id a component writes follows one rule: a letter or `_`, then letters, digits, `-` and `_`.
    A component's own id is `id`; a text `target` is a CSS selector and a `Target` an element id.
- `heading_level=` sets the level of a title in `card`, `accordion`, `header_bar`, `error_summary`,
    `section`, `empty_state`, `dialog`, `sheet` and `confirm_dialog`.

#### Client script

- `assets/paive.js`: vendored htmx 4, then its `hx-sse` extension, then the minified client script,
    shipped built; no Node or JavaScript tooling is needed. It fires `pv:ready` (after `pv:release`
    on a guarded page), marks the target of a request in flight `aria-busy`, keeps the focus across
    swaps and drives forms, toasts, tabs, menus, popovers, tooltips, `load_more`, live search,
    sliders, the error summary, the JSON editor, chat, inline editing and copying. The `data-`
    markers it reads are exported by `paive.components` (`TABS`, `MENU`, `TOAST`, `POPOVER`,
    `TOOLTIP` and the others).

#### Telemetry

- Recorded into the haiway scope of the request: the attributes `paive.asset.kind`,
    `paive.asset.version`, `paive.asset.encoding` and `paive.asset.revalidated` and the counter
    `paive.asset.requests` of the asset routes; the attribute `paive.response.kind` of every page,
    fragment and event-stream response (not of an asset response); the error event
    `paive.event_stream.render_failed` (with `paive.error.type`); and the warning event
    `paive.body.rejected` (`paive.body.reason`, `paive.body.limit`) when a body is refused.

#### Accessibility

- Components follow the WAI-ARIA patterns they claim, name every region by a required or optional
    `label`, never tell a state by colour alone and respect `prefers-reduced-motion` and forced
    colors. The words a user reads are arguments, in the language of the page.
- Charts carry a summary and their data as a table; pages have a skip link and may force a colour
    scheme with `theme=`.
- Dialogs and menus rely on invoker commands (Chrome and Edge 135, Firefox 144, Safari 26.2) and
    have no fallback.

#### Docs

- The documentation site, the `llms.txt` usage guide and an Agent Skill in `skills/paive` for coding
    agents describe the public API.
