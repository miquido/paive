# Styles and branding

CSS is written in Python next to the markup it styles. The content security policy allows no inline
styles, so the application's own styles are declared once in `Styles` state and served at the end of
the one stylesheet every page links (`assets/paive.css`), after the library's.

**Customizing the look.** Only two ways exist: `Branding` (token overrides, light and dark) and the
application's own `Styles` (class rules appended after the library's, applied with `css=` on its
elements). The library offers no way to replace its base or component styles, and pages have no
stylesheet parameter.

```python
from paive.markup import Style, htmx

CARD: Style = htmx.style(
    padding="1rem",
    background="var(--pv-surface)",
    border="1px solid var(--pv-border)",
    when={":hover": {"box-shadow": "var(--pv-shadow)"}, " > :last-child": {"margin-bottom": 0}},
    media={"(max-width: 900px)": {"padding": "0.5rem"}},
)

view = htmx.div("...", css=CARD)
```

## `htmx.style`

`htmx.style(declarations=None, /, *, when=None, media=None, **properties)` returns a `Style`.

- **Properties** are keywords with `_` for `-` (`border_radius`, `z_index`; a trailing `_` for a
    Python keyword, `continue_`). The type checker knows every standard, non-deprecated CSS
    property; typos (`colour`), deprecated and non-standard ones, and uppercase raise `MarkupError`.
- `declarations` (the positional mapping) takes what is not a valid keyword, such as custom
    properties `{"--gap": "2rem"}`. The mappings of `declarations`, `when` and `media` use names as
    CSS writes them (`"box-shadow"`). A property given both in `declarations` and as a keyword, or
    by two keywords which CSS writes the same (`font_size`, `font_size_`), raises `MarkupError`.
- `when` maps what follows the class in the selector to declarations; `media` maps a media condition
    to declarations.
- **Numbers** are accepted only for unitless properties (`opacity`, `z_index`, `line_height`,
    `font_weight`, `flex_grow`, `order`...), custom properties and `0`: `width="100px"`, never
    `width=100`. `NaN`, infinities and booleans are refused.
- **Values** are any text: keywords, lengths, `var(--pv-accent)`, `calc(...)`, colors, quoted
    strings, up to 512 characters. Refused: braces, `;`, backslashes, `@`, `<`, `>`, comments, the
    functions `url()`, `image()`, `image-set()`, `expression()`, `src()` and `element()`, unbalanced
    brackets or quotes. So there are no background images in styles and no `@font-face`,
    `@keyframes` or other at-rules.
- **`when` keys**: states (`:hover`, `:focus-visible`, `:nth-child(2n+1)`), attributes
    (`[disabled]`, `[type=checkbox]`, `[aria-expanded="true"]`; an unquoted value must be an
    identifier, so `[data-x=1]` is refused), descendants whose key starts with a space (`" p"`,
    `" > li"`, `" + li"`, `" ~ p"`), `:not()`, `:is()`, `:where()` and `:has(> img)` one level deep,
    and a final pseudo-element (`::before`, `::backdrop`) with nothing after it. Classes and ids are
    refused. At most 200 characters.
- **`media` keys**: `(max-width: 600px)`, `(prefers-color-scheme: dark)`, `print`; not empty, no
    braces, `;`, `@`, quotes or the functions above. At most 200 characters.
- Limits: 128 declarations in a rule, 32 rules in a style.

A `Style` is a plain value named by a hash of its content (`pv-<hash>`): equal styles are one rule,
so a style may be a module constant and there is no registry. `style.name` is the class and
`style.css` the CSS. Built by hand,
`Style(rules=[Rule(declarations=(("color", "red"),), suffix=":hover")])` is held to the same checks;
use `htmx.style` unless you need that.

## Using styles on elements

`css=` takes one `Style`, a list of them, or `None`/`False` for none; each becomes a class, written
after the classes given by hand, repeats dropped. A list holds only styles, so an optional variant
is chosen before the list is built:

```python
from paive import Node
from paive.markup import htmx

BASE = htmx.style(padding="0.25rem 0.5rem", border_radius="var(--pv-radius)")
DANGER = htmx.style(color="var(--pv-bad)", border="1px solid var(--pv-bad)")


def tag(text: str, danger: bool) -> Node:
    return htmx.span(text, css=[BASE, DANGER] if danger else BASE)
```

Keep variants as separate small styles listed after the base one, as the components do.

## Declaring: `Styles`

```python
from paive import Branding, LightDark
from paive.markup import Styles, htmx

CARD = htmx.style(padding="1rem")  # the application's own styles
DANGER = htmx.style(color="var(--pv-bad)")

STYLES = Styles.of(CARD, [DANGER])
BRANDING = Branding(variables={"--pv-accent": LightDark(light="#007652", dark="#3dc9a0")})
```

- `Styles.of(style, [more, styles], generator)` declares styles one by one or in groups; equal
    styles are declared once, where the first stands (also in `Styles(styles=...)`).
    `.merged(*others)` combines sets. `styles.stylesheet()` is the CSS.
- `Styles` is `State` in the context, and optional: without it the stylesheet holds only the
    library's. `shared_routes()` serves it as the last part of `assets/paive.css` (after the tokens,
    `base.css` and the styles of the components); pages link that with `main_css_src(base)` (`page`
    does), whose address carries a hash of the content so a changed stylesheet is fetched anew.
- **A style of the application that is not declared is missing from the page**, silently. Declare
    only your own: the styles of `paive.components` are always in the stylesheet, so its `STYLES`
    needs no declaring. A set of views of yours may expose its styles as a `STYLES` constant for the
    application to merge.
- Only one `Styles` is in effect in a scope: the nearest one wins, it does not accumulate. Merge
    into one value and provide that.

## How styles combine

- The cascade follows the **order of declaration** in `Styles`, never the order of `css=[...]`. When
    two styles set the same property, the one declared later wins, also when styles are merged.
- `when` rules are more specific than the base rule (`.pv-x:hover` over `.pv-x`), so states win over
    the base of any style.
- A `media` rule is as specific as a base rule and comes right after its own style: it wins over its
    own base, but not over the base of a style declared after it. Declare overrides that must win
    later, or put them in the same style.

## `Branding` and the design tokens

`Branding` is `State`, provided to the context. It overrides the tokens; the base and component
styles are not customizable.

```python
from paive import Branding, LightDark

BRANDING = Branding(
    variables={
        "--pv-radius": "4px",  # every scheme
        "--pv-accent": LightDark(light="#007652", dark="#3dc9a0"),  # one value per scheme
    }
)
css = BRANDING.stylesheet()
```

| Field       | Meaning                                                                      |
| ----------- | ---------------------------------------------------------------------------- |
| `variables` | Overrides of tokens: a text for every scheme, or a `LightDark(light=, dark=)` |
| `icon`      | Address of the favicon, for pages which give no `PageMeta.icon`              |
| `logo`      | A `Logo(src=, alt=, dark_src=None, size=None)` for `ui.logo`                 |

- An unknown token name or an invalid value raises haiway's `ValidationError` when the value is
    made.
- `icon` is written as `<link rel="icon">` (no `type`) by every page without its own
    `PageMeta.icon`, which wins; with neither the empty icon stays. `Logo.alt` (the application's
    name) is required and not blank, `size=(width, height)` has both and positive, addresses are
    https or relative. Serve the files with `static_route`, link with `static_version`, absolute
    below `mount_base(request)` - known per request, so build the `Branding` there with
    `ctx.state(Branding).updating(icon=, logo=)` inside `ctx.updating(...)`. Neither changes
    `assets/paive.css`.
- `shared_routes()` serves `Branding.stylesheet()` in `assets/paive.css`, after the `@font-face`
    rules of the bundled fonts and before `base.css`, the component styles and your `Styles`: the
    light scheme, the dark one for `prefers-color-scheme: dark` and for `data-theme="dark"`
    (`page(theme="dark")` sets it on `html` to force dark, `page(theme="light")` forces light).
- `LightDark` needs both values, each checked as CSS, and may be given for any token. The colors
    and `--pv-shadow` have a dark value of their own, written in the dark scheme either way (the
    override's, or else the default). `--pv-font`, `--pv-mono`, `--pv-size`, `--pv-radius` and
    `--pv-gap` are written there only when a `LightDark` gives them a dark value; the light value
    holds otherwise.
- When you override `--pv-accent` or any other colour, give it as a `LightDark` and keep a contrast
    of at least 4.5:1 between text and its background in both schemes.

| Token                                                 | Use                               | Light                                                            | Dark                                                             |
| ----------------------------------------------------- | --------------------------------- | ---------------------------------------------------------------- | ---------------------------------------------------------------- |
| `--pv-font`, `--pv-mono`                              | text and monospace font stacks    | the stacks below                                                 | same                                                             |
| `--pv-size`                                           | base font size                    | `93.75%`                                                         | same                                                             |
| `--pv-radius`                                         | corner radius                     | `6px`                                                            | same                                                             |
| `--pv-gap`                                            | standard spacing                  | `1rem`                                                           | same                                                             |
| `--pv-bg`, `--pv-surface`, `--pv-surface-2`           | page, card and secondary surfaces | `#f6f7f9`, `#ffffff`, `#f0f2f5`                                  | `#13161a`, `#1b1f24`, `#23282f`                                  |
| `--pv-border`                                         | borders                           | `#d9dde3`                                                        | `#343b44`                                                        |
| `--pv-border-strong`                                  | boundary of form controls (3:1)   | `#808996`                                                        | `#6b7480`                                                        |
| `--pv-text`, `--pv-muted`                             | text and secondary text           | `#1d232b`, `#5f6874`                                             | `#e3e7ec`, `#929ba6`                                             |
| `--pv-accent`, `--pv-accent-text`, `--pv-accent-soft` | accent, text on it, soft accent   | `#2264d7`, `#ffffff`, `#e5eefc`                                  | `#6b9cf0`, `#0d1117`, `#1e2b40`                                  |
| `--pv-ok`, `--pv-warn`, `--pv-bad`                    | status colors                     | `#1b7a44`, `#915f18`, `#c53030`                                  | `#4cc27f`, `#e0a84a`, `#f06b6b`                                  |
| `--pv-shadow`                                         | elevation                         | `0 1px 2px rgb(0 0 0 / 0.05)`                                    | `none`                                                           |
| `--pv-chart-1` to `--pv-chart-6`                      | categorical palette of the charts | `#00588a`, `#c47a00`, `#00574d`, `#c9669f`, `#8f2410`, `#4b8fcf` | `#3d7fd6`, `#f2b233`, `#1c8a6e`, `#f2a6d4`, `#d9553a`, `#d9d44a` |

`--pv-font` is `"Fira Sans", system-ui, -apple-system, "Segoe UI", Roboto, sans-serif` and
`--pv-mono` is `"Fira Code", ui-monospace, SFMono-Regular, Menlo, Consolas, monospace`.

Use the tokens in your own styles (`color="var(--pv-text)"`, `gap="var(--pv-gap)"`) so they follow
the brand and the color scheme. The animations are the at-rules of `base.css`: the `@keyframes`
named `TOAST_FADE` (`pv-toast-fade`), `SPIN` (`pv-spin`) and `PULSE` (`pv-pulse`); only `SPIN` and
`PULSE` stand still for `prefers-reduced-motion`.

To read the text of a stylesheet or script packaged with the application for `htmx.inline_style` and
`htmx.inline_script`, use `importlib.resources`:
`files("myapp").joinpath("page.css").read_text(encoding="utf-8")`.
