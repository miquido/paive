"""The pages and the fragments which are asked for with GET."""

import asyncio
from collections.abc import AsyncIterator
from datetime import UTC, datetime

from haiway import ValidationError
from starlette.exceptions import HTTPException
from starlette.requests import Request
from starlette.responses import Response

from paive import (
    STREAM_END,
    Action,
    Paging,
    ServerEvent,
    Target,
    event_stream_response,
    fragment_response,
    mount_base,
    ui,
)
from paive.components import (
    Crumb,
    Datum,
    LazyTab,
    Series,
    Tab,
    parse_json_field,
)
from paive.markup import Node, htmx
from paive.pages import ON_READY

from . import data
from .data import ACTIVITY, ASSIGNEES, STATUSES, Query, Task
from .views import (
    MUTED_NOTE,
    PRIORITY_TONES,
    TASK_FORM,
    form_values,
    refusal,
    shell,
    status_badge,
    task_form,
    tasks_panel,
    tasks_view,
    title_edit,
    title_view,
)

PAUSE = 0.5  # seconds between the entries of the live feed
CHAT_LOG = Target(id="chat-log")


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
    base = mount_base(request)
    return shell(
        request,
        "Not found",
        ui.empty_state(
            "Nothing is kept under this address.",
            title="No such task",
            heading_level=2,
            action=ui.link_button("Back to the tasks", href=f"{base}tasks"),
        ),
        current="tasks",
        status_code=404,
    )


async def dashboard(request: Request) -> Response:
    base = mount_base(request)
    by_status = data.counts("status")
    by_assignee = data.counts("assignee")
    total = len(data.TASKS)
    done = by_status.get("done", 0)
    return shell(
        request,
        "Dashboard",
        ui.stats(
            ui.stat("Tasks", value=str(total)),
            *(
                ui.stat(status.capitalize(), value=str(by_status.get(status, 0)))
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
                    center=str(total),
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
                    ui.sparkline([2, 4, 3, 6, 5], label="Finished"),
                ),
                title="Throughput",
                heading_level=2,
            ),
            min="large",
            label="Charts",
        ),
        ui.columns(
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
                            subtitle=task.assignee,
                            leading=ui.avatar(task.assignee, decorative=True),
                            trailing=ui.tag(task.priority, tone=PRIORITY_TONES[task.priority]),
                            href=f"{base}tasks/{task.id}",
                        )
                        for task in list(data.TASKS.values())[-4:]
                    ),
                    label="Newest tasks",
                ),
                title="Newest",
                actions=ui.link_button("All tasks", href=f"{base}tasks", variant="ghost"),
            ),
            layout="even",
        ),
        current="",
    )


async def tasks(request: Request) -> Response:
    base = mount_base(request)
    query = query_of(request)
    return shell(
        request,
        "Tasks",
        tasks_panel(base, query, data.find(query)),
        current="tasks",
        actions=ui.link_button("New task", href=f"{base}tasks/new", variant="primary", icon="plus"),
    )


async def tasks_list(request: Request) -> Response:
    base = mount_base(request)
    try:
        query = query_of(request)

    except HTTPException:
        # an answer to a request of htmx is swapped in: a refusal which says nothing there
        return refusal("The list has no such page.", 404)

    return fragment_response(tasks_view(base, query, data.find(query)))


async def search(request: Request) -> Response:
    base = mount_base(request)
    text = request.query_params.get("find", "").strip().lower()
    if not text:
        return fragment_response(htmx.p("Type to find a task.", css=MUTED_NOTE))

    matches = [task for task in data.TASKS.values() if text in task.title.lower()][:5]
    if not matches:
        return fragment_response(htmx.p("Nothing found.", css=MUTED_NOTE))

    return fragment_response(
        ui.list_view(
            *(ui.list_row(task.title, href=f"{base}tasks/{task.id}") for task in matches),
            label="Found",
        )
    )


async def new_task(request: Request) -> Response:
    base = mount_base(request)
    return shell(
        request,
        "New task",
        htmx.div(task_form(base, None, {}, {}), id=TASK_FORM.id),
        current="tasks",
        crumbs=[Crumb(label="Tasks", href=f"{base}tasks"), Crumb(label="New task")],
    )


async def edit_task(request: Request) -> Response:
    base = mount_base(request)
    task = task_of(request)
    if task is None:
        return await missing(request)

    return shell(
        request,
        f"Edit {task.title}",
        htmx.div(task_form(base, task, form_values(task), {}), id=TASK_FORM.id),
        current="tasks",
        crumbs=[
            Crumb(label="Tasks", href=f"{base}tasks"),
            Crumb(label=task.title, href=f"{base}tasks/{task.id}"),
            Crumb(label="Edit"),
        ],
    )


async def task_page(request: Request) -> Response:
    base = mount_base(request)
    task = task_of(request)
    if task is None:
        return await missing(request)

    details = Target(id="task-details")
    attachments = Target(id="task-attachments")
    removal = Target(id="task-removal")
    metadata = parse_json_field(task.metadata)
    return shell(
        request,
        task.title,
        ui.columns(
            ui.vstack(
                title_view(base, task),
                ui.tabs(
                    [
                        Tab(
                            key="overview",
                            label="Overview",
                            content=ui.key_values(
                                {
                                    "Status": status_badge(task),
                                    "Assignee": task.assignee,
                                    "Estimate": f"{task.estimate} h",
                                    "Labels": ui.flow(*(ui.tag(label) for label in task.labels)),
                                    "Notes": task.notes or "-",
                                }
                            ),
                        ),
                        Tab(
                            key="description",
                            label="Description",
                            content=ui.markdown(task.description),
                        ),
                        Tab(
                            key="changes",
                            label="Changes",
                            content=ui.text_diff(
                                task.previous, task.description, label="The last change"
                            ),
                        ),
                        Tab(
                            key="data",
                            label="Data",
                            content=ui.vstack(
                                ui.json_view(metadata, label="Metadata"),
                                ui.json_block(metadata, label="As JSON"),
                                ui.code_block(
                                    f"curl -X GET /tasks/{task.id}",
                                    label="Ask for it",
                                    language="shell",
                                    copy_label="Copy",
                                ),
                            ),
                        ),
                        LazyTab(
                            key="history",
                            label="History",
                            load=f"{base}tasks/{task.id}/history",
                            placeholder=ui.skeleton(2),
                        ),
                    ],
                    label="Task",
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
                            target=details,
                            variant="secondary",
                            load=Action(
                                endpoint=f"{base}tasks/{task.id}/details",
                                method="get",
                                target=ui.dialog_body(details),
                            ),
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
                    ui.link_button("Edit", href=f"{base}tasks/{task.id}/edit", icon="edit"),
                    ui.open_dialog("Delete", target=removal, variant="danger"),
                    label="Task actions",
                ),
            ),
        ),
        ui.dialog(ui.loading(), id=details, title="Details"),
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
            action=Action(endpoint=f"{base}tasks/{task.id}/delete", method="post", target="main"),
            confirm_label="Delete",
        ),
        current="tasks",
        crumbs=[Crumb(label="Tasks", href=f"{base}tasks"), Crumb(label=task.title)],
    )


async def task_details(request: Request) -> Response:
    task = task_of(request)
    if task is None:
        return refusal("No such task.", 404)

    return fragment_response(
        ui.key_values({"Number": str(task.id), "Priority": task.priority}, layout="columns")
    )


async def task_history(request: Request) -> Response:
    task = task_of(request)
    if task is None:
        return refusal("No such task.", 404)

    return fragment_response(
        ui.list_view(
            ui.list_row("Created", subtitle=task.assignee, leading=ui.icon("plus")),
            ui.list_row(f"Now {task.status}", leading=ui.icon("clock")),
            label="History",
        )
    )


async def task_title_edit(request: Request) -> Response:
    base = mount_base(request)
    task = task_of(request)
    if task is None:
        return refusal("No such task.", 404)

    return fragment_response(title_edit(base, task, task.title, None))


async def task_title(request: Request) -> Response:
    """Cancel of the title form: the title as it is."""
    base = mount_base(request)
    task = task_of(request)
    if task is None:
        return refusal("No such task.", 404)

    return fragment_response(title_view(base, task))


async def activity(request: Request) -> Response:
    base = mount_base(request)
    return shell(
        request,
        "Activity",
        ui.section(
            htmx.ul(
                *(htmx.li(entry) for entry in ACTIVITY[:10]),
                ui.load_more(endpoint=f"{base}activity/more?after=10", container="li"),
            ),
            title="Earlier",
        ),
        ui.section(
            htmx.div(
                ui.message("Waiting for news."),
                id="feed",
                hx_sse_connect=f"{base}activity/events",
                hx_trigger=ON_READY,  # not "load": a guarded page is released only when ready
                hx_swap="beforeend",
                hx_sse_close=STREAM_END,  # a finite stream ends there instead of being replayed
            ),
            title="Live",
        ),
        current="activity",
    )


async def activity_more(request: Request) -> Response:
    base = mount_base(request)
    try:
        after = int(request.query_params.get("after", 0))

    except ValueError:
        return refusal("There is nothing after that.", 404)

    chunk = ACTIVITY[after : after + 10]
    more = (ui.load_more(endpoint=f"{base}activity/more?after={after + 10}", container="li"),)
    return fragment_response(
        htmx.fragment(
            *(htmx.li(entry) for entry in chunk), *(more if after + 10 < len(ACTIVITY) else ())
        )
    )


async def news() -> AsyncIterator[Node | ServerEvent]:
    for text in ("Build started.", "Tests passed.", "Deployed."):
        await asyncio.sleep(PAUSE)
        yield ui.message(text, tone="success")  # swapped in at the end of #feed

    # the stream ends here: `pv:end` is written and #feed closes it


async def activity_events(request: Request) -> Response:
    return event_stream_response(news())


async def announcements() -> AsyncIterator[Node | ServerEvent]:
    for text in ("Support is online.", "Replies usually take a minute."):
        await asyncio.sleep(PAUSE)
        yield ui.chat_message(text, author="Support", at=datetime.now(UTC))


async def chat_events(request: Request) -> Response:
    return event_stream_response(announcements())


async def chat(request: Request) -> Response:
    base = mount_base(request)
    return shell(
        request,
        "Chat",
        ui.chat_log(
            ui.chat_message("Hello! How can we help?", author="Support", at=datetime.now(UTC)),
            label="Conversation with support",
            id=CHAT_LOG,
        ),
        ui.chat_composer(
            endpoint=f"{base}chat/send",
            target=CHAT_LOG,
            label="Your message",
            hint="Enter sends, Shift+Enter adds a line.",
        ),
        # Messages pushed by the server: each one is appended to the log, the target of the element
        htmx.div(
            hx_sse_connect=f"{base}chat/events",
            hx_trigger=ON_READY,
            hx_target=f"#{CHAT_LOG.id}",
            hx_swap="beforeend",
            hx_sse_close=STREAM_END,
        ),
        current="chat",
    )
