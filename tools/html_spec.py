"""Curated description of HTML for the markup library: what each attribute holds.

The element and attribute names come from the MDN snapshot (``html_snapshot.json``), filtered to
what is standard and current. This module adds what the snapshot does not know - the value of
every attribute - and removes what the library refuses. ``generate_markup.py`` combines them.

What an attribute holds is a ``Kind`` of ``paive.markup._kinds`` itself, the class which checks
and writes its value at runtime and states the type of it for the generated functions. The
generator writes each one into ``_spec.py`` as it is given here.
"""

from collections.abc import Mapping, MutableMapping, Sequence
from typing import Final

from paive.markup._attributes import TagContent
from paive.markup._kinds import (
    Boolean,
    Choice,
    Confirm,
    Content,
    EventKind,
    Flag,
    HistoryUrlKind,
    HxConfig,
    HxHeaders,
    Identifier,
    Ids,
    ImageSet,
    Integer,
    Json,
    Kind,
    Number,
    OobSwap,
    SelectOob,
    Selector,
    SwapKind,
    Switch,
    SyncKind,
    Text,
    Tokens,
    TriggerKind,
    Url,
    UrlList,
    Value,
)

# elements which are not offered. style: inline styles are refused by the content security policy of the pages
EXCLUDED_ELEMENTS: Final = frozenset({"style"})

# attributes which are never offered: inline styles, inline documents, non standard attributes
EXCLUDED_ATTRIBUTES: Final = frozenset({"style", "srcdoc", "webkitdirectory"})

# the snapshot models some attributes as separate features, or misses them
ADDED_ATTRIBUTES: Final[Mapping[str, Sequence[str]]] = {
    "input": ("type", "value", "list", "height", "width"),
    "meta": ("media", "property"),
    "html": (),
}

# elements which are not HTML but which htmx 4 reads, with the function which makes them
EXTRA_ELEMENTS: Final[Mapping[str, str]] = {"hx-partial": "partial"}

# what an element holds, by tag - the one place it is written. An element not listed holds anything.
# void: nothing and no end tag. text: text which is not markup, only text may be given. empty:
# an end tag and no content at all - a script has no body, as inline code is refused
ELEMENT_CONTENT: Final[Mapping[str, TagContent]] = {
    "area": "void",
    "base": "void",
    "br": "void",
    "col": "void",
    "embed": "void",
    "hr": "void",
    "img": "void",
    "input": "void",
    "link": "void",
    "meta": "void",
    "source": "void",
    "track": "void",
    "wbr": "void",
    "title": "text",
    "textarea": "text",
    "option": "text",
    "iframe": "empty",
    "script": "empty",
}

# attributes which have to be given. A script has no body, so it needs a source
REQUIRED_ATTRIBUTES: Final[Mapping[str, Sequence[str]]] = {
    "img": ("alt",),
    "iframe": ("sandbox",),
    "html": ("lang",),
    "script": ("src",),
    "link": ("rel",),
}

_REFERRER = Choice(
    values=(
        "no-referrer",
        "no-referrer-when-downgrade",
        "origin",
        "origin-when-cross-origin",
        "same-origin",
        "strict-origin",
        "strict-origin-when-cross-origin",
        "unsafe-url",
    )
)
_METHODS = Choice(values=("get", "post", "dialog"))
_ENCODINGS = Choice(
    values=("application/x-www-form-urlencoded", "multipart/form-data", "text/plain")
)
_TRUE_FALSE = Choice(values=("true", "false"))
_SANDBOX = Tokens(
    values=(
        "allow-downloads",
        "allow-forms",
        "allow-modals",
        "allow-orientation-lock",
        "allow-pointer-lock",
        "allow-popups",
        "allow-popups-to-escape-sandbox",
        "allow-presentation",
        "allow-same-origin",
        "allow-scripts",
        "allow-storage-access-by-user-activation",
        "allow-top-navigation",
        "allow-top-navigation-by-user-activation",
        "allow-top-navigation-to-custom-protocols",
    ),
    keep_empty=True,
)
_INPUT_TYPES = Choice(
    values=(
        "button",
        "checkbox",
        "color",
        "date",
        "datetime-local",
        "email",
        "file",
        "hidden",
        "image",
        "month",
        "number",
        "password",
        "radio",
        "range",
        "reset",
        "search",
        "submit",
        "tel",
        "text",
        "time",
        "url",
        "week",
    )
)

# global attributes, accepted by every element
GLOBAL_ATTRIBUTES: Final[Mapping[str, Kind]] = {
    "accesskey": Text(),
    "autocapitalize": Choice(values=("none", "off", "on", "sentences", "words", "characters")),
    "autocorrect": Choice(values=("on", "off")),
    "autofocus": Boolean(),
    "class": Tokens(),
    "contenteditable": Choice(values=("true", "false", "plaintext-only")),
    "dir": Choice(values=("ltr", "rtl", "auto")),
    "draggable": _TRUE_FALSE,
    "enterkeyhint": Choice(values=("enter", "done", "go", "next", "previous", "search", "send")),
    "exportparts": Text(),
    "hidden": Flag(values=("until-found",)),
    "id": Identifier(),
    "inert": Boolean(),
    "inputmode": Choice(
        values=("none", "text", "tel", "url", "email", "numeric", "decimal", "search")
    ),
    "is": Identifier(),
    "lang": Text(),
    "nonce": Identifier(),
    "part": Tokens(),
    "popover": Flag(values=("auto", "manual", "hint")),
    "itemid": Url(policy="resource"),
    "itemprop": Tokens(),
    "itemref": Ids(),
    "itemscope": Boolean(),
    "itemtype": UrlList(policy="resource"),
    "slot": Identifier(),
    "spellcheck": _TRUE_FALSE,
    "tabindex": Integer(),
    "title": Content(),
    "translate": Choice(values=("yes", "no")),
    "writingsuggestions": _TRUE_FALSE,
}

ROLES: Final = (
    "alert alertdialog application article banner blockquote button caption cell checkbox code "
    "columnheader combobox complementary contentinfo definition deletion dialog directory document "
    "emphasis feed figure form generic grid gridcell group heading img insertion link list listbox "
    "listitem log main marquee math menu menubar menuitem menuitemcheckbox menuitemradio meter "
    "navigation none note option paragraph presentation progressbar radio radiogroup region row "
    "rowgroup rowheader scrollbar search searchbox separator slider spinbutton status strong "
    "subscript superscript switch tab table tablist tabpanel term textbox time timer toolbar "
    "tooltip tree treegrid treeitem image"
).split()

ARIA_ATTRIBUTES: Final[Mapping[str, Kind]] = {
    "role": Tokens(values=tuple(ROLES)),
    "aria-activedescendant": Identifier(),
    "aria-atomic": Switch(),
    "aria-autocomplete": Choice(values=("inline", "list", "both", "none")),
    "aria-braillelabel": Content(),
    "aria-brailleroledescription": Content(),
    "aria-busy": Switch(),
    "aria-checked": Choice(values=("true", "false", "mixed")),
    "aria-colcount": Integer(minimum=-1),
    "aria-colindex": Integer(minimum=1),
    "aria-colindextext": Content(),
    "aria-colspan": Integer(minimum=1),
    "aria-controls": Ids(),
    "aria-current": Choice(values=("page", "step", "location", "date", "time", "true", "false")),
    "aria-describedby": Ids(),
    "aria-description": Content(),
    "aria-details": Ids(),
    "aria-disabled": Switch(),
    "aria-errormessage": Ids(),
    "aria-expanded": Switch(),
    "aria-flowto": Ids(),
    "aria-haspopup": Choice(values=("true", "false", "menu", "listbox", "tree", "grid", "dialog")),
    "aria-hidden": Switch(),
    "aria-invalid": Choice(values=("grammar", "false", "spelling", "true")),
    "aria-keyshortcuts": Text(),
    "aria-label": Content(),
    "aria-labelledby": Ids(),
    "aria-level": Integer(minimum=1),
    "aria-live": Choice(values=("assertive", "off", "polite")),
    "aria-modal": Switch(),
    "aria-multiline": Switch(),
    "aria-multiselectable": Switch(),
    "aria-orientation": Choice(values=("horizontal", "vertical", "undefined")),
    "aria-owns": Ids(),
    "aria-placeholder": Content(),
    "aria-posinset": Integer(minimum=1),
    "aria-pressed": Choice(values=("true", "false", "mixed")),
    "aria-readonly": Switch(),
    "aria-relevant": Tokens(values=("additions", "all", "removals", "text")),
    "aria-required": Switch(),
    "aria-roledescription": Content(),
    "aria-rowcount": Integer(minimum=-1),
    "aria-rowindex": Integer(minimum=1),
    "aria-rowindextext": Content(),
    "aria-rowspan": Integer(minimum=0),
    "aria-selected": Switch(),
    "aria-setsize": Integer(minimum=-1),
    "aria-sort": Choice(values=("ascending", "descending", "none", "other")),
    "aria-valuemax": Number(),
    "aria-valuemin": Number(),
    "aria-valuenow": Number(),
    "aria-valuetext": Content(),
}

# htmx 4, as shipped in paive/htmx.min.js. hx-on is left out - it is code. hx-status:* is given
# as a mapping, see ``hx_status``. The extension attributes are the ones of paive/hx-sse.min.js,
# which paive bundles (hx-sse:connect, hx-sse:close - see below); no other extension is

HTMX_ATTRIBUTES: Final[MutableMapping[str, Kind]] = {
    "hx-action": Url(policy="resource"),
    "hx-boost": Switch(),
    "hx-config": HxConfig(),
    "hx-confirm": Confirm(),
    "hx-delete": Url(policy="resource"),
    "hx-disable": Selector(),
    "hx-encoding": _ENCODINGS,
    "hx-get": Url(policy="resource"),
    "hx-headers": HxHeaders(),
    "hx-history-elt": Boolean(),
    "hx-ignore": Boolean(),
    "hx-include": Selector(),
    "hx-indicator": Selector(),
    "hx-method": Choice(values=("get", "post", "put", "patch", "delete", "query")),
    "hx-morph-skip": Boolean(),
    "hx-morph-skip-children": Boolean(),
    "hx-patch": Url(policy="resource"),
    "hx-post": Url(policy="resource"),
    "hx-preserve": Boolean(),
    "hx-push-url": HistoryUrlKind(),
    "hx-put": Url(policy="resource"),
    "hx-query": Url(policy="resource"),
    "hx-replace-url": HistoryUrlKind(),
    "hx-select": Selector(),
    "hx-select-oob": SelectOob(),
    "hx-swap": SwapKind(),
    "hx-swap-oob": OobSwap(),
    "hx-sync": SyncKind(),
    "hx-target": Selector(),
    "hx-trigger": TriggerKind(),
    "hx-validate": Switch(),
    "hx-vals": Json(),
}

# htmx 4 inheritance is explicit: hx-target:inherited on a parent applies to its children. These
# are read on the element itself only, never looked up through its parents
_NOT_INHERITED: Final = frozenset(
    {
        "hx-history-elt",
        "hx-ignore",
        "hx-morph-skip",
        "hx-morph-skip-children",
        "hx-preserve",
        "hx-swap-oob",
    }
)
HTMX_ATTRIBUTES.update(
    {
        f"{name}:inherited": kind
        for name, kind in list(HTMX_ATTRIBUTES.items())
        if name not in _NOT_INHERITED
    }
)

# the attributes of the hx-sse extension, bundled with htmx. Read on the element itself, never
# inherited
HTMX_ATTRIBUTES.update(
    {
        "hx-sse:connect": Url(policy="resource"),
        "hx-sse:close": EventKind(),
    }
)

# what an attribute holds, unless an element says otherwise
ATTRIBUTES: Final[Mapping[str, Kind]] = {
    "abbr": Content(),
    "accept": Text(),
    "accept-charset": Choice(values=("UTF-8",)),
    "action": Url(policy="resource"),
    "allow": Text(),
    "allowfullscreen": Boolean(),
    "alt": Content(),
    "as": Choice(
        values=(
            "audio",
            "document",
            "embed",
            "fetch",
            "font",
            "image",
            "object",
            "script",
            "style",
            "track",
            "video",
            "worker",
        )
    ),
    "async": Boolean(),
    "autocomplete": Tokens(),
    "autoplay": Boolean(),
    "blocking": Tokens(values=("render",)),
    "capture": Choice(values=("user", "environment")),
    "charset": Choice(values=("utf-8", "UTF-8")),
    "checked": Boolean(),
    "cite": Url(policy="link"),
    "colspan": Integer(minimum=1, maximum=1000),
    "cols": Integer(minimum=1),
    "command": Choice(
        values=(
            "show-modal",
            "close",
            "request-close",
            "show-popover",
            "hide-popover",
            "toggle-popover",
        )
    ),
    "commandfor": Identifier(),
    "content": Text(),
    "controls": Boolean(),
    "controlslist": Tokens(values=("nodownload", "nofullscreen", "noremoteplayback")),
    "coords": Text(),
    "closedby": Choice(values=("any", "closerequest", "none")),
    "crossorigin": Flag(values=("anonymous", "use-credentials")),
    "data": Url(policy="resource"),
    "datetime": Text(),
    "decoding": Choice(values=("sync", "async", "auto")),
    "default": Boolean(),
    "defer": Boolean(),
    "dirname": Identifier(),
    "disablepictureinpicture": Boolean(),
    "disableremoteplayback": Boolean(),
    "disabled": Boolean(),
    "download": Flag(),
    "enctype": _ENCODINGS,
    "fetchpriority": Choice(values=("high", "low", "auto")),
    "for": Ids(),
    "form": Identifier(),
    "formaction": Url(policy="resource"),
    "formenctype": _ENCODINGS,
    "formmethod": _METHODS,
    "formnovalidate": Boolean(),
    "formtarget": Identifier(),
    "headers": Ids(),
    "height": Integer(minimum=0),
    "high": Number(),
    "href": Url(policy="link"),
    "hreflang": Identifier(),
    "http-equiv": Choice(values=("content-type", "default-style", "x-ua-compatible")),
    "imagesizes": Text(),
    "imagesrcset": ImageSet(),
    "integrity": Text(),
    "ismap": Boolean(),
    "kind": Choice(values=("subtitles", "captions", "descriptions", "chapters", "metadata")),
    "label": Content(),
    "list": Identifier(),
    "loading": Choice(values=("lazy", "eager")),
    "loop": Boolean(),
    "low": Number(),
    "max": Value(),
    "maxlength": Integer(minimum=0),
    "media": Text(),
    "method": _METHODS,
    "min": Value(),
    "minlength": Integer(minimum=0),
    "multiple": Boolean(),
    "muted": Boolean(),
    "name": Identifier(),
    "nomodule": Boolean(),
    "novalidate": Boolean(),
    "open": Boolean(),
    "optimum": Number(),
    "pattern": Text(),
    "ping": UrlList(policy="resource"),
    "placeholder": Content(),
    "property": Text(),
    "playsinline": Boolean(),
    "popovertarget": Identifier(),
    "popovertargetaction": Choice(values=("hide", "show", "toggle")),
    "poster": Url(policy="image"),
    "preload": Choice(values=("none", "metadata", "auto")),
    "readonly": Boolean(),
    "referrerpolicy": _REFERRER,
    "rel": Tokens(),
    "required": Boolean(),
    "reversed": Boolean(),
    "rows": Integer(minimum=1),
    "rowspan": Integer(minimum=0, maximum=65534),
    "sandbox": _SANDBOX,
    "scope": Choice(values=("row", "col", "rowgroup", "colgroup")),
    "selected": Boolean(),
    "shadowrootclonable": Boolean(),
    "shadowrootcustomelementregistry": Boolean(),
    "shadowrootdelegatesfocus": Boolean(),
    "shadowrootmode": Choice(values=("open", "closed")),
    "shadowrootserializable": Boolean(),
    "shape": Choice(values=("rect", "circle", "poly", "default")),
    "size": Integer(minimum=1),
    "sizes": Text(),
    "span": Integer(minimum=1, maximum=1000),
    "src": Url(policy="resource"),
    "srclang": Identifier(),
    "srcset": ImageSet(),
    "start": Integer(),
    "step": Value(),
    "target": Identifier(),
    "type": Text(),
    "usemap": Text(),
    "value": Value(),
    "width": Integer(minimum=0),
    "wrap": Choice(values=("hard", "soft")),
}

# per element: what an attribute holds there, where it differs from the default
ELEMENT_ATTRIBUTES: Final[Mapping[tuple[str, str], Kind]] = {
    ("base", "href"): Url(policy="local"),
    ("button", "type"): Choice(values=("button", "submit", "reset")),
    ("form", "autocomplete"): Choice(values=("on", "off")),
    ("img", "src"): Url(policy="image"),
    ("input", "src"): Url(policy="image"),
    ("input", "type"): _INPUT_TYPES,
    ("li", "value"): Integer(),
    ("link", "href"): Url(policy="icon"),
    ("meter", "max"): Number(),
    ("meter", "min"): Number(),
    ("meter", "value"): Number(),
    ("ol", "type"): Choice(values=("1", "a", "A", "i", "I")),
    ("progress", "max"): Number(),
    ("progress", "value"): Number(),
    ("script", "type"): Choice(values=("module",)),
}
