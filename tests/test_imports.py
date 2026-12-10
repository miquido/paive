import ast
from collections.abc import Mapping, MutableMapping, MutableSequence, MutableSet, Sequence, Set
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1] / "src" / "paive"


def top_level_imports(path: Path, /) -> Sequence[str]:
    # the paive modules or packages a file imports when it is imported - not those imported within
    # a function, which are the way out of a cycle
    found: MutableSequence[str] = []
    for node in ast.parse(path.read_text(encoding="utf-8")).body:
        match node:
            case ast.ImportFrom(module=str() as module, level=0):
                names = [module]

            case ast.Import():
                names = [alias.name for alias in node.names]

            case _:
                continue

        for name in names:
            parts = name.split(".")
            if parts[0] == "paive" and len(parts) > 1:
                found.append(parts[1])

    return found


def graph() -> Mapping[str, Set[str]]:
    # a module or a package (``components``, ``markup``) by its name, to those it imports
    edges: MutableMapping[str, MutableSet[str]] = {}
    for path in sorted(SOURCE.rglob("*.py")):
        name = path.relative_to(SOURCE).parts[0].removesuffix(".py")
        if name == "__init__":
            continue

        edges.setdefault(name, set()).update(
            imported for imported in top_level_imports(path) if imported != name
        )

    return edges


def cycle_of(edges: Mapping[str, Set[str]], /) -> Sequence[str]:
    visiting: MutableSequence[str] = []
    done: MutableSet[str] = set()

    def visit(name: str, /) -> Sequence[str]:
        if name in visiting:
            return [*visiting[visiting.index(name) :], name]

        if name in done:
            return []

        visiting.append(name)
        for imported in sorted(edges.get(name, ())):
            if found := visit(imported):
                return found

        visiting.pop()
        done.add(name)
        return []

    for name in sorted(edges):
        if found := visit(name):
            return found

    return []


def test_the_modules_of_the_library_do_not_import_each_other_in_a_cycle() -> None:
    assert not cycle_of(graph())


def test_the_check_finds_a_cycle() -> None:
    assert cycle_of({"a": {"b"}, "b": {"c"}, "c": {"a"}}) == ["a", "b", "c", "a"]
    assert not cycle_of({"a": {"b", "c"}, "b": {"c"}, "c": set()})


def test_the_modules_which_everything_imports_import_nothing_of_paive() -> None:
    edges = graph()
    assert not edges["_events"]
    assert not edges["_hooks"]
    assert not edges["_zones"]


# the imports of ``paive`` made within a function, which are the way out of an import cycle - not
# allowed in the core modules, so the cycle cannot be hidden again. None is allowed now
ALLOWED_LOCAL: Set[tuple[str, str]] = frozenset()


def test_the_core_modules_import_paive_at_the_top_only() -> None:
    found: MutableSequence[tuple[str, str]] = []
    for path in sorted(SOURCE.glob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                for inner in ast.walk(node):
                    match inner:
                        case ast.ImportFrom(module=str() as module, level=0) if module.startswith(
                            "paive"
                        ):
                            found.append((path.name, module))

                        case ast.Import(names=names):
                            found.extend(
                                (path.name, alias.name)
                                for alias in names
                                if alias.name.startswith("paive")
                            )

    assert not set(found) - ALLOWED_LOCAL


def test_the_package_exports_the_types_of_markup_a_view_is_written_with() -> None:
    import paive
    from paive import markup

    assert {"Child", "Node"} <= set(paive.__all__)
    assert paive.Node is markup.Node
    assert paive.Child is markup.Child
    assert {"Child", "Node"} <= set(markup.__all__)
