import ast
import inspect
from collections.abc import MutableMapping
from pathlib import Path
from typing import Any

import pytest
from starlette.applications import Starlette
from starlette.routing import Route

from tests._asgi import call
from tools.docs_examples import blocks_of, documents

ROOT = Path(__file__).parent.parent
APP_NAMES = ("app", "application")


async def drive(app: Starlette, name: str, /) -> None:
    async with app.router.lifespan_context(app):
        status, _, _ = await call(app, "GET", "/")
        assert status == 200, f"GET / of `{name}` answered {status}"
        for route in app.routes:
            if not isinstance(route, Route) or "{" in route.path or route.path == "/":
                continue
            if route.methods is None or "GET" not in route.methods:
                continue
            status, _, _ = await call(app, "GET", route.path)
            assert status == 200, f"GET {route.path} of `{name}` answered {status}"


def test_the_python_blocks_of_the_documents_are_found() -> None:
    assert [path.name for path in documents()].count("README.md") == 1
    assert sum(len(tuple(blocks_of(path.read_text(encoding="utf-8")))) for path in documents()) > 50


@pytest.mark.asyncio
@pytest.mark.parametrize("path", documents(), ids=lambda path: str(path.relative_to(ROOT)))
async def test_the_python_blocks_of_a_document_run(
    path: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    blocks = tuple(blocks_of(path.read_text(encoding="utf-8")))
    if not blocks:
        pytest.skip("no python blocks")

    # blocks serving a directory find one; the blocks import nothing from the working directory
    (tmp_path / "static").mkdir()
    monkeypatch.chdir(tmp_path)
    namespace: MutableMapping[str, Any] = {"__name__": "docs_example"}
    for line, source in blocks:
        code = compile(
            source,
            f"{path.relative_to(ROOT)}:{line}",
            "exec",
            flags=ast.PyCF_ALLOW_TOP_LEVEL_AWAIT,
        )
        before = {name: namespace.get(name) for name in APP_NAMES}
        outcome = eval(code, namespace)
        if inspect.isawaitable(outcome):
            await outcome
        for name in APP_NAMES:
            created = namespace.get(name)
            if isinstance(created, Starlette) and created is not before[name]:
                await drive(created, f"{path.relative_to(ROOT)}:{line}")


def test_a_fence_of_a_list_is_dedented_and_a_marked_block_is_left_out() -> None:
    text = (
        "- an item\n\n"
        "    ```python\n"
        "    if True:\n"
        "        x = 1\n"
        "    ```\n\n"
        "<!-- not-run -->\n"
        "```python\n"
        "import myapp\n"
        "```\n\n"
        "```python\n"
        "y = 2\n"
        "```\n"
    )
    assert list(blocks_of(text)) == [(3, "if True:\n    x = 1\n"), (13, "y = 2\n")]


def test_an_unterminated_fence_is_an_error() -> None:
    with pytest.raises(ValueError, match="unterminated"):
        tuple(blocks_of("```python\nx = 1\n"))
