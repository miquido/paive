from collections.abc import Mapping, MutableMapping, Sequence
from functools import cache
from importlib.resources import files
from typing import Annotated, Final, Literal

from haiway import Default, State, Verifier

from paive._hooks import ENTER, PULSE, SPIN, TOAST_FADE
from paive._verifiers import verified_url
from paive.markup import MarkupError, check_declaration
from paive.texts import is_blank

__all__ = (
    "ENTER",
    "PULSE",
    "SPIN",
    "TOAST_FADE",
    "TOKENS",
    "Branding",
    "LightDark",
    "Logo",
    "Token",
)

type Token = Literal[
    "--pv-font",
    "--pv-mono",
    "--pv-size",
    "--pv-radius",
    "--pv-radius-sm",
    "--pv-radius-md",
    "--pv-radius-lg",
    "--pv-radius-full",
    "--pv-gap",
    "--pv-bg",
    "--pv-surface",
    "--pv-surface-2",
    "--pv-border",
    "--pv-border-strong",
    "--pv-fill",
    "--pv-fill-hover",
    "--pv-fill-pressed",
    "--pv-fill-ghost-hover",
    "--pv-fill-ghost-pressed",
    "--pv-fill-disabled",
    "--pv-fill-subtle",
    "--pv-backdrop",
    "--pv-focus",
    "--pv-focus-danger",
    "--pv-text",
    "--pv-muted",
    "--pv-text-tertiary",
    "--pv-text-disabled",
    "--pv-icon",
    "--pv-accent",
    "--pv-accent-hover",
    "--pv-accent-text",
    "--pv-accent-fg",
    "--pv-accent-soft",
    "--pv-ok",
    "--pv-ok-soft",
    "--pv-ok-soft-text",
    "--pv-warn",
    "--pv-warn-soft",
    "--pv-bad",
    "--pv-bad-soft",
    "--pv-bad-soft-hover",
    "--pv-bad-soft-pressed",
    "--pv-bad-soft-text",
    "--pv-bad-soft-text-pressed",
    "--pv-bad-fill",
    "--pv-avatar",
    "--pv-avatar-soft",
    "--pv-message-own",
    "--pv-chart-1",
    "--pv-chart-2",
    "--pv-chart-3",
    "--pv-chart-4",
    "--pv-chart-5",
    "--pv-chart-6",
    "--pv-shadow",
    "--pv-duration-fast",
    "--pv-duration",
    "--pv-duration-slow",
    "--pv-ease",
    "--pv-ease-enter",
    "--pv-ease-exit",
]

# The design tokens - the single place they are defined. Each one is its light value and, when the
# dark scheme differs, its dark value. The stylesheet, the names `Branding` accepts and the docs
# all follow this table. Names follow the design system wireframes.
TOKENS: Final[Mapping[Token, tuple[str, str | None]]] = {
    # the bundled fonts first - served by `shared_routes()`, fetched only while a token still names
    # them, so a branding overriding these never downloads them
    "--pv-font": ('"Fira Sans", system-ui, -apple-system, "Segoe UI", Roboto, sans-serif', None),
    "--pv-mono": ('"Fira Code", ui-monospace, SFMono-Regular, Menlo, Consolas, monospace', None),
    # the font size of the root, the size of 1rem: the one the reader chose in the browser
    "--pv-size": ("100%", None),
    # the corner scale: --pv-radius is for controls, --pv-radius-sm for small parts (menu items,
    # tags, chips, small buttons inside controls), --pv-radius-md for panels (popovers, menus,
    # messages, cards inside content), --pv-radius-lg for the larger boxes (a dialog, a drop zone)
    # and --pv-radius-full for pills (badges, switch tracks)
    "--pv-radius": ("6px", None),
    "--pv-radius-sm": ("4px", None),
    "--pv-radius-md": ("8px", None),
    "--pv-radius-lg": ("12px", None),
    "--pv-radius-full": ("999px", None),
    "--pv-gap": ("1rem", None),
    "--pv-bg": ("#f7f7f7", "#090909"),
    "--pv-surface": ("#ffffff", "#171717"),
    "--pv-surface-2": ("#eeeeee", "#262626"),
    "--pv-border": ("#e2e2e2", "#404040"),
    # the boundary of form controls - 3:1 against bg, surface and surface-2, which the decorative
    # border lacks
    "--pv-border-strong": ("#737373", "#737373"),
    # the translucent fills of a button which is no accent: a secondary one at rest, under the
    # pointer and pressed, a ghost one under the pointer and pressed (it has none at rest) and a
    # disabled one - each is read over the page or the surface it sits on
    "--pv-fill": ("rgb(9 9 9 / 0.08)", "rgb(255 255 255 / 0.1)"),
    "--pv-fill-hover": ("rgb(9 9 9 / 0.12)", "rgb(255 255 255 / 0.15)"),
    "--pv-fill-pressed": ("rgb(9 9 9 / 0.18)", "rgb(255 255 255 / 0.22)"),
    "--pv-fill-ghost-hover": ("rgb(9 9 9 / 0.04)", "rgb(255 255 255 / 0.05)"),
    "--pv-fill-ghost-pressed": ("rgb(9 9 9 / 0.1)", "rgb(255 255 255 / 0.12)"),
    "--pv-fill-disabled": ("rgb(9 9 9 / 0.05)", "rgb(255 255 255 / 0.07)"),
    # a recessed area (a read-only field, a stat, an editor gutter, a drop zone at rest):
    # translucent, so it differs from whatever it sits on, the page or a surface
    "--pv-fill-subtle": ("rgb(9 9 9 / 0.04)", "rgb(255 255 255 / 0.06)"),
    # the backdrop behind a modal dialog, a sheet and the side drawer
    "--pv-backdrop": ("rgb(0 0 0 / 0.45)", "rgb(0 0 0 / 0.65)"),
    # the keyboard focus ring of every control (2px, with a 2px gap) and the focus bar of a field,
    # and the ring of a destructive button - 3:1 against bg, surface and surface-2
    "--pv-focus": ("#461db8", "#a498fe"),
    "--pv-focus-danger": ("#9b2219", "#fa796f"),
    "--pv-text": ("#090909", "#ffffff"),
    "--pv-muted": ("#525252", "#c6c6c6"),
    # a grey for helper text, readable on the surface only - the components write --pv-muted
    "--pv-text-tertiary": ("#737373", "#a3a3a3"),
    # the text of a disabled control, which needs no contrast
    "--pv-text-disabled": ("#a3a3a3", "#525252"),
    # the colour for an icon beside a text - 3:1 against bg, surface and surface-2
    "--pv-icon": ("#525252", "#a3a3a3"),
    # the accent is a fill (a primary button, a chosen item) with --pv-accent-text on it, and
    # --pv-accent-hover is the fill under the pointer; --pv-accent-fg is the accent as a text, a
    # link or a mark, readable on the page, the surfaces and --pv-accent-soft, the tint of a
    # selected or current item and of a date range band. A mark which is no text (a ticked box, a
    # slider, the bar of a progress, the line under a tab) is --pv-accent in the light scheme and
    # --pv-accent-hover under the pointer, and --pv-accent-fg in the dark one
    "--pv-accent": ("#5524df", "#5524df"),
    "--pv-accent-hover": ("#461db8", "#461db8"),
    "--pv-accent-text": ("#ffffff", "#ffffff"),
    "--pv-accent-fg": ("#461db8", "#a498fe"),
    "--pv-accent-soft": ("#ecebff", "rgb(85 36 223 / 0.2)"),
    # the colour of a tone is readable on the page, the surface and its own soft tint
    "--pv-ok": ("#17803d", "#17a34a"),
    "--pv-ok-soft": ("#dcfce7", "#052e16"),
    # the text of a success, as --pv-bad-soft-text is the one of an error: on --pv-ok-soft, the
    # page, the surfaces and --pv-accent-soft
    "--pv-ok-soft-text": ("#166534", "#bbf7d0"),
    "--pv-warn": ("#9d530f", "#ffbf38"),
    "--pv-warn-soft": ("#fff7d4", "#442106"),
    "--pv-bad": ("#bb251a", "#fa796f"),
    "--pv-bad-soft": ("#fef3f2", "#460d09"),
    # the subtle-danger button on --pv-bad-soft: its fill under the pointer and pressed, its text
    # at rest and under the pointer, and its text pressed - each text readable on its fill.
    # --pv-bad-soft-text is the text of every error too: under a field, in a badge or a message
    "--pv-bad-soft-hover": ("#fee4e2", "#80231c"),
    "--pv-bad-soft-pressed": ("#ffcdc9", "#9b2219"),
    "--pv-bad-soft-text": ("#9b2219", "#ffcdc9"),
    "--pv-bad-soft-text-pressed": ("#80231c", "#fee4e2"),
    # the fill of a destructive button, with --pv-accent-text on it: --pv-bad is a text colour,
    # too light a fill for white in the dark scheme
    "--pv-bad-fill": ("#bb251a", "#bb251a"),
    # the blue avatar: its text on its background, readable
    "--pv-avatar": ("#0c66cc", "#cce4ff"),
    "--pv-avatar-soft": ("#ebf4ff", "#00438f"),
    # the bubble of an own (outgoing) chat message, the accent tint beside the grey of an incoming
    # one, with --pv-text on it
    "--pv-message-own": ("#ecebff", "rgb(85 36 223 / 0.3)"),
    # the categorical palette of the charts, in a fixed order: a series keeps its colour when others
    # are hidden, and red stays for errors. In the dark scheme each is 3:1 or more against --pv-bg
    # and --pv-surface; in the light one only the first, third and fifth are (the second, fourth
    # and sixth are 2.2 to 2.7), so a chart names its series in text beside the colour: a legend
    # and the data as a table. Neighbours differ in luminance in the light scheme (2.2 or more);
    # segments and slices are parted by a gap in both (a gap, which shows what is behind)
    "--pv-chart-1": ("#5524df", "#8469fb"),
    "--pv-chart-2": ("#f79009", "#f79009"),
    "--pv-chart-3": ("#0c66cc", "#0c66cc"),
    "--pv-chart-4": ("#a498fe", "#a498fe"),
    "--pv-chart-5": ("#166534", "#17a34a"),
    "--pv-chart-6": ("#4da0ff", "#4da0ff"),
    # flat by default; an application brings shadows back by giving one
    "--pv-shadow": ("none", None),
    # motion: the durations, which `prefers-reduced-motion` sets to 0s, and the easings
    # a state changing colour: hover, press, selection
    "--pv-duration-fast": ("0.1s", None),
    # something appearing or leaving: an overlay, a menu, a toast, a busy area dimming
    "--pv-duration": ("0.33s", None),
    # larger moves: the side column changing width
    "--pv-duration-slow": ("0.5s", None),
    # state changes and moves, and the fades of a view update
    "--pv-ease": ("ease-in-out", None),
    # decelerating, for what appears
    "--pv-ease-enter": ("cubic-bezier(0, 0, 0.38, 0.9)", None),
    # accelerating, for what leaves
    "--pv-ease-exit": ("cubic-bezier(0.2, 0, 1, 0.9)", None),
}

# the tokens `prefers-reduced-motion: reduce` sets to 0s, after every override
_DURATIONS: Final[Sequence[Token]] = ("--pv-duration-fast", "--pv-duration", "--pv-duration-slow")

# Which colour scheme is active - the one owner of the rule, which ``stylesheet()`` writes the
# tokens by and every component with a rule of its own per scheme (``ui.logo``) derives its
# selectors from: the system preference (``DARK_MEDIA``) decides unless ``data-theme`` forces the
# light scheme (``THEME_LIGHT``) or the dark one (``THEME_DARK``) on the root element
DARK_MEDIA: Final = "(prefers-color-scheme: dark)"
THEME_LIGHT: Final = '[data-theme="light"]'
THEME_DARK: Final = '[data-theme="dark"]'
SYSTEM_DARK_ROOT: Final = f":root:not({THEME_LIGHT})"
FORCED_DARK_ROOT: Final = f":root{THEME_DARK}"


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


def _verified_value(value: str) -> str:
    # what is checked is what is kept - a subclass of str could write itself as anything it likes.
    # Any token name would do: the value of every custom property is checked alike
    try:
        _, written_value = check_declaration("--pv-value", value)

    except MarkupError as exc:
        raise ValueError("Invalid CSS value of a design token") from exc

    return written_value


class LightDark(State):
    """The values of a design token in the light and the dark scheme.

    Parameters
    ----------
    light : str
        The value in the light scheme, checked as a CSS value.
    dark : str
        The value in the dark scheme, checked as a CSS value.
    """

    light: Annotated[str, Verifier(_verified_value)]
    dark: Annotated[str, Verifier(_verified_value)]


def _verified_variables(value: Mapping[Token, str | LightDark]) -> Mapping[Token, str | LightDark]:
    checked: MutableMapping[Token, str | LightDark] = {}
    for name, declared in value.items():
        # the name is a token already: haiway checks the keys against ``Token`` and hands over the
        # literal itself, never what only compared equal to it
        match declared:
            case LightDark():
                # its values were checked when it was made
                checked[name] = declared

            case str():
                # checked by the one rule of a token value, as each value of a ``LightDark`` is
                try:
                    checked[name] = _verified_value(declared)

                except ValueError as exc:
                    raise ValueError(f"Invalid CSS variable {name!r}") from exc

    return checked


def _block(selector: str, values: Mapping[str, str], scheme: str) -> str:
    declarations: str = "".join(f"  {name}: {value};\n" for name, value in values.items())
    return f"{selector} {{\n{declarations}  color-scheme: {scheme};\n}}\n"


def _verified_alt(value: str) -> str:
    if is_blank(value):
        raise ValueError("The alt of a logo cannot be blank - it names the application")

    return value


def _verified_size(value: tuple[int, int] | None) -> tuple[int, int] | None:
    if value is not None and (
        isinstance(value[0], bool) or isinstance(value[1], bool) or min(value) <= 0
    ):
        raise ValueError(f"The size of a logo is a positive width and height: {value!r}")

    return value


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
    size : tuple[int, int] | None
        The intrinsic ``(width, height)`` in CSS pixels, both positive, so the page reserves the
        space and does not shift when the image loads. One of them alone cannot be given.
    """

    src: Annotated[str, Verifier(verified_url("image", "Logo address"))]
    alt: Annotated[str, Verifier(_verified_alt)]
    dark_src: Annotated[str | None, Verifier(verified_url("image", "Dark logo address"))] = None
    size: Annotated[tuple[int, int] | None, Verifier(_verified_size)] = None


class Branding(State):
    """Branding of the pages.

    Shared by every router serving pages. Only the design tokens of ``TOKENS`` are
    customizable, layout and component styles stay in code.

    Parameters
    ----------
    variables : Mapping[Token, str | LightDark]
        Overrides of the tokens. A text is the value in every color scheme, e.g.
        ``{"--pv-radius": "4px"}``; a ``LightDark`` gives one value to each scheme, e.g.
        ``{"--pv-accent-fg": LightDark(light="#166534", dark="#4ade80")}``, also to a token
        without a dark value of its own (the fonts, ``--pv-size``, the radii, ``--pv-gap``,
        ``--pv-shadow`` and the motion tokens). Under ``prefers-reduced-motion: reduce`` the
        durations are ``0s`` whatever an override says.
    icon : str | None
        Address of the favicon, written as ``<link rel="icon">`` by every page which does not
        give its own (``PageMeta.icon``). No ``type`` is written - browsers read it from the
        response. The address is checked as the icon of a page is.
    logo : Logo | None
        The logo ``ui.logo`` shows; where there is none it shows nothing.
    """

    variables: Annotated[Mapping[Token, str | LightDark], Verifier(_verified_variables)] = Default(
        factory=dict[Token, str | LightDark]
    )
    icon: Annotated[str | None, Verifier(verified_url("icon", "Icon"))] = None
    logo: Logo | None = None

    def stylesheet(self) -> str:
        """Render the token blocks - the tokens of ``TOKENS`` with the overrides applied.

        Returns
        -------
        str
            The light scheme, followed by the dark one for the system preference and for an
            explicit ``data-theme="dark"``, and last one block which sets the durations to ``0s``
            under ``prefers-reduced-motion: reduce`` in every scheme, so no override undoes it. A
            token without a dark value is written in the dark scheme only when a ``LightDark``
            gives it one. Derived from the table on every call, never stored.
        """
        light: MutableMapping[str, str] = {}
        dark: MutableMapping[str, str] = {}
        for name, (light_default, dark_default) in TOKENS.items():
            # a token without a dark value is written in the dark scheme only when given one - the
            # light scheme holds there as well
            match self.variables.get(name):
                case None:
                    light[name] = light_default
                    if dark_default is not None:
                        dark[name] = dark_default

                case LightDark(light=light_value, dark=dark_value):
                    light[name] = light_value
                    dark[name] = dark_value

                case str() as value:
                    light[name] = value
                    if dark_default is not None:
                        dark[name] = value

        # the same selectors the blocks above use, last: equal specificity, so the later one wins
        reduced = ", ".join((":root", SYSTEM_DARK_ROOT, FORCED_DARK_ROOT))
        zeroed = "".join(f"    {name}: 0s;\n" for name in _DURATIONS)
        return (
            _block(":root", light, "light")
            + f"\n@media {DARK_MEDIA} {{\n"
            + _block(SYSTEM_DARK_ROOT, dark, "dark")
            + "}\n\n"
            + _block(FORCED_DARK_ROOT, dark, "dark")
            + f"\n@media (prefers-reduced-motion: reduce) {{\n  {reduced} {{\n{zeroed}  }}\n}}\n"
        )
