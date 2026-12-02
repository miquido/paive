"""Views shared by the pages: the shell around every page, the task list and the task form."""

from collections.abc import Mapping, Sequence
from datetime import date
from pathlib import Path
from urllib.parse import urlencode

from haiway import ctx
from starlette.requests import Request
from starlette.responses import Response

from examples.showcase import actions, lab, pages
from examples.showcase.common import FAVICON_PATH, MUTED_NOTE
from examples.showcase.data import (
    ASSIGNEES,
    ESTIMATE_MAX,
    LABELS,
    PER_PAGE,
    PRIORITIES,
    STATUSES,
    TEAMS,
    TITLE_MAX,
    Order,
    Query,
    SortKey,
    Task,
)
from paive import (
    Action,
    Address,
    Branding,
    Endpoint,
    Guard,
    Logo,
    PageMeta,
    PageSide,
    Paging,
    Target,
    Theme,
    address,
    mount_base,
    page,
    static_version,
    ui,
)
from paive.components import (
    VISUALLY_HIDDEN,
    BulkAction,
    Column,
    ColumnSort,
    Crumb,
    MenuAction,
    MenuLink,
    NavItem,
    NavSection,
    NavTab,
    Option,
    Row,
    Selection,
    Suggestions,
    Tone,
)
from paive.markup import InlineScript, Node, Styles, htmx
from paive.pages import on_changed

# The application's own styles: declared once in `Styles`, applied with `css=`.
ROW_ACTIONS = htmx.style(display="flex", gap="0.5rem", justify_content="flex-end")
STYLES = Styles.of(MUTED_NOTE, ROW_ACTIONS)

# What the attachments of a task may be: text, PDF or images, four of them at most, each below a
# fifth of what the server reads of a form (``actions.UPLOAD_LIMIT``, the other fields included)
ATTACHMENT_TYPES: Sequence[str] = (".txt", ".pdf", "image/*")
ATTACHMENT_FILES = 4
ATTACHMENT_SHARE = 5

# The logo, a light and a dark image: files next to the code, served like the favicon
LOGO = (Path(__file__).parent / "logo.svg").read_text(encoding="utf-8")
LOGO_DARK = (Path(__file__).parent / "logo-dark.svg").read_text(encoding="utf-8")
LOGO_PATH = f"logo.svg?v={static_version(LOGO)}"
LOGO_DARK_PATH = f"logo-dark.svg?v={static_version(LOGO_DARK)}"

TASKS = Target(id="tasks")  # the list of tasks: what filters, tabs, sorting and paging replace
BULK = Target(id="tasks-bulk")  # the form of the bulk actions, which the row checkboxes join
FOUND = Target(id="found")  # the answer of the search of the side menu
TONES: Mapping[str, Tone] = {"open": "info", "in progress": "warning", "done": "success"}
PRIORITY_TONES: Mapping[str, Tone] = {"low": "info", "medium": "warning", "high": "error"}


def theme_of(request: Request, /) -> Theme:
    match request.query_params.get("theme"):
        case "light":
            return "light"

        case "dark":
            return "dark"

        case _:
            return "system"


def shell(
    request: Request,
    title: str,
    *content: Node,
    current: Address,
    crumbs: Sequence[Crumb] = (),
    actions: Node = None,
    status_code: int = 200,
    guard: Guard | None = None,
    script: InlineScript | None = None,
) -> Response:
    """A page of the application: the navigation beside a header and the content.

    ``current`` is the handler of the page the navigation marks. Every address is made from the
    routes of the application (``routing()``), so the page may be at any depth, and the application
    mounted anywhere; only the static files below the mount base are written from it.
    """
    base = mount_base(request)
    # The favicon and the logo are the Branding's: their addresses hold the mount base, known only
    # per request, so the Branding of the application (its colours) gets them here, once
    with ctx.updating(
        ctx.state(Branding).updating(
            icon=f"{base}{FAVICON_PATH}",
            logo=Logo(
                src=f"{base}{LOGO_PATH}",
                alt="Paive showcase",
                dark_src=f"{base}{LOGO_DARK_PATH}",
                size=(120, 32),
            ),
        )
    ):
        return _page(request, title, content, current, crumbs, actions, status_code, guard, script)


def _page(
    request: Request,
    title: str,
    content: Sequence[Node],
    current: Address,
    crumbs: Sequence[Crumb],
    actions: Node,
    status_code: int,
    guard: Guard | None,
    script: InlineScript | None,
    /,
) -> Response:
    here = request.url.path

    def theme_link(theme: Theme) -> str:
        # the same page and query, with the theme: it lasts for the request only
        return f"{here}?{urlencode({**request.query_params, 'theme': theme})}"

    return page(
        request,
        f"{title} - Tasks",
        ui.header_bar(title, leading=ui.logo(href=pages.dashboard, size="small"), actions=actions),
        ui.breadcrumbs(crumbs) if crumbs else None,
        *content,
        side=PageSide(
            content=ui.vstack(
                ui.nav_list(
                    NavItem(label="Dashboard", href=pages.dashboard, icon=ui.icon("home")),
                    NavSection(
                        title="Work",
                        items=[
                            NavItem(label="Tasks", href=pages.tasks, icon=ui.icon("folder")),
                            NavItem(label="Activity", href=pages.activity, icon=ui.icon("bell")),
                            NavItem(label="Chat", href=pages.chat, icon=ui.icon("mail")),
                        ],
                    ),
                    NavSection(
                        title="Reference",
                        items=[NavItem(label="Components", href=lab.lab, badge=ui.badge("new"))],
                    ),
                    label="Main",
                    id="main-nav",
                    current=current,
                ),
                ui.search(
                    "Find a task",
                    name="find",
                    endpoint=pages.search,
                    target=FOUND,
                    placeholder="Find a task",
                ),
                ui.region(id=FOUND),
                ui.flow(
                    ui.link("Light", href=theme_link("light")),
                    ui.link("Dark", href=theme_link("dark")),
                    label="Theme",
                ),
            )
        ),
        width="full",
        theme=theme_of(request),
        guard=guard,
        script=script,
        meta=PageMeta(description="A small tasks admin built with paive"),
        status_code=status_code,
    )


def status_badge(task: Task, /) -> Node:
    return ui.badge(task.status, tone=TONES[task.status])


def sort_of(query: Query, name: str, key: SortKey, /) -> Column:
    # a click on the head asks for the other order, or for the ascending one of a new key
    ordered = query.sort == key
    next_order: Order = "descending" if ordered and query.order == "ascending" else "ascending"
    return Column(
        name=name,
        sort=ColumnSort(
            action=Action(
                endpoint=Endpoint(pages.tasks_list, query=query.params(sort=key, order=next_order)),
                target=TASKS,
            ),
            order=query.order if ordered else "none",
        ),
    )


def task_row(task: Task, /) -> Row:
    return Row(
        key=str(task.id),
        cells=[
            ui.link(task.title, href=Endpoint(pages.task_page, task_id=task.id)),
            ui.hstack(ui.avatar(task.assignee, size="small", decorative=True), task.assignee),
            ui.badge(task.priority, tone=PRIORITY_TONES[task.priority]),
            status_badge(task),
            htmx.div(
                ui.menu(
                    ("Actions", htmx.span(f" for {task.title}", css=VISUALLY_HIDDEN)),
                    id=f"task-{task.id}-menu",
                    size="small",
                    align="end",
                    items=[
                        MenuLink(label="Open", href=Endpoint(pages.task_page, task_id=task.id)),
                        MenuLink(label="Edit", href=Endpoint(pages.edit_task, task_id=task.id)),
                        MenuAction(
                            label="Mark as done",
                            action=Action(
                                endpoint=Endpoint(actions.mark_done, task_id=task.id), swap="none"
                            ),
                            disabled=task.status == "done",
                        ),
                        "separator",
                        MenuAction(
                            label="Delete",
                            action=Action(
                                endpoint=Endpoint(actions.delete_task, task_id=task.id),
                                target="closest tr",
                                swap="delete",
                                confirm=f"Delete {task.title}?",
                            ),
                            variant="danger",
                        ),
                    ],
                ),
                css=ROW_ACTIONS,
            ),
        ],
    )


def tasks_view(
    query: Query,
    found: Sequence[Task],
    /,
    *,
    notice: str | None = None,
) -> Node:
    """The content of the list: every request of its controls is answered with all of it.

    The selection of the rows is kept by the client script while the list is sorted, filtered and
    paged - ``all`` keeps the keys of the rows which are not shown. A bulk action answers with the
    list again and a ``notice``, with nothing selected.
    """
    paging = Paging(total=len(found), per_page=PER_PAGE, number=query.page)
    selection = Selection(form=BULK, scope="all")
    return htmx.fragment(
        ui.message(notice, tone="success") if notice else None,
        ui.nav_tabs(
            [
                NavTab(
                    label=status.capitalize(),
                    endpoint=Endpoint(pages.tasks_list, query=query.params(status=status)),
                    # the tab is in the address: a reload and Back show it
                    push_url=Endpoint(pages.tasks, query=query.params(status=status)),
                )
                for status in ("all", *STATUSES)
            ],
            current=Endpoint(pages.tasks, query=query.params()),
            target=TASKS,
            label="Status",
        ),
        ui.filters(
            ui.field("Title", name="q", type="search", value=query.q),
            ui.select(
                "Assignee",
                name="assignee",
                options=ASSIGNEES,
                value=query.assignee,
                placeholder="Anyone",
            ),
            ui.select(
                "Priority",
                name="priority",
                options=[Option(value=name, label=name.capitalize()) for name in PRIORITIES],
                value=query.priority,
                placeholder="Any",
            ),
            ui.hidden(name="status", value=query.status),
            endpoint=pages.tasks_list,
            target=TASKS,
            label="Filter tasks",
        ),
        ui.bulk_actions(
            [
                BulkAction(
                    label="Mark done",
                    action=Action(
                        endpoint=Endpoint(actions.bulk_done, query=query.params(page=query.page)),
                        target=TASKS,
                    ),
                ),
                BulkAction(
                    label="Delete",
                    action=Action(
                        endpoint=Endpoint(actions.bulk_delete, query=query.params(page=query.page)),
                        target=TASKS,
                        confirm="Delete the selected tasks?",
                    ),
                    variant="danger",
                ),
            ],
            selection=selection,
        ),
        ui.table(
            [
                sort_of(query, "Title", "title"),
                sort_of(query, "Assignee", "assignee"),
                sort_of(query, "Priority", "priority"),
                sort_of(query, "Status", "status"),
                Column(name="Actions"),
            ],
            (task_row(task) for task in paging.slice(found)),
            label="Tasks",
            empty="No task matches.",
            row_headers=True,
            selection=selection,
        ),
        ui.pagination(
            paging, endpoint=Endpoint(pages.tasks_list, query=query.params()), target=TASKS
        ),
        # The list refreshes itself whenever a response announces that the tasks changed
        htmx.div(
            hx_get=address(Endpoint(pages.tasks_list, query=query.params(page=query.page))),
            hx_trigger=on_changed("tasks"),
            hx_target=f"#{TASKS.id}",
        ),
    )


def tasks_panel(query: Query, found: Sequence[Task], /) -> Node:
    return ui.region(tasks_view(query, found), id=TASKS, live="off")


TASK_FORM = Target(id="task-form")  # holds the summary of the errors and the form


def title_field(title: str, error: str | None) -> Node:
    # one function for the page, the live answer and the refused form: the same
    # `validate_endpoint` and id
    return ui.field(
        "Title",
        name="title",
        value=title,
        error=error,
        required=True,
        max_length=TITLE_MAX,
        hint=f"Up to {TITLE_MAX} characters",
        validate_endpoint=actions.validate_title,
    )


TITLE_FIELD = ui.field_target("pv-title")  # the wrapper which every answer about the title replaces


def chosen(value: str, known: Sequence[str], /) -> str | None:
    """What a refused form echoes into a field of choices: the value if it is one of ``known``."""
    return value if value in known else None


def team_field(team: str, error: str | None, /) -> Node:
    """The team, checked live: the page, the refused form and the answer are the same markup."""
    return ui.combobox(
        "Team",
        name="team",
        options=TEAMS,
        value=chosen(team, TEAMS),
        error=error,
        placeholder="Any team",
        validate_endpoint=actions.validate_team,
    )


def task_form(
    task: Task | None,
    values: Mapping[str, Sequence[str]],
    errors: Mapping[str, str],
    /,
) -> Node:
    """The content of ``#task-form``: the summary above the form, which a refusal replaces together.

    Built from what was sent (or from the task, to start with), so the page, the refused form and
    the live check are the same markup.
    """

    def sent(name: str, default: str = "") -> str:
        return next(iter(values.get(name, ())), default)

    save = Endpoint(actions.save_task, task_id=task.id) if task else actions.save_task

    return htmx.fragment(
        ui.error_summary(errors),
        ui.form(
            title_field(sent("title"), errors.get("title")),
            ui.button(
                "Suggest a title",
                Action(
                    endpoint=actions.suggest_title,
                    target=TITLE_FIELD,
                    swap="outerHTML",
                ),
                variant="ghost",
                size="small",
            ),
            ui.combobox(
                "Assignee",
                name="assignee",
                # the first two are offered at once, the rest by the server as the user types
                options=ASSIGNEES[:2],
                suggestions=Suggestions(endpoint=actions.suggest_assignee),
                # what was sent may be none of the people: the field echoes only the ones it knows
                value=chosen(sent("assignee", ASSIGNEES[0]), ASSIGNEES),
                error=errors.get("assignee"),
                hint="Type to search the team",
            ),
            team_field(sent("team"), errors.get("team")),
            ui.fieldset(
                "Planning",
                ui.radio_group(
                    "Status",
                    name="status",
                    options=STATUSES,
                    value=sent("status", "open"),
                    layout="inline",
                ),
                ui.radio_group(
                    "Priority",
                    name="priority",
                    options=PRIORITIES,
                    value=sent("priority", "medium"),
                    layout="inline",
                ),
                ui.slider(
                    "Estimate (hours)",
                    name="estimate",
                    min=1,
                    max=ESTIMATE_MAX,
                    # what was sent may be out of range: the slider takes a value inside
                    value=min(max(int(sent("estimate")), 1), ESTIMATE_MAX)
                    if sent("estimate").isdigit()
                    else 1,
                    error=errors.get("estimate"),
                ),
                ui.date_field(
                    "Due date",
                    name="due",
                    value=day_of(sent("due")),
                    error=errors.get("due"),
                    hint="Optional",
                ),
                id="planning",
            ),
            ui.multi_select(
                "Labels",
                name="labels",
                options=LABELS,
                values=[label for label in values.get("labels", ()) if label.strip()],
                custom=True,
                error=errors.get("labels"),
                hint="Enter adds a label which is not listed",
            ),
            ui.switch("Notify me about changes", name="notify", checked="notify" in values),
            ui.checkbox("Urgent", name="urgent", checked="urgent" in values),
            ui.text_area("Notes", name="notes", value=sent("notes"), rows=2, autogrow=True),
            ui.markdown_editor(
                "Description",
                name="description",
                preview_endpoint=actions.preview,
                value=sent("description"),
                hint="Markdown",
                error=errors.get("description"),
            ),
            ui.json_editor(
                "Metadata",
                name="metadata",
                value=sent("metadata", "{}"),
                rows=4,
                error=errors.get("metadata"),
            ),
            ui.drop_zone(
                "Attachments",
                name="attachments",
                accept=ATTACHMENT_TYPES,
                max_size=actions.UPLOAD_LIMIT // ATTACHMENT_SHARE,
                max_files=ATTACHMENT_FILES,
                hint="Text, PDF or image files; only the names are kept",
            ),
            ui.hidden(name="source", value="web"),
            ui.form_actions(
                ui.button("Save", "submit", icon="check"),
                ui.link_button("Cancel", href=pages.tasks, variant="ghost"),
            ),
            endpoint=save,
            method="put" if task else "post",
            target=TASK_FORM,
            label="Task",
            multipart=True,
            native_validation=False,  # the server answers with every error, summary included
        ),
    )


def day_of(text: str, /) -> date | None:
    """The date a form sent, none when there was no date: the date field takes a ``date``."""
    try:
        return date.fromisoformat(text)

    except ValueError:
        return None


def form_values(task: Task, /) -> Mapping[str, Sequence[str]]:
    """What the form sends for a task: to fill the form of an edit."""
    return {
        "title": [task.title],
        "assignee": [task.assignee],
        "team": [task.team],
        "status": [task.status],
        "priority": [task.priority],
        "estimate": [str(task.estimate)],
        "due": [task.due.isoformat()] if task.due else [],
        "labels": task.labels,
        "notify": ["true"] if task.notify else [],
        "urgent": ["true"] if task.urgent else [],
        "notes": [task.notes],
        "description": [task.description],
        "metadata": [task.metadata],
    }


def title_view(task: Task, /) -> Node:
    """The title, which turns into a form of its own in place."""
    return ui.editable(
        htmx.strong(task.title),
        id=title_target(task),
        endpoint=Endpoint(pages.task_title_edit, task_id=task.id),
    )


def title_target(task: Task, /) -> Target:
    return Target(id=f"task-{task.id}-title")


def title_edit(task: Task, title: str, error: str | None, /) -> Node:
    """The form of the title, with what was typed; Cancel asks for ``title_view`` again."""
    return ui.edit_form(
        ui.field("Title", name="title", value=title, error=error, required=True),
        id=title_target(task),
        endpoint=Endpoint(actions.rename, task_id=task.id),
        cancel_endpoint=Endpoint(pages.task_title, task_id=task.id),
    )
