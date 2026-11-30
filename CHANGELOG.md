# Changelog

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
