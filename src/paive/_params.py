"""The parameters of a declared handler (internal): read from an address and written into one.

They are read by ``bind_form``, as the fields of a ``State`` made from the signature, so an address
follows the types, the limits and the rules of a form. What is written is read back before it is
used: a value which no address carries is refused, never written as another one.
"""

import re
from collections.abc import (
    Awaitable,
    Callable,
    Mapping,
    MutableMapping,
    MutableSequence,
    Sequence,
    Set,
)
from dataclasses import dataclass
from datetime import UTC, datetime
from inspect import (
    Parameter,
    Signature,
    iscoroutinefunction,
    isfunction,
    ismethod,
    signature,
)
from types import MappingProxyType, new_class
from typing import Any, Final, Self, cast, final, get_type_hints

from haiway import Missing, State, ValidationError
from starlette.datastructures import QueryParams
from starlette.responses import Response
from starlette.routing import compile_path

from paive._hooks import LISTS
from paive._moments import instant
from paive._submitted import FormReader, FormRules, is_submitted
from paive.binding import (
    CHECKED,
    FieldKind,
    FieldShape,
    FormErrors,
    Preset,
    bind_form,
    field_shapes,
    optional_type,
    shown_text,
    takes_values_of,
)
from paive.markup import MarkupError

__all__ = (
    "RESERVED",
    "Parameters",
    "Written",
    "leads_elsewhere",
)

# what ``Endpoint`` keeps for itself: a path parameter of these names could not be told from them
RESERVED: Final[Set[str]] = frozenset({"handler", "params", "query"})

_PLACEHOLDER: Final = re.compile(r"\{([a-zA-Z_][a-zA-Z0-9_]*)(:path)?\}")
# a path with a ``_`` for each placeholder: no brace of one written otherwise, nothing which ends a
# path or is decoded before it is matched, and one ``/`` first - two lead to another host
_LITERAL: Final = re.compile(r"/(?!/)[^{}?#%\\\s]*")
# the segments a browser resolves before it sends a path, so no route is asked for them
_DOTS: Final[Set[str]] = frozenset({".", ".."})

# the convertors Starlette matches a path with, where the text alone tells the type; any other is
# one segment of text, which the form binding reads
_CONVERTORS: Final[Mapping[FieldKind, str]] = MappingProxyType({"int": ":int", "uuid": ":uuid"})

# what a segment of a path matches, the narrower first (see ``Parameters.order``)
_TEXT, _MIXED, _WHOLE, _REST = range(4)


def leads_elsewhere(path: str, /) -> bool:
    """Whether a browser goes to another address than ``path``, a path with its texts unescaped.

    Internal. It reads a host after ``//``, and resolves the segments ``.`` and ``..``.
    """
    return path.startswith("//") or not _DOTS.isdisjoint(path.split("/"))


@final
@dataclass(frozen=True, slots=True)
class Written:
    """The texts an address holds for the parameters of a handler (internal)."""

    path: Mapping[str, str]
    query: Mapping[str, str | Sequence[str]]


@final
@dataclass(frozen=True, slots=True, eq=False, repr=False)
class Parameters:
    """A handler function at its path, with what an address of it holds (internal)."""

    function: Callable[..., Awaitable[Response]]
    # the path as a route takes it, with the convertors; matched by ``pattern``, and written from
    # ``template`` with the parameters ``in_path``
    route: str
    pattern: re.Pattern[str]
    template: str
    in_path: Set[str]
    # what the function takes but for its form, which is no part of the address
    signature: Signature
    # the ``State`` with a field for each parameter, which ``bind_form`` reads
    kind: type[State]
    # its fields by the name each has in the address
    shapes: Mapping[str, FieldShape]
    # the form given to the function before them, ``None`` when it takes none
    form: FormReader | None

    @classmethod
    def of(
        cls,
        function: Callable[..., Awaitable[Response]],
        path: str,
        /,
        *,
        rules: FormRules | None = None,
    ) -> Self:
        """The parameters of ``function`` served at ``path``, checked.

        With ``rules`` it takes a form, read by them, and without them none.

        Raises
        ------
        ValueError
            When ``path`` is not one: it does not start with a single ``/``, holds a character a
            path cannot or a segment ``.`` or ``..``, writes a parameter otherwise than ``{name}``
            or ``{name:path}``, or twice.
        TypeError
            When the function is not async, has a parameter an address cannot hold, or does not
            take a form as ``rules`` say.
        """
        literal: str = _PLACEHOLDER.sub("_", path)
        if _LITERAL.fullmatch(literal) is None or not _DOTS.isdisjoint(literal.split("/")):
            raise ValueError(
                f"The path {path!r} of a handler starts with one '/', has no '?', '#', '%', "
                "'\\', whitespace or segment '.' or '..', and names a parameter as "
                "{name} - its type is the annotation of the parameter - or {name:path} for a text "
                "with '/'"
            )

        if not (isfunction(function) or ismethod(function)) or not iscoroutinefunction(function):
            raise TypeError(f"{function!r} is not an async function, which a declared handler is")

        try:
            hints: Mapping[str, Any] = get_type_hints(function, include_extras=True)

        except NameError as exc:
            raise TypeError(
                f"{function!r} has an annotation which is not defined when it is declared: {exc}"
            ) from exc

        called, form = _without_form(function, signature(function), hints, rules)
        return cls._made(function, called, hints, path, form)

    @classmethod
    def _made(
        cls,
        function: Callable[..., Awaitable[Response]],
        called: Signature,
        hints: Mapping[str, Any],
        path: str,
        form: FormReader | None,
        /,
    ) -> Self:
        kind: type[State] = _record(function, called, hints)
        shapes: Mapping[str, FieldShape] = {shape.name: shape for shape in field_shapes(kind)}
        in_path: Set[str] = _checked_path(kind, called, shapes, path)
        route: str = _PLACEHOLDER.sub(
            lambda found: f"{{{found[1]}{found[2] or _CONVERTORS.get(shapes[found[1]].kind, '')}}}",
            path,
        )
        pattern, template, _ = compile_path(route)
        return cls(
            function=function,
            route=route,
            pattern=pattern,
            template=template,
            in_path=in_path,
            signature=called,
            kind=kind,
            shapes=_addressed(kind, in_path),
            form=form,
        )

    @property
    def name(self) -> str:
        """The name of the function, for the messages."""
        return f"{self.kind.__module__}.{self.kind.__qualname__}"

    @property
    def in_query(self) -> Set[str]:
        """The names the query of an address may have a value for."""
        return self.shapes.keys() - self.in_path

    @property
    def shape(self) -> str:
        """The path without the names and the types of its parameters."""
        return self.template.format_map(dict.fromkeys(self.in_path, "{}"))

    @property
    def order(self) -> Sequence[tuple[int, int]]:
        """What tells which of two paths is tried first: the lower one, which is the narrower.

        A rank for each segment: a text; a text with parameters, the longer text first; a
        parameter. A ``{name:path}`` goes on past its segment, so all the path left there has one
        rank, the longer text first.
        """
        marked: str = self.template.format_map(
            {name: "{:}" if f"{{{name}:path}}" in self.route else "{}" for name in self.in_path}
        )
        segments: Sequence[str] = marked.split("/")
        ranks: MutableSequence[tuple[int, int]] = []
        for index, segment in enumerate(segments):
            if "{:}" in segment:
                rest: str = "/".join(segments[index:])
                ranks.append((_REST, -len(rest.replace("{:}", "").replace("{}", ""))))
                break

            text: str = segment.replace("{}", "")
            if text == segment:
                ranks.append((_TEXT, 0))

            else:
                ranks.append((_MIXED, -len(text)) if text else (_WHOLE, 0))

        return ranks

    def read(self, path: Mapping[str, Any], query: QueryParams, /) -> Mapping[str, Any] | None:
        """The arguments of the function from an address, ``None`` when it names nothing."""
        sent: MutableMapping[str, Sequence[str]] = {
            key: query.getlist(key) for key in self.shapes if key in query
        }
        # Starlette converted some already; the path wins over a query of the same name
        sent.update((key, (str(path[key]),)) for key in self.in_path)
        match self._bound(sent, listed=query.getlist(LISTS)):
            case FormErrors():
                return None

            case state:
                return self._arguments(state)

    def reads(self, path: Mapping[str, str], query: QueryParams, /) -> bool:
        """Whether an address with these texts, one for each parameter of the path, is answered."""
        return self._is_path(path) and self.read(path, query) is not None

    def write(self, given: Mapping[str, Any], /) -> Written:
        """The texts of an address which is read back as the arguments ``given``.

        Those left out have their defaults.

        Raises
        ------
        MarkupError
            When no address is read back as them.
        """
        try:
            state: State = self.kind(**given)

        except (ValidationError, ValueError) as exc:
            raise self._unfit(exc) from exc

        arguments: Mapping[str, Any] = self._arguments(state)
        texts: Mapping[str, Sequence[str]] = self._written(arguments)
        path: Mapping[str, str] = {key: texts[key][0] for key in self.in_path}
        if not self._is_path(path):
            raise self._unwritable(path)

        self._read_back(texts, arguments)
        return Written(
            path=path,
            query={
                key: written[0] if len(written) == 1 else written
                for key, written in texts.items()
                if key not in self.in_path
            },
        )

    def write_bare(self) -> Written:
        """The texts of the address of the function given no argument.

        A parameter without a default - a ``State`` of which every field has one - is what an
        address without a query reads as.

        Raises
        ------
        MarkupError
            When a parameter has to be given.
        """
        blank: Mapping[str, Any] | None = None if self.in_path else self.read({}, QueryParams())
        if blank is None:
            raise MarkupError(
                f"{self.name} has parameters without a default: give them with .at(...), as the "
                f"function takes them: {self.signature}"
            )

        return self.write(
            {
                name: blank[name]
                for name, parameter in self.signature.parameters.items()
                if parameter.default is Parameter.empty
            }
        )

    def write_path(self, arguments: Mapping[str, Any], /) -> Mapping[str, str]:
        """The texts of the path of the address which was read as ``arguments``.

        Without its query, which may hold what no address is written with, such as a list cleared.

        Raises
        ------
        MarkupError
            When a value has no text.
        """
        texts: Mapping[str, Sequence[str]] = self._written(
            {name: arguments[name] for name in self.in_path}
        )
        return {key: texts[key][0] for key in self.in_path}

    def given_by(self, child: Parameters, /) -> Set[str]:
        """The parameters an address of this handler cannot do without, each checked in ``child``.

        Those ``write_bare`` refuses to leave out. ``child`` has each of them, and only values
        which are taken here, so ``derived`` writes the address from any request of ``child``.

        Raises
        ------
        TypeError
            When it does not.
        """
        needed: Set[str] = frozenset(filter(self._needs, self.signature.parameters))
        for name in sorted(needed):
            if (refusal := self._refusal(child, name)) is not None:
                raise TypeError(
                    f"{self.name} cannot be the parent of {child.name}, whose address has to give "
                    f"its parameter {name!r}: {refusal}"
                )

        return needed

    def derived(self, names: Set[str], arguments: Mapping[str, Any], /) -> Mapping[str, Any]:
        """The arguments of the address with those of ``names`` from ``arguments`` and no other.

        Raises
        ------
        MarkupError
            When no address is read back as them.
        """
        given: Mapping[str, Any] = {name: arguments[name] for name in names}
        return self._read_back(self._written(given), given)

    def _needs(self, name: str, /) -> bool:
        if self.signature.parameters[name].default is not Parameter.empty:
            return False

        try:
            return name in self.in_path or self._alone(name).read({}, QueryParams()) is None

        except ValidationError, ValueError:
            return True  # a ``State`` which fails without a value, as any address of it does

    def _refusal(self, child: Parameters, name: str, /) -> str | None:
        # why ``child`` cannot give the parameter ``name`` of this address, ``None`` when it can
        if name not in child.signature.parameters:
            return "it has no parameter of that name"

        if not takes_values_of(self.kind, child.kind, name):
            return (
                "its own may have other values: declare both with the same type, the limits and "
                "the verifiers included"
            )

        default: Any = child.signature.parameters[name].default
        if default is not Parameter.empty:
            try:
                self._alone(name).write({name: default})

            except MarkupError as exc:
                return f"its default is no value of that one ({exc})"

        if name in self.in_path and not self._path_takes(child, name):
            return (
                "a value of its own may be none a path holds: have it in the path of both, alone "
                "between two '/'"
            )

        return None

    def _path_takes(self, child: Parameters, name: str, /) -> bool:
        # whether every value ``child`` has is written into the path here and found there again
        segment, rest = self._segment(name)
        if name in child.in_path:
            given, given_rest = child._segment(name)
            # two parameters of one segment may be split otherwise
            return (segment == given or segment.count("{") == 1) and (rest or not given_rest)

        shape: FieldShape = child.shapes[child._key(name)]
        match shape.kind:
            case "text":
                fits: bool = False

            case "int":
                least: Any = None if shape.bounds is None else shape.bounds.min
                fits = least is not None and least >= 0

            case "choice":
                fits = all("/" not in text and text not in _DOTS for text in shape.choices)

            case _:
                fits = True

        return fits and segment.count("{") == 1

    def _segment(self, name: str, /) -> tuple[str, bool]:
        # the segment of the path with the parameter, and whether it is a ``{name:path}``
        placeholder: str = f"{{{name}}}"
        segment: str = next(part for part in self.template.split("/") if placeholder in part)
        return segment, f"{{{name}:path}}" in self.route

    def _key(self, name: str, /) -> str:
        return next(key for key, shape in self.shapes.items() if shape.name == name)

    def _alone(self, name: str, /) -> Self:
        # the parameter as the only one of an address, in its query
        return self._made(
            self.function,
            self.signature.replace(parameters=[self.signature.parameters[name]]),
            get_type_hints(self.kind, include_extras=True),
            "/",
            None,
        )

    def _arguments(self, state: State, /) -> Mapping[str, Any]:
        return {name: getattr(state, name) for name in self.signature.parameters}

    def _written(self, arguments: Mapping[str, Any], /) -> Mapping[str, Sequence[str]]:
        # the texts of the ``arguments`` given by their name in the address, none for a blank
        try:
            return {
                key: written
                for key, shape in self.shapes.items()
                if shape.name.partition(".")[0] in arguments
                and (written := _texts(shape, _held(arguments, shape.name)))
            }

        except (ValueError, OverflowError) as exc:
            # a number with too many digits, a text which is no unicode, a moment past the calendar
            # in UTC
            raise self._unfit(exc) from exc

    def _read_back(
        self, texts: Mapping[str, Sequence[str]], given: Mapping[str, Any], /
    ) -> Mapping[str, Any]:
        # the arguments an address of ``texts`` is read as, refused when they are not those given
        match self._bound(texts, listed=()):
            case FormErrors(fields=fields):
                raise self._unwritable(fields)

            case state:
                arguments: Mapping[str, Any] = self._arguments(state)
                if changed := [
                    name
                    for name, value in given.items()
                    if _comparable(arguments[name]) != _comparable(value)
                ]:
                    raise self._unwritable(changed)

                return arguments

    def _bound(
        self, sent: Mapping[str, Sequence[str]], /, *, listed: Sequence[str]
    ) -> State | FormErrors:
        # ``listed``: the lists a form with the method ``get`` says it holds, cleared or not
        return bind_form(
            self.kind,
            {
                **{self.shapes[key].key: texts for key, texts in sent.items()},
                LISTS: [self.shapes[key].key for key in listed if key in self.shapes],
            },
        )

    def _is_path(self, path: Mapping[str, str], /) -> bool:
        # matched as the router matches it: a sign, a ``/`` or a line break is no text of a segment,
        # and two parameters in one segment may be split otherwise
        written: str = self.template.format_map(path)
        matched: re.Match[str] | None = self.pattern.match(written)
        return matched is not None and matched.groupdict() == path and not leads_elsewhere(written)

    def _unfit(self, cause: Exception, /) -> MarkupError:
        return MarkupError(f"{self.name}.at was given a value it cannot write: {cause}")

    def _unwritable(self, names: Mapping[str, str] | Sequence[str], /) -> MarkupError:
        return MarkupError(
            f"{self.name}.at cannot write {', '.join(sorted(names))}: no address of "
            f"{self.route!r} is read back as the value given. An address cannot hold a blank text, "
            "an empty list or None where the default is another value, a datetime without a time "
            "zone, a time with one or with a fraction of a second, a value outside its Length or "
            "Bounds, nor in its path a negative number, '.', '..' or a '/' (but for {name:path})"
        )


def _without_form(
    function: Callable[..., Awaitable[Response]],
    called: Signature,
    hints: Mapping[str, Any],
    rules: FormRules | None,
    /,
) -> tuple[Signature, FormReader | None]:
    # the parameters which are the address, and the reader of the form before them
    where: str = function.__qualname__
    parameters: Sequence[Parameter] = tuple(called.parameters.values())
    forms: Sequence[Parameter] = [
        parameter for parameter in parameters if is_submitted(hints.get(parameter.name))
    ]
    if not forms:
        if rules is not None:
            raise TypeError(f"{where} takes no Submitted, the form which limit= is for")

        return called, None

    if rules is None:
        raise TypeError(
            f"{where}.{forms[0].name} is a Submitted, which only an action is given, and only with "
            "the most bytes it reads: @action(path, limit=...)"
        )

    form, *rest = parameters
    if (
        forms != [form]
        or form.kind not in (Parameter.POSITIONAL_ONLY, Parameter.POSITIONAL_OR_KEYWORD)
        or form.default is not Parameter.empty
    ):
        raise TypeError(
            f"{where} takes a Submitted otherwise than once, as its first parameter, given by "
            "position and without a default"
        )

    return (
        called.replace(parameters=rest),
        FormReader.of(hints[form.name], rules, where=f"{where}.{form.name}"),
    )


def _record(
    function: Callable[..., Awaitable[Response]], called: Signature, hints: Mapping[str, Any], /
) -> type[State]:
    # the ``State`` of the parameters, named as the function so the refusals of the binding name it
    where: str = function.__qualname__
    for name, parameter in called.parameters.items():
        if parameter.kind not in (Parameter.POSITIONAL_OR_KEYWORD, Parameter.KEYWORD_ONLY):
            raise TypeError(
                f"{where}.{name} is positional-only, *args or **kwargs: an address names each "
                "parameter"
            )

        if name not in hints:
            raise TypeError(f"{where}.{name} has no annotation, which says how it is read")

        if parameter.default is Parameter.empty and optional_type(hints[name]):
            raise TypeError(f"{where}.{name} may be None and has no default: give it = None")

    namespace: Mapping[str, Any] = {
        "__module__": function.__module__,
        "__qualname__": where,
        "__annotations__": {name: hints[name] for name in called.parameters},
        **{
            name: parameter.default
            for name, parameter in called.parameters.items()
            if parameter.default is not Parameter.empty
        },
    }
    kind: type[State] = cast(
        type[State],
        new_class(function.__name__, (State,), exec_body=lambda body: body.update(namespace)),
    )
    for attribute in kind.__FIELDS__:
        if attribute.default is not None:
            try:
                attribute.validate(Missing)

            except (ValidationError, ValueError, TypeError) as exc:
                raise TypeError(
                    f"The default of {where}.{attribute.name} is not of its type"
                ) from exc

    return kind


def _checked_path(
    kind: type[State],
    called: Signature,
    shapes: Mapping[str, FieldShape],
    path: str,
    /,
) -> Set[str]:
    # the names of the parameters in the path, each of a type one text of a path tells
    where: str = kind.__qualname__
    for name, whole in _PLACEHOLDER.findall(path):
        if name not in called.parameters:
            raise TypeError(f"The path {path!r} names {name!r}, no parameter of {where}")

        if name in RESERVED:
            raise TypeError(f"{where}.{name} is in the path, where the name is one of an Endpoint")

        if called.parameters[name].default is not Parameter.empty:
            raise TypeError(f"{where}.{name} is in the path, so it is always given: no default")

        shape: FieldShape | None = shapes.get(name)
        if shape is None or shape.many or shape.kind == "bool":
            raise TypeError(f"{where}.{name} is in the path, which holds a single value, no bool")

        if whole and shape.kind != "text":
            raise TypeError(f"{where}.{name} is written {{{name}:path}}, which is for a str")

    return frozenset(name for name, _ in _PLACEHOLDER.findall(path))


def _addressed(kind: type[State], in_path: Set[str], /) -> Mapping[str, FieldShape]:
    # the fields by their name in an address: a path parameter by its own name, one of the query by
    # its key, the fields of a ``State`` by their keys within it
    tops: Mapping[str, str] = {attribute.name: attribute.key for attribute in kind.__FIELDS__}
    found: MutableMapping[str, FieldShape] = {}
    for shape in field_shapes(kind):
        top, nested, _ = shape.name.partition(".")
        key: str = shape.key.removeprefix(f"{tops[top]}.") if nested else shape.key
        key = shape.name if shape.name in in_path else key
        where: str = f"{kind.__qualname__}.{shape.name}"
        if shape.sensitive:
            raise TypeError(f"{where} is Sensitive: an address is kept in histories and logs")

        if key in found or key == LISTS:
            raise TypeError(f"{where} is sent as {key!r}, as another parameter or a form is")

        found[key] = shape

    return MappingProxyType(found)


def _held(arguments: Mapping[str, Any], name: str, /) -> Any:
    # the value of the field of a dotted name, ``None`` below a ``State`` which is ``None``
    top, *rest = name.split(".")
    held: Any = arguments[top]
    for part in rest:
        held = None if held is None else getattr(held, part)

    return held


def _texts(shape: FieldShape, value: Any, /) -> Sequence[str]:
    # what an address holds for the value: nothing for the one read when it holds none. A ``bool``
    # left out is ``False`` whatever its default, and a field of a ``State`` which is ``None`` when
    # blank is written always, as leaving out every one would make it ``None``
    if value is None or (
        shape.kind != "bool"
        and isinstance(shape.blank, Preset)
        and _comparable(shape.blank.value()) == _comparable(value)
    ):
        return ()

    if shape.kind == "bool":
        return (CHECKED,) if value else ()

    texts: Sequence[str] = [_text(shape, item) for item in (value if shape.many else (value,))]
    # a set has no order of its own
    return tuple(sorted(texts) if isinstance(value, Set) else texts)


def _text(shape: FieldShape, item: Any, /) -> str:
    if shape.kind == "datetime" and item.tzinfo is not None:
        # with its offset, not as the wall clock a form shows: an address is opened in other time
        # zones, and holds the hour which the clocks repeat
        return f"{item.astimezone(UTC).replace(tzinfo=None).isoformat()}Z"

    text: str = shown_text(shape, item)
    text.encode()  # a lone surrogate, which no address holds, is refused here
    return text


def _comparable(value: Any, /) -> Any:
    # equal for the values which are the same: a datetime by its moment, as ``==`` is never true
    # for the hour the clocks repeat, and a list as the tuple a ``State`` holds
    match value:
        case State():
            return tuple(
                _comparable(getattr(value, attribute.name)) for attribute in type(value).__FIELDS__
            )

        case datetime():
            return (value.tzinfo is None, instant(value))

        case list() | tuple():
            return tuple(_comparable(item) for item in cast(Sequence[Any], value))

        case set() | frozenset():
            return frozenset(_comparable(item) for item in cast(Set[Any], value))

        case _:
            return value
