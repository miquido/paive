"""What changes the data: forms, deletions, the title, the Markdown preview and the chat."""

import asyncio
import re
from collections import UserDict
from collections.abc import AsyncIterator, Sequence
from datetime import UTC, datetime
from http import HTTPStatus
from typing import Annotated, Any
from uuid import uuid4

from haiway import State, ValidationError, ctx
from starlette.exceptions import HTTPException
from starlette.responses import Response

from examples.showcase import data, pages, views
from examples.showcase.data import (
    PreviewForm,
    Query,
    ServiceForm,
    Task,
    TaskForm,
    TeamForm,
    TitleForm,
    suggest_people,
)
from examples.showcase.languages import ShowcaseTexts
from paive import (
    Bounds,
    Download,
    FormErrors,
    Paging,
    Remove,
    Submitted,
    UploadedFile,
    action,
    current_request,
    event_stream_response,
    fragment,
    fragment_response,
    read_multipart,
    refusal,
    ui,
    update,
)
from paive.components import (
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
BULK_LIMIT = 65_536  # bytes of the keys of a bulk action
TITLE_MISSING = {"title": "Enter a title"}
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


def sent(submitted: Submitted[Any], name: str, /) -> str:
    """The text of a field as it was sent, for the control which shows it again."""
    return next(iter(submitted.values.get(name, ())), "")


def error_of(submitted: Submitted[Any], name: str, /) -> str | None:
    """What is wrong with a field, if anything."""
    match submitted.result:
        case FormErrors(fields=fields):
            return fields.get(name)

        case _:
            return None


def no_such_task() -> Response:
    return refusal("No such task.", status_code=404)


class ExportForm(State):
    """How many of the newest entries of the activity are exported."""

    rows: Annotated[int, Bounds(min=1, max=len(data.ACTIVITY))]


@action("/activity/export", limit=4_096)
async def export_activity(submitted: Submitted[ExportForm]) -> Response:
    """Export the activity: checked first, then the browser is told to save the file."""
    match submitted.result:
        case FormErrors():
            return refusal(f"Choose between 1 and {len(data.ACTIVITY)} rows.", status_code=422)

        case ExportForm(rows=rows):
            return update(
                ui.toast("Export ready", tone="success"),
                navigate=Download(endpoint=pages.activity_download.at(rows=rows)),
            )


@action("/activity/export/elsewhere")
async def export_elsewhere(origin: str = "") -> Response:
    """Export from a file server: the origin of the address decides if the page may save it."""
    try:
        answer = Download(endpoint=f"{origin}/activity/export?rows=3")

    except ValidationError:
        # an origin which `DownloadSources` does not list is refused when the answer is made
        return refusal("That origin is not one the page saves files from.", status_code=422)

    return update(ui.toast("Export ready", tone="success"), navigate=answer)


async def upload_refused(exc: HTTPException) -> Response | None:
    """The answer to a form which was not read: a too large one is told beside its files."""
    if exc.status_code != HTTPStatus.CONTENT_TOO_LARGE:
        return None  # the standard one

    # the files alone, as nothing of the form is known: what was typed stays in the page
    return update(
        views.attachments_field("The files are too large. Choose smaller ones."),
        status_code=exc.status_code,
    )


@action("/tasks", limit=UPLOAD_LIMIT, messages=TITLE_MISSING, refused=upload_refused)
async def create_task(submitted: Submitted[TaskForm]) -> Response:
    return saved_task(None, submitted)


@action(
    "/tasks/{task_id}",
    method="put",
    limit=UPLOAD_LIMIT,
    messages=TITLE_MISSING,
    refused=upload_refused,
)
async def save_task(submitted: Submitted[TaskForm], task_id: int) -> Response:
    task = data.TASKS.get(task_id)
    return no_such_task() if task is None else saved_task(task, submitted)


def saved_task(task: Task | None, submitted: Submitted[TaskForm], /) -> Response:
    """Save what was sent as a new task or as ``task``, and show its page."""
    match submitted.result:
        case FormErrors(fields=errors):
            # the summary and the form, which replace each other together
            return update(views.task_form(task, submitted.values, errors), status_code=422)

        case form:
            names = [
                file.filename
                for files in submitted.files.values()
                for file in files
                if file.filename
            ]
            saved = data.update(task, form, names) if task else data.add(form, names)
            return update(navigate=pages.task_page.at(saved.id))


@fragment("/tasks/suggest-title")
async def suggest_title() -> Response:
    """The field again with a title of the server's: it replaces the wrapper of the field."""
    return update(views.title_field("Untitled task", None))


@fragment("/tasks/assignees")
async def suggest_assignee(query: str = "") -> Response:
    """The options of the assignee field for what was typed (the parameter ``QUERY_PARAM``)."""
    return fragment_response(ui.suggested(*suggest_people(query)))


@action("/tasks/validate-title", limit=4_096, messages=TITLE_MISSING)
async def validate_title(submitted: Submitted[TitleForm]) -> Response:
    """The live check: the whole field again, with what was typed."""
    return update(views.title_field(sent(submitted, "title"), error_of(submitted, "title")))


@action("/tasks/validate-team", limit=4_096)
async def validate_team(submitted: Submitted[TeamForm]) -> Response:
    """The live check of the team: the whole field again, with what was sent."""
    return update(views.team_field(sent(submitted, "team"), error_of(submitted, "team")))


@action("/tasks/preview", limit=65_536)
async def preview(submitted: Submitted[PreviewForm]) -> Response:
    match submitted.result:
        case FormErrors():
            return refusal("Too long to preview.", status_code=422)

        case PreviewForm(description=text):
            return fragment_response(ui.markdown(text))


@action("/tasks/{task_id}/done")
async def mark_done(task_id: int) -> Response:
    task = data.TASKS.get(task_id)
    if task is None:
        return no_such_task()

    data.save(task.updating(status="done"))
    # only the notice is answered; the views of the tasks refresh on the event
    return update(ui.toast(f"{task.title} is done.", tone="success"), changed="tasks")


@action("/tasks/{task_id}/duplicate")
async def duplicate_task(task_id: int) -> Response:
    task = data.TASKS.get(task_id)
    if task is None:
        return no_such_task()

    data.duplicate(task)
    return update(ui.toast(f"{task.title} duplicated.", tone="success"), changed="tasks")


def tasks_download(tasks: Sequence[Task], /) -> Response:
    """Tell the browser to save the tasks as a file, and say so."""
    return update(
        ui.toast("Export ready", tone="success"),
        navigate=Download(
            endpoint=pages.tasks_download.at(selected=[str(task.id) for task in tasks])
        ),
    )


@action("/tasks/{task_id}/export")
async def export_task(task_id: int) -> Response:
    task = data.TASKS.get(task_id)
    return no_such_task() if task is None else tasks_download([task])


@action("/tasks/{task_id}", method="delete")
async def delete_task(task_id: int) -> Response:
    """The answer removes the row, says so, and has the views of the tasks refresh."""
    if data.TASKS.pop(task_id, None) is None:
        return no_such_task()

    return update(
        Remove(target=views.row_target(task_id)),
        ui.toast("Task deleted.", tone="success"),
        changed="tasks",
    )


@action("/tasks/{task_id}/delete")
async def delete_and_leave(task_id: int) -> Response:
    """The same from the page of the task, which has nothing left to show."""
    if data.TASKS.pop(task_id, None) is None:
        return no_such_task()

    return update(navigate=pages.tasks)


def bulk_answer(query: Query, notice: str, /) -> Response:
    """The list again, as the bar of the bulk actions left it - no row is selected any more."""
    found = data.find(query)
    # the page the bar was on may be gone with the tasks deleted from it
    paging = Paging(total=len(found), per_page=data.PER_PAGE, number=1)
    shown = query.updating(page=min(query.page, paging.count))
    return update(views.tasks_panel(shown, found, notice=notice))


class BulkForm(State):
    """What a bulk action of the list sends: the keys of the selected tasks, as a repeated field."""

    selected: Sequence[str] = ()


@action("/tasks/bulk/done", limit=BULK_LIMIT)
async def bulk_done(submitted: Submitted[BulkForm], query: Query) -> Response:
    tasks = data.tasks_of(submitted.values.get("selected", ()))
    for task in tasks:
        data.save(task.updating(status="done"))

    return bulk_answer(query, f"Marked done: {len(tasks)}.")


@action("/tasks/bulk/export", limit=BULK_LIMIT)
async def bulk_export(submitted: Submitted[BulkForm]) -> Response:
    return tasks_download(data.tasks_of(submitted.values.get("selected", ())))


@action("/tasks/bulk", method="delete")
async def bulk_delete(query: Query, selected: Sequence[str] = ()) -> Response:
    # htmx sends the keys of a ``DELETE`` in its address
    tasks = data.tasks_of(selected)
    for task in tasks:
        del data.TASKS[task.id]

    return bulk_answer(query, f"Deleted: {len(tasks)}.")


@action("/tasks/{task_id}/title", method="put", limit=4_096, messages=TITLE_MISSING)
async def rename(submitted: Submitted[TitleForm], task_id: int) -> Response:
    """Save of the title: the title again, or the form with what is wrong."""
    task = data.TASKS.get(task_id)
    if task is None:
        return no_such_task()

    match submitted.result:
        case FormErrors(fields=errors):
            form = views.title_edit(task, sent(submitted, "title"), errors.get("title"))
            return update(form, status_code=422)

        case TitleForm(title=title):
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


@action("/chat/send")
async def chat_send() -> Response:
    # read here and not by a ``Submitted``, as the composer shows why a message is refused: a
    # ``limit`` answers a body above it by itself, with a toast
    form = await read_multipart(current_request(), limit=CHAT_LIMIT)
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


def _decided(key: str, status: ChatStatus, /) -> Response:
    # the step again, saying what was chosen first
    if REFUND_KEY.fullmatch(key) is None:
        return refusal("No such refund.", status_code=404)

    return update(refund_step(ctx.state(Refunds).decided.setdefault(key, status), key))


@action("/chat/refund/{key}/approve")
async def chat_approve(key: str) -> Response:
    return _decided(key, ChatStatus(text="Approved", tone="success"))


@action("/chat/refund/{key}/reject")
async def chat_reject(key: str) -> Response:
    return _decided(key, ChatStatus(text="Rejected", tone="error"))


def refund_request(key: str, /) -> ChatApproval:
    """What the refund step of ``key`` waits for, its buttons asking the handlers above."""
    return ChatApproval(
        prompt="Support wants to refund 8.50 to order 1042. Approve?",
        approve=Action(endpoint=chat_approve.at(key=key)),
        reject=Action(endpoint=chat_reject.at(key=key)),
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


@action("/chat/retry")
async def chat_retry() -> Response:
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


@action("/flow/{key}/advance")
async def advance_stage(key: str, picked: str | None = None) -> Response:
    """Move a stage of the release pipeline on: the whole graph, drawn again, is the answer, with
    the stage which was picked (the query ``picked``) still picked."""
    if data.advance_stage(key) is None:
        return refusal(ctx.state(ShowcaseTexts).no_such_stage, status_code=404)

    return update(views.pipeline(picked if picked in data.PIPELINE else None))


@action("/flow/{key}/pick")
async def pick_stage(key: str) -> Response:
    """A stage picked: the whole graph again, with the stage as the current one."""
    if key not in data.PIPELINE:
        return refusal(ctx.state(ShowcaseTexts).no_such_stage, status_code=404)

    return update(views.pipeline(key))


@action("/flow/jobs/rebuild")
async def rebuild_jobs() -> Response:
    """Answer with the whole graph of the jobs again: a graph with a viewport keeps its zoom."""
    return update(views.large_pipeline())


@action("/flow/jobs/{key}/pick")
async def pick_job(key: str) -> Response:
    """A job picked: the whole graph of the jobs again, with the job as the current one; the zoom
    is kept."""
    if key not in views.LARGE_KEYS:
        return refusal(ctx.state(ShowcaseTexts).no_such_stage, status_code=404)

    return update(views.large_pipeline(key))


@action(
    "/flow/services",
    limit=4_096,
    messages=lambda: {"name": ctx.state(ShowcaseTexts).name_missing},
)
async def add_service(submitted: Submitted[ServiceForm]) -> Response:
    """Add a service: the form again (emptied, or refused with what was sent) and the graph."""
    match submitted.result:
        case FormErrors() as errors:
            return update(views.service_form(submitted.values, errors), status_code=422)

        case ServiceForm(name=name, depends_on=depends_on):
            data.add_service(name.strip(), depends_on or None)
            return update(views.services(), views.service_form())


@action("/flow/services/{key}/remove")
async def remove_service(key: str) -> Response:
    """Remove a service with its links: the graph and the form, whose choices follow it."""
    if not data.remove_service(key):
        return refusal(ctx.state(ShowcaseTexts).no_such_service, status_code=404)

    return update(views.services(), views.service_form())
