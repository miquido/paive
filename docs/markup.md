# HTML Markup Library

The library that writes every page and fragment: strict, typed, immutable and safe by default. It
lives in `paive.markup` and is used through one namespace class, `htmx`, holding the elements and
the htmx helpers, and `svg` for drawings.

```python
from paive.markup import htmx

name = "Ada"

page = htmx.document(
    htmx.head(htmx.meta(charset="utf-8"), htmx.title("Sign in")),
    htmx.body(
        htmx.nav(htmx.a("Home", href="/"), aria_label="Main", hx_get="nav"),
        htmx.main(htmx.h1(name), class_="auth"),
    ),
    lang="en",
)
```

## Using It

- `htmx.<element>(*children, **attributes)` for every current HTML element. Children are positional:
    nodes, text, numbers, `None` (skipped), and sequences of them (lists, tuples), which are
    flattened - a generator, an iterator, a mapping or a set is refused, so a generator expression
    is unpacked, `htmx.ul(*(htmx.li(n) for n in names))`, or given as a list,
    `htmx.ul([htmx.li(n) for n in names])`. Attributes are keywords, written as the HTML name with
    underscores for hyphens and a trailing underscore where Python needs one: `class_`, `for_`,
    `aria_label`, `hx_swap`, `data_` (the `data` attribute of `object`)

- `data={"role": "x"}` writes `data-role`, `hx_status={404: "target:#x"}` writes `hx-status:404`

- `None` leaves an attribute out, and so does `False`, as in `class_=active and "on"` or
    `hidden=condition`. Where `False` is a value it stays one: `hx_boost=False` is
    `hx-boost="false"` and `draggable=False` is `draggable="false"`. `True` writes a boolean
    attribute bare. In a list of classes `None` and `False` are skipped as well

- Attributes which are bare or have a value take both: `hidden=True` or `hidden="until-found"`,
    `popover`, `crossorigin`, `download`. Fields take numbers where they are numbers:
    `htmx.input(type="number", min=0, max=10)`

- htmx 4 inheritance is asked for with a suffix: `hx_target_inherited="#out"` is
    `hx-target:inherited`. `htmx.partial(...)` is the `hx-partial` element, and
    `htmx.place(target, *children, swap="innerHTML")` is one with its target and swap checked, see
    [Several Places from One Response](#several-places-from-one-response)

- `htmx.document(head, body, lang=...)` is a page with its doctype. It adds nothing to what it is
    given: the htmx script and its settings are written into the head by `page_head` of
    `paive.pages`, which `page` uses. `htmx.fragment(...)` siblings without a wrapper,
    `htmx.comment(...)`, `htmx.json_script(id, data)` data for the scripts of the page

- `htmx.inline_script(code, data=None)` and `htmx.inline_style(css)` write a script or a style into
    the page, `data` (text values only) becoming `data-*` attributes which the script reads from
    `document.currentScript.dataset`. `Document.inline_sources()` returns their `'sha256-...'`
    hashes as `InlineSources` (`scripts`, `styles`). `page_policy(page)` of `paive` builds the
    content security policy of a rendered `Document` from them

- `render(node)` writes markup. Pages and fragments leave through `page_response` and
    `fragment_response` of `paive`, or `htmx.respond(...)` for responses which steer htmx.
    `html_response(node)` takes fragments only (`no-store` and a policy which runs nothing, unless
    `headers` gives its own), and refuses a node holding an inline script or style, which that
    policy would block (as `htmx.respond` and `fragment_response` do); a `Document` is sent solely
    by `document_response(document, policy=...)`, which makes the `Content-Security-Policy` header
    with `policy(document.inline_sources())` and refuses a policy given in `headers` -
    `page_response` is that function with the policy of the library, so a full page cannot leave
    without one

- Values of htmx attributes are typed: `htmx.swap("outerHTML", transition=True)`,
    `htmx.trigger("input", changed=True, delay="500ms")`, `htmx.every("2s")`

- Styles are written in code: `htmx.style(padding="1rem", when={":hover": {...}}, media={...})` is a
    `Style`, a value named by a hash of its content, which elements take as `css=` (one style or a
    list; each becomes a class, written after the classes given by hand, repeats dropped). The
    application declares the styles it uses as `Styles` state, served at the end of the stylesheet
    every page links - see [Styles in Code](frontend.md#styles-in-code)

- `starting=` of `htmx.style` gives the values a newly shown element starts its transitions from
    (CSS `@starting-style`), keyed by what follows the class like `when=`, `""` for the class
    itself. Pair it with a `transition` on the property: the element fades in when it is added or
    opened. To animate the closing of a dialog or a popover too, add
    `transition-behavior: allow-discrete` (or `display` and `overlay` with `allow-discrete` in the
    `transition`) - Chromium animates the closing, WebKit closes them at once. The rules are written
    after the others, as `@starting-style` adds no specificity:

    ```python
    from paive.markup import htmx

    FADE = htmx.style(
        opacity=1,
        transition="opacity 0.2s, display 0.2s allow-discrete, overlay 0.2s allow-discrete",
        when={":not([open])": {"opacity": 0}},
        starting={"[open]": {"opacity": 0}},
    )
    htmx.dialog("...", css=FADE)
    ```

- Requests are read with `htmx.request(request)`, which is `None` for requests not made by htmx and
    otherwise an `HtmxRequest`: `partial`, `boosted`, `history_restore`, `current_url`, `target` and
    `source`

- `a` and `area` with `target="_blank"` get `rel="noopener"` added - the one rule which writes
    instead of refusing

- An empty list given as `srcset` or `ping` leaves the attribute out; an empty string is written as
    it is

### Modifiers of htmx Values

Keywords of the helpers, with underscores where Python needs them:

- `htmx.swap(style, ...)`: `swap_delay`, `settle_delay`, `transition`, `ignore_title`, `scroll`,
    `show` (`"top"`, `"bottom"` or a `ScrollTo(edge=..., target=...)` for another element than the
    target), `strip`, `focus_scroll`, `swap_empty`, `target`, `fade` (paive's own, such as
    `"200ms"`: what the swap places fades in, an element a `delete` takes out fades out first;
    written as `pvFade:200ms` and read by the page script)
- `htmx.trigger(event, ...)`: flags `once`, `changed`, `prevent`, `stop`, `consume`, `halt`,
    `capture`, `passive`; `delay`, `throttle`, `from_` (the `from:` modifier), `target`. The event
    is a name or an `Intersection(event=..., root=..., root_margin=..., threshold=...)`: the
    `intersect` or `revealed` event with the options of its observer -
    `htmx.trigger(Intersection(event="revealed", threshold="0.5"), once=True)`
- `htmx.respond(node, ...)`: `navigate` (`Redirect(url=...)`, `Location(url=...)`, `"refresh"`,
    `PushUrl(url=...)`, `ReplaceUrl(url=...)` or `"keep"`), `retarget`, `reswap`, `reselect`,
    `trigger`, `status_code`, `headers`. `Redirect`, `Location`, `Swap`, `Trigger`, `Intersection`
    and `Poll` come from `paive.markup`

These values check themselves when they are made: `htmx.swap`, `htmx.trigger` and `htmx.every` raise
`MarkupError` for a modifier htmx would misread, `Swap(...)`, `Trigger(...)`, `Poll(...)`,
`Redirect(url=...)` and `Location(url=...)` made directly raise haiway's `ValidationError` for a
field which is not valid, as `ScrollTo` and `Intersection` do, by every way of making one
(`updating`, `copy.replace`, `from_mapping`). Each field is checked; the text of a whole value is
checked once more when it is written into an element. The `root`, `rootMargin` and `threshold` of a
trigger belong to the `intersect` and `revealed` events: a `Trigger` holds them only in an
`Intersection`, and the text of `hx_trigger` is refused with a `MarkupError` when it gives them to
any other event. `Action.attributes()` of `paive.components` is an `HxAttributes`, the typed
dictionary of the `hx_*` keywords which every element takes (exported from `paive.markup`), so that
a set of htmx attributes can be spread into an element - `htmx.div(**attributes)` - and type
checked. It is an `ActionAttributes`, which also holds `data` (`data-busy`) when the `Action` has
`busy`: merge it with a `data` of your own instead of giving the element both.

### htmx Attributes

| What                     | How                                                                                                       |
| ------------------------ | --------------------------------------------------------------------------------------------------------- |
| Request                  | `hx_get`, `hx_post`, `hx_put`, `hx_patch`, `hx_delete` with a URL                                         |
| Where the answer goes    | `hx_target="#id"` (or `this`, `closest li`, `find .x`...)                                                 |
| How it is placed         | `hx_swap="outerHTML"` or `htmx.swap("innerHTML", transition=True, scroll="top")`                          |
| When the request is made | `hx_trigger="load"`, `htmx.trigger("input", changed=True, delay="300ms")`, `htmx.every("5s")`             |
| Sending more             | `hx_include="#filters"`, `hx_vals={"page": 2}`, `hx_headers={"X-A": "b"}`                                 |
| During the request       | `hx_sync="this:drop"` (repeats are dropped while it runs), `hx_disable="this"`, `hx_indicator="#spinner"` |
| Confirmation             | `hx_confirm="Delete?"`                                                                                    |
| Server-sent events       | `hx_sse_connect="feed"` (`hx-sse:connect`), `hx_sse_close=STREAM_END` (`hx-sse:close`)                    |
| History                  | `hx_push_url=True`, `hx_replace_url="/x"` - addresses of this site, relative; absolute URLs are refused   |
| Inheritance (explicit)   | `hx_target_inherited="#out"` is `hx-target:inherited`                                                     |
| Per element fetch        | `hx_config={"timeout": 5000}` - only safe `fetch` options                                                 |

Swap styles: `innerHTML`, `outerHTML`, `outerSync`, `innerMorph`, `outerMorph`, `textContent`,
`before`/`beforebegin`, `after`/`afterend`, `prepend`/`afterbegin`, `append`/`beforeend`, `delete`,
`none`. `hx-on`, `js:` values and filter expressions in triggers do not exist, see
[What Is Refused](#what-is-refused).

### Responses Which Steer htmx

`htmx.respond(node, ...)` renders like `html_response` and sets the htmx headers:

| Argument   | Header        | Effect                                                                                                                                                                                                                                                                                                                                                                                                                                   |
| ---------- | ------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `navigate` | see below     | One navigation: `Redirect(url=...)` is `HX-Redirect`, a full navigation; `Location(url=...)` is `HX-Location`, navigation without a full page load; `"refresh"` is `HX-Refresh`, reload the page; `PushUrl(url=...)` is `HX-Push-Url`, push the address as a new entry; `ReplaceUrl(url=...)` is `HX-Replace-Url`, replace the current one; `"keep"` sends `HX-Push-Url: false`, which suppresses a push of `hx_push_url` or of boosting |
| `retarget` | `HX-Retarget` | Place the response in another element (a selector)                                                                                                                                                                                                                                                                                                                                                                                       |
| `reswap`   | `HX-Reswap`   | Place it differently (`"outerHTML"` or `htmx.swap(...)`)                                                                                                                                                                                                                                                                                                                                                                                 |
| `reselect` | `HX-Reselect` | Use a part of the response (a selector)                                                                                                                                                                                                                                                                                                                                                                                                  |
| `trigger`  | `HX-Trigger`  | Fire an event in the browser, with details as a mapping                                                                                                                                                                                                                                                                                                                                                                                  |

`PushUrl`, `ReplaceUrl` and `"keep"` take the place of the `hx_push_url` and `hx_replace_url` of the
request once given. `PushUrl` and `ReplaceUrl` take a relative address of this site only (the
browser refuses to push another origin) and never `true` or `false`, which htmx reads as switches;
checked when made.

`headers` adds other headers - never `HX-*` or content headers, which the response owns. As every
fragment response, it is `Cache-Control: no-store` and carries a `Content-Security-Policy` under
which the fragment runs nothing when opened on its own; a `Cache-Control` or
`Content-Security-Policy` given in `headers` replaces the default. `Location(url=...)` is sent as
`{"path": ...}`, so htmx never reads options out of the address. Both take a relative, `http` or
`https` address (not `mailto` or `tel`), another site included - so an address taken from the
request (a `next=` parameter) is the application's to check, or it is an open redirect.

### Several Places from One Response

`htmx.place(target, *children, swap="innerHTML")` writes an `hx-partial` element: htmx 4 places each
one of a response into its own `target` with its own `swap`, after the main swap. A response may
carry several, each for another element, and `swap="delete"` removes the target. Prefer it to
`hx_swap_oob`. The `target` is a selector, checked when made.

```python
from paive import fragment_response
from paive.markup import htmx

fragment_response(
    htmx.fragment(
        htmx.p("Saved."),
        htmx.place("#count", "3 items"),
        htmx.place("#row-3", swap="delete"),
    )
)
```

### Server-Sent Events

`hx_sse_connect` and `hx_sse_close` are the attributes of the `hx-sse` extension, which is bundled
into `assets/paive.js`; the stream itself is answered by `event_stream_response`, see
[Server-Sent Events](frontend.md#server-sent-events).

### Loading htmx

`page` and `page_head` of `paive.pages` write the `htmx-config` meta and link the script which holds
htmx; `htmx_config=HtmxLoading(config={...})` of `paive.pages` adds settings: `defaultSwap`,
`defaultTimeout`, `defaultSettleDelay`, `defaultFocusScroll`, `history`, `implicitInheritance`,
`logAll` and `transitions` - nothing else is accepted, and `includeIndicatorCSS` only as `false`, as
the library ships the styles of indicators in `assets/paive.css` itself. They are the keys of
`HtmxSettings` of `paive.pages`, a `TypedDict` which is the one list of them. `history` is `True`,
`False` or `"reload"`, the library default: addresses are pushed, and Back and Forward load the page
whole - htmx would otherwise swap the body, which runs no inline script of the page. Settings are
checked once, when `HtmxLoading` is built: a refusal is haiway's `ValidationError`.
`defaultSettleDelay` is `0` by default (htmx's is 1 ms): new content is inserted, wired and focused
in one task, so it is never on the page without its `hx-` attributes working. An application may set
it; htmx then also copies `class`, `style`, `width` and `height` onto an element which replaces one
of the same id.

### Checks Used on Their Own

`check_url(value, policy)` (`UrlPolicy`: `link`, `resource`, `image`, `icon`, `local`) for an
address which comes from data before it is written anywhere, `check_declaration(name, value)` for a
CSS declaration and `check_identifier(value)` for a name. They raise `MarkupError` with the rules
above.

### Exported Types

`paive.markup` also exports the types its functions take and return: `Child` (what an element takes
as a child: a node, or a sequence of them), `JsonValue` (the data of `htmx.json_script` and the
details of `trigger=` in `htmx.respond`), `Head` and `Body` (what `htmx.document` takes),
`InlineScript`, `InlineStyle` and `JsonScript` (what `htmx.inline_script`, `htmx.inline_style` and
`htmx.json_script` return), `SwapStyle` (the swap styles listed above), `ScrollTo` (the element a
`Swap` scrolls instead of its target) and `HxAttributes` (the typed dictionary of the `hx_*`
keywords).

## SVG

`svg` of `paive.markup` draws charts and icons on the server as inline SVG, through the same checks
and rendering as the HTML elements. It is a namespace of its own, as `title`, `a` and `style` mean
something else in SVG.

```python
from paive.markup import htmx, svg

BAR = htmx.style(fill="var(--pv-accent)")

chart = htmx.figure(
    svg.svg(
        svg.title("Sales", id="t"),
        svg.rect(x=0, y=0, width=10, height=20, css=BAR),
        view_box=(0, 0, 100, 50),
        role="img",
        aria_labelledby="t",
    )
)
```

- Elements: `svg` (the root), `g`, `path`, `line`, `polyline`, `polygon`, `rect`, `circle`,
    `ellipse`, `text`, `tspan`, `title` and `desc`. Attributes are keywords with the underscores of
    Python, written with the case SVG needs: `view_box` is `viewBox`, `preserve_aspect_ratio` is
    `preserveAspectRatio`, `stroke_width` is `stroke-width`. Every element takes `id`, `class_`,
    `css`, `data`, `role`, `aria_label`, `aria_labelledby`, `aria_describedby`, `aria_hidden`,
    `tabindex`, `fill`, `stroke`, `stroke_width`, `stroke_dasharray`, `stroke_linecap`,
    `stroke_linejoin`, `opacity`, `fill_opacity`, `stroke_opacity`, `transform`, `vector_effect` and
    `shape_rendering`; the rest belongs to the element (`d`, `points`, `x`, `cx`, `r`,
    `text_anchor`...), which the editor shows on the functions
- Numbers are finite (never `bool`, `NaN` or infinity) and written compactly, rounded to three
    decimals: `1.0000000002` is `1`, `2.5006` is `2.501`. The numbers inside the text of `d` and
    `transform` are not rounded: those are checked as text (below). `width` and `height` of `svg`
    and `x`, `y`, `width` and `height` of `rect` also take a percentage as text (`width="100%"`); a
    size or radius below zero is refused
- `view_box` is a tuple of four numbers whose width and height are above zero. `points` is a
    sequence of `(x, y)` pairs, written `x,y x,y`. `d` takes path commands, numbers, commas and
    whitespace only, up to 65536 characters, and starts with a moveto. `stroke_dasharray` is
    `"none"`, text such as `"4 2"` or a sequence of numbers. `preserve_aspect_ratio` follows the SVG
    grammar
- Paints (`fill`, `stroke`) are `none`, `currentColor` or a hex colour (`#rgb`, `#rgba`, `#rrggbb`,
    `#rrggbbaa`). The colours of the design come from `css=` styles, which take every SVG property
    (`htmx.style(fill="var(--pv-accent)", stroke_dasharray="4 2")`). `transform` is text: a list of
    `translate`, `scale`, `rotate`, `matrix`, `skewX` and `skewY` with numbers, each function with
    the count of numbers it takes
- `title` and `desc` take text only, `text` and `tspan` text and `tspan`, shapes nothing; `svg` and
    `g` take `g`, shapes, `text`, `title`, `desc` and comments - no text and no HTML, whatever
    fragments they are given through
- Never offered, as nothing could hold them: `href`, `xlink:href`, `on*` handlers, `style`,
    `foreignObject`, `script`, `use`, `image`, animation, `filter`, `mask`, `clip-path` and every
    `url()` reference - which is why a paint is no free text. Unlike HTML elements, SVG ones take no
    `hx_*` attributes

An `svg` root stands wherever HTML content does. Every other SVG element belongs inside one: outside
it a parser reads `<rect>` as an unknown HTML element, so `render` refuses it - at the top of a
fragment, in an `htmx.div(...)` or in a fragment of one - and a response of `html_response` with it.
Together with what an SVG element holds, checked when it is built, these are the content model
checks of the library: the placement is made when rendering because that is where a fragment ends
up. Shapes are written `<rect ...></rect>`, which parsers read as they read `<rect />` in SVG.

## What Is Refused

Everything below raises `MarkupError` (a call which Python itself refuses, and a class deriving from
`Element` outside the package, raise `TypeError`, see the end of this section), and the type checker
refuses most of it before the code runs.

- Unknown elements and attributes, and attributes the element does not take
- **A repeated id**: a document or fragment in which an `id` occurs twice (inline SVG included; the
    content of a `template` is not part of the page). The message names the id, both elements and
    where they are, with a hint when the id is derived from a field name (`pv-<name>`). Every
    response and each message of an event stream is checked on its own
- **Inline code** other than `inline_script` and `inline_style`: `on*` handlers, `style`, `srcdoc`,
    `hx-on`, filter expressions in `hx-trigger`, and a `script` element with a body - `htmx.script`
    takes `src` only. The policy of `page_policy` would block them anyway. Inline scripts and styles
    are allowed only by the hash of their body, never by `'unsafe-inline'`, and the library refuses
    a body which is empty, longer than 524288 characters, holds a carriage return or the closing tag
    (`</script`, `</style`), and a script which holds `<!--`, and `data` keys which are not valid
    `data-*` attributes
- **Text which htmx runs as code**: anything starting with `js:` or `javascript:`, in any case, in
    selectors, `hx-confirm`, `hx-status` and as the whole value of `hx-vals` and `hx-headers` - text
    inside their JSON is data, which htmx never runs. Also `data-hx-*` attributes, which htmx reads
    as `hx-*`, so `data` keys starting with `hx` or `htmx` are refused
- **JSON read otherwise than written**: the text of `hx-vals`, `hx-headers`, `hx-config` and an
    `htmx-config` meta has to start with `{` - htmx reads anything else, leading whitespace too, as
    `name:value` pairs - and no JSON (those, or a JSON script) may hold `NaN` or an infinity, which
    `JSON.parse` refuses
- **`hx-select-oob`** is read as htmx reads it: selections separated by commas, each a selector
    without a colon (so no pseudo-class) and optionally `:` and a swap style (`#a:outerHTML`).
    **`hx-sync`** is `[selector:]strategy`, the strategy one of `drop`, `abort`, `replace`, `queue`,
    `queue first`, `queue last` and `queue all`. The options of an intersection (`root`,
    `rootMargin`, `threshold`) are refused in `hx-trigger` text for any event but `intersect` and
    `revealed`, as a `Trigger` holds them only in an `Intersection`, and `scrollTarget` and
    `showTarget` in `hx-swap` need `scroll` and `show` in the same swap, as `ScrollTo` does: each
    rule has one owner
- **`hx-config`** takes only the options of `fetch` which are safe per element (`timeout`,
    `credentials`, `cache`, `redirect`, `keepalive`, `priority`, `referrerPolicy`), never the
    request itself. The `timeout` of a request which sends the files of a `ui.drop_zone` or a
    `ui.chat_composer` starts again as it is sent (see [Files](components.md#files)). The htmx
    settings of `HtmxLoading` are a short list of safe ones
- **URLs**, checked per attribute: a relative one passes everywhere. `a href`, `area href` and
    `cite` also take `http`, `https`, `mailto` and `tel`; `action`, `formaction`, `src` of media,
    scripts and frames, `data`, `ping`, `itemid`, `itemtype` and every htmx request attribute take
    `http` and `https`; an image (`img src`, `input src`, `poster`, `srcset`, `imagesrcset`) only
    `https`, as the policy of the pages allows no `http` images; `link href` takes `http` and
    `https`. `javascript:`, protocol-relative URLs, whitespace, control characters and backslashes
    never pass, nor do `data:` URLs except raster images (up to 1,000,000 characters) and the empty
    icon. `base` takes a relative address only. Cross-origin scripts, styles and frames are
    accepted: the library cannot know the origin of the site, and the policy of `page_policy` is
    what limits them
- **Styles** which could leave their declaration or rule: values with braces, semicolons,
    backslashes, `@`, comments, functions which load something (listed in
    [What Is Accepted](frontend.md#what-is-accepted)), unbalanced brackets or quotes, selectors
    outside a closed grammar of states, attributes, descendants, `:not/:is/:where/:has` one level
    deep and a final pseudo-element (of the vendor ones, only the fourteen of a range, a progress
    bar, a meter, the picker of a date input and the button of a search, such as
    `::-webkit-slider-thumb`, `::-moz-progress-bar` and `::-webkit-meter-bar`), and media conditions
    which are not balanced. Also styles which browsers would drop: properties CSS does not have,
    numbers without a unit where one is needed (`width=100`), unquoted attribute values which are
    not identifiers (`[data-x=1]`) and anything after a pseudo-element
- Control characters in text, enumerations outside their values, numbers out of range, and invisible
    characters (bidirectional controls, zero width) in names and addresses. Text itself may hold
    them
- `iframe` needs `sandbox` and takes no content and never both `allow-scripts` and
    `allow-same-origin`, `img` needs `alt`, `script` needs `src` (a script written into the page is
    `inline_script`), `html` needs `lang`
- ARIA used against its rules: `aria-hidden="true"` on what the keyboard can focus (`button`,
    `input` other than `hidden`, `select` and `textarea`, each unless `disabled` whatever its
    `tabindex`; `summary`, `iframe`, `a` and `area` with `href`, `audio` and `video` with
    `controls`, an element which is `contenteditable`, any element with `tabindex` of 0 or more),
    and `aria-label` or `aria-labelledby` on an element whose role prohibits a name - its first
    `role`, or without one its own (implicit) role: `generic` for `b`, `bdi`, `bdo`, `body`, `data`,
    `div`, `i`, `pre`, `q`, `samp`, `small`, `span` and `u`, and `caption`, `code`, `deletion`
    (`del`, `s`), `emphasis` (`em`), `insertion` (`ins`), `paragraph` (`p`), `strong`, `subscript`
    (`sub`) and `superscript` (`sup`). The roles which prohibit a name are `none`, `presentation`,
    `generic`, `caption`, `code`, `deletion`, `emphasis`, `insertion`, `paragraph`, `strong`,
    `subscript` and `superscript` (WAI-ARIA 1.2). Give the element a role which is named
    (`role="group"`, `region`...) or use an element which has one
- Void elements with children, `title`, `textarea` and `option` with anything but text, an empty
    `title`, an `html` whose `lang` is not a language tag (`en`, `pt-BR`), comments and inline code
    holding `</noscript` (a `noscript` holds raw text which that ends), comments which could end
    early, booleans, floats and arbitrary objects as children
- htmx values htmx would misread: `true`/`false` attributes (`hx-boost`, the `aria-*` switches) take
    nothing else - htmx reads any text but `false` as on; `every` takes a whole interval from 100ms
    to 60m, as htmx reads `1.5s` as 1ms; `push:`/`replace:` addresses in `hx-status` hold no commas,
    which would start further settings. A swap flag left `None` is not written, so the htmx config
    decides; `False` is written as `:false`. `:inherited` is offered only for the attributes htmx
    looks up through the parents of an element
- A `srcset` is read as browsers read it: an address runs up to whitespace, so commas inside it
    (`data:` images) are its own; a `(url, descriptor)` pair whose address ends in a comma or holds
    whitespace is refused, as it would be read back differently
- Limits: documents deeper than 128 levels or longer than 8,388,608 characters (8 Mi - a page that
    large should be paginated, see [Serving](frontend.md#serving)), more than 100,000 children in
    one element call (counted per call, not per document), JSON nested more than 64 levels as
    written (in a JSON script, an attribute or the details of `HX-Trigger`; `ui.json_block` and
    `ui.json_editor` have no limit of their own), grammar attributes longer than 2048 characters,
    URLs longer than 8192, lists of tokens or URLs longer than 8192 together, and a `srcset` or
    `imagesrcset` longer than 65536 (eight URLs)
- Headers given to `html_response`, `document_response` or `htmx.respond` which the response sets
    itself (`HX-*`, content type and length, `X-Content-Type-Options`), and any header holding line
    breaks or characters headers cannot carry. `HX-*` headers are written only by `htmx.respond`,
    from its own checked arguments (`navigate`, `retarget`, `reswap`, `reselect`, `trigger`)

Content is not refused, it is shown: text which cannot be written - control characters other than
tab and line breaks, lone surrogates - is replaced with U+FFFD, in children and in the attributes
people read (`title`, `aria-label`, `alt`, `placeholder`, `label`, `value`, `data-*`), because it
comes from data - telemetry, users, stores - and one such character must not fail a whole page. The
data of `hx_vals` and `htmx.json_script` is written as JSON with every character beyond ASCII
escaped, so such text in it does not fail a page either. Names, tokens, addresses, headers (also
those of `hx_headers`) and every other attribute still refuse it.

Raw markup exists only as `htmx.unsafe(...)`. A test fails when any module of paive outside the
markup package uses it. No node is ever made of data: haiway would read a mapping given for a
`State` as its fields, so a mapping (alone or inside a sequence) given where a node or a `Child` is
typed - a field of any `State`, `validate`, `from_mapping`, `from_json` - is refused instead of
becoming an element, a fragment, a comment or raw markup: `validate` and `from_mapping` of a node
raise `MarkupError`, a field typed with one haiway's `ValidationError`, and `from_json` haiway's
`ValueError`. The set of elements is closed: a class deriving from `Element` after the package is
imported raises `TypeError`, as rendering trusts what an element says about itself. Text is read as
the string it is, whatever a subclass of `str` or `int` would make of itself.

Calling a function in a way Python itself refuses - children to a void element, a missing required
argument - raises `TypeError`, not `MarkupError`; so does defining a class which derives from
`Element`.

## How It Works

- Each element is a `State` of its own - `Div`, `A`, `Img`... - holding `attributes` and `children`,
    and knowing its `tag` as a class attribute, which is no field to give. Checks run in `Verifier`s
    on its fields, so building one directly is held to the same rules as going through
    `htmx.div(...)`. Functions report refusals as `MarkupError`, direct construction as haiway's
    `ValidationError` caused by one
- What each element accepts is a `TagSpec`: attribute names with a *kind* that says how a value is
    written and checked - boolean, text, integer, choice, tokens, URL, JSON, and the htmx ones - and
    the keyword of the element function for each, which is the one table of names: `class_` is
    `class`, `hx_get_inherited` is `hx-get:inherited`. A keyword it does not hold is refused
- The attributes of an element are an immutable mapping, so what was checked is what is written. A
    node is `Element | Raw | Fragment | Comment | str | int | None`. Text is escaped with the
    standard library `html.escape` when rendered. `Raw` is not a `str`, so it cannot be mixed into
    text by accident, and the class is not exported: `htmx.unsafe(...)` is the one way to make one
- `render` is iterative with limits on depth and size, and a response is rendered completely before
    it starts, so a page is never half written

### Speed

Depends on the machine and the shape of the page. On a development laptop a `ui.table` of 300 rows
of seven columns (a badge and a button per row) builds in about 9 ms and renders in about 2 ms, and
one of 10,000 rows builds in about 0.3 s and renders in about 0.08 s. A compiled Jinja2 template is
faster, and this is not the fastest way to write HTML - most of the time is spent validating, which
is the point. Each attribute is checked once, when the element is built; `Style` names are computed
once and reused, so using styles costs almost nothing per element. A page is built on the event
loop: a table of 10,000 rows blocks it for the time above, so page long lists with `ui.pagination`
or `ui.load_more`.

## Generation

The 112 HTML elements and `hx-partial`, their attribute `TypedDict`s and runtime tables, and the CSS
properties `htmx.style` accepts are generated, never edited.

1. `tools/html_snapshot.json` is a snapshot of MDN browser-compat-data: which elements, attributes
    and CSS properties exist, which are deprecated, experimental or non standard
1. `tools/html_spec.py` is what the snapshot does not know: the kind of every attribute, written as
    the kind classes of `markup/_kinds.py` themselves - the class which checks and writes the value
    also states its type for the generated functions - the refused elements and attributes, void
    and text elements, required attributes, the ARIA attributes and the htmx ones.
    `tools/css_spec.py` is the same for CSS: the properties which take a number without a unit, and
    corrections of the snapshot
1. `make markup` (in this repository) writes `markup/_spec.py`, `markup/_elements.py` and
    `markup/_css_spec.py` (the CSS properties and the `StyleProperties` keywords of `htmx.style`)
    from them. It stops on an attribute which has no kind yet, and on an element whose function
    would carry the name of a helper of `htmx`
1. `tools/refresh_html_snapshot.mjs` refreshes the snapshot, see the comment in it. Run
    `make markup` afterwards and read the diff

The `svg` namespace is the exception: `markup/_svg.py` and its kinds `markup/_svg_kinds.py` are
written by hand. The snapshot holds no SVG, and a closed, curated subset of thirteen elements needs
no generator. They reuse what the generated tables are made of - the `Kind` classes, `TagSpec`, the
attribute checks, `Element` and `render` - and take the shared attributes (`id`, `class`, `role`,
`aria-label`, `aria-labelledby`, `aria-describedby`, `aria-hidden`, `tabindex`) from the `div` spec,
so those have one definition. The CSS properties of SVG are in the generated `_css_spec.py` already.

Two more files of the library are not hand-written, outside the markup tables.
`src/paive/paive.min.js`, the script every page loads, is generated by `make assets` (esbuild: the
vendored `htmx.min.js`, then `hx-sse.min.js`, then the client script, the modules of `client/`
bundled and minified) and a test fails while it is stale, so run it again after changing `client/`,
`htmx.min.js` or `hx-sse.min.js`. Only the built file is in the package: users of the library need
no Node. `src/paive/base.css` is the opposite, a real source file, linted and formatted by Biome.

A test fails when the generated files are out of date, when an element of the snapshot has no
function, and when an attribute which holds a URL does not have a URL kind. The htmx attributes are
compared with the ones in the vendored `htmx.min.js`, so upgrading htmx shows what changed.

## Testing

- Golden tests of rendering, and of every refusal listed above
- A matrix which holds every attribute of every element to what its kind accepts and refuses. It is
    not random, so a rule which is relaxed or dropped fails it for certain
- Property tests (Hypothesis): any text or attribute value is read back identically by
    `html.parser`, hostile text never adds markup, fuzzed URLs never turn into script URLs, and a
    tree which is built is read back as it was built by html5lib, which follows the standard
- A fuzz of calls with values suited to each attribute, which either fail with a `MarkupError` or
    render markup in which every attribute is one the element takes and every value is one its kind
    accepts
- Hostile and enormous inputs: values which would make a grammar slow, infinite iterables,
    self-referential lists, subclasses of `str` and `int` which lie about themselves
- `tests/typing_checks/markup_typing.py` holds calls which must not type check, each carrying
    `# pyright: ignore[...]`. `reportUnnecessaryTypeIgnoreComment` is an error, so lint fails when
    one of them starts type checking
- Components are rendered with hostile text, which has to stay text (`tests/test_components.py`)

## Out of Scope

- Content model checks of HTML, such as no `a` inside `a` or the structure of tables. SVG has two:
    what its elements hold, and that they stand inside an `svg` root
- MathML, and SVG beyond the subset listed above
- Streaming, async children and context propagation
