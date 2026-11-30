"""The Python blocks of the documentation: extraction, shared by the tests and ``make docs-examples``.

``python -m tools.docs_examples --check`` (``make docs-examples``) writes every block to a module
of a temporary directory, with a ``pyrightconfig.json``, and runs pyright (basic) on them, each
block on its own; ``python -m tools.docs_examples DIRECTORY`` only writes them. A block which
cannot run is marked by an HTML comment line ``<!-- not-run -->`` right before its fence; such
blocks are left out everywhere.
"""

import json
import re
import subprocess  # nosec B404
import sys
import tempfile
from collections.abc import Iterator, MutableSequence, Sequence
from pathlib import Path
from typing import Final

ROOT: Final = Path(__file__).resolve().parent.parent
SKIP_MARKER: Final = "<!-- not-run -->"
# docs/recipes.md only includes the snippet of skills/paive/references/recipes.md
INCLUDING: Final = ROOT / "docs" / "recipes.md"


def documents() -> Sequence[Path]:
    """The documents whose Python blocks are tested: not the generated reference, nor the pages
    which only include a snippet of another document."""
    return (
        ROOT / "README.md",
        *(path for path in sorted((ROOT / "docs").glob("*.md")) if path != INCLUDING),
        ROOT / "llms.txt",
        ROOT / "skills" / "paive" / "SKILL.md",
        *sorted((ROOT / "skills" / "paive" / "references").glob("*.md")),
    )


def blocks_of(text: str, /) -> Iterator[tuple[int, str]]:
    """Yield the line of the fence and the source of every ``python`` block not marked as not run.

    The fence of a block inside a list is indented, and so is its code: the indent is removed.
    """
    lines: Sequence[str] = text.splitlines()
    start: int | None = None
    indent: int = 0
    skipped: bool = False
    body: MutableSequence[str] = []
    for number, line in enumerate(lines, start=1):
        if start is None:
            if re.fullmatch(r"\s*```python\s*", line):
                start = number
                indent = len(line) - len(line.lstrip())
                skipped = number > 1 and lines[number - 2].strip() == SKIP_MARKER
                body = []
        elif line.strip() == "```":
            if not skipped:
                yield start, "\n".join(body) + "\n"
            start = None
        else:
            body.append(line[indent:])
    if start is not None:
        raise ValueError(f"unterminated python fence at line {start}")


def write_modules(target: Path, /) -> Sequence[Path]:
    """Write one module per block and the pyright configuration, return the modules.

    A block is checked on its own: a later block repeating the name of an earlier one (a handler
    shown twice, differently) must not be judged against it.
    """
    target.mkdir(parents=True, exist_ok=True)
    written: MutableSequence[Path] = []
    for path in documents():
        name = str(path.relative_to(ROOT)).replace("/", "__").replace(".", "_").replace("-", "_")
        for line, source in blocks_of(path.read_text(encoding="utf-8")):
            module = target / f"{name}__{line}.py"
            module.write_text(source, encoding="utf-8")
            written.append(module)
    (target / "pyrightconfig.json").write_text(
        json.dumps(
            {
                "pythonVersion": "3.15",
                "venvPath": str(ROOT),
                "venv": ".venv",
                "include": ["."],
                "typeCheckingMode": "basic",
                "reportMissingImports": True,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    return written


def check() -> int:
    """Run pyright on the blocks written to a temporary directory, return its exit status."""
    with tempfile.TemporaryDirectory() as directory:
        write_modules(Path(directory))
        return subprocess.run(  # nosec B603 B607
            ["pyright", "--project", str(Path(directory) / "pyrightconfig.json")],
            check=False,
        ).returncode


if __name__ == "__main__":
    match sys.argv[1:]:
        case ["--check"]:
            raise SystemExit(check())

        case [directory]:
            for module in write_modules(Path(directory)):
                print(module)

        case _:
            raise SystemExit("usage: python -m tools.docs_examples (--check | DIRECTORY)")
