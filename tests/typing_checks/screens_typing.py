"""Declared handlers which the type checker has to accept and to refuse.

Never executed; the lines carrying ``pyright: ignore`` are the ones which must not type check, as in
``markup_typing``. The behaviour is tested in ``tests/test_screens.py``.
"""

import sys
from collections.abc import Awaitable, Sequence
from typing import Literal, assert_type

from haiway import State
from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Mount, Route

from paive import (
    Action,
    ActionHandler,
    Address,
    Endpoint,
    FragmentHandler,
    Handler,
    ScreenHandler,
    action,
    address,
    application,
    declared,
    fragment,
    screen,
    ui,
    update,
)

__all__ = ("accepted", "refused")


class Query(State):
    page: int = 1


@screen("/tasks")
async def tasks(query: Query) -> Response:
    return Response()


@screen("/tasks/{task_id}")
async def task_page(task_id: int, *, tab: Literal["details", "history"] = "details") -> Response:
    return Response()


@fragment("/tasks/{task_id}/history")
async def task_history(task_id: int) -> Response:
    return Response()


@action("/tasks/{task_id}", method="put")
async def save_task(task_id: int) -> Response:
    return Response()


@action("/tasks")
async def add_task() -> Response:
    return Response()


async def plain(request: Request) -> Response:
    return Response()


def accepted() -> None:
    keyed: FragmentHandler[[int]] = task_history
    bare: ActionHandler[[]] = add_task
    handler: Handler = task_page
    target: Address = task_page.at(7)
    assert_type(task_page.at(task_id=7, tab="history"), Endpoint)
    assert_type(task_page(7), Awaitable[Response])
    assert_type(declared(sys.modules[__name__], task_page, save_task), Sequence[Route])
    tasks.at(Query())
    tasks.at(query=Query(page=2))
    keyed.at(7)
    bare.at()
    address(handler)
    address(target)
    ui.link("Task", href=task_page.at(7))
    ui.link("Tasks", href=tasks)
    ui.lazy(endpoint=task_history.at(task_id=7))
    ui.button("Save", Action(endpoint=save_task.at(task_id=7)))
    ui.button("Add", Action(endpoint=add_task))
    update(navigate=task_page.at(7))
    update(navigate=tasks)
    application(routes=[*declared(task_page), Route("/plain", plain)])
    application(routes=declared(task_page))
    Mount("/admin", routes=declared(tasks))


def refused() -> None:
    task_page.at()  # pyright: ignore[reportCallIssue]
    task_page.at(task_id="x")  # pyright: ignore[reportArgumentType]
    task_page.at(7, "history")  # pyright: ignore[reportCallIssue]
    task_page.at(7, tab="nope")  # pyright: ignore[reportArgumentType]
    task_page.at(7, other=1)  # pyright: ignore[reportCallIssue]
    tasks.at()  # pyright: ignore[reportCallIssue]
    tasks.at(page=2)  # pyright: ignore[reportCallIssue]
    add_task.at(1)  # pyright: ignore[reportCallIssue]
    task_page()  # pyright: ignore[reportCallIssue]
    declared(plain)  # pyright: ignore[reportArgumentType]
    declared("pages")  # pyright: ignore[reportArgumentType]
    action("/x", method="get")  # pyright: ignore[reportArgumentType]
    screen("/x")(synchronous)  # pyright: ignore[reportArgumentType]
    screen("/x")(texts)  # pyright: ignore[reportArgumentType]
    task: ScreenHandler[[int]] = save_task  # pyright: ignore[reportAssignmentType]
    task.at(1)


def synchronous(value: int) -> Response:
    return Response()


async def texts(value: int) -> str:
    return ""
