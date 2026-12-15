import json
from collections.abc import Mapping, Sequence, Set
from typing import Annotated, Final, Literal, get_args
from urllib.parse import SplitResult, urlsplit

from haiway import Default, State, Verifier, Verifying
from starlette.responses import Response

from paive._assets import main_css_src, main_js_src
from paive._context import state_of
from paive._events import ON_READY, READY, RELEASE, changed, on_changed
from paive._hooks import (
    PAGE_MENU,
    PAGE_SIDE,
    PAGE_SIDE_COLLAPSED_PART,
    PAGE_SIDE_EXPANDED_PART,
    PAGE_SIDE_TIP,
    PAGE_SIDE_TOGGLE,
    PAGE_SIDE_WHEN,
    PAGE_SKIP_LINK,
    SIDE_ITEM,
    SIDE_LABEL,
)
from paive._responses import mount_base, page_response
from paive._routing import current_request
from paive._verifiers import verified_url
from paive.branding import Branding
from paive.components._base import is_empty, picked
from paive.components._containers import PAGE_WIDTHS, PageWidth
from paive.components._feedback import message
from paive.components._icons import icon
from paive.components._layout import VISUALLY_HIDDEN
from paive.components._overlays import TOOLTIP_TIP
from paive.components._toasts import toast_region
from paive.markup import (
    Child,
    Document,
    Head,
    InlineScript,
    MarkupError,
    Node,
    htmx,
)
from paive.markup._htmx_values import HtmxSettings, check_settings
from paive.markup._urls import check_url
from paive.markup._values import MAX_GRAMMAR_LENGTH, check_length, check_text
from paive.texts import Texts, is_blank

__all__ = (
    "ON_READY",
    "READY",
    "RELEASE",
    "Guard",
    "HtmxLoading",
    "HtmxSettings",
    "PageMeta",
    "PageSide",
    "SideCollapse",
    "Theme",
    "changed",
    "no_script_notice",
    "on_changed",
    "page",
    "page_head",
)


# which colour scheme a page is shown in: the one of the system, or one of its own
type Theme = Literal["system", "light", "dark"]
_THEMES: Final[Sequence[str]] = get_args(Theme.__value__)

# what htmx does without being told otherwise, except that it does not add the CSS of indicators
# itself - paive.css ships the same rules (base.css), so all styling is in the one stylesheet - and
# that Back and Forward load the page whole. htmx 4 restores history by swapping the body, which
# runs none of the inline scripts of the page and leaves a guarded page hidden; "reload" still
# pushes the address of a navigation, which turning history off would not. The settle delay is 0:
# with htmx's default of 1 ms, a swap of content which shares ids with what it replaces is inserted,
# then waits a task before htmx wires its attributes and focuses it, so the new content is visible
# but dead (a click on a button is a native submit) and the focus moves again after whatever
# the user or a script focused in between. With 0 the insertion, the wiring and the focus are one
# task; what is lost is htmx carrying class, style, width and height over to an element of the
# same id, which nothing of the library relies on. An application may still set it (``HtmxLoading``)
_DEFAULT_HTMX_CONFIG: Final[HtmxSettings] = {
    "includeIndicatorCSS": False,
    "history": "reload",
    "defaultSettleDelay": 0,
}


def _verified_config(value: HtmxSettings) -> HtmxSettings:
    if value.get("includeIndicatorCSS") is True:
        # htmx would add a stylesheet of its own - the library ships these styles in paive.css
        raise MarkupError(
            "htmx config includeIndicatorCSS cannot be enabled: "
            "the library ships the styles of indicators in paive.css"
        )

    # the settings are checked here, once, when they are given - not when a page is made
    check_settings(value)
    return value


class HtmxLoading(State):
    """How a page configures htmx.

    Parameters
    ----------
    config : HtmxSettings
        Settings of htmx, added to the default which does not load the CSS of indicators and
        makes Back and Forward load the page whole (``history="reload"``). Enabling
        ``includeIndicatorCSS`` is refused - paive.css ships the styles of indicators, so all
        styling stays in the one stylesheet. ``history=True`` restores a page by swapping the body
        instead, which runs no inline script of the page - not for guarded pages.
    """

    config: Annotated[HtmxSettings, Verifier(_verified_config)] = Default(factory=HtmxSettings)


def _verified_text(what: str, /) -> Verifying[str | None]:
    def verify(value: str | None) -> str | None:
        if value is None:
            return None

        check_length(value, MAX_GRAMMAR_LENGTH, what=what)
        return check_text(value, what=what)

    return verify


def _verified_absolute(schemes: Set[str], what: str, /) -> Verifying[str | None]:
    # what crawlers and link previews read, never the page - an address they can use on its own
    def verify(value: str | None) -> str | None:
        if value is None:
            return None

        checked: str = check_url(value, "resource", what=what)
        parts: SplitResult = urlsplit(checked)
        if parts.scheme not in schemes or not parts.netloc:
            raise MarkupError(f"{what} must be an absolute {' or '.join(sorted(schemes))} address")

        return checked

    return verify


class PageMeta(State):
    """What a page tells about itself to browsers, search engines and link previews.

    Parameters
    ----------
    description : str | None
        Summary of the page: ``<meta name="description">`` and ``og:description``.
    icon : str | None
        Address of the icon of the page, an ``<link rel="icon">``. Without it the page declares
        the ``icon`` of the ``Branding`` of the context, and without that the empty icon, so
        browsers do not request a favicon.
    canonical : str | None
        Absolute http or https address the page is canonically known by:
        ``<link rel="canonical">`` and ``og:url``.
    image : str | None
        Absolute https address of the image of a link preview, ``og:image`` and
        ``twitter:image`` - read by the services which show the preview, never by the page.
    site_name : str | None
        Name of the site, ``og:site_name``.
    indexed : bool
        ``False`` asks search engines to neither index the page nor follow its links.

    Notes
    -----
    The OpenGraph tags are written when any of ``description``, ``canonical``, ``image`` or
    ``site_name`` is given.
    """

    description: Annotated[str | None, Verifier(_verified_text("Description"))] = None
    icon: Annotated[str | None, Verifier(verified_url("icon", "Icon"))] = None
    canonical: Annotated[
        str | None, Verifier(_verified_absolute(frozenset({"http", "https"}), "Canonical address"))
    ] = None
    image: Annotated[str | None, Verifier(_verified_absolute(frozenset({"https"}), "Image"))] = None
    site_name: Annotated[str | None, Verifier(_verified_text("Site name"))] = None
    indexed: bool = True


def _icon_of(meta: PageMeta, /) -> str:
    # the page's own icon wins, then the one of the branding, then the empty icon
    if meta.icon is not None:
        return meta.icon

    branding_icon: str | None = state_of(Branding).icon
    return branding_icon if branding_icon is not None else "data:,"


def _meta_head(title: str, meta: PageMeta, /) -> Sequence[Node]:
    # in the order of the head: description and robots, icon and canonical, then OpenGraph
    og: Sequence[tuple[str, str | None]] = (
        ("og:description", meta.description),
        ("og:url", meta.canonical),
        ("og:image", meta.image),
        ("og:site_name", meta.site_name),
    )
    return (
        htmx.meta(name="description", content=meta.description)
        if meta.description is not None
        else None,
        htmx.meta(name="robots", content="noindex, nofollow") if not meta.indexed else None,
        htmx.link(rel="icon", href=_icon_of(meta)),
        htmx.link(rel="canonical", href=meta.canonical) if meta.canonical is not None else None,
        *(
            (
                htmx.meta(property="og:type", content="website"),
                htmx.meta(property="og:title", content=title),
                *(
                    htmx.meta(property=name, content=value)
                    for name, value in og
                    if value is not None
                ),
                htmx.meta(name="twitter:image", content=meta.image)
                if meta.image is not None
                else None,
                htmx.meta(
                    name="twitter:card",
                    content="summary_large_image" if meta.image is not None else "summary",
                ),
            )
            if any(value is not None for _, value in og)
            else ()
        ),
    )


# A guarded page is rendered hidden and shown by its script. Without scripting it is shown by this
# style (in the head, so the browser applies it only when scripts are off), which shows nothing but
# the notice - the rest of the page is empty without its script.
_UNHIDE_WITHOUT_SCRIPT: Final = (
    "body[hidden]{display:block !important}body[hidden]>:not(noscript){display:none}"
)


# the id of the ``main`` of a page, which the skip link leads to
_MAIN_ID: Final = "main"

# the id of the side column of a page, which the Menu button opens on narrow screens
_SIDE_ID: Final = "side"


def _verified_notice(value: str | None) -> str | None:
    if value is not None and is_blank(value):
        raise ValueError("The notice of a guarded page cannot be empty")

    return value


class Guard(State):
    """A page which is rendered hidden, for its script to show once the page may be seen.

    Given to ``page`` as ``guard``, it makes the page ``hidden`` until its script shows it (after
    ``pv:release``, see ``RELEASE``). Without scripting the page is shown with the notice alone.

    Parameters
    ----------
    no_script : str | None
        What the notice says to a browser without JavaScript, in the language of the page; not
        empty. ``None`` is ``guard_no_script`` of ``Texts`` where the page is rendered.
    """

    no_script: Annotated[str | None, Verifier(_verified_notice)] = None


def _verified_side_content(value: Child) -> Child:
    if is_empty(value):
        raise ValueError("The side of a page cannot be empty")

    return value


def _verified_label(what: str, /) -> Verifying[str | None]:
    def verify(value: str | None) -> str | None:
        if value is not None and is_blank(value):
            raise ValueError(f"The {what} of a page cannot be empty")

        return value

    return verify


class SideCollapse(State):
    """The collapse of the side column of a page from 900px, to a strip of its icons.

    Given to ``PageSide`` as ``collapse``, it puts a button at the top of the side which collapses
    the column from 16rem to 3.5rem and expands it again; the browser keeps the choice in its local
    storage, the same for every page of the origin, and the page script applies it on each page and
    after a boosted swap of the body (a storage which refuses, as in a private window, keeps
    nothing: the side is expanded on each page). Collapsed, an item of a ``ui.nav_list`` or a
    ``ui.list_row`` in the side shows its icon or its leading content alone - the label stays its
    accessible name and is shown in a tip beside it on hover and on keyboard focus, which Escape
    hides - and the title of a group of ``ui.nav_list`` is a divider; the button shows its icon,
    and ``expand_label`` in the same tip. Give each item an icon (or a row its leading content):
    collapsed, an item without one shows nothing but its tip. Under 900px the side is the drawer,
    never collapsed, and the button is not shown; nor is it without scripting, where the side stays
    expanded. Other content of the side (a search field, links) is not collapsed, and is clipped to
    the strip: keep it out of a side which collapses, or use content which fits 2.5rem.

    Parameters
    ----------
    collapse_label : str | None
        The text of the button while the side is expanded, which is its name, in the language of
        the page; not empty. ``None`` is ``page_side_collapse_label`` of ``Texts`` where the page
        is rendered.
    expand_label : str | None
        The name of the button while the side is collapsed (it shows only its icon then); not
        empty. ``None`` is ``page_side_expand_label`` of ``Texts``.
    """

    collapse_label: Annotated[str | None, Verifier(_verified_label("collapse label"))] = None
    expand_label: Annotated[str | None, Verifier(_verified_label("expand label"))] = None


class PageSide(State):
    """The side column of a page: the place for its main navigation.

    Given to ``page`` as ``side``. It is written before the ``main``, outside it, in a ``header``
    (the banner landmark, so site-wide content beside the navigation, a site search or a theme
    switch, is in a landmark) with the id ``side`` (so that id, like ``main``, is taken by the
    page). From 900px it is a sticky column of 16rem beside the ``main``, as tall as the window and
    scrolling by itself; under 900px it is hidden behind a Menu button which opens it as a drawer
    from the start edge - a native popover, so Escape and a click outside close it; the page script
    keeps ``aria-expanded`` of the button and moves the focus into the drawer on opening. The links
    of the side are meant to be full or boosted navigations: a boosted swap of the body replaces
    the side and so closes the drawer, while a link which swaps only a part of the page leaves an
    open drawer open.

    Parameters
    ----------
    content : Child
        What the column holds, usually a ``ui.nav_list`` (which is the ``nav`` landmark itself);
        not empty - ``None``, a blank text or a fragment or a sequence of such is refused.
    menu_label : str | None
        The text of the Menu button, in the language of the page; not empty. ``None`` is
        ``page_menu_label`` of ``Texts`` where the page is rendered.
    collapse : SideCollapse | None
        The button which collapses the column from 900px, see ``SideCollapse``; ``None`` is a
        column which does not collapse.
    """

    content: Annotated[Child, Verifier(_verified_side_content)]
    menu_label: Annotated[str | None, Verifier(_verified_label("menu label"))] = None
    collapse: SideCollapse | None = None


def _side_toggle(collapse: SideCollapse, /) -> Node:
    # what is shown in each state is chosen by the styles from the attribute the page script puts
    # on the side (base.css); the script keeps aria-expanded. The name is the visible text while
    # expanded and the hidden one while collapsed, as only the part of the state is displayed.
    # It is an item of the side too, whose label - the hidden text - the tip of the side says
    texts: Texts = state_of(Texts)
    expanded: Mapping[str, str] = {PAGE_SIDE_WHEN: PAGE_SIDE_EXPANDED_PART}
    collapsed: Mapping[str, str] = {PAGE_SIDE_WHEN: PAGE_SIDE_COLLAPSED_PART}
    return htmx.button(
        htmx.span(icon("panel-left-close", size="small"), data=expanded),
        htmx.span(icon("panel-left-open", size="small"), data=collapsed),
        htmx.span(
            texts.page_side_collapse_label
            if collapse.collapse_label is None
            else collapse.collapse_label,
            data=expanded,
        ),
        htmx.span(
            texts.page_side_expand_label
            if collapse.expand_label is None
            else collapse.expand_label,
            data={**collapsed, SIDE_LABEL: ""},
            css=VISUALLY_HIDDEN,
        ),
        type="button",
        aria_controls=_SIDE_ID,
        aria_expanded=True,
        data={PAGE_SIDE_TOGGLE: "", SIDE_ITEM: ""},
    )


def _side(side: PageSide, /) -> Node:
    if side.collapse is None:
        return htmx.header(side.content, id=_SIDE_ID, popover="auto", data={PAGE_SIDE: ""})

    return htmx.header(
        _side_toggle(side.collapse),
        side.content,
        # the label of a collapsed item, written by the page script; hidden from assistive
        # technology, which has the label as the name of the item
        htmx.span(popover="manual", aria_hidden=True, data={PAGE_SIDE_TIP: ""}, css=TOOLTIP_TIP),
        id=_SIDE_ID,
        popover="auto",
        data={PAGE_SIDE: ""},
    )


def no_script_notice(text: str | None = None) -> Node:
    """The notice a browser without JavaScript sees, as the pages need it to show anything.

    ``text`` is what it says, ``None`` being ``guard_no_script`` of ``Texts``.
    """
    return htmx.noscript(
        message(state_of(Texts).guard_no_script if text is None else text, tone="warning")
    )


def _config_text(config: HtmxSettings, /) -> str:
    # the settings were checked when ``HtmxLoading`` was made, the default by the tests
    settings: HtmxSettings = {**_DEFAULT_HTMX_CONFIG, **config}
    return json.dumps(settings, separators=(",", ":"), allow_nan=False)


def page_head(
    title: str,
    *,
    base: str,
    script: InlineScript | None = None,
    guard: Guard | None = None,
    htmx_config: HtmxLoading = HtmxLoading(),  # noqa: B008
    meta: PageMeta = PageMeta(),  # noqa: B008
) -> Head:
    """The ``head`` of every page: the main stylesheet and script, then the page's own.

    The main stylesheet (``main_css_src(base)``) holds the tokens, the base styles, the styles of
    the components and the application's ``Styles``; the main script (``main_js_src(base)``) holds
    htmx and the behaviour of the components. ``base`` is the path the router is mounted at,
    ending with a slash - ``mount_base(request)`` - so a page at any depth links the same assets.

    ``script`` is an ``htmx.inline_script(text, data=...)``, written into the page after them - the
    policy of the page allows it by its hash. It is the only place for a script of the page: an
    inline script inside a fragment does not run, the hash-only policy of the page blocks it. The
    look is adjusted through ``Branding`` and the declared ``Styles``, never by a stylesheet of
    the page. The stylesheet is linked here, in the head, so boosted navigation to a page with
    other ``Styles`` keeps the stylesheet of the first one.

    A page with a ``guard`` is one rendered ``hidden`` for its script to show - it is shown without
    scripting, for ``no_script_notice()``. ``htmx_config`` configures htmx.
    ``meta`` is what the page tells about itself, see ``PageMeta``.

    A boosted navigation (``hx_boost``) swaps the body and drops the head of the page it loads, so
    ``script`` of the page it leads to does not run and ``pv:release`` never comes: a guarded page
    must be reached by a full page load, never by boosting. Back and Forward do load the page whole
    by default, see ``HtmxLoading``.
    """
    return htmx.head(
        htmx.meta(charset="utf-8"),
        htmx.meta(name="viewport", content="width=device-width, initial-scale=1"),
        htmx.title(title),
        *_meta_head(title, meta),
        htmx.link(rel="stylesheet", href=main_css_src(base)),
        htmx.noscript(htmx.inline_style(_UNHIDE_WITHOUT_SCRIPT)) if guard is not None else None,
        htmx.meta(name="htmx-config", content=_config_text(htmx_config.config)),
        # blocking, neither deferred nor async - the inline scripts of the page run as it is
        # parsed and may use htmx
        htmx.script(src=main_js_src(base)),
        script,
    )


def _document(
    head: Head,
    content: Sequence[Child],
    guard: Guard | None,
    lang: str,
    width: PageWidth,
    theme: Theme,
    skip_label: str | None,
    side: PageSide | None,
) -> Document:
    return htmx.document(
        head,
        htmx.body(
            # the first focusable element of the page, so a keyboard user can pass what repeats
            # on every page; shown only while it has the focus (base.css)
            htmx.a(
                state_of(Texts).page_skip_label if skip_label is None else skip_label,
                href=f"#{_MAIN_ID}",
                data={PAGE_SKIP_LINK: ""},
            ),
            # the side column is before the main in the DOM order, as it is on the screen; under
            # 900px it is a popover, opened by the Menu button (base.css); a top-level header is the
            # banner landmark, so what is outside the nav (a site search, a theme switch) is in one
            htmx.button(
                icon("menu"),
                state_of(Texts).page_menu_label if side.menu_label is None else side.menu_label,
                type="button",
                popovertarget=_SIDE_ID,
                aria_controls=_SIDE_ID,
                data={PAGE_MENU: ""},
            )
            if side is not None
            else None,
            _side(side) if side is not None else None,
            htmx.main(*content, id=_MAIN_ID, css=picked(PAGE_WIDTHS, width, "page width")),
            # after the content in the DOM order, so a keyboard user reaches the page first; it
            # stays in the corner by its fixed position
            toast_region(),
            no_script_notice(guard.no_script) if guard is not None else None,
            hidden=guard is not None,
        ),
        lang=lang,
        # the system decides without one - the stylesheet follows its preference
        data={"theme": theme} if theme != "system" else None,
    )


def page(
    title: str,
    *content: Child,
    script: InlineScript | None = None,
    guard: Guard | None = None,
    lang: str | None = None,
    htmx_config: HtmxLoading = HtmxLoading(),  # noqa: B008
    meta: PageMeta = PageMeta(),  # noqa: B008
    status_code: int = 200,
    width: PageWidth = "normal",
    theme: Theme = "system",
    skip_label: str | None = None,
    side: PageSide | None = None,
) -> Response:
    """Answer with a whole page: the head of ``page_head``, ``content`` and a toast region after it.

    The assets are linked below the mount base of the request being served, so the page works at
    any depth. A page is answered only while a request is served through the routing middleware,
    which ``paive.application`` adds (``routing()`` for an application made otherwise): elsewhere
    it raises ``MarkupError``, as ``current_request`` does.
    ``script`` is the page's own inline script - the one place for it, see ``page_head``.

    ``content`` is the ``main`` of the page (it has the id ``main``), which the base styles lay
    out. It is preceded by a skip link, the first focusable element of the body, which leads to
    it and is shown only while it has the focus; ``skip_label`` is its text, in the language of
    the page. Toasts are available on every page, so ``toast`` can be sent to any of them. A page
    with a ``guard`` is rendered ``hidden`` - its script shows it - and holds
    ``no_script_notice(guard.no_script)``. Use ``page_head`` and ``page_response`` for a
    document of another shape.

    ``side`` is the side column of the page, see ``PageSide``: the place for the main navigation,
    outside the ``main``, a column beside it from 900px and a drawer behind a Menu button under
    900px. Without it the page has neither the column nor the button. ``ui.split_view`` is for a
    side pane within the content.

    ``width`` is the widest the ``main`` grows: ``"normal"`` 72rem, ``"wide"`` 96rem, ``"full"``
    the whole window - for a page of a ``split_view``. With a ``side`` any ``width`` works: the
    ``main`` fills the column beside the side, up to that width. The styles of the two wider ones
    are declared with the components. ``meta`` is what the page tells about itself, see
    ``PageMeta``. ``htmx_config`` configures htmx, see ``HtmxLoading``.

    ``lang`` is the language of the page, ``html lang``; ``None`` is the ``lang`` of the ``Texts``
    of the context.

    ``theme`` is the colour scheme: ``"system"`` follows the preference of the user's system,
    ``"light"`` and ``"dark"`` force one (``data-theme`` on the ``html`` element, which the
    stylesheet of ``Branding`` answers to).
    """
    if theme not in _THEMES:
        raise MarkupError(f"Unknown theme: {theme!r}")

    head: Head = page_head(
        title,
        base=mount_base(current_request()),
        script=script,
        guard=guard,
        htmx_config=htmx_config,
        meta=meta,
    )
    return page_response(
        _document(
            head,
            content,
            guard,
            state_of(Texts).lang if lang is None else lang,
            width,
            theme,
            skip_label,
            side,
        ),
        status_code=status_code,
    )


def error_page(base: str, title: str, *content: Child, status_code: int) -> Response:
    """A plain page with its assets below ``base``, a mount base (internal).

    For the error page, which is also answered where no request is served through the routing
    middleware (a ``500`` is answered above it) and takes the base from the request which failed.
    """
    return page_response(
        _document(
            page_head(title, base=base),
            content,
            None,
            state_of(Texts).lang,
            "normal",
            "system",
            None,
            None,
        ),
        status_code=status_code,
    )
