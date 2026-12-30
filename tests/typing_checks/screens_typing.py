"""Declared handlers which the type checker has to accept and to refuse.

Never executed; the lines carrying ``pyright: ignore`` are the ones which must not type check, as in
``markup_typing``. The behaviour is tested in ``tests/test_screens.py``
and ``tests/test_submitted.py``.
"""

import sys
from collections.abc import Awaitable, Sequence
from typing import Literal, assert_type

from haiway import State
from starlette.exceptions import HTTPException
from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Mount, Route

from paive import (
    Action,
    ActionHandler,
    Address,
    Endpoint,
    FormErrors,
    FragmentHandler,
    Handler,
    ScreenHandler,
    Submitted,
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


@screen("/tasks/{task_id}/files/{name}", parent=task_page)
async def task_file(task_id: int, name: str) -> Response:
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


class TaskForm(State):
    title: str


@action("/tasks/{task_id}", method="patch", limit=1_000, strip=True, messages={"title": "Name it"})
async def edit_task(
    submitted: Submitted[TaskForm], task_id: int, *, tab: Literal["details", "history"] = "details"
) -> Response:
    match submitted.result:
        case FormErrors() as errors:
            assert_type(errors, FormErrors)

        case form:
            assert_type(form, TaskForm)

    return Response()


@action("/tasks/new", limit=1_000, messages=lambda: {"title": "Name it"})
async def new_task(submitted: Submitted[TaskForm]) -> Response:
    return Response()


async def own_answer(exc: HTTPException) -> Response:
    return Response(status_code=exc.status_code)


async def own_or_standard(exc: HTTPException) -> Response | None:
    return Response(status_code=413) if exc.status_code == 413 else None


async def plain(request: Request) -> Response:
    return Response()


def accepted() -> None:
    keyed: FragmentHandler[[int]] = task_history
    bare: ActionHandler[[]] = add_task
    child: ScreenHandler[[int, str]] = task_file
    child.at(7, "notes")
    screen("/tasks/archived", parent=tasks)(archived)
    screen("/tasks/archived", parent=None)(archived)
    assert_type(screen("/a", refused=own_answer)(archived), ScreenHandler[[]])
    assert_type(fragment("/a", refused=own_or_standard)(archived), FragmentHandler[[]])
    assert_type(action("/a", refused=own_answer)(archived), ActionHandler[[]])
    handled: ActionHandler[[], [Submitted[TaskForm]]] = action(
        "/a", limit=1_000, refused=own_or_standard
    )(formed)
    handled.at()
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
    ui.back_link()
    ui.back_link("Tasks", href=tasks)
    ui.lazy(endpoint=task_history.at(task_id=7))
    ui.button("Save", Action(endpoint=save_task.at(task_id=7)))
    ui.button("Add", Action(endpoint=add_task))
    update(navigate=task_page.at(7))
    update(navigate=tasks)
    application(routes=[*declared(task_page), Route("/plain", plain)])
    application(routes=declared(task_page))
    Mount("/admin", routes=declared(tasks))
    submitted = Submitted(values={}, files={}, result=TaskForm(title="A"))
    assert_type(submitted, Submitted[TaskForm])
    assert_type(edit_task.at(task_id=7, tab="history"), Endpoint)
    assert_type(edit_task(submitted, task_id=7), Awaitable[Response])
    edit_task.at(7)
    new_task.at()
    new_task(submitted)
    bare_calls: ActionHandler[[], [Submitted[TaskForm]]] = new_task
    ui.button("Save", Action(endpoint=edit_task.at(task_id=7)))
    ui.button("New", Action(endpoint=bare_calls))
    declared(edit_task, new_task)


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
    screen("/x", parent=task_history)  # pyright: ignore[reportArgumentType]
    screen("/x", parent=add_task)  # pyright: ignore[reportArgumentType]
    screen("/x", parent=task_page.at(7))  # pyright: ignore[reportArgumentType]
    screen("/x", parent="/tasks")  # pyright: ignore[reportArgumentType]
    screen("/x", parent=plain)  # pyright: ignore[reportArgumentType]
    screen("/x", tasks)  # pyright: ignore[reportCallIssue]
    fragment("/x", parent=tasks)  # pyright: ignore[reportCallIssue]
    action("/x", parent=tasks)  # pyright: ignore[reportCallIssue]
    ui.back_link(href=7)  # pyright: ignore[reportArgumentType]
    screen("/x")(synchronous)  # pyright: ignore[reportArgumentType]
    screen("/x")(texts)  # pyright: ignore[reportArgumentType]
    task: ScreenHandler[[int]] = save_task  # pyright: ignore[reportAssignmentType]
    task.at(1)
    refused_forms(Submitted(values={}, files={}, result=TaskForm(title="A")))


def refused_forms(submitted: Submitted[TaskForm]) -> None:
    edit_task.at(submitted, 7)  # pyright: ignore[reportCallIssue]
    edit_task.at()  # pyright: ignore[reportCallIssue]
    edit_task(7)  # pyright: ignore[reportCallIssue]
    edit_task(submitted)  # pyright: ignore[reportCallIssue]
    edit_task(submitted, task_id="x")  # pyright: ignore[reportArgumentType]
    edit_task(Submitted(values={}, files={}, result=Query()), 7)  # pyright: ignore[reportArgumentType]
    new_task.at(submitted)  # pyright: ignore[reportCallIssue]
    new_task()  # pyright: ignore[reportCallIssue]
    same: ActionHandler[[]] = new_task  # pyright: ignore[reportAssignmentType]
    same.at()
    # a limit without a form, and a form which is not first
    action("/x", limit=1)(unformed)  # pyright: ignore[reportArgumentType]
    action("/x", limit=1)(formed_second)  # pyright: ignore[reportArgumentType]
    action("/x", limit="1")  # pyright: ignore[reportArgumentType]
    # htmx sends no body with this method
    action("/x", method="delete", limit=1)  # pyright: ignore[reportArgumentType]
    # a function which gives no messages
    action("/x", limit=1, messages=str)  # pyright: ignore[reportArgumentType]
    action("/x", refused=plain)  # pyright: ignore[reportArgumentType]
    screen("/x", refused=synchronous)  # pyright: ignore[reportArgumentType]
    fragment("/x", refused=archived)  # pyright: ignore[reportArgumentType]
    action("/x", limit=1, refused=lambda exc: None)  # pyright: ignore
    action("/x", strip=True)  # pyright: ignore[reportCallIssue]
    action("/x", messages={})  # pyright: ignore[reportCallIssue]
    # a form without a limit is an address which asks for the form: no error where it is declared,
    # but where the address is written
    action("/x")(formed).at()  # pyright: ignore[reportCallIssue]


async def archived() -> Response:
    return Response()


async def unformed(value: int) -> Response:
    return Response()


async def formed(submitted: Submitted[TaskForm]) -> Response:
    return Response()


async def formed_second(value: int, submitted: Submitted[TaskForm]) -> Response:
    return Response()


def synchronous(value: int) -> Response:
    return Response()


async def texts(value: int) -> str:
    return ""
