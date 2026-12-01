from collections.abc import Mapping, MutableMapping
from functools import cache
from importlib.resources import files
from typing import Annotated, Any, Final, Literal

from haiway import State, Verifier, Verifying

from paive.markup import MarkupError, check_declaration
from paive.markup._urls import UrlPolicy, check_url

__all__ = (
    "PULSE",
    "SPIN",
    "TOAST_FADE",
    "TOKENS",
    "Branding",
    "Logo",
    "Token",
)

type Token = Literal[
    "--pv-font",
    "--pv-mono",
    "--pv-size",
    "--pv-radius",
    "--pv-gap",
    "--pv-bg",
    "--pv-surface",
    "--pv-surface-2",
    "--pv-border",
    "--pv-border-strong",
    "--pv-text",
    "--pv-muted",
    "--pv-accent",
    "--pv-accent-text",
    "--pv-accent-soft",
    "--pv-ok",
    "--pv-warn",
    "--pv-bad",
    "--pv-chart-1",
    "--pv-chart-2",
    "--pv-chart-3",
    "--pv-chart-4",
    "--pv-chart-5",
    "--pv-chart-6",
    "--pv-shadow",
]

# The design tokens - the single place they are defined. Each one is its light value and, when the
# dark scheme differs, its dark value. The stylesheet, the names `Branding` accepts and the docs
# all follow this table. Names follow the design system wireframes.
TOKENS: Final[Mapping[Token, tuple[str, str | None]]] = {
    # the bundled fonts first - served by `shared_routes()`, fetched only while a token still names
    # them, so a branding overriding these never downloads them
    "--pv-font": ('"Fira Sans", system-ui, -apple-system, "Segoe UI", Roboto, sans-serif', None),
    "--pv-mono": ('"Fira Code", ui-monospace, SFMono-Regular, Menlo, Consolas, monospace', None),
    "--pv-size": ("93.75%", None),
    "--pv-radius": ("6px", None),
    "--pv-gap": ("1rem", None),
    "--pv-bg": ("#f6f7f9", "#13161a"),
    "--pv-surface": ("#ffffff", "#1b1f24"),
    "--pv-surface-2": ("#f0f2f5", "#23282f"),
    "--pv-border": ("#d9dde3", "#343b44"),
    # the boundary of form controls - 3:1 against the surfaces, which the decorative border lacks
    "--pv-border-strong": ("#858e9a", "#6b7480"),
    "--pv-text": ("#1d232b", "#e3e7ec"),
    "--pv-muted": ("#656e7a", "#929ba6"),
    "--pv-accent": ("#2264d7", "#6b9cf0"),
    "--pv-accent-text": ("#ffffff", "#0d1117"),
    "--pv-accent-soft": ("#e5eefc", "#1e2b40"),
    "--pv-ok": ("#1c7d45", "#4cc27f"),
    "--pv-warn": ("#946219", "#e0a84a"),
    "--pv-bad": ("#c53030", "#f06b6b"),
    # the categorical palette of the charts, Okabe-Ito hues (blue, orange, bluish green, reddish
    # purple, vermillion, sky blue / yellow) in an order which alternates dark and light, so
    # neighbours differ in luminance as well as in hue - bars of a stack and slices of a ring stay
    # apart in grayscale. WCAG relative luminance, light: 0.088, 0.257, 0.074, 0.244, 0.071, 0.256;
    # dark: 0.210, 0.510, 0.195, 0.509, 0.216, 0.623 - the ratio of each to the next (the sixth to
    # the first too) is 2.2 to 2.5 in light and 2.1 to 2.6 in dark. Each is 3:1 or more against
    # --pv-surface and --pv-surface-2 (light 3.05 to 8.65, dark 3.47 to 10.6). Charts add a dash
    # pattern and marker shapes besides colour, for the pairs of a similar luminance
    "--pv-chart-1": ("#00588a", "#3d7fd6"),
    "--pv-chart-2": ("#c47a00", "#f2b233"),
    "--pv-chart-3": ("#00574d", "#1c8a6e"),
    "--pv-chart-4": ("#c9669f", "#f2a6d4"),
    "--pv-chart-5": ("#8f2410", "#d9553a"),
    "--pv-chart-6": ("#4b8fcf", "#d9d44a"),
    "--pv-shadow": ("0 1px 2px rgb(0 0 0 / 0.05)", "none"),
}
_NAMES: Final = frozenset(TOKENS)


@cache
def asset_text(package: str, name: str) -> str:
    """Read a text asset shipped within a package.

    Parameters
    ----------
    package : str
        Importable package holding the asset.
    name : str
        File name of the asset.

    Returns
    -------
    str
        Asset content. Cached, so it touches the disk once.
    """
    return files(package).joinpath(name).read_text(encoding="utf-8")


def _verified_variables(value: Mapping[Token, str]) -> Mapping[Token, str]:
    # what is checked is what is kept - a subclass of str could write itself as anything it likes
    checked: MutableMapping[Token, str] = {}
    for name, declared in value.items():
        try:
            written_name, written_value = check_declaration(name, declared)

        except MarkupError as exc:
            raise ValueError(f"Invalid CSS variable {name!r}") from exc

        if written_name not in _NAMES:
            raise ValueError(f"Unknown design token: {name!r}")

        checked[written_name] = written_value

    return checked


def _block(selector: str, values: Mapping[str, str], scheme: str) -> str:
    declarations: str = "".join(f"  {name}: {value};\n" for name, value in values.items())
    return f"{selector} {{\n{declarations}  color-scheme: {scheme};\n}}\n"


# the name of the animation a status toast fades by - defined as keyframes in base.css (styles in
# code cannot hold at-rules), referred to by the style of the toast
TOAST_FADE: Final = "pv-toast-fade"
# the names of the animations of a spinner and of the pulse of a typing indicator or a skeleton -
# keyframes of base.css, held still by the styles under prefers-reduced-motion
SPIN: Final = "pv-spin"
PULSE: Final = "pv-pulse"


def _verified_url(policy: UrlPolicy, what: str, /) -> Verifying[str | None]:
    def verify(value: str | None) -> str | None:
        return None if value is None else check_url(value, policy, what=what)

    return verify


def _verified_alt(value: str) -> str:
    if not value.strip():
        raise ValueError("The alt of a logo cannot be blank - it names the application")

    return value


def _verified_size(what: str, /) -> Verifying[int | None]:
    def verify(value: int | None) -> int | None:
        if value is not None and value <= 0:
            raise ValueError(f"The {what} of a logo must be positive: {value!r}")

        return value

    return verify


class Logo(State):
    """The logo of an application, as ``ui.logo`` shows it.

    Parameters
    ----------
    src : str
        Address of the image for the light scheme - https or relative to the site, as for any
        image of a page (the policy of the pages allows no other).
    alt : str
        The name of the application as assistive technology reads it; required, not blank.
    dark_src : str | None
        Address of the image for the dark scheme. Without it ``src`` is shown in both.
    width : int | None
        Intrinsic width in CSS pixels, so the page reserves the space and does not shift when the
        image loads. Given together with ``height``.
    height : int | None
        Intrinsic height in CSS pixels.
    """

    src: Annotated[str, Verifier(_verified_url("image", "Logo address"))]
    alt: Annotated[str, Verifier(_verified_alt)]
    dark_src: Annotated[str | None, Verifier(_verified_url("image", "Dark logo address"))] = None
    width: Annotated[int | None, Verifier(_verified_size("width"))] = None
    height: Annotated[int | None, Verifier(_verified_size("height"))] = None

    def __init__(self, **values: Any) -> None:
        """Make the logo from its fields, by keyword.

        Raises
        ------
        ValidationError
            When an address is not allowed, ``alt`` is blank, or a size is not positive.
        ValueError
            When only one of ``width`` and ``height`` is given.
        """
        super().__init__(**values)
        # the fields are verified one by one - how they stand to each other is checked here
        if (self.width is None) != (self.height is None):
            raise ValueError("A logo takes both width and height, or neither")


class Branding(State):
    """Branding of the pages.

    Shared by every router serving pages. Only the design tokens of ``TOKENS`` are
    customizable, layout and component styles stay in code.

    Parameters
    ----------
    variables : Mapping[Token, str]
        Overrides of the tokens in every color scheme, e.g. ``{"--pv-accent": "#0a7"}``.
    dark_variables : Mapping[Token, str]
        Overrides of the tokens in the dark scheme only, winning over ``variables``.
    icon : str | None
        Address of the favicon, written as ``<link rel="icon">`` by every page which does not
        give its own (``PageMeta.icon``). No ``type`` is written - browsers read it from the
        response. The address is checked as the icon of a page is.
    logo : Logo | None
        The logo ``ui.logo`` shows; where there is none it shows nothing.
    """

    variables: Annotated[Mapping[Token, str], Verifier(_verified_variables)] = {}
    dark_variables: Annotated[Mapping[Token, str], Verifier(_verified_variables)] = {}
    icon: Annotated[str | None, Verifier(_verified_url("icon", "Icon"))] = None
    logo: Logo | None = None

    def stylesheet(self) -> str:
        """Render the token blocks - the tokens of ``TOKENS`` with the overrides applied.

        Returns
        -------
        str
            The light scheme, followed by the dark one for the system preference and for an
            explicit ``data-theme="dark"``. Derived from the table on every call, never stored.
        """
        light: Mapping[str, str] = {
            name: self.variables.get(name, default) for name, (default, _) in TOKENS.items()
        }
        dark: MutableMapping[str, str] = {}
        for name, (_, dark_default) in TOKENS.items():
            if name in self.dark_variables:
                dark[name] = self.dark_variables[name]

            # a token without a dark value of its own is written in the dark scheme only when given
            # one - the light scheme holds there as well
            elif dark_default is not None:
                dark[name] = self.variables.get(name, dark_default)

        return (
            _block(":root", light, "light")
            + "\n@media (prefers-color-scheme: dark) {\n"
            + _block(':root:not([data-theme="light"])', dark, "dark")
            + "}\n\n"
            + _block(':root[data-theme="dark"]', dark, "dark")
        )
