# Markup - the `htmx` namespace

Everything is imported from `paive.markup`; `htmx` is one class holding the elements and the htmx
helpers. Nodes are immutable `State` values: build them, return them, render them.

```python
from collections.abc import Iterable

from paive.markup import Document, Node, htmx


def row(name: str, active: bool) -> Node:
    return htmx.li(name, class_=active and "on", data={"role": "item"})


def page(names: Iterable[str]) -> Document:
    return htmx.document(
        htmx.head(htmx.meta(charset="utf-8"), htmx.title("Names")),
        htmx.body(htmx.main(htmx.h1("Names"), htmx.ul(*(row(name, False) for name in names)))),
        lang="en",
    )
```

## Elements and attributes

- `htmx.<element>(*children, **attributes)` exists for every current HTML element, with the HTML
    name (`htmx.div`, `htmx.a`, `htmx.input`, `htmx.dialog`). Unknown elements and attributes, and
    attributes an element does not take, raise `MarkupError` (and are type errors).
- **Children** are positional: nodes, text, ints, `None` (skipped) and lists and tuples of them
    (flattened, so a list comprehension works). A generator or iterator is refused (a type error, and
    a `MarkupError` at run time): unpack it, `htmx.ul(*(htmx.li(n) for n in names))`. Mappings,
    sets, booleans, floats and arbitrary objects are refused.
- **Attribute names** are the HTML name with `_` for `-`, and a trailing `_` where Python needs one:
    `class_`, `for_`, `aria_label`, `hx_get`. `data={"role": "x"}` writes `data-role`;
    `hx_status={404: "target:#x"}` writes `hx-status:404`. `data_` is the `data` attribute of
    `object`.
- **Values**: `None` leaves an attribute out, and so does `False` (`class_=active and "on"`,
    `hidden=condition`); `True` writes a boolean attribute bare. Where `False` is a value it stays
    one: `hx_boost=False` is `hx-boost="false"`, `draggable=False` is `draggable="false"`. A list of
    classes skips `None` and `False`. Some attributes take both forms (`hidden=True` or
    `hidden="until-found"`). Numeric fields take numbers:
    `htmx.input(type="number", min=0, max=10)`.
- **htmx attributes** are `hx_get`, `hx_post`, `hx_put`, `hx_patch`, `hx_delete`, `hx_target`,
    `hx_swap`, `hx_trigger`, `hx_include`, `hx_vals`, `hx_headers`, `hx_indicator`, `hx_disable`,
    `hx_confirm`, `hx_push_url`, `hx_replace_url`, `hx_swap_oob`, `hx_config` and more; their values
    are typed (see `htmx.md`). Inheritance is asked for with a suffix: `hx_target_inherited="#out"`
    is `hx-target:inherited`. `htmx.partial(...)` is the `hx-partial` element;
    `htmx.place(target, *children, swap="innerHTML")` is one with its target and swap checked (see
    `htmx.md`). `hx_sse_connect` and `hx_sse_close` are `hx-sse:connect` and `hx-sse:close` (see
    `serving.md`).
- `css=` takes a `Style` or a list of them; each becomes a class after those given in `class_` (see
    `styles.md`). `style=` does not exist.
- `a` and `area` with `target="_blank"` get `rel="noopener"` added - the one rule that writes
    instead of refusing.
- Required attributes: `img` needs `alt`, `html` needs `lang`, `iframe` needs `sandbox` (and never
    both `allow-scripts` and `allow-same-origin`), `script` needs `src`.

## SVG

`from paive.markup import svg` draws charts and icons as inline SVG: `svg.svg(...)` is the root
(`view_box=(0, 0, 100, 50)`, `width`, `height`, `preserve_aspect_ratio`, `focusable`) and stands
wherever HTML does; `g`, `path(d=...)`, `line`, `polyline` and `polygon` (`points=[(x, y), ...]`),
`rect`, `circle`, `ellipse`, `text`, `tspan`, `title` and `desc` belong inside it, and `render`
refuses them anywhere else. Attributes are keywords written as SVG names (`view_box` is `viewBox`,
`stroke_width` is `stroke-width`); every element takes `id`, `class_`, `css`, `data`, `role`,
`aria_label`, `aria_labelledby`, `aria_describedby`, `aria_hidden` (no other `aria_*`), `tabindex`,
`fill`, `stroke`, `stroke_*`, `opacity`, `fill_opacity`, `transform`, `vector_effect` and
`shape_rendering`.

- Numbers are finite and rounded to three decimals (`1.0000000002` is `1`); `width` and `height` of
    `svg` and `rect`, and `x` and `y` of `rect`, also take `"100%"`. `stroke_dasharray` takes
    `"none"`, text such as `"4 2"` or a sequence of numbers.
- `fill`/`stroke` are `none`, `currentColor` or a hex colour; put colours of the design in a style:
    `css=htmx.style(fill="var(--pv-accent)")`. `transform` takes `translate`, `scale`, `rotate`,
    `matrix`, `skewX` and `skewY` only, with the numbers each takes; `d` takes path commands and
    numbers only. Neither is rounded: they are checked as text.
- `title` and `desc` take text only, `text` and `tspan` text and `tspan`, shapes nothing. Never
    offered: `href`, `on*`, `style`, `script`, `use`, `image`, `foreignObject`, animation,
    `filter`/`mask`/`clip-path`.

## Documents, fragments and inline code

- `htmx.document(head, body, lang="en")` is a page with its doctype and adds nothing to what it is
    given: the htmx script and its `htmx-config` meta come from `page_head` of `paive.pages`, which
    `page` uses. `htmx_config=HtmxLoading(config={...})` of `page` and `page_head` adds settings:
    `defaultSwap`, `defaultTimeout`, `defaultSettleDelay`, `defaultFocusScroll`, `history`,
    `implicitInheritance`, `logAll`, `transitions` and nothing else (typed as `HtmxSettings` of
    `paive.pages`); `includeIndicatorCSS` only as `false`. The default is `history="reload"`: Back
    and Forward load the page whole. A refusal is haiway's `ValidationError`.
- `htmx.fragment(*children)` is siblings without a wrapper; `htmx.comment(text)` a comment.
- `htmx.inline_script(code, data=None)` and `htmx.inline_style(css)` write a script or style into
    the page, allowed by the hash of the body. `data` (text values) becomes `data-*` attributes read
    as `document.currentScript.dataset`; keys must be valid `data-*` names and must not start with
    `hx`. A body is refused when empty, over 524288 characters, holding a carriage return or the
    closing tag (`</script`, `</style`), or - for scripts - `<!--`.
- `htmx.json_script(id, data)` passes JSON to the scripts of the page in a script element browsers
    do not run; read it with `JSON.parse(document.getElementById(id).textContent)`.
- `Document.inline_sources()` returns the `'sha256-...'` hashes as
    `InlineSources(scripts=..., styles=...)`; `page_policy(page)` builds the content security policy
    of a rendered `Document` from them (`serving.md`).
- `htmx.unsafe(markup)` returns markup written as it is, the one way to make it (the `Raw` class is
    not exported). It bypasses escaping; do not use it in application code. It is not a `str`, so it
    cannot be mixed into text by accident.

```python
from paive.markup import htmx

script = htmx.inline_script(
    "document.title = document.currentScript.dataset.title;", data={"title": "Names"}
)
sheet = htmx.inline_style("body { margin: 0 }")
```

## Rendering and responses

- `render(node)` returns the markup as `str`. It is iterative with limits on depth (128 levels) and
    size (8 Mi characters) and renders completely before anything is sent.
- `html_response(node, status_code=...)` answers with a fragment (a `Document` is refused, and so is
    a node holding an inline script or style: `MarkupError`, as for `htmx.respond` and
    `fragment_response`), `no-store` with a strict fragment policy, as `htmx.respond` does;
    `document_response(document, policy=...)` is the only way to send a `Document`, with a
    `Content-Security-Policy` made by `policy(document.inline_sources())`. Use `page` (or
    `page_response` for a `Document` of another shape) and `fragment_response` of `paive` instead,
    which add the policy and `no-store`.
- `htmx.respond(node, ...)` renders a fragment and sets the htmx headers:

| Argument   | Header                                                                      | Effect                                                                                                     |
| ---------- | --------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------- |
| `navigate` | `HX-Redirect`, `HX-Location`, `HX-Refresh`, `HX-Push-Url`, `HX-Replace-Url` | `Redirect(url=...)`, `Location(url=...)`, `"refresh"`, `PushUrl(url=...)`, `ReplaceUrl(url=...)`, `"keep"` |
| `retarget` | `HX-Retarget`                                                               | place the response in another element (selector)                                                           |
| `reswap`   | `HX-Reswap`                                                                 | `"outerHTML"` or `htmx.swap(...)`                                                                          |
| `reselect` | `HX-Reselect`                                                               | use a part of the response (selector)                                                                      |
| `trigger`  | `HX-Trigger`                                                                | fire an event: a name, or a mapping with details                                                           |

`navigate` also changes the address of the page: `PushUrl` pushes a new entry, `ReplaceUrl` replaces
the current one (both relative addresses of this site only, never `true` or `false`, checked when
made), `"keep"` sends `HX-Push-Url: false`, which suppresses a push by `hx_push_url` or boosting.
Once given it replaces the `hx_push_url` and `hx_replace_url` of the request. Those take
addresses of this site, relative or root-relative; an absolute URL is refused.

Also `status_code` and `headers`. `headers` never takes `HX-*`, content type or length, or
`X-Content-Type-Options`, or anything with line breaks. `Redirect`, `Location`, `PushUrl`,
`ReplaceUrl`, `Swap`, `Trigger` and `Poll` come from `paive.markup`. It is `no-store` with a policy
which runs nothing, unless `headers` gives `Cache-Control` or `Content-Security-Policy`. `Redirect`
and `Location` take any relative or `http(s)` address, another site included: check an address taken
from the request (`next=`) yourself, or it is an open redirect.

- `htmx.request(request)` reads a Starlette request: `None` when not made by htmx, otherwise an
    `HtmxRequest` with `partial`, `boosted`, `history_restore`, `current_url`, `target` and
    `source`. Use it to answer an htmx request with a fragment and anything else with a page.

```python
from starlette.requests import Request
from starlette.responses import Response

from paive import fragment_response
from paive.markup import Redirect, htmx


async def save(request: Request) -> Response:
    if htmx.request(request) is None:
        return fragment_response(htmx.p("Use the page."), status_code=400)

    return htmx.respond(htmx.p("Saved"), navigate=Redirect(url="done"), trigger="saved")
```

`HxAttributes` (from `paive.markup`) is the typed dictionary of the `hx_*` keywords which every
element takes; `Action(...).attributes()` returns one, to spread into an element
(`htmx.div(**attributes)`) with type checking. It is an `ActionAttributes`, which also holds `data`
when the `Action` has `busy`: merge it with a `data` of your own.

The other exported types: `Child` (a node or a sequence of them, what an element takes as a child),
`JsonValue` (the data of `htmx.json_script` and the details of `trigger=` in `htmx.respond`), `Head`
and `Body` (what `htmx.document` takes), `InlineScript`, `InlineStyle` and `JsonScript` (what
`htmx.inline_script`, `htmx.inline_style` and `htmx.json_script` return), `SwapStyle` (the swap
styles of `htmx.swap` and `reswap=`), `ScrollTo` (the element a `Swap` scrolls instead of its
target) and `Intersection` (the `intersect` or `revealed` event of `htmx.trigger` with the `root`,
`root_margin` and `threshold` of its observer). `paive.components` exports `Method`,
`ButtonSize`, `Tone`, `Variant` and `Heading`, the literal types of the component arguments
(`components.md`).

## What is refused

Everything below raises `MarkupError` (except where a bullet says otherwise), and the type
checker refuses most of it first.

- **Inline code** other than `inline_script`/`inline_style`: `on*` handlers, `style`, `srcdoc`,
    `hx-on`, filter expressions in `hx-trigger`, a `script` with a body.
- **Text htmx runs as code**: anything starting with `js:` or `javascript:` (any case) in selectors,
    `hx-confirm`, `hx-status`, and as the whole value of `hx-vals`/`hx-headers` (text inside their
    JSON is data, never run); `data` keys starting with `hx`.
- **`hx-config`** takes only safe `fetch` options: `timeout`, `credentials`, `cache`, `redirect`,
    `keepalive`, `priority`, `referrerPolicy`.
- **URLs** are checked per attribute and a relative one passes everywhere. `a href`, `area href`
    and `cite` also take `http`, `https`, `mailto` and `tel`; `action`, `formaction`, `src` of
    media, scripts and frames, `data`, `ping`, `itemid`, `itemtype` and every htmx request attribute
    take `http` and `https`; images (`img src`, `input src`, `poster`, `srcset`, `imagesrcset`)
    take `https`; `link href` takes `http` and `https`; `base href` is relative only.
    `javascript:`, protocol-relative URLs (`//host`), whitespace, control characters and backslashes
    never pass; `data:` only as raster images in `img` (up to 1,000,000 characters) and the empty
    icon. `base` takes a relative address only.
- **Styles** that could leave their declaration, see `styles.md`.
- **ARIA against its rules**: `aria-hidden="true"` on a focusable element (`button`, `input` other
    than `hidden`, `select`, `textarea`, each unless `disabled` whatever its `tabindex`; `summary`,
    `iframe`, `a`/`area` with `href`, `audio`/`video` with `controls`, `contenteditable`, `tabindex`
    of 0 or more), and `aria-label`/`aria-labelledby` on an element whose role prohibits a name: its
    first `role` (`none`, `presentation`, `generic`, `caption`, `code`, `deletion`, `emphasis`,
    `insertion`, `paragraph`, `strong`, `subscript`, `superscript`) or, without one, its own (`p`,
    `code`, `em`, `strong`, `del`, `s`, `ins`, `sub`, `sup`, `caption`, and the generic `div`,
    `span`, `b`, `i`, `small`, `pre`, `q`, `samp`, `u`, `bdi`, `bdo`, `data`, `body`).
- **Nodes made of data**: a mapping (or a set) given where a node or a `Child` is typed - never
    read as an element, a fragment or raw markup. `validate` and `from_mapping` of a node raise
    `MarkupError`, a `State` field typed with one haiway's `ValidationError`, and `from_json`
    haiway's `ValueError`.
- **JSON htmx would read otherwise**: the text of `hx-vals`, `hx-headers`, `hx-config` and of
    the `htmx-config` meta starts with `{` (the keywords take a mapping); no JSON holds `NaN` or an
    infinity.
- Void elements with children, `title` and `textarea` with more than text, an empty `title`, an
    `html` whose `lang` is not a language tag (`en`, `pt-BR`), comments or inline code holding
    `</noscript`, comments that could end early, control characters and invisible characters in
    names and addresses.
- htmx values htmx would misread: `true`/`false` attributes (`hx-boost`, `aria-*` switches) take
    nothing else; `every` takes a whole interval from 100ms to 60m (`1.5s` would poll every 1ms);
    `push:`/`replace:` addresses in `hx-status` hold no commas. A swap flag left `None` is not
    written (htmx config decides), `False` is written as `:false`. `:inherited` exists only for
    attributes htmx looks up through parents.
- Documents deeper than 128 levels or longer than 8 Mi characters, more than 100,000 children in one
    call, JSON nested more than 64 levels as written (in a JSON script, an attribute or trigger details;
    `ui.json_block` and `ui.json_editor` have no limit of their own), URLs longer than 8192
    characters.

Text that cannot be written (control characters other than tab and line breaks, lone surrogates) is
not refused but replaced with U+FFFD in children and in the attributes people read (`title`,
`aria-label`, `alt`, `placeholder`, `label`, `value`, `data-*`), so one bad character in data does
not fail a page. Calling a function in a way Python itself refuses (children to a void element, a
missing argument) raises `TypeError`.

## URL checks on your own

`check_url(value, policy)` returns the URL or raises `MarkupError`; `policy` is a `UrlPolicy`:
`"link"` (pages, mail, phone), `"resource"` (http(s) and relative), `"image"` (https and relative,
and raster `data:` images), `"icon"` (resource and `data:,`), `"local"` (relative only). Use it for
an address that comes from data before it goes anywhere other than a markup attribute (a redirect
target read from a query, a stored link). `check_declaration(name, value)` checks a CSS declaration
and `check_identifier(value)` a name.

```python
from paive.markup import MarkupError, check_url


def safe_next(address: str) -> str:
    try:
        return check_url(address, "local", what="next")
    except MarkupError:
        return "/"
```
