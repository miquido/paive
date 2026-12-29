from collections.abc import Mapping, Sequence
from math import ceil
from typing import Annotated, Any, Final, Literal, Self
from urllib.parse import urlencode, urlsplit, urlunsplit

from haiway import State, Verifier

from paive._context import state_of
from paive._current_screen import Link, parent_screen, served_item
from paive._events import SHOW
from paive._hooks import LOAD_MORE, MIRRORED, SCROLL_CUE, TAB_LABEL, TABS
from paive._routing import Address, address, address_for, checked_shown
from paive.components._base import (
    MARK_ACCENT,
    NEUTRAL_EDGE,
    STATE_MOTION,
    TEXT_STYLES,
    Action,
    ButtonSize,
    Target,
    accessible_name,
    adopts_id,
    element_id,
    focus_ring,
    named,
    own_id,
    picked,
    relative_hint,
    selectable_id,
    selectable_key,
)
from paive.components._buttons import button, button_styles, icon_button_styles
from paive.components._feedback import badge
from paive.components._feedback import loading as loading_placeholder
from paive.components._icons import IconName, icon
from paive.components._menus import MenuLink, menu_with_button
from paive.formatting import number as format_number
from paive.markup import Child, MarkupError, Node, Style, Styles, htmx
from paive.texts import Texts, checked_text

# the query parameter which carries the page number - the links of the pagination and the routes
# which read it
PAGE_PARAM: Final = "page"

# how many items breadcrumbs shows before the middle ones are folded into a menu
_CRUMBS_SHOWN: Final = 4

# one line of tabs, which scrolls sideways where they do not fit and fades at an edge with more of
# them (``SCROLL_CUE``, whose 1.5rem the scroll padding keeps a tab brought into view out of): the
# script brings the chosen one into view. What scrolls clips what stands out of it, so the baseline
# is drawn within the list, under the indicators, and stays in place while the tabs move over it
_TABS: Final = htmx.style(
    display="flex",
    overflow_x="auto",
    scroll_padding_inline="1.5rem",
    scrollbar_width="thin",
    background="linear-gradient(var(--pv-border) 0 0) 0 100% / 100% 1px no-repeat",
    media={
        "(forced-colors: active)": {
            "background-image": "linear-gradient(CanvasText 0 0)",
        }
    },
)
# as narrow as its place, for the list to scroll: a cell of a grid (a form) is as wide as what is
# in it
_TABS_ROOT: Final = htmx.style(min_width=0)
_TAB_ACTIVE: Final = {
    "color": "var(--pv-text)",
    "border-bottom-color": MARK_ACCENT,
    "font-weight": 500,
}
# the hidden copy of the label in the selected weight, written from ``data-label``
_TAB_COPY: Final = {
    "content": f'attr(data-{TAB_LABEL}) / ""',
    "display": "block",
    "height": 0,
    "overflow": "hidden",
    "visibility": "hidden",
    "font-weight": 500,
}
# the indicator is the bottom border, over the baseline of the list, below the padding of
# the label: 8px above and below it, so the tab is 34px high. The hidden copy of the label in the
# selected weight (``::after``, written from ``data-label``) reserves its width, so a tab which is
# selected does not push its neighbours
_TAB: Final = htmx.style(
    TEXT_STYLES["label-medium"],
    display="inline-flex",
    flex="none",
    flex_direction="column",
    align_items="center",
    padding="0.5rem 0.75rem",
    white_space="nowrap",
    font_family="inherit",
    font_weight=400,
    color="var(--pv-muted)",
    cursor="pointer",
    background="transparent",
    border="none",
    border_bottom="2px solid transparent",
    border_radius="var(--pv-radius) var(--pv-radius) 0 0",
    transition=STATE_MOTION,
    when={
        "::after": _TAB_COPY,
        ":hover": {
            "color": "var(--pv-text)",
            "border-bottom-color": NEUTRAL_EDGE,
        },
        ":active": {"border-bottom-color": "var(--pv-border-strong)"},
        ":focus-visible": focus_ring(-2),
        # the current tab of ``nav_tabs`` and the selected one of ``tabs``, after the pointer
        '[aria-current="true"]': _TAB_ACTIVE,
        '[aria-selected="true"]': _TAB_ACTIVE,
    },
)
# the small tab, for the toolbar of a card: 4px above and below the label, 26px high with the
# indicator, in the small text; the hidden copy of the label follows its size
_TAB_SIZES: Final[Mapping[ButtonSize, Style | None]] = {
    "medium": None,
    "small": htmx.style(TEXT_STYLES["paragraph-small"], padding="0.25rem 0.5rem"),
}
# a tab with an icon: the icon and the label are a row, the label is the one the hidden bold copy is
# of, so the copy is as wide as the icon and its gap, too. The icon is the colour of icons beside a
# label, and the colour of the text when the tab is under the pointer, selected or current
_TAB_ROW: Final = htmx.style(display="inline-flex", align_items="center", gap="0.5rem")
_TAB_ICON_COLOURS: Final = {"color": "var(--pv-text)"}
_TAB_WITH_ICON: Final = htmx.style(
    when={
        "::after": {"padding-inline-start": "1.5rem"},
        " svg": {"color": "var(--pv-icon)"},
        ":hover svg": _TAB_ICON_COLOURS,
        '[aria-current="true"] svg': _TAB_ICON_COLOURS,
        '[aria-selected="true"] svg': _TAB_ICON_COLOURS,
    },
)
# a tab with a count is a row of the label and the badge (after the icon, if there is one). The
# badge is not part of the hidden copy, which is of the label alone - on the element which holds
# it, not on the tab. It is as high as the line of the label, and in the accent on the chosen tab
_TAB_COUNTED_LABEL: Final = htmx.style(when={"::after": _TAB_COPY})
_TAB_COUNT_CHOSEN: Final = {
    "color": "var(--pv-accent-fg)",
    "background": "var(--pv-accent-soft)",
}
_TAB_COUNTED_ROW: Final = htmx.style(
    when={
        " > :last-child": {"height": "1rem", "padding": "0 0.375rem", "font-weight": 500},
        ':is([aria-current="true"] > *) > :last-child': _TAB_COUNT_CHOSEN,
        ':is([aria-selected="true"] > *) > :last-child': _TAB_COUNT_CHOSEN,
    }
)
_TAB_PANEL: Final = htmx.style(
    padding_top="1rem",
    when={":focus-visible": focus_ring(2)},
)
_BREADCRUMBS: Final = htmx.style(
    TEXT_STYLES["paragraph-medium"],
    display="flex",
    flex_wrap="wrap",
    align_items="center",
    gap="0.375rem",
    padding=0,
    margin=0,
    list_style="none",
    color="var(--pv-muted)",
)
# the separator is generated content with an empty alternative text, so it is not read aloud; it
# stands as far from the item before it as the gap of the list puts the next one
_BREADCRUMB: Final = htmx.style(
    when={
        ":not(:last-child)::after": {
            "content": '"/" / ""',
            "margin-inline-start": "0.375rem",
            "color": "var(--pv-text-disabled)",
        },
        " > a": {"color": "var(--pv-muted)", "text-decoration": "none"},
        " > a:hover": {"text-decoration": "underline"},
        ' > [aria-current="page"]': {"color": "var(--pv-text)", "font-weight": 500},
    },
)
# the button of the folded levels is a 24px square (the size of a target), no edge at rest
_BREADCRUMB_MORE: Final = htmx.style(display="flex", align_items="center")
_BREADCRUMB_MORE_BUTTON: Final = htmx.style(
    padding=0,
    min_width="1.5rem",
    min_height="1.5rem",
    border_color="transparent",
)
# a target of at least 24px whatever the root size (WCAG 2.5.8)
_BACK_LINK: Final = htmx.style(
    TEXT_STYLES["label-medium"],
    display="inline-flex",
    align_items="center",
    gap="0.25rem",
    min_height="24px",
    color="var(--pv-muted)",
    text_decoration="none",
    border_radius="var(--pv-radius-sm)",
    transition=STATE_MOTION,
    when={
        ":hover": {"color": "var(--pv-text)", "text-decoration": "underline"},
        ":focus-visible": focus_ring(2),
    },
)
_PAGINATION: Final = htmx.style(
    display="flex",
    flex_wrap="wrap",
    align_items="center",
    justify_content="center",
    gap="0.75rem",
)
_PAGINATION_STATUS: Final = htmx.style(
    TEXT_STYLES["paragraph-small"],
    color="var(--pv-muted)",
    font_variant_numeric="tabular-nums",
)

# every style above, for the application to declare them
STYLES: Final = Styles.of(
    _TABS,
    _TABS_ROOT,
    _TAB,
    (style for style in _TAB_SIZES.values() if style is not None),
    _TAB_ROW,
    _TAB_WITH_ICON,
    _TAB_COUNTED_LABEL,
    _TAB_COUNTED_ROW,
    _TAB_PANEL,
    _BREADCRUMBS,
    _BREADCRUMB,
    _BREADCRUMB_MORE,
    _BREADCRUMB_MORE_BUTTON,
    _BACK_LINK,
    _PAGINATION,
    _PAGINATION_STATUS,
)


def _tab_content(label: str, icon_name: IconName | None, count: int | None, /) -> Child:
    # the label alone, or the icon before it and the count after it in a row
    if count is not None:
        return htmx.span(
            None if icon_name is None else icon(icon_name, size="small"),
            htmx.span(label, data={TAB_LABEL: label}, css=_TAB_COUNTED_LABEL),
            # the space keeps the label and the count two words of the name of the tab
            " ",
            badge(format_number(count)),
            css=[_TAB_ROW, _TAB_COUNTED_ROW],
        )

    if icon_name is None:
        return label

    return htmx.span(icon(icon_name, size="small"), label, css=_TAB_ROW)


def _tab_data(label: str, count: int | None, /) -> Mapping[str, str] | None:
    # the text of the hidden copy: beside a count the element which holds the label has it
    # (``_tab_content``), not the tab
    return {TAB_LABEL: label} if count is None else None


def _tab_styles(icon_name: IconName | None, size: ButtonSize, /) -> Sequence[Style]:
    return [
        _TAB,
        *picked(_TAB_SIZES, size, "tab size"),
        *([] if icon_name is None else [_TAB_WITH_ICON]),
    ]


def _verified_count(value: int | None) -> int | None:
    if value is not None and value < 0:
        raise ValueError("The count of a tab cannot be negative")

    return value


class NavTab(State):
    """One tab of ``nav_tabs``: its text and the address its panel is loaded from.

    Parameters
    ----------
    label : str
        What the tab says.
    endpoint : Address
        The endpoint (``GET``) whose answer holds the panel - and the value ``current`` of
        ``nav_tabs`` is compared with to mark the current tab. An address: a path, or a handler or
        ``Endpoint`` resolved through the ``routing()`` middleware.
    push_url : Address | None
        The address of the page which shows this tab, put in the browser history when the tab is
        chosen (``hx-push-url``), so the tab survives a reload and Back and Forward. An address as
        ``endpoint`` is - unlike ``Action.push_url``, never ``True``, as the endpoint answers only
        the panel. The route of it must answer with the whole page, this tab current (``current`` of
        ``nav_tabs`` may be this address as well as the ``endpoint``) - Back and Forward load that
        page whole, the default ``history="reload"`` of the page. A declared handler has to be a
        ``screen``. ``None`` pushes nothing.
    icon : IconName | None
        A decorative icon before the label, 1rem, in the colour of icons beside a label and in the
        colour of the text when the tab is under the pointer or current. ``None`` writes none.
    count : int | None
        How many items are behind the tab, not negative: a ``badge`` after the label, the number
        written in the ``Formats`` of the context, a part of the name of the tab. ``None`` writes
        none.
    """

    label: Annotated[str, Verifier(named("A tab label"))]
    endpoint: Address
    push_url: Address | None = None
    icon: IconName | None = None
    count: Annotated[int | None, Verifier(_verified_count)] = None


def nav_tabs(
    *items: NavTab,
    current: Address | None = None,
    target: Target,
    label: str,
    size: ButtonSize = "medium",
) -> Node:
    """Tabs: buttons loading their panel into ``target``, each from the ``endpoint`` of its
    ``NavTab``.

    They are navigation, not a tab widget - each loads a panel from the server - so the tab whose
    ``endpoint`` (or ``push_url``) is ``current`` is marked ``aria-current``. Answer each endpoint
    with the tabs and the panel together, so the mark follows - ``target`` holds both. Every tab
    has an id of its own (``<target id>-tab-<index>``), which keeps the focus on the tab after the
    swap. A tab with a ``push_url`` puts it in the history when chosen: serve that address as a
    whole page which calls ``nav_tabs`` with it as ``current``, and a reload or Back shows the
    same tab.

    Parameters
    ----------
    *items : NavTab
        The tabs, in order.
    current : Address | None
        The ``endpoint`` or ``push_url`` of the tab which is current, one of the ``items`` - else a
        ``MarkupError``.
        Both are compared as resolved addresses, as text: a handler matches the same handler or
        the root-absolute address it resolves to (with mount and root path), and never a relative
        text address. The parameter of the language, which the address of a handler carries in a
        request of a ``Localization`` (see ``address``), is left out of the comparison, unless it
        is a parameter of its own of a declared handler. ``None`` marks the tab which leads to the
        declared ``screen`` serving the request, by its ``endpoint`` or its ``push_url``, else to
        its nearest ancestor, as ``nav_list`` does - and none while a ``fragment`` or anything else
        answers, so give it there.
    target : Target
        The element which receives the panel and the tabs - a ``Target``, as its id names the
        tabs.
    label : str
        Names the navigation for assistive technology.
    size : ButtonSize
        ``"medium"`` tabs are 34px high with 14px text; ``"small"`` ones are 26px high with 12px
        text, for the toolbar of a card.
    """
    for tab in items:
        if tab.push_url is not None:
            checked_shown(tab.push_url)

    # the endpoint of each tab, then the address it pushes when it has one
    links: Sequence[Sequence[Link]] = [
        [
            Link.to(target, address_for(target, "get"))
            for target in (tab.endpoint, tab.push_url)
            if target is not None
        ]
        for tab in items
    ]
    marked: Sequence[int | None]
    if current is None:
        marked = [served_item(links)]

    else:
        shown = Link.to(current, address(current))
        marked = [
            index for index, tab in enumerate(links) if any(link.same_as(shown) for link in tab)
        ]
        if not marked:
            hint: str = relative_hint(
                current,
                [tab.endpoint for tab in items]
                + [tab.push_url for tab in items if tab.push_url is not None],
            )
            raise MarkupError(f"No tab loads {str(shown)!r}{hint}")

    target_id: str = target.id
    return htmx.nav(
        [
            htmx.button(
                _tab_content(tab.label, tab.icon, tab.count),
                type="button",
                id=f"{target_id}-tab-{index}",
                aria_current="true" if index in marked else None,
                hx_get=links[index][0].address,
                hx_push_url=None if tab.push_url is None else links[index][-1].address,
                hx_target=target.selector,
                # a newer click replaces the request of the one before - its panel is stale
                hx_sync="closest nav:replace",
                data=_tab_data(tab.label, tab.count),
                css=_tab_styles(tab.icon, size),
            )
            for index, tab in enumerate(items)
        ],
        aria_label=accessible_name(label, what="A tabs label"),
        data={SCROLL_CUE: ""},
        css=_TABS,
    )


def _verified_total(value: int) -> int:
    if value < 0:
        raise ValueError("Total cannot be negative")

    return value


def verified_per_page(value: int) -> int:
    """Accept the size of a page: at least one item."""
    if value < 1:
        raise ValueError("A page holds at least one item")

    return value


def _verified_number(value: int) -> int:
    if value < 1:
        raise ValueError("Pages are counted from 1")

    return value


class Paging(State):
    """Which page of a list is shown - the number is never beyond the last page.

    Every way of making one checks it: the constructor, ``updating``, ``copy.replace``,
    ``validate``, ``from_mapping`` and ``from_json``. A page beyond the last one is an error, not
    the last page - an address which points nowhere is the caller's to answer, with ``404``.

    Parameters
    ----------
    total : int
        How many items there are, not negative.
    per_page : int
        How many items a page holds, at least 1.
    number : int
        The shown page, from 1 up to ``count``.
    """

    total: Annotated[int, Verifier(_verified_total)]
    per_page: Annotated[int, Verifier(verified_per_page)]
    number: Annotated[int, Verifier(_verified_number)] = 1

    def __init__(self, **values: Any) -> None:
        """Make the value from its fields (``total``, ``per_page`` and ``number``), by keyword.

        Each field is checked as it is set, then the ``number`` against the last page. A field
        which breaks its rule is a ``ValidationError``, as for any ``State``; a ``number`` beyond
        the last page is a ``ValueError``.

        Raises
        ------
        ValidationError
            When ``total`` is negative, or ``per_page`` or ``number`` is below 1.
        ValueError
            When ``number`` is beyond the last page.
        """
        super().__init__(**values)
        # the fields are verified one by one - how they stand to each other is checked here
        if self.number > self.count:
            raise ValueError(f"Page {self.number} is beyond the last one, {self.count}")

    def updating(self, **values: Any) -> Self:
        """A copy with ``values`` replaced - made again, so the number is checked."""
        return type(self)(**{**self.to_mapping(), **values})

    def __replace__(self, **values: Any) -> Self:
        return self.updating(**values)

    @property
    def count(self) -> int:
        """How many pages there are: ``total`` divided by ``per_page`` rounded up, at least 1.

        No items at all are still one page, an empty one, so ``number`` 1 is always valid.
        """
        return max(1, ceil(self.total / self.per_page))

    def slice[Item](self, items: Sequence[Item]) -> Sequence[Item]:
        """The items of this page, the ``total`` of them being all there are."""
        start: int = (self.number - 1) * self.per_page
        return items[start : start + self.per_page]

    @property
    def previous(self) -> int | None:
        """The number of the page before the shown one, ``number - 1``.

        ``None`` on the first page, which has none - what ``pagination`` shows as a disabled
        button.
        """
        return self.number - 1 if self.number > 1 else None

    @property
    def next(self) -> int | None:
        """The number of the page after the shown one, ``number + 1``.

        ``None`` on the last page (``count``), which has none - what ``pagination`` shows as a
        disabled button.
        """
        return self.number + 1 if self.number < self.count else None


def _pagination_id(target: str | Target, /) -> str | None:
    # the id of the element the pages are loaded into, when the target names it
    if isinstance(target, Target):
        return target.id

    if not target.startswith("#"):
        return None

    try:
        return selectable_id(target[1:])

    except MarkupError:
        return None


@adopts_id
def pagination(
    page: Paging,
    *,
    endpoint: Address,
    target: str | Target,
    id: str | Target | None = None,  # noqa: A002
    param: str = PAGE_PARAM,
    previous_label: str | None = None,
    next_label: str | None = None,
    label: str | None = None,
    status: str | None = None,
) -> Node:
    """Previous and next buttons around ``Page n of m`` - each loads its page into ``target``.

    The request is a ``GET`` of ``endpoint`` - an address: a path, or a handler or ``Endpoint``
    resolved through the ``routing()`` middleware - with the page number as ``param``, after the
    query ``endpoint`` already holds and before its fragment. The end of the pages is a disabled
    button. ``previous_label`` and ``next_label`` are the texts of the buttons, ``label`` names the
    navigation and
    ``status`` is formatted with ``number`` and ``count``; a ``status`` which cannot be formatted
    with them is refused.

    The page loaded into ``target`` replaces the buttons, so they have stable ids for the focus
    to stay on the one which was used: ``<id>-previous`` and ``<id>-next``, ``<id>`` being the id
    of ``target`` (a ``Target``, or a selector of the form ``#<id>``). Where ``target`` is any other
    selector there is no id to derive them from, and the focus goes to the first control of what
    was loaded. At the end of the pages the button which was used is replaced by a disabled one,
    which cannot take the focus: the client script gives it to the enabled button beside it - the
    other of the two.

    Two paginations of one ``target`` (above and below a list) would repeat those ids, which the
    page refuses: give each its own ``id``, written on its ``nav``, and the ids of its buttons are
    derived from it instead - ``<id>-previous`` and ``<id>-next``, whatever the ``target`` is.
    """
    texts: Texts = state_of(Texts)
    previous_label = accessible_name(
        texts.pagination_previous_label if previous_label is None else previous_label,
        what="The previous button of a pagination",
    )
    next_label = accessible_name(
        texts.pagination_next_label if next_label is None else next_label,
        what="The next button of a pagination",
    )
    label = accessible_name(
        texts.pagination_label if label is None else label, what="A pagination label"
    )
    status = texts.pagination_status if status is None else status
    if not param:
        raise MarkupError("Pagination needs a name of the page parameter")

    resolved: str = address_for(endpoint, "get")
    try:
        parts = urlsplit(resolved)

    except ValueError as exc:
        raise MarkupError(f"Pagination endpoint {resolved!r} is not an address") from exc

    checked_text(status, frozenset({"number", "count"}))
    status_text: str = status.format(number=page.number, count=page.count)

    def address_of(number: int) -> str:
        # the query is the part before the fragment, whatever the endpoint holds
        query: str = urlencode({param: number})
        return urlunsplit(parts._replace(query=f"{parts.query}&{query}" if parts.query else query))

    pager_id: str | None = own_id(id, what="Pagination id")
    target_id: str | None = _pagination_id(target) if pager_id is None else pager_id

    def step(content: Child, number: int | None, suffix: str) -> Node:
        step_id: str | None = None if target_id is None else f"{target_id}-{suffix}"
        if number is None:
            return htmx.button(
                content,
                id=step_id,
                type="button",
                disabled=True,
                css=button_styles("ghost", "small", False),
            )

        return button(
            content,
            Action(
                endpoint=address_of(number),
                method="get",
                target=target,
            ),
            variant="ghost",
            size="small",
            id=step_id,
        )

    return htmx.nav(
        step([icon("chevron-left", size="small"), previous_label], page.previous, "previous"),
        htmx.span(status_text, css=_PAGINATION_STATUS),
        step([next_label, icon("chevron-right", size="small")], page.next, "next"),
        id=pager_id,
        aria_label=label,
        # the chevrons point back and on in the direction of the text
        data={MIRRORED: ""},
        css=_PAGINATION,
    )


def _verified_key(value: str) -> str:
    try:
        selectable_key(value, what="Tab key")

    except MarkupError as exc:
        raise ValueError(f"Invalid tab key: {exc}") from exc

    return value


class Tab(State):
    """One tab of ``tabs`` and the panel it shows, rendered with the page.

    Parameters
    ----------
    key : str
        Identifies the tab among the others - unique, no whitespace or markup characters. It is a
        part of the ids of the tab and its panel.
    label : str
        What the tab says.
    content : Child
        What the panel holds.
    icon : IconName | None
        A decorative icon before the label, 1rem, in the colour of icons beside a label and in the
        colour of the text when the tab is under the pointer or selected. ``None`` writes none.
    count : int | None
        How many items are behind the tab, not negative: a ``badge`` after the label, the number
        written in the ``Formats`` of the context, a part of the name of the tab. ``None`` writes
        none.
    """

    key: Annotated[str, Verifier(_verified_key)]
    label: Annotated[str, Verifier(named("A tab label"))]
    content: Child
    icon: IconName | None = None
    count: Annotated[int | None, Verifier(_verified_count)] = None


class LazyTab(State):
    """One tab of ``tabs`` whose panel is fetched the first time it is shown.

    Parameters
    ----------
    key : str
        Identifies the tab among the others - unique, no whitespace or markup characters. It is a
        part of the ids of the tab and its panel.
    label : str
        What the tab says.
    endpoint : Address
        An endpoint (``GET``) whose answer replaces the content of the panel the first time it is
        shown: an address - a path, or a handler or ``Endpoint`` resolved through the ``routing()``
        middleware.
    placeholder : Child
        What the panel holds until the answer arrives, a ``loading`` notice when not given.
    icon : IconName | None
        A decorative icon before the label, 1rem, in the colour of icons beside a label and in the
        colour of the text when the tab is under the pointer or selected. ``None`` writes none.
    count : int | None
        How many items are behind the tab, not negative: a ``badge`` after the label, the number
        written in the ``Formats`` of the context, a part of the name of the tab. ``None`` writes
        none.
    """

    key: Annotated[str, Verifier(_verified_key)]
    label: Annotated[str, Verifier(named("A tab label"))]
    endpoint: Address
    placeholder: Child = None
    icon: IconName | None = None
    count: Annotated[int | None, Verifier(_verified_count)] = None


def tab_panel_id(id: str, key: str) -> str:  # noqa: A002
    """The id of the panel of the tab ``key`` of the ``tabs`` with the id ``id``."""
    return f"{id}-panel-{key}"


def _panel_content(item: Tab | LazyTab, loading: str) -> Child:
    match item:
        case Tab():
            return item.content

        case LazyTab():
            if item.placeholder is not None:
                return item.placeholder

            return loading_placeholder(loading)


def tabs(
    *items: Tab | LazyTab,
    label: str,
    id: str | Target,  # noqa: A002
    current: str | None = None,
    loading: str | None = None,
    size: ButtonSize = "medium",
) -> Node:
    """A tab widget which switches between panels of the page without asking the server.

    It follows the WAI-ARIA tabs pattern: arrow keys, ``Home`` and ``End`` move between the tabs
    (the selection follows the focus), only the selected tab is in the tab order and a panel is
    a tab stop (``tabindex="0"``) while it holds nothing focusable - the client script takes the
    stop away once it does, also for a ``LazyTab`` after its answer. The client script does the
    switching and sends ``SHOW`` to the panel it shows; without it the selected panel is shown and
    the others stay hidden. For tabs which load their panel from the server and mark the current
    one, see ``nav_tabs``.

    A ``LazyTab`` fetches its panel when it is first shown (at once when it is the selected
    one) and keeps what it got. ``label`` names the tab list, ``id`` is the prefix of every id of
    the widget and ``current`` the key of the tab shown first, the first tab when not given.
    ``loading`` is the text of the placeholder of a ``LazyTab`` which gave no ``placeholder``.
    ``size`` is ``"medium"`` (34px high tabs with 14px text) or ``"small"`` (26px and 12px, for the
    toolbar of a card).
    """
    texts: Texts = state_of(Texts)
    loading = texts.tabs_loading if loading is None else loading
    tabs_id: str = element_id(id, what="Tabs id")
    if not items:
        raise MarkupError("Tabs need at least one tab")

    keys: Sequence[str] = [item.key for item in items]
    if len(set(keys)) != len(keys):
        raise MarkupError(f"Tab keys are not unique: {keys!r}")

    if current is None:
        current = keys[0]

    elif current not in keys:
        raise MarkupError(f"No tab has the key {current!r}")

    def tab_id(key: str) -> str:
        return f"{tabs_id}-tab-{key}"

    def panel_id(key: str) -> str:
        return tab_panel_id(tabs_id, key)

    return htmx.div(
        htmx.div(
            [
                htmx.button(
                    _tab_content(item.label, item.icon, item.count),
                    type="button",
                    role="tab",
                    id=tab_id(item.key),
                    aria_controls=panel_id(item.key),
                    aria_selected=item.key == current,
                    # only the selected tab is in the tab order, the arrow keys move between them
                    tabindex=0 if item.key == current else -1,
                    data=_tab_data(item.label, item.count),
                    css=_tab_styles(item.icon, size),
                )
                for item in items
            ],
            role="tablist",
            aria_label=accessible_name(label, what="A tab list label"),
            data={TABS: "", SCROLL_CUE: ""},
            css=_TABS,
        ),
        [
            htmx.div(
                _panel_content(item, loading),
                role="tabpanel",
                id=panel_id(item.key),
                aria_labelledby=tab_id(item.key),
                tabindex=0,
                hidden=None if item.key == current else True,
                # the shown panel loads at once, the others when they are first shown
                hx_get=address_for(item.endpoint, "get") if isinstance(item, LazyTab) else None,
                hx_trigger=(
                    None
                    if not isinstance(item, LazyTab)
                    else "load"
                    if item.key == current
                    else f"{SHOW} once"
                ),
                css=_TAB_PANEL,
            )
            for item in items
        ],
        css=_TABS_ROOT,
    )


class Crumb(State):
    """One step of the path ``breadcrumbs`` shows.

    Parameters
    ----------
    label : str
        What the step says.
    href : Address | None
        The address the step leads to: a path, or a handler or ``Endpoint`` resolved through the
        ``routing()`` middleware. The last step is the current page and is no link, so it may have
        none; every step before it needs one.
    """

    label: Annotated[str, Verifier(named("A breadcrumb label"))]
    href: Address | None = None


@adopts_id
def breadcrumbs(
    *items: Crumb,
    label: str | None = None,
    id: str | Target | None = None,  # noqa: A002
    more_label: str | None = None,
) -> Node:
    """The path to the current page: links and the page itself last.

    The last item is the current page - marked ``aria-current="page"`` and not a link, so its
    ``href`` is not used and may be ``None``. Every item before it needs an ``href``.

    A path of more than four items with an ``id`` is folded: the first item and the last two stay,
    the ones between them go into a ``menu`` of links, in order, behind a small button of three
    dots (the menu needs the ``id`` for its own). Without an ``id``, and up to four items, every
    item is shown.

    Parameters
    ----------
    *items : Crumb
        The steps, from the top of the site to the current page; at least one.
    label : str | None
        Names the navigation for assistive technology.
    id : str | Target | None
        The identifier of the navigation, written on it - and, for a folded path, the prefix of
        the ids of the menu of the folded items (``<id>-more``, its button ``<id>-more-button``).
        Folding a path of more than four items needs it. Checked by the one rule of ids.
    more_label : str | None
        Names the button which opens the folded items - the accessible name and the tooltip of it.
        It is used only when the path folds (more than four items and an ``id``).
    """
    texts: Texts = state_of(Texts)
    label = accessible_name(
        texts.breadcrumbs_label if label is None else label, what="A breadcrumbs label"
    )
    more_label = accessible_name(
        texts.breadcrumbs_more_label if more_label is None else more_label,
        what="The more button of breadcrumbs",
    )
    if not items:
        raise MarkupError("Breadcrumbs need at least one item")

    *path, current = items
    steps: Sequence[tuple[str, Address]] = [
        (crumb.label, crumb.href) for crumb in path if crumb.href is not None
    ]
    if len(steps) != len(path):
        raise MarkupError("Every breadcrumb before the last one needs an address")

    nav_id: str | None = own_id(id, what="Breadcrumbs id")

    def link(step: tuple[str, Address], /) -> Node:
        text, href = step
        return htmx.li(htmx.a(text, href=address_for(href, "get")), css=_BREADCRUMB)

    # the first step and the last two (the one before the current page, and the page) stay shown
    folded: Sequence[tuple[str, Address]] = (
        steps[1:-1] if len(items) > _CRUMBS_SHOWN and nav_id is not None else []
    )
    shown: Sequence[Node] = (
        [link(step) for step in steps]
        if not folded
        else [
            link(steps[0]),
            htmx.li(
                menu_with_button(
                    icon("more", size="small"),
                    *[MenuLink(label=text, href=href) for text, href in folded],
                    id=f"{nav_id}-more",
                    styles=[*icon_button_styles("ghost", "small"), _BREADCRUMB_MORE_BUTTON],
                    align="start",
                    name=more_label,
                ),
                css=[_BREADCRUMB, _BREADCRUMB_MORE],
            ),
            link(steps[-1]),
        ]
    )
    return htmx.nav(
        htmx.ol(
            shown,
            htmx.li(
                htmx.span(current.label, aria_current="page"),
                css=_BREADCRUMB,
            ),
            css=_BREADCRUMBS,
        ),
        id=nav_id,
        aria_label=label,
    )


def back_link(label: str | None = None, *, href: Address | None = None) -> Node:
    """A link to the screen above this one, for ``header_bar(leading=...)``: a chevron pointing
    back - to the right where the text runs from the right - and the ``label``.

    Parameters
    ----------
    label : str | None
        What the link says, ``None`` being ``back_link_label`` of ``Texts`` (``Back``).
    href : Address | None
        Where it leads: an address - a path, or a handler or ``Endpoint`` resolved through the
        ``routing()`` middleware. ``None`` is the parent of the declared ``screen`` which serves
        the request (``screen(path, parent=...)``), its address written from the parameters of the
        one shown.

    Raises
    ------
    MarkupError
        When ``href`` is not given and there is no parent: the screen has none, or no declared
        screen serves the request.
    """
    return htmx.a(
        icon("chevron-left", size="small"),
        accessible_name(
            state_of(Texts).back_link_label if label is None else label, what="A back link"
        ),
        href=address_for(parent_screen() if href is None else href, "get"),
        # the chevron points back in the direction of the text
        data={MIRRORED: ""},
        css=_BACK_LINK,
    )


def load_more(
    *,
    endpoint: Address,
    label: str | None = None,
    auto: bool = True,
    container: Literal["div", "li", "tr"] = "div",
    columns: int = 1,
) -> Node:
    """A button which loads the next items of a list, and by itself when it scrolls into view.

    The ``endpoint`` is an address - a path, or a handler or ``Endpoint`` resolved through the
    ``routing()`` middleware. It answers with the next items followed by a new ``load_more`` - or
    with nothing but the items at the end - and the answer replaces the button's wrapper. It is
    always a
    button, so the keyboard reaches it whether or not ``auto`` loads on intersection
    (``auto=False`` for the click alone). A click is dropped while the previous request runs.

    The button sits in a wrapper which is valid where it is put: ``div`` after the items of a
    ``div``, ``li`` at the end of a ``ul`` or ``ol``, ``tr`` (with one ``td`` spanning ``columns``
    columns, which only ``tr`` uses) at the end of a table body. The answer's items and its next
    ``load_more`` should be of the same kind.

    When the button held the focus as it was activated (by the keyboard, or a click which focused
    it), the client script moves the focus, which the swap would drop, to the first item of the
    answer - the item itself when it has no control of its own - or to the main content when the
    answer holds none. A load by scrolling, or one while the focus is elsewhere, never moves the
    focus."""
    texts: Texts = state_of(Texts)
    label = accessible_name(
        texts.load_more_label if label is None else label, what="A load more button"
    )
    if container not in ("div", "li", "tr"):
        raise MarkupError(f"Unknown load_more container: {container!r}")

    if columns < 1:
        raise MarkupError("load_more spans at least one column")

    more: Node = button(
        label,
        Action(
            endpoint=endpoint,
            method="get",
            # the wrapper is what the answer replaces, so no empty element stays behind
            target=f"closest {container}",
            swap="outerHTML",
            trigger="click, intersect once" if auto else "click",
        ),
        variant="secondary",
        block=True,
        data={LOAD_MORE: ""},
    )
    match container:
        case "div":
            return htmx.div(more)

        case "li":
            return htmx.li(more)

        case "tr":
            return htmx.tr(htmx.td(more, colspan=columns))
