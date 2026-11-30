import re
from collections.abc import Mapping, Set
from typing import Final, Literal

from paive.markup._errors import MarkupError
from paive.markup._values import (
    MAX_URL_LENGTH,
    check_length,
    has_hidden_characters,
)

__all__ = (
    "UrlPolicy",
    "check_url",
)

# what an attribute holding a URL may point at:
# - link: pages, mail and phone
# - resource: sub-resources and htmx requests - http(s) and relative only
# - image: https and relative only - the policy of the pages allows no other images, so http would
#   be refused by the browser - and embedded raster images
# - icon: resource, and the empty icon - the href of every link, so http stays (a canonical
#   address may be one); the policy of the pages keeps an http icon from loading
# - local: relative only, which never leaves the site
type UrlPolicy = Literal["link", "resource", "image", "icon", "local"]

_SCHEMES: Final[Mapping[UrlPolicy, Set[str]]] = {
    "link": frozenset({"http", "https", "mailto", "tel"}),
    "resource": frozenset({"http", "https"}),
    "image": frozenset({"https"}),
    "icon": frozenset({"http", "https"}),
    "local": frozenset(),
}
# whitespace and controls are refused outright - browsers strip them before reading the scheme,
# so "java\tscript:" would otherwise turn back into a script URL
_UNSAFE: Final = re.compile(r"[\s\x00-\x1f\x7f-\x9f\\]")
_SCHEME: Final = re.compile(r"[A-Za-z][A-Za-z0-9+.\-]*")
_DATA_IMAGE: Final = re.compile(
    r"data:image/(?:png|jpeg|gif|webp|avif);base64,[A-Za-z0-9+/]+={0,2}",
)
_EMPTY_ICON: Final = "data:,"
# an embedded image is as long as the image is
_MAX_DATA_IMAGE_LENGTH: Final = 1_000_000


def check_url(value: str, policy: UrlPolicy, /, *, what: str = "URL") -> str:
    """Accept a URL which is safe to put into an attribute, refuse any other.

    Site-relative and path-relative URLs, queries and fragments pass for every policy,
    absolute ones only with a scheme the policy allows. Protocol-relative URLs, whitespace,
    control characters and backslashes never pass.

    Parameters
    ----------
    value : str
        URL to check.
    policy : UrlPolicy
        What the attribute may point at.
    what : str
        Name of the attribute, used in the error.

    Returns
    -------
    str
        The same URL.

    Raises
    ------
    MarkupError
        When the URL is not allowed.
    """
    check_length(
        value,
        _MAX_DATA_IMAGE_LENGTH if value.startswith("data:") else MAX_URL_LENGTH,
        what=what,
    )
    if _UNSAFE.search(value) is not None or has_hidden_characters(value):
        raise MarkupError(f"{what} contains whitespace, control characters or backslashes")

    if value.startswith("//"):
        raise MarkupError(f"{what} must not be protocol-relative")

    head: str = re.split(r"[/?#]", value, maxsplit=1)[0]
    if ":" not in head:
        return value  # relative

    scheme: str = head.split(":", maxsplit=1)[0]
    if _SCHEME.fullmatch(scheme) is None:
        raise MarkupError(f"{what} has an invalid scheme")

    if scheme.lower() in _SCHEMES[policy]:
        return value

    if policy == "image" and _DATA_IMAGE.fullmatch(value) is not None:
        return value

    if policy == "icon" and value == _EMPTY_ICON:
        return value

    raise MarkupError(f"{what} uses the scheme {scheme.lower()!r}, which is not allowed here")
