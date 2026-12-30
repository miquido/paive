# Components

The ready-made pieces every page needs, written with [`paive.markup`](markup.md) and styled by
styles defined in code. Their styles are always in `assets/paive.css`: nothing is declared for them.

The components are building blocks for whole app screens: layout stacks and containers, text and
icons, lists and navigation, forms and fields, overlays, feedback, data, charts, graphs, waterfalls
and chat. A screen is made of them, with the page as the frame (the main navigation of an app screen
goes in `page(side=PageSide(...))`, outside `main`; `page(..., width="full")` is for a `split_view`
side pane), and needs no styles of its own for the common cases.

Every component is a function of the `ui` namespace, which `paive` and `paive.components` both
export. It returns a `Node`, except `ui.dialog_body` and `ui.field_target`, which return a `Target`:

```python
from paive import ui

ui.card(ui.stat("open", value="3"), title="Tickets")
```

The value types the components take (`Action`, `Target`, `Option`, `Tab`...) and the constants of
their `data-` markers are exported by `paive.components`; `ui`, `Action`, `Target`, `Paging` and
`TOASTS` by `paive` too. They are listed under [Values and Constants](#values-and-constants), and
every signature is in the [API reference](reference/components.md).

What every component shares:

- **Words are yours.** Every text a user reads (labels, hints, errors, placeholders, the names of
    regions, `Previous`, `Loading…`) is an argument, written in the language of the page. Where the
    library has a default for one it is `None` in the signature, which means the English text of
    [`Texts`](frontend.md#texts-and-translation) - or the one of the `Texts` in the context, for an
    application in another language. The name which assistive technology reads of a region
    (`label=`, `legend=`) is a required argument of `tabs`, `nav_tabs`, `nav_list`, `menu`,
    `filters`, `search`, `segmented`, `toolbar`, `split_view`, `chat_log`, `scroll_area`,
    `button_group` and the groups of options, and optional on `form`, `vstack`, `hstack`, `flow` and
    `grid`, among others. Every name a component writes - a label, a legend, a title, the text of an
    icon-only or close button - is refused with a `MarkupError` when it is empty or only whitespace,
    as an empty name leaves the element unnamed; optional names are checked when given. A name which
    belongs to an item is checked by its type, so a blank one cannot be built (a `ValidationError`):
    `Option`, `DescribedOption`, `OptionGroup`, `FieldText`, `NavItem`, `NavSection`, `NavTab`,
    `Tab`, `LazyTab`, `Crumb`, `BulkAction`, `AccordionItem`, `MenuAction`, `MenuLink`, `GraphNode`,
    `GraphStatus`, `GraphLegendItem` and `GraphLink`; the label of a `button`, `menu`, `popover`,
    `open_dialog`, `link_button` or `tooltip`, the title of a `header_bar` and the summary of a
    `disclosure` are checked where they are a plain text (a node is not looked into). A text which
    overrides what a setting shows - `copy_label` without `copy=True`, `new_tab_text` without
    `external=True`, `remove_label` without `remove`, `select_label` without a `selection`,
    `required_text` without `required=True`, `dismiss_label` or `action` of a toast which fades,
    `folded` of a `text_diff` with `context=None` - is a `MarkupError`, never silently ignored. A
    text parameter which is `None` for "absent" (the optional `label` of `vstack`, `card`'s `title`,
    `select`'s `placeholder`) has no `Texts` field
- **Addresses are handlers.** Every address a component takes (`endpoint`, `<what>_endpoint`,
    `href`, `current`) is an `Address`: the handler of a route, or
    `Endpoint(handler, task_id=7, query={"tab": "history"})` for path parameters and a query, with
    `routing()` in the application (`paive.application` adds it), which resolves it from the request
    to the right address under any mount point. A text works as before: relative to the page, and
    validated like any URL attribute. The `method` of an `Action` is inferred from the route of a
    handler. Static assets (the `src` of `image`, `Branding` and `Logo` sources) stay text. See
    [Addresses](frontend.md#addresses)
- **Ids.** One rule covers every id a component writes: a letter or `_` first, then letters, digits,
    `-` and `_`. A field has the id `pv-<name>` unless given one: give an `id` when the same `name`
    appears twice in a page. A component's own id is the `id` argument, a `str` or a `Target` (the
    same text either way), and it derives the ids of its parts from it. A `target` given as text is
    always a CSS selector (`"#orders"`, `"closest li"`), a `Target` always the id of an element
- **Requests do not pile up.** A button or form drops a repeat while its request runs (`hx-sync`)
    and is not disabled unless `disable` says so, as a disabled control loses the focus. `filters`,
    `search`, `segmented`, `switch(action=)`, `nav_tabs`, the preview of `markdown_editor` and live
    validation replace the running request with the newest one instead
- **Focus survives a swap.** The client script marks the target of a request in flight
    `aria-busy="true"` (the element which sent it when it has none, or the element `Action(busy=)`
    names, for an answer made with `update`), and keeps the focus where the user was or moves it to
    what was swapped in, as each component below says

## Layout

Layout components are structure only. A `label` names the element for assistive technology: a
landmark for a `section`, `nav`, `header` or `footer`, a `role="group"` for a `div` (a `header` or
`footer` inside a section is no landmark and browsers drop its name: use a `div` there). Every
layout component takes an `id` (`str | Target | None`) of its own.

| Component                                                                                | Purpose                                                                                                |
| ---------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------ |
| `vstack(*children, gap=, align=, element=, label=, id=)`                                 | Children one above another. With `element="ul"` or `"ol"` pass `htmx.li` for each child                |
| `hstack(*children, gap=, align=, justify=, wrap=, collapse=, element=, label=, id=None)` | Children side by side; `wrap` goes to the next line, `collapse="narrow"` makes a column under 640px    |
| `flow(*children, gap=, align=, justify=, element=, label=, id=None)`                     | Children in a line which wraps - tags, badges, buttons                                                 |
| `grid(*children, min=, gap=, element=, label=, id=None)`                                 | As many equal columns as fit, each at least `min` wide (`small`, `medium`, `large`: 10, 16, 24rem)     |
| `spacer()`                                                                               | An empty item of an `hstack` which takes the free space: what follows it is at the end                 |
| `columns(*children, layout="sidebar", id=None)`                                          | Columns side by side (a narrow sidebar first, or `even`), one above another on narrow screens          |
| `card(*children, title=None, heading_level=3, id=None)`                                  | An `article` surface; the `title` is a heading of the level `heading_level` (2 to 6)                   |
| `stats(*tiles, id=None)`, `stat(label, *, value)`                                        | A row of figures                                                                                       |
| `scroll_area(*children, label, height="medium", id=None)`                                | Content which scrolls in a height of its own                                                           |
| `region(*children, id, label=None, live="polite", refresh=None)`                         | The element a request swaps into (the `target` of a `search`, a list a filter replaces): a live region |

`gap` is `none`, `xsmall`, `small`, `medium`, `large` or `xlarge`, a multiple of `--pv-gap`. `align`
is `start`, `center`, `end`, `stretch` or `baseline`, `justify` is `start`, `center`, `end`,
`between`, `around` or `evenly`, and `element` is `div`, `section`, `ul`, `ol`, `nav`, `header` or
`footer`.

```python
from paive import ui
from paive.markup import htmx

ui.vstack(
    ui.hstack(ui.heading("Orders"), ui.spacer(), ui.link_button("Export", href="orders.csv")),
    ui.grid(
        ui.card(ui.stat("open", value="12"), title="Tickets"),
        ui.card(ui.stat("late", value="3"), title="Deliveries"),
        min="small",
        label="Summary",
        element="section",
    ),
    ui.flow(ui.badge("new"), ui.badge("urgent", tone="warning")),
    ui.columns(
        ui.stats(ui.stat("open", value="12"), ui.stat("late", value="3")),
        htmx.p("Details"),
        layout="even",
    ),
    ui.scroll_area(htmx.pre("a long log"), label="Log", height="large"),
)
```

Accessibility:

- `scroll_area` is a focusable, named region, as a region which scrolls has to take the focus for
    the keyboard to scroll it (WCAG 2.1.1). It needs a `label`, and has a border and padding,
    clipped content does not run into the next block
- `vstack` with `element="ul"` or `"ol"` is written with `role="list"` (Safari drops the list
    semantics of a list without bullets) and gives the children as they are: the application
    supplies the `li`
- A `card` title is a real heading: pass `heading_level` matching the outline of the page (the
    default is 3), so it has no gap

A `region` with a `refresh` keeps itself up to date: `Refresh(endpoint=..., on="key")` sends a `GET`
to `endpoint` whenever an answer announces `changed("key")` (`update(..., changed="key")`), and the
handler answers with `update` and the region again - write the region in a view, which gives it its
`id`. A newer change replaces a refresh which still runs, and the region is `aria-busy` meanwhile.
[Adding to an element and refreshing a region](frontend.md#adding-to-an-element-and-refreshing-a-region)
has an example.

## Containers

Parts of a screen: a titled section, content which folds, the bar on top, two panes.

| Component                                                                                                    | Purpose                                                                                            |
| ------------------------------------------------------------------------------------------------------------ | -------------------------------------------------------------------------------------------------- |
| `section(*children, title, heading_level=2, description=None, actions=None, id=None)`                        | A part of a screen under a heading, with a description and `actions` (buttons) at the end          |
| `disclosure(summary, *children, open=False, name=None, id=None)`                                             | Content which a summary shows and hides: the native `details`, no script                           |
| `accordion(*items, name=None, heading_level=None, id=None)`, `AccordionItem(title=, content=, open=False)`   | Disclosures one above another, in a bordered surface                                               |
| `toolbar(*children, label, actions=None, id=None)`                                                           | Controls in a row which wraps; the `actions` are pushed to the end                                 |
| `header_bar(title, *, heading_level=1, leading=None, actions=None, description=None, sticky=False, id=None)` | The top bar of a screen: a back link, the title, its description and the actions                   |
| `back_link(label=None, *, href=None)`                                                                        | A link back for the `leading` of a `header_bar`, to the parent of the declared screen or to `href` |
| `split_view(side_content, *content, label, width="medium", position="start", collapse="narrow", id=None)`    | A side pane of a fixed width next to the main pane                                                 |

`page(title, *content, width="normal")` takes `width`: the widest the `main` grows, `"normal"`
(72rem), `"wide"` (96rem) or `"full"` (the whole window), see [Pages](frontend.md#pages).

```python
from paive import ui
from paive.components import AccordionItem
from paive.markup import htmx

ui.header_bar(
    "Orders",
    description="Open and late",
    leading=ui.back_link(href="/"),
    actions=ui.button("New order", icon="plus"),
)
ui.section(
    htmx.p("..."),
    title="Details",
    id="details",
    description="As entered",
    actions=ui.button("Edit", variant="ghost"),
)
ui.disclosure("Advanced", htmx.p("..."), name="faq")
ui.accordion(
    AccordionItem(title="Shipping", content=htmx.p("..."), open=True),
    AccordionItem(title="Returns", content=htmx.p("...")),
    name="help",
    heading_level=3,
)
ui.toolbar(
    ui.button("Archive", variant="secondary"),
    label="Order actions",
    actions=ui.button("Delete", variant="danger"),
)
ui.split_view(htmx.p("Filters"), htmx.p("Content"), label="Filters", width="small")
```

Accessibility:

- `section` with an `id` is named by its title (the title has the id `<id>-title`) and is a landmark
    for assistive technology; without an `id` it is a plain `section`, which is no landmark. `title`
    is a heading of the level `heading_level`: pick it so the outline has no gap
- `disclosure` has a chevron which turns when open, a target of at least 40px and a focus ring.
    Disclosures with the same `name` are exclusive: opening one closes the others, so an
    `accordion(name=)` can have at most one item open. `accordion(heading_level=)` puts each title
    in a heading of that level inside its summary, which gives the page an outline and navigation by
    headings. It is not the WAI-ARIA accordion pattern, which puts the button inside the heading,
    and some screen readers flatten what a summary holds, so the level may not be announced there
- `toolbar` is a `role="group"` named by `label`, not a `role="toolbar"`: that pattern promises
    arrow keys between its controls, which this does not do, so each control keeps its place in the
    tab order
- `header_bar` has a heading of the level `heading_level`, the page's `h1` by default. Inside the
    `main` of a page it is no banner landmark. A `sticky` bar stays at the top while the page
    scrolls: give the content `scroll-margin-top` of its height where the keyboard reaches it, the
    bar does not cover what has the focus. It sticks only within its parent, so make it a direct
    child of the page's `main` (or of a container as tall as the content), not of a short section
- `back_link(label=None, *, href=None)` is a link for the `leading` of a `header_bar`: a chevron
    which points back in the direction of the text, and the `label` (`Texts.back_link_label`,
    "Back"). Without an `href` it leads to the parent of the screen being served, see
    [The screen above](screens.md#the-screen-above)
- `split_view` puts the side pane in an `aside` named by `label` (a complementary landmark), with
    `width` of 14, 18 or 24rem (`small`, `medium`, `large`). The DOM order is the visual one: the
    side pane comes first only at `position="start"`. With `collapse="narrow"` the panes are one
    above another under 900px, in the same order. Use `page(..., width="full")` for it; `columns`
    stays the simple way to put a narrow column next to the rest. It is for a side pane within the
    content (filters beside a list): the main navigation of an application belongs to `page(side=)`,
    a column before the `main` which collapses behind a Menu button on narrow screens, see
    [Pages](frontend.md#pages)

## Typography and Media

| Component                                                                                                  | Purpose                                                                              |
| ---------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------ |
| `heading(text, *, level=2, size=None, id=None)`                                                            | A heading whose level in the outline is independent of its size                      |
| `text(*content, size="medium", tone="default", weight="normal", mono=False, inline=False, truncate=False)` | A paragraph, or a `span` with `inline=True`                                          |
| `link(label, *, href, external=False, new_tab_text=None)`                                                  | A link, for leaving the page                                                         |
| `divider(label=None)`                                                                                      | A separator between blocks, with a text in the middle of the line when given a label |
| `tag(text, *, tone="info", remove=None, remove_label=None)`                                                | A chip for a filter, a category or a value, which may be removed                     |
| `code(text)`                                                                                               | A short piece of code in running text (`code`)                                       |
| `kbd(keys)`                                                                                                | Keys to press, each drawn as a key (`kbd`)                                           |
| `visually_hidden(*content)`                                                                                | A `span` only assistive technology reads                                             |
| `avatar(name, *, image=None, size="medium", decorative=False)`                                             | A round picture of a person: an image, or initials on a tint                         |
| `avatar_group(*avatars, label, id=None)`                                                                   | Avatars in a row which overlap, as a named group                                     |
| `image(src, alt, *, width=None, height=None, ratio="auto", fit="cover", rounded=False, lazy=True)`         | A picture, never wider than its container                                            |
| `logo(*, href=None, size="medium", id=None)`                                                               | The logo of the `Branding`, a link when given an `href`; nothing without a logo      |

`HeadingSize` is `small`, `medium`, `large` or `xlarge`; `Size` (the size of a text, an avatar, a
logo, an icon, a split view and a graph, and the `height` of a `scroll_area` and the `min` of a
`grid`) `small`, `medium` or `large`; `TextTone` `default`, `muted`, `accent` or a `Tone` (`info`,
`success`, `warning`, `error`); `TextWeight` `normal`, `medium` or `bold`; `ImageRatio` `auto`,
`square`, `video` or `wide`; `ImageFit` `cover` or `contain`. All are exported by
`paive.components`.

```python
from paive import Action, ui

ui.heading("Team", level=2, size="large")
ui.text("Updated today", tone="muted", size="small")
ui.link("Documentation", href="https://example.com/docs", external=True)
ui.divider("or")
ui.text("Run ", ui.code("make check"), " before a release.")
ui.text("Search with ", ui.kbd("Control+K Meta+K"), ".")
ui.text("v2.4", ui.visually_hidden(", the current version"))
ui.flow(
    ui.tag("python", remove=Action(endpoint="filters/python", method="delete", target="#filters")),
    ui.tag("late", tone="warning"),
)
ui.avatar("Ada Lovelace")
ui.avatar_group(ui.avatar("Ada Lovelace"), ui.avatar("Grace Hopper"), label="Reviewers")
ui.image(
    "/static/team.jpg", "The team at the office", width=640, height=360, ratio="video", rounded=True
)
ui.header_bar("Orders", leading=ui.logo(href="/", size="small"))
```

Accessibility:

- `heading` sets the level of the outline and `size` only the look: choose the level for the
    structure, not the size. The page's own title is the `h1`, so `level` is 2 to 6
- `text(tone=)` takes the text colours of the design, each 4.5:1 or more on the page and the surface
    in both schemes, and `muted` and `accent` on `--pv-surface-2` as well (the
    [contrast promise](frontend.md#design-tokens)). Colour alone says nothing to everyone: say it in
    words too. `truncate=True` cuts the text with an ellipsis, not for assistive technology: what is
    cut should be somewhere else in full. `mono=True` wraps anywhere, for identifiers
- `link(external=True)` opens a new tab (`noopener noreferrer`), says so in a text for assistive
    technology (`new_tab_text`, in the language of the page) and shows a small icon
- `code` is for a short piece of code in running text and looks as a span of code of `markdown`
    does; lines of code are a `code_block`. A blank text is a `MarkupError`
- `kbd` takes the keys in the `aria-keyshortcuts` syntax: those pressed together joined by `+`
    (`Control+E`), alternatives apart by a space (`Control+K Meta+K`), the key `+` as itself
    (`Control++`). Each key is a `kbd` element drawn as a small box, with `+` between the keys of a
    combination and a space between alternatives. It binds no key. A blank text is a `MarkupError`
- `visually_hidden` puts words in the page for assistive technology alone, such as what a picture or
    a place on the screen says to those who see it. Not for focusable content (a link, a button, a
    field): it would take the focus while nothing shows where the focus is
- `tag` is plain text unless it has `remove`: then a button with an "x" sends the request. Its name
    is `remove_label` followed by the text (`Remove python`) when the text is a string; for any
    other child give a `remove_label` which says what is removed. The tag stays unless the request
    removes it: write the tag with a `view` and answer with `update(Remove(target=...))` of its
    `View.target()`, and a `toast` if there is something to say (see
    [Answering with `update`](frontend.md#answering-with-update)). Or give the `Action` the element
    to remove as `target` and `swap="delete"`, and htmx deletes the target whatever the response
    holds
- `avatar` is an image named `name`, or with `decorative=True` hidden from assistive technology, for
    one beside the name in text. The initials and the tint come from the name (the same one every
    time, a stable hash); the tint is one of four tinted pairs (accent, blue, green and yellow), so
    the text keeps its contrast with the default tokens, in both schemes. An `image` is checked by
    the URL policy
- `avatar_group` is a `role="group"` named `label` ("Reviewers"); its avatars keep their own names,
    so give ones which are not `decorative`. Each one after the first overlaps the one before it by
    `0.5rem`, and every one is ringed in `--pv-surface` to stay told apart. It needs at least one
    avatar (a `MarkupError` otherwise), and it shows no count of the ones left out. `id` is the id
    of the group
- `image` needs an `alt`; an empty one says the picture is decoration. Give `width` and `height`
    both, so the page reserves the space; `lazy=False` for the picture seen first
- `logo` shows the `Logo` of the `Branding` in the context ([Branding](frontend.md#icon-and-logo)):
    its `alt` is the name of the application, and with an `href` the link has no other text, so that
    is its name. The image is not lazy, it is seen first, and `size` is its height - `1.5`, `2` or
    `3rem` - the width following the image. With a `dark_src` there are two images and the
    stylesheet shows the one of the scheme of the page, by the rules of the tokens (the system
    preference unless `data-theme` forces a scheme); the other is `display: none`, so assistive
    technology reads one `alt`. Without a logo in the branding it renders nothing, so a layout can
    always include it. `id` is the id of the outermost element

## Icons

| Component                                  | Purpose                                      |
| ------------------------------------------ | -------------------------------------------- |
| `icon(name, *, label=None, size="medium")` | A small drawn icon in the colour of its text |

There are 86 stroke icons, named in `ICON_NAMES` (the literal type is `IconName`). Those up to `fit`
are the library's own drawings; the rest are drawn after [Lucide](https://lucide.dev) (ISC licence;
`database`, `square`, `command` and `code` derive from Feather and `list` follows its drawing, also
MIT - the notice ships as `src/paive/components/lucide.LICENSE`). `settings` and `sliders` draw the
same sliders. The `size` is a `Size`: `small`, `medium` or `large`, `1rem`, `1.25rem` or `1.5rem` -
fixed sizes, which follow the root font size of the page and not the text around the icon. An
unknown name is a `MarkupError`.

```python
from paive import ui

ui.button("New order", icon="plus")
ui.icon("warning", label="Late")
```

- An icon is decoration by default, hidden from assistive technology: use it next to a text which
    says the same. With a `label` it is an image with that name; an empty label is refused
- `button(icon=)` and `link_button(icon=)` put a decorative icon before the label. An icon alone on
    a button is an `icon_button`, see [Actions](#actions)

## Actions

| Component                                                                                                                                   | Purpose                                                                                                              |
| ------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------- |
| `button(label, action=None, *, variant="primary", size="medium", block=False, id=None, data=None, disabled=False, icon=None)`               | A button which sends an `Action`, submits (`"submit"`) or resets (`"reset"`) its form, or does nothing itself        |
| `icon_button(icon, label, action=None, *, variant="ghost", size="medium", id=None, data=None, disabled=False)`                              | A square button which shows an icon alone, named by `label`                                                          |
| `copy_button(*, value, label=None, copied_label=None, variant="secondary", size="medium", id=None)`                                         | A button which copies a text, or the text of an element, to the clipboard                                            |
| `copy_value(value, *, label=None, copied_label=None, id=None)`                                                                              | A value in monospace with an icon button beside it which copies it                                                   |
| `link_button(label, *, href, variant="secondary", size="medium", block=False, id=None, data=None, icon=None)`                               | A link which looks like a button, for leaving the page                                                               |
| `download_button(label, *, endpoint, variant="secondary", size="medium", block=False, id=None, data=None, icon="download", disabled=False)` | A link which looks like a button and saves the file a route sends with `download_response`, without leaving the page |
| `button_group(*buttons, label)`                                                                                                             | Buttons which belong together, in a row, as a named group                                                            |

Variants are `primary`, `secondary`, `ghost`, `danger` and `subtle-danger` (a soft red fill with red
text drawn toward the page text - darker in the light scheme, lighter in the dark one - for a
destructive action which should not shout); sizes `small` and `medium`.

```python
from paive import Action, ui

ui.button_group(
    ui.button("Reload", Action(endpoint="orders", method="get", target="#orders")),
    ui.button(
        "Delete",
        Action(endpoint="orders/7", method="delete", target="#orders", confirm="Delete the order?"),
        variant="danger",
        id="delete-7",
    ),
    label="Order actions",
)
```

Accessibility and behaviour:

- A button with an `Action` sends on click and drops a repeat while one runs; it shows a spinner
    ring in place of its icon (before the label when it has none) but is not disabled, and
    `disabled=True` is only for a button which cannot be used at all. Give it an `id` and htmx
    returns the focus to the element with that id after a swap which replaced it
- A button with no action is a plain button for scripts, which react through `data=`
- A `danger` or `subtle-danger` variant is a colour: say what is destroyed in the label
    (`Delete the order`)
- `action="reset"` is a native reset button of the form it is in, which puts the fields back to the
    values the page wrote; it sends nothing and is for `button` only, not `icon_button`
- A `link_button` is a link: use it to leave the page, and `button` for a request
- A `download_button` saves a file and leaves the page, with its live streams, as it is: the server
    names the file (`download_response`). A refusal behind a link is not shown to the user, so link
    only to what the page has just listed; an export which has to be validated is an `Action` whose
    handler answers `update(..., navigate=Download(...))`, see [Downloads](frontend.md#downloads).
    `disabled=True`, for while there is nothing to save, writes a disabled button without the
    address. The `endpoint` is of this site, or an absolute address of an origin listed in
    `DownloadSources`, which the page saves through a hidden frame, see
    [Files of other origins](frontend.md#files-of-other-origins)
- `icon=` (on `button` and `link_button`) puts a decorative [icon](#icons) before the label, which
    still says what the button does. `icon_button` shows the icon alone, so its `label` is required
    (not empty): it is the accessible name and the `title` tooltip. Its `medium` size is 2rem and
    `small` 1.5rem, both at least the 24px of a target; it sends and drops repeats as `button` does
- `copy_button(value=)` copies to the clipboard and needs no request: a `str` is the text copied, a
    `Target` the element - by its id, not a CSS selector - whose text content is copied at the
    moment of the click. The client script announces `copied_label`
    (`Texts.copy_button_copied_label`) in a muted status with a check beside the button; `label` is
    `Texts.copy_button_label`. A form control named by the `Target` is copied by its current value,
    any other element by its text content; an empty text and an id which is not in the page copy
    nothing and announce nothing. Where the clipboard is not available, a text is copied through the
    browser's copy command (nothing is announced if that fails too) and an element is selected for
    the user to copy. Without the script it does nothing, as the copy button of `code_block`. The
    status says "Copied" for 2 seconds and is then cleared
- `copy_value(value)` shows an ID or a key in monospace on the subtle surface, with an icon button
    beside it which copies it, as `copy_button` does. The button is named by `label`
    (`Texts.copy_value_label`, `Copy {value}`), the status by `copied_label`
    (`Texts.copy_button_copied_label`); an empty `value` is a `MarkupError`
- Options of the request (`include`, `disable`, `push_url`, `confirm`, `trigger`) are fields of
    `Action`, options of the look (`block`, `data`) arguments of `button`
- Where the answer goes is the handler's to say: `update` replaces the elements of the ids it is
    given, so the `Action` needs no `target` and no `swap`, and the button which sent the request is
    left as it is. `busy=` names the element to mark `aria-busy` while the request runs, the region
    which the answer replaces. `target` and `swap` stay for placing an answer by the request (see
    [Answering with `update`](frontend.md#answering-with-update))

## Feedback

| Component                                                                              | Purpose                                                                                    |
| -------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------ |
| `message(text, *, tone="info", id=None)`                                               | A notice: `info`, `success` (`role="status"`), `warning` and `error` (`role="alert"`)      |
| `badge(text, *, tone="info")`                                                          | A short status label in the tone's colour; `tone` is a `BadgeTone`: a `Tone` or `"accent"` |
| `progress(label, *, value=None, max=1.0, show_value=True)`                             | How far something has got; indeterminate without a `value`                                 |
| `meter(label, *, value, min=0, max=1, low=None, high=None, optimum=None, format=None)` | A measure within a known range - disk used, a score - not progress                         |
| `spinner(label=None)`                                                                  | A turning ring with its label beside it                                                    |
| `skeleton(lines=3, label=None)`                                                        | Grey blocks standing for text which is on its way                                          |
| `loading(label=None)`                                                                  | The placeholder of a fragment which loads when it appears                                  |
| `lazy(*placeholder, endpoint, id=None)`                                                | Content asked for once, as soon as it is in the page, the `placeholder` until then         |
| `empty_state(*children, title, heading_level=3, icon=None, actions=None, id=None)`     | What a list or panel shows when it has nothing, and what to do about it                    |

```python
from paive import ui

ui.message("The import failed.", tone="error")
ui.progress("Import", value=0.4)
ui.spinner("Importing…")
ui.skeleton(2, label="Loading orders…")
ui.meter("Disk used", value=0.82, high=0.9)
ui.lazy(ui.skeleton(2), endpoint="orders/summary")
ui.empty_state(
    "Orders you create appear here.",
    title="No orders yet",
    actions=ui.link_button("New order", href="orders/new"),
)
```

Endpoint contract of `lazy(*placeholder, endpoint, id=None)`: it sends a `GET` to its `endpoint`
once, as soon as it is in the page (with the page, or with the answer which brought it - also on a
guarded page before it is released), and the answer replaces the whole element, placeholder and all:
answer with the content alone (`fragment_response`). An answer of `update` places its changes by
their own ids instead, and replaces the `lazy` element only when one of them has its `id`; a plain
answer takes the place of the element, its `id` and all. Never answer with the same `lazy` again: it
would ask again, without end.

Accessibility:

- `progress` and `meter` are the native elements, named by `label` (`aria-label`); the written value
    beside the label is hidden from assistive technology, which is given the same text as the
    element's value text (`aria-valuetext`). A `value` outside the range, or a range which is empty
    or reversed, is refused. The value beside the label is `format(value)`; without a `format` it is
    a percentage (`82%`, `formatting.percent`, halves rounded away from zero as in `progress`) for
    the range 0 to 1 and the number otherwise (`decimal`, up to 3 decimals), never the raw float
- The browser colours the bar of a `meter` by where the value falls among `low`, `high` and
    `optimum`, as in HTML (without an `optimum` the middle of the range is the good value). A value
    in a bad region is not told by the colour alone: the icon of a warning (the region beside the
    good one) or of an error (the one beyond) stands before the value, and the value text ends with
    `Texts.meter_warning_text` or `meter_error_text` (`82%, warning`, `95%, critical`)
- `skeleton`, `spinner` and `loading` are statuses: the blocks and the ring are decoration (the
    blocks are the faint `--pv-fill`, no contrast is promised) and the `label` is read. One which is
    on the page before its text is known to the reader is announced; a fragment swapped in with one
    may not be
- `spinner` keeps turning and `skeleton` stops pulsing under `prefers-reduced-motion`
- `lazy` is marked `aria-busy` while it asks, and shows a `loading` notice (the text of `Texts`)
    when it is given no placeholder
- `message` announces itself, errors and warnings as alerts. Write the outcome in words: tone is
    colour, which is no more than a hint
- `empty_state` takes a `title` heading of the level `heading_level`; the `actions` are buttons or
    links. An `icon` (an `IconName`) is drawn in a tile above the title, decoration hidden from
    assistive technology; without one there is no tile

## Overlays and Menus

| Component                                                                                                                                                      | Purpose                                                                                 |
| -------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------- |
| `dialog(*content, id, title, close_label=None, heading_level=2)`                                                                                               | A modal dialog, closed by its button or Escape                                          |
| `dialog_body(id, /)`                                                                                                                                           | The `Target` of the element of a dialog which holds its content                         |
| `sheet(*content, id, title, side="end", close_label=None, heading_level=2)`                                                                                    | A modal dialog docked to an edge: a side panel or a sheet from the bottom               |
| `confirm_dialog(*, id, title, message, action, confirm_label=None, cancel_label=None, close_label=None, confirm_icon=None, variant="danger", heading_level=2)` | A modal alert dialog which asks to confirm an `Action`                                  |
| `popover(label, *content, id, variant="secondary", size="medium", align="start", title=None)`                                                                  | A button which opens a panel of any content next to it, the page staying usable         |
| `tooltip(label, text, *, id, placement="top", action=None, variant="ghost", size="small")`                                                                     | A button with a short description shown on hover and focus                              |
| `open_dialog(label, *, target, load_endpoint=None, variant="primary", size="medium", id=None, data=None)`                                                      | The button which opens the dialog of `target`, loading its content from `load_endpoint` |
| `menu(label, *items, id, variant="secondary", size="medium", align="start")`                                                                                   | A button which opens a list of actions                                                  |
| `toast_region(*, id=TOASTS)`, `toast(text, *, title=None, action=None, tone="info", target=TOASTS, dismiss_label=None, duration=None)`                         | Notices in a corner of the page                                                         |

A `Target` is made once and gives both the `id` of an element and the selector of a request,
renaming it renames both sides.

```python
from paive import Action, Target, ui
from paive.components import MenuAction, MenuLink

DETAILS = Target(id="details")

ui.open_dialog(
    "Details",
    target=DETAILS,
    load_endpoint="orders/7/details",
)
ui.dialog(ui.loading(), id=DETAILS, title="Order 7")

ui.menu(
    "Actions",
    MenuAction(
        label="Archive",
        action=Action(endpoint="orders/7/archive", method="post", target="#orders"),
    ),
    MenuLink(label="Print", href="orders/7/print"),
    "separator",
    MenuAction(
        label="Delete the order",
        action=Action(endpoint="orders/7", method="delete", target="#orders"),
        variant="danger",
    ),
    id="order-7-menu",
)

SETTINGS = Target(id="settings")
ui.open_dialog("Settings", target=SETTINGS)
ui.sheet(ui.text("Notifications and language."), id=SETTINGS, title="Settings", side="end")

REMOVE = Target(id="remove-order")
ui.open_dialog("Delete", target=REMOVE, variant="danger")
ui.confirm_dialog(
    id=REMOVE,
    title="Delete order 7?",
    message="The order and its items are removed for good.",
    action=Action(endpoint="orders/7", method="delete", target="#orders"),
    confirm_label="Delete",
)

ui.popover("Filters", ui.field("Status", name="status"), id="filters-popover", title="Filters")
ui.tooltip("Export", "Saves the visible rows as CSV", id="export-tip")

ui.toast_region()  # `page` already holds one; a custom document puts it itself
```

Accessibility:

- `dialog` is the native element, opened and closed by invoker commands, not by script: the browser
    does the focus, the backdrop and the inertness of the page. Its `title` is a heading of the
    level `heading_level` which labels the dialog. The close button is an icon button: `close_label`
    (`Texts.dialog_close_label`) is its accessible name and tooltip, not a visible text, and so is
    `sheet_close_label` for a sheet. `open_dialog(load_endpoint=)` places its answer in
    `dialog_body(id)`. A dialog and a sheet have an edge (`--pv-border`) in both schemes and are as
    high as the dynamic viewport (`dvh`). A handler can open a dialog which the page does not hold,
    and close any (`update(Open(dialog=...))`, `update(Close(target=...))`), see
    [Dialogs of an answer](frontend.md#dialogs-of-an-answer). `confirm_dialog` has a × close button
    too, named by `close_label` (`Texts.dialog_close_label`), and `confirm_icon` draws an icon
    before the text of the confirm button, decoration
- `menu` is the WAI-ARIA menu button. The browser opens the list as a popover (Escape and a click
    outside close it); the client script moves the focus to the first entry, handles the arrow keys,
    `Home` and `End`, and returns the focus to the button when `Tab` or an activation closes the
    menu. `ArrowDown` on the button opens it at the first entry, `ArrowUp` at the last. The list
    needs at least one entry, and a separator an entry on both sides; the list has the id `id`
    itself and the button `<id>-button`. A disabled entry stays focusable and does nothing; a
    `danger` one should say so in words. A `shortcut` (`MenuAction`, `MenuLink`) is shown at the end
    of the entry and written as its `aria-keyshortcuts`, so write it in that syntax (`Control+K`):
    it only tells the key, the library binds none. The shown keys are `kbd` elements, read as
    `ui.kbd` reads them, in the font of the menu and without boxes. An `icon` (an `IconName`, on a
    `MenuAction` or a `MenuLink`) is drawn before the label, decoration: the label says what the
    entry does
- `sheet` is a `dialog` docked to an edge, opened by `open_dialog` and closed by its button or
    Escape, its content in `dialog_body(id)`. `side` is `end` or `start` (a panel of the full
    height, from 23.75 to 30rem wide, which fills a narrow screen) or `bottom` (the full width, at
    most 85% of the window height); the edges follow the direction of the text. It appears without a
    transition
- `confirm_dialog` is an alert dialog (`role="alertdialog"`) opened by `open_dialog`. The `message`
    describes it, so assistive technology reads it when it opens. The confirm button sends `action`
    and closes the dialog, Cancel only closes it. With `variant="danger"` (the default) or
    `"subtle-danger"` the focus starts on Cancel, the safer choice, and the confirm button looks as
    that variant does; with another variant it starts on confirm. The `action` may have no `target`:
    answer it with `update(...)`, and the confirm button swaps nothing (`hx-swap="none"`); a swap
    other than `none` without a `target` is a `MarkupError`. The click closes the dialog before the
    answer comes, so the answer is never written into the dialog. The `action` takes no `confirm` of
    its own (it would ask twice) and disables nothing (a disabled button does not close the dialog):
    each is a `MarkupError`. To remove an element with the confirmed action, answer with
    `update(Remove(target=...), ui.toast(...))`. The lower-level way is to give the `Action` the
    element as `target` and `swap="delete"` and answer with a `toast` alone: htmx deletes the target
    whatever the response holds, where the default swap would leave it, as the toast goes out of
    band
- `popover` is a non-modal panel (`role="dialog"`) the browser opens and closes natively (Escape and
    a click outside close it) and puts next to the button, on the other side where it does not fit;
    where CSS anchor positioning is missing the client script places it (hook `POPOVER`). Unlike a
    menu it may hold controls and the page stays usable. It is named by `title`, or by the button
    without one. `align` is `start` or `end`, the edge of the button it lines up with, as for
    `menu`. The button carries `aria-expanded`, which the client script keeps in step; on opening,
    the script moves the focus to the first control of the panel (the panel itself when it has
    none), and the browser gives it back to the button on closing. `id` is the id of the panel and
    the prefix of the ids of the button (`<id>-button`) and the title
- `tooltip` makes the button itself, so that it is tied to its text by `aria-describedby`: `label`
    is what the button says and its name, `action` what pressing it does (nothing by default). The
    text is a manual popover, so it lives in the top layer and no scrolling or clipping ancestor (an
    inset list, an accordion, a popover panel, a dialog) cuts it off. The client script shows it
    while the pointer is over the button or the tip, or the focus is on the button (the pointer can
    reach it, WCAG 1.4.13: it stays a moment after the pointer left), places it on the `placement`
    side and on the other where it does not fit, and hides it on Escape until the pointer and the
    focus have both left (hook `TOOLTIP`, whose value is the `placement`). Without the script the
    tip is never shown, and `aria-describedby` still gives the text to assistive technology. It is a
    description in plain text, never something to act on
- Toasts are described under [Toasts](#toasts)

### Toasts

A page holds one `toast_region` - every region is fixed in the same corner, so a second one would
overlap it - which `page` already puts after `main` (so a keyboard user reaches the content first),
and any htmx response may carry a `toast`, which htmx moves into the region out of band (`target=`
names another `toast_region` - a status toast sent to any other element is dropped by htmx: a
`Target`, or a selector as text, without a `:` or a `,` - a status toast is sent to a child of it,
so either would misroute it and is a `MarkupError`). The region has no live role of its own, as an
alert inside a polite live region would be a nested one, which browsers announce inconsistently: it
holds one polite live region (`aria-live="polite"`, present from the start) for the statuses, and
the alerts are put into the region itself, beside it. Errors and warnings are alerts
(`role="alert"`) and stay until their dismiss button (an icon button; `dismiss_label=` is its
accessible name and tooltip) removes them. The rest are statuses: they carry no role of their own,
as the polite live region announces them, and they fade away by CSS after `duration` seconds - 8
when `duration` is `None`, else a number from 1 to 600 (anything else is a `MarkupError`), waiting
while hovered or focused. A `title` is a short line above the `text` and an `action` (a `ui.link`,
say) stands before the dismiss button, so a toast which fades takes none (a `MarkupError`: it is
gone before a keyboard or screen-reader reader can reach it); a toast without a `title` shows its
text in the look of one. A duration other than the default is applied by the client script, as a
style attribute is not allowed by the content security policy: a status toast which fades carries
its duration in milliseconds (`data-toast`) and the script times the fade; the value is empty on an
alert and on a persistent toast. An alert always stays, so a number for one is a `MarkupError`.
`duration="persistent"` keeps a toast of any tone until it is dismissed, with the same dismiss
button - for a notice which must not vanish on a reader who needs more time (WCAG 2.2.1). A
dismissed toast hands the focus to the next one, else back to the element which had it before the
toast appeared, else to the page's `main`.

While a modal dialog is open (`dialog`, `sheet`, `confirm_dialog`) the client script holds the
region in the topmost one, as the browser makes the rest of the page inert: the toasts are above the
backdrop and can be used, and they go on after the dialog closed. In a `sheet` they are at the top,
off its close button and the buttons at its end. The region is then the last child of the `dialog`,
or of the `body` afterwards, so find it by its `id`, not by where it stands. An alert which was
announced loses its `role` as it moves, so that it is not announced twice.

Endpoint contract: a toast may be sent next to the fragment it belongs to. `update` passes a toast
on with the other changes, or alone: `update(ui.toast(...))` leaves the element which sent the
request as it is. With `fragment_response`, make the request `swap="none"` and answer with
`ui.toast(...)` alone, as htmx 4 still moves the out-of-band content. A `target` given as text must
not hold a `:` (`#a:not(.b)`), which htmx 4 cuts the swap at: it is a `MarkupError`, give the
element as a `Target`. A `dismiss_label` is for a toast which stays; given for one which fades it is
a `MarkupError`:

```python
from paive import Action, ui, update

ui.button("Pin", Action(endpoint="orders/7/pin", method="post"))


async def pin(request):
    return update(ui.toast("Pinned", tone="success"))
```

To remove an element and tell so, answer with `Remove` and the toast. The element needs an id, as a
`view` gives it:

```python
from paive import Action, Node, Remove, ui, update, view


@view
def _order_line(number: int) -> Node:
    return ui.card(
        f"Order {number}",
        ui.button("Delete", Action(endpoint=f"orders/{number}", method="delete")),
    )


order_line = _order_line.keyed(lambda number: number)


async def delete(request):
    number = int(request.path_params["number"])  # the key is in the address, `orders/{number}`
    return update(Remove(target=order_line.target(number)), ui.toast("Deleted", tone="success"))
```

The lower-level way is to send the request with the element as `target` and `swap="delete"` and
answer with the toast alone: the swap removes the target whatever the response holds, while the
default swap with a response of nothing but an out-of-band toast leaves it.

```python
from paive import Action, ui

ui.button("Delete", Action(endpoint="orders/7", method="delete", target="#order-7", swap="delete"))
```

## Lists

| Component                                                                                                                                                                                       | Purpose                                                                                                                                                    |
| ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `list_view(*rows, label=None, divided=True, inset=False, id=None)`                                                                                                                              | A list of rows: `list_row`s, or any `li`                                                                                                                   |
| `list_row(title, *, description=None, leading=None, trailing=None, href=None, current=False)`                                                                                                   | A row: `leading` (an avatar or an icon), a title with its description, `trailing` content                                                                  |
| `nav_list(*entries, label, current=None, orientation="vertical", id=None)`, `NavItem(label=, href=, icon=None, badge=None)`, `NavSection(title=, items=)`                                       | Links in a `nav` landmark: a side menu or, `horizontal`, a top bar; a text or number `badge` gets a quiet box, a `ui.badge` or `ui.tag` is placed as it is |
| `steps(*labels, current, label=None, done_text=None)`                                                                                                                                           | The progress of a process of several steps - a wizard, a checkout; `current="finished"` is all done                                                        |
| `timeline(*entries, label, id=None, heading_level=3, more_endpoint=None, live_endpoint=None)`, `TimelineEntry(title=, at=, description=None, actor=None, icon=None, tone="info", content=None)` | Dated entries, newest first, grouped by day; older ones paged in, new ones streamed                                                                        |
| `timeline_entries(*entries, more_endpoint=None)`                                                                                                                                                | The entries of a timeline alone: what a request for older ones answers, and each message of its live stream                                                |

```python
from paive import ui
from paive.components import NavItem, NavSection

ui.list_view(
    ui.list_row(
        "Ada Lovelace",
        description="Engineer",
        leading=ui.avatar("Ada Lovelace", decorative=True),
        trailing=ui.tag("admin"),
        href="people/ada",
    ),
    ui.list_row(
        "Grace Hopper", description="Admiral", leading=ui.avatar("Grace Hopper", decorative=True)
    ),
    label="People",
    inset=True,
)

ui.nav_list(
    NavItem(label="Overview", href="/", icon=ui.icon("home")),
    NavSection(title="Sales", items=[NavItem(label="Orders", href="/orders", badge="3")]),
    label="Main",
    current="/",
    id="main-nav",
)

ui.steps("Cart", "Address", "Payment", current=1)
```

Accessibility:

- `list_view` is a `ul` with `role="list"`, as Safari drops the list semantics of a list without
    bullets. A `label` names it. Rows are `divided` by borders; an `inset` list is a surface of its
    own with rounded corners
- A `list_row` with an `href` has a title which is a link covering the whole row: the row is one big
    target. The `trailing` content stays above the link and clickable, and nothing else does, so put
    no controls into `leading`. A row is at least 3rem high. `current=True` needs an `href`: the
    link is `aria-current="page"`, with a border and an accent tint as well
- `nav_list` is a `nav` named by `label`. `current` is the `href` of the item which leads to the
    page shown (`aria-current="page"`, with an accent tint, accent text and a bold label, no bar),
    where none is given the item which leads to the declared screen being served, else to its
    nearest ancestor (see [The screen above](screens.md#the-screen-above)), and none on any other
    page. A `current` which no item has, or more than one does, is a `MarkupError`. The `icon` of a
    `NavItem` is hidden from assistive technology, so the label is the name of the link. A
    `NavSection` is a group named by its title, plain text: a heading would put the entries of a
    menu into the outline of the page. The sections are named through `<id>-section-<index>`, `id`
    is required with a section and is unique in the page
- `steps` marks the `current` step (an index from 0) with `aria-current="step"` and a bold label;
    steps before it are done and show a check mark, and say `done_text` in text for assistive
    technology, so no state is told by colour alone. A `current` outside the steps is a
    `MarkupError`. The steps wrap, and are a column on narrow screens

### Timeline

`timeline` is a list of dated entries, newest first, grouped by day: an `ol` named by `label`, in
which each day opens with a heading of the level `heading_level` before its first entry. An entry is
a `TimelineEntry`: a `title`, the moment `at`, and optionally a `description` (a muted line), an
`actor` (before the time), an `icon` or a plain dot as its marker, a `tone` which colours the marker
(`success`, `warning`, `error`; `info`, the default, is the plain look - the colour is a hint, say
the outcome in the title) and `content`, any node under the description.

```python
from datetime import UTC, datetime

from paive import ui
from paive.components import TimelineEntry

ui.timeline(
    TimelineEntry(
        title="Deployed.",
        at=datetime(2026, 3, 2, 17, 5, tzinfo=UTC),
        actor="CI",
        icon="check",
        tone="success",
    ),
    TimelineEntry(title="Build started.", at=datetime(2026, 3, 2, 16, 0, tzinfo=UTC), actor="CI"),
    TimelineEntry(title="Opened.", at=datetime(2026, 3, 1, 9, 30, tzinfo=UTC)),
    label="Activity",
    id="activity",
    heading_level=2,
    more_endpoint="activity?after=3",
    live_endpoint="activity/events",
)
```

- The days are those of the `time_zone` of the `Formats` of the context (a `datetime` without a time
    zone is UTC) and the headings are written by `day`. Pass the entries newest first: a heading is
    written wherever the day changes from the entry before
- `more_endpoint` is the address of the next, older entries (a text, or a handler or an `Endpoint`):
    the list ends in a `load_more`, which loads by click and by scrolling. The endpoint answers
    `ui.timeline_entries(*older, more_endpoint=...)`, with no `more_endpoint` at the end. The
    entries come with their day and without a heading: the client script puts the day headings right
    after any swap into the list, so a day which goes on gets no second heading
- `live_endpoint` is the address of a stream of server-sent events (see
    [Server-Sent Events](frontend.md#server-sent-events)): once the page is ready the list connects
    to it, and each message, a `ui.timeline_entries(entry)`, is put at the top. A new entry at the
    top of a day already shown moves the heading up to it. A finite stream ends with `STREAM_END`,
    which closes the list's connection. The list is no `aria-live` region, as that would read the
    older entries which `more_endpoint` pages in as well: a visually hidden `status` beside the list
    (the list is then in a `div` with it) gets the title of the newest entry as the stream brings
    it, which assistive technology reads politely
- `id` is the id of the list, `heading_level` is 2 to 6; an empty `title` or `label` is refused. The
    list has the hook `TIMELINE` (`data-timeline`)

## Navigation

| Component                                                                                         | Purpose                                                |
| ------------------------------------------------------------------------------------------------- | ------------------------------------------------------ |
| `tabs(*items, label, id, current=None, loading=None, size="medium")`                              | A tab widget which switches panels in the browser      |
| `nav_tabs(*items, target, label, current=None, size="medium")`                                    | Tabs as navigation: each loads its panel into `target` |
| `breadcrumbs(*items, label=None, id=None, more_label=None)`                                       | The path to the current page                           |
| `pagination(page, *, endpoint, target, id=None, param="page", previous_label=, next_label=, ...)` | Previous and next buttons around `Page n of m`         |
| `load_more(*, endpoint, label=None, auto=True, container="div", columns=1)`                       | A button which loads the next items of a list          |

```python
from paive import Target, ui
from paive.components import Crumb, LazyTab, NavTab, Tab, Term

ui.tabs(
    Tab(key="info", label="Info", content=ui.key_values(Term(name="Status", value="open"))),
    LazyTab(key="history", label="History", endpoint="orders/7/history"),
    label="Order",
    id="order-tabs",
)

ui.breadcrumbs(Crumb(label="Orders", href="/orders"), Crumb(label="Order 7"))

PANEL = Target(id="panel")
ui.nav_tabs(
    NavTab(label="Open", endpoint="orders/open"),
    NavTab(label="Closed", endpoint="orders/closed"),
    current="orders/open",
    target=PANEL,
    label="Orders",
)
```

`size` of `tabs` and `nav_tabs` is `"medium"` (34px high, 14px text) or `"small"` (26px high, 12px
text), for the toolbar of a card. The tabs stay on one line: where they do not fit the list scrolls
sideways, with the chosen tab in view.

`tabs` (client-side):

- Follows the WAI-ARIA tabs pattern: arrow keys, `Home` and `End` move between the tabs and the
    selection follows the focus, only the selected tab is in the tab order, and a panel is focusable
    while it holds nothing which is (the client script takes the stop away once it does). The client
    script does the switching and sends `SHOW` (`pv:show`) to the panel it shows; without it the
    selected panel is shown and the others stay hidden
- `Tab(key, label, content, icon=None, count=None)` is rendered with the page. `key` is unique,
    holds only ASCII letters, digits, `-` and `_`, and is part of the ids of the tab and its panel
    (`<id>-tab-<key>`, `<id>-panel-<key>`). `label` names the tab list, `current` is the key shown
    first (the first tab when not given). An `icon` (on `Tab`, `LazyTab` and `NavTab`) is a
    decorative icon before the label of the tab
- A `count` (on `Tab`, `LazyTab` and `NavTab`) is how many items are behind the tab: a `badge` after
    the label, the number written in the `Formats` of the context. It is a part of the name of the
    tab (`Open 12`), and the tab keeps its height. `0` is shown, `None` writes nothing and a
    negative count is refused
- Endpoint contract of a `LazyTab(key, label, endpoint, placeholder=, icon=None, count=None)`: its
    panel sends a `GET` to its `endpoint` the first time it is shown (`pv:show once`; at once for
    the selected tab) and replaces the content of the panel with the answer, which is kept. The
    `placeholder` (a `loading` notice by default) stands until then

`nav_tabs` (server-side):

- They are navigation, not a tab widget: the tab whose endpoint is `current` has `aria-current`,
    without one the tab which leads to the declared screen being served, as in a `nav_list`. An
    endpoint which is a fragment gives `current`. Answer each endpoint with the tabs and the panel
    together, as `target` holds both, so the mark follows. Each tab has the id
    `<target id>-tab-<index>`, which keeps the focus on it after the swap. A newer click replaces
    the request of the one before
- `NavTab(label, endpoint, push_url=None, icon=None, count=None)`: with a `push_url` (an address, as
    `Action.push_url`) the tab puts the address of its page in the history, so the tab survives a
    reload and Back and Forward. That route answers the whole page with `nav_tabs(current=...)` set
    to it (`current` matches a tab's `push_url` as well as its `endpoint`); Back and Forward load
    that page whole (`history="reload"`). Without a `push_url` nothing is pushed. Of the declared
    handlers it takes a `screen` alone, as a reload of a fragment would show a part of a page; so
    does `push_url=True` of an `Action`, which pushes its `endpoint`

`breadcrumbs`:

- `Crumb(label, href=None)`. The last item is the current page: `aria-current="page"`, not a link,
    its address may be `None`. Every item before it needs an address. `label` names the navigation.
    A path of more than four items with an `id` is folded: the first item, a "more" button, the item
    before the current page and the current page are shown, and the items between go into a menu of
    links behind the button (the `id` is the prefix of the ids of the menu, `<id>-more`, and of its
    button). Without an `id` every item is shown. `more_label` names the button
    (`Texts.breadcrumbs_more_label`, "Show hidden levels")

`pagination`:

- Endpoint contract: a `GET` of `endpoint` with the page number as `param` (after the query the
    endpoint already holds), placed in `target`. The server reads the number, builds a `Paging` and
    answers the page, with its own `pagination` (the buttons are replaced with the page). The
    buttons have the ids `<id>-previous` and `<id>-next`, `<id>` being the id of `target` (a
    `Target`, or a selector `#<id>`; any other selector has none to derive them from), so the focus
    stays on the button which was used - two paginations of one target repeat them, which rendering
    refuses. Give each its own `id` (above and below a list): it is written on the `nav` and the
    buttons are `<id>-previous` and `<id>-next` instead, whatever the `target` is. The end of the
    pages is a disabled button: it cannot take the focus, so the client script gives it to the
    enabled button beside it - on the last page, Previous. The labels, the name of the navigation
    and the `status` template (`number`, `count`) are yours
- A number beyond the last page is an error of `Paging`, so an address which points nowhere is
    answered by the application, as a `404`:

```python
from haiway import ValidationError
from paive import Paging, Target, fragment_response, ui
from starlette.exceptions import HTTPException

ORDERS = Target(id="orders")
ALL = [f"Order {number}" for number in range(1, 96)]


async def orders(request):
    try:
        paging = Paging(
            total=len(ALL), per_page=20, number=int(request.query_params.get("page", 1))
        )
    except ValueError, ValidationError:
        raise HTTPException(404) from None

    return fragment_response(
        ui.vstack(
            *paging.slice(ALL),
            ui.pagination(paging, endpoint="orders", target=ORDERS),
            element="div",
            label="Orders",
        )
    )
```

`load_more`:

- Endpoint contract: a `GET` of `endpoint` which answers with the next items followed by a new
    `load_more`, or with the items alone at the end. The answer replaces the button's wrapper, which
    is valid where it stands: `div` after the items of a `div`, `li` at the end of a `ul` or `ol`,
    `tr` at the end of a table body (with one `td` spanning `columns` columns). The answer's items
    and its `load_more` are of the same kind
- It is always a button, so the keyboard reaches it; `auto=True` also loads when it scrolls into
    view, `auto=False` only on click. When the button had the focus (a click or the keyboard), the
    client script moves it to the first item of the answer after the swap (to `main` when it holds
    none); a load by scrolling, or one the user moved the focus away from, never moves it

```python
from paive import ui
from paive.markup import htmx

FIRST_ITEMS = [f"Item {number}" for number in range(1, 21)]

htmx.ul(
    *(htmx.li(item) for item in FIRST_ITEMS),
    ui.load_more(endpoint="items?after=20", container="li"),
)
```

## Forms and Validation

| Component                                                                                                                                                              | Purpose                                                                                                                 |
| ---------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------- |
| `form(*children, endpoint, method="post", target=None, swap=None, disable=None, label=None, id=None, reset=False, multipart=False, native_validation=True, data=None)` | Sends its fields                                                                                                        |
| `form_actions(*children, align="start", sticky=False)`                                                                                                                 | The row of a form's buttons; `align` is `start`, `end` or `between`; a `sticky` row stays at the bottom of what scrolls |
| `unsaved_status(text=None, *, form=None, changed_text=None)`                                                                                                           | How many changes of a form are not saved, empty while there are none                                                    |
| `fieldset(legend, *children, id=None, hint=None, error=None)`                                                                                                          | A group of fields named by its legend                                                                                   |
| `error_summary(*errors, title=, heading_level=2, ids=None, id=None)`                                                                                                   | The errors of a form as links to the control of each                                                                    |
| `model_form(kind, *children, endpoint, labels, submit_label=None, value=None, errors=None, autofocus=None, method="post", label=None, actions=None, id=None)`          | A form built from a `State`, which `bind_form` reads                                                                    |
| `fields_of(kind, *, labels, value=None, errors=None, autofocus=None, prefix=None)`                                                                                     | The controls of a `State` by field name, for a layout of your own                                                       |
| `filters(*children, endpoint, target, label, trigger=, clear_label=None)`                                                                                              | A `GET` form which sends its fields when one changes                                                                    |
| `filter_button(label, *, name, options, value=None, id=None, disabled=False, any_text=None, clear_label=None)`                                                         | A filter of `filters` as a button: one value of `options`, or none                                                      |
| `hidden(*, name, value)`                                                                                                                                               | A hidden input                                                                                                          |

Fields:

| Component                                                                                                    | Purpose                                                                                                                                                                                                                                     |
| ------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `field(label, *, name, type="text", ...)`                                                                    | A labelled input of text; see below for its type and options                                                                                                                                                                                |
| `password_field(label, *, name, autocomplete=None, autofocus=False, placeholder=None, min_length=None, ...)` | A password input with a button which reveals what was typed                                                                                                                                                                                 |
| `number_field(label, *, name, value=None, min=None, max=None, step=None, ...)`                               | A number input, with `int` or `float` values                                                                                                                                                                                                |
| `text_area(label, *, name, rows=4, mono=False, autogrow=False, counter=None, ...)`                           | Multi-line text                                                                                                                                                                                                                             |
| `select(label, *, name, options, value=None, placeholder=None, ...)`                                         | One of the `options`                                                                                                                                                                                                                        |
| `checkbox(label, *, name, checked=False, value="true", required=False, disabled=False, ...)`                 | Sends `value` only while checked                                                                                                                                                                                                            |
| `switch(label, *, name, checked=False, value="true", required=False, disabled=False, action=None, ...)`      | A checkbox with `role="switch"`, for a setting which applies at once; with an `action`, a `GET` or `DELETE` sends the switch alone (only while it is on), a `POST`, `PUT` or `PATCH` the form around it, or the switch alone outside of one |
| `checkbox_group(legend, *, name, options, values=(), ..., layout="stack")`                                   | A choice of any number of options                                                                                                                                                                                                           |
| `radio_group(legend, *, name, options, value=None, ..., layout="stack")`                                     | A choice of one option                                                                                                                                                                                                                      |
| `checkbox_set(legend, *, name, options, values=(), mono=False, disabled=False, ...)`                         | A choice of any number of options under a head box which checks or clears them all, with a count                                                                                                                                            |
| `combobox(label, *, name, options=(), suggestions=None, value=None, custom=False, ...)`                      | One of many options, searched by typing                                                                                                                                                                                                     |
| `multi_select(label, *, name, options=(), suggestions=None, values=(), custom=False, ...)`                   | Any number of many options, shown as chips                                                                                                                                                                                                  |
| `value_list(label, *, name, values=(), type="text", ..., add_label=None, remove_label=None, item_text=None)` | A list of values, one input for each, which the user adds to and removes from                                                                                                                                                               |
| `suggested(*options, empty=None)`                                                                            | The answer of an endpoint of `Suggestions`                                                                                                                                                                                                  |
| `slider(label, *, name, min, max, step=None, value=None, min_label=None, max_label=None, ...)`               | A range input with its value shown beside the label                                                                                                                                                                                         |
| `date_field(label, *, name, value=None, min=None, max=None, step=None, picker="native", ...)`                | A date input, with `date` values                                                                                                                                                                                                            |
| `time_field(label, *, name, value=None, min=None, max=None, step=None, ...)`                                 | A time of day input, with `time` values                                                                                                                                                                                                     |
| `datetime_field(label, *, name, value=None, min=None, max=None, step=None, picker="native", ...)`            | A date and a time under one label, with `datetime` values in the time zone of the `Formats`                                                                                                                                                 |
| `month_field(label, *, name, value=None, min=None, max=None, step=None, ...)`                                | A month input, with `date` values written as their month                                                                                                                                                                                    |
| `week_field(label, *, name, value=None, min=None, max=None, step=None, ...)`                                 | A week input, with `date` values written as their ISO week                                                                                                                                                                                  |
| `file_field(label, *, name, accept=None, multiple=False, ...)`                                               | A file input                                                                                                                                                                                                                                |
| `drop_zone(label, *, name, accept=None, max_size=None, max_files=1, ...)`                                    | A file input to which files are dragged, with a list of the files chosen                                                                                                                                                                    |

Every labelled field takes `id`, `hint` and `error`, and most `required`, `disabled`, `value`; the
table above names what each adds. `text_area` and `select` take `autocomplete` and `autofocus` as
`field` does. `field` takes `type` (`text`, `password`, `email`, `search`, `url`, `tel`),
`autocomplete`, `autofocus`, `placeholder`, `readonly`, `input_mode`, `suggestions` (not for a
`password`: a `MarkupError`), `validate_endpoint`, and the limits of text: `pattern`, `min_length`
and `max_length`. A number has `number_field`, which takes `value`, `min` and `max` as `int` or
`float` (written plain: `0.5`, `1000000`) and `step` (a number above zero or `"any"`, which accepts
fractions, as for a `slider`; without one the browser takes whole numbers), besides `placeholder`,
`autocomplete`, `autofocus`, `readonly` and `validate_endpoint`; a `min` above its `max`, and a
`value`, `min` or `max` which is not a finite number, are a `MarkupError`. Dates and times have
fields of their own, see [Dates and times](#dates-and-times). Each field takes only the parameters
its control has. Limits are what the browser accepts: they write no hint, so give the `hint` from
the same constant (the controls of a form built from a `State` are different: they write a default
hint from the limits it declares, see the markers of `bind_form` below). `layout` of a group is
`stack` or `inline`.

`counter` of a `field` and a `text_area` is the most characters the server takes, and shows them
under the control with those typed (`62 / 280`, `field_counter_text` of `Texts`), in step with the
typing. It counts as `bind_form` does for a `Length`: UTF-16 code units, as browsers do, so an emoji
is two or more, and a line break as one. The whitespace around the text counts too, which
`bind_form(strip=True)` leaves out. A counter only tells: nothing is cut while typing or pasting, a
count over the limit takes the colour of an error, and the server refuses the text. A screen reader
reads the counter with the control, and is told once, when the typing pauses, that the limit is near
(the last tenth of it, at most 20 characters: `field_counter_left_text`) and that it is passed
(`field_counter_over_text`). Without the client script there is no counter.

`min_label` and `max_label` of a `slider` say what its ends mean ("Precise", "Creative"). They stand
under the track, swapped with it on a right-to-left page, and describe the slider.

`password_field` takes `id`, `autocomplete` (`"current-password"`, `"new-password"`), `autofocus`,
`placeholder`, `min_length`, `required`, `disabled`, `hint`, `error`, `reveal_label` and
`hide_label`, and no `value`: a secret is never sent back to the browser. A button in the box of the
input, at its end, turns the input to text and back; it needs the client script, without which the
field is a plain password input. The button is a toggle (`aria-pressed`) with one name in both
states, `reveal_label` (`Texts.password_field_reveal_label`: `Show {label}`), and a tooltip which
says `hide_label` (`password_field_hide_label`: `Hide {label}`) while the text is revealed. The
input is a password one again when its form is sent - by a submit, or by a request of htmx whose
source is the form or a button of it - and when the form is reset. The button of a `disabled` field
is written `disabled` too: a script of the application which enables the input enables both.
`field(type="password")` has no button.

```python
from paive import ui
from paive.components import Option, OptionGroup

ui.form(
    ui.field("Name", name="name", required=True, autocomplete="name", hint="As on the invoice"),
    ui.number_field("Quantity", name="qty", min=1, max=99, step=1),
    ui.select(
        "Country",
        name="country",
        options=[
            Option(value="pl", label="Poland"),
            OptionGroup(label="Other", options=["de", "fr"]),
        ],
        placeholder="Choose",
    ),
    ui.radio_group("Delivery", name="delivery", options=["post", "courier"], value="post"),
    ui.checkbox_group("Extras", name="extras", options=["gift", "insurance"], values=["gift"]),
    ui.checkbox("I accept the terms", name="terms"),
    ui.switch("Notify me", name="notify", checked=True),
    ui.slider("Volume", name="volume", min=0, max=10, value=5),
    ui.fieldset(
        "Address",
        ui.field("Street", name="street"),
        ui.text_area("Notes", name="notes", rows=3, autogrow=True),
        id="address",
    ),
    ui.file_field("Attachment", name="attachment", accept=[".pdf", "image/*"]),
    ui.hidden(name="source", value="web"),
    ui.form_actions(ui.button("Order", "submit")),
    endpoint="orders",
    target="#orders",
    label="New order",
    reset=True,
    multipart=True,
)
```

Accessibility, which every field shares:

- The `label`, `hint` and `error` are connected to the control by ids (`aria-describedby`), and an
    `error` marks the control invalid. An `error` replaces the `hint`: only the error is shown and
    named by `aria-describedby`, so an error says what is expected, as the errors of `Length` and
    `Bounds` do (`Characters: at most 80`), not only that the value is wrong. A `required` field,
    select or text area has a visible `*` after its label, hidden from assistive technology as the
    native attribute is the signal. A group (`checkbox_group`, `radio_group`) is a `fieldset` named
    by its `legend`; its options have the ids `<id>-0`, `<id>-1` and so on, all marked invalid with
    an `error`. HTML cannot require at least one checkbox of a group: `required` writes the mark and
    says `required_text` (`checkbox_group_required_text` of `Texts`) to assistive technology in the
    legend, so the server checks it and answers with an `error`. A `checkbox_group` also writes a
    hidden input which sends its `name` under the key `pv-lists`, so `bind_form` reads it with
    nothing checked as an empty list, not as absent (see below)
- A `checkbox_set` is a group of checkboxes as a `checkbox_group` is (the ids, the `pv-lists`
    input), drawn as a tile. Its legend is a row of a head box, which sends nothing and is named
    `all_label` (`checkbox_set_all_label` of `Texts`, "Select all"), the legend and the count,
    `count_text` with `{checked}` (required) and `{total}` (`checkbox_set_count_text`, "{checked} of
    {total}"); a disabled option counts in neither. With the script the head box checks or clears
    every option which is not disabled and shows all, some (mixed) or none checked, and the count
    follows, after a reset of the form too; without it the head box is hidden. `mono` writes the
    labels of the options in the monospace font; `disabled` disables the whole set, which then sends
    nothing
- A `checkbox_group`, a `radio_group` and a `checkbox_set` also take a `DescribedOption` (`value`,
    `label`, `disabled` as an `Option`, and a required, non-blank `description`): it shows the
    description under its label and describes its input with it (`aria-describedby`). The other
    controls show the label alone and take an `Option`, so a `DescribedOption` given to them is a
    type error
- `form(label=...)` is its accessible name. `reset=True` clears the form once its own submit
    succeeded (2xx) and nothing in it was edited meanwhile: a refused one keeps what was typed, and
    a request of a control inside it (a live `validate_endpoint`, an editor preview) never resets
    it. `id` is the id (a `str` or a `Target`) of a form which is itself the target of its answer
- `select` has an empty first option, worded `placeholder`, unless it is `required` and has a
    `value`; a `value` which is not the value of an enabled option, and a repeated option value, are
    errors
- `slider` shows its value in an `output` (`<id>-output`) which the client script keeps in step; it
    is no live region, as a slider announces its own value. The script also keeps the fill of the
    track (`--slider-value`): without it Chromium and WebKit draw the track without a fill. Without
    `value` it starts in the middle
- `switch` is for a setting which applies at once, `checkbox` for a choice sent with a form: give a
    `switch` an `action=` and a change sends it - the switch with it, `name` and `value` while on,
    nothing while off - the newest request replacing a running one. A `checkbox` and a `switch` take
    `required` (the mark of a `field` and the native `required`) and `disabled`; the state shows by
    the place of the thumb as well as by colour
- `file_field` and `drop_zone` need `form(..., multipart=True)`: a field cannot tell which form it
    is in, and a form of another encoding sends only the names of the files, so a `form` holding a
    file input without `multipart=True` is a `MarkupError`. `accept` is a hint to the user's dialog,
    never a check

Unsaved changes:

- `unsaved_status` is a `role="status"` line which the client script fills at each change of its
    form - the one it is in, or the one whose id is the `Target` `form` - with `text`
    (`unsaved_status_text` of `Texts`, "Unsaved changes: {count}"), `{count}` being the controls
    which differ from what the page wrote: their default values, checks and selections, which the
    browser keeps. A control counts when it has a name, is enabled and is not hidden; a group of
    radio buttons is one control, each checkbox of a `checkbox_set` its own (its head box, which has
    no name, none), and a file input does not count. The status is always in the page, so its first
    count is read out like the others; while nothing differs, and without the script, it is empty
    and shows nothing nor takes room. A checkbox or a radio button which differs gets a 6px dot
    after its label, with `changed_text` (`unsaved_status_changed_text`, "unsaved change") hidden in
    it, so its name says it
- A reset of the form empties it. Once a request of the form itself succeeds (2xx), what it sent is
    what the form was given, and the count starts again from there, unless the form is `reset=True`
    and is reset (its reset brings back the defaults; one edited while it was sent is not reset, and
    counts from what it sent) or the answer replaces it: a form swapped in counts from the values it
    was written with
- `form_actions(sticky=True)` pins the row of the buttons to the bottom of the element which scrolls
    (a `scroll_area`, a `sheet`, the page), on the surface with a divider above, while the form goes
    on below it; it is the last child of the form. Give the fields `scroll-margin-bottom` of its
    height where they are reached by the keyboard, for the row not to cover what has the focus. In a
    `card`, `scroll_area`, `dialog`, `sheet` or the page `main` whose last child is the form, the
    row lies flush with their bottom and side edges, across their padding

```python
from paive import ui

ui.scroll_area(
    ui.form(
        ui.field("Name", name="name", value="Release bot"),
        ui.checkbox_set("Permissions", name="scopes", options=["read", "write"], values=["read"]),
        ui.form_actions(
            ui.button("Delete", variant="subtle-danger"),
            ui.spacer(),
            ui.unsaved_status(),
            ui.button("Discard", "reset", variant="secondary"),
            ui.button("Save", "submit"),
            sticky=True,
        ),
        endpoint="key",
        label="Deploy key",
    ),
    label="Deploy key settings",
)
```

Validation:

- htmx 4 asks the browser to check the constraints of the fields (`required`, `pattern`, `min`...)
    before it sends a form, reporting and focusing an invalid field. `native_validation=False`
    writes `novalidate`: the server is then the only check, and answers with the `error` of every
    field
- The server answers a failed submit with the form again, each field carrying its `error` and its
    submitted `value`, and an `error_summary` above it, with `status_code=422`: a form made with
    `reset=True` resets on a 2xx answer to the form's own unchanged submit, so a `200` would clear
    what was typed. The summary is rendered with `autofocus`, which the browser honours for a page
    and the client script once it is swapped in (so a screen reader reads it first), and a click on
    a link focuses the control and brings its label into view (the client script). Without `errors`
    it renders nothing, so an answer can always pass what it found. Put one summary in a page, or
    give each its own `id` (`pv-error-summary` when not given). Links go to the id `ids[name]`, or
    `pv-<name>`; the id of a group is that of its `fieldset`, and the link focuses its first option
- **Live validation**: `validate_endpoint="check/email"` on a `field`, `text_area` or `select` sends
    the value to that endpoint once it is committed (`change`, never while typing, so a screen
    reader is not interrupted). The control is sent with the form around it, as for any request of a
    control, as a `POST` which is always `application/x-www-form-urlencoded`, also inside a
    `form(multipart=True)`, so `read_form` reads it. That is **the whole enclosing form**, not the
    one control: a file input is sent as its name only, never its bytes, and the endpoint reads only
    the fields it needs (a live preview of an editor is sent the same way). The same holds for every
    request of a control built with an `Action` - a button, a menu entry, a chip's remove - which is
    urlencoded where the form around it is multipart, and `read_form` and `read_form_values` refuse
    any other body with a `400`. The wrapper of the field has the id `<control id>-field`
    (`ui.field_target(id)` is its `Target`) and the answer replaces the whole of it (`outerHTML`):
    the endpoint answers **the same field built the same way, with or without an `error`, and echoes
    the submitted `value`**, or the field is empty again. The focus is put back by the id. The error
    of such a field is a `role="alert"`, the only error which is: a live region on a wrapper which
    is replaced would be new every time, which is not announced reliably, while an alert inserted is

```python
from paive import FieldMessage, fragment_response, read_form, ui


def email_field(value: str | None = None, error: str | None = None):
    return ui.field(
        "Email",
        name="email",
        type="email",
        validate_endpoint="check/email",
        value=value,
        error=error,
    )


EMAIL_FIELD = ui.field_target(
    "pv-email"
)  # the id of the wrapper: EMAIL_FIELD.id == "pv-email-field"


async def check_email(request):
    sent = (await read_form(request, limit=4096) or {}).get("email", "")
    return fragment_response(
        email_field(sent, None if "@" in sent else "Enter an address like ada@example.com")
    )


async def submit(request):
    form = await read_form(request, limit=4096) or {}
    error = None if "@" in form.get("email", "") else "Enter an address"
    errors = [] if error is None else [FieldMessage(field="email", message=error)]
    return fragment_response(
        ui.vstack(ui.error_summary(*errors), email_field(form.get("email"), error)),
        status_code=422 if errors else 200,
    )
```

Reading what a form sent:

- `read_form` gives one value per key, `read_form_values` every value of a repeated key
    (`checkbox_group` sends one value for each choice), `read_multipart` a `multipart/form-data`
    body as a `MultipartForm` (`fields`, and `files` of `UploadedFile`), see
    [Serving](frontend.md#serving). The server checks every value, whatever the browser was asked

Binding a form to a `State`: `bind_form(Signup, values)` builds the `State` from what `read_form`,
`read_form_values` or `MultipartForm.fields` returned, or answers a `FormErrors` with every failed
field at once - `*errors.messages` are the `FieldMessage`s `error_summary` takes (`fields` is the
same as a mapping from the name of a field to its message).

```python
from collections.abc import Mapping, Sequence
from typing import Annotated, Literal

from haiway import State, Verifier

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


async def signup(request):
    values = await read_form_values(request, limit=16_384)
    if values is None:
        return fragment_response(ui.message("Too large.", tone="error"), status_code=413)

    match bind_form(Signup, values, messages={"email": "Enter your email address"}):
        case FormErrors() as errors:
            return fragment_response(signup_form(values, errors.fields), status_code=422)

        case form:
            return fragment_response(htmx.p(f"Welcome, {form.email}."))
```

- The form is the content of `#signup` and targets it (the default `innerHTML` swap), so a refused
    answer replaces the summary and the form together, and a success replaces both
- The form is read by the fields of the `State`, through their keys (the alias, else the name). Keys
    which are no field - buttons, tokens - are ignored
- Supported field types are `str`, `int`, `float`, `bool`, `date`, `datetime`, `time`, `UUID`,
    enumerations and `Literal` of `str` or `int`, each also optional (but `bool`), and a `Sequence`
    or `Set` of them (not of `bool`). A union of enumerations and `Literal`s alone, as
    `Status | Literal["all"]`, has the choices of each in their order. Any other type, an optional
    `bool`, and a key of `messages` which is no field, raise `TypeError`. An `int` is ASCII digits
    with an optional sign, a `float` ASCII decimal or exponent notation and finite; `1_000`, `٣`,
    `nan`, `1e400` are refused. A `datetime` sent without an offset is read as the wall clock of the
    `time_zone` of the `Formats` of the context, and the field is bound to an aware `datetime` in
    that zone; a text with an offset is kept as it was sent. A text without an offset which the
    clocks of that zone show twice (they go back) or never (they go forward) is a field error, with
    the `BindingText` messages `ambiguous_datetime` and `nonexistent_datetime`
- A `datetime` `at` is read from the two inputs of `datetime_field`, `at-date` (`2026-01-31`) and
    `at-time` (`08:05`), where the form holds either, else from one text `at` (`2026-01-31T08:05`),
    as `form_values`, an address and an input of type `datetime-local` write it. Both blank is a
    blank field; a date without a time, or a time without a date, is a field error (`missing_time`
    and `missing_date` of `BindingText`) and never completed. A `Sequence` or a `Set` of them is
    read from one text each, as a `value_list` sends them
- A blank value (empty or whitespace only) is absent: a required field then fails and an optional
    one keeps its default. A scalar sent several times takes the last value which is not blank, a
    sequence takes them all. A `bool` is `True` when it is present, as a checkbox is, `False` when
    absent whatever its default, and is never required; its verifiers run. Verifiers are caught for
    `ValueError`, `TypeError` and `ValidationError` only, any other exception propagates
- A `Sequence` or `Set` which sent no value but blanks is absent too, unless the form names it under
    the key `pv-lists`: `ui.value_list` and `ui.checkbox_group` send their `name` there, beside
    their rows or boxes, so a list whose rows were all removed or whose boxes were all unchecked was
    cleared. It is empty then, even where its default is not (an optional one is empty, not `None`);
    one without a default still fails as missing, as a required group of checkboxes with none
    checked must, and a `Sensitive` one keeps its default, as no form shows it. Any request can name
    a list there, so a list which must never be empty says so with a `Verifier`, which runs on the
    empty list too. A list of a nested `State` is named by its dotted key (`address.phones`). A text
    of `pv-lists` which names no list of the `State` is ignored, as a key which is no field; a field
    sent under `pv-lists` itself is a `TypeError`. A form written by hand which sends a list sends
    its key there too, to be clearable
- Every failing field is collected, in the order of the fields. The message is the first that
    applies: the message of a `FieldError` raised by a verifier of the field, `messages` of its name
    (the form key or the field name), or a default by the type - "Enter a value" (a missing one),
    "Choose an option" (a missing choice), "Enter a whole number", "Enter a number", "Enter a date",
    "Enter a date and time", "Enter a time", "Choose one of the options" and else "Enter a valid
    value", or, for a limit declared on the `State` (see below), "Characters: at least {count}",
    "Characters: at most {count}", "Enter a value of at least {min}" and "Enter a value of at most
    {max}" for an `int` or a `float`, "Enter {min} or later" and "Enter {max} or earlier" for a
    date, a time or a datetime (`too_short`, `too_long`, `too_small`, `too_large`, `too_early`,
    `too_late` of `BindingText`)
- Limits are declared on the type with `Annotated`, which haiway requires to be the outermost
    annotation of the field (`Annotated[str, Length(max=80)] | None` is a `TypeError`; write
    `Annotated[str | None, Length(max=80)] = None`; a `type` alias of an `Annotated` counts as one,
    and is outermost too - `Name | None` of an alias `Name` is a `TypeError` as well):
    `name: Annotated[str, Length(min=2, max=80)]` for the number of characters of a single `str` (a
    `Sensitive` one too) and `age: Annotated[int, Bounds(min=0, max=150)]` for the smallest and
    largest value of an `int`, `float`, `date`, `time` or `datetime` (the bounds are of the kind of
    the field, see `Bounds`; a `datetime` bound without a time zone is UTC, and no `time` or
    `datetime` bound has a fraction of a second). A text is checked first and counted as the browser
    counts `minlength` and `maxlength`, in UTF-16 code units (an emoji is two) with a `"\r\n"` as
    one, so a text outside its `Length` is refused before the verifiers run; a value is checked
    against its `Bounds` after them (a `datetime` as a moment). In a message `{count}` is a whole
    number and `{min}` and `{max}` a number, a date, a time or a datetime written in the `Formats`
    of the context (a time on its clock: `8:00 AM` under `clock="12h"`, `08:00` on the 24-hour
    clock, with the seconds when it has some: `5:30:15 PM`, `17:30:15`). A marker on any other
    field, a bound of another kind than the field, a marker given twice, or one given as its class
    (`Annotated[str, Length]`) instead of a value of it, is a `TypeError`.
    `bind_form(..., strip=True)` strips every text of a `str` field which is not `Sensitive` before
    the `Length` and the verifiers, so the server counts the stripped text where the `minlength` of
    the browser counts what was typed; a secret is never stripped
- A field which declares a limit also tells the user of `ui.fields_of` and `ui.model_form` what it
    is: with no `hint` in its `FieldText`, its control gets a default hint written from the limits,
    "Characters: at least 2", "Characters: at most 80", "Characters: 2 to 80" or, when `min` equals
    `max`, "Characters: exactly 8" for a `Length`, "At least 0", "At most 150" or "From 0 to 150"
    for the `Bounds` of an `int` or a `float`, and "Earliest: {min}", "Latest: {max}" or "From {min}
    to {max}" for those of a `date`, a `time` or a `datetime` (`hint_length_min`, `hint_length_max`,
    `hint_length_range`, `hint_length_exact`, `hint_number_min`, `hint_number_max`,
    `hint_number_range`, `hint_earliest`, `hint_latest`, `hint_period` of `BindingText`; `Bounds`
    with the same `min` and `max` use the range text). Counts are written by the number format and
    bounds in the `Formats` of the context exactly as the refusal messages write them. A field
    without a limit, or with only a `Length` of `min=0`, which refuses nothing, and a select made by
    `options`, which offers only what the limits take, get no default hint; a `hint` of your own
    always wins and is never merged with the default, so to add words write the whole hint
- `Length`, `Bounds` and `Control` are haiway `State`s with keyword-only fields (`Length(max=80)`;
    `Length(80)` is a `TypeError`). Every way of making one checks it - the constructor, `updating`,
    `copy.replace`, `validate`, `from_mapping` - and a field which is wrongly typed or out of range
    raises haiway's `ValidationError`, which is not a `ValueError` (a `Length` with a negative
    `min`, a `max` below 1, a value which is not a whole number, or a `bool`; `Bounds` with a
    `bool`, a `float` which is not finite, a `time` or `datetime` with a fraction of a second, a
    `time` with a time zone; a `Control` with `lines` below 1 or not whole, a blank `autocomplete`
    or an unknown `picker`). What spans fields is a `ValueError`: a `Length` or `Bounds` with
    neither end, a `min` above the `max`, `Bounds` of different kinds
- `Control(lines=None, autocomplete=None, picker=None, counter=False)` is the third marker, for how
    the control of `ui.fields_of` is written where that is no word: `lines` makes a single `str`
    which is not `Sensitive` a text area of that many rows, `autocomplete` goes to an input (a text,
    a password, a `UUID`, a number, a date, a time or a datetime), a text area and a select, and
    `picker="calendar"` gives a single `date` or `datetime` the
    [calendar of `ui.date_field`](#the-calendar-of-a-date-field), and `counter=True` counts the
    characters of a text against the `max` of its `Length` (the [counter](#forms-and-validation) of
    `ui.field` and `ui.text_area`). `Control()` with nothing set changes nothing. A `Control` on a
    field which cannot take it - `lines` on anything but a text area (a select made by `options`
    too), `autocomplete` on a checkbox or a group of checkboxes, `picker` on anything but a single
    `date` or `datetime`, `counter` on anything but a text input or a text area with such a `max` -
    is a `TypeError` of `ui.fields_of` and `ui.model_form`, which choose the control; `bind_form`
    and `form_values` do not read a `Control` at all. Which control takes the focus is not a marker:
    it is the `autofocus` of the call
- `FieldError(message, field=None)` may also be raised by the `__init__` of the `State`, for a check
    across fields: with `field` it is the error of that field, without it, or naming no field, the
    error of the form as a whole, which comes back as `FormErrors.form` and not in `fields`. Any
    other exception propagates, as a bug of the application
- It reads a form into a `State`. `form_values(state)` is the other direction: the keys and texts a
    form showing `state` sends, what `bind_form` reads back for what a form holds - see below

Building the form from the `State` too: `ui.model_form(Signup, ...)` writes the form `bind_form`
reads, and `ui.fields_of(Signup, ...)` its controls one by one, for a layout of your own. Both take
the words from you, never from the names of the attributes, a `Description` or a verifier.

```python
from collections.abc import Mapping, Sequence
from typing import Annotated, Literal

from haiway import Sensitive, State

from paive import (
    Bounds,
    Control,
    FormErrors,
    Length,
    Node,
    bind_form,
    fragment_response,
    read_form_values,
    ui,
    update,
    view,
)
from paive.components import FieldText


class Settings(State):
    name: Annotated[str, Length(min=2, max=80)]
    port: Annotated[int, Bounds(min=1, max=65535)] = 8080
    mode: Literal["fast", "safe"] = "safe"
    admin: bool = False
    token: Annotated[str | None, Sensitive] = None
    notes: Annotated[str, Length(max=500), Control(lines=4)] = ""


LABELS: Mapping[str, str | FieldText] = {
    "name": FieldText(label="Name", hint="Shown to your team"),
    "port": "Port",
    "mode": FieldText(label="Mode", placeholder="Choose a mode"),
    "admin": "Administrator",
    "token": "Token",
    "notes": "Notes",
}


@view(name="settings-form")
def settings_form(
    value: Settings | Mapping[str, Sequence[str]] | None = None, errors: FormErrors | None = None
) -> Node:
    # a view, so the answer of a refusal replaces the whole form, summary included
    return ui.model_form(
        Settings, endpoint="settings", labels=LABELS, value=value, errors=errors
    )


async def settings(request):
    values = await read_form_values(request, limit=16_384)
    if values is None:
        return fragment_response(ui.message("Too large.", tone="error"), status_code=413)

    match bind_form(Settings, values):
        case FormErrors() as errors:
            return update(settings_form(values, errors), status_code=422)

        case saved:
            return update(settings_form(saved))
```

- `model_form(kind, *children, endpoint, labels, ...)` (all the parameters are in the table above)
    writes `ui.message(errors.form)` when there is one, an `error_summary` of `errors.messages`, the
    controls one under another, the `children` (a `ui.hidden` input, a note) and the row with the
    submit button (`submit_label`, else `model_form_submit_label` of `Texts`) followed by `actions`.
    The form has no `target` and no `swap`: the handler places the answer by id with `update`. A
    list with a form which adds to it answers `update(notes_view(...), note_form())` - the list and
    a fresh form, which is empty and has no errors - when the form is valid, and
    `update(note_form(sent, errors), status_code=422)` when it is refused (`notes_view` and
    `note_form` are views of your own). Native validation is off: the server is the check, and says
    what is wrong in your words. The form is the root of a view, which gives it its id
- `fields_of(kind, *, labels, value=None, errors=None, autofocus=None, prefix=None)` is the
    `Mapping` of the controls by the name of the field, in the order of the `State`. Each sends its
    value under the form key and has the id `pv-<key>`, which `error_summary` links to. With an
    `id`, `model_form` gives them `<id>-<key>` and the summary `<id>-error-summary`, so two forms in
    one page never share an id (a key which is itself `error-summary` would collide: alias such a
    field). `fields_of(prefix=...)` gives `<prefix>-<key>` the same way: give each `fields_of` form
    of one page its own prefix, and its `error_summary` the matching `ids=` and an `id=` of its own
- `labels` is keyed by field name or form key, as `messages` of `bind_form`, and has to cover every
    field; a missing or an unknown key is a `TypeError`. A text is the label, a `FieldText` adds the
    `hint`, the `placeholder` and the `options` - words only; what else a control needs is a
    `Control` on the `State`. A field with a limit and no `hint` gets the default hint of its limits
    (see the markers of `bind_form` above). The label is an accessible name, never empty
- The control is chosen by the type: `str` and `UUID` a text input (`required` unless the field has
    a default), `str` marked `Sensitive` a password input which never holds a value, with the button
    of `password_field` which reveals what was typed, `int` a number input of step 1, `float` one of
    any step, `bool` a checkbox (never required), `date` and `time` their inputs and `datetime` a
    `datetime_field`, the wall clock of the `time_zone` of the `Formats` (the fractions of a second
    are lost, and a time with seconds sets `step=1`), `Literal` of `str` or `int`, every enumeration
    and a union of these a `select` and a `Sequence` or `Set` of them a group of checkboxes. The
    value of an option is the text of the value (`str(member.value)` for an enumeration). A `str`,
    `int` or `UUID` given `options` is a `select`, a `Sequence[str]` given `options` a group of
    checkboxes. A `Sequence` or `Set` of `str`, `UUID`, `int`, `float`, `date`, `time` or `datetime`
    given no `options` is a `ui.value_list`: one input of the kind a single such field has for each
    value, in order with repeats kept (a `Set` in the order of its texts), which can be added to and
    removed from. An optional field (`X | None`) is its base. A `str` is a single line - the browser
    drops the line breaks of what is typed in a text input - unless it is marked
    `Control(lines=...)`, which makes it a `ui.text_area` of that many rows (`lines` is a
    `TypeError` on anything but a single `str` which is not `Sensitive` and has no `options`;
    `autocomplete` reaches an input, a text area, a select - one made by `options` or of a single
    `Literal` or enumeration too - and the inputs of a value list, and is a `TypeError` on a checkbox
    or a group of checkboxes). `autofocus` names the one field, by its field name or form key as
    `labels`, whose control takes the focus: an input, a password, a text area or a select, never a
    checkbox, a group of checkboxes or a value list; a name which matches no field, or such a field,
    is a `TypeError`; a `ui.error_summary` with errors of fields, placed before the controls
    (`ui.model_form` places it there), takes the focus instead, and a refusal of the form alone has
    no summary. A `Length` gives a text input, a text area or a password `minlength` and no
    `maxlength` - the browser would cut a longer text as it is typed or pasted, where `bind_form`
    refuses it with `too_long` and the user sees why; the default hint is how the user learns the
    maximum before that. A `Bounds` gives a number, date, time or datetime input `min` and `max` (a
    `datetime` as the wall clock of the `time_zone` of the `Formats`; seconds in a bound set
    `step=1`; a `datetime` bound which cannot be shown in that zone, as its wall clock there falls
    outside the years 1 to 9999, is not written to the control at that end, and the refusal writes
    the bound in UTC, or as it is given where it is past the calendar in UTC too); a select takes no
    limit, `bind_form` still enforces it, so an option which the limits always refuse is a
    `MarkupError`. A select gets no default hint of the limits (see the markers above), as it offers
    only what they take; a `hint` of your own is shown as for any control
- `value` is `None` (the defaults), an instance (shown through `form_values`) or the raw submission
    (what `read_form_values` returned, shown as typed: a text which is no choice of a select or a
    group is dropped, a scalar sent twice shows the last one, a list sent empty is empty). A secret
    is shown from none of them
- `bind_form`, `form_values` and `fields_of` raise `TypeError` for whatever `bind_form` cannot read
    (a nested `State` which a form cannot hold, a mapping, a union of anything but choices, a choice
    a form sends as a blank or as the text of another) and for a marker which does not fit (a
    `Length` on anything but a single `str`, `Bounds` on anything but a single `int`, `float`,
    `date`, `time` or `datetime` or of another kind than the field, a marker given twice or as its
    class); `fields_of` also for a `Control` which the control of its field cannot take, for a
    sequence of anything but texts and choices given `options`, `Sensitive` on anything but a single
    text, `options` which are not exactly the choices of a `Literal` or an enumeration (they only
    word them), and a `labels` or `errors` which names no field, or one twice (by its name and by
    its key). It raises `MarkupError` for words which ask a control for what it has no place for (a
    placeholder on a checkbox, a date, a list of dates or a group of checkboxes, `options` on a
    float or a password), for a value outside the `options` of its select, and for two controls
    which would write the same id - checked whatever `errors` holds (`name` with `name-hint`, a
    group `tags` with a field `tags-0`, a key `error-summary`)
- `form_values` is what `bind_form` reads back, but for what a form cannot hold: the fractions of a
    second, the time zone of a `time` (read back without one), a `datetime` without a time zone
    (read back aware, as UTC in the zone of the `Formats`) or in an hour the clocks of the zone
    repeat or skip (`bind_form` refuses it), a blank text, `X | None` holding `None` with a default
    other than `None` (an optional `Sequence` or `Set` holding `None` reads back empty), a secret,
    and a `Sequence[str]` given `options` (its order is the options', each text once). A choice in a
    sequence or a set is always written once, in the order of the choices. Under `pv-lists` it
    writes the key of every `Sequence` and `Set` which is not a secret, in the order of the fields,
    as the list controls send it, so an empty list reads back empty whatever its default
- The form is the `State`: `X | None` without a default is required and cannot be sent empty, an
    optional field with a default other than `None` cannot be cleared back to `None` (a blank is the
    default), a `Sequence` or `Set` field is cleared by its control whatever its default (no row,
    only blank rows or no box checked binds an empty one, through `pv-lists`), and a `Sensitive`
    field left blank on editing becomes its default. For a secret which keeps its value when blank,
    declare it `Annotated[str | None, Sensitive] = None` and read `None` as "keep"

A field typed as a `State` (or `State | None`) is a nested form: its fields are bound from dotted
keys, `address.street`, and `ui.fields_of` and `ui.model_form` write one control for each of them.

```python
from collections.abc import Mapping, Sequence
from typing import Annotated

from haiway import Alias, State

from paive import FormErrors, Node, bind_form, ui
from paive.components import FieldText


class Address(State):
    street: str
    city: str
    note: str | None = None


class Customer(State):
    name: str
    address: Address
    billing: Annotated[Address | None, Alias("bill")] = None


LABELS: Mapping[str, str | FieldText] = {
    "name": "Name",
    "address.street": "Street",
    "address.city": "City",
    "address.note": "Note",
    "bill.street": "Billing street",
    "bill.city": "Billing city",
    "bill.note": "Billing note",
}


def customer_form(
    value: Customer | Mapping[str, Sequence[str]] | None = None, errors: FormErrors | None = None
) -> Node:
    return ui.model_form(Customer, endpoint="customer", labels=LABELS, value=value, errors=errors)


def read(values: Mapping[str, Sequence[str]]) -> Customer | FormErrors:
    # {"name": ["Ann"], "address.street": ["Main 1"], "address.city": ["Oslo"]} is a Customer
    # with billing=None; with only "bill.note" sent the errors are "bill.street" and "bill.city"
    return bind_form(Customer, values)
```

- Each level is read by its keys, the alias else the name (`bill.street` above), and the same dotted
    name or key is used by `messages`, `labels`, `autofocus`, `FormErrors.fields` (and so
    `messages`) and `errors`
- A nested field whose default is `None` (`billing: Address | None = None`) is `None` when every
    field of it is blank - an unchecked checkbox counts as blank; filled in part, it fails on the
    required fields of it that are missing
- Below a nested field whose default is an instance (`prefs: Prefs = Prefs()`, or a default
    factory), a field left blank is its value in that instance - a required one too - but a
    checkbox, which is `False` when unchecked as everywhere: unchecking every box makes them all
    `False`. A nested field below it is read by its value there: `None` is `None` when blank
- A nested field without a default is read as it is, so its required fields fail when blank
- `ui.fields_of` returns one control for each field of a nested `State`, by its dotted name, with
    the id `pv-address-street`; the nested field itself has no control and no label. A control is
    `required` where `bind_form` refuses its field blank: never inside a nested field with a
    default. With `value=None` the controls below a default instance show its values, and those
    inside a default of `None` show nothing
- A `FieldError` raised by the `__init__` of a nested `State` belongs to the dotted key of the field
    it names, or to the form when it names none. A failure of a verifier of the nested field itself
    is one of the form - a `ValueError` or `TypeError` worded by `invalid` of `Texts.binding` -, and
    of several failures of the form `FormErrors.form` is the first, in the order of the fields
- The structure is read from the types alone, never from the keys sent. A nested `State` which holds
    itself, is nested more than 8 levels below the form, is in a `Sequence` or a `Set`, in a union
    with anything but `None`, or is marked `Sensitive`, `Length`, `Bounds` or `Control` (mark its
    fields instead), two fields with the same key, and the name of one field which is the key of
    another (`messages` could mean either), are a `TypeError`
- `form_values(state)` writes the dotted keys and reads back, but for a nested field with a default
    of `None` of which nothing is sent (every field blank, `None`, `False` or a secret), which reads
    back as `None`, and a field below a default instance which sends nothing (`None`, a blank text,
    a secret), which reads back as its value there

`filters`:

- A `GET` form with `role="search"` named by `label`. A choice (a select, checkbox, radio button,
    range) sends as soon as it changes; a text or number field sends on `submit`, that is Enter,
    only: Enter in a text field fires `change` and `submit` both, and the second request would abort
    the first. A date, a time, a month, a week and a `datetime_field` send once they were changed
    and left, or on Enter in them, one request each; a `datetime_field` with only its date or only
    its time filled in is sent blank, so the other filters go on working. A text area sends nothing
    by itself, as Enter in it starts a new line: its text goes along with the next request of
    another control of the form. A `trigger` given replaces the default. The answer is placed in
    `target`, and a newer request replaces one still running
- A `filter_button` is a filter of one value, drawn as a button: its `label` and a chevron while
    nothing is chosen, `label: value` and a button which clears it once it is applied. A press opens
    the list of the `options`, whose first one, worded `any_text`, chooses nothing. It is a native
    `select` under the look of a button: the browser opens the list and tells it to assistive
    technology, the form sends the value under `name`, and without the script the select is shown
    beside its label. The server writes what is applied from `value`; in the browser the button
    follows the choice by itself, so the answer need not hold the filters
- Clearing a filter gives the focus to it and sends one request, in which it is blank (`status=`),
    as the empty option of a `select` is sent; `bind_form` reads it as a field left empty, so
    declare the field of a filter optional or with a default. Where `filters` holds a
    `filter_button` it writes a last button, worded `clear_label`, which is shown while one of them
    is applied and clears them all in one request; the other fields keep what they hold. When the
    page is loaded again on the way back to it, the browser does not put back what these filters
    held: they show what the server wrote, as the list does

```python
from paive import Target, ui

RESULTS = Target(id="results")

ui.filters(
    ui.field("Search", name="q", type="search"),
    ui.filter_button("Status", name="status", options=["open", "closed"], value="open"),
    ui.filter_button("Channel", name="channel", options=["web", "store"], any_text="Any channel"),
    endpoint="orders",
    target=RESULTS,
    label="Filter orders",
)
```

`search` and `segmented`:

| Component                                                                         | Purpose                                                  |
| --------------------------------------------------------------------------------- | -------------------------------------------------------- |
| `search(label, *, name, endpoint, target, value="", placeholder=None, delay=0.3)` | A live search: a `GET` form which asks as the user types |
| `segmented(label, *, name, options, value=None, action=None)`                     | A choice of one option, shown as a segmented track       |

```python
from paive import Action, Target, ui
from paive.components import Option

RESULTS = Target(id="results")

ui.search(
    "Search orders",
    name="q",
    endpoint="orders/search",
    target=RESULTS,
    placeholder="Search",
)
ui.segmented(
    "View",
    name="view",
    options=[Option(value="list", label="List"), Option(value="grid", label="Grid")],
    value="list",
    action=Action(endpoint="orders/view", method="get", target=RESULTS),
)
```

- `search` sends `delay` seconds (0 to 5, 0.3 by default) after the last key and at once on Enter,
    which never reloads the page; a newer request replaces a running one. The delayed request still
    waiting when Enter is pressed is not sent again with the same query (the client script drops it)
    The form is a `role="search"` landmark named by `label`, which also names the input, but is
    visible to assistive technology only: a placeholder is no label. The input has the id
    `pv-<name>`, sends `name` and has a decorative search icon at its start. Make the `target` a
    live region (`aria-live="polite"`) so the results are announced; given as a `Target` it is the
    element the input controls (`aria-controls`)
- `segmented` takes `options` as `select` does (strings or `Option`; a text is an option of that
    value) and is a group of radio buttons in a `fieldset` named by `label`, so the arrow keys move
    the choice and it sends `name` with a form. The radios are hidden by style and stay focusable,
    and the focus shows on the segment; the chosen segment is a surface fill in a heavier weight, as
    well as colour. The group has the id `pv-<name>`, its options `pv-<name>-0`, `pv-<name>-1`...
    `value` has to be an enabled option. With an `action` a change sends it with the choice, the
    newest replacing one still running: a `GET` sends the choice alone, any other method also the
    form around it

### Choosing from many

`combobox` and `multi_select` are for a choice which is too long for a `select` or a group of
checkboxes: the user types to narrow the options. They are an enhancement of a native control, which
always owns the value and is what the form sends: a `select`, for a `combobox` an input with a
`datalist` when `custom=True` (any text may be the value), and for a `multi_select` a
`select multiple`, which sends its values as a key which repeats (`read_form_values`, a `Sequence`
field of `bind_form`). Without the script - or where it failed - the native control works as it is.
With it, a text input and a list of the options stand in for it (the WAI-ARIA combobox with a
listbox popup), the chosen values of a `multi_select` are a list of chips with a button each, and
choosing writes into the native control, so a form, a reset and `validate_endpoint` see what they
always saw.

```python
from starlette.requests import Request
from starlette.responses import Response

from paive import Node, fragment_response, ui
from paive.components import QUERY_PARAM, Suggestions

PEOPLE = ("Ada Lovelace", "Grace Hopper", "Linus Torvalds", "Margaret Hamilton")


def assignment_form() -> Node:
    return ui.form(
        ui.combobox(
            "Assignee",
            name="assignee",
            options=PEOPLE[:2],  # offered before anything is typed
            suggestions=Suggestions(endpoint="people"),  # and the rest by the server
            value="Ada Lovelace",
        ),
        ui.multi_select(
            "Labels", name="labels", options=["bug", "docs"], values=["bug"], custom=True
        ),
        ui.form_actions(ui.button("Save", "submit")),
        endpoint="assign",
        label="Assignment",
    )


async def people(request: Request) -> Response:
    text = request.query_params.get(QUERY_PARAM, "").lower()
    return fragment_response(ui.suggested(*[name for name in PEOPLE if text in name.lower()]))
```

- **Options and values.** `options` are texts, `Option` or `OptionGroup`, as for `select`; the
    `value` of a `combobox` and the `values` of a `multi_select` are texts or `Option`; a value
    given twice to `values` is chosen once, the first counting (as in a `checkbox_group`). A value
    which is none of the options is an error unless the user may pick one - `custom=True` (typed) or
    `suggestions` (sent by the server) - and then it is added to the `select` as a selected option,
    with the label of the `Option` which carries it (`Option(value="u-7", label="Ada")`, what the
    server sent earlier). An empty `value` of a `combobox` is no value, so a refused form can echo
    what was sent. A `combobox` has the empty option of a `select` (worded `placeholder`) and the
    text only filters the options: the value is the option chosen, and leaving the input puts the
    chosen one back. With `custom=True` the text is the value.
- **Suggestions.** `Suggestions(endpoint=, delay=0.3)` makes the text input ask the endpoint with
    `GET` once the typing pauses for `delay` seconds (0 to 5; a newer request replaces a running
    one), the text in the query parameter `QUERY_PARAM` (`?query=ada`) and nothing else - the form
    around the input is not sent. The endpoint answers `ui.suggested(*options, empty=None)`, which
    is the content of the list: options with a `value` and a `label`, or the text of no results. The
    `options` of the page are what is offered before anything is typed, and what the text filters
    locally without `suggestions`. The filter input is unnamed and never sent. A `custom` combobox
    takes either `suggestions` or `validate_endpoint`, not both, as each is a request of its one
    input.
- **Label and value.** The input shows the label of the option chosen, its value only when it has
    none. A `custom` combobox sends the value of the option chosen from the list and the text typed
    otherwise: with the script a hidden input holds what is sent (it takes the `name`), the text
    shows the label, and typing replaces the value with the text - except a text which is the label
    of an option (whatever its case) or its value, which is that option, as in a `multi_select`.
    With the script the text input has no `name` (the hidden input has it), so an `hx-include` aimed
    at the id of the text input sends nothing: include the wrapper of the control or the form
    instead. A request of the endpoint of `suggestions` sends the text as `query` only. Without the
    script the input is the one the browser's `datalist` fills, so it shows and sends the value of
    an option, not its label.
- **`required`** writes the mark and `aria-required` only. A native `required` on a control which
    the script hides would stop the form without a word, so the server checks it and answers with an
    `error`, as for a `checkbox_group`.
- **Keys.** `ArrowDown` and `ArrowUp` open the list and move through it (and wrap), `Enter` chooses
    the option reached and never sends the form while a list is open, `Escape` closes the list and,
    once it is closed, clears the text (and the choice of a `combobox`), `Home` and `End` move in
    the text, `Tab` leaves it. In a `multi_select` `Backspace` in the empty input removes the last
    chip; with `custom=True` `Enter` adds the text typed when it is none of the options (the same
    text as an option, in any case, chooses that option). The focus never leaves the input: the
    option reached is named by `aria-activedescendant`.
- **Picking several.** The list of a `multi_select` shows a checkbox before each option, those
    chosen checked, and stays open: a click or `Enter` chooses an option, and again takes the choice
    back. The checkbox is only drawn - `aria-selected` tells the choice. The list does not move
    under the pointer as the chips make the box grow. The text which narrowed it stays, selected, so
    the next one typed replaces it. `Escape`, `Tab` and a click elsewhere close the list.
- **What was typed is bold** in the options which hold it, in any case, also in those a
    `suggestions` endpoint answers. The option keeps its whole text as its name, so a screen reader
    does not read it in pieces.
- **Accessibility.** The input has `role="combobox"`, `aria-expanded`, `aria-controls` and
    `aria-autocomplete="list"`, the list is a `listbox` named by the label; the chips are a list,
    each with a remove button named by `remove_label`; additions, removals and an empty list are
    told in a polite status. The attributes of a combobox are written by the server on the input
    which is hidden until the script is there (and added by the script to the input of a `custom`
    combobox), so none is false without it. The label belongs to the control the user sees - the
    native one without the script, the input with it (the script moves the `id` of the field to the
    input), so the error summary finds it either way. A form reset and a swap which brings a new
    field are followed by the widget.
- **Texts.** `empty` (`combobox_empty`, `multi_select_empty`, `suggested_empty`: "No results"),
    `remove_label` (`multi_select_remove_label`: "Remove {label}"), `added_text` and `removed_text`
    (`multi_select_added_text`, `multi_select_removed_text`: "{label} added", "{label} removed") -
    `None` is the field of `Texts`, a given text wins. `{label}` is the text of the chip; a text
    without it is followed by the label.
- The ids: the control is `pv-<name>` or `id` as for every field, the input of the widget
    `<id>-input` until the script gives it the id of the field, the list `<id>-list` and the
    datalist `<id>-options`. The wrapper has the hook `COMBOBOX` (`data-combobox`).

### A list of values

`value_list` is a list of any number of values the user types, for what a `multi_select` does not
fit as there are no options to choose from: tags, addresses, ports. It is a `fieldset` named by the
`label`, with one input for each of the `values` (texts, in order, a repeated one kept; one empty
row when there are none), all sharing `name`, so a form sends the key once for each row, in order
(`read_form_values`, a `Sequence` field of `bind_form`, which drops a blank). Beside the rows a
hidden input sends `name` under the key `pv-lists`, which neither a removal nor a reset takes, so
`bind_form` reads a list whose every row was removed or left blank as empty, not as the default of
its field.

```python
from paive import ui

ui.form(
    ui.value_list(
        "Tags",
        name="tags",
        values=["design", "release"],
        placeholder="A tag",
        hint="One tag for each row",
    ),
    ui.value_list("Ports", name="ports", type="number", step=1, values=["80", "443"]),
    ui.form_actions(ui.button("Save", "submit")),
    endpoint="settings",
    label="Settings",
)
```

- `type` is that of every input of the list (`InputType`, exported by `paive.components`: the kinds
    of text and `number`, `date`, `time`, `datetime-local`, `month`, `week`), with `step`,
    `placeholder` and `autocomplete` for all of them which take them: a `step` is only for `number`
    and the dates and times, a `placeholder` not for the dates and times. `id` is the id of the
    `fieldset`, `pv-<name>` when not given, which `error_summary` links to; `hint` and `error`
    describe the list, and an `error` marks its inputs invalid
- With the script each row has a button which removes it, and the button after the list adds an
    empty row from a template in the page, with no request: the focus goes to the new input, and
    after a removal to the row which took the place of the one removed, else the one before it, else
    the add button. A reset of the form brings back the rows the page was written with. Without the
    script the buttons are hidden and the form sends the rows shown
- `required` writes the mark only, as for a `checkbox_group`: HTML cannot require at least one
    value, so the server checks it and answers with an `error`; the legend says `required_text`
    (`value_list_required_text` of `Texts`) to assistive technology. A `required_text` given without
    `required` is a `MarkupError`
- **Texts.** `add_label` is the add button (`value_list_add_label`: "Add"). `remove_label`
    (`value_list_remove_label`: "Remove {label} {number}") names the button of a row and `item_text`
    (`value_list_item_text`: "{label} {number}") its input, `{label}` being the label of the list
    and `{number}` the place of the row, counted from 1, which the text has to hold: the script
    writes it again as rows come and go, so every button and input has a name of its own. `None` is
    the field of `Texts`, a given text wins. A blank `add_label`, an `item_text` or a `remove_label`
    which is blank, uses another placeholder or lacks `{number}`, `values` given as one text, and a
    `step` which is neither a number above zero nor `"any"`, a `step` for a `type` which takes none
    and a `placeholder` for a date or time `type` are a `MarkupError`

### Dates and times

`date_field`, `time_field`, `month_field` and `week_field` are the inputs of type `date`, `time`,
`month` and `week`, and `datetime_field` a `date` and a `time` beside each other, with the values
given as Python values and written for you: `value`, `min` and `max` are a `date`, a `time`, a
`datetime`, and a `date` of the month or of the week. Everything else is the one of `field`: `id`,
`required`, `autocomplete`, `autofocus`, `hint`, `error`, `readonly`, `disabled` and
`validate_endpoint`.

```python
from datetime import UTC, date, datetime, time

from paive import ui

ui.date_field("Due date", name="due", value=date(2026, 1, 31), min=date(2026, 1, 1))
ui.time_field("Stand-up", name="standup", value=time(9, 30), min=time(8), max=time(18), step=300)
ui.datetime_field(
    "Release",
    name="release",
    value=datetime(2026, 3, 2, 14, 0, tzinfo=UTC),
    hint="In the time zone of the formats of the application",
)
ui.month_field("Billing month", name="billing", value=date(2026, 3, 1), min=date(2026, 1, 1))
ui.week_field("Sprint", name="sprint", value=date(2026, 3, 9), step=2)
```

- A date is written as `2026-01-31` (a `datetime` is written as its date), a time as `09:05`, a
    moment as one of each, a month as `2026-03` (the day is dropped) and a week as the ISO week
    which holds the date, `2026-W10`: its year is the ISO one, so the 31st of December 2026 and the
    1st of January 2027 are both `2026-W53`. A time and a moment are written with `:SS` when the
    `step` is below a minute or a value has seconds; a time zone and the fractions of a second are
    dropped from a `time`
- `step` is a whole number of days, months and weeks for a `date_field`, a `month_field` and a
    `week_field`, and in seconds for a `time_field` and a `datetime_field`
- The inputs have no time zone, so `datetime_field` writes the wall clock of the `time_zone` of the
    `Formats` of the context: a `datetime` without a time zone is UTC (as in
    [Formatting](frontend.md#formatting)), one with a time zone is converted. `date_field`,
    `month_field` and `week_field` take the date of a `datetime` on that wall clock too. `bind_form`
    reads it back in the same zone, see [Forms and Validation](#forms-and-validation)
- A `min` after the `max` of a `date_field` (as days), a `month_field` (as months), a `week_field`
    (as weeks) or a `datetime_field` (as moments) and a `step` which is not above zero are a
    `MarkupError`. A `time_field` takes a `min` after its `max`, a range over midnight (22:00 to
    06:00, a night shift). A `value` outside `min` and `max` is written as it is, and the browser
    shows it as invalid. As for any limit, the browser checks it: the server checks what it gets

#### A date with a time

`datetime_field` is a group of two inputs, a date and a time, which are one field: one label, one
hint and one error, and one value for `bind_form`.

```python
from collections.abc import Mapping, Sequence
from datetime import datetime

from haiway import State
from starlette.responses import Response

from paive import FormErrors, Node, Submitted, action, ui, update, view


class Release(State):
    at: datetime


@view
def release_form(
    sent: Mapping[str, str | Sequence[str]] | None = None, error: str | None = None
) -> Node:
    return ui.vstack(
        ui.form(
            ui.datetime_field("Release", name="at", required=True, value=sent, error=error),
            ui.form_actions(ui.button("Plan", "submit")),
            endpoint=plan_release,
            label="Release",
        )
    )


@action("/release", limit=4096)
async def plan_release(submitted: Submitted[Release]) -> Response:
    match submitted.result:
        case FormErrors() as refused:
            form = release_form(submitted.values, refused.fields.get("at"))
            return update(form, status_code=422)

        case release:
            return update(ui.toast(f"Planned for {release.at:%Y-%m-%d %H:%M}"))
```

- With the `name` `at` it sends `at-date` (`2026-01-31`) and `at-time` (`08:05`), which `bind_form`
    reads as the `datetime` `at`. Code which reads the form without `bind_form` reads the two keys
- Its `id`, `pv-<name>` when not given, is the one of the group, which `error_summary` links to: the
    focus goes to the input which is wrong. The inputs are `<id>-date` and `<id>-time`. The label
    focuses the date, and each input has a name of its own for assistive technology,
    `Texts.datetime_field_date_label` (`{label}: date`) and `datetime_field_time_label`
    (`{label}: time`)
- With only one of the two filled in `bind_form` refuses the field and says which is missing, and
    the error marks that input alone. To show what was typed, one of the two alone as well, `value`
    takes what was submitted as it is, the mapping `bind_form` was given: the field finds its own
    texts in it
- `min` and `max` limit the date. They limit the time only when both are on one day: on any other
    the limit of the time depends on the date chosen, and the server checks it (`Bounds`)
- A `step` of whole days steps the date; the steps of any other are counted from `min`, or from
    midnight without one, not from the `value`
- `picker="calendar"` gives the date the calendar below
- `validate_endpoint` is asked once the reader changed the moment and left both inputs, not on the
    way from the date to the time. `unsaved_status` counts the two as one change

#### The calendar of a date field

The picker of a date input is the browser's own and looks different in each. `picker="calendar"`
puts a calendar drawn by paive in its place, with the look and in the language of the application,
also for the date of a `datetime_field`:

```python
from datetime import date

from paive import ui

ui.date_field(
    "Due date",
    name="due",
    min=date(2026, 1, 1),
    max=date(2026, 12, 31),
    picker="calendar",
)
```

- The input stays a date input: what is typed, sent, limited by `min`, `max` and `step` and read by
    `bind_form` is the same as without it. The button at its end opens the calendar, as do Space, F4
    and Alt with the down arrow in the field, and a day chosen in it, other than the one the field
    holds, fires `input` and `change`
- The calendar needs the client script and a main pointer which is a mouse or a trackpad. On a touch
    device, in a browser which cannot hide its own picker (Firefox) and without the script the
    browser's picker stays, and there is only ever one of the two. Nor does a `readonly` or
    `disabled` field open it: its button is written `disabled`. A script of the application which
    enables the field enables the button too, `<id>-calendar-button`
- Keys: the arrows move by day and week, Home and End to the ends of the week, Page Up and Page Down
    by month (with Shift by year), Enter or Space chooses, Escape closes the calendar and leaves a
    dialog around it open. Days outside `min` and `max`, or between the steps of `step`, can be
    reached and not chosen
- It opens on the date of the field, or on today, brought into `min` and `max`. Today is the day of
    the server in the `time_zone` of the `Formats`, not the one of the browser, and the first day of
    the week is their `week_start`
- Its words, with the names of the months and the weekdays, are the `calendar` field of `Texts`:

```python
from paive import Formats, Texts
from paive.components import CalendarText

GERMAN = Texts(
    lang="de",
    calendar=CalendarText(
        open_label="{label} wählen",
        previous_year_label="Voriges Jahr",
        previous_month_label="Voriger Monat",
        next_month_label="Nächster Monat",
        next_year_label="Nächstes Jahr",
        month_heading="{month} {year}",
        months=(
            "Januar",
            "Februar",
            "März",
            "April",
            "Mai",
            "Juni",
            "Juli",
            "August",
            "September",
            "Oktober",
            "November",
            "Dezember",
        ),
        weekdays=(
            "Montag",
            "Dienstag",
            "Mittwoch",
            "Donnerstag",
            "Freitag",
            "Samstag",
            "Sonntag",
        ),
        weekdays_short=("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"),
    ),
)
SUNDAY_FIRST = Formats(week_start="sunday")
```

`months` start with January, `weekdays` and `weekdays_short` with Monday, whatever the `week_start`.

### Files

`file_field` is the plain file input. `drop_zone` is the same input, a real `<input type="file">`,
in a box to which files are dragged, with the files chosen listed below it with their size and a
button which removes each. The files go with the form as they do for a `file_field`
(`form(..., multipart=True)`, read with `read_multipart`), and without the script the zone shows
that input as the browser draws it.

```python
from paive import ui

ui.form(
    ui.drop_zone(
        "Attachments",
        name="attachments",
        accept=[".pdf", "image/*"],
        max_size=2_000_000,
        max_files=5,
        hint="PDF or images, up to 2 MB each",
    ),
    ui.form_actions(ui.button("Upload", "submit")),
    endpoint="uploads",
    multipart=True,
)
```

- `accept` is as for a `file_field`. `max_size` is the size of one file in bytes, above zero.
    `max_files` is the number of files: `1`, the default, is a single-file input, where choosing
    again replaces the file chosen (unless what is chosen is refused, which keeps it), `n > 1` an
    input which takes several, up to `n`, where choosing again adds to the files chosen, and `None`
    several without a limit; `0`, a negative number and a `bool` are refused
- The script checks the files dropped and chosen against `accept`, `max_size` and `max_files`: those
    which pass are taken, and for those which do not the error of the field says why, until the next
    choice which is all valid or the removal of a file taken, which also clear the list of the
    refused files. Each refused file is also listed below the files taken, with its reason and a
    button which dismisses it (the error stays). That is a help for the user and never a check - the
    server checks what it gets
- While a request of the form which sends the files is in flight (not one without them, as a check
    on change), each file listed says `Uploading` with a bar filled up to the part of the request
    which was sent - of the whole request, so the same for each file - and has a button which
    cancels the request in place of its remove button. Once all of it was sent it says `Processing`
    until the server answers, and a stripe runs across the bar (at half speed for
    `prefers-reduced-motion`), as it does while nothing is known of the length. The bar is a
    `progressbar`, whose value moves in steps of ten percent and is not read out by itself. When the
    request ends with the form in place - cancelled, or answered without replacing it - the files
    are listed as before, still held
- Meanwhile the zone takes no other file, by the dialog or by a drop, and removes none: it has the
    look of a disabled zone, and an attempt is told in the error
    (`Files can be added once the upload has ended.`) until the upload ends. The input is
    `aria-disabled`, not `disabled`: it keeps the focus and its files, which another request of the
    form still carries
- A request with the files which ends without an answer - the connection failed, its time ran out,
    the browser stopped it - is told in the error (`The files were not sent. Try again.`) until the
    files are sent again or changed. One whose answer began and broke off may have been taken, so it
    is told as `The answer was not received. Check whether the files were saved.`, as long; of an
    event stream, which ends the upload as it opens, nothing is told. One which was cancelled,
    replaced by a newer one (`hx-sync`) or answered with any status is not
- The limit of time of htmx (`timeout` of `hx_config`, else `defaultTimeout`, 60 seconds) starts
    again whenever more of such a request was sent, and a last time once all of it was: a large file
    gets through however long it takes, while a connection which stands still and a server which
    does not answer end it. `0` is no limit. Files sent again after a redirect (`307`, `308`) may
    have only the limit which began once they were all sent the first time: a browser may not tell
    of the second. A request which stays with `fetch` (below) has the one limit, from its start to
    its answer: raise `timeout` where it carries large files
- Such a request is sent by an `XMLHttpRequest`, as `fetch` does not tell how much was sent: a
    `window.fetch` which the application replaced does not see it. A request to which a listener
    gave a `fetch` of its own (`ctx.fetch`), or with an option in `hx_config` which only `fetch` has
    (`cache`, `keepalive`, `priority`, `redirect`, `referrerPolicy`, or `credentials` other than
    `same-origin`), or to another origin, is sent by `fetch`, with the stripe. A proxy which holds
    the body of a request back until it is whole makes the measure run ahead of the server, which
    then has it later than the bar says
- `id`, `required`, `disabled`, `hint` and `error` are as for a `file_field`; the element of the
    error is always there, `<id>-error`. The input covers the zone, so a click anywhere in it opens
    the dialog of the files; it has the focus ring of the zone and the invitation describes it
    (`aria-describedby`), and the remove buttons are named by `remove_label`, the cancel buttons by
    `cancel_label`
- Texts: `prompt` (`drop_zone_prompt` of `Texts`) is the invitation in the zone. `{browse}` in it is
    `drop_zone_browse_text`, drawn as a link, though the whole zone opens the dialog of the files; a
    text without it is written as it is. While files are held over the zone `drop_text`
    (`drop_zone_drop_text`, "Drop to upload") takes the place of the invitation. A zone with an
    invitation of your own keeps it until that text is worded too, so that no zone is in two
    languages. `remove_label` (`drop_zone_remove_label`) names the button which removes a file -
    `{name}` is the name of the file, and a text without it is followed by the name; `cancel_label`
    (`drop_zone_cancel_label`, `Cancel upload {name}`) names the button which cancels the upload,
    likewise. The word of a file being sent is `drop_zone_uploading`, once all was sent
    `drop_zone_processing`, and its bar is named by `drop_zone_progress_label` (`Upload of {name}`),
    likewise. The messages of a refused file are `drop_zone_wrong_type` (`{name}`),
    `drop_zone_too_large` (`{name}`, `{limit}`) and `drop_zone_too_many` (`{limit}`); `{limit}` is
    the size, or the number of files. A file added during an upload is told by `drop_zone_busy`, an
    upload without an answer by `drop_zone_not_sent`, one whose answer broke off by
    `drop_zone_not_received`. `None` is the field of `Texts`, a given text wins. The wrapper has the
    hook `DROP_ZONE` (`data-drop-zone`)
- The size of a file listed, and the `{limit}` of a file too large, are written as the size of a
    `ChatAttachment`: bytes, else kilobytes or megabytes of 1000 with one decimal at most, rounded
    half up, in the words of `file_size_bytes_text`, `file_size_kilobytes_text` and
    `file_size_megabytes_text` of `Texts` and the marks of the `Formats` of the context (`7 byte`,
    `1.2 kB`, `1 MB`), which the server puts on the wrapper for the script
- A long file name is cut short in the list; the script gives each name a `title` with the whole
    name

## Data and Content

| Component                                                                                                                     | Purpose                                         |
| ----------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------- |
| `table(head, rows, *, label, empty=None, row_headers=False, selection=None, ...)`                                             | A table, scrolling sideways when too wide       |
| `table_rows(head, rows, *, row_headers=False, selection=None, select_label=None)`                                             | The rows of a table alone, to add to it         |
| `bulk_actions(*actions, selection, label=None, status=None, clear_label=None)`                                                | The bar of actions on the rows selected         |
| `key_values(*terms, layout="rows")`                                                                                           | Names and their values as a description list    |
| `code_block(text, *, label=None, language=None, copy=False, copy_label=None, copied_label=None)`                              | Preformatted text, with an optional copy button |
| `json_view(value, *, label=None, expanded=1, max_items=200, max_depth=32, ...)`                                               | A read-only tree of a JSON value                |
| `json_block(value, *, label=None)`                                                                                            | A JSON value, indented, in a `code_block`       |
| `markdown(text, *, heading_offset=1, images=False, breaks=False, max_length=200000, table_label=None, copy=False)`            | Safe rendering of Markdown from users           |
| `text_diff(old, new, *, label=None, old_label=None, new_label=None, context=3, ...)`                                          | Two texts side by side, with the changes marked |
| `editable(display, *, id, endpoint, edit_label=None)`, `edit_form(*fields, id, endpoint, cancel_endpoint, method="put", ...)` | A value which turns into a form in place        |

```python
from paive import Action, ui
from paive.components import Column, ColumnSort, Row, Term

ui.table(
    [
        Column(
            name="Order",
            sort=ColumnSort(
                action=Action(endpoint="orders?sort=order", method="get", target="#orders"),
                order="ascending",
            ),
        ),
        Column(name="Total", numeric=True),
    ],
    [Row(cells=["#7", "12.50"], current=True), ["#8", "8.00"]],
    label="Orders",
    row_headers=True,
)
ui.key_values(Term(name="Status", value="open"), Term(name="Owner", value="Ada"), layout="columns")
ui.json_block({"id": 7, "tags": ["a", "b"]}, label="Order as JSON")
ui.code_block('{"id": 7}', label="Payload", language="json", copy=True)
ui.json_view({"id": 7, "tags": ["a", "b"]}, label="Response")
ui.text_diff("a\nthe quick fox\nc", "a\nthe slow fox\nc", label="Changes")
```

- `table`: a `Column(name=, numeric=True)` aligns numbers to the right;
    `Row(cells=, current=, data=, key=, id=)` marks the current row with `aria-current` and a bar
    besides colour; its `id` (a `str` or a `Target`, unique in the page) is the id of the row
    element, so an answer can take the row out with `update(Remove(target=...))`. Every row has a
    cell for every column. Every table sits in a region which scrolls sideways when it is too wide
    (fading at an edge with more columns beyond it, in browsers with scroll-driven animations) and
    takes the focus, so the keyboard can scroll it; the required `label` names that region (and the
    table is not named a second time). With `row_headers=True` the first cell of every row is a
    `th scope="row"`, which names the row for a screen reader reading the others. A table renders
    every row it is given, on the event loop: page a long one with `pagination` or `load_more`, see
    [Serving](frontend.md#serving)
- With a `Selection` the table has a first column of checkboxes and `table_rows` and `bulk_actions`
    complete it, see [Bulk actions on a table](#bulk-actions-on-a-table)
- A `Column(sort=ColumnSort(action=, order=))` is sortable: its head is a button which sends the
    `action`, and the server answers with the table sorted the other way (usually into an element
    around it). `order` is how the rows are sorted by that column now: `ascending` or `descending`
    put `aria-sort` on the head and a chevron beside it, `none` (the default) writes neither.
    `SortOrder` is the type of `order`
- `key_values`: the `Term(name=, value=)` items, separate arguments (a name may repeat); a list in
    hand is passed with `*`
- `code_block`: a long block scrolls; a `label` makes it a keyboard-reachable region. `language` is
    the `data-language` of the code, nothing is highlighted. With `copy=True`, a button
    (`copy_label`, `Texts.code_block_copy_label`) is added, and the client script copies the text on
    click and announces `copied_label` (`Texts.code_block_copied_label`) politely; where the
    clipboard is not available, the text is selected for the user to copy. `json_block`, `json_view`
    and `json_editor` refuse `NaN` and the infinities, which JSON has no form for (`MarkupError`)
- `markdown(copy=True)` gives each fenced code block the copy row of `code_block(copy=True)`, with
    the same words (`Texts.code_block_copy_label`, `Texts.code_block_copied_label`); code spans have
    none
- `json_view`: objects and arrays open and close with their size written in words (`{ 4 keys }`,
    `[ 3 items ]`: `Texts.json_view_keys`, `json_view_one_key`, `json_view_items`,
    `json_view_one_item`), `expanded` levels open at first. Every type has its form besides its
    colour (strings quoted, `null`, `true` and `false` as words). A key shows no quotes, but they
    are in the text, so what a reader selects and copies is still JSON. `max_items` is how many
    members are listed before the fold: the others are behind a link (the `more` text, `{count}` its
    only placeholder, `Texts.json_view_more`, with a chevron which turns when they are open) which
    opens them in place with no script. The folds of the whole value hold a thousand rows together,
    at every depth, the first in the order of the value; the members beyond them are only counted.
    `max_depth` how deep it reaches (at most 40, the rest is the `truncated` text). A value which is
    not JSON is a `MarkupError`. `label` makes it a keyboard-reachable region
- `markdown` is for text which comes from users. Raw HTML is never read: it is shown as text. Links
    are checked as any address and open nothing of their own (`rel="nofollow noopener noreferrer"`).
    Images are shown only with `images=True` and only from `https` or the site's own addresses: it
    is an opt-in with consequences (a request from the reader's browser, tracking), for text whose
    authors you trust. `heading_offset=1` makes a `#` an `h2`, so the page's own `h1` stays the only
    one; `breaks=True` writes a soft line break as `br`, as chat messages are. Control characters
    are replaced; a longer text than `max_length` is a `MarkupError`. The result is a container
    styled by `PROSE`; a table in it scrolls sideways with the same edge fade as `table`
- `markdown` supports: ATX headings, paragraphs with soft and hard line breaks, emphasis, strong
    emphasis, `~~strikethrough~~`, code spans, fenced code (the first word of the info string is the
    `data-language`), block quotes, bullet and ordered lists (nested by indentation, task list items
    `[ ]` and `[x]` as disabled checkboxes), thematic breaks, tables with alignment, backslash
    escapes, `<https://...>` and `<mail@...>` autolinks and inline links with a title
- A table of `markdown` is a focusable region named by `table_label` (`Texts.markdown_table_label`,
    `Table`), as a table which may be wider than the screen has to take the focus to scroll by
    keyboard; the tables after the first are numbered (`Table 2`, `Table 3`), so each region has a
    name of its own
- `markdown` does not support, and shows as the text they are: indented code blocks, setext
    headings, reference-style links, raw HTML, footnotes, bare addresses without `<>`, lazy
    continuation of quotes and list items, and HTML entities
- `text_diff`: a table of the lines of `old` and `new` side by side, each side with its numbers and
    a marker (`−`, `+`, `~`; a changed line has it on both) at its left, besides colour; in a
    changed line the changed words are `del` and `ins`, but a pair of lines which is mostly
    different, or longer than 500 tokens, is marked whole. Unchanged runs fold, keeping `context`
    lines around each change (`None` shows all); a fold opens without JavaScript. Equal texts show
    the `same` message, and texts which differ only in line endings or a final newline are equal. A
    `label` makes it a keyboard-reachable region. `old_label`, `new_label`, `same`, `folded`
    (`{count}` its only placeholder, any other is a `MarkupError`), `added_text`, `removed_text`,
    `changed_text` and `gutter` are the texts, for translation; `gutter` is a
    `DiffGutter(old=, change=, new=)`, the visually hidden headings of the old-number and new-number
    columns and of the markers of both sides (default `Line before`, `Line after`, `Change`). A
    negative `context` is a `MarkupError`. It scrolls sideways with the same edge fade as `table`
- `editable` and `edit_form`: a value with an Edit button, and the form which replaces it, both with
    the same `id`, which is the whole element. Endpoint contract: Edit sends a `GET` of the
    `endpoint` of `editable`, answered with `edit_form`; Save sends a `PUT` (or `method=`: `put`,
    `patch` or `post`) to the `endpoint` of `edit_form` and Cancel a `GET` of its `cancel_endpoint`.
    Answer Save with `editable` again, or with the form showing its errors, and Cancel with
    `editable`

```python
from paive import Target, ui

NAME = Target(id="name")

ui.editable("Ada", id=NAME, endpoint="profile/name/edit")
ui.edit_form(
    ui.field("Name", name="name", value="Ada"),
    id=NAME,
    endpoint="profile/name",
    cancel_endpoint="profile/name",
    save_label="Save",
)
```

### Bulk actions on a table

```python
from paive import Action, ui
from paive.components import BulkAction, Row, Selection, Target

ORDERS = Target(id="orders")  # the list: what sorting, paging and the actions replace
BAR = Target(id="orders-bar")  # the form of the bulk actions, which the checkboxes join
selection = Selection(form=BAR, name="order", selected={"7"}, scope="all")

ui.bulk_actions(
    BulkAction(
        label="Archive",
        action=Action(endpoint="orders/archive", method="post", target=ORDERS),
    ),
    BulkAction(
        label="Delete",
        action=Action(
            endpoint="orders",
            method="delete",
            target=ORDERS,
            confirm="Delete the selected orders?",
        ),
        variant="danger",
    ),
    selection=selection,
)
ui.table(
    ["Order", "Total"],
    [Row(key="7", cells=["#7", "12.50"]), Row(key="8", cells=["#8", "8.00"])],
    label="Orders",
    row_headers=True,
    selection=selection,
)
# the rows which a request adds to the end of the table
ui.table_rows(["Order", "Total"], [Row(key="9", cells=["#9", "3.20"])], selection=selection)
```

- A table with a `selection` shows the checkboxes: the head has one which selects every row shown,
    each row one named "Select" and the text of its first cell. Every row is a `Row` with a `key`
    (letters, digits, `-` and `_`, unique in the table; a row without one, a bare sequence of cells
    or a repeated key is a `MarkupError`) - the checkbox sends it as `name=<key>` to the form of the
    bar (`Selection.form`, by the `form` attribute, wherever the bar is in the page), and its id is
    `<form id>-row-<key>`. The first cell of the row has the id `<form id>-cell-<key>` (the infixes
    keep the keys `x` and `x-cell` apart). The table stays a table, not a grid: the keyboard is Tab
    and Space, and Shift with Space or a click selects the range since the last row. `select_label`
    and `select_all_label` word the checkboxes
- `Selection.selected` are the keys selected as the page is rendered. A key with no row shown is
    written as a hidden input of the same form, inside the region of the table: a selection which
    reaches beyond the rows shown (another page, a filter) is kept by the server alone, without a
    script, by sending the keys with the request which changes the table and rendering them again
- `bulk_actions` is the form `Selection.form.id`: a count in a polite `role="status"` which is there
    from the start (`status` is formatted with the `count` - word it for one and for many,
    "Selected: 3"), a button for each `BulkAction` (its `icon`, an `IconName`, is drawn before the
    label, decoration), and a button which clears the selection. A `POST`, `PUT` or `PATCH` sends
    the form of the bar, so the keys arrive as a repeated field, which `read_form_values` reads and
    `bind_form` binds to a `Sequence[str]`; a `GET` or `DELETE` sends no form, so `[form="<id>"]` is
    added to the `include` of the action (the keys then arrive in the address or the body, as htmx
    puts them). A form of the server holds at most 1000 fields: `read_form_values` refuses more with
    a 400, so one bulk action takes at most that many rows, or fewer where it has other fields -
    keep a selection under it
- While nothing is selected the buttons are `aria-disabled`, not `disabled`: they keep the focus and
    the bar keeps its size, and the client script drops their requests (and with them a confirmation
    which would ask about nothing)
- The client script keeps the count, the buttons, the box of the head (partly checked while some
    rows are) and the range in step with the checkboxes. When the table is replaced (sorted,
    filtered, paged) it puts the keys selected before back on the rows which are still there; those
    with no row become hidden inputs of the bar when `Selection.scope` is `"all"` and are dropped
    when it is `"shown"`. Rows added by `table_rows` arrive unchecked (unless their key is in the
    `selected` they are given), and the box of the head turns partly checked
- A request of the bar which succeeded is not followed by the selection it had: the answer of the
    server is what stands. Answer a bulk action with the table again, without the keys acted on -
    nothing is selected then. A bar which the answer did not replace (it is outside the swapped
    table) has its kept inputs removed and its rows unchecked by the script, so the keys acted on
    are not sent again. A request which swaps nothing leaves the selection as it is. With the scope
    `"shown"` the script drops only the keys it restored itself: a hidden input the server wrote in
    its answer stays
- `table_rows` is the rows of `table` alone (`tr` elements, the same `head` and options), for the
    answer of a request which places them at the end of the `tbody`

```python
from paive import read_form_values, refusal


async def archive(request):
    values = await read_form_values(request, limit=65_536)
    if values is None:
        return refusal("The form is too large.", status_code=413)

    keys = values.get("order", ())  # every selected key, in the order they were sent
```

## Editors

| Component                                                                                                                                                                                                                     | Purpose                                                               |
| ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------- |
| `json_editor(label, *, name, value=None, id=None, rows=12, required=False, hint=None, error=None, invalid=, format_label=None)`                                                                                               | A monospace text area for JSON which says whether it parses           |
| `parse_json_field(text)`                                                                                                                                                                                                      | The value of the text of a `json_editor`, for the server              |
| `markdown_editor(label, *, name, preview_endpoint, value=None, id=None, rows=10, ..., write_label=None, preview_label=None, loading=, bold_label=None, italic_label=None, link_label=None, list_label=None, code_label=None)` | A text area for Markdown with a toolbar and a server-rendered preview |

```python
from paive import fragment_response, read_form, ui
from paive.components import parse_json_field

ui.json_editor("Payload", name="payload", value={"retries": 3})
ui.markdown_editor("Body", name="body", preview_endpoint="orders/7/preview")


async def save(request):
    form = await read_form(request, limit=65536) or {}
    try:
        payload = parse_json_field(form.get("payload", ""))
    except ValueError as exc:
        return fragment_response(
            ui.json_editor(
                "Payload", name="payload", value=form.get("payload", ""), error=str(exc)
            ),
            status_code=422,
        )
    ...


async def preview(request):
    form = await read_form(request, limit=65536) or {}
    return fragment_response(ui.markdown(form.get("body", "")))
```

- `json_editor`: a `value` which is a `str` is the text as it is (what the user typed, given back
    with an `error`); anything else is written as JSON with an indent of 2. The client script parses
    the text with `JSON.parse` shortly after the typing stops, never per keystroke, marks the area
    `aria-invalid` and writes `invalid` (`{reason}` is the browser's message, in English) into a
    polite message which describes the area. A valid or empty text clears both; a server `error` and
    its mark stay until the first edit of the text, which takes them away. The Format button
    rewrites a valid text with an indent of 2 and keeps the focus in the area; as it goes through
    `JSON.parse`, it may change what the browser reads differently from Python (a number beyond a
    double's precision, a repeated key)
- The browser's check is a help, the server is the authority: `parse_json_field` raises `ValueError`
    for a text which is not JSON (and for an empty one, `NaN` and the infinities), with a message
    which is English and which is the `error` to show
- `markdown_editor`: a Write tab holding the text area (`id`, `hint` and `error` as for a
    `text_area`) and a Preview tab, whose panel posts to `preview_endpoint` every time it is shown,
    always urlencoded, also inside a `form(multipart=True)`. The `label` is the one label of the
    editor, shown above the tabs, which focuses the text area when clicked and names the tab list.
    The text is sent as `name` along with the other fields of the form it is in, and the answer
    replaces the previous one. The endpoint renders the text itself, usually with `ui.markdown`: the
    library does not guess what is Markdown. The tabs are those of `tabs`: arrow keys, `Home` and
    `End`, and a newer request replaces the one still running. A `required` text area cannot be
    reported while its tab is hidden, so a form sent from Preview is refused without the message of
    the field. The tab list is drawn as a segmented control
- Above the text area, in Write, a toolbar (`role="toolbar"`, named by the `label`) edits the
    selection of the text area: Bold wraps it in `**`, Italic in `_`, Code in a pair of backticks
    (in a fenced block when it spans lines), Link makes `[selection](https://)` with the address
    selected for typing over, and List puts a dash and a space (`-`) before each line it touches.
    With nothing selected the marks are written and the caret is put between them. The edit is one
    step of the browser's undo (it goes through `insertText`), the text area gets an `input` event
    and the focus. The toolbar is one stop of the tab order: the arrow keys, `Home` and `End` move
    between its buttons, `Enter` and `Space` press one. Its buttons are named `bold_label`,
    `italic_label`, `link_label`, `list_label` and `code_label` (the `Texts` fields
    `markdown_editor_bold_label` and so on). It needs the client script, and is hidden without it

## Chat

| Component                                                                                                                                                                               | Purpose                                                                     |
| --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------- |
| `chat_log(*messages, label, id, live_endpoint=None, empty=None)`                                                                                                                        | The conversation, in a scrolling, named log                                 |
| `chat_earlier(*, endpoint, loading=None)`                                                                                                                                               | The first item of a log, which loads the earlier messages                   |
| `chat_message(content, *, author, side="incoming", at=None, status=None, id=None, attachments=())`                                                                                      | One message                                                                 |
| `chat_step(title, *details, description=None, status=None, at=None, id=None)`                                                                                                           | One action on the way to a reply, a compact row                             |
| `chat_notice(text, *, tone="info", at=None, id=None)`                                                                                                                                   | One muted line for what is no message                                       |
| `chat_composer(*, endpoint, target, name="message", label=None, placeholder=None, autofocus=False, send_label=None, stop_label=None, hint=None, error=None, id=None, attachments=None)` | The form which sends a message                                              |
| `chat_closed(text, *, id=None)`                                                                                                                                                         | What stands in place of the composer of a closed conversation               |
| `chat_stream(items, /)`                                                                                                                                                                 | The answer of the composer as a stream: the items of a reply as they change |
| `typing(text=None)`                                                                                                                                                                     | A status that the other side is writing                                     |

```python
from datetime import UTC, datetime

from paive import Target, ui

LOG = Target(id="support-log")

ui.chat_log(
    ui.chat_message("Hello", author="Ada", at=datetime(2026, 11, 24, 9, 30, tzinfo=UTC)),
    ui.chat_message(ui.markdown("Hi **there**", breaks=True), author="Me", side="outgoing"),
    label="Conversation",
    id=LOG,
)
ui.chat_composer(
    endpoint="support/send",
    target=LOG,
    hint="Questions about orders and refunds.",
    id="support-message",
)
ui.typing("Ada is writing…")
```

A reply can show the work behind it, and an answer still being written:

```python
from datetime import UTC, datetime

from paive import ui
from paive.components import ChatPending, ChatStatus, Term

ui.chat_step(
    "Looked up the order",
    ui.key_values(Term(name="Order", value="1042"), Term(name="Items", value="3")),
    description="Order 1042",
    status=ChatStatus(text="Found", tone="success"),
    at=datetime(2026, 11, 24, 9, 31, tzinfo=UTC),
)
ui.chat_step("Checked the delivery status", status=ChatPending())
ui.chat_notice("Earlier messages were archived.")
ui.chat_message("Your order is on its way", author="Ada", status=ChatPending(text="Ada is writing…"))
```

A message which failed can be sent again, and a step can wait for the reader to approve what it is
about to do. The handlers answer with `update` of the item by its id:

```python
from datetime import UTC, datetime

from starlette.requests import Request
from starlette.responses import Response

from paive import ui, update
from paive.components import Action, ChatApproval, ChatStatus


async def approve(request: Request) -> Response:
    # the same step, saying who decided and when: the panel goes with the approval
    return update(
        ui.chat_step(
            "Approve the refund",
            description="8.50 to order 1042",
            status=ChatStatus(text="Approved", tone="success"),
            at=datetime.now(UTC),
            id="refund",
        )
    )


ui.chat_message(
    "Is a refund possible?",
    author="Ada",
    side="outgoing",
    status=ChatStatus(text="Failed · not sent", tone="error"),
    id="message-7",
    retry=Action(endpoint="support/messages/7/retry", method="post"),
)
ui.chat_step(
    "Approve the refund",
    description="8.50 to order 1042",
    status=ChatApproval(
        prompt="Support wants to refund 8.50 to order 1042. Approve?",
        approve=Action(endpoint="support/refund/approve", method="post"),
        reject=Action(endpoint="support/refund/reject", method="post"),
    ),
    id="refund",
)
```

A log which the server adds to as it goes connects to a stream of server-sent events:

```python
from paive import Target, ui

LOG = Target(id="support-log")

ui.chat_log(label="Conversation", id=LOG, live_endpoint="support/events")
```

A log can start with what it shows while it is empty, or with the source of the messages before
those shown, and a conversation which takes no more messages shows why in place of its composer:

```python
from paive import Target, ui
from paive.components import ChatEmpty

LOG = Target(id="support-log")

ui.chat_log(
    label="Conversation",
    id=LOG,
    empty=ChatEmpty(title="Ask support", description="Orders, refunds and deliveries."),
)
ui.chat_log(
    ui.chat_earlier(endpoint="support/earlier?before=message-7"),
    ui.chat_message("Hello", author="Support"),
    label="Conversation",
    id=LOG,
)
ui.chat_closed("This conversation is closed. Start a new one to ask support.")
```

- `chat_log` is a focusable `role="log"` region, which assistive technology reads new messages of
    politely. `id` is its id or the `Target` which holds it. The client script shows the end of the
    log when it first appears and keeps it in view as messages arrive, only while the reader is at
    the end: one who scrolled up is left there (no smooth scrolling under `prefers-reduced-motion`),
    and a floating button at the bottom of the log tells how many messages arrived meanwhile
    (`chat_log_new_text` of `Texts`, `New messages: {count}`, the hook `data-chat-new`) - those
    added at its end (`beforeend`), not those which change in place; the log does not read the
    button out as a message (`aria-live="off"` on it). It scrolls to the end and gives the focus to
    the log, and goes as soon as the end is reached. A message the reader sends with a
    `chat_composer` takes the log to its end first, so it and its answer are followed and never
    counted. While a pointer is pressed in the log nothing scrolls it, so a button in it gets its
    click as a reply streams; it catches up at the release
- `empty` of `chat_log` is a `ChatEmpty(title, description=None)`: a spark, the `title` and one
    muted line, centred, shown only while the log holds no item (by style alone: the first message
    to arrive hides it). The spark glints once each time it appears, never under
    `prefers-reduced-motion`. A blank `title` or `description` is refused with a `ValidationError`
- `chat_earlier(endpoint=)` is the first item of a log with more messages before those shown: the
    dots and `loading` (`chat_earlier_loading` of `Texts`, `Loading earlier messages`). It asks
    `endpoint` (`GET`) when it is scrolled into view, and is replaced by the answer (`outerHTML`):
    the earlier messages, oldest first, led by another `chat_earlier` while more remain (or a
    `chat_notice` of the start of the conversation). Meanwhile the log is `aria-busy`, and what the
    reader sees stays in place as the messages go in above it; the log is no live region while they
    go in, so they are not read out. A log which opens at its end asks nothing until the reader
    scrolls up. A load which failed (no answer, or an error which swaps nothing, as `refusal`) is
    said by `chat_earlier_failed` of `Texts` in place of the dots and `loading`, and asked again the
    next time the item is scrolled into view
- `chat_closed(text)` stands in place of the composer of a conversation which takes no more
    messages: a lock icon and the reason, as wide as the composer. A blank `text` is refused with a
    `MarkupError`
- `chat_message`: the `author` is always written, so who spoke is never told by the side or the
    colour alone. `content` is any node, `ui.markdown(..., breaks=True)` for formatting; in the
    bubble code stands on the surface and a block of code wraps, so nothing scrolls sideways.
    `status` is a `ChatStatus(text=, tone="info")` after the message (sent, failed, edited); a
    `tone` other than `info` colours it, makes it heavier and puts the icon of the tone before it,
    but write the outcome in words as well. A `ChatPending(text=None)` instead marks the message as
    still being written: it is `aria-busy` (and has the hook `CHAT_PENDING`, `data-chat-pending`),
    shows the pulsing dots with the text, `typing_text` of `Texts` (`Writing…`) by default, and a
    2px caret ends the text of its bubble (after the last paragraph, list item, heading or block of
    code of markdown); a message with a status and no content has no bubble. Send the message again
    with a `ChatStatus`, or none, when it is done
- The time `at` of a message, a step or a notice is the time of day for an entry of today (`14:01`)
    and the date and the time for any other (`2026-12-12 14:01`), in the time zone and the
    conventions of the `Formats` of the context (see [Formatting](frontend.md#formatting)), without
    the zone; the `datetime` of the `time` element is the whole moment in UTC. Today is the day on
    which the entry is written: one still shown on the next day keeps its text until the page is
    loaded again
- `retry` of `chat_message` is an `Action`: a small Retry button (`chat_message_retry_label` of
    `Texts`) after the status, whose handler answers with `update` of the message by its id. The
    button is named by its text and the start of the message (its first words, about 40 characters,
    cut with an ellipsis; the names of the files of a message of files alone), so two of them are
    told apart; the message then needs an `id` (a `MarkupError` otherwise, unless it is the root of
    a view), and a pending message (`ChatPending`) takes no `retry` (a `MarkupError`)
- `chat_step` is a row of the log for an action taken on the way to a reply - a lookup, a search, a
    computation, a piece of reasoning - never a bubble: compact and muted, with a 2px rail at its
    start. It shows the `title`, the `description` (muted, a summary of what the step was given,
    wrapped where it does not fit), the `status` and the time `at`. `status` is a `ChatStatus`, a
    `ChatPending` or a `ChatApproval`; a pending step is `aria-busy` and says
    `chat_step_pending_text` of `Texts` (`Working…`) by default. With `details` (any nodes: what it
    was given or returned) the row is a native `details` with a chevron, shut until opened, which
    needs no script; without them it cannot be opened. A blank `title` or `description` is refused
    with a `MarkupError`
- A step whose `status` is a `ChatApproval` (`prompt`, `approve`, `reject`, and `approve_label`,
    `reject_label` and `text`, `None` by default) waits for the reader: its rail and status are in
    the accent colour (the status `chat_step_waiting_text` of `Texts`, `Waiting for you`, after a
    clock icon) and it is written open, with a panel of the `prompt` and two small buttons, Reject
    (secondary) then Approve (primary), worded by `chat_step_reject_label` and
    `chat_step_approve_label` unless given. It needs an `id`. Each button sends its `Action`; the
    handler answers with `update` of the step by its id, with the same `description` and a
    `ChatStatus` saying who decided (`ChatStatus(text="Approved", tone="success")`) and the time
    `at`: the panel goes with it. While the request of one button runs the other sends nothing; the
    handlers still refuse a decision on a step which was decided already. The client script gives
    the focus to the summary of the step which took its place, so it is not lost with the button. A
    step which a stream morphs keeps the open state the reader left it in, except one waiting for
    approval, which is always open (the hook `data-chat-approval`)
- `chat_notice` is one muted line across the log for what is no message (earlier messages were
    archived, someone joined). A `tone` other than `info` colours it, makes it heavier and puts the
    icon of the tone before it; the time `at` follows the text after a dot, in the muted plain look.
    The `text` is not blank (a `MarkupError`), and so is an unknown `tone`
- `live_endpoint` of `chat_log` is the address of a stream of server-sent events (see
    [Server-Sent Events](frontend.md#server-sent-events)): once the page is ready the log connects
    to it and puts each message of the stream - a `chat_message`, a `chat_step` or a `chat_notice`,
    or several - at its end (`beforeend`). The log is the live region which reads them. A finite
    stream ends with `STREAM_END`, which closes the connection
- Endpoint contract of `chat_composer`: it posts the message to `endpoint` as `name`, and the
    answer, which is the new `chat_message`s, is placed at the end of `target` (a CSS selector such
    as `"#chat"`, or the `Target` of the `chat_log`; `beforeend`). The same holds for any request or
    poll which answers with `chat_message`s. The text is cleared as soon as it is sent, so the next
    message can be typed meanwhile. When the request fails (a `4xx`, a `5xx`, no answer or one which
    broke off) the message is given back whole, its text with the caret at its end and its files,
    only into a composer which is still empty: once anything was typed or attached meanwhile, that
    is kept and neither the old text nor the old files come back. The focus stays in the area. The
    client script sends on Enter and writes a new line on Shift+Enter, except while an input method
    is composing a character; a composer which holds no message (a blank text and no file) sends
    nothing, by Enter or by Send. The Send button is never disabled: it is secondary while the
    composer holds no message and primary as soon as it does. While the area holds a text, the keys
    are told under it in place of the `hint` (`chat_composer_keys_text` of `Texts`,
    `Enter sends, Shift+Enter adds a line`): the `hint` is for what the composer takes, not for the
    keys
- The composer is one row, at most 720px wide: the field (the attach button and the chips of the
    files inside it) and Send beside it, at the bottom of the row. `label` names the area for
    assistive technology only (`chat_composer_label` of `Texts` when `None`); `autofocus=True` gives
    the text area the focus when the page opens or the composer is swapped in (off by default, as
    for a `field`: it moves a screen reader away from the top of the page); `placeholder` is the
    text shown in the empty area
- A request which gets no answer at all (the connection failed, not a stop) shows
    `chat_composer_not_sent_text` of `Texts` (`Not sent. Check the connection and try again.`, the
    hook `data-chat-not-sent`) in the error element of the area and marks it `aria-invalid`; the
    text and the files are put back as after a refusal. One whose answer began and broke off, or
    whose time ran out while it was read, may have been taken, so it shows
    `chat_composer_not_received_text`
    (`The answer was not received. Check whether the message was sent.`, the hook
    `data-chat-not-received`), with the text and the files put back too. An answer which is an event
    stream says the same when it broke off before any message arrived, and when it broke off after
    only the reader's own message (an `outgoing` one): the composer then stays empty, as the message
    is in the log. Nothing is said of a stream which had begun a reply, which was stopped, cancelled
    or replaced, or which the server ended: `event_stream_response` ends one with `STREAM_END`, and
    a stream which ends without that event is taken for a broken one
- A refusal is answered with a `4xx` status and the text of the error as the body. The body of any
    answer of a `4xx` or `5xx` status is put into the error element of the text area
    (`<area id>-error`, `hx-status:4xx` and `hx-status:5xx`, `innerHTML`), never into `target` -
    nothing is added to the log - and never over the text area, so the text typed stays. The
    composer always writes that element, empty and a `role="alert"`, and the area is described by
    it; the script marks the area `aria-invalid` after such an answer which leaves a message in the
    element, and after a `2xx` empties the element and removes the mark. `error` writes the element
    filled from the start. An out-of-band element of the answer (a `toast`) is taken out of the body
    first, so it can come with the error. The answer of `server_error` to a failure of the server is
    a toast alone (`HX-Reswap: none`): the toast is shown, the error element stays empty and the
    area is not marked `aria-invalid`
- `chat_stream(items)` is the answer of a composer which grows a reply, described below
- Files: [A message with files](#a-message-with-files), below

```python
from starlette.requests import Request
from starlette.responses import Response

from paive import fragment_response, read_form, ui
from paive.markup import htmx


async def send(request: Request) -> Response:
    form = await read_form(request, limit=8192) or {}
    text = form.get("message", "")
    if not text.strip():
        return fragment_response(htmx.fragment("Write a message first."), status_code=422)

    return fragment_response(ui.chat_message(text, author="You"))
```

- Two composers in one page need an `id` each, or their labels and hints point at the same control
- `typing` has no id of its own: wrap it in an element of yours to take it out of the log when the
    message arrives. Its dots keep pulsing under `prefers-reduced-motion`

### A message with files

`chat_composer(attachments=ChatAttachments(...))` lets the message carry files, and
`chat_message(attachments=[ChatAttachment(...)])` shows the files of a message as chips under its
bubble.

```python
from paive import Target, ui
from paive.components import ChatAttachment, ChatAttachments

LOG = Target(id="support-log")

ui.chat_log(
    ui.chat_message(
        "The export I mentioned",
        author="Ada",
        attachments=[ChatAttachment(name="activity.csv", size=2_048, endpoint="support/files/1")],
    ),
    ui.chat_message(
        None,
        author="Me",
        side="outgoing",
        attachments=[ChatAttachment(name="screenshot.png", size=48_213)],
    ),
    label="Conversation",
    id=LOG,
)
ui.chat_composer(
    endpoint="support/send",
    target=LOG,
    id="support-message",
    attachments=ChatAttachments(accept=[".csv", "image/*"], max_size=100_000, max_files=3),
)
```

The server reads the body with `read_multipart` and checks the files itself:

```python
from haiway import ValidationError
from starlette.requests import Request
from starlette.responses import Response

from paive import fragment_response, read_multipart, ui
from paive.components import ChatAttachment, ChatAttachments
from paive.markup import htmx

FILES = ChatAttachments(accept=[".csv", "image/*"], max_size=100_000, max_files=3)


async def send(request: Request) -> Response:
    # the limit is what the files need, no more: the body is held three to four times over
    form = await read_multipart(request, limit=8_192 + 3 * 100_000 + 16_384)
    if form is None:
        return fragment_response(htmx.fragment("The message is too large."), status_code=413)

    text = (form.fields.get("message") or [""])[0].strip()
    files = form.files.get(FILES.name, ())
    if len(files) > 3 or any(len(file.data) > 100_000 for file in files):
        return fragment_response(htmx.fragment("Too many files, or too large."), status_code=422)

    if not text and not files:
        return fragment_response(htmx.fragment("Write a message first."), status_code=422)

    # the names are what the browser sent: shown as text, never trusted
    try:
        chips = [ChatAttachment(name=file.filename, size=len(file.data)) for file in files]

    except ValidationError:
        # a chip needs a name, which the browser may have sent blank
        return fragment_response(htmx.fragment("A file has no name."), status_code=422)

    return fragment_response(
        ui.chat_message(text or None, author="You", side="outgoing", attachments=chips)
    )
```

- `ChatAttachments(name="attachments", accept=None, max_size=None, max_files=None,   attach_label=None)`:
    `name` is the form field of the files, a name of a control (not empty, no whitespace or markup
    characters, else a `ValidationError`), `accept`, `max_size` and `max_files` are those of
    `drop_zone` and checked the same way (`max_files=None`, the default here, is no limit; `1` is a
    single file which a new choice replaces). `attach_label` names the attach button
    (`chat_composer_attach_label` of `Texts`, `Attach files`, when `None`). A limit is a help for
    the user and never a check
- With `attachments` the form is `multipart/form-data`. Its file input is `<area id>-attachments`,
    and the error of a file the script refused is `<area id>-attachments-error`. Without the script
    the composer is that input beside the text area
- A file dropped on a `chat_log`, beside the composer, is refused: the browser would open it in
    place of the page
- The script adds the files dropped anywhere on the composer and those pasted into the text area to
    the ones the attach button chose; they are listed in the field, above the text, each with a
    button which removes it. A paste which holds a text of its own is the text's, though it holds
    files too (cells copied from a spreadsheet come with a picture of them): files are taken only
    from a paste whose text is empty or only the names of its files, one a line, as a file manager
    writes it. Enter sends files with a blank text
- The files a drop or a paste adds, and those put back after a failed send, are told in a polite
    status by their names, joined in the language of the page: `chat_composer_attached_text` of
    `Texts` (`{names} attached`)
- The files of a message on their way stay in the composer as chips marked `drop_zone_uploading` of
    `Texts` (`Uploading`) with a bar which shows how much of the message was sent, then
    `drop_zone_processing` (`Processing`) until the answer comes, as the files of a
    [`drop_zone`](#forms-and-validation), and the composer takes no other file meanwhile. The button
    of such a chip (`drop_zone_cancel_label`, `Cancel upload {name}`) cancels the whole message: the
    request is aborted and its text and files are back in the composer. The limit of time of such a
    message starts again as it is sent, as that of a `drop_zone`. The chips go when the answer comes
    (`2xx`, or the stream opens) and are files held again when the send fails (an answer which is
    not `2xx`, no answer, or a stream which placed no item), with the text put back. When anything
    was typed or attached meanwhile the message is not given back, and its files go
- A file the script refuses is a chip with a red edge, its name and one word of its cause
    (`chat_composer_wrong_type`, `chat_composer_too_large`, `chat_composer_too_many` of `Texts`:
    `Not supported`, `Too large`, `Too many`) and a button which dismisses it; the reason in full is
    the error under the field
- Read the body with `read_multipart(request, limit=...)` and keep the `limit` low: all of the body
    is held, and the memory is three to four times its size. The names and types of the files are
    those the browser sent, never to be trusted; the count, size and type are checked on the server
- `ChatAttachment(name, size=None, endpoint=None)`: `name` is not blank, `size` is in bytes (`0` or
    more; `None` shows none), `endpoint` is where the file is saved from, by the one rule of a
    download (see `download_button`): a path, a handler or an `Endpoint`, of this site or of an
    origin of `DownloadSources`, else a `MarkupError`. The chip then has a button which saves the
    file without leaving the page - never a plain link, which stops the event streams of the page in
    WebKit. Without an `endpoint` the chip has no button
- A chip shows the name (cut short when long, the whole name is its `title`), the size and the
    button, named by `chat_attachment_download_label` of `Texts` (`Download {name}`). The size is
    written as `file_size_bytes_text`, `file_size_kilobytes_text` or `file_size_megabytes_text`
    (`{size}` is the number, written by the `Formats`, kilobytes and megabytes of 1000 with one
    decimal at most, rounded half up). It is the one rule of a size: the server puts the steps, the
    words and the marks on the composer, and the script writes the chips of the files it holds by
    them, so a file shows the same size held and sent (`1.2 kB`, `1 MB`). A chip starts with a file
    icon. A message with attachments and no content has no bubble. There are no thumbnails

### A reply which grows

`chat_stream(items)` makes the answer of the composer an event stream: the one request of the form
stays open while the reply is written. `items` is an async iterable which yields a `chat_message`, a
`chat_step` or a `chat_notice` with an `id` each time one changes, whole as it is now. The first
time an id is seen the item is added at the end of the `target` of the composer; every later one
morphs the item in the page (`outerMorph`), so it changes in place and what the reader holds in it

- the focus, a selection, an opened step - stays. A chat step the reader opened or shut keeps that
    state across the changes. The ids are those of one call: give the items of each reply ids of
    their own.

```python
import asyncio
from collections.abc import AsyncIterator
from uuid import uuid4

from starlette.requests import Request
from starlette.responses import Response

from paive import Node, event_stream_response, read_form, ui
from paive.components import ChatPending, ChatStatus


async def reply(text: str) -> AsyncIterator[Node]:
    key = uuid4().hex
    step, answer = f"step-{key}", f"answer-{key}"
    yield ui.chat_message(text, author="You", side="outgoing", id=f"sent-{key}")  # the message sent
    yield ui.chat_step("Searched the help articles", status=ChatPending(), id=step)
    await asyncio.sleep(0.5)
    yield ui.chat_step(
        "Searched the help articles", status=ChatStatus(text="Done", tone="success"), id=step
    )
    words = f"You asked: {text}".split(" ")
    for shown in range(1, len(words)):
        yield ui.chat_message(" ".join(words[:shown]), author="Support", status=ChatPending(), id=answer)
        await asyncio.sleep(0.25)

    yield ui.chat_message(" ".join(words), author="Support", id=answer)


async def send(request: Request) -> Response:
    form = await read_form(request, limit=8192) or {}
    return event_stream_response(ui.chat_stream(reply(form.get("message", ""))))
```

- Every change sends the whole item again, so send a few a second at most: a Markdown reply of 20 kB
    written in 200 changes is about 3.5 MB on the wire, and one change a paragraph or a short pause
    between changes is plenty
- It is the answer of one finite request. A log which reconnects (`chat_log(live_endpoint=...)`)
    would get the items it knows again on each connection, so a live feed yields new items only
- An item which is no element with an `id` (a text, a fragment) and a toast inside an item are a
    `MarkupError`; a toast which is an item of its own is passed on as `update` passes it. A
    `MarkupError` or any other exception of `items` ends the stream: it is recorded by its class
    only (`paive.chat_stream.failed`), never its message; a `chat_notice` of `chat_interrupted_text`
    of `Texts`, in the error tone, is added to the log, so the failure shows also when no item was
    pending, and the stream ends as a finished one, with `STREAM_END`, so the client sees no broken
    stream. A cancellation is never caught, and `items` is closed however the stream ends
- While the reply streams the composer shows Stop (`stop_label`, `chat_composer_stop_label` of
    `Texts`) in place of Send. Stop aborts the request, which cancels `items` where it waits on a
    server which reports a closed connection by cancelling the response (ASGI spec below 2.4, as
    uvicorn does today; elsewhere `items` runs on until it next sends): the server has no stop
    endpoint, it sees the connection close. Make the ids of the items on the server, unique in the
    page and new for each reply (a later item is morphed over the element of its id wherever it is).
    Cleanup of `items` must not await unshielded, as an `await` in its `finally` is cancelled again.
    Enter sends nothing while the reply streams, and what is typed stays in the area. A stream which
    placed no item (it failed, was stopped first or had nothing to say) gives the message back, as a
    refusal does: yield the message sent first. One whose connection broke before a reply was begun
    is told in the error of the composer (`chat_composer_not_received_text`)
- An item still pending when the stream ends is finished by the client script: the pending line and
    `aria-busy` go and the item says `chat_stopped_text` of `Texts` (`Stopped`, in the warning tone)
    after Stop, else `chat_interrupted_text` (`Interrupted`, in the error tone) - the stream broke,
    failed or ended without the item being done. Only the items this stream placed are finished
- A reply is one open connection while it streams, and a browser on HTTP/1.1 allows six to one
    origin: do not stream several replies of a page at once

## Charts

| Component                                                                                 | Purpose                                  |
| ----------------------------------------------------------------------------------------- | ---------------------------------------- |
| `bar_chart(title, *, data, orientation="vertical", show_share=False, ...)`                | One series of bars, from `Datum`s        |
| `grouped_bar_chart(title, *, labels, series, stacked=False, orientation="vertical", ...)` | Several `Series` of bars over the labels |
| `line_chart(title, *, labels, series, area=False, markers=None, ...)`                     | Lines, one for each `Series`             |
| `donut_chart(title, *, data, center=None, center_description=None, ...)`                  | A ring of at most 6 parts                |
| `sparkline(*values, label, size="medium", format=, empty=None, text=)`                    | A small line for the flow of a text      |

The four charts share `description=None`, `summary`, `format`, `data_label=None`, `empty` and
`text`, and `id`; a `Datum(label=, value=)` is one bar or part, a `Series(name=, values=)` a named
run of values. `description` is the muted line under the title (the period, the unit); `summary` is
the text which describes the drawing for assistive technology.

While the data is on the way, give `ChartPending()` as the `data` (`bar_chart`, `donut_chart`) or
the `series` (`grouped_bar_chart`, `line_chart`): grey placeholder bars over the `labels` where the
chart takes them, or a grey ring, with no values, no table and `aria-busy` on the figure, which is
not dimmed; `ChartPending(text=...)` words it, else it says `loading` of the `ChartText`
(`Loading`). The names of the bars of a `bar_chart` come with its values: where they are known
before, `ChartPending(labels=[...])` writes them, with a grey bar for each (the other charts refuse
these `labels`). A chart with no data keeps its plot: the gridlines without numbers, the category
labels where the chart has some (`labels` without series), and the `empty` text in the middle of it
(a donut: a grey ring with the text in its hole).

```python
from paive import ui
from paive.components import ChartText, Datum, Series

ui.bar_chart(
    "Orders per day",
    data=[Datum(label="Mon", value=12), Datum(label="Tue", value=18), Datum(label="Wed", value=9)],
    id="orders-per-day",
)
ui.line_chart(
    "Revenue",
    labels=["Q1", "Q2", "Q3"],
    series=[Series(name="2025", values=[3, 5, 4]), Series(name="2026", values=[4, 6, 7])],
    format=lambda value: f"{value:.0f}k",
    id="revenue",
)
ui.donut_chart(
    "Share by region",
    data=[Datum(label="EU", value=60), Datum(label="US", value=30), Datum(label="Other", value=10)],
    id="regions",
)
ui.sparkline(3, 5, 4, 6, label="Visits", size="small")  # 64 by 20px, in a line of text
ui.grouped_bar_chart(
    "Orders by channel",
    labels=["Mon", "Tue"],
    series=[Series(name="Web", values=[5, 8]), Series(name="Shop", values=[7, 10])],
    stacked=True,
    description="Last 2 days",
    id="channels",
)
```

Accessibility:

- Each chart is a figure: the drawing, named by the `title` and described by the `summary` (the
    generated one says the highest and lowest value, the span, or the largest part), and the data as
    a table folded under `data_label` (its first column names each row, as a `th scope="row"`), so
    every value is available without the drawing. The drawing fills its place up to 520px and
    shrinks, its text with it, where the place is narrower (its text is 18px at 520px and 10px at
    300px); nothing scrolls
- Every series is named in text: by the legend (a row over the plot; the bar charts only with
    several series) and the table. In the drawing, bars, segments and slices are told apart by
    colour and parted by a 2px gap, through which whatever is behind the chart shows (under forced
    colors each series but the first also gets a dashed outline of its own); lines differ by dash
    patterns and marker shapes too (markers at the first and the last point by default,
    `markers=True` at every point, `markers=False` at none). The colours are the tokens
    `--pv-chart-1` to `--pv-chart-6`
- With the client script, the values of a drawing are shown in a tip: the bar, stack or slice under
    the pointer stays and the others fade to 35%, but not the values written at them. The tip stands
    above a column or a slice and beside a horizontal bar where it has room; for a bar of one series
    it adds the share of the total with `show_share=True`. On a line chart a dashed crosshair, with
    a marker of each line, stands at the point nearest to the pointer and one tip gives the values
    of every series there, below the plot (above it where the screen ends), on the side of the
    crosshair towards the middle of the drawing, so it covers neither the lines nor the legend. A
    tap shows the tip of the mark or point under the finger, and a tap elsewhere hides it. The
    script makes the drawing one stop of the keyboard (a `group` named by the `title`, described by
    `key_hint` of the `ChartText`; without the script it takes no focus): the arrow keys (left and
    up back, right and down on), `Home` and `End` move between the bars, slices or points, a polite
    live region says the values shown (a key held down says only the last one), and Escape hides the
    tip until the pointer reaches another mark or leaves the chart. Off its mark the tip stays for
    300 ms, and while the pointer is on it, so the pointer can reach it. A long series name wraps
    within the tip. A chart which a morph refreshes keeps the mark or point it shows. The tip is
    filled from the row of the data table, so without the script nothing is lost
- `id` is the id of the figure (what a `Target` of it points at); the ids of the drawing's name and
    description are made from it (`<id>-title`, `<id>-desc`), or from the title and summary without
    it: **a page which shows the same chart twice gives each an `id`**. The tick texts and the value
    labels beside the bars take at most a third of the drawing's width and are cut with an ellipsis
    where they are longer; the table holds the values whole
- `line_chart` labels as many points as there is room for, and always the last one.
- `bar_chart(show_share=True)` is for values which are parts of a whole, as counts are and averages
    are not: a negative value is a `MarkupError`, and no share is shown while the total is zero.
- `bar_chart` always includes zero on the axis and draws negative values below the baseline (left of
    it when `horizontal`); `grouped_bar_chart(stacked=True)` with two or more series adds a total
    column to the table, and writes the net total above each stack (the way `bar_chart` writes its
    values at the bars: when there are few columns); `line_chart` fills below the lines with
    `area=True` and names each line at its end, in the margin right of the plot, when no two ends
    are close enough for the names to touch (the legend always names them); `donut_chart` takes
    values which are not negative, writes no text on its slices, and its legend gives the value and
    percentage of every part, with the `center` text (up to 12 characters) or the total in the hole
    and, under it, the muted `center_description` (also cut at 12 characters; a `MarkupError` with
    an empty `center`); the percentages are rounded to one decimal each (`formatting.percent`), so
    the shown texts may add up to a little more or less than 100%
- `sparkline` is `size="medium"` (96 by 28px, beside a number) or `"small"` (64 by 20px, in text),
    an image named by the `label` and its first, last, lowest and highest value: a trend at a
    glance, not the place to read values from. Without values it says `empty`, by default
    `sparkline_empty` of `Texts` (`-`)
- The words which are not data (table heads, the templates of the summaries) are a `ChartText`, to
    be written in the language of the page, and are the `chart` of `Texts` unless `text=` is given;
    a template with a placeholder it does not know is refused when the `ChartText` is made
- Limits, each a `MarkupError`: 200 categories of a bar chart, 6 series or parts, 2000 points,
    series which do not match the labels, and values of `sparkline` which are not finite numbers. A
    `Datum` and a `Series` check themselves when they are made: an empty label, a value which is not
    a finite number (up to 1e15 in magnitude), or more than 2000 values in a `Series`, raise
    haiway's `ValidationError`

## Graph

| Component                                                                                                                                                                                                                                                                                                                                                                                  | Purpose                                                             |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------- |
| `graph(*nodes, links=(), label, id=None, direction="down", live_endpoint=None, viewport=None, legend=(), current=None, ...)`, `GraphNode(key=, label=, content=None, status=None, description=None, line="solid", action=None)`, `GraphStatus(text=, tone="info")`, `GraphLegendItem(label=, tone="info", line="solid")`, `GraphLink(start=, end=, label=None, tone="info", line="solid")` | A directed graph: nodes which hold any content, arrows between them |

`graph` shows a directed graph. The application gives the nodes and the links; the layout is the
library's. A `GraphNode` is a container: its `key` identifies it (1 to 32 letters, digits,
underscores or hyphens), its `label` is its accessible name, and its `content` is any node - the
label as plain text when left out. A `GraphLink` is an arrow from the node with the key `start` to
the node with the key `end`.

A node can say where it is in the board's way: a `status` (a `GraphStatus`, a badge in a
`BadgeTone`, `"accent"` among them) and a `description` (one muted line). A node with either draws
its `label` as the title, then the badge, then the description, 8px apart, and the `content` after
them; a node with neither draws its `content`, or its `label`, as before. `line="dashed"` draws the
edge of a node dashed, for one which is skipped or optional; its text stays as readable, as the node
can still be used. A `legend` under the graph (below the frame of a `viewport`) is a list of
`GraphLegendItem`s, each a sample of a `tone` and `line` of a link with its `label`: only the items
some link of the graph has are drawn, and the list is named by `Texts.graph_legend_label`.

```python
from paive import ui
from paive.components import GraphLegendItem, GraphLink, GraphNode, GraphStatus

ui.graph(
    GraphNode(key="commit", label="Commit"),
    GraphNode(key="build", label="Build"),
    GraphNode(
        key="test",
        label="Test",
        status=GraphStatus(text="Running", tone="accent"),
        description="1.4 s",
    ),
    GraphNode(key="ship", label="Ship", description="not needed", line="dashed"),
    links=[
        GraphLink(start="commit", end="build", label="push"),
        GraphLink(start="build", end="test"),
        GraphLink(start="test", end="build", label="retry", tone="warning"),
        GraphLink(start="build", end="ship", label="cached", line="dashed"),
        GraphLink(start="test", end="ship", label="passed", tone="success"),
    ],
    label="Release pipeline",
    id="pipeline",
    direction="right",
    live_endpoint="pipeline/events",
    legend=[
        GraphLegendItem(label="Hands over"),
        GraphLegendItem(label="Optional", line="dashed"),
        GraphLegendItem(label="Passed", tone="success"),
    ],
)
```

A node with an `action` is picked: its title (the `label`) is a button which sends the `Action`,
reached by Tab in the order of the ranks, and a click anywhere else in the node goes to it - except
a click on a control of the node (a button, a link, a field, a `summary` or a `label`) or one which
ends a selection of text. A node with neither a `status` nor a `description` shows its label as the
button, above its `content` when it has one. The focus ring is drawn round the whole node. The
handler answers with the graph again, `current` set to the key of the node: the button of its title
is `aria-current="true"`, and the node keeps its fill and gets a 2px edge in the accent (its border
and a 1px ring, so nothing moves). A `current` node without an `action` is `aria-current` itself,
drawn the same; a `current` which names no node is a `MarkupError`. The buttons of one graph are
synced with `replace` (the last pick wins), and with an `id` the button of a node has the id
`-select-<node id>` (`-select-<id>-<key>`; no id the library accepts or derives elsewhere starts
with `-`, so it meets no other), so the focus returns to it after `update(view(...))`, and it is
described (`aria-describedby`) by the status and the meta line of its node (`-status-<node id>`,
`-meta-<node id>`): the three are said together as it takes the focus. The group of a node with an
`action` has no name, as its button says the label. A node whose title takes the focus is scrolled
into the view whole, its ring included.

```python
from paive import Action, Endpoint, ui, update, view
from paive.components import GraphLink, GraphNode
from paive.markup import Node
from paive.serving import refusal
from starlette.requests import Request
from starlette.responses import Response

STAGES = ("build", "test", "ship")


@view
def pipeline(current: str | None = None) -> Node:
    return ui.graph(
        *(
            GraphNode(
                key=key,
                label=key.title(),
                action=Action(endpoint=Endpoint(pick_stage, key=key)),
            )
            for key in STAGES
        ),
        links=[GraphLink(start="build", end="test"), GraphLink(start="test", end="ship")],
        label="Release pipeline",
        current=current,
    )


async def pick_stage(request: Request) -> Response:
    key = request.path_params["key"]
    if key not in STAGES:  # a current which names no node is refused by the graph
        return refusal("No such stage.", status_code=404)

    return update(pipeline(key))
```

A graph too large for its place gets a `viewport`: a frame of a fixed height in which it scrolls and
zooms.

```python
from paive import ui
from paive.components import GraphLink, GraphNode, GraphViewport

ui.graph(
    GraphNode(key="build", label="Build"),
    GraphNode(key="ship", label="Ship"),
    links=[GraphLink(start="build", end="ship")],
    label="Release pipeline",
    id="pipeline",
    viewport=GraphViewport(height="large"),
)
```

- Layout, on the server: the nodes are put in ranks, a node after the nodes which lead to it - the
    rank is the length of the longest path to it. A link which closes a cycle (`retry` above) is
    found by a depth-first search in the order of the nodes and links given; it does not move a
    node: it takes part in the ranking and the sweeps, reversed. A link which spans more than one
    rank (`cached`) passes through a waypoint, a small empty space, in each rank in between, so the
    arrow runs around the nodes there. Each rank is then ordered by a fixed number of barycenter
    sweeps to reduce crossings; the same nodes and links give the same layout every time.
    `direction` is the way the ranks run: `"down"` (the default) or `"right"`. A rank wider than the
    graph scrolls
- Drawing, in the browser: the client script (the hook `GRAPH`, `data-graph`) draws the arrows as
    SVG over the measured boxes of the nodes, with an arrowhead and the `label` of a link on it. It
    draws again after a swap, when the graph or a node changes size, and once the fonts have loaded,
    so nodes may hold content of any size. An arrow runs out of the far edge of its node and into
    the near edge of the next one, along the ranks, with one step across in each gap between two
    ranks and 8px rounded corners, so its label sits on a straight part; the arrowhead is 8 by 8,
    its tip on the edge of the node. A link back to an earlier node leaves and enters its nodes by a
    side and runs round the nodes between, through its waypoints. The links at one edge of a node
    are spread along the middle of it, 40px apart where it has room, so no two end in one point and
    links between the same two nodes run side by side. While a node is hovered or has the focus (the
    hovered one wins), what does not touch it steps back: the node, its neighbours and the links
    which touch it stay. The strokes of the other links fade far (to 20%); the other nodes and the
    labels of their links only as far as their text keeps 4.5:1 on the page in both schemes (85%),
    and the labels lose the colour of their tone, which would not. A graph inside a node of another
    has its own marks (`data-graph-near` and `data-graph-far` on its own parts). A graph is meant
    for tens of nodes: the drawing is made again on every change of size
- Viewport: `viewport` is a `GraphViewport`, one type for what goes together: `height` is a `Size`,
    `"small"` (20rem), `"medium"` (32rem, the default) or `"large"` (the greater of 32rem and 80% of
    the height of the window), and `zoom_in_label`, `zoom_out_label` and `fit_label` name the
    buttons (below). The frame has a fixed height and the border, background and radius of a
    `scroll_area`; the graph scrolls in it both ways. Without a `viewport`, the default `None`, the
    graph is as high as its content and has no frame, no toolbar and no zoom
- Zoom: with a `viewport` a toolbar in the corner of the frame (the end of the top edge, in a row of
    its own above the view, so it never covers a node, and before the view in the order of Tab) has
    the buttons Zoom out and Zoom in (icons `minus` and `plus`), the level as a percentage between
    them, and Fit to view (the icon `fit`). The level goes in steps: 10, 15, 20, 25, 30, 40, 50, 60,
    70, 80, 90, 100, 110, 125, 150, 175 and 200 percent; a button which can go no further (Zoom out
    at 10%, Zoom in at 200%) is `aria-disabled` and does nothing, and keeps the focus. The level is
    a polite live region, written as a percentage in the language of the page. The strokes of the
    links keep their width at any zoom, so they stay visible at 10%. The graph opens fitted - the
    largest step up to 100% which shows all of it, but never one at which a node with an `action`
    (which a click anywhere in picks) is smaller than 24 by 24 pixels, with a pixel to spare; such a
    graph may scroll at its fit - and is fitted again whenever it is drawn again, until the user
    zooms; Fit to view, or `0`, goes back to fitting. Ctrl or Cmd with the mouse wheel, and the
    pinch of a trackpad where the browser reports it as a gesture (WebKit), zoom around the pointer,
    and a plain wheel scrolls. With the focus on the scrolling area of the graph, `+` (or `=`) zooms
    in, `-` zooms out and `0` fits, around the centre of the view; in a control inside a node the
    keys are the control's. The zoom is kept across redraws, live stream messages and a replacement
    by `update(view(...))` when the graph has an `id`; without one it is kept while the element
    stays
- Links: `start` and `end` are keys of nodes of the graph; a link to no node, a link of a node to
    itself and two nodes with one key are a `MarkupError`, a key which breaks the rule above a
    `ValidationError` of the type. A pair may be linked more than once, and a link back to an
    earlier node is drawn pointing back. `label` is a short text, not empty when given. `tone`
    (`success`, `warning`, `error`; `info`, the default, is the plain look) colours the arrow and
    `line="dashed"` marks a path which is optional or still pending - both only a hint to the eye,
    so say the meaning in the `label` too
- `id` is the id of the graph, a `str` or a `Target`; each node has the id `<id>-<key>`, so a morph
    keeps a node, its focus and its inputs, and a swap keeps the focus on a control which has an id
    of its own. Without an `id` the nodes have none
- Live updates: a graph is replaced whole by `update(view(...))`, and the script draws it again; the
    focus stays only on a control which has an id of its own (give the button in a node one, for
    example from the key of the node), and the values of inputs are not kept - only a morph keeps
    them. `live_endpoint` is the address of a stream of server-sent events (see
    [Server-Sent Events](frontend.md#server-sent-events); a text, or a handler or an `Endpoint`):
    once the page is ready the graph connects to it, and each message is the graph again - the same
    `ui.graph(...)` call, with the same `id` and the same `live_endpoint` (a message without it
    would take the connection off the root, which closes it) - which is morphed onto the root of the
    graph (`outerMorph`), so the element and the connection stay and a node also keeps the values of
    its inputs. The root carries the connection itself, no wrapper does; so the `id` is required
    with `live_endpoint` - unless the graph is the root of a view, which gives it the id of the
    view. A finite stream ends with `STREAM_END`, which closes it
- Structure: for every graph the root (with the `id` and the stream attributes, and no role) holds
    `data-graph-view`, the scrolling area and the `region`, which holds the SVG layer and
    `data-graph-canvas`, the ranks of nodes. With a `viewport` the root also holds
    `data-graph-tools`, the toolbar, before the view. The script writes `data-graph-zoom`, the
    percentage, on the root
- Accessibility: the graph is a `region` named by `label`, and it is the scrolling area
    (`data-graph-view`) which is the region and takes the focus (`tabindex="0"`, as `scroll_area`
    does) so that a graph which overflows can be scrolled by the keyboard; each node is a `group`
    named by its `label`, but for a node with an `action`, whose title button says it. The arrows
    are drawn in a layer hidden from assistive technology; what they show is also written as text, a
    visually hidden list in each node of the links which leave it ("Leads to Build", "Leads to
    Build: retry" for a link with a label), which is also the one source the script draws from. The
    `tone` and the `line` are not spoken: say the meaning in a `label`
- Texts: `links_label` is the name of the hidden list (`graph_links_label` of `Texts`), `link_text`
    and `link_labelled_text` what it says of a link without and with a label (`graph_link_text`,
    `graph_link_labelled_text`) - `{end}` is the label of the node the link leads to and is
    required, `{label}` (in the second only) the label of the link; a `link_labelled_text` without
    `{label}` is followed by it. `None` is the field of `Texts`, a given text wins; a text with
    another placeholder, without `{end}`, or a blank one, is a `MarkupError`. The `zoom_in_label`,
    `zoom_out_label` and `fit_label` of the `GraphViewport` name the three buttons
    (`graph_zoom_in_label`, `graph_zoom_out_label`, `graph_fit_label` of `Texts`, "Zoom in", "Zoom
    out", "Fit to view"); `None` is the field of `Texts`, a blank one a `ValidationError`

## Waterfall

| Component                                                                                                                                                                                                                                                                                                                                | Purpose                                                                      |
| ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------- |
| `waterfall(*spans, label, current=None, max_spans=500, format=duration, span_text=None, running_text=None, more=None, id=None, live_endpoint=None)`, `WaterfallSpan(label=, start=, duration=, key=None, tone="info", description=None, detail=None, marks=(), children=())`, `WaterfallMark(label=, at=)`, `WaterfallRunning(elapsed=)` | Spans of time as bars on one shared axis, nested as a tree: a trace, a build |

`waterfall` shows what took how long, and inside what. A `WaterfallSpan` is a named stretch of time:
`start` and `duration` in seconds (finite, `duration` not negative; the origin is the application's,
the spans of one waterfall share it), and `children`, the spans inside it. The tree is the nesting,
the depth of a row comes from it, and the library sorts the siblings by `start`. A span which has
not ended yet has a `WaterfallRunning(elapsed=)` as its `duration`, the seconds it has been running.

```python
from paive import Action, ui
from paive.components import WaterfallMark, WaterfallSpan
from paive.markup import htmx

ui.waterfall(
    WaterfallSpan(
        label="GET /orders",
        description="gateway",
        start=0,
        duration=1.24,
        marks=[WaterfallMark(label="request received", at=0.02)],
        children=[
            WaterfallSpan(label="Authorize", description="auth", start=0.01, duration=0.18),
            WaterfallSpan(
                label="Load the orders",
                description="orders",
                start=0.2,
                duration=0.9,
                detail=htmx.p("SELECT * FROM orders WHERE owner = ?"),
                children=[
                    WaterfallSpan(label="Query", description="database", start=0.25, duration=0.31),
                    WaterfallSpan(
                        key="prices",
                        label="Query the prices",
                        description="prices - timed out",
                        start=0.6,
                        duration=0.45,
                        tone="error",
                        detail=Action(endpoint="spans/prices", method="get"),
                    ),
                ],
            ),
        ],
    ),
    label="A request",
    current="prices",
    id="request",
    max_spans=200,
)
```

- Rows: an `ol` named by `label`, one `li` for each span, depth first, with `aria-level` the true
    depth. A row has the name (indented by its depth, up to 12 levels, then it stays - under 640px
    by a quarter of that, up to 4 levels, so a deep name keeps its width; the `description` follows,
    muted; under 640px it leaves the row, see `tone`), a track with the bar and the duration as text
    (tabular digits). Names which do not fit are cut with an ellipsis. Over the track a scale of
    five marks, from 0 to the total, written by `format`; below 640px the track narrows and the
    middle marks go
- The axis: from the earliest `start` to the latest end of **every** span - also of those cut by
    `max_spans` - so the scale does not move when rows are cut. It runs from left to right also on a
    right-to-left page. When every span is an instant the range is nil: the spans are drawn as a
    tick, and the scale has one mark. A span of no duration is a tick. Positions are shares of the
    range kept to the thousandth of a percent, not rounded to a coarse step
- `tone` colours the bar (`success`, `warning`, `error`; `info`, the default, is the accent). It is
    also said to assistive technology, after the start and the duration of the row
    (`Texts.waterfall_success_text`, `waterfall_warning_text`, `waterfall_error_text`: "succeeded",
    "with a warning", "failed"; `info` says nothing). A `warning` or `error` row also draws a 14px
    icon before its `description` (the icon alone when there is none) and writes the description in
    the readable text colour of the tone; say the outcome in the `description` too ("timed out").
    Under 640px the text of the description leaves the row, the icon stays: a row with inline
    details writes it again as the first line of them, shown only there; any other row keeps it for
    assistive technology only
- `key` identifies a span: 1 to 32 letters, digits, underscores or hyphens, each used once in a
    waterfall (a duplicate is a `MarkupError`, a bad key a `ValidationError` of the span). With an
    `id` on the waterfall - or when it is the root of a view, which gives it one - the control of a
    row (the button of an `Action` row, the summary of an openable one) has the id `<id>-<key>`, so
    after `update(...)` replaced the waterfall the focus returns to the same row; the row itself
    (its `li`) has the id `<id>_row-<key>`, which a live waterfall matches its rows by
- `detail`, a node or an `Action`, is what a row leads to. A node: the row opens to show it inline
    (a native `details`, no script), with a chevron. An `Action`: the row is one real `button`
    sending it - the whole row is clickable, reachable by keyboard, with a hover and a focus ring.
    The row buttons of a waterfall are synced with `replace`: of several clicks the last one wins.
    Nothing: a plain row. The handler of an action answers with `update(...)`, placing the details
    of the span wherever the page has room, and the waterfall again with `current` set
- `current` is the key of the span being examined: its row is highlighted and `aria-current="true"`
    (on the button of an `Action` row, on the row otherwise). A key which no span has, or any key
    when no span has one, is a `MarkupError`, and so is the key of a span which `max_spans` leaves
    out of the rows
- `marks` are `WaterfallMark(label=, at=)` events of a span, the events of a trace: `label` is not
    blank, `at` is seconds from the same origin as `start`, finite (else a `ValidationError` of the
    mark). Each is a thin tick on the bar - one outside the span (clock skew) is drawn at the nearer
    end of it - and is also said to assistive technology after the row (`Events: retry · 500 ms`,
    `Texts.waterfall_events_spoken_text` with the required `{events}`), shown as a tip while the row
    is hovered or focused, and listed under `Texts.waterfall_events_text` ("Events") at the end of
    the details of the row, written by `Texts.waterfall_mark_text` (`{label} · {time}`, both
    required; `{time}` by `format`, from the start of the axis, with a minus before an event which
    precedes it). A row with marks and no `detail` opens to show only that list; an `Action` row
    lists them in the tip only
- `max_spans` (500; `None` for every span) is the most rows written, from the first in order; when
    spans are cut, a note follows the list (`more`, `{shown}` and `{total}`;
    `Texts.waterfall_more`). At least 1; a `bool` is refused. Walking the tree needs no recursion,
    so a tree of any depth is written; the spans themselves are values, built by the application
- Texts: each row says to assistive technology when it starts and how long it lasts, in place of the
    bar (`span_text`, `{start}` from the start of the axis and `{duration}`, both required;
    `Texts.waterfall_span_text`, "starts at +1.50 s, lasts 250 ms"); the visible duration is hidden
    from it, as that text holds it. A label or description cut with an ellipsis carries its full
    text as a `title`. `None` is the field of `Texts`; a text with another placeholder, without one
    of the two, or a blank `span_text`, is a `MarkupError`
- `format` writes seconds as text, the durations and the scale; the default is
    [`formatting.duration`](frontend.md#formatting) (`40 µs`, `412 ms`, `1.24 s`, `2 min 05 s`,
    `1 h 02 min`, `0` for zero, with the decimal mark of the `Formats`)
- Running spans: a `WaterfallRunning(elapsed=)` duration (finite, not negative, else a
    `ValidationError`) is a span which has not ended. Its bar reaches `start + elapsed` and is drawn
    open: square, fading out over its last 24px - not by colour alone. Like any span it starts with
    a tick, so one shorter than its fade keeps its start whole; one of no time yet is that tick
    alone. Its visible duration is the elapsed time followed by a muted word (`250 ms · running`,
    `Texts.waterfall_running`; under 640px the word goes under the time), and the row says
    `running_text` in place of `span_text` ("starts at +1.50 s, still running"; `{start}` is
    required and the only placeholder; `None` is `Texts.waterfall_running_text`), with the tone
    after it as for any span. It says no elapsed time, so a focused row is not read again with each
    message of a live waterfall. The axis and the marks take a running span as ending at
    `start + elapsed`; there is no clock of the library, the application says how long each span has
    run
- Live updates: `live_endpoint` is the address of a stream of server-sent events (see
    [Server-Sent Events](frontend.md#server-sent-events); a text, or a handler or an `Endpoint`):
    once the page is ready the waterfall connects to it, and each message is the waterfall again -
    the same `ui.waterfall(...)` call, with the same `id` and the same `live_endpoint` (a message
    without it would take the connection off the root, which closes it) - which is morphed onto the
    root (`outerMorph`). The root carries the connection itself, so the `id` is required with
    `live_endpoint` (a `MarkupError` without it) - unless the waterfall is the root of a view, which
    gives it the id of the view. Give the spans keys: a row is matched by its id (`<id>_row-<key>`),
    so it keeps the focus of its control, and a `details` the reader opened stays open although the
    message has it closed (the page script keeps its `open`; nothing else of the morph changes) -
    only in a row with an id: the rows of spans without a `key` are matched by position and close. A
    finite stream ends with `STREAM_END`, which closes it

### Traces

The component fits the spans of a trace (OpenTelemetry):

- The status maps to the tone: `ERROR` is `"error"`, `UNSET` and `OK` the default - and the outcome
    is in the `description` as well. The events of a span are its `marks`. The service, or the kind
    of the span, is its `description`. The attributes and events are the `detail` of the row - a
    node for a few, an `Action` for the rest, answered by the panel of the span
- Times are float seconds, and a float holds nothing like the nanoseconds of an epoch time: pass
    **offsets from the start of the trace**, `(span.start_ns - trace_start_ns) / 1e9`, never epoch
    seconds. A clock which is skewed can end a span before it starts: the `duration` is
    `max(0, ...)`
- A trace comes as flat records naming their parent. A span whose parent is missing (a partial
    trace) is shown as a top-level span. The recipe "Examining spans" builds the tree from the
    records and answers a click with a panel
- Thousands of spans are written quickly (5000 take well under a second to build and write) but a
    page of that many rows is heavy: keep `max_spans` at what a person reads, and let the rest be
    the note
- Each message of a live waterfall is the whole waterfall: 500 spans are some 330 kB, about 400 kB
    with a short `detail` each, sent again with every message. Keep `max_spans` modest for a live
    trace, and the messages few

## Values and Constants

Value types, made with keyword arguments only:

| Value                                                                                                                                                                              | Used by                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                  |
| ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `Action(*, endpoint, method=None, target=None, swap=None, confirm=None, include=None, disable=None, push_url=None, trigger=None, busy=None)`                                       | `button`, `icon_button`, `tag(remove=)`, `segmented(action=)`, `switch(action=)`, `tooltip`, `confirm_dialog(action=)`, `MenuAction.action`, `ColumnSort.action` and what asks the server for a fragment. `endpoint` is an `Address` (text, a handler or an `Endpoint`); `method` (`get`, `post`, `put`, `patch` or `delete`) is required with a text endpoint and inferred from the route of a handler which takes one method; `target` a selector or a `Target`; `include` adds the values of more elements; `disable` is what is disabled while it runs (nothing when left out); `push_url` is history; `busy` is the `Target` of the element marked `aria-busy` while the request runs, in place of the target of the request, for an answer made with `update` (the element which sent the request is marked when there is neither). `attributes()` is its `ActionAttributes`, an `HxAttributes` which also holds `data` for `busy` |
| `Target(id=)`                                                                                                                                                                      | `.id` for the element, `.selector` (`#id`) for the request; taken wherever a `target=` or an `id=` of a component which is a target is                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                   |
| `Paging(total=, per_page=, number=1)`                                                                                                                                              | Which page of how many; `count`, `slice(items)`, `previous` and `next` derive from it                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    |
| `Option(value=, label=None, disabled=False)`, `OptionGroup(label=, options=)`                                                                                                      | `select`, `combobox`, `multi_select`, `checkbox_group`, `radio_group`, `checkbox_set`, `segmented`; a text stands for an option of that value and label                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                  |
| `DescribedOption(value=, description=, label=None, disabled=False)`                                                                                                                | `checkbox_group`, `radio_group`, `checkbox_set` only (the others refuse it by type); `description`, required and not blank, is shown under the label and describes the input                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                             |
| `FieldText(label=, hint=None, placeholder=None, options=None)`                                                                                                                     | `model_form`, `fields_of`: the words of one field of a `State`; without a `hint` a field with a `Length` or `Bounds` (not a select) gets a default hint from its limits; `options` make a `select` of a `str`, `int` or `UUID` and a group of checkboxes of a `Sequence[str]`, and word the choices of a `Literal` or an enumeration                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                     |
| `Column(name=, numeric=False, sort=None)`, `ColumnSort(action=, order="none")`, `Row(cells=, current=False, data=None, key=None, id=None)`                                         | `table`, `table_rows`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    |
| `Selection(form=, name="selected", selected=frozenset(), scope="shown")`, `BulkAction(label=, action=, variant="secondary", icon=None)`                                            | `table`, `table_rows`, `bulk_actions`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    |
| `Tab(key=, label=, content=, icon=None, count=None)`, `LazyTab(key=, label=, endpoint=, placeholder=, icon=None, count=None)`                                                      | `tabs`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                   |
| `NavTab(label=, endpoint=, push_url=None, icon=None, count=None)`                                                                                                                  | `nav_tabs`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                               |
| `Crumb(label=, href=None)`                                                                                                                                                         | `breadcrumbs`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                            |
| `MenuAction(label=, action=, variant="default", disabled=False, shortcut=None, icon=None)`, `MenuLink(label=, href=, variant="default", disabled=False, shortcut=None, icon=None)` | `menu`, with the text `"separator"` between groups                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       |
| `AccordionItem(title=, content=, open=False)`                                                                                                                                      | `accordion`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              |
| `ChatAttachments(name="attachments", accept=None, max_size=None, max_files=None, attach_label=None)`, `ChatAttachment(name=, size=None, endpoint=None)`                            | `chat_composer(attachments=)`, `chat_message(attachments=)`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              |
| `ChatStatus(text=, tone="info")`, `ChatPending(text=None)`                                                                                                                         | `chat_message(status=)`, `chat_step(status=)`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                            |
| `ChatApproval(prompt=, approve=, reject=, approve_label=None, reject_label=None, text=None)`                                                                                       | `chat_step(status=)`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                     |
| `NavItem(label=, href=, icon=None, badge=None)`, `NavSection(title=, items=)`                                                                                                      | `nav_list`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                               |
| `Suggestions(endpoint=, delay=0.3)`                                                                                                                                                | `combobox`, `multi_select`; `QUERY_PARAM` is the parameter of the text typed (`query`)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                   |
| `Datum(label=, value=)`, `Series(name=, values=)`, `ChartText(...)`                                                                                                                | The charts                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                               |
| `TimelineEntry(title=, at=, description=None, actor=None, icon=None, tone="info", content=None)`                                                                                   | `timeline`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                               |
| `GraphNode(key=, label=, content=None, status=None, description=None, line="solid")`, `GraphStatus(text=, tone="info")`, `GraphLegendItem(label=, tone="info", line="solid")`      | `graph`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                  |
| `GraphLink(start=, end=, label=None, tone="info", line="solid")`                                                                                                                   | `graph`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                  |

`Paging` raises for a page beyond the last one in every way of making one - the constructor,
`updating`, `copy.replace`, `validate`, `from_mapping`, `from_json` - with a `ValueError`, so an
address which points nowhere is the caller's to answer. A bad field (a `per_page` below 1, a
negative `total`) raises haiway's `ValidationError` in the same ways (`from_json` wraps either in a
`ValueError`). `PAGE_PARAM` is the name of the query parameter of the page number (`page`),
`QUERY_PARAM` the one of the text typed in a `combobox` (`query`). `TOASTS` is the `Target` of the
toast region, `Target(id="toasts")`: the default of `toast_region` and of the `target` of `toast`.

Literal types of arguments: `Method` (the five request methods), `FormMethod` (`post`, `put`,
`patch`, `delete`), `EditMethod` (`put`, `patch`, `post`), `ButtonSize` (`small`, `medium`), `Tone`
(`info`, `success`, `warning`, `error`), `BadgeTone` (a `Tone` or `accent`), `Variant` (`primary`,
`secondary`, `ghost`, `danger`, `subtle-danger`), `Heading` (2 to 6), `Align`, `Gap`, `Justify`,
`LayoutElement` (see [Layout](#layout)), `Side` (`incoming`, `outgoing`), `PageWidth`,
`SplitPosition`, `TitleHeading` (1 to 6), `Size` (`small`, `medium`, `large`), `HeadingSize`,
`TextTone`, `TextWeight`, `ImageRatio`, `ImageFit`, `IconName` (with `ICON_NAMES`), `SheetSide`,
`TooltipPlacement`, `Orientation` (`vertical`, `horizontal`), `Anchor` (`start`, `end`: the edge a
menu or popover lines up with), `ActionsAlign` (`start`, `end`, `between`), `Layout` (`stack`,
`inline`), `TextType` (the `type` of a `field`: the kinds of text), `InputMode`, `InputType` (the
`type` of a `value_list`), `Separator` (`"separator"`), `MenuVariant` (`default`, `danger`),
`SortOrder` (`ascending`, `descending`, `none`), `StepState` (`done`, `current`, `upcoming`),
`GraphDirection` (`down`, `right`), and `GraphLine` (`solid`, `dashed`).

Shared styles, to apply with `css=`: `MONO` (identifiers in monospace), `LIST` (a plain list with
gaps), `PANEL` (a column with gaps), `MUTED` (secondary text), `VISUALLY_HIDDEN` (text for assistive
technology only) and `PROSE` (the style of rendered Markdown). `STYLES` is the `Styles` of every
component.

The `data-` markers the client script reads are listed in
[Client Script Hooks](frontend.md#client-script-hooks).
