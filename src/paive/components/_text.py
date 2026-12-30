import re
import unicodedata
from collections.abc import Mapping, MutableSequence, Sequence
from string import Formatter
from typing import Final, Literal
from zlib import crc32

from paive._context import state_of
from paive._routing import Address, address_for
from paive.branding import DARK_MEDIA, THEME_DARK, THEME_LIGHT, Branding
from paive.components import _icons
from paive.components._base import (
    ACCENT_TINT,
    HEADINGS,
    INLINE_CODE,
    STATE_MOTION,
    TEXT_STYLES,
    TONE_TEXT,
    TONE_TINTS,
    Action,
    Heading,
    Size,
    Target,
    Tone,
    accessible_name,
    adopts_id,
    focus_ring,
    own_id,
    picked,
    refuse_unused,
    styled,
)
from paive.components._buttons import action_attributes
from paive.components._layout import MONO, MUTED, VISUALLY_HIDDEN
from paive.markup import Child, MarkupError, Node, Rule, Style, Styles, htmx
from paive.texts import Texts, checked_text

type HeadingSize = Literal["small", "medium", "large", "xlarge"]
type TextTone = Literal["default", "muted", "accent"] | Tone
type TextWeight = Literal["normal", "medium", "bold"]
type ImageRatio = Literal["auto", "square", "video", "wide"]
type ImageFit = Literal["cover", "contain"]

# the sizes of a heading are the heading styles of the type scale; ``xlarge`` is larger than any of
# them, a size the design does not name, so it keeps its own
_HEADING_SIZES: Final[Mapping[HeadingSize, Style]] = {
    "small": htmx.style(TEXT_STYLES["heading-small"]),
    "medium": htmx.style(TEXT_STYLES["heading-medium"]),
    "large": htmx.style(TEXT_STYLES["heading-large"]),
    "xlarge": htmx.style(font_size="1.6rem"),
}

# the size and the line of a text style, the weight left to the ``weight`` of the text
_TEXT_SIZES: Final[Mapping[Size, Style | None]] = {
    "small": htmx.style(
        {
            name: value
            for name, value in TEXT_STYLES["paragraph-small"].items()
            if name != "font-weight"
        }
    ),
    "medium": None,
    "large": htmx.style(
        {
            name: value
            for name, value in TEXT_STYLES["heading-small"].items()
            if name != "font-weight"
        }
    ),
}
# the colours of the tokens which are text colours: each is 4.5:1 or more against the page and the
# surface in both schemes; the colours of the tones are the text of their tints
# (``TonePaint.text``), which read on ``--pv-accent-soft`` too - a text in a selected or current row
_TEXT_TONES: Final[Mapping[TextTone, Style | None]] = {
    "default": None,
    "muted": MUTED,
    "accent": htmx.style(color="var(--pv-accent-fg)"),
    # the colours of ``Tone``, from the one definition of them; ``info`` is the plain look
    **TONE_TEXT,
}
_TEXT_WEIGHTS: Final[Mapping[TextWeight, Style | None]] = {
    "normal": None,
    "medium": htmx.style(font_weight=500),
    "bold": htmx.style(font_weight=600),
}
# one line, cut with an ellipsis - it may shrink below its content, so a flex or grid item does
# not widen its row
_TRUNCATE: Final = htmx.style(
    min_width=0, overflow="hidden", text_overflow="ellipsis", white_space="nowrap"
)
_TRUNCATE_INLINE: Final = htmx.style(
    display="inline-block", max_width="100%", vertical_align="bottom"
)

_CODE: Final = htmx.style(INLINE_CODE)
# the keys of ``kbd``, each a small box no higher than a line of medium text. A combination stays on
# one line, the text breaks only between alternatives
_KBD: Final = htmx.style(
    when={
        " > span": {"white-space": "nowrap"},
        " > span > kbd": {
            **TEXT_STYLES["code-small"],
            "display": "inline-block",
            "min-width": "1.25rem",
            "text-align": "center",
            "padding": "0 0.25rem",
            "border": "1px solid var(--pv-border)",
            "border-radius": "var(--pv-radius-sm)",
            "background": "var(--pv-surface-2)",
            "color": "var(--pv-text)",
        },
    },
)
# a ``+`` which joins two keys: one with a key before it and something after it, so the key ``+``
# itself stays (``Control++``)
_KEY_JOIN: Final = re.compile(r"(?<=[^+])\+(?=.)")

_DIVIDER: Final = htmx.style(
    height=0,
    margin="1rem 0",
    border=0,
    border_top="1px solid var(--pv-border)",
)
_DIVIDER_LABELLED: Final = htmx.style(
    TEXT_STYLES["paragraph-small"],
    display="flex",
    align_items="center",
    gap="0.75rem",
    margin="1rem 0",
    color="var(--pv-muted)",
    when={
        "::before": {"content": '""', "flex": "1 1 0", "border-top": "1px solid var(--pv-border)"},
        "::after": {"content": '""', "flex": "1 1 0", "border-top": "1px solid var(--pv-border)"},
    },
)

_TAG: Final = htmx.style(
    TEXT_STYLES["paragraph-small"],
    display="inline-flex",
    align_items="center",
    gap="0.25rem",
    max_width="100%",
    height="1.5rem",
    padding="0 0.5rem",
    color="var(--pv-text)",
    background="var(--pv-fill)",
    border_radius="var(--pv-radius-sm)",
)
# less padding on the side of the button, whose own target is 24px
_TAG_REMOVABLE: Final = htmx.style(padding_inline_end="0.25rem")
# the "x" is drawn 0.75rem, the button around it keeps the 24px target (WCAG 2.5.8)
_TAG_REMOVE: Final = htmx.style(
    display="inline-flex",
    align_items="center",
    justify_content="center",
    flex="none",
    min_width="24px",
    min_height="24px",
    padding=0,
    color="var(--pv-muted)",
    font="inherit",
    background="transparent",
    border=0,
    border_radius="var(--pv-radius-sm)",
    cursor="pointer",
    transition=STATE_MOTION,
    when={
        " > svg": {"width": "0.75rem", "height": "0.75rem"},
        ":hover": {"background": "var(--pv-fill)"},
        ":focus-visible": focus_ring(1),
        '[class~="htmx-request"]': {"cursor": "progress", "opacity": 0.7},
    },
    media={"(forced-colors: active)": {"border": "1px solid ButtonText"}},
)

# the avatars take one of four tinted pairs, by the name: the soft token with its text, each 4.5:1
# or more in both schemes (the tests prove it). No red and no orange: they read as an error and a
# warning; the avatar has no border
_AVATAR: Final = htmx.style(
    display="inline-flex",
    align_items="center",
    justify_content="center",
    flex="none",
    overflow="hidden",
    box_sizing="border-box",
    line_height=1,
    text_transform="uppercase",
    user_select="none",
    vertical_align="middle",
    border_radius="50%",
)
_AVATAR_TINT: Final = htmx.style(color="var(--pv-avatar)", background="var(--pv-avatar-soft)")
# the pairs of an avatar: the accent tint and one of its own, then the tints of success and warning,
# declared with the other tone tints
_AVATAR_TINTS: Final[Sequence[Style]] = (
    ACCENT_TINT,
    _AVATAR_TINT,
    *picked(TONE_TINTS, "success", "tone"),
    *picked(TONE_TINTS, "warning", "tone"),
)
# the initials 10, 12 and 16px of the design: two of them in a medium avatar of a group stay clear
# of the ring of the next
_AVATAR_SIZES: Final[Mapping[Size, Style]] = {
    "small": htmx.style(width="1.75rem", height="1.75rem", font_size="0.625rem", font_weight=600),
    "medium": htmx.style(width="2.25rem", height="2.25rem", font_size="0.75rem", font_weight=600),
    "large": htmx.style(width="3.25rem", height="3.25rem", font_size="1rem", font_weight=600),
}
# the size in pixels the image is declared with, so it takes its space before it loads
_AVATAR_PIXELS: Final[Mapping[Size, int]] = {"small": 28, "medium": 36, "large": 52}
_AVATAR_IMAGE: Final = htmx.style(
    display="inline-block",
    flex="none",
    object_fit="cover",
    vertical_align="middle",
    border_radius="50%",
)
# the avatars of a group overlap by 8px, each ringed in the surface so the one before it stays told
# apart
_AVATAR_GROUP: Final = htmx.style(
    display="flex",
    align_items="center",
    when={
        " > *": {"box-shadow": "0 0 0 2px var(--pv-surface)"},
        " > * + *": {"margin-inline-start": "-0.5rem"},
    },
)

_IMAGE: Final = htmx.style(max_width="100%", height="auto")
_IMAGE_RATIOS: Final[Mapping[ImageRatio, Style | None]] = {
    "auto": None,
    "square": htmx.style(aspect_ratio="1 / 1"),
    "video": htmx.style(aspect_ratio="16 / 9"),
    "wide": htmx.style(aspect_ratio="21 / 9"),
}
_IMAGE_FITS: Final[Mapping[ImageFit, Style]] = {
    "cover": htmx.style(object_fit="cover"),
    "contain": htmx.style(object_fit="contain"),
}
_IMAGE_ROUNDED: Final = htmx.style(border_radius="var(--pv-radius)")

# The logo shows exactly one of its images per scheme, by the rules of ``Branding.stylesheet()``:
# the system preference unless ``data-theme="light"`` forces the light scheme, and
# ``data-theme="dark"`` forcing the dark. A hidden image is ``display: none``, so assistive
# technology skips it. The selectors are those of the stylesheet (``branding.py`` owns them), which
# reach the root through ``:is`` and ``:not`` - what the grammar of a style allows.
_LOGO_SYSTEM_DARK: Final = f":not(:root{THEME_LIGHT} *)"
_LOGO_FORCED_DARK: Final = f":is(:root{THEME_DARK} *)"


def _logo_image(dark: bool | None, /) -> Style:
    # a logo of one image shows it always. Of two, the one of the dark scheme starts hidden and the
    # light one shown, and the dark scheme swaps them
    if dark is None:
        return htmx.style(display="block", width="auto", max_width="100%")

    in_dark: str = "block" if dark else "none"
    return Style(
        rules=(
            Rule(
                declarations=(
                    ("display", "none" if dark else "block"),
                    ("width", "auto"),
                    ("max-width", "100%"),
                )
            ),
            Rule(
                declarations=(("display", in_dark),),
                suffix=_LOGO_SYSTEM_DARK,
                condition=DARK_MEDIA,
            ),
            Rule(declarations=(("display", in_dark),), suffix=_LOGO_FORCED_DARK),
        )
    )


_LOGO_ONLY: Final = _logo_image(None)
_LOGO_LIGHT: Final = _logo_image(False)
_LOGO_DARK: Final = _logo_image(True)
_LOGO_LINK: Final = htmx.style(
    display="inline-flex",
    align_items="center",
    flex="none",
    max_width="100%",
    border_radius="var(--pv-radius)",
)
_LOGO_HEIGHTS: Final[Mapping[Size, Style]] = {
    "small": htmx.style(height="1.5rem"),
    "medium": htmx.style(height="2rem"),
    "large": htmx.style(height="3rem"),
}

# every style above, for the application to declare them
STYLES: Final = Styles.of(
    (style for style in _HEADING_SIZES.values()),
    (style for style in _TEXT_SIZES.values() if style is not None),
    # the ones of ``Tone`` are declared by ``_base``, after every base look
    *picked(_TEXT_TONES, "muted", "text tone"),
    *picked(_TEXT_TONES, "accent", "text tone"),
    (style for style in _TEXT_WEIGHTS.values() if style is not None),
    _TRUNCATE,
    _TRUNCATE_INLINE,
    _CODE,
    _KBD,
    _DIVIDER,
    _DIVIDER_LABELLED,
    _TAG,
    _TAG_REMOVABLE,
    _TAG_REMOVE,
    _AVATAR,
    _AVATAR_TINT,
    _AVATAR_SIZES.values(),
    _AVATAR_IMAGE,
    _AVATAR_GROUP,
    _IMAGE,
    (style for style in _IMAGE_RATIOS.values() if style is not None),
    _IMAGE_FITS.values(),
    _IMAGE_ROUNDED,
    _LOGO_ONLY,
    _LOGO_LIGHT,
    _LOGO_DARK,
    _LOGO_LINK,
    _LOGO_HEIGHTS.values(),
    # the shape of the avatar and of the image are of the styles above only
)


@adopts_id
def heading(
    text: Child,
    *,
    level: Heading = 2,
    size: HeadingSize | None = None,
    id: str | Target | None = None,  # noqa: A002
) -> Node:
    """A heading whose level in the outline is independent of its size.

    Parameters
    ----------
    text : Child
        The heading.
    level : Heading
        ``2`` to ``6``; the page's own title is the ``h1``.
    size : Literal["small", "medium", "large", "xlarge"] | None
        The look, ``None`` for the size of the level.
    id : str | None
        Identifier, for a link or ``aria-labelledby`` to point at.
    """
    return HEADINGS[level](
        text,
        id=own_id(id, what="Heading id"),
        css=None if size is None else picked(_HEADING_SIZES, size, "heading size"),
    )


def text(
    *content: Child,
    size: Size = "medium",
    tone: TextTone = "default",
    weight: TextWeight = "normal",
    mono: bool = False,
    inline: bool = False,
    truncate: bool = False,
) -> Node:
    """Text: a paragraph, or a span of a line when ``inline`` is true.

    Parameters
    ----------
    *content : Child
        The text and inline elements.
    size : Size
        ``12px`` (``paragraph-small``), the size of the page (14px) or ``16px``
        (``heading-small``).
    tone : TextTone
        The colour, a text colour of the design - 4.5:1 or more on the page and the surfaces, in
        both schemes: ``default``, ``muted``, ``accent`` or a ``Tone`` (``info`` is the plain look).
        Colour alone says nothing to everyone: say it in words too.
    weight : Literal["normal", "medium", "bold"]
        ``400``, ``500`` or ``600``.
    mono : bool
        The monospace font, wrapping anywhere - for identifiers and keys.
    inline : bool
        A ``span`` in the line when true, a paragraph (``p``) otherwise.
    truncate : bool
        One line, cut with an ellipsis. The text is cut, not shortened for assistive technology;
        what is cut should be somewhere else in full.
    """
    return (htmx.span if inline else htmx.p)(
        *content,
        css=[
            *picked(_TEXT_SIZES, size, "text size"),
            *picked(_TEXT_TONES, tone, "text tone"),
            *picked(_TEXT_WEIGHTS, weight, "text weight"),
            *([MONO] if mono else []),
            *([_TRUNCATE] if truncate else []),
            *([_TRUNCATE_INLINE] if truncate and inline else []),
        ],
    )


def code(text: str) -> Node:
    """A short piece of code in running text: a name, a command or a value (``code``).

    It looks as a span of code of ``markdown`` does. A longer piece, of lines of its own, is a
    ``code_block``.

    Parameters
    ----------
    text : str
        The code, written as given. Must not be empty.
    """
    return htmx.code(accessible_name(text, what="A piece of code"), css=_CODE)


def key_elements(keys: str, /) -> Sequence[Child]:
    """The keys of ``keys``, in the syntax of ``aria-keyshortcuts``, as ``kbd`` elements: a ``span``
    for each combination, with ``+`` between its keys, and a space between alternatives (internal).

    The one reading of keys, of ``kbd`` and of the shortcut of a menu entry.
    """
    written: MutableSequence[Child] = []
    for combination in keys.split():
        if written:
            written.append(" ")

        first, *others = _KEY_JOIN.split(combination)
        written.append(htmx.span(htmx.kbd(first), [("+", htmx.kbd(key)) for key in others]))

    return written


def kbd(keys: str) -> Node:
    """Keys to press, each drawn as a key (``kbd``). It binds none: the application does.

    Parameters
    ----------
    keys : str
        The keys in the syntax of ``aria-keyshortcuts``: those pressed together joined by ``+``
        (``Control+E``), alternatives apart by a space (``Control+K Meta+K``). The key ``+`` is
        written as itself (``Control++``). Must not be empty.
    """
    return htmx.span(
        key_elements(accessible_name(keys, what="A key combination")),
        # the boxes keep the order the keys are written in on a right-to-left page
        dir="ltr",
        css=_KBD,
    )


def visually_hidden(*content: Child) -> Node:
    """Content which only assistive technology reads, such as words a picture or the place on the
    screen says to those who see it (a ``span`` with ``VISUALLY_HIDDEN``).

    Not for focusable content (a link, a button, a field): it would take the focus while nothing
    shows where the focus is.

    Parameters
    ----------
    *content : Child
        The text and inline elements.
    """
    return htmx.span(*content, css=VISUALLY_HIDDEN)


def link(
    label: Child,
    *,
    href: Address,
    external: bool = False,
    new_tab_text: str | None = None,
) -> Node:
    """A link, for leaving the page - a request of htmx is a ``button``.

    Parameters
    ----------
    label : Child
        What the link says.
    href : Address
        Where it goes: an address - a path, or a handler or ``Endpoint`` resolved through the
        ``routing()`` middleware. The resolved address is checked by the URL policy.
    external : bool
        Open the address in a new tab (``noopener noreferrer``), say so in a text for assistive
        technology and with a small icon.
    new_tab_text : str | None
        That text - give it in the language of the page; ``None`` is the text of ``Texts``. Given
        without ``external`` it is a ``MarkupError``: nothing shows it.
    """
    refuse_unused("new_tab_text", new_tab_text, external, needs="external=True")
    resolved: str = address_for(href, "get")
    if not external:
        return htmx.a(label, href=resolved)

    new_tab_text = state_of(Texts).link_new_tab_text if new_tab_text is None else new_tab_text
    new_tab_text = accessible_name(new_tab_text, what="The text of a link which opens a new tab")

    return htmx.a(
        label,
        " ",
        htmx.span(new_tab_text, css=VISUALLY_HIDDEN),
        _icons.icon("external", size="small"),
        href=resolved,
        target="_blank",
        rel="noopener noreferrer",
    )


def divider(label: str | None = None) -> Node:
    """A separator between blocks, with a text in the middle of the line when ``label`` is given.

    The label is the name of the separator and is shown; without one it is a plain ``hr``.
    """
    if label is None:
        return htmx.hr(css=_DIVIDER)

    label = accessible_name(label, what="A divider label", hint="leave it out for a plain line")
    return htmx.div(label, role="separator", aria_label=label, css=_DIVIDER_LABELLED)


def tag(
    text: Child,
    *,
    tone: Tone = "info",
    remove: Action | None = None,
    remove_label: str | None = None,
) -> Node:
    """A chip: a short label for a filter, a category or a value, which may be removed.

    Parameters
    ----------
    text : Child
        What the tag says.
    tone : Tone
        As the tones of ``badge``; ``info`` is the plain look.
    remove : Action | None
        Adds a button with an "x" which sends this request, to remove the tag. The tag stays
        unless the request removes it: give it a ``target`` (the element to remove, which can be
        the tag by a selector such as ``closest span``) and ``swap="delete"``, and answer with a
        ``toast`` if there is something to say - htmx deletes the target whatever the response
        holds. With the default swap a response of an out-of-band ``toast`` alone leaves it.
    remove_label : str | None
        The accessible name of that button, ``None`` being ``tag_remove_label`` of ``Texts``
        (``Remove {label}``). ``{label}`` stands for ``text`` where it is a string ("Remove
        python"); a name without it is followed by ``text`` ("Usuń python"). When ``text`` is
        another child the name is the template without its place, or the name alone - give one
        which says what is removed. Given without ``remove`` it is a ``MarkupError``: there is no
        button to name.
    """
    refuse_unused("remove_label", remove_label, remove is not None, needs="remove")
    if remove is None:
        return htmx.span(text, css=styled(_TAG, TONE_TINTS, tone, "tone"))

    remove_label = state_of(Texts).tag_remove_label if remove_label is None else remove_label
    remove_label = accessible_name(remove_label, what="The remove button of a tag")
    name = label_placed(remove_label, text)
    return htmx.span(
        text,
        htmx.button(
            _icons.icon("x", size="small"),
            type="button",
            aria_label=name,
            title=name,
            css=_TAG_REMOVE,
            **action_attributes(remove),
        ),
        css=[*styled(_TAG, TONE_TINTS, tone, "tone"), _TAG_REMOVABLE],
    )


def label_placed(template: str, text: Child, /) -> str:
    # the name of a button from its template, ``{label}`` being ``text``; a template without a place
    # for it is followed by it. Checked as the fields of ``Texts`` are: only the plain ``{label}``
    checked: str = checked_text(template, frozenset({"label"}))
    placed: bool = any(field == "label" for _, field, _, _ in Formatter().parse(checked))
    shown: str = text if isinstance(text, str) else ""
    return checked.format(label=shown).strip() if placed else f"{checked} {shown}".strip()


def _initial(word: str, /) -> str:
    # the first letter of the word, leading punctuation skipped, with the marks which follow it
    # (accents, variation selectors) - a character and not a code unit; a word of punctuation
    # alone gives its first character
    start = next(
        (
            index
            for index, char in enumerate(word)
            if not unicodedata.category(char).startswith("P")
        ),
        0,
    )
    end = start + 1
    while end < len(word) and unicodedata.category(word[end]).startswith("M"):
        end += 1

    return word[start:end].upper()


def initials(name: str, /) -> str:
    """The initials of a name: the first letters of its first and last word, two at most."""
    words = name.split()
    if not words:
        raise MarkupError("A name for initials must not be empty")

    chosen = words if len(words) == 1 else [words[0], words[-1]]
    return "".join(_initial(word) for word in chosen)


def avatar(
    name: str,
    *,
    image: str | None = None,
    size: Size = "medium",
    decorative: bool = False,
) -> Node:
    """A round picture of a person or an entity: their image, or their initials on a tint.

    Parameters
    ----------
    name : str
        Who it is - the initials come from it and so does the tint, the same one for the same name
        always (a stable hash, not one of the process). Must not be empty.
    image : str | None
        Address of a picture, checked by the URL policy. Left out, the initials are drawn.
    size : Size
        ``1.75rem``, ``2.25rem`` or ``3.25rem``.
    decorative : bool
        The avatar is hidden from assistive technology, for one beside the name in text. Otherwise
        it is an image named ``name``.
    """
    words = initials(accessible_name(name, what="An avatar"))
    if size not in _AVATAR_SIZES:
        raise MarkupError(f"Unknown avatar size: {size!r}")

    if image is not None:
        pixels = _AVATAR_PIXELS[size]
        return htmx.img(
            src=image,
            alt="" if decorative else name,
            width=pixels,
            height=pixels,
            loading="lazy",
            decoding="async",
            aria_hidden=True if decorative else None,
            css=[_AVATAR_IMAGE, _AVATAR_SIZES[size]],
        )

    return htmx.span(
        words,
        role=None if decorative else "img",
        aria_label=None if decorative else name,
        aria_hidden=True if decorative else None,
        css=[_AVATAR, _AVATAR_SIZES[size], _AVATAR_TINTS[avatar_tint(name)]],
    )


@adopts_id
def avatar_group(
    *avatars: Node,
    label: str,
    id: str | Target | None = None,  # noqa: A002
) -> Node:
    """Avatars in a row which overlap, a group named ``label`` for assistive technology.

    Each avatar after the first overlaps the one before it by ``0.5rem``, and every one is ringed
    in the colour of the surface, so they stay told apart. The avatars keep their own names: give
    ``avatar``s which are not ``decorative``, as the group says who they are. ``label`` says what
    the group is ("Reviewers"). There is no count of the ones which are left out.

    Parameters
    ----------
    *avatars : Node
        The avatars, made by ``avatar``; at least one.
    label : str
        Names the group. Must not be empty.
    id : str | Target | None
        The identifier of the group. Checked by the one rule of ids.
    """
    if not avatars:
        raise MarkupError("An avatar group needs at least one avatar")

    return htmx.div(
        *avatars,
        id=own_id(id, what="Avatar group id"),
        role="group",
        aria_label=accessible_name(label, what="An avatar group label"),
        css=_AVATAR_GROUP,
    )


def avatar_tint(name: str, /) -> int:
    """The index (0 to 3) of the tinted pair of the avatar of ``name`` - stable across runs."""
    return crc32(name.strip().casefold().encode()) % len(_AVATAR_TINTS)


def image(
    src: str,
    alt: str,
    *,
    width: int | None = None,
    height: int | None = None,
    ratio: ImageRatio = "auto",
    fit: ImageFit = "cover",
    rounded: bool = False,
    lazy: bool = True,
) -> Node:
    """A picture, never wider than its container.

    Parameters
    ----------
    src : str
        Address of the picture, checked by the URL policy.
    alt : str
        What the picture shows, for those who do not see it. Required; an empty string says the
        picture is decoration and assistive technology skips it - only for one which is.
    width : int | None
        Intrinsic width in pixels. Give both, so the page reserves the space and does not shift
        when the picture loads.
    height : int | None
        Intrinsic height in pixels.
    ratio : Literal["auto", "square", "video", "wide"]
        The shape of the box - ``1:1``, ``16:9`` or ``21:9`` - or the picture's own.
    fit : Literal["cover", "contain"]
        What a box of another shape does to the picture: crop it or fit it whole.
    rounded : bool
        Round the corners as the rest of the design does.
    lazy : bool
        Load when it comes near the viewport; turn it off for the picture seen first (a hero).
    """
    for dimension, name in ((width, "width"), (height, "height")):
        if dimension is not None and dimension <= 0:
            raise MarkupError(f"Image {name} must be positive: {dimension!r}")

    return htmx.img(
        src=src,
        alt=alt,
        width=width,
        height=height,
        loading="lazy" if lazy else "eager",
        decoding="async",
        css=[
            _IMAGE,
            *picked(_IMAGE_RATIOS, ratio, "image ratio"),
            *picked(_IMAGE_FITS, fit, "image fit"),
            *([_IMAGE_ROUNDED] if rounded else []),
        ],
    )


@adopts_id
def logo(
    *,
    href: Address | None = None,
    size: Size = "medium",
    id: str | Target | None = None,  # noqa: A002
) -> Node:
    """The logo of the ``Branding`` in the context; nothing where the branding has none.

    The image is loaded at once, not lazily - it is seen first. With a ``dark_src`` there are two
    images, of which the stylesheet shows one by the scheme of the page - the system preference
    unless ``data-theme`` forces one, as the design tokens do - and the other is ``display: none``,
    so assistive technology reads the one ``alt`` only. The ``size`` of the logo,
    when given, keeps its place from the first paint.

    Parameters
    ----------
    href : Address | None
        Make the logo a link there, e.g. to the home page: an address - a path, or a handler or
        ``Endpoint`` resolved through the ``routing()`` middleware. The link is named by the
        ``alt`` of the logo, there is no other text; checked as any link.
    size : Size
        Height of ``1.5rem``, ``2rem`` or ``3rem``, the width follows the image.
    id : str | Target | None
        Id of the outermost element - the link, or the image where there is no link and no second
        image.

    Returns
    -------
    Node
        The logo, or an empty fragment, so a layout can always include it.
    """
    if size not in _LOGO_HEIGHTS:
        raise MarkupError(f"Unknown logo size: {size!r}")

    logo_id: str | None = own_id(id, what="Logo id")
    link: str | None = None if href is None else address_for(href, "get")
    branding_logo = state_of(Branding).logo
    if branding_logo is None:
        return htmx.fragment()

    dark_src: str | None = branding_logo.dark_src

    def picture(src: str, style: Style, picture_id: str | None = None) -> Node:
        return htmx.img(
            src=src,
            alt=branding_logo.alt,
            width=None if branding_logo.size is None else branding_logo.size[0],
            height=None if branding_logo.size is None else branding_logo.size[1],
            decoding="async",
            id=picture_id,
            css=[style, _LOGO_HEIGHTS[size]],
        )

    if dark_src is None:
        if link is None:
            return picture(branding_logo.src, _LOGO_ONLY, logo_id)

        return htmx.a(picture(branding_logo.src, _LOGO_ONLY), href=link, id=logo_id, css=_LOGO_LINK)

    images: Sequence[Node] = (
        picture(branding_logo.src, _LOGO_LIGHT),
        picture(dark_src, _LOGO_DARK),
    )
    if link is None:
        return htmx.span(*images, id=logo_id, css=_LOGO_LINK)

    return htmx.a(*images, href=link, id=logo_id, css=_LOGO_LINK)
