"""What changes the data: forms, deletions, the title, the Markdown preview and the chat."""

import asyncio
import re
from collections import UserDict
from collections.abc import AsyncIterator, Sequence
from datetime import UTC, datetime
from uuid import uuid4

from haiway import State, ValidationError, ctx
from starlette.exceptions import HTTPException
from starlette.requests import Request
from starlette.responses import Response

from examples.showcase import data, pages, views
from examples.showcase.data import ServiceForm, Task, TaskForm, suggest_people
from examples.showcase.languages import ShowcaseTexts
from paive import (
    Download,
    Endpoint,
    FormErrors,
    Paging,
    Remove,
    UploadedFile,
    bind_form,
    event_stream_response,
    fragment_response,
    read_form,
    read_form_values,
    read_multipart,
    refusal,
    ui,
    update,
)
from paive.components import (
    QUERY_PARAM,
    Action,
    ChatApproval,
    ChatAttachment,
    ChatAttachments,
    ChatPending,
    ChatStatus,
    Term,
)
from paive.markup import Node, htmx

UPLOAD_LIMIT = 5_000_000  # bytes of a whole form, files included
TEXT_LIMIT = 65_536
BULK_LIMIT = 65_536  # bytes of the keys of a bulk action
CHAT_PACE = 0.1  # seconds between the changes of a reply: a few a second, never one per word
CHAT_SLOW_PACE = 0.75  # the same for a slow reply, which there is time to stop
CHAT_ARTICLES = 3  # the changes of the step of a reply while it is pending
CHAT_WORDS = 4  # the words a change of a reply adds
CHAT_TEXT_LIMIT = 8_192  # bytes of the text of a message
CHAT_FILE_SIZE = 1_000_000  # bytes of a file of a message
CHAT_FILE_COUNT = 3  # files of a message
CHAT_FILE_TYPES = (".txt", ".md", ".csv", ".pdf", "image/*")
# the files a message takes: what the composer tells the user of, and the server checks again
CHAT_FILES = ChatAttachments(
    accept=CHAT_FILE_TYPES,
    max_size=CHAT_FILE_SIZE,
    max_files=CHAT_FILE_COUNT,
)
# the whole body of a message: its text, its files and the headers of the parts. The body is held
# whole (three to four times over while it is read), so the limit is what the files need, no more
CHAT_LIMIT = CHAT_TEXT_LIMIT + CHAT_FILE_COUNT * CHAT_FILE_SIZE + 16_384


async def export_activity(request: Request) -> Response:
    """Export the activity: checked first, then the browser is told to save the file."""
    values = await read_form(request, limit=4_096)
    if values is None:
        return refusal("The form is too large.", status_code=413)

    try:
        rows = int(values.get("rows", ""))

    except ValueError:
        rows = 0

    if not 1 <= rows <= len(data.ACTIVITY):
        return refusal(f"Choose between 1 and {len(data.ACTIVITY)} rows.", status_code=422)

    return update(
        ui.toast("Export ready", tone="success"),
        navigate=Download(endpoint=Endpoint(pages.activity_download, query={"rows": rows})),
    )


async def export_elsewhere(request: Request) -> Response:
    """Export from a file server: the origin of the address decides if the page may save it."""
    origin = request.query_params.get("origin", "")
    try:
        answer = Download(endpoint=f"{origin}/activity/export?rows=3")

    except ValidationError:
        # an origin which `DownloadSources` does not list is refused when the answer is made
        return refusal("That origin is not one the page saves files from.", status_code=422)

    return update(ui.toast("Export ready", tone="success"), navigate=answer)


async def save_task(request: Request) -> Response:
    """Create a task (``POST tasks``) or change one (``PUT tasks/{id}``)."""
    task = pages.task_of(request) if "task_id" in request.path_params else None
    if "task_id" in request.path_params and task is None:
        return refusal("No such task.", status_code=404)

    form = await read_multipart(request, limit=UPLOAD_LIMIT)
    if form is None:
        return refusal("The form is too large.", status_code=413)

    match bind_form(TaskForm, form.fields, messages={"title": "Enter a title"}):
        case FormErrors() as refused:
            # the summary and the form, which replace each other together
            return update(views.task_form(task, form.fields, refused.fields), status_code=422)

        case valid:
            names = [
                file.filename for files in form.files.values() for file in files if file.filename
            ]
            saved = data.update(task, valid, names) if task else data.add(valid, names)
            return update(navigate=Endpoint(pages.task_page, task_id=saved.id))


async def suggest_title(request: Request) -> Response:
    """The field again with a title of the server's: it replaces the wrapper of the field."""
    return update(views.title_field("Untitled task", None))


async def suggest_assignee(request: Request) -> Response:
    """The options of the assignee field for what was typed: the content of its list."""
    return fragment_response(
        ui.suggested(*suggest_people(request.query_params.get(QUERY_PARAM, "")))
    )


async def validate_title(request: Request) -> Response:
    """The live check: the whole field again, with what was typed."""
    values = await read_form(request, limit=4_096)
    if values is None:
        return refusal("The title is too long.", status_code=413)

    title = values.get("title", "")
    return update(views.title_field(title, data.title_error(title)))


async def validate_team(request: Request) -> Response:
    """The live check of the team: the whole field again, with what was sent."""
    values = await read_form(request, limit=4_096)
    if values is None:
        return refusal("The team is too long.", status_code=413)

    team = values.get("team", "")
    return update(views.team_field(team, data.team_error(team)))


async def preview(request: Request) -> Response:
    values = await read_form(request, limit=TEXT_LIMIT)
    if values is None:
        return refusal("Too long to preview.", status_code=413)

    text = values.get("description", "")
    if len(text) > data.DESCRIPTION_MAX:  # the form refuses it too; ui.markdown takes much more
        return refusal("Too long to preview.", status_code=422)

    return fragment_response(ui.markdown(text))


async def mark_done(request: Request) -> Response:
    task = pages.task_of(request)
    if task is None:
        return refusal("No such task.", status_code=404)

    data.save(task.updating(status="done"))
    # only the notice is answered; the views of the tasks refresh on the event
    return update(ui.toast(f"{task.title} is done.", tone="success"), changed="tasks")


async def duplicate_task(request: Request) -> Response:
    task = pages.task_of(request)
    if task is None:
        return refusal("No such task.", status_code=404)

    data.duplicate(task)
    return update(ui.toast(f"{task.title} duplicated.", tone="success"), changed="tasks")


def tasks_download(tasks: Sequence[Task], /) -> Response:
    """Tell the browser to save the tasks as a file, and say so."""
    return update(
        ui.toast("Export ready", tone="success"),
        navigate=Download(
            endpoint=Endpoint(pages.tasks_download, query={"selected": [task.id for task in tasks]})
        ),
    )


async def export_task(request: Request) -> Response:
    task = pages.task_of(request)
    if task is None:
        return refusal("No such task.", status_code=404)

    return tasks_download([task])


async def delete_task(request: Request) -> Response:
    """The answer removes the row, says so, and has the views of the tasks refresh."""
    task = pages.task_of(request)
    if task is None:
        return refusal("No such task.", status_code=404)

    del data.TASKS[task.id]
    return update(
        Remove(target=views.row_target(task.id)),
        ui.toast("Task deleted.", tone="success"),
        changed="tasks",
    )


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
    try:
        # not ``query_of``: the page the bar was on may be gone with the tasks deleted from it
        query = pages.parsed_query(request)

    except HTTPException:
        return refusal("The list cannot be shown.", status_code=400)

    found = data.find(query)
    paging = Paging(total=len(found), per_page=data.PER_PAGE, number=1)
    shown = query.updating(page=min(query.page, paging.count))
    return update(views.tasks_panel(shown, found, notice=notice))


async def bulk_done(request: Request) -> Response:
    tasks = await selected_tasks(request)
    if tasks is None:
        return refusal("Too many tasks selected.", status_code=413)

    for task in tasks:
        data.save(task.updating(status="done"))

    return await bulk_answer(request, f"Marked done: {len(tasks)}.")


async def bulk_export(request: Request) -> Response:
    tasks = await selected_tasks(request)
    if tasks is None:
        return refusal("Too many tasks selected.", status_code=413)

    return tasks_download(tasks)


async def bulk_delete(request: Request) -> Response:
    tasks = await selected_tasks(request)
    if tasks is None:
        return refusal("Too many tasks selected.", status_code=413)

    for task in tasks:
        del data.TASKS[task.id]

    return await bulk_answer(request, f"Deleted: {len(tasks)}.")


async def delete_and_leave(request: Request) -> Response:
    """The same from the page of the task, which has nothing left to show."""
    task = pages.task_of(request)
    if task is None:
        return refusal("No such task.", status_code=404)

    del data.TASKS[task.id]
    return update(navigate=pages.tasks)


async def rename(request: Request) -> Response:
    """Save of the title (``PUT``): the title again, or the form with what is wrong."""
    task = pages.task_of(request)
    if task is None:
        return refusal("No such task.", status_code=404)

    values = await read_form(request, limit=4_096)
    if values is None:
        return refusal("The title is too long.", status_code=413)

    title = values.get("title", "")
    if (error := data.title_error(title)) is not None:
        return update(views.title_edit(task, title, error), status_code=422)

    return update(views.title_view(data.save(task.updating(title=title))))


def _chat_refusal(text: str, status_code: int, /) -> Response:
    # a refusal is answered with its text, which the composer shows as its error; the toast is out
    # of band, so it is placed in the page and not in the error
    return fragment_response(
        htmx.fragment(text, ui.toast(text, tone="error")), status_code=status_code
    )


def _taken(file: UploadedFile) -> bool:
    # the type the browser claims, read as the composer reads it: an extension of the name, a type,
    # or a kind of types ("image/*")
    name, kind = file.filename.lower(), file.content_type.lower()
    return any(
        name.endswith(entry)
        if entry.startswith(".")
        else kind.startswith(entry.removesuffix("*"))
        if entry.endswith("/*")
        else kind == entry
        for entry in CHAT_FILE_TYPES
    )


def _chips(files: Sequence[UploadedFile]) -> Sequence[ChatAttachment] | str:
    # the chips of the files of a message, or why they are refused. The names and the types are what
    # the browser sent: shown as text, checked again here, never trusted
    if len(files) > CHAT_FILE_COUNT:
        return f"Attach {CHAT_FILE_COUNT} files at most."

    if any(len(file.data) > CHAT_FILE_SIZE for file in files):
        return f"A file is larger than {CHAT_FILE_SIZE // 1_000_000} MB."

    # the showcase keeps no file: the message shows them, with nothing to save
    try:
        chips = [ChatAttachment(name=file.filename, size=len(file.data)) for file in files]

    except ValidationError:
        # a chip needs a name, which the browser may have sent blank
        return "A file has no name."

    if not all(_taken(file) for file in files):
        return "A file is not of a type the chat takes."

    return chips


async def chat_send(request: Request) -> Response:
    form = await read_multipart(request, limit=CHAT_LIMIT)
    if form is None:
        return _chat_refusal("The message and its files are too large.", 413)

    text = (form.fields.get("message") or [""])[0].strip()
    if len(text.encode()) > CHAT_TEXT_LIMIT:
        return _chat_refusal("The message is too long.", 413)

    attachments = _chips(form.files.get(CHAT_FILES.name, ()))
    if isinstance(attachments, str):
        return _chat_refusal(attachments, 422)

    if not text and not attachments:
        return fragment_response(htmx.fragment("Write a message first."), status_code=422)

    # the answer is a stream: the message sent, then the reply as it grows
    return event_stream_response(ui.chat_stream(_reply(text, attachments)))


async def _reply(text: str, attachments: Sequence[ChatAttachment]) -> AsyncIterator[Node]:
    """The items of the answer to ``text``, each one whole again whenever it changes.

    A message with "slow" in it is answered slowly, long enough to press Stop; one with "fail"
    breaks after the reply has begun, which leaves the reply interrupted; one with "broken" breaks
    before anything is answered, which the log says and the composer gets the text back for; one
    with "late" waits before it answers, long enough to press Stop before anything is placed; one
    with "refund" asks the reader on the way to approve a refund.
    """
    if "broken" in text.lower():
        raise RuntimeError("The answer broke before it began")

    if "late" in text.lower():
        await asyncio.sleep(CHAT_SLOW_PACE * CHAT_ARTICLES)

    pace = CHAT_SLOW_PACE if "slow" in text.lower() else CHAT_PACE
    # the ids of this answer's items, unique in the page however many messages are sent
    key = uuid4().hex[:12]
    step, reply = f"chat-step-{key}", f"chat-reply-{key}"
    yield ui.chat_message(
        text or None,
        author="You",
        side="outgoing",
        at=datetime.now(UTC),
        status=ChatStatus(text="Sent"),
        id=f"chat-sent-{key}",
        attachments=attachments,
    )
    # a message of files alone is searched for by their names
    query = text or ", ".join(attachment.name for attachment in attachments)
    for read in range(1, CHAT_ARTICLES + 1):
        yield _search(query, read, ChatPending(), step)
        await asyncio.sleep(pace)

    yield _search(query, CHAT_ARTICLES, ChatStatus(text="Done", tone="success"), step)
    # a message about a refund is answered by a step which turns into a question to the reader
    if "refund" in text.lower():
        yield refund_step(ChatPending(), key)
        await asyncio.sleep(pace)
        yield refund_step(refund_request(key), key)

    words = (
        f"You said: **{query}**. We read {CHAT_ARTICLES} help articles about it, and this reply "
        "grows a few words at a time, as a reply which is still being written does. Press Stop "
        "to end it early: what was written stays, marked as stopped."
    ).split(" ")
    # a few words a change - each change sends the whole reply again
    for shown in range(CHAT_WORDS, len(words), CHAT_WORDS):
        yield ui.chat_message(
            ui.markdown(" ".join(words[:shown])),
            author="Support",
            status=ChatPending(),
            id=reply,
        )
        if "fail" in text.lower():
            raise RuntimeError("The reply broke off")

        await asyncio.sleep(pace)

    yield ui.chat_message(
        ui.markdown(" ".join(words)), author="Support", at=datetime.now(UTC), id=reply
    )


# the key of a refund step: one of each chat page shown, or the key of the reply which asked for one
REFUND_KEY = re.compile(r"(?:page-)?[0-9a-f]{12}")


class Decisions(UserDict[str, ChatStatus]):
    """What was chosen for each refund step, by its key; a mapping which changes, as a `State`
    holds only ones which do not."""


class Refunds(State):
    """The choices of the refund steps: one record of the application, entered into its context.

    The first choice holds: another one sent for the same step (from a second tab, or a page left
    open) is answered with the step as it was decided.
    """

    decided: Decisions


def refund_step(status: ChatStatus | ChatPending | ChatApproval, key: str, /) -> Node:
    """The step which asks the reader to approve a refund, and says what was chosen."""
    return ui.chat_step(
        "Approve the refund",
        ui.key_values(Term(name="Order", value="1042"), Term(name="Amount", value="8.50")),
        description="8.50 to order 1042",
        status=status,
        at=datetime.now(UTC),
        id=f"chat-refund-{key}",
    )


async def _decided(request: Request, status: ChatStatus, /) -> Response:
    # the step again, saying what was chosen first
    key = request.path_params["key"]
    if REFUND_KEY.fullmatch(key) is None:
        return refusal("No such refund.", status_code=404)

    return update(refund_step(ctx.state(Refunds).decided.setdefault(key, status), key))


async def chat_approve(request: Request) -> Response:
    return await _decided(request, ChatStatus(text="Approved", tone="success"))


async def chat_reject(request: Request) -> Response:
    return await _decided(request, ChatStatus(text="Rejected", tone="error"))


def refund_request(key: str, /) -> ChatApproval:
    """What the refund step of ``key`` waits for, its buttons asking the handlers above."""
    return ChatApproval(
        prompt="Support wants to refund 8.50 to order 1042. Approve?",
        approve=Action(endpoint=Endpoint(chat_approve, key=key)),
        reject=Action(endpoint=Endpoint(chat_reject, key=key)),
    )


def unsent_message(status: ChatStatus, /, *, retry: bool) -> Node:
    """A message of the reader which failed, with Retry, or was sent once it was retried."""
    return ui.chat_message(
        "Is a refund possible for order 1042?",
        author="Ada Lovelace",
        side="outgoing",
        at=datetime.now(UTC),
        status=status,
        id="chat-unsent",
        retry=Action(endpoint=chat_retry) if retry else None,
    )


async def chat_retry(request: Request) -> Response:
    """Send the failed message again: this time it goes."""
    return update(unsent_message(ChatStatus(text="Sent"), retry=False))


def _search(text: str, read: int, status: ChatStatus | ChatPending, step: str, /) -> Node:
    return ui.chat_step(
        "Searched the help articles",
        ui.key_values(
            Term(name="Query", value=text),
            Term(name="Articles read", value=str(read)),
        ),
        description=text,
        status=status,
        id=step,
    )


async def advance_stage(request: Request) -> Response:
    """Move a stage of the release pipeline on: the whole graph, drawn again, is the answer, with
    the stage which was picked (the query ``picked``) still picked."""
    if data.advance_stage(request.path_params["key"]) is None:
        return refusal(ctx.state(ShowcaseTexts).no_such_stage, status_code=404)

    picked = request.query_params.get("picked")
    return update(views.pipeline(picked if picked in data.PIPELINE else None))


async def pick_stage(request: Request) -> Response:
    """A stage picked: the whole graph again, with the stage as the current one."""
    key = request.path_params["key"]
    if key not in data.PIPELINE:
        return refusal(ctx.state(ShowcaseTexts).no_such_stage, status_code=404)

    return update(views.pipeline(key))


async def rebuild_jobs(request: Request) -> Response:
    """Answer with the whole graph of the jobs again: a graph with a viewport keeps its zoom."""
    return update(views.large_pipeline())


async def pick_job(request: Request) -> Response:
    """A job picked: the whole graph of the jobs again, with the job as the current one; the zoom
    is kept."""
    key = request.path_params["key"]
    if key not in views.LARGE_KEYS:
        return refusal(ctx.state(ShowcaseTexts).no_such_stage, status_code=404)

    return update(views.large_pipeline(key))


async def add_service(request: Request) -> Response:
    """Add a service: the form again (emptied, or refused with what was sent) and the graph."""
    values = await read_form(request, limit=4_096, keep_blank_values=True)
    if values is None:
        return refusal("The form is too large.", status_code=413)

    match bind_form(ServiceForm, values, messages={"name": ctx.state(ShowcaseTexts).name_missing}):
        case FormErrors() as refused:
            return update(views.service_form(values, refused), status_code=422)

        case valid:
            data.add_service(valid.name.strip(), valid.depends_on or None)
            return update(views.services(), views.service_form())


async def remove_service(request: Request) -> Response:
    """Remove a service with its links: the graph and the form, whose choices follow it."""
    if not data.remove_service(request.path_params["key"]):
        return refusal(ctx.state(ShowcaseTexts).no_such_service, status_code=404)

    return update(views.services(), views.service_form())
