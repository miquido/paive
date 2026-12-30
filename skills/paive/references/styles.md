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

`htmx.style(declarations=None, /, *, when=None, media=None, starting=None, **properties)` returns a `Style`.
`starting` (keys as `when`, `""` for the class itself) gives the values a newly shown element
starts its transitions from (`@starting-style`, written last): with a `transition` it fades in
when added or opened. Closing a dialog or popover animates in Chromium only (`allow-discrete`).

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
    and a final pseudo-element (`::before`, `::backdrop`) with nothing after it; of the vendor
    pseudo-elements only those of a range, a progress bar, a meter, a date input and a search (`::-webkit-slider-thumb`,
    `::-webkit-slider-runnable-track`, `::-moz-range-thumb`, `::-moz-range-track`,
    `::-moz-range-progress`, `::-webkit-progress-bar`, `::-webkit-progress-value`,
    `::-moz-progress-bar`, `::-webkit-meter-bar`, `::-webkit-meter-optimum-value`,
    `::-webkit-meter-suboptimum-value`, `::-webkit-meter-even-less-good-value`,
    `::-webkit-calendar-picker-indicator`, `::-webkit-search-cancel-button`). Classes and ids are refused. At most 200 characters.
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
BRANDING = Branding(
    variables={
        "--pv-accent": "#15803d",
        "--pv-accent-hover": "#166534",
        "--pv-accent-fg": LightDark(light="#166534", dark="#4ade80"),
        "--pv-accent-soft": LightDark(light="#dcfce7", dark="rgb(21 128 61 / 0.2)"),
        "--pv-focus": LightDark(light="#166534", dark="#4ade80"),
    }
)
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
        # the accent: the fill and its hover, the accent as a text and a mark, its tint and the
        # focus ring
        "--pv-accent": "#15803d",
        "--pv-accent-hover": "#166534",
        "--pv-accent-fg": LightDark(light="#166534", dark="#4ade80"),  # one value per scheme
        "--pv-accent-soft": LightDark(light="#dcfce7", dark="rgb(21 128 61 / 0.2)"),
        "--pv-focus": LightDark(light="#166534", dark="#4ade80"),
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
    have a dark value of their own, written in the dark scheme either way (the override's, or else
    the default). `--pv-font`, `--pv-mono`, `--pv-size`, the radii, `--pv-gap`, `--pv-shadow`
    and the motion tokens are written there only when a `LightDark` gives them a dark value;
    the light value holds otherwise.
- The accent is a fill, `--pv-accent` (the primary button, the skip link, a done step) with `--pv-accent-text` on
    it and `--pv-accent-hover` under the pointer; `--pv-accent-fg` is the accent as a text or a link,
    and `--pv-accent-soft` the tint of a selected or current item and of a
    date range band. The keyboard focus ring is `--pv-focus`, not the accent: override it with
    the accent, or the ring stays purple. Override the accent tokens together (and `--pv-accent-text` when white is not readable on the fill): `--pv-accent`
    alone changes only the primary button, the other fills above and the light marks, and leaves the
    links in the default accent. The marks (a ticked box, a switch, a slider, the bar of a progress, the line
    under the selected tab, the bar of the current row of a list) are `--pv-accent` in the light scheme and
    `--pv-accent-fg` in the dark one.
- Roles beyond the names: `--pv-surface-2` is for fields, the segmented track and tonal groups, and
    in the dark scheme the ground of code, JSON, values to copy, the details of a waterfall row, the
    canvas of a graph with a viewport and the folds of `ui.text_diff` (`--pv-bg` in the light one);
    `--pv-text-tertiary` for helpers on white, not on grey fills; `--pv-fill`, `--pv-fill-hover` and
    `--pv-fill-pressed` are the secondary button at rest, under the pointer and pressed,
    `--pv-fill-ghost-hover` and `--pv-fill-ghost-pressed` the ghost button (no fill at rest),
    `--pv-fill-disabled` every disabled button with a fill (translucent, over the page or the
    surface); `--pv-focus` the ring of every control (2px, 2px gap) and the focus bar of fields,
    `--pv-focus-danger` the ring of a destructive button and the error bar of a field, `--pv-bad-fill` its fill with
    `--pv-accent-text` on it; `--pv-avatar` on `--pv-avatar-soft` the blue avatar.
- Motion: `--pv-duration-fast` (a state changing colour), `--pv-duration` (something appearing or
    leaving) and `--pv-duration-slow` (larger moves) in seconds, and the easings `--pv-ease` (also the fades of `update`),
    `--pv-ease-enter` (what appears) and `--pv-ease-exit` (what leaves). Under
    `prefers-reduced-motion: reduce` every duration is `0s`: one block, written after the tokens,
    which an override does not undo. Turn off the motion of the components (state colours, overlay
    fades, the toast entrance, the side column width, the busy dim, the htmx indicator) with
    `Branding(variables={"--pv-duration-fast": "0s", "--pv-duration": "0s", "--pv-duration-slow": "0s"})`.
    It does not turn off the fades of `update` (their time is `transition=` or `Motion`; leave them
    unset), the loaders (they keep moving under reduced motion by their own rule, the skeleton aside, which does not pulse) nor the 8 s fade
    out of a status toast (a timer: it steps instead of fading under reduced motion).
- The contrast promise, in both schemes: 4.5:1 for `--pv-text`, `--pv-muted` and `--pv-accent-fg`
    on `--pv-bg`, `--pv-surface`, `--pv-surface-2` and `--pv-accent-soft`; `--pv-text-tertiary` on
    `--pv-surface` only (use `--pv-muted` for helper text elsewhere); `--pv-accent-text` on
    `--pv-accent` and `--pv-bad-fill`; `--pv-avatar` on `--pv-avatar-soft`; `--pv-text` on
    `--pv-fill`, `--pv-fill-hover` and `--pv-fill-pressed`; `--pv-ok`, `--pv-warn`, `--pv-bad` on
    `--pv-surface`, `--pv-bg` and their own soft token; `--pv-ok-soft-text` (the text of a success) and
    `--pv-bad-soft-text` (of an error) on the same grounds as `--pv-text` and their own soft token, the second on
    `--pv-bad-soft-hover` too, `--pv-bad-soft-text-pressed` on `--pv-bad-soft-pressed`. 3:1 for `--pv-border-strong`, `--pv-icon`,
    `--pv-focus` and `--pv-focus-danger` on `--pv-bg`, `--pv-surface` and `--pv-surface-2`, and for
    `--pv-accent` in the light scheme (the marks). Nothing else is promised (a tone colour on `--pv-surface-2` may be below
    4.5:1; the borderless field box, `--pv-surface-2`, is 1.08:1 to 1.32:1 against the page and the
    card, an accepted gap, and the skeleton bars are decoration). Keep these pairs when you override a colour; a colour readable only in one scheme is a
    `LightDark`.

| Token                                                               | Use                                                    | Light                                                            | Dark                                                             |
| ------------------------------------------------------------------- | ------------------------------------------------------ | ---------------------------------------------------------------- | ---------------------------------------------------------------- |
| `--pv-font`, `--pv-mono`                                            | text and monospace font stacks                         | the stacks below                                                 | same                                                             |
| `--pv-size`                                                         | base font size (1rem; the page text is `0.875rem`)     | `100%`                                                           | same                                                             |
| `--pv-radius`, `--pv-radius-lg`                                     | corner radius of controls, and the one for larger boxes (dialog, drop zone) | `6px`, `12px`                                              | same                                                             |
| `--pv-radius-sm`, `--pv-radius-md`, `--pv-radius-full`              | small parts (menu items, tags, chips); panels (popovers, menus, messages, cards); pills (badges, switch tracks) | `4px`, `8px`, `999px`      | same                                                             |
| `--pv-gap`                                                          | standard spacing                                       | `1rem`                                                           | same                                                             |
| `--pv-bg`, `--pv-surface`, `--pv-surface-2`                         | page, card; fields, track, groups, dark code panels    | `#f7f7f7`, `#ffffff`, `#eeeeee`                                  | `#090909`, `#171717`, `#262626`                                  |
| `--pv-border`                                                       | borders                                                | `#e2e2e2`                                                        | `#404040`                                                        |
| `--pv-border-strong`                                                | boundary of form controls (3:1)                        | `#737373`                                                        | `#737373`                                                        |
| `--pv-fill`, `--pv-fill-hover`, `--pv-fill-pressed`                 | secondary button: rest, hover, pressed                 | `rgb(9 9 9 / 0.08)`, `rgb(9 9 9 / 0.12)`, `rgb(9 9 9 / 0.18)`    | `rgb(255 255 255 / 0.1)`, `rgb(255 255 255 / 0.15)`, `rgb(255 255 255 / 0.22)` |
| `--pv-fill-ghost-hover`, `--pv-fill-ghost-pressed`                  | ghost button: hover, pressed                           | `rgb(9 9 9 / 0.04)`, `rgb(9 9 9 / 0.1)`                          | `rgb(255 255 255 / 0.05)`, `rgb(255 255 255 / 0.12)`             |
| `--pv-fill-disabled`                                                | fill of a disabled button                              | `rgb(9 9 9 / 0.05)`                                              | `rgb(255 255 255 / 0.07)`                                        |
| `--pv-fill-subtle`                                                  | recessed area: read-only field, stat, editor gutter, drop zone at rest (translucent) | `rgb(9 9 9 / 0.04)`                                | `rgb(255 255 255 / 0.06)`                                        |
| `--pv-backdrop`                                                     | backdrop behind a modal dialog, a sheet and the side drawer | `rgb(0 0 0 / 0.45)`                                         | `rgb(0 0 0 / 0.65)`                                              |
| `--pv-focus`, `--pv-focus-danger`                                   | focus ring and bar (3:1); destructive ring, error bar   | `#461db8`, `#9b2219`                                             | `#a498fe`, `#fa796f`                                             |
| `--pv-text`, `--pv-muted`                                           | text and secondary text                                | `#090909`, `#525252`                                             | `#ffffff`, `#c6c6c6`                                             |
| `--pv-text-tertiary`, `--pv-text-disabled`                          | helpers on white, not on grey fills; a disabled text              | `#737373`, `#a3a3a3`                                             | `#a3a3a3`, `#525252`                                             |
| `--pv-icon`                                                         | icons (3:1)                                            | `#525252`                                                        | `#a3a3a3`                                                        |
| `--pv-accent`, `--pv-accent-hover`, `--pv-accent-text`              | accent fill, under the pointer, text on it             | `#5524df`, `#461db8`, `#ffffff`                                  | `#5524df`, `#461db8`, `#ffffff`                                  |
| `--pv-accent-fg`, `--pv-accent-soft`                                | accent text, links, dark marks; selected tint, dates   | `#461db8`, `#ecebff`                                             | `#a498fe`, `rgb(85 36 223 / 0.2)`                                |
| `--pv-ok`, `--pv-warn`, `--pv-bad`                                  | status colors                                          | `#17803d`, `#9d530f`, `#bb251a`                                  | `#17a34a`, `#ffbf38`, `#fa796f`                                  |
| `--pv-ok-soft`, `--pv-warn-soft`, `--pv-bad-soft`                   | status tints                                           | `#dcfce7`, `#fff7d4`, `#fef3f2`                                  | `#052e16`, `#442106`, `#460d09`                                  |
| `--pv-ok-soft-text`                                                 | text of a success                                      | `#166534`                                                        | `#bbf7d0`                                                        |
| `--pv-bad-soft-hover`, `--pv-bad-soft-pressed`                      | subtle-danger button fill under the pointer, pressed   | `#fee4e2`, `#ffcdc9`                                             | `#80231c`, `#9b2219`                                             |
| `--pv-bad-soft-text`, `--pv-bad-soft-text-pressed`                  | text of an error or a subtle-danger button, pressed    | `#9b2219`, `#80231c`                                             | `#ffcdc9`, `#fee4e2`                                             |
| `--pv-bad-fill`                                                     | fill of a destructive button                           | `#bb251a`                                                        | `#bb251a`                                                        |
| `--pv-avatar`, `--pv-avatar-soft`                                   | text and background of the blue avatar                 | `#0c66cc`, `#ebf4ff`                                             | `#cce4ff`, `#00438f`                                             |
| `--pv-message-own`                                                  | bubble of an own (outgoing) chat message               | `#ecebff`                                                        | `rgb(85 36 223 / 0.3)`                                           |
| `--pv-shadow`                                                       | elevation                                              | `none`                                                           | same                                                             |
| `--pv-duration-fast`                                                | duration of a state changing colour: hover, press, selection | `0.1s`                                                     | same                                                             |
| `--pv-duration`                                                     | duration of something appearing or leaving: overlay, menu, toast, busy area dimming | `0.33s`                                             | same                                                             |
| `--pv-duration-slow`                                                | duration of larger moves: side column width, a sheet   | `0.5s`                                                           | same                                                             |
| `--pv-ease`                                                         | easing of state changes and moves                      | `ease-in-out`                                                    | same                                                             |
| `--pv-ease-enter`                                                   | easing of what appears (decelerating)                  | `cubic-bezier(0, 0, 0.38, 0.9)`                                  | same                                                             |
| `--pv-ease-exit`                                                    | easing of what leaves (accelerating)                   | `cubic-bezier(0.2, 0, 1, 0.9)`                                   | same                                                             |
| `--pv-chart-1` to `--pv-chart-6`                                    | categorical palette of the charts                      | `#5524df`, `#f79009`, `#0c66cc`, `#a498fe`, `#166534`, `#4da0ff` | `#8469fb`, `#f79009`, `#0c66cc`, `#a498fe`, `#17a34a`, `#4da0ff` |

`--pv-font` is `"Fira Sans", system-ui, -apple-system, "Segoe UI", Roboto, sans-serif` and
`--pv-mono` is `"Fira Code", ui-monospace, SFMono-Regular, Menlo, Consolas, monospace`.

Use the tokens in your own styles (`color="var(--pv-text)"`, `gap="var(--pv-gap)"`) so they follow
the brand and the color scheme. The animations are the at-rules of `base.css`: the `@keyframes`
named `TOAST_FADE` (`pv-toast-fade`), `ENTER` (`pv-enter`), `SPIN` (`pv-spin`) and `PULSE` (`pv-pulse`); `SPIN` and
`PULSE` keep running under `prefers-reduced-motion` (but for the blocks of a skeleton), `ENTER` runs over `--pv-duration` (`0s` then) and
`TOAST_FADE` steps instead of fading.

To read the text of a stylesheet or script packaged with the application for `htmx.inline_style` and
`htmx.inline_script`, use `importlib.resources`:
`files("myapp").joinpath("page.css").read_text(encoding="utf-8")`.
