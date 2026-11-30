import json
import re
from collections.abc import Callable, Mapping, MutableMapping, MutableSequence, Sequence
from typing import TYPE_CHECKING, Final, Literal, cast

from haiway import Map, State, ValidationError, Verifying

from paive.markup._errors import MarkupError
from paive.markup._htmx_values import check_settings, check_status
from paive.markup._kinds import Kind
from paive.markup._style import Style
from paive.markup._values import scrubbed

if TYPE_CHECKING:  # nodes depend on the spec, which depends on this
    from paive.markup._nodes import Node

__all__ = (
    "TagContent",
    "TagSpec",
    "attributes_verifier",
    "build_attributes",
    "children_verifier",
    "make",
)

type Attributes = Mapping[str, str | bool]

_DATA_KEY: Final = re.compile(r"[a-z][a-z0-9\-]*")
_STATUS_KEY: Final = re.compile(r"[0-9]{3}|[0-9]xx|[0-9]{2}x")
_DATA_PREFIX: Final = "data-"
_STATUS_PREFIX: Final = "hx-status:"
_NOOPENER: Final = "noopener"
_HTMX_PREFIXES: Final = ("hx", "htmx")


# what an element may hold: nothing and no end tag (``void``), nothing but with an end tag
# (``empty``), text only (``text``), or anything (``any``)
type TagContent = Literal["void", "empty", "text", "any"]


class TagSpec(State):
    """What the standard allows on an element, which the functions and verifiers follow.

    Parameters
    ----------
    tag : str
        Name of the element.
    content : TagContent
        What the element holds: ``"void"`` nothing, no end tag; ``"empty"`` nothing, with an end
        tag; ``"text"`` text only; ``"any"`` any nodes.
    attributes : Mapping[str, Kind]
        Attributes the element accepts, with what each holds.
    names : Mapping[str, str]
        Keyword of the element function for each of them, with the name in HTML: ``class_`` is
        ``class``, ``hx_get_inherited`` is ``hx-get:inherited``.
    required : Sequence[str]
        Attributes which have to be present.
    """

    tag: str
    content: TagContent
    attributes: Mapping[str, Kind]
    names: Mapping[str, str]
    required: Sequence[str] = ()


def _expanded(prefix: str, key: str, value: object, /) -> Mapping[str, str | bool]:
    if not isinstance(value, Mapping):
        raise MarkupError(f"{key} takes a mapping")

    expanded: MutableMapping[str, str | bool] = {}
    for suffix, text in value.items():  # pyright: ignore[reportUnknownVariableType]
        if text is None:
            continue

        if not isinstance(suffix, str | int) or not isinstance(text, str):
            raise MarkupError(f"{key} takes text for names and values")

        written: str = str.__str__(suffix) if isinstance(suffix, str) else int.__repr__(suffix)
        name: str = f"{prefix}{written}"
        if name in expanded:
            raise MarkupError(f"{name} is given more than once")

        expanded[name] = str.__str__(text)

    return expanded


def _add_attribute(
    built: MutableMapping[str, str | bool],
    spec: TagSpec,
    key: str,
    value: object,
    /,
) -> None:
    given: str = str.__str__(key)
    name: str | None = spec.names.get(given)
    if name is None:
        raise MarkupError(f"Attribute {given!r} is not allowed on <{spec.tag}>")

    kind: Kind = spec.attributes[name]
    if value is False and not kind.accepts_false():
        return  # as in hidden=condition, class_=condition and "x"

    written = kind.format(value, what=name)
    if written is not None:
        built[name] = written


def build_attributes(spec: TagSpec, given: Mapping[str, object], /) -> Attributes:
    """Write keyword attributes of an element function as the attributes of the element.

    Parameters
    ----------
    spec : TagSpec
        The element.
    given : Mapping[str, object]
        Keywords, ``None`` and ``False`` meaning absent. ``data`` takes a mapping written as
        ``data-*`` attributes, ``hx_status`` one written as ``hx-status:*``.

    Returns
    -------
    Mapping[str, str | bool]
        Attributes in the order given, each checked by its kind.

    Raises
    ------
    MarkupError
        When an attribute is not allowed on the element, or its value is not valid.
    """
    built: MutableMapping[str, str | bool] = {}
    styled: Sequence[str] = _style_names(given.get("css"))
    for key, value in given.items():
        if value is None:
            continue

        if key == "data":
            built.update(_expanded(_DATA_PREFIX, key, value))

        elif key == "hx_status":
            built.update(_expanded(_STATUS_PREFIX, key, value))

        elif key == "css":
            continue  # written as classes below

        else:
            _add_attribute(built, spec, key, value)

    if styled:
        # styles are classes, which come after the ones written by hand
        by_hand: str | bool | None = built.get("class")
        if by_hand is None:
            built["class"] = " ".join(styled)

        else:
            written: Sequence[str] = str(by_hand).split()
            built["class"] = " ".join(dict.fromkeys([*written, *styled]))

    return built


def _style_names(value: object, /) -> Sequence[str]:
    if value is None or value is False:
        return ()

    # the common case first: one style, checked by its exact type - isinstance of a State is slow
    if type(value) is Style:
        return (value.name,)

    styles: Sequence[object] = (
        list(cast("Sequence[object]", value))
        if isinstance(value, Sequence) and not isinstance(value, str)
        else [value]
    )
    names: MutableSequence[str] = []
    for style in styles:
        if type(style) is not Style and not isinstance(style, Style):
            raise MarkupError("css takes styles made by htmx.style")

        if style.name not in names:  # a style given twice is one class
            names.append(style.name)

    return names


def make[Built](element: Callable[..., Built], /, **fields: object) -> Built:
    """Build an element, reporting what its checks refuse as a ``MarkupError``.

    Elements check themselves when built, which ``State`` reports as a ``ValidationError``.
    The element functions go through here so that they raise the ``MarkupError`` itself.
    """
    try:
        return element(**fields)

    except ValidationError as exc:
        if isinstance(exc.cause, MarkupError):
            raise exc.cause from None

        raise


def _verified_open_name(name: str, value: str | bool, /) -> str | None:
    """Check attributes which are not part of the spec: ``data-*`` and ``hx-status:*``."""
    if name.startswith(_STATUS_PREFIX):
        if _STATUS_KEY.fullmatch(name.removeprefix(_STATUS_PREFIX)) is None:
            raise MarkupError(f"Attribute name {name!r} is not valid")

        return check_status(_text_of(name, value))

    if name.startswith(_DATA_PREFIX):
        key: str = name.removeprefix(_DATA_PREFIX)
        # htmx reads data-hx-* as hx-*, which would be every rule of the library gone
        if _DATA_KEY.fullmatch(key) is None or key.startswith(_HTMX_PREFIXES):
            raise MarkupError(f"Attribute name {name!r} is not valid")

        return scrubbed(_text_of(name, value))

    return None


def _text_of(name: str, value: str | bool, /) -> str:
    if not isinstance(value, str):
        raise MarkupError(f"Attribute {name!r} takes text")

    return value


def _verified_value(kind: Kind, name: str, value: str | bool, /) -> str | bool:
    if value is True:
        if not kind.is_boolean():
            raise MarkupError(f"Attribute {name!r} needs a value")

        return True

    if isinstance(value, str):
        return kind.check(value, what=name)

    raise MarkupError(f"Attribute {name!r} takes text")


def _verified(spec: TagSpec, attributes: Attributes, /) -> Attributes:
    verified: MutableMapping[str, str | bool] = {}
    for given_name, given_value in attributes.items():
        # as strings themselves - the checks below are of what is written, not of a subclass
        name: str = str.__str__(given_name)
        value: str | bool = (
            str.__str__(given_value) if isinstance(given_value, str) else given_value
        )
        open_value: str | None = _verified_open_name(name, value)
        if open_value is not None:
            verified[name] = open_value
            continue

        kind: Kind | None = spec.attributes.get(name)
        if kind is None:
            raise MarkupError(f"Attribute {name!r} is not allowed on <{spec.tag}>")

        verified[name] = _verified_value(kind, name, value)

    for name in spec.required:
        if name not in verified:
            raise MarkupError(f"<{spec.tag}> needs the attribute {name!r}")

    return Map(_ruled(spec.tag, verified))


def _target_blank_opens_noopener(attributes: Mapping[str, str | bool]) -> Mapping[str, str | bool]:
    if str(attributes.get("target", "")).lower() != "_blank":
        return attributes

    relations: MutableSequence[str] = str(attributes.get("rel", "")).split()
    if _NOOPENER not in relations:
        relations.append(_NOOPENER)

    return {**attributes, "rel": " ".join(relations)}


def _sandbox_stays_sandboxed(attributes: Mapping[str, str | bool]) -> Mapping[str, str | bool]:
    # a frame allowed to run scripts and to keep its origin can remove its own sandbox
    permissions: Sequence[str] = str(attributes.get("sandbox", "")).split()
    if "allow-scripts" in permissions and "allow-same-origin" in permissions:
        raise MarkupError("sandbox must not allow both scripts and the same origin")

    return attributes


def _htmx_config_is_checked(attributes: Mapping[str, str | bool]) -> Mapping[str, str | bool]:
    # htmx merges the first such meta into its settings: only the ones which are safe to set
    if str(attributes.get("name", "")).strip().lower() != "htmx-config":
        return attributes

    try:
        settings: object = json.loads(str(attributes.get("content", "")))

    except ValueError as exc:
        raise MarkupError("htmx-config content has to be a JSON object") from exc

    if not isinstance(settings, Mapping):
        raise MarkupError("htmx-config content has to be a JSON object")

    check_settings(cast(Mapping[str, object], settings))
    return attributes


# a language tag (BCP 47) as a page gives it: language, then subtags - or a private-use tag, which
# starts with x- - checked by shape only
_LANGUAGE: Final = re.compile(r"[A-Za-z]{2,8}(?:-[A-Za-z0-9]{1,8})*|[xX](?:-[A-Za-z0-9]{1,8})+")


def _page_has_a_language(attributes: Mapping[str, str | bool]) -> Mapping[str, str | bool]:
    # assistive technology reads a page in its language - an empty or made-up one is no language
    if _LANGUAGE.fullmatch(str(attributes.get("lang", ""))) is None:
        raise MarkupError("<html> needs lang as a language tag, such as 'en' or 'pt-BR'")

    return attributes


# rules which tie attributes together, applied after each one is checked
_RULES: Final[Mapping[str, Callable[[Mapping[str, str | bool]], Mapping[str, str | bool]]]] = {
    "a": _target_blank_opens_noopener,
    "area": _target_blank_opens_noopener,
    "iframe": _sandbox_stays_sandboxed,
    "meta": _htmx_config_is_checked,
    "html": _page_has_a_language,
}


# elements the keyboard reaches whatever their attributes are, and the ones it reaches with a link
_ALWAYS_FOCUSABLE: Final = frozenset({"button", "select", "textarea"})
_FOCUSABLE_LINKS: Final = frozenset({"a", "area"})
# elements with no role of their own: ARIA prohibits a name on them, a name needs a role to name
_GENERIC: Final = frozenset({"div", "span"})


def _is_focusable(tag: str, attributes: Mapping[str, str | bool], /) -> bool:
    if tag in _ALWAYS_FOCUSABLE:
        return True

    if tag == "input":
        return str(attributes.get("type", "")).lower() != "hidden"

    if tag in _FOCUSABLE_LINKS and "href" in attributes:
        return True

    # tabindex is checked to be an integer, so a negative one - reached by script only - is not
    return int(str(attributes.get("tabindex", "-1"))) >= 0


def _check_hidden_is_not_focusable(tag: str, attributes: Mapping[str, str | bool], /) -> None:
    # what is hidden from assistive technology yet reached by the keyboard is a control nobody
    # can tell what it is
    if attributes["aria-hidden"] == "true" and _is_focusable(tag, attributes):
        raise MarkupError(f'<{tag}> can be focused, so it must not be aria-hidden="true"')


def _check_generic_has_no_name(tag: str, attributes: Mapping[str, str | bool], /) -> None:
    if not attributes.get("role"):
        raise MarkupError(f"<{tag}> has no role, so aria-label and aria-labelledby do not name it")


def _ruled(tag: str, attributes: Mapping[str, str | bool], /) -> Attributes:
    # the rules of ARIA are looked up by the attribute they are about - most elements have none
    if "aria-hidden" in attributes:
        _check_hidden_is_not_focusable(tag, attributes)

    if tag in _GENERIC and ("aria-label" in attributes or "aria-labelledby" in attributes):
        _check_generic_has_no_name(tag, attributes)

    rule = _RULES.get(tag)
    return rule(attributes) if rule is not None else attributes


def attributes_verifier(spec: TagSpec, /) -> Verifying[Attributes]:
    """Verifier of the attributes field of an element ``State``, following the spec."""

    def verify(value: Attributes) -> Attributes:
        return _verified(spec, value)

    return verify


def _written_text(children: Sequence[Node], /) -> str:
    return "".join(str(child) for child in children if child is not None)


def children_verifier(spec: TagSpec, /) -> Verifying[Sequence[Node]]:
    """Verifier of the children field of an element ``State``, following the spec."""

    def verify(value: Sequence[Node]) -> Sequence[Node]:
        if spec.content in ("void", "empty") and value:
            raise MarkupError(f"<{spec.tag}> takes no children")

        # a page is told apart by its title - one which says nothing names no page
        if spec.tag == "title" and not _written_text(value).strip():
            raise MarkupError("<title> needs text")

        for child in value:
            if isinstance(child, bool):
                raise MarkupError("A boolean is not a valid child")

            if spec.content == "text" and child is not None and not isinstance(child, str | int):
                raise MarkupError(f"<{spec.tag}> takes only text")

        return tuple(scrubbed(child) if isinstance(child, str) else child for child in value)

    return verify
