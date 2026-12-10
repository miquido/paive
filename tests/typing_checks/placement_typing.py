"""Calls of ``view`` which the type checker has to accept and to refuse.

Never executed; the lines carrying ``pyright: ignore`` are the ones which must not type check, as in
``markup_typing``. The behaviour is tested in ``tests/test_placement.py``.
"""

from starlette.requests import Request
from starlette.responses import Response

from paive import Endpoint, KeyedView, Remove, View, update, view
from paive.markup import Child, Node, htmx

__all__ = ("accepted", "refused")


class Task:
    id: int = 1


@view()
def greeting(*content: Child) -> Node:
    return htmx.section(*content)


@view
def _task_row(task: Task, selected: bool = False) -> Node:
    return htmx.li(str(task.id), str(selected))


# the lambda of a key is typed by the checker, from the first parameter of the function
task_row = _task_row.keyed(lambda task: task.id)


async def task_page(request: Request) -> Response:
    return Response()


@view(name="alone")
def alone() -> Node:
    return htmx.p()


def accepted() -> None:
    keyed: KeyedView[int, [Task, bool]] = task_row
    plain: View[[]] = alone
    task_row(Task())
    task_row(Task(), selected=True)
    greeting("a", htmx.b("b"))
    update(greeting(), task_row(Task()), Remove(target=keyed.target(1)))
    update(greeting(), status_code=422, changed="tasks", navigate="refresh")
    update(navigate=task_page)
    update(navigate=Endpoint(task_page, task_id=1))
    plain.target()
    task_row.target(1)


def refused() -> None:
    task_row(1)  # pyright: ignore[reportArgumentType]
    task_row.target("x")  # pyright: ignore[reportArgumentType]
    task_row.keyed(lambda task: task)  # pyright: ignore[reportAttributeAccessIssue,reportUnknownLambdaType,reportUnknownMemberType]
    alone.keyed(lambda x: x)  # pyright: ignore[reportAttributeAccessIssue,reportUnknownLambdaType,reportUnknownMemberType]
    greeting.target(1)  # pyright: ignore[reportCallIssue]
    update(greeting(), status_code="422")  # pyright: ignore[reportArgumentType]
    update(htmx.p(), Task())  # pyright: ignore[reportArgumentType]
    update(navigate="/tasks")  # pyright: ignore[reportArgumentType]
