import re
from base64 import b64encode
from collections.abc import (
    Iterable,
    Iterator,
    Mapping,
    MutableMapping,
    MutableSequence,
    MutableSet,
    Sequence,
)
from functools import lru_cache
from hashlib import sha256
from html import escape
from typing import Annotated, Any, Final, Self, TypeIs, cast, override

from haiway import Default, Map, State, Verifier

from paive.markup._attributes import (
    TagSpec,
    attributes_verifier,
    build_attributes,
)
from paive.markup._errors import MarkupError
from paive.markup._spec import VOID
from paive.markup._values import (
    NOT_SEQUENCES,
    JsonValue,
    check_identifier,
    check_json_depth,
    check_text,
    compact_json,
    parsed_json,
    verified_children,
)

__all__ = (
    "DEFAULT_MAX_CHILDREN",
    "DEFAULT_MAX_DEPTH",
    "DEFAULT_MAX_SIZE",
    "Child",
    "Comment",
    "Document",
    "Element",
    "Fragment",
    "InlineScript",
    "InlineSources",
    "InlineStyle",
    "JsonScript",
    "Node",
    "Raw",
    "SvgPart",
    "SvgRoot",
    "escaped_json",
    "flatten",
    "render",
    "seal",
)

DEFAULT_MAX_DEPTH: Final = 128
DEFAULT_MAX_SIZE: Final = 8 * 1024 * 1024
DEFAULT_MAX_CHILDREN: Final = 100_000

# what a page may carry inline - far above the scripts and styles of the library
MAX_INLINE_SIZE: Final = 512 * 1024

_DOCTYPE: Final = "<!doctype html>"
# the parser drops a line break right after these start tags, so one is added to keep content
_LEADING_BREAK: Final = frozenset({"pre", "textarea"})
_JSON_ESCAPES: Final = {"<": "\\u003c", ">": "\\u003e", "&": "\\u0026"}
_JSON_UNSAFE: Final = re.compile("[<>&\u2028\u2029]")
_KINDS: Final[MutableMapping[type, int]] = {}
# set once the package is imported: elements are defined by the package alone
_sealed: bool = False


def seal() -> None:
    """Close the set of elements: nothing defined after this can be an ``Element``."""
    global _sealed  # noqa: PLW0603
    _sealed = True


class _NodeState(State):
    """Base of the nodes, which are made by code only, never validated out of a mapping."""

    @override
    @classmethod
    def validate(cls, value: object, /) -> Self:
        # a node of the class is taken as it is, as haiway takes it - told by the hierarchy its
        # class really has, as an isinstance of a State is slow - and data is never read as one
        kind: type = type(value)
        if kind is cls or cls in _REAL_MRO(kind):
            return cast("Self", value)  # an instance of the class, as found just above

        # haiway reads a mapping given for a node as its fields - which would make data into
        # markup, a ``Raw`` written unescaped among it
        if isinstance(value, Mapping):
            raise MarkupError("A mapping is never made into a node")

        return super().validate(value)


class Element(_NodeState):
    """Base of all HTML elements, each of which is a ``State`` of its own with the attributes
    and children of its element, checked when it is built.

    Elements are made through ``htmx``, for example ``htmx.div("text", class_="box")``.
    The set of elements is closed: rendering trusts what an element says about itself, which is
    checked when it is built, so an element defined elsewhere could say anything.
    """

    def __init_subclass__(cls, **kwargs: object) -> None:
        if _sealed:
            raise TypeError("Elements cannot be defined outside of the markup package")

        super().__init_subclass__(**kwargs)

    def parts(self) -> tuple[str, Mapping[str, str | bool], Sequence[Node]]:
        """Tag, attributes and children of the element, as rendering writes them.

        Returns
        -------
        tuple[str, Mapping[str, str | bool], Sequence[Node]]
            The tag name, the attributes (``True`` for a boolean one, written bare) and the
            children, in order.
        """
        raise NotImplementedError


class SvgRoot(Element):
    """Base of the ``svg`` element, the one SVG element which stands where HTML does."""


class SvgPart(Element):
    """Base of the SVG elements which belong inside an ``svg`` root: ``g``, ``path``, ``text``...

    They are parsed as HTML when outside one, so rendering refuses them there.
    """


class Raw(_NodeState):
    """Markup which is trusted as it is and written without escaping.

    The one way around escaping, made only by ``htmx.unsafe``.
    """

    markup: str


# a raw node written into a noscript would end it there, the rest read as markup
_NOSCRIPT_CLOSING: Final = "</noscript"


def _verified_comment(value: str) -> str:
    check_text(value, what="Comment")
    if "--" in value or "<!" in value or value.startswith((">", "->")) or value.endswith("-"):
        raise MarkupError(
            "Comment text must not hold '--' or '<!', start with '>' or '->' or end with '-'"
        )

    # with scripting on, a noscript holds raw text which its closing tag ends - even in a comment
    if _NOSCRIPT_CLOSING in value.lower():
        raise MarkupError(f"Comment text must not hold '{_NOSCRIPT_CLOSING}'")

    return value


class Comment(_NodeState):
    """HTML comment, made by ``htmx.comment``.

    Parameters
    ----------
    text : str
        What the comment holds, checked when made: it must not hold ``--`` or ``<!``, start with
        ``>`` or ``->``, end with ``-``, or hold a closing ``noscript`` tag - each of which would
        end the comment early or let the rest be read as markup.
    """

    text: Annotated[str, Verifier(_verified_comment)]


class Fragment(_NodeState):
    """Siblings without an element around them. Fragments within it are spliced in."""

    children: Annotated[
        Sequence[str | int | Element | Raw | Comment | None], Verifier(verified_children)
    ] = ()


# text first: haiway tries the alternatives in order, and an isinstance of a State is slow
type Node = str | int | Element | Raw | Fragment | Comment | None
# what element functions take as a child: a node, or a sequence of them, flattened
type Child = Node | Sequence[Child]


def escaped_json(data: object) -> str:
    # the limit is held by the script, to what was written
    text: str = compact_json(data, what="Data of a JSON script")
    # ensure_ascii keeps U+2028 and U+2029 escaped, these cover what could end the script
    for character, replacement in _JSON_ESCAPES.items():
        text = text.replace(character, replacement)

    return text


def _verified_json_text(value: str) -> str:
    # what ``escaped_json`` writes: JSON which holds nothing that could end the script
    if _JSON_UNSAFE.search(value) is not None:
        raise MarkupError("Data of a JSON script must have <, > and & escaped")

    try:
        parsed: JsonValue = parsed_json(value)

    except (ValueError, RecursionError) as exc:
        raise MarkupError("Data of a JSON script has to be JSON") from exc

    check_json_depth(parsed, what="Data of a JSON script")
    return value


class JsonScript(Element):
    """Script element carrying data for the scripts of the page. Never executed by browsers."""

    identifier: Annotated[str, Verifier(check_identifier)]
    data: Annotated[str, Verifier(_verified_json_text)]

    def parts(self) -> tuple[str, Mapping[str, str | bool], Sequence[Node]]:
        """A ``script`` of type ``application/json`` with the identifier, holding the data.

        Returns
        -------
        tuple[str, Mapping[str, str | bool], Sequence[Node]]
            The tag, the ``type`` and ``id`` attributes, and the escaped JSON as the one child.
        """
        return (
            "script",
            {"type": "application/json", "id": self.identifier},
            (Raw(markup=self.data),),
        )


@lru_cache(maxsize=64)
def _digest(text: str, /) -> str:
    return f"'sha256-{b64encode(sha256(text.encode('utf-8')).digest()).decode('ascii')}'"


def _verified_inline(value: str, /, *, what: str, closing: str) -> str:
    check_text(value, what=what)
    if not value.strip():
        raise MarkupError(f"{what} is empty")

    if len(value) > MAX_INLINE_SIZE:
        raise MarkupError(f"{what} is longer than {MAX_INLINE_SIZE} characters")

    # browsers read a line break as a line feed before they hash the body
    if "\r" in value:
        raise MarkupError(f"{what} must not hold carriage returns")

    lowered: str = value.lower()
    for refused in (closing, _NOSCRIPT_CLOSING):
        if refused in lowered:
            raise MarkupError(f"{what} must not hold '{refused}'")

    return value


def _verified_script(value: str) -> str:
    _verified_inline(value, what="Script", closing="</script")
    if "<!--" in value:
        raise MarkupError("Script must not hold '<!--'")

    return value


def _verified_style(value: str) -> str:
    return _verified_inline(value, what="Style", closing="</style")


_DATA_ONLY: Final = TagSpec(tag="script", content="empty", attributes={})


def _verified_data(value: Mapping[str, str]) -> Mapping[str, str]:
    # keys and text checked as ``data-*`` attributes are, and kept as they were made - once
    checked: Mapping[str, str | bool] = attributes_verifier(_DATA_ONLY)(
        build_attributes(_DATA_ONLY, {"data": value})
    )
    return Map({name.removeprefix("data-"): str(text) for name, text in checked.items()})


class InlineScript(Element):
    """Classic script written into the page, which the content security policy allows by its hash.

    Run where it stands, so ``document.currentScript.dataset`` holds ``data``. Its body is written
    as it is - the one place where text is not escaped, which is why closing tags are refused.
    """

    code: Annotated[str, Verifier(_verified_script)]
    data: Annotated[Mapping[str, str], Verifier(_verified_data)] = Default(factory=dict[str, str])

    @property
    def digest(self) -> str:
        """The CSP source which allows this script: the SHA-256 of its body.

        Returns
        -------
        str
            ``'sha256-<base64>'``, quotes included, as it is written in a ``script-src``.
        """
        return _digest(self.code)

    def parts(self) -> tuple[str, Mapping[str, str | bool], Sequence[Node]]:
        """A ``script`` with the ``data-*`` attributes, holding the code as it is.

        Returns
        -------
        tuple[str, Mapping[str, str | bool], Sequence[Node]]
            The tag, one ``data-*`` attribute for each of ``data``, and the code as the one child,
            written unescaped.
        """
        return (
            "script",
            {f"data-{key}": text for key, text in self.data.items()},
            (Raw(markup=self.code),),
        )


class InlineStyle(Element):
    """Style element written into the page, which the content security policy allows by its hash."""

    css: Annotated[str, Verifier(_verified_style)]

    @property
    def digest(self) -> str:
        """The CSP source which allows this style: the SHA-256 of its body.

        Returns
        -------
        str
            ``'sha256-<base64>'``, quotes included, as it is written in a ``style-src``.
        """
        return _digest(self.css)

    def parts(self) -> tuple[str, Mapping[str, str | bool], Sequence[Node]]:
        """A ``style`` element holding the CSS as it is.

        Returns
        -------
        tuple[str, Mapping[str, str | bool], Sequence[Node]]
            The tag, no attributes, and the CSS as the one child, written unescaped.
        """
        return ("style", {}, (Raw(markup=self.css),))


class InlineSources(State):
    """Hashes of the inline scripts and styles of a page, as CSP sources, in document order."""

    scripts: Sequence[str] = ()
    styles: Sequence[str] = ()


def _verified_root(value: Element) -> Element:
    if value.parts()[0] != "html":
        raise MarkupError("The root of a document has to be an html element")

    return value


class Document(State):
    """Complete page, written with its doctype, made by ``htmx.document``.

    Sent only with ``document_response``, which gives it a content security policy made of what
    it holds.

    Parameters
    ----------
    root : Element
        The ``html`` element of the page - anything else is refused.
    """

    root: Annotated[Element, Verifier(_verified_root)]

    def inline_sources(self) -> InlineSources:
        """Hashes of every inline script and style in the document, without repeats.

        The content security policy of the page is made of these, so what it allows is what the
        document holds. The whole document is rendered to find them, so a caller which also writes
        the page renders it twice; ``document_response`` writes the page and its policy in one pass.
        """
        # found as the document is written - the one place which decides what the page holds
        return render_with_sources(self)[1]


# classes of ``State`` are told apart by their hierarchy, found once per class - ``isinstance``
# is far slower for them
def _is_fragment(value: object, /) -> TypeIs[Fragment]:
    cls: type = type(value)
    return (_KINDS.get(cls) or _kind_of(cls)) == _FRAGMENT


def _is_node(value: object, /) -> TypeIs[Element | Raw | Fragment | Comment]:
    cls: type = type(value)
    return (_KINDS.get(cls) or _kind_of(cls)) != _OTHER


def flatten(  # noqa: C901, PLR0912
    children: Iterable[Child],
    /,
    *,
    splice: bool = False,
) -> Sequence[Node]:
    """Flatten children of an element function into nodes.

    Parameters
    ----------
    children : Iterable[Child]
        Nodes, and sequences of them, at any depth. Within it a child is a node or a sequence
        (a list, a tuple) - never a mapping, a set or an iterator.
    splice : bool
        Replace fragments with their children.

    Returns
    -------
    Sequence[Node]
        Nodes in order. Text stays as it is - it is escaped when rendered.

    Raises
    ------
    MarkupError
        When a child is not a node and not a sequence of children, nesting is deeper than
        ``DEFAULT_MAX_DEPTH`` or there are more children than ``DEFAULT_MAX_CHILDREN`` (which
        keeps an endless iterable from filling memory).
    """
    flat: MutableSequence[Node] = []
    seen: int = 0
    stack: MutableSequence[Iterator[Child]] = [iter(children)]
    while stack:
        for child in stack[-1]:
            # every child counts, empty sequences too - an endless iterable of them is endless
            seen += 1
            if seen > DEFAULT_MAX_CHILDREN:
                raise MarkupError("Too many children")

            if child is None or isinstance(child, str):
                flat.append(child)

            elif _is_fragment(child) and splice:
                if len(stack) >= DEFAULT_MAX_DEPTH:
                    raise MarkupError("Children are nested too deeply")

                stack.append(iter(child.children))
                break

            elif _is_node(child):
                flat.append(child)

            elif isinstance(child, bool):
                raise MarkupError("A boolean is not a valid child")

            elif isinstance(child, int):
                flat.append(child)

            elif isinstance(child, Sequence) and not isinstance(child, NOT_SEQUENCES):  # pyright: ignore[reportUnnecessaryIsInstance]
                if len(stack) >= DEFAULT_MAX_DEPTH:
                    raise MarkupError("Children are nested too deeply")

                stack.append(iter(child))
                break  # descend now, the rest of this iterable continues afterwards

            else:
                raise MarkupError(f"{type(child).__name__} is not a valid child")

        else:
            stack.pop()

    return tuple(flat)


# what a class of nodes is written as - found once per class, the set of elements being closed.
# Anything else is _OTHER: text and numbers of a subclass, and what is refused
_ELEMENT: Final = 1
_RAW: Final = 2
_COMMENT: Final = 3
_FRAGMENT: Final = 4
_SCRIPT: Final = 5
_STYLE: Final = 6
_OTHER: Final = 7
_SVG_ROOT: Final = 8
_SVG_PART: Final = 9
# the kinds of node which are an element, written as a tag with attributes and children
_ELEMENT_KINDS: Final = (_ELEMENT, _SCRIPT, _STYLE, _SVG_ROOT, _SVG_PART)
_MAX_KINDS: Final = 1024
# the hierarchy a class really has - ``cls.__mro__`` can be made up by a metaclass, which would let
# a class claim to be ``Raw`` and be written unescaped
_REAL_MRO: Final = type.__dict__["__mro__"].__get__


def _kind_of(cls: type, /) -> int:
    mro: Sequence[type] = _REAL_MRO(cls)
    kind: int
    if str in mro or int in mro:
        kind = _OTHER  # text and numbers first, as they are written: escaped, or as a number

    elif InlineScript in mro:
        kind = _SCRIPT

    elif InlineStyle in mro:
        kind = _STYLE

    elif Element in mro:
        kind = _SVG_ROOT if SvgRoot in mro else _SVG_PART if SvgPart in mro else _ELEMENT

    elif Raw in mro:
        kind = _RAW

    elif Comment in mro:
        kind = _COMMENT

    elif Fragment in mro:
        kind = _FRAGMENT

    else:
        kind = _OTHER

    # the classes of a program are few - classes made on the fly are not kept beyond a bound
    if len(_KINDS) < _MAX_KINDS:
        _KINDS[cls] = kind

    return kind


def _attributes_text(attributes: Mapping[str, str | bool]) -> str:
    return "".join(
        f" {str.__str__(name)}"
        if value is True
        else f' {str.__str__(name)}="{escape(str.__str__(str(value)), quote=True)}"'
        for name, value in attributes.items()
    )


def _scalar(current: object, /) -> str:
    # what is neither exactly a str nor a node: subclasses of text and numbers, and what is refused
    if isinstance(current, str):
        # as the string itself - a subclass could escape, or write, anything it likes
        return escape(str.__str__(current), quote=True)

    if isinstance(current, bool):
        raise MarkupError("A boolean cannot be rendered")

    if isinstance(current, int):
        try:
            return int.__repr__(current)

        except ValueError:  # too many digits for the interpreter to write the number
            raise MarkupError("Number is out of range") from None

    raise MarkupError(f"{type(current).__name__} cannot be rendered")


# what tells an element apart from the others of its kind, shown when an id is repeated
_IDENTIFYING: Final = ("name", "type", "role", "aria-label")
# elements worth naming in the path of an element which has no id
_LANDMARKS: Final = frozenset(
    {"main", "nav", "aside", "header", "footer", "section", "article", "form", "dialog"}
)
_PATH_LENGTH: Final = 3
_SHOWN_LENGTH: Final = 40


def _shown(value: str, /) -> str:
    text: str = " ".join(value.split())
    if len(text) > _SHOWN_LENGTH:
        text = f"{text[: _SHOWN_LENGTH - 1]}\u2026"

    return f'"{text}"'


def _described(tag: str, attributes: Mapping[str, str | bool], names: Sequence[str], /) -> str:
    shown: str = "".join(
        f" {name}={_shown(value)}"
        for name in names
        if isinstance(value := attributes.get(name), str)
    )
    return f"<{tag}{shown}>"


def _duplicate_message(  # noqa: C901, PLR0912
    node: Node | Document, identifier: str, /
) -> str:
    # found again, only now that it is known there is one: the pass which writes the page keeps
    # no more than the ids it has seen
    found: MutableSequence[tuple[str, str]] = []
    start: Node = node.root if isinstance(node, Document) else node
    levels: MutableSequence[Iterator[Any]] = [iter((start,))]
    pushed: MutableSequence[bool] = [False]
    templates: MutableSequence[bool] = [False]
    path: MutableSequence[str] = []
    inside_template: int = 0
    while levels and len(found) < 2:  # noqa: PLR2004
        for current in levels[-1]:
            cls: type[Any] = type(current)  # pyright: ignore[reportUnknownVariableType]
            kind: int = _KINDS.get(cls) or _kind_of(cls)
            if kind == _FRAGMENT:
                levels.append(iter(current.children))
                pushed.append(False)
                templates.append(False)
                break

            if kind not in _ELEMENT_KINDS:
                continue

            tag, attributes, children = current.parts()
            own: object = attributes.get("id")
            if own == identifier and not inside_template:
                found.append(
                    (
                        _described(tag, attributes, _IDENTIFYING),
                        " \u203a ".join(path[-_PATH_LENGTH:]),
                    )
                )

                if len(found) == 2:  # noqa: PLR2004
                    break

            shows: bool = isinstance(own, str) or tag in _LANDMARKS
            if shows:
                path.append(
                    _described(tag, attributes, ("id",) if isinstance(own, str) else ()),
                )

            is_template: bool = tag == "template"
            inside_template += is_template
            levels.append(iter(children))
            pushed.append(shows)
            templates.append(is_template)
            break

        else:
            levels.pop()
            if pushed.pop():
                path.pop()

            inside_template -= templates.pop()

    text: str = f"Duplicate id {_shown(identifier)}"
    if len(found) == 2:  # noqa: PLR2004
        (first, first_path), (second, second_path) = found
        text += f": first on {first}"
        if first_path:
            text += f" inside {first_path}"

        text += f", again on {second}"
        if second_path:
            text += f" inside {second_path}"

    text += "."
    if identifier.startswith("pv-"):
        text += (
            " Ids derived from field names (pv-<name>) collide when two fields share a name - "
            "give one of them another name or an explicit id."
        )

    return text


def _too_large() -> MarkupError:
    return MarkupError("Document is too long")


def _render(  # noqa: C901, PLR0912, PLR0915
    node: Node | Document,
    max_depth: int,
    max_size: int,
    scripts: MutableMapping[str, None] | None,
    styles: MutableMapping[str, None] | None,
) -> str:
    out: MutableSequence[str] = []
    append = out.append
    size: int = 0
    # nodes are told apart by their exact class below, which a type checker cannot follow
    level: Iterator[Any]
    if isinstance(node, Document):
        append(_DOCTYPE)
        size = len(_DOCTYPE)
        level = iter((node.root,))

    else:
        level = iter((node,))

    # the levels being written: what is left of each, and the end tag of the element it is in -
    # none for the children of a fragment, which are written where it stands
    levels: MutableSequence[Iterator[Any]] = []
    closings: MutableSequence[str | None] = []
    depth: int = 0
    leading: bool = False  # inside the start of a pre or a textarea, before any content
    # depth of the children of the svg root being written, 0 outside one
    svg_at: int = 0
    # depth of the children of the template being written, 0 outside one - its content is not part
    # of the page, and repeats ids with each copy
    template_at: int = 0
    ids: MutableSet[str] = set()
    kinds = _KINDS
    piece: str
    while True:
        for current in level:
            # type(), never __class__, which a subclass of str could make claim to be str itself
            cls: type[Any] = type(current)  # pyright: ignore[reportUnknownVariableType]
            if cls is str:
                piece = escape(current, quote=True)

            elif current is None:
                continue

            else:
                kind = kinds.get(cls) or _kind_of(cls)
                if kind in _ELEMENT_KINDS:
                    if depth >= max_depth:
                        raise MarkupError("Document is nested too deeply")

                    if kind == _SCRIPT:
                        if scripts is not None:
                            scripts[current.digest] = None

                    elif kind == _STYLE:
                        if styles is not None:
                            styles[current.digest] = None

                    elif kind == _SVG_ROOT:
                        svg_at = depth + 1

                    elif kind == _SVG_PART and not svg_at:
                        # outside an svg root the parser reads it as an HTML element
                        raise MarkupError("An SVG element belongs inside an svg root")

                    tag, attributes, children = current.parts()
                    if attributes and not template_at:
                        identifier = attributes.get("id")
                        if identifier is not None:
                            # one lookup: an id already there leaves the set as long as it was
                            known = len(ids)
                            ids.add(identifier)
                            if len(ids) == known:
                                raise MarkupError(_duplicate_message(node, str(identifier)))

                    if tag == "template" and not template_at:
                        template_at = depth + 1

                    piece = f"<{tag}{_attributes_text(attributes)}>" if attributes else f"<{tag}>"
                    leading = False
                    append(piece)
                    size += len(piece)
                    if size > max_size:
                        raise _too_large()

                    if tag in VOID:
                        continue

                    if tag in _LEADING_BREAK:
                        leading = True

                    levels.append(level)
                    closings.append(f"</{tag}>")
                    level = iter(children)
                    depth += 1
                    break

                if kind == _RAW:
                    piece = current.markup

                elif kind == _COMMENT:
                    piece = f"<!--{current.text}-->"

                elif kind == _FRAGMENT:
                    levels.append(level)
                    closings.append(None)
                    level = iter(current.children)
                    break

                else:
                    piece = _scalar(current)

            if piece:
                if leading:
                    # a parser drops a line break right after the start tag, and a lone return
                    # becomes one
                    if piece[0] in "\n\r":
                        piece = f"\n{piece}"

                    leading = False

                append(piece)
                size += len(piece)
                if size > max_size:
                    raise _too_large()

        else:
            if not levels:
                break

            level = levels.pop()
            closing: str | None = closings.pop()
            if closing is not None:
                depth -= 1
                if depth < svg_at:
                    svg_at = 0

                if depth < template_at:
                    template_at = 0

                leading = False
                append(closing)
                size += len(closing)
                if size > max_size:
                    raise _too_large()

    return "".join(out)


def render_with_sources(
    node: Node | Document,
    /,
    *,
    max_depth: int = DEFAULT_MAX_DEPTH,
    max_size: int = DEFAULT_MAX_SIZE,
) -> tuple[str, InlineSources]:
    """Write a node or a document with the hashes of the inline code it holds, in the same pass."""
    scripts: MutableMapping[str, None] = {}
    styles: MutableMapping[str, None] = {}
    markup: str = _render(node, max_depth, max_size, scripts, styles)
    return markup, InlineSources(scripts=tuple(scripts), styles=tuple(styles))


def render(
    node: Node | Document,
    /,
    *,
    max_depth: int = DEFAULT_MAX_DEPTH,
    max_size: int = DEFAULT_MAX_SIZE,
) -> str:
    """Write a node, or a whole document, as HTML.

    The tree is walked iteratively, so depth never reaches the interpreter limit. Text is
    escaped, ``Raw`` markup is written as it is.

    Parameters
    ----------
    node : Node | Document
        What to render.
    max_depth : int
        Deepest nesting of elements allowed.
    max_size : int
        Longest output allowed, in characters.

    Returns
    -------
    str
        The markup.

    Raises
    ------
    MarkupError
        When the document is nested deeper, or is longer, than allowed.
    """
    return _render(node, max_depth, max_size, None, None)
