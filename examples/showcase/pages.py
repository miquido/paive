"""The pages and the fragments which are asked for with GET."""

import asyncio
import csv
import io
from collections.abc import AsyncIterator, Sequence
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from haiway import ValidationError, ctx
from starlette.exceptions import HTTPException
from starlette.requests import Request
from starlette.responses import Response

from examples.showcase import actions, data, views
from examples.showcase.common import FILES_ORIGIN
from examples.showcase.data import ACTIVITY, ASSIGNEES, LATEST, STATUSES, Query, Task
from examples.showcase.languages import ShowcaseTexts
from paive import (
    Action,
    Endpoint,
    Node,
    Paging,
    ServerEvent,
    Target,
    download_response,
    event_stream_response,
    formatting,
    fragment_response,
    refusal,
    ui,
    update,
)
from paive.components import (
    ChartPending,
    ChatAttachment,
    ChatStatus,
    Crumb,
    Datum,
    LazyTab,
    Series,
    Tab,
    Term,
    TimelineEntry,
    parse_json_field,
)
from paive.markup import htmx

PAUSE = 1.0  # seconds between the entries of the live feed
FLOW_PAUSE = 1.5  # seconds between the messages of the live build
PAGE = 10  # entries of the activity timeline in a page
CHAT_LOG = Target(id="chat-log")
TASK_DETAILS = Target(id="task-details")  # the dialog which task_details fills


def parsed_query(request: Request, /) -> Query:
    """The query of the list as the address says it; one which is not understood is a 404."""
    try:
        return Query.of(request.query_params)

    except ValueError, ValidationError:
        raise HTTPException(404) from None


def query_of(request: Request, /) -> Query:
    """The query of the list; one the list cannot show, a page beyond the last, is a 404."""
    query = parsed_query(request)
    try:
        Paging(total=len(data.find(query)), per_page=data.PER_PAGE, number=query.page)
        return query

    except ValueError, ValidationError:
        raise HTTPException(404) from None


def task_of(request: Request, /) -> Task | None:
    return data.TASKS.get(int(request.path_params["task_id"]))


async def missing(request: Request, /) -> Response:
    return views.shell(
        request,
        "Not found",
        ui.empty_state(
            "Nothing is kept under this address.",
            title="No such task",
            heading_level=2,
            actions=ui.link_button("Back to the tasks", href=tasks),
        ),
        current=tasks,
        status_code=404,
    )


async def dashboard(request: Request) -> Response:
    by_status = data.counts("status")
    by_assignee = data.counts("assignee")
    total = len(data.TASKS)
    done = by_status.get("done", 0)
    words = ctx.state(ShowcaseTexts)
    return views.shell(
        request,
        words.dashboard,
        ui.stats(
            ui.stat(words.tasks, value=str(total)),
            *(
                ui.stat(words.statuses[status], value=str(by_status.get(status, 0)))
                for status in STATUSES
            ),
        ),
        ui.grid(
            ui.card(
                ui.bar_chart(
                    "Tasks by status",
                    data=[Datum(label=name, value=by_status.get(name, 0)) for name in STATUSES],
                ),
                title="Status",
                heading_level=2,
            ),
            ui.card(
                ui.donut_chart(
                    "Tasks by assignee",
                    data=[Datum(label=name, value=by_assignee.get(name, 0)) for name in ASSIGNEES],
                    description="All tasks",
                    center=str(total),
                    center_description="tasks",
                ),
                title="Assignees",
                heading_level=2,
            ),
            ui.card(
                ui.grouped_bar_chart(
                    "Tasks per assignee and status",
                    labels=[name.split()[0] for name in ASSIGNEES],
                    series=[
                        Series(
                            name=status,
                            values=[
                                sum(
                                    1
                                    for task in data.TASKS.values()
                                    if task.assignee == name and task.status == status
                                )
                                for name in ASSIGNEES
                            ],
                        )
                        for status in STATUSES
                    ],
                    description="Tasks by status, per assignee",
                    stacked=True,
                ),
                title="Workload",
                heading_level=2,
            ),
            ui.card(
                ui.line_chart(
                    "Tasks finished per week",
                    labels=["W1", "W2", "W3", "W4", "W5"],
                    series=[
                        Series(name="Finished", values=[2, 4, 3, 6, 5]),
                        Series(name="Opened", values=[3, 3, 5, 4, 6]),
                    ],
                    area=True,
                ),
                ui.hstack(
                    ui.text("Last week", tone="muted", size="small"),
                    ui.sparkline(2, 4, 3, 6, 5, label="Finished"),
                    ui.sparkline(3, 3, 5, 4, 6, label="Opened", size="small"),
                ),
                title="Throughput",
                heading_level=2,
            ),
            ui.card(
                ui.bar_chart("Reviews being counted", data=ChartPending()),
                title="Loading",
                heading_level=2,
            ),
            ui.card(
                ui.bar_chart(
                    "Reviews per reviewer",
                    data=[],
                    description="This week",
                    orientation="horizontal",
                ),
                title="No data",
                heading_level=2,
            ),
            min="large",
            label="Charts",
        ),
        ui.grid(
            ui.section(
                ui.meter("Share of tasks done", value=done / total if total else 0, high=0.8),
                ui.progress("Sprint", value=0.6),
                title="Progress",
                description="How far the work has come",
            ),
            ui.section(
                ui.list_view(
                    *(
                        ui.list_row(
                            task.title,
                            description=task.assignee,
                            leading=ui.avatar(task.assignee, decorative=True),
                            trailing=ui.tag(
                                task.priority, tone=views.PRIORITY_TONES[task.priority]
                            ),
                            href=Endpoint(task_page, task_id=task.id),
                        )
                        for task in list(data.TASKS.values())[-4:]
                    ),
                    label="Newest tasks",
                ),
                title="Newest",
                actions=ui.link_button("All tasks", href=tasks, variant="ghost"),
            ),
            min="medium",
        ),
        current=dashboard,
    )


async def tasks(request: Request) -> Response:
    words = ctx.state(ShowcaseTexts)
    query = query_of(request)
    return views.shell(
        request,
        words.tasks,
        views.tasks_panel(query, data.find(query)),
        current=tasks,
        actions=ui.link_button(words.new_task, href=new_task, variant="primary", icon="plus"),
    )


async def tasks_list(request: Request) -> Response:
    try:
        query = query_of(request)

    except HTTPException:
        # an answer to a request of htmx is swapped in: a refusal which says nothing there
        return refusal("The list has no such page.", status_code=404)

    return update(views.tasks_panel(query, data.find(query)))


async def search(request: Request) -> Response:
    text = request.query_params.get("find", "").strip().lower()
    if not text:
        return fragment_response(ui.text("Type to find a task.", tone="muted"))

    matches = [task for task in data.TASKS.values() if text in task.title.lower()][:5]
    if not matches:
        return fragment_response(ui.text("Nothing found.", tone="muted"))

    return fragment_response(
        ui.list_view(
            *(
                ui.list_row(task.title, href=Endpoint(task_page, task_id=task.id))
                for task in matches
            ),
            label="Found",
        )
    )


async def new_task(request: Request) -> Response:
    words = ctx.state(ShowcaseTexts)
    return views.shell(
        request,
        words.new_task,
        views.task_form(None, {}, {}),
        current=tasks,
        crumbs=[Crumb(label=words.tasks, href=tasks), Crumb(label=words.new_task)],
    )


async def edit_task(request: Request) -> Response:
    task = task_of(request)
    if task is None:
        return await missing(request)

    words = ctx.state(ShowcaseTexts)
    return views.shell(
        request,
        words.edit_task.format(title=task.title),
        views.task_form(task, views.form_values(task), {}),
        current=tasks,
        crumbs=[
            Crumb(label=words.tasks, href=tasks),
            Crumb(label=task.title, href=Endpoint(task_page, task_id=task.id)),
            Crumb(label=words.edit),
        ],
    )


async def task_page(request: Request) -> Response:
    task = task_of(request)
    if task is None:
        return await missing(request)

    attachments = Target(id="task-attachments")
    removal = Target(id="task-removal")
    address = Target(id="task-address")
    link = Target(id="task-link")
    blank = Target(id="task-blank")
    metadata = parse_json_field(task.metadata)
    words = ctx.state(ShowcaseTexts)
    return views.shell(
        request,
        task.title,
        ui.columns(
            ui.vstack(
                views.title_view(task),
                ui.tabs(
                    Tab(
                        key="overview",
                        label=words.overview,
                        content=ui.key_values(
                            Term(name="Status", value=views.status_badge(task)),
                            Term(name="Assignee", value=task.assignee),
                            Term(name="Estimate", value=f"{task.estimate} h"),
                            Term(name="Due", value=formatting.day(task.due) if task.due else "-"),
                            Term(
                                name="Labels",
                                value=ui.flow(*(ui.tag(label) for label in task.labels)),
                            ),
                            Term(name="Notes", value=task.notes or "-"),
                        ),
                    ),
                    Tab(
                        key="description",
                        label=words.description_tab,
                        content=ui.markdown(task.description, copy=True),
                    ),
                    Tab(
                        key="changes",
                        label=words.changes,
                        content=ui.text_diff(
                            task.previous, task.description, label="The last change"
                        ),
                    ),
                    Tab(
                        key="data",
                        label=words.data,
                        content=ui.vstack(
                            ui.json_view(metadata, label="Metadata"),
                            ui.json_block(metadata, label="As JSON"),
                            ui.copy_value(f"run_{task.id}"),
                            ui.json_view(
                                {
                                    "tags": ["first"],
                                    "steps": ["plan", "answer"],
                                    "limits": {"depth": 3},
                                    **{f"input_{number}": number for number in range(1, 9)},
                                },
                                label="Inputs of the last run",
                                max_items=3,
                            ),
                            ui.hstack(
                                htmx.code(f"/tasks/{task.id}", id=address.id),
                                ui.copy_button(value=address, label="Copy the address"),
                                ui.copy_button(value=str(task.id)),
                                ui.field(
                                    "Link",
                                    name="link",
                                    value=f"/tasks/{task.id}",
                                    readonly=True,
                                    id=link,
                                ),
                                ui.copy_button(value=link, label="Copy the link"),
                                htmx.span(id=blank.id),
                                ui.copy_button(value=blank, label="Copy the blank"),
                                wrap=True,
                            ),
                            ui.code_block(
                                f"curl -X GET /tasks/{task.id}",
                                label="Ask for it",
                                language="shell",
                                copy=True,
                            ),
                        ),
                    ),
                    LazyTab(
                        key="history",
                        label=words.history,
                        endpoint=Endpoint(task_history, task_id=task.id),
                        placeholder=ui.skeleton(2),
                    ),
                    label=words.task,
                    id="task-tabs",
                ),
            ),
            ui.vstack(
                ui.card(
                    ui.hstack(
                        ui.avatar(task.assignee),
                        ui.text(task.assignee, weight="medium"),
                    ),
                    ui.button_group(
                        ui.open_dialog(
                            "Details",
                            target=TASK_DETAILS,
                            variant="secondary",
                            load_endpoint=Endpoint(task_details, task_id=task.id),
                        ),
                        ui.open_dialog("Attachments", target=attachments, variant="secondary"),
                        label="More about the task",
                    ),
                    ui.hstack(
                        ui.popover(
                            "Labels?",
                            ui.text("Labels group tasks; change them in the edit form."),
                            id="labels-help",
                            title="About labels",
                            size="small",
                        ),
                        ui.tooltip("Estimate?", "Hours of work left", id="estimate-help"),
                    ),
                    title="Task",
                    heading_level=2,
                ),
                ui.button_group(
                    ui.link_button("Edit", href=Endpoint(edit_task, task_id=task.id), icon="edit"),
                    ui.open_dialog("Delete", target=removal, variant="danger"),
                    label="Task actions",
                ),
            ),
        ),
        ui.dialog(ui.loading(), id=TASK_DETAILS, title="Details"),
        ui.sheet(
            ui.list_view(
                *(ui.list_row(name, leading=ui.icon("file")) for name in task.attachments),
                label="Files",
            )
            if task.attachments
            else ui.empty_state(title="No attachments", heading_level=3),
            id=attachments,
            title="Attachments",
        ),
        ui.confirm_dialog(
            id=removal,
            title="Delete the task?",
            message=f"{task.title} is removed for good.",
            action=Action(endpoint=Endpoint(actions.delete_and_leave, task_id=task.id)),
            confirm_label="Delete",
            confirm_icon="trash",
        ),
        current=tasks,
        crumbs=[Crumb(label="Tasks", href=tasks), Crumb(label=task.title)],
    )


async def task_details(request: Request) -> Response:
    task = task_of(request)
    if task is None:
        return refusal("No such task.", status_code=404)

    return fragment_response(
        ui.vstack(
            ui.key_values(
                Term(name="Number", value=str(task.id)),
                Term(name="Priority", value=task.priority),
                layout="columns",
            ),
            ui.button(
                "Reload",
                Action(
                    endpoint=Endpoint(task_details, task_id=task.id),
                    target=ui.dialog_body(TASK_DETAILS),
                ),
                variant="secondary",
            ),
        )
    )


async def task_history(request: Request) -> Response:
    task = task_of(request)
    if task is None:
        return refusal("No such task.", status_code=404)

    return fragment_response(
        ui.list_view(
            ui.list_row("Created", description=task.assignee, leading=ui.icon("plus")),
            ui.list_row(f"Now {task.status}", leading=ui.icon("clock")),
            label="History",
        )
    )


async def task_title_edit(request: Request) -> Response:
    task = task_of(request)
    if task is None:
        return refusal("No such task.", status_code=404)

    return fragment_response(views.title_edit(task, task.title, None))


async def task_title(request: Request) -> Response:
    """Cancel of the title form: the title as it is."""
    task = task_of(request)
    if task is None:
        return refusal("No such task.", status_code=404)

    return fragment_response(views.title_view(task))


def export_csv(rows: int, /) -> str:
    """The first ``rows`` entries of the activity as CSV."""
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(("when", "actor", "title"))
    for entry in ACTIVITY[:rows]:
        writer.writerow((entry.at.isoformat(), entry.actor, entry.title))

    return out.getvalue()


async def activity(request: Request) -> Response:
    return views.shell(
        request,
        "Activity",
        # an export which has to be validated is a form: its answer is a `Download`
        ui.form(
            ui.number_field(
                "Rows to export",
                name="rows",
                value=len(ACTIVITY),
                required=True,
            ),
            ui.button("Export a part", "submit"),
            endpoint=actions.export_activity,
            label="Export",
        ),
        ui.timeline(
            *ACTIVITY[:PAGE],
            label="Activity",
            id="activity",
            heading_level=2,
            more_endpoint=Endpoint(activity_more, query={"after": PAGE}),
            live_endpoint=activity_events,
        ),
        current=activity,
        # what the page lists is saved by a link, which leaves the page and its live feed be; a
        # file of another origin (`DownloadSources`) is saved through a frame, and a missing one
        # shows a toast
        actions=ui.hstack(
            ui.download_button("Export all", endpoint=activity_download),
            ui.download_button(
                "Export from the file server", endpoint=f"{FILES_ORIGIN}/activity/export?rows=3"
            ),
            ui.download_button("Export a missing file", endpoint=f"{FILES_ORIGIN}/files/missing"),
            ui.button(
                "Export from the file server, answered",
                Action(
                    endpoint=Endpoint(actions.export_elsewhere, query={"origin": FILES_ORIGIN}),
                ),
            ),
            ui.button(
                "Export from another origin",
                Action(
                    endpoint=Endpoint(
                        actions.export_elsewhere, query={"origin": "https://unlisted.example"}
                    ),
                ),
            ),
            wrap=True,
        ),
    )


async def missing_file(request: Request) -> Response:
    """What a file server answers for a file it does not have: no page, only the status."""
    return Response("Not found", status_code=404, media_type="text/plain")


async def activity_download(request: Request) -> Response:
    """The activity as a file: ``?rows=`` entries, all of them by default."""
    try:
        rows = int(request.query_params.get("rows", len(ACTIVITY)))

    except ValueError:
        return refusal("There is no such number of rows.", status_code=404)

    return download_response(export_csv(rows), filename="activity.csv")


def tasks_csv(tasks: Sequence[Task], /) -> str:
    """The tasks as CSV."""
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(("id", "title", "status", "priority", "assignee"))
    for task in tasks:
        writer.writerow((task.id, task.title, task.status, task.priority, task.assignee))

    return out.getvalue()


async def tasks_download(request: Request) -> Response:
    """The tasks of the ``?selected=`` keys as a file; keys of tasks which are gone are skipped."""
    found = (
        data.TASKS.get(int(key))
        for key in request.query_params.getlist("selected")
        if key.isdigit()
    )
    return download_response(
        tasks_csv([task for task in found if task is not None]), filename="tasks.csv"
    )


async def activity_more(request: Request) -> Response:
    try:
        after = int(request.query_params.get("after", 0))

    except ValueError:
        return refusal("There is nothing after that.", status_code=404)

    following = after + PAGE
    return fragment_response(
        ui.timeline_entries(
            *ACTIVITY[after:following],
            more_endpoint=Endpoint(activity_more, query={"after": following})
            if following < len(ACTIVITY)
            else None,
        )
    )


async def news() -> AsyncIterator[Node | ServerEvent]:
    # the first two are on the day of the newest entry, the last one on the next day
    for entry in (
        TimelineEntry(title="Build started.", at=LATEST + timedelta(hours=1), actor="CI"),
        TimelineEntry(
            title="Tests passed.",
            at=LATEST + timedelta(hours=2),
            actor="CI",
            icon="check",
            tone="success",
        ),
        TimelineEntry(
            title="Deployed.",
            at=LATEST + timedelta(hours=9),
            actor="CI",
            icon="success",
            tone="success",
        ),
    ):
        await asyncio.sleep(PAUSE)
        yield ui.timeline_entries(entry)  # swapped in at the top of the list

    # the stream ends here: `pv:end` is written and the list closes it


async def activity_events(request: Request) -> Response:
    return event_stream_response(news())


async def flow(request: Request) -> Response:
    words = ctx.state(ShowcaseTexts)
    return views.shell(
        request,
        words.flow,
        ui.section(views.pipeline(), title=words.pipeline_title, heading_level=2),
        ui.section(views.live_pipeline(0), title=words.live_title, heading_level=2),
        ui.section(
            ui.vstack(
                ui.button(
                    words.large_rebuild,
                    Action(endpoint=actions.rebuild_jobs),
                    id="rebuild-jobs",
                    variant="secondary",
                    size="small",
                ),
                views.large_pipeline(),
            ),
            title=words.large_title,
            heading_level=2,
        ),
        ui.section(
            ui.vstack(views.service_form(), views.services()),
            title=words.services_title,
            heading_level=2,
        ),
        current=flow,
    )


async def stages() -> AsyncIterator[Node | ServerEvent]:
    for finished in range(1, len(views.LIVE_STAGES)):
        await asyncio.sleep(FLOW_PAUSE)
        yield views.live_pipeline(finished)  # morphed over the graph of the page

    # a last message which changes a link and no node
    await asyncio.sleep(FLOW_PAUSE)
    yield views.live_pipeline(len(views.LIVE_STAGES) - 1, held=True)

    # the stream ends here: `pv:end` is written and the graph closes it


async def flow_events(request: Request) -> Response:
    return event_stream_response(stages())


async def announcements() -> AsyncIterator[Node | ServerEvent]:
    for text in ("Support is online.", "Replies usually take a minute."):
        await asyncio.sleep(PAUSE)
        yield ui.chat_message(text, author="Support", at=datetime.now(UTC))


async def chat_events(request: Request) -> Response:
    return event_stream_response(announcements())


# the pages of earlier messages the chat loads as the reader scrolls up, two messages each
CHAT_EARLIER_PAGES = 3


async def chat_earlier(request: Request) -> Response:
    """The messages before those shown: another ``chat_earlier`` first while more remain."""
    try:
        page = int(request.query_params.get("page", "1"))

    except ValueError:
        page = 1

    page = min(max(page, 1), CHAT_EARLIER_PAGES)
    return fragment_response(
        htmx.fragment(
            (
                ui.chat_earlier(endpoint=Endpoint(chat_earlier, query={"page": page + 1}))
                if page < CHAT_EARLIER_PAGES
                else ui.chat_notice("This is the start of the conversation.")
            ),
            *(
                ui.chat_message(
                    f"An earlier message, {page}.{number}.",
                    author="Support" if number % 2 else "You",
                    side="incoming" if number % 2 else "outgoing",
                    id=f"chat-earlier-{page}-{number}",
                )
                for number in (2, 1)
            ),
        )
    )


async def chat(request: Request) -> Response:
    # the refund step of this page: its own key, so each page shown asks anew
    refund = f"page-{uuid4().hex[:12]}"
    return views.shell(
        request,
        "Chat",
        ui.chat_log(
            # loads the earlier messages when the reader scrolls up to it
            ui.chat_earlier(endpoint=chat_earlier),
            ui.chat_message("Hello! How can we help?", author="Support", at=datetime.now(UTC)),
            ui.chat_step(
                "Looked up your order",
                ui.key_values(Term(name="Order", value="1042"), Term(name="Items", value="3")),
                description="Order 1042",
                status=ChatStatus(text="Found", tone="success"),
                at=datetime.now(UTC),
            ),
            ui.chat_step(
                "Checked the delivery status",
                description="Carrier tracking for order 1042",
                status=ChatStatus(text="Failed: the carrier did not answer", tone="error"),
                at=datetime.now(UTC),
            ),
            ui.chat_notice("Earlier messages were archived.", at=datetime.now(UTC)),
            actions.unsent_message(ChatStatus(text="Failed · not sent", tone="error"), retry=True),
            actions.refund_step(actions.refund_request(refund), refund),
            ui.chat_notice(
                "The conversation was shortened to fit.", tone="warning", at=datetime.now(UTC)
            ),
            ui.chat_message(
                "Here is the export of your recent activity.",
                author="Support",
                at=datetime.now(UTC),
                # saved through the page, which keeps the announcements of the log streaming
                attachments=[
                    ChatAttachment(
                        name="activity.csv",
                        size=len(export_csv(3).encode()),
                        endpoint=Endpoint(activity_download, query={"rows": 3}),
                    )
                ],
            ),
            label="Conversation with support",
            id=CHAT_LOG,
            # Messages pushed by the server: each one is added to the end of the log
            live_endpoint=chat_events,
        ),
        ui.chat_composer(
            endpoint=actions.chat_send,
            target=CHAT_LOG,
            label="Your message",
            placeholder="Message support…",
            autofocus=True,
            # what the field takes; while it holds a message, the keys are told in its place
            hint="Text, Markdown, CSV, PDF or images, up to 1 MB each.",
            attachments=actions.CHAT_FILES,
        ),
        current=chat,
    )
