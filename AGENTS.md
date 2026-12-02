paive - an opinionated library for server-rendered frontends: pages and fragments written in Python with htmx 4, on [Haiway](https://github.com/miquido/haiway) and Starlette. No templates, styles in code, a hash-based content security policy. A standalone, public project published on PyPI, depending only on haiway and starlette.

## Development Toolchain

- Python: 3.15 or newer (`.python-version`, `requires-python`) - ruff and pyright target 3.15. Haiway's native extension needs the GIL build: `.python-version` is `3.15+gil`, which keeps uv off the free-threaded interpreter
- uv: pinned to 0.13.10 (`[tool.uv] required-version`, `UV_VERSION` in `Makefile`)
- Virtualenv: managed by uv at `./.venv` (`make venv`); run tools through make targets or `uv run`, no activation required
- Dependencies: `haiway` and `starlette` only; development tools are dependency groups (`dev`, `docs`)
- Formatting: Ruff formatter (`make format`), no other formatter
- Linters/Type-checkers: Ruff, Bandit, Pyright (strict). Run via `make lint`
- JavaScript and CSS (`client/*.js`, `src/paive/base.css`, `tools/*.mjs`): Biome in its strictest setup (`biome.json`, pinned in `package.json`), installed with `npm ci` (done by `make venv`); `make format` formats, `make lint` checks. The vendored `htmx.min.js` and the generated `paive.min.js` are excluded. esbuild (pinned in `package.json`) bundles and minifies `client/` for `make assets`; users of the library need no Node or JS tooling, as the built `paive.min.js` is committed and shipped
- Docs: MkDocs Material under `docs/` - `make docs-server`, `make docs`, `make docs-lint`, `make docs-format`. Keep `docs/` in step with the public API; `docs/reference/` is the API reference rendered from the docstrings by mkdocstrings, so public names need numpy-style docstrings
- Tests: pytest, run via `make test` or targeted `pytest tests/test_...::test_...`
- Browser tests: Playwright (`@playwright/test`, Chromium and WebKit) with `@axe-core/playwright`, pinned in `package.json`; specs in `e2e/*.spec.mjs` and `playwright.config.mjs` drive `examples/showcase` (started by the config's `webServer` with the pinned `uvicorn`) and are linted by Biome with the rest. `e2e/fixtures.mjs` fails a test on a page error, a console error or a content security policy violation. The showcase keeps its data in memory: one worker, and a spec asserts only on what it created. Run `make e2e` (after `npx playwright install chromium webkit` once); CI runs it in its own `browser` job

## Rules

- HTML is written only through `paive.markup` (`htmx.div(...)`), never as strings or template files. Never use `htmx.unsafe` outside the library (`tests/test_markup_security.py` enforces it)
- `markup/_spec.py`, `markup/_elements.py`, `markup/_css_spec.py` and `paive.min.js` are generated - never edit them. Change `tools/html_spec.py` / `tools/css_spec.py` (or refresh `tools/html_snapshot.json` as `tools/refresh_html_snapshot.mjs` describes) and run `make markup`. See `docs/markup.md`. `paive.min.js` (htmx, then `hx-sse.min.js`, then the bundled, minified `client/`) is rebuilt by `make assets` after changing `client/`, `htmx.min.js` or `hx-sse.min.js`; a test fails while it is stale
- Annotations use abstract collection types from `collections.abc` (`Mapping`, `Sequence`, `Iterable`, `Set`, `Mutable*` where mutated); never `dict`, `list`, `set`, `frozenset` or variable-length `tuple`. `tests/test_annotations.py` enforces it
- No inline code: scripts and styles are written into a page by `htmx.inline_script` / `htmx.inline_style` and allowed by the hash of their body, never `'unsafe-inline'`
- No application-specific concepts in the library: nothing here knows of modules, shells, permissions, sessions or audit. Anything of that kind belongs to the applications using paive. Never name or link a particular application
- Design tokens are `--pv-*`, generated style classes `pv-<hash>`, events `pv:ready` and `pv:release` (`READY`, `ON_READY`, `RELEASE` in `pages.py`). `TOKENS` in `branding.py` is the only definition of the tokens
- A change of a public name (anything exported by a package, a token, an event, an asset address) breaks applications: record it in `CHANGELOG.md`. The two assets are served as `assets/paive.css` and `assets/paive.js` (`MAIN_CSS`, `MAIN_JS`), versioned by `?v=` and depended on by applications. `paive.css` is always the `@font-face` rules of the bundled fonts, the tokens of `Branding`, `base.css`, every component style and the application's own `Styles`, in this order
- Conventions of the `ui` components (a new or changed component follows them; `tests/test_components.py` checks the exports):
    - Positional parameters are only the primary content (the label, text or title shown, and `*children`); everything else is keyword-only. Long-standing pairs stay positional: `button(label, action)`, `icon_button(icon, label, action)`, `tooltip(label, text)`, `skeleton(lines, label)`, `image(src, alt)`, `table(head, rows)`, `text_diff(old, new)`
    - A component's own id is the keyword `id: str | Target` (required where the component wires itself), checked by the one id rule in `components/_base.py`; a reference to another element is `target` - a text is a CSS selector, a `Target` an element id
    - The level of a heading a component writes is `heading_level` (`ui.heading` keeps `level`); button texts are `<what>_label`; the main address is `endpoint`, others `<what>_endpoint`; durations are seconds as `float`
    - Sizes are one scale with `medium` in the middle (`ButtonSize` is `small`/`medium`, `TextSize` `small`/`medium`/`large`); the muted line under a title is `description`; the controls at the end of a header are `actions: Child`; a destructive look is the `"danger"` variant (`Variant`, `MenuVariant`), never a flag
    - Settings which only make sense together are one type (`Guard`, `ChatStatus`, `ColumnSort`), lists of items are small `State` types (`NavTab`, `Crumb`, `Datum`), never tuples; every type in a public signature is exported
- Applications adjust the look through `Branding` (token overrides) and their own declared `Styles`; the library offers no way to replace its base or component styles. Do not add one
- Fira Sans (400, 500, 600) and Fira Code (400), WOFF2 subsets `latin` and `latin-ext` of `@fontsource` (SIL OFL 1.1), are vendored in `src/paive/fonts/` with the licence text of each family and `fonts.json`, served from `assets/fonts/` and declared by `@font-face` in `paive.css`; never a third-party origin. `tools/fetch_fonts.py` (`make fonts`) fetches them pinned by sha256; a test compares the files with the pins. They are the default of `--pv-font` and `--pv-mono`
- htmx is vendored in `src/paive/htmx.min.js` (with `htmx.LICENSE`) and pinned; upgrading it happens here, see the `htmx` skill. The official `hx-sse` extension (server-sent events) is vendored as `src/paive/hx-sse.min.js`, pinned by sha256 (`tests/test_event_stream.py`) and bundled into `paive.min.js`; it is upgraded together with the core, from the same htmx tag. A test compares the typed htmx attributes with the vendored build

## Project Layout

Code lives under `src/paive/`, tests under `tests/`.

- `markup/` - the low-level HTML and CSS library, which assembles no page: the `htmx` namespace, `Styles`, rendering, URL policy, the hashes of inline code. `_spec.py`, `_elements.py` and `_css_spec.py` are generated; `_svg.py` and `_svg_kinds.py` (the `svg` namespace) are hand-written, not generated
- `branding.py` - `Branding`, the design tokens, `asset_text` (internal); `formatting.py` - number and moment formatting (a datetime without a time zone is UTC); `binding.py` - `bind_form`, `FieldError`, `FormErrors`: form values bound to a haiway `State`
- `components/` - the package of the shared components, public API is the `ui` namespace (`_namespace.py`) plus the types and constants of `__init__.py`; private submodules by area: `_layout`, `_containers`, `_text`, `_icons`, `_buttons`, `_inputs`, `_lists`, `_forms`, `_fields`, `_combobox`, `_feedback`, `_data`, `_diff`, `_markdown`, `_navigation`, `_menus`, `_toasts`, `_overlays`, `_editing`, `_charts`, `_chat`, `_editors`, `_base` (shared types); each declares its own `STYLES`, merged by `__init__.py`
- `serving.py` - page and fragment responses, the content security policy, the main stylesheet and script with their addresses and routes, body reading; `pages.py` - `page`, the page head, htmx configuration, the `READY`/`RELEASE` events, `changed`/`on_changed`
- `base.css` - the base element styles and the page layout; `htmx.min.js` - vendored htmx; `hx-sse.min.js` - its vendored `hx-sse` extension; `paive.min.js` - generated by `make assets` from these and `client/` (htmx, then the extension, then the bundled and minified `client/`), the one script every page loads
- `client/` (outside the package, so the wheel ships only the built `paive.min.js`) - the sources of the page script: ES modules, `index.js` the entry calling the `install()` of each module (`ready`, `busy`, `dialogs`, `forms`, `focus`, `toasts`, `tabs`, `menus`, `load_more`, `selection`, `search`, `combobox`, `slider`, `error_summary`, `json_editor`, `chat`, `editing`, `copy`, `popovers`, `tooltip`, shared helpers in `dom.js` and `anchor.js`), bundled into `paive.min.js` by `make assets`; the order of `index.js` is the order the listeners are registered in. Users of the library need no JS tooling
- `fonts/` - the bundled Fira Sans and Fira Code: vendored WOFF2 subsets, the SIL OFL texts and `fonts.json` (what `paive.css` needs for its `@font-face` rules), written by `tools/fetch_fonts.py`
- `tools/` - the generator of the markup element tables (`make markup`) and its inputs, `docs_examples.py` (the Python blocks of the documentation, for the tests and `make docs-examples`), `build_assets.mjs` (`make assets`), `fetch_fonts.py` (`make fonts`)
- `examples/` - runnable applications, not shipped in the wheel or the sdist, and linted, type-checked and tested like the library: `hello.py` is the quick start of `README.md` verbatim, `showcase/` (`app.py` the routes, `pages.py` and `actions.py` the handlers, `views.py` the shared views, `data.py` the in-memory tasks, `lab.py` the rest of the components) uses every `ui` component at least once - a test fails when a component has no example. See `examples/README.md`
- `docs/` - the documentation; `.claude/skills/htmx/` - the htmx 4 guidance for agents working on paive
- `skills/paive/` - the Agent Skill for projects using paive, and `llms.txt` - the usage guide for LLMs. Both describe the public API: keep them, `README.md` and `docs/` in step with it
- `CHANGELOG.md` - one section per released version; add the entries of a change to the upcoming one
- `config/` - `.env.example` and the `pre-push` hook (`make lint`), both installed by `make venv`

## Make Targets

- `make venv` prepares the environment (uv, `.env`, `npm ci`); `make sync` and `make update` synchronize and update dependencies
- `make format` and `make lint` for Python and JavaScript; `make frontend-format` and `make frontend-lint` for JavaScript only
- `make test` runs the tests with coverage; it also runs the Python blocks of the documentation (`tests/test_docs_examples.py`) and drives the example applications (`tests/test_examples.py`)
- `make e2e` runs the browser tests (needs `npm ci` and `npx playwright install chromium webkit`)
- `make examples` runs the showcase application (`examples/showcase`) with uvicorn on `http://127.0.0.1:8000`, reloading on change; `make docs-examples` checks the Python blocks of the documentation with pyright (basic), each block on its own
- `make markup` regenerates the markup tables from `tools/`; `make assets` rebuilds `src/paive/paive.min.js`; `make fonts` re-fetches the bundled fonts into `src/paive/fonts/`, pinned by version and sha256
- `make docs`, `make docs-server`, `make docs-lint` and `make docs-format` for the documentation and `README.md`
- `make release` lints, tests, builds and publishes by hand; releases normally go through a GitHub release, which runs `.github/workflows/publish.yml` (PyPI trusted publishing) and `docs.yml`. Bump `version` in `pyproject.toml` and the changelog first
