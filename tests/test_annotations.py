import ast
from collections.abc import Iterator, MutableSequence, MutableSet, Sequence
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
DIRECTORIES = ("src", "tools", "examples", "tests")
CONCRETE = {
    "dict": "Mapping or MutableMapping",
    "list": "Sequence or MutableSequence",
    "set": "Set or MutableSet",
    "frozenset": "Set",
}


def _is_ellipsis(node: ast.expr) -> bool:
    return isinstance(node, ast.Constant) and node.value is Ellipsis


def _offenses(annotation: ast.expr) -> Iterator[tuple[int, str]]:
    """Concrete collections inside of one annotation, as a line and the abstract type to use."""
    match annotation:
        case ast.Name(id=name) if name in CONCRETE:
            yield annotation.lineno, f"{name} -> {CONCRETE[name]}"

        case ast.Subscript(value=ast.Name(id="Literal" | "type")):
            # values of a literal are data, not types, and ``type[X]`` is not a collection
            return

        case ast.Subscript(value=ast.Name(id="Annotated"), slice=ast.Tuple(elts=[first, *_])):
            # the rest of Annotated is metadata
            yield from _offenses(first)
            return

        case ast.Subscript(value=ast.Name(id="tuple"), slice=ast.Tuple(elts=[*_, last])) if (
            _is_ellipsis(last)
        ):
            yield annotation.lineno, "tuple[..., ...] -> Sequence"

    for child in ast.iter_child_nodes(annotation):
        if isinstance(child, ast.expr):
            yield from _offenses(child)


def _bounds(node: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef) -> Iterator[ast.expr]:
    for parameter in node.type_params:
        if isinstance(parameter, ast.TypeVar) and parameter.bound is not None:
            yield parameter.bound


def _arguments(node: ast.arguments) -> Iterator[ast.expr]:
    for argument in (*node.posonlyargs, *node.args, *node.kwonlyargs, node.vararg, node.kwarg):
        if argument is not None and argument.annotation is not None:
            yield argument.annotation


def _cast_target(target: ast.expr) -> ast.expr:
    match target:
        case ast.Constant(value=str() as text):
            parsed: ast.Expression = ast.parse(text, mode="eval")
            # the string is parsed on its own, so it is moved to the line where it is written
            ast.increment_lineno(parsed, target.lineno - 1)
            return parsed.body

        case _:
            return target


def _annotations(tree: ast.AST) -> Iterator[ast.expr]:
    for node in ast.walk(tree):
        match node:
            case ast.arguments():
                yield from _arguments(node)

            case ast.FunctionDef() | ast.AsyncFunctionDef():
                if node.returns is not None:
                    yield node.returns

                yield from _bounds(node)

            case ast.ClassDef():
                yield from _bounds(node)

            case ast.AnnAssign():
                yield node.annotation

            case ast.TypeAlias():
                yield node.value

            case ast.Call(func=ast.Name(id="cast") | ast.Attribute(attr="cast"), args=[target, *_]):
                yield _cast_target(target)


def violations(source: str, name: str = "<source>") -> Sequence[str]:
    """Concrete collection types used in annotations of ``source``, as ``name:line: message``."""
    tree: ast.Module = ast.parse(source, filename=name)
    found: MutableSet[tuple[int, str]] = set()
    for annotation in _annotations(tree):
        found.update(_offenses(annotation))

    return [f"{name}:{line}: {message}" for line, message in sorted(found)]


def test_sources_annotate_with_abstract_collections() -> None:
    found: MutableSequence[str] = []
    for directory in DIRECTORIES:
        for path in sorted((ROOT / directory).rglob("*.py")):
            found.extend(violations(path.read_text(encoding="utf-8"), str(path.relative_to(ROOT))))

    assert not found, "concrete collections in annotations:\n" + "\n".join(found)


@pytest.mark.parametrize(
    "source",
    [
        "x: dict[str, int] = {}",
        "x: list[int] = []",
        "x: set[int] = set()",
        "x: frozenset[int] = frozenset()",
        "x: tuple[int, ...] = ()",
        "x: dict = {}",
        "x: Mapping[str, list[int]] = {}",
        "x: Final[frozenset[str]] = frozenset()",
        "x: Sequence[tuple[int, ...]] = ()",
        "x: int | list[int] | None = None",
        "def f(a: dict[str, int]) -> None: ...",
        "def f(*, a: list[int]) -> None: ...",
        "def f(a: int, /, b: set[int]) -> None: ...",
        "def f(*args: list[int]) -> None: ...",
        "def f(**kwargs: dict[str, int]) -> None: ...",
        "def f() -> list[int]: ...",
        "async def f() -> tuple[int, ...]: ...",
        "class A:\n    x: list[int]",
        "type Alias = dict[str, int]",
        "type Alias = str | tuple[str, ...]",
        "def f[T: list[int]](a: T) -> T: ...",
        "class A[T: dict[str, int]]: ...",
        "y = cast(dict[str, int], x)",
        "y = typing.cast('list[int]', x)",
        "x: Annotated[list[int], Verifier(check)] = []",
    ],
)
def test_the_check_finds_concrete_collections(source: str) -> None:
    assert violations(source)


@pytest.mark.parametrize(
    "source",
    [
        "x: Mapping[str, int] = {}",
        "x: MutableMapping[str, int] = {}",
        "x: Sequence[int] = []",
        "x: MutableSequence[int] = []",
        "x: Set[int] = frozenset()",
        "x: MutableSet[int] = set()",
        "x: tuple[int, str, bool] = (1, 'a', True)",
        "x: tuple[()] = ()",
        "x: type[list] = list",
        "x: Literal['list', 'dict']",
        "x: Annotated[Sequence[int], Verifier(list)] = ()",
        "def f(a: Iterable[int]) -> Sequence[int]: ...",
        "y = list(x)",
        "y = dict(a=1) | {}",
        "y = cast('Mapping[str, int]', x)",
        "isinstance(x, list | dict)",
        "values = {'list': list, 'set': set}",
    ],
)
def test_the_check_accepts_abstract_collections(source: str) -> None:
    assert not violations(source)


def test_the_check_reports_the_line_of_each_offense() -> None:
    source = "x: int = 1\n\n\ndef f(a: list[int]) -> dict[str, int]: ...\n"

    assert violations(source, "sample.py") == [
        "sample.py:4: dict -> Mapping or MutableMapping",
        "sample.py:4: list -> Sequence or MutableSequence",
    ]
