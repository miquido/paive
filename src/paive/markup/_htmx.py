import json
from collections.abc import Callable, Mapping, MutableMapping, MutableSet, Set
from typing import Final, Literal, TypedDict, Unpack, final
from urllib.parse import quote

from haiway import State, ctx
from starlette.requests import Request
from starlette.responses import HTMLResponse

from paive.markup._attributes import make
from paive.markup._css_spec import StyleProperties
from paive.markup._elements import Body, Elements, Head, HtmlAttributes, HxPartial
from paive.markup._errors import MarkupError
from paive.markup._htmx_values import (
    Intersection,
    Location,
    Poll,
    PushUrl,
    Redirect,
    ReplaceUrl,
    ScrollTo,
    Swap,
    SwapStyle,
    Trigger,
    check_event,
    check_selector,
    check_swap,
)
from paive.markup._nodes import (
    Child,
    Comment,
    Document,
    Fragment,
    InlineScript,
    InlineSources,
    InlineStyle,
    JsonScript,
    Node,
    Raw,
    escaped_json,
    flatten,
    render_with_sources,
)
from paive.markup._style import Style, define_style
from paive.markup._values import JsonValue, check_header, compact_json, htmx_object

__all__ = (
    "HtmxRequest",
    "document_response",
    "html_response",
    "htmx",
)

_TRIGGER_HEADER: Final = "HX-Trigger"

# what a response is, as telemetry names it - every response the library produces records its kind
# once, in the scope of the request, where it is produced
type ResponseKind = Literal["page", "fragment", "event_stream", "download"]
PAGE_RESPONSE: Final = "page"
FRAGMENT_RESPONSE: Final = "fragment"
EVENT_STREAM_RESPONSE: Final = "event_stream"
DOWNLOAD_RESPONSE: Final = "download"
RESPONSE_KIND: Final = "paive.response.kind"


def record_response(kind: ResponseKind, /) -> None:
    """Record the kind of the response being produced into the scope of the request."""
    ctx.record_info(attributes={RESPONSE_KIND: kind})


_OWNED_HEADERS: Final = frozenset({"content-type", "content-length", "x-content-type-options"})
# every response the library writes is sent with it: a browser never guesses another type
NOSNIFF: Final[Mapping[str, str]] = {"X-Content-Type-Options": "nosniff"}
# what a fragment carries unless the caller gives its own: never cached, as it may carry user
# data, and a policy under which it runs nothing when opened on its own - its inline code is
# allowed only by the policy of the page it is placed in
FRAGMENT_DEFAULTS: Final[Mapping[str, str]] = {
    "Cache-Control": "no-store",
    "Content-Security-Policy": (
        "default-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
    ),
}


def _for_header(url: str, /) -> str:
    # addresses may hold any character, headers only carry latin-1 - the rest is written escaped
    return "".join(char if char.isascii() else quote(char) for char in url)


def _navigation_headers(
    navigate: Redirect | Location | PushUrl | ReplaceUrl | Literal["refresh", "keep"] | None,
    /,
) -> Mapping[str, str]:
    headers: Mapping[str, str]
    match navigate:
        case Redirect():
            headers = {"HX-Redirect": _for_header(navigate.url)}

        case Location():
            # as JSON: htmx parses any other text as options, which a URL could smuggle in
            headers = {
                "HX-Location": json.dumps(
                    {"path": _for_header(navigate.url)},
                    separators=(",", ":"),
                )
            }

        case PushUrl():
            headers = {"HX-Push-Url": _for_header(navigate.url)}

        case ReplaceUrl():
            headers = {"HX-Replace-Url": _for_header(navigate.url)}

        case "refresh":
            headers = {"HX-Refresh": "true"}

        case "keep":
            headers = {"HX-Push-Url": "false"}

        case None:
            headers = {}

        case _:
            raise MarkupError(
                "Navigation is a Redirect, a Location, a PushUrl, a ReplaceUrl, 'refresh' or 'keep'"
            )

    return headers


class SwapModifiers(TypedDict, total=False):
    """Modifiers of ``htmx.swap``."""

    swap_delay: str
    settle_delay: str
    transition: bool
    ignore_title: bool
    scroll: Literal["top", "bottom"] | ScrollTo
    show: Literal["top", "bottom"] | ScrollTo
    strip: bool
    focus_scroll: bool
    swap_empty: bool
    target: str
    fade: str


class TriggerModifiers(TypedDict, total=False):
    """Modifiers of ``htmx.trigger``."""

    once: bool
    changed: bool
    prevent: bool
    stop: bool
    consume: bool
    halt: bool
    capture: bool
    passive: bool
    delay: str
    throttle: str
    from_: str
    target: str


class HtmxRequest(State):
    """What htmx tells about the request it makes, read from its headers.

    Parameters
    ----------
    partial : bool
        The response replaces a part of the page - not the body, nor a selection of the response.
    boosted : bool
        The request comes from a boosted link or form.
    history_restore : bool
        The request restores a page after history navigation.
    current_url : str | None
        Address of the page which makes the request.
    target : str | None
        The element the response is placed in, as htmx describes it - ``tag#id``.
    source : str | None
        Description of the element which issued the request.
    """

    partial: bool
    boosted: bool = False
    history_restore: bool = False
    current_url: str | None = None
    target: str | None = None
    source: str | None = None


def _given_headers(headers: Mapping[str, str] | None, /) -> Mapping[str, str]:
    # what the caller gives never includes what the response sets itself: its content headers and
    # every ``HX-*`` one, which ``htmx.respond`` writes from checked values
    given: Mapping[str, str] = dict(
        check_header(name, value) for name, value in (headers or {}).items()
    )
    lowered: MutableSet[str] = set()
    for name in given:
        if name.lower().startswith("hx-") or name.lower() in _OWNED_HEADERS:
            raise MarkupError(f"Header {name} is set by the response itself, not given")

        # header names are not case sensitive - two of them would be one header, the later winning
        if name.lower() in lowered:
            raise MarkupError(f"Header {name} is given twice, with names differing only in case")

        lowered.add(name.lower())

    return given


def _trigger_header(trigger: str | Mapping[str, JsonValue], /) -> str:
    if isinstance(trigger, str):
        return check_event(trigger, what="trigger")

    # json would write a key of another type as text: ``True`` as the event ``true``
    for event in trigger:
        if not isinstance(event, str):  # pyright: ignore[reportUnnecessaryIsInstance]
            raise MarkupError("Trigger events are named by text")

    text: str = compact_json(trigger, what="The data of a trigger")
    # the limit and the names are checked on what was written, parsed as htmx reads it: nothing
    # reads the header after, and a container may read differently each time it is read
    for event in htmx_object(text, what="The data of a trigger"):
        check_event(event, what="trigger")

    return text


def _response(
    markup: str,
    status_code: int,
    headers: Mapping[str, str],
    /,
) -> HTMLResponse:
    # everything leaving is checked once more, the headers the response writes itself included
    checked: Mapping[str, str] = dict(check_header(name, value) for name, value in headers.items())
    response = HTMLResponse(markup, status_code=status_code, headers=checked)
    response.headers.update(NOSNIFF)
    return response


def _fragment_response(
    node: Node,
    status_code: int,
    given: Mapping[str, str],
    /,
) -> HTMLResponse:
    if isinstance(node, Document):
        raise MarkupError("A document is sent with document_response, under its policy")

    # the policy of a fragment allows no inline code, and the page's allows only what the page
    # held when it was made - so a fragment carrying some would be blocked, found in the same pass
    markup, sources = render_with_sources(node)
    if sources.scripts or sources.styles:
        raise MarkupError(
            "A fragment cannot carry inline scripts or styles: the policy of the page blocks "
            "them - put the inline code in the page"
        )

    named: Set[str] = {name.lower() for name in given}
    defaults: Mapping[str, str] = {
        name: value for name, value in FRAGMENT_DEFAULTS.items() if name.lower() not in named
    }
    response: HTMLResponse = _response(markup, status_code, {**defaults, **given})
    record_response(FRAGMENT_RESPONSE)
    return response


def html_response(
    node: Node,
    /,
    *,
    status_code: int = 200,
    headers: Mapping[str, str] | None = None,
) -> HTMLResponse:
    """Render a fragment as a response, completely before any of it is sent.

    A node which cannot be rendered fails the request - a streamed response would send a status
    and part of the page first, and end up truncated. A whole page is not sent with this: it needs
    its content security policy, see ``document_response``.

    Parameters
    ----------
    node : Node
        What to render, a ``Document`` is refused.
    status_code : int
        Status of the response.
    headers : Mapping[str, str] | None
        Additional headers. Content type and length, ``X-Content-Type-Options`` and every
        ``HX-*`` header are set by the response itself and refused here. ``Cache-Control`` and
        ``Content-Security-Policy`` given replace the defaults.

    Returns
    -------
    HTMLResponse
        The response, with ``X-Content-Type-Options: nosniff`` and, unless given,
        ``Cache-Control: no-store`` and a policy which runs nothing when the fragment is opened
        on its own.

    Raises
    ------
    MarkupError
        When the node is a ``Document``, cannot be rendered or holds an ``InlineScript`` or
        ``InlineStyle`` - the policy of the page blocks inline code a fragment brings, so it
        belongs in the page - or a header is refused.
    """
    return _fragment_response(node, status_code, _given_headers(headers))


def document_response(
    document: Document,
    /,
    *,
    policy: Callable[[InlineSources], str],
    status_code: int = 200,
    headers: Mapping[str, str] | None = None,
) -> HTMLResponse:
    """Render a whole page as a response, which always carries its content security policy.

    The only way to send a ``Document``. ``policy`` makes the ``Content-Security-Policy`` header
    from the inline scripts and styles the document holds (``Document.inline_sources``), so what
    the page allows is what it contains. The page is rendered completely first, as in
    ``html_response``.

    Parameters
    ----------
    document : Document
        The page to render.
    policy : Callable[[InlineSources], str]
        Makes the policy from the hashes of the inline code of the page.
    status_code : int
        Status of the response.
    headers : Mapping[str, str] | None
        Additional headers - not the policy, which is made from ``policy``, nor the ones the
        response sets itself (content type and length, ``X-Content-Type-Options``, ``HX-*``).

    Returns
    -------
    HTMLResponse
        The response, with ``X-Content-Type-Options: nosniff`` and the policy.

    Raises
    ------
    MarkupError
        When the page cannot be rendered, or a header is refused - the policy among them.
    """
    if any(name.lower() == "content-security-policy" for name in (headers or {})):
        raise MarkupError("The policy of a page is made by its policy function, not given")

    # the policy allows exactly the inline code written - found in the same pass which writes it
    markup, sources = render_with_sources(document)
    response: HTMLResponse = _response(
        markup,
        status_code,
        {**_given_headers(headers), "Content-Security-Policy": policy(sources)},
    )
    record_response(PAGE_RESPONSE)
    return response


@final
class htmx(Elements):
    """Everything to write the HTML of a page, built on htmx: the elements and the helpers.

    Each element is a function taking children as positional arguments and attributes as
    keywords, for example ``htmx.a("Home", href="/", hx_get="nav")``. Attribute names are the
    HTML ones with underscores in place of hyphens, and a trailing underscore where Python needs
    one: ``class_``, ``for_``, ``aria_label``, ``hx_swap``. The type checker knows which
    attributes each element takes and what they hold; anything else raises ``MarkupError``.
    """

    @staticmethod
    def document(
        head: Head,
        body: Body,
        /,
        **attributes: Unpack[HtmlAttributes],
    ) -> Document:
        """Prepare a complete page, which is rendered with its doctype.

        Nothing is added to what is given - the scripts and styles a page needs are the business of
        whatever assembles it.

        Parameters
        ----------
        head : Head
            The head of the page.
        body : Body
            The body of the page.
        **attributes : Unpack[HtmlAttributes]
            Attributes of the ``html`` element. ``lang`` is required.

        Returns
        -------
        Document
            The page.
        """
        if not isinstance(head, Head) or not isinstance(body, Body):  # pyright: ignore[reportUnnecessaryIsInstance]
            raise MarkupError("A document is made of a head and a body")

        return make(Document, root=Elements.html(head, body, **attributes))

    @staticmethod
    def fragment(*children: Child) -> Fragment:
        """Siblings which have no element around them.

        Written one after another where it stands; inside another element or fragment it is
        spliced into its parent.

        Parameters
        ----------
        *children : Child
            Nodes, and sequences of them (lists, tuples) at any depth, which are flattened.

        Returns
        -------
        Fragment
            The siblings, as one node.

        Raises
        ------
        MarkupError
            When a child is not a node, or there are too many or they are nested too deeply.
        """
        return make(Fragment, children=flatten(children, splice=True))

    @staticmethod
    def inline_script(code: str, /, *, data: Mapping[str, str] | None = None) -> InlineScript:
        """A classic script written into the page, allowed by the policy by its hash.

        ``data`` becomes ``data-*`` attributes, which the script reads from
        ``document.currentScript.dataset``: keys have to be valid ``data-*`` names (not starting
        with ``hx``) and values text, which is scrubbed as in any attribute. The body is refused
        when empty, over 524288 characters, or holding a carriage return, ``</script`` or ``<!--``.
        The page response derives the content security
        policy from the document, see ``Document.inline_sources``.
        """
        return make(InlineScript, code=code, data=data or {})

    @staticmethod
    def inline_style(css: str, /) -> InlineStyle:
        """A style element written into the page, allowed by the policy by its hash."""
        return make(InlineStyle, css=css)

    @staticmethod
    def comment(text: str, /) -> Comment:
        """An HTML comment, written as ``<!--text-->``.

        Parameters
        ----------
        text : str
            What the comment says. It must not hold ``--`` or ``<!``, start with ``>`` or ``->``,
            end with ``-``, or hold a closing ``noscript`` tag.

        Returns
        -------
        Comment
            The comment.

        Raises
        ------
        MarkupError
            When the text is refused for any of the reasons above.
        """
        return make(Comment, text=text)

    @staticmethod
    def unsafe(markup: str, /) -> Raw:
        """Markup which is written as it is, without escaping.

        The one way around escaping. Use it only for markup which is trusted, never for anything
        which comes from a user or a data store.
        """
        return Raw(markup=markup)

    @staticmethod
    def json_script(identifier: str, data: JsonValue, /) -> JsonScript:
        """Data for the scripts of the page: a script element which browsers do not run."""
        return make(JsonScript, identifier=identifier, data=escaped_json(data))

    @staticmethod
    def style(
        declarations: Mapping[str, str | int | float] | None = None,
        /,
        *,
        when: Mapping[str, Mapping[str, str | int | float]] | None = None,
        media: Mapping[str, Mapping[str, str | int | float]] | None = None,
        starting: Mapping[str, Mapping[str, str | int | float]] | None = None,
        **properties: Unpack[StyleProperties],
    ) -> Style:
        """Define a style in code, to be given to elements as ``css=``.

        Properties are keywords with underscores for hyphens, states and media conditions are
        mappings, which take the names as CSS writes them::

            card = htmx.style(
                padding="1rem",
                background="var(--pv-surface)",
                when={":hover": {"box-shadow": "var(--pv-shadow)"}},
                media={"(max-width: 900px)": {"padding": "0.5rem"}},
            )
            htmx.div("...", css=card)

        Only properties of CSS are accepted, and numbers only where CSS reads them without a
        unit (``opacity``, ``z-index``...) or are ``0`` - ``width="10rem"``, not ``width=10``. A
        property is given once: ``{"font-size": ...}`` together with ``font_size=`` is refused.

        ``starting`` gives the values a newly shown element starts its transitions from (CSS
        ``@starting-style``), by what follows the class in the selector, ``""`` for the class
        itself: ``htmx.style(opacity=1, transition="opacity 0.2s", starting={"": {"opacity": 0}})``
        fades an element in when it is added or shown.

        A style is a plain value, named by what it holds, so it may be a module constant. The
        content security policy allows no inline styles: the application declares the styles it
        uses as ``Styles`` state, which are served with the stylesheet of the pages.
        """
        return define_style(declarations, when=when, media=media, starting=starting, **properties)

    @staticmethod
    def swap(style: SwapStyle = "innerHTML", /, **modifiers: Unpack[SwapModifiers]) -> Swap:
        """The value of ``hx_swap``: a swap style with modifiers.

        Parameters
        ----------
        style : SwapStyle
            How the response is placed, ``innerHTML`` by default.
        **modifiers : Unpack[SwapModifiers]
            Delays, transition, scrolling and the other modifiers of a swap, each checked when made.
            ``fade`` (such as ``"200ms"``) is paive's own: the page script fades what the swap
            places in, or what a ``delete`` takes out before it leaves, as ``update`` does with a
            ``transition`` - see ``Swap``.

        Returns
        -------
        Swap
            The value, written as htmx reads it when given to ``hx_swap`` or ``reswap``.

        Raises
        ------
        MarkupError
            When the style or a modifier is not valid.
        """
        return make(Swap, style=style, **modifiers)

    @staticmethod
    def place(target: str, /, *children: Child, swap: SwapStyle | Swap = "innerHTML") -> HxPartial:
        """Content placed into a target of its own, whatever the main swap does.

        Renders ``<hx-partial hx-target=... hx-swap=...>``: htmx 4 places each partial of a
        response into its ``target`` with its ``swap``, after the main swap. A response may carry
        several, each for another element - ``place("#row-3", swap="delete")`` removes one. Prefer
        it to ``hx_swap_oob``.

        Parameters
        ----------
        target : str
            Selector of the element to place the children in.
        *children : Child
            What to place.
        swap : SwapStyle | Swap
            How it is placed.
        """
        return htmx.partial(
            *children,
            hx_target=check_selector(target, what="target"),
            hx_swap=swap,
        )

    @staticmethod
    def trigger(event: str | Intersection, /, **modifiers: Unpack[TriggerModifiers]) -> Trigger:
        """A trigger of ``hx_trigger``: an event with modifiers.

        Parameters
        ----------
        event : str | Intersection
            Name of the event which triggers the request, checked as any event name, or an
            ``Intersection``: ``intersect`` or ``revealed`` with the options of its observer,
            such as ``Intersection(event="revealed", threshold="0.5")``.
        **modifiers : Unpack[TriggerModifiers]
            ``once``, ``delay``, ``throttle``, ``from_`` and the other modifiers of a trigger, each
            checked when made.

        Returns
        -------
        Trigger
            The value, written as htmx reads it when given to ``hx_trigger``.

        Raises
        ------
        MarkupError
            When the event or a modifier is not valid.
        """
        return make(Trigger, event=event, **modifiers)

    @staticmethod
    def every(interval: str, /) -> Poll:
        """A trigger of ``hx_trigger`` which polls at an interval such as ``2s``."""
        return make(Poll, every=interval)

    @staticmethod
    def request(request: Request, /) -> HtmxRequest | None:
        """What htmx tells about the request, ``None`` when it did not come from htmx."""
        headers = request.headers
        if headers.get("HX-Request") != "true":
            return None

        return HtmxRequest(
            partial=headers.get("HX-Request-Type") != "full",
            boosted=headers.get("HX-Boosted") == "true",
            history_restore=headers.get("HX-History-Restore-Request") == "true",
            current_url=headers.get("HX-Current-URL"),
            target=headers.get("HX-Target"),
            source=headers.get("HX-Source"),
        )

    @staticmethod
    def respond(
        node: Node,
        /,
        *,
        status_code: int = 200,
        headers: Mapping[str, str] | None = None,
        navigate: (
            Redirect | Location | PushUrl | ReplaceUrl | Literal["refresh", "keep"] | None
        ) = None,
        retarget: str | None = None,
        reswap: SwapStyle | Swap | None = None,
        reselect: str | None = None,
        trigger: str | Mapping[str, JsonValue] | None = None,
    ) -> HTMLResponse:
        """Render a node as a response which tells htmx what to do with it.

        Parameters
        ----------
        node : Node
            What to render - a fragment, a ``Document`` is refused.
        status_code : int
            Status of the response.
        headers : Mapping[str, str] | None
            Additional headers, never ``HX-*`` ones: those are written from the arguments below.
        As in ``html_response``, ``Cache-Control`` and ``Content-Security-Policy`` given replace
        the defaults.
        navigate : Redirect | Location | PushUrl | ReplaceUrl | Literal["refresh", "keep"] | None
            Where the browser goes, or what happens to its address: ``Redirect`` sends it to an
            address, ``Location`` navigates without a full page load, ``"refresh"`` reloads the
            page, ``PushUrl`` pushes an address as a new history entry, ``ReplaceUrl`` replaces
            the current entry, ``"keep"`` leaves the address as it is even where ``hx_push_url``
            or boosting would push one. The last three take the place of the ``hx_push_url`` and
            ``hx_replace_url`` of the request.
        retarget : str | None
            Selector of the element to place the response in.
        reswap : SwapStyle | Swap | None
            How the response is placed.
        reselect : str | None
            Selector of the part of the response to use.
        trigger : str | Mapping[str, JsonValue] | None
            Event to fire in the browser, with details when given as a mapping.

        Returns
        -------
        HTMLResponse
            The response.

        Raises
        ------
        MarkupError
            As ``html_response`` - a ``Document`` or inline code in the node, a header refused -
            and when an argument above is not valid: a navigation of another kind, a selector,
            swap or trigger which is malformed.
        """
        given: Mapping[str, str] = _given_headers(headers)
        extra: MutableMapping[str, str] = dict(_navigation_headers(navigate))

        if retarget is not None:
            extra["HX-Retarget"] = check_selector(retarget, what="retarget")

        if reswap is not None:
            # checked as text either way - a Swap was checked per field when made, the whole is
            # checked once more here
            extra["HX-Reswap"] = check_swap(reswap.text() if isinstance(reswap, Swap) else reswap)

        if reselect is not None:
            extra["HX-Reselect"] = check_selector(reselect, what="reselect")

        if trigger is not None:
            extra[_TRIGGER_HEADER] = _trigger_header(trigger)

        return _fragment_response(node, status_code, {**given, **extra})
