"""What changes the data: forms, deletions, the title, the Markdown preview and the chat."""

from collections.abc import Sequence
from datetime import UTC, datetime
from urllib.parse import urlencode

from haiway import State
from starlette.exceptions import HTTPException
from starlette.requests import Request
from starlette.responses import Response

from paive import (
    FormErrors,
    Paging,
    bind_form,
    fragment_response,
    mount_base,
    read_form,
    read_form_values,
    read_multipart,
    ui,
)
from paive.components import QUERY_PARAM, ChatStatus
from paive.markup import Redirect, htmx
from paive.pages import changed

from . import data
from .data import Task, TaskForm, suggest_people
from .pages import parsed_query, task_of
from .views import refusal, task_form, tasks_view, team_field, title_edit, title_field, title_view

UPLOAD_LIMIT = 5_000_000  # bytes of a whole form, files included
TEXT_LIMIT = 65_536
BULK_LIMIT = 65_536  # bytes of the keys of a bulk action


async def save_task(request: Request) -> Response:
    """Create a task (``POST tasks``) or change one (``PUT tasks/{id}``)."""
    base = mount_base(request)
    task = task_of(request) if "task_id" in request.path_params else None
    if "task_id" in request.path_params and task is None:
        return refusal("No such task.", 404)

    form = await read_multipart(request, limit=UPLOAD_LIMIT)
    if form is None:
        return refusal("The form is too large.", 413)

    match bind_form(TaskForm, form.fields, messages={"title": "Enter a title"}):
        case FormErrors() as refused:
            # the summary and the form, which replace the content of the target together
            return fragment_response(
                task_form(base, task, form.fields, refused.fields), status_code=422
            )

        case valid:
            names = [
                file.filename for files in form.files.values() for file in files if file.filename
            ]
            saved = data.update(task, valid, names) if task else data.add(valid, names)
            return htmx.respond(htmx.fragment(), navigate=Redirect(url=f"{base}tasks/{saved.id}"))


async def suggest_title(request: Request) -> Response:
    """The field again with a title of the server's: it replaces the wrapper of the field."""
    base = mount_base(request)
    return fragment_response(title_field(base, "Untitled task", None))


async def suggest_assignee(request: Request) -> Response:
    """The options of the assignee field for what was typed: the content of its list."""
    return fragment_response(
        ui.suggested(suggest_people(request.query_params.get(QUERY_PARAM, "")))
    )


async def validate_title(request: Request) -> Response:
    """The live check: the whole field again, with what was typed."""
    base = mount_base(request)
    values = await read_form(request, limit=4_096)
    if values is None:
        return refusal("The title is too long.", 413)

    title = values.get("title", "")
    return fragment_response(title_field(base, title, data.title_error(title)))


async def validate_team(request: Request) -> Response:
    """The live check of the team: the whole field again, with what was sent."""
    base = mount_base(request)
    values = await read_form(request, limit=4_096)
    if values is None:
        return refusal("The team is too long.", 413)

    team = values.get("team", "")
    return fragment_response(team_field(base, team, data.team_error(team)))


async def preview(request: Request) -> Response:
    values = await read_form(request, limit=TEXT_LIMIT)
    if values is None:
        return refusal("Too long to preview.", 413)

    text = values.get("description", "")
    if len(text) > data.DESCRIPTION_MAX:  # the form refuses it too; ui.markdown takes much more
        return refusal("Too long to preview.", 422)

    return fragment_response(ui.markdown(text))


async def mark_done(request: Request) -> Response:
    task = task_of(request)
    if task is None:
        return refusal("No such task.", 404)

    data.save(task.updating(status="done"))
    # only the notice is answered; the views of the tasks refresh on the event
    return htmx.respond(
        ui.toast(f"{task.title} is done.", tone="success"), trigger=changed("tasks")
    )


async def delete_task(request: Request) -> Response:
    """The row is removed by the swap of the request; the answer is the notice alone."""
    task = task_of(request)
    if task is None:
        return refusal("No such task.", 404)

    del data.TASKS[task.id]
    return htmx.respond(ui.toast("Task deleted.", tone="success"), trigger=changed("tasks"))


class BulkForm(State):
    """What a bulk action of the list sends: the keys of the selected tasks, as a repeated field."""

    selected: Sequence[str] = ()


async def selected_tasks(request: Request) -> Sequence[Task] | None:
    """The tasks of the selected keys, ``None`` for a form which is too large.

    A ``POST`` sends the keys in its body; a ``DELETE`` may as well send them in its address.
    Keys of tasks which are gone are skipped: a row may have been deleted since it was selected.
    """
    values = await read_form_values(request, limit=BULK_LIMIT)
    if values is None:
        return None

    keys = [*values.get("selected", ()), *request.query_params.getlist("selected")]
    match bind_form(BulkForm, {"selected": keys}):
        case FormErrors():
            return []

        case BulkForm(selected=chosen):
            found = (data.TASKS.get(int(key)) for key in chosen if key.isdigit())
            return [task for task in found if task is not None]


async def bulk_answer(request: Request, notice: str) -> Response:
    """The list again, as the bar of the bulk actions left it - no row is selected any more."""
    base = mount_base(request)
    try:
        # not ``query_of``: the page the bar was on may be gone with the tasks deleted from it
        query = parsed_query(request)

    except HTTPException:
        return refusal("The list cannot be shown.", 400)

    found = data.find(query)
    paging = Paging(total=len(found), per_page=data.PER_PAGE, number=1)
    shown = query.updating(page=min(query.page, paging.count))
    return fragment_response(tasks_view(base, shown, found, notice=notice))


async def bulk_done(request: Request) -> Response:
    tasks = await selected_tasks(request)
    if tasks is None:
        return refusal("Too many tasks selected.", 413)

    for task in tasks:
        data.save(task.updating(status="done"))

    return await bulk_answer(request, f"Marked done: {len(tasks)}.")


async def bulk_delete(request: Request) -> Response:
    tasks = await selected_tasks(request)
    if tasks is None:
        return refusal("Too many tasks selected.", 413)

    for task in tasks:
        del data.TASKS[task.id]

    return await bulk_answer(request, f"Deleted: {len(tasks)}.")


async def delete_and_leave(request: Request) -> Response:
    """The same from the page of the task, which has nothing left to show."""
    base = mount_base(request)
    task = task_of(request)
    if task is None:
        return refusal("No such task.", 404)

    del data.TASKS[task.id]
    return htmx.respond(htmx.fragment(), navigate=Redirect(url=f"{base}tasks"))


async def rename(request: Request) -> Response:
    """Save of the title (``PUT``): the title again, or the form with what is wrong."""
    base = mount_base(request)
    task = task_of(request)
    if task is None:
        return refusal("No such task.", 404)

    values = await read_form(request, limit=4_096)
    if values is None:
        return refusal("The title is too long.", 413)

    title = values.get("title", "")
    if (error := data.title_error(title)) is not None:
        return fragment_response(title_edit(base, task, title, error), status_code=422)

    return fragment_response(title_view(base, data.save(task.updating(title=title))))


async def chat_send(request: Request) -> Response:
    base = mount_base(request)
    values = await read_form(request, limit=8_192)
    if values is None:
        return fragment_response(
            ui.toast("The message is too long.", tone="error"), status_code=413
        )

    text = values.get("message", "").strip()
    if not text:
        # a refused answer puts the typed text back
        return fragment_response(
            ui.toast("Write a message first.", tone="warning"), status_code=422
        )

    return fragment_response(
        htmx.fragment(
            ui.chat_message(
                text,
                author="You",
                side="outgoing",
                at=datetime.now(UTC),
                status=ChatStatus(text="Sent"),
            ),
            # the reply is asked for when the placeholder appears, and replaces it
            htmx.div(
                ui.typing(),
                hx_get=f"{base}chat/reply?{urlencode({'to': text})}",
                hx_trigger="load",
                hx_swap="outerHTML",
            ),
        )
    )


async def chat_reply(request: Request) -> Response:
    asked = request.query_params.get("to", "")
    return fragment_response(
        ui.chat_message(
            ui.markdown(f"You said: **{asked}**", breaks=True),
            author="Support",
            at=datetime.now(UTC),
        )
    )
