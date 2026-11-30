"""What changes the data: forms, deletions, the title, the Markdown preview and the chat."""

from datetime import UTC, datetime
from urllib.parse import urlencode

from starlette.requests import Request
from starlette.responses import Response

from paive import (
    FormErrors,
    bind_form,
    fragment_response,
    mount_base,
    read_form,
    read_multipart,
    ui,
)
from paive.components import ChatStatus
from paive.markup import Redirect, htmx
from paive.pages import changed

from . import data
from .data import TaskForm
from .pages import task_of
from .views import task_form, title_edit, title_field, title_view

UPLOAD_LIMIT = 5_000_000  # bytes of a whole form, files included
TEXT_LIMIT = 65_536


async def save_task(request: Request) -> Response:
    """Create a task (``POST tasks``) or change one (``PUT tasks/{id}``)."""
    base = mount_base(request)
    task = task_of(request) if "task_id" in request.path_params else None
    if "task_id" in request.path_params and task is None:
        return fragment_response(ui.message("No such task.", tone="error"), status_code=404)

    form = await read_multipart(request, limit=UPLOAD_LIMIT)
    if form is None:
        return fragment_response(
            ui.message("The form is too large.", tone="error"), status_code=413
        )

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


async def validate_title(request: Request) -> Response:
    """The live check: the whole field again, with what was typed."""
    base = mount_base(request)
    values = await read_form(request, limit=4_096)
    if values is None:
        return Response(status_code=413)

    title = values.get("title", "")
    return fragment_response(title_field(base, title, data.title_error(title)))


async def preview(request: Request) -> Response:
    values = await read_form(request, limit=TEXT_LIMIT)
    if values is None:
        return Response(status_code=413)

    text = values.get("description", "")
    if len(text) > data.DESCRIPTION_MAX:  # the form refuses it too; ui.markdown takes much more
        return fragment_response(ui.message("Too long to preview.", tone="error"), status_code=422)

    return fragment_response(ui.markdown(text))


async def mark_done(request: Request) -> Response:
    task = task_of(request)
    if task is None:
        return Response(status_code=404)

    data.save(task.updating(status="done"))
    # only the notice is answered; the views of the tasks refresh on the event
    return htmx.respond(
        ui.toast(f"{task.title} is done.", tone="success"), trigger=changed("tasks")
    )


async def delete_task(request: Request) -> Response:
    """The row is removed by the swap of the request; the answer is the notice alone."""
    task = task_of(request)
    if task is None:
        return Response(status_code=404)

    del data.TASKS[task.id]
    return htmx.respond(ui.toast("Task deleted.", tone="success"), trigger=changed("tasks"))


async def delete_and_leave(request: Request) -> Response:
    """The same from the page of the task, which has nothing left to show."""
    base = mount_base(request)
    task = task_of(request)
    if task is None:
        return Response(status_code=404)

    del data.TASKS[task.id]
    return htmx.respond(htmx.fragment(), navigate=Redirect(url=f"{base}tasks"))


async def rename(request: Request) -> Response:
    """Save of the title (``PUT``): the title again, or the form with what is wrong."""
    base = mount_base(request)
    task = task_of(request)
    if task is None:
        return Response(status_code=404)

    values = await read_form(request, limit=4_096)
    if values is None:
        return Response(status_code=413)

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
