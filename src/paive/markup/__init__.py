from paive.markup._elements import Body, Head, HxAttributes
from paive.markup._errors import MarkupError
from paive.markup._htmx import (
    HtmxRequest,
    document_response,
    html_response,
    htmx,
)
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
)
from paive.markup._nodes import (
    Child,
    Comment,
    Document,
    Element,
    Fragment,
    InlineScript,
    InlineSources,
    InlineStyle,
    JsonScript,
    Node,
    render,
)
from paive.markup._nodes import seal as _seal
from paive.markup._style import Rule, Style, Styles, check_declaration
from paive.markup._svg import svg
from paive.markup._urls import UrlPolicy, check_url
from paive.markup._values import JsonValue, check_identifier

__all__ = (
    "Body",
    "Child",
    "Comment",
    "Document",
    "Element",
    "Fragment",
    "Head",
    "HtmxRequest",
    "HxAttributes",
    "InlineScript",
    "InlineSources",
    "InlineStyle",
    "Intersection",
    "JsonScript",
    "JsonValue",
    "Location",
    "MarkupError",
    "Node",
    "Poll",
    "PushUrl",
    "Redirect",
    "ReplaceUrl",
    "Rule",
    "ScrollTo",
    "Style",
    "Styles",
    "Swap",
    "SwapStyle",
    "Trigger",
    "UrlPolicy",
    "check_declaration",
    "check_identifier",
    "check_url",
    "document_response",
    "html_response",
    "htmx",
    "render",
    "svg",
)

# everything which is an element is defined by now
_seal()
