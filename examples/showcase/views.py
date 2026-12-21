"""Views shared by the pages: the shell around every page, the task list and the task form."""

from collections.abc import Mapping, Sequence
from datetime import date
from pathlib import Path
from urllib.parse import urlencode

from haiway import ctx
from starlette.requests import Request
from starlette.responses import Response

from examples.showcase import actions, authorization, lab, pages
from examples.showcase.common import FAVICON_PATH
from examples.showcase.data import (
    ASSIGNEES,
    DEPENDENCIES,
    ESTIMATE_MAX,
    LABELS,
    PER_PAGE,
    PIPELINE,
    PRIORITIES,
    SERVICE_LABEL_MAX,
    SERVICE_MAX,
    SERVICES,
    STAGES,
    STATUSES,
    TEAMS,
    TITLE_MAX,
    Order,
    Query,
    ServiceForm,
    SortKey,
    Task,
)
from examples.showcase.languages import ShowcaseTexts
from paive import (
    Action,
    Address,
    Branding,
    Endpoint,
    FieldMessage,
    FormErrors,
    Guard,
    Localization,
    Logo,
    Node,
    PageMeta,
    PageSide,
    Paging,
    SideCollapse,
    Target,
    Theme,
    language_address,
    mount_base,
    page,
    static_version,
    ui,
    view,
)
from paive.components import (
    VISUALLY_HIDDEN,
    BadgeTone,
    BulkAction,
    Column,
    ColumnSort,
    Crumb,
    FieldText,
    GraphLegendItem,
    GraphLink,
    GraphNode,
    GraphStatus,
    GraphViewport,
    MenuAction,
    MenuLink,
    NavItem,
    NavSection,
    NavTab,
    Option,
    Refresh,
    Row,
    Selection,
    Suggestions,
    Tone,
)
from paive.markup import InlineScript, Styles, htmx

# The application's own styles: declared once in `Styles`, applied with `css=`.
# the "..." menu button of a row is a square of the small icon button, so the cell is 24px tall
ROW_ACTIONS = htmx.style(
    display="flex",
    gap="0.5rem",
    justify_content="flex-end",
    when={
        # the trigger alone: the entries of its menu keep their own size
        " > div > button": {
            "padding": "0",
            "min-width": "1.5rem",
            "width": "1.5rem",
            "height": "1.5rem",
        },
    },
)
# the small avatar (28px, the size of the design) is taller than the line of a row: it takes
# 4px of the padding of the cell on each side, so a row with an avatar is as tall as one with a
# selection box, 39px
ROW_PERSON = htmx.style(margin_block="-0.25rem")
# the head of the last column names the menu buttons for assistive technology and shows nothing:
# the column is the width of a button
HIDDEN_HEAD = htmx.style(
    when={" th:last-child": {"font-size": "0", "line-height": "0", "width": "1px"}}
)
# the title of a row is bold text which keeps its link (the way to the page, by keyboard and
# pointer): underlined only under the pointer and on the focus, which the ring marks as well
TITLE_LINK = htmx.style(
    font_weight=600,
    when={
        " a": {"color": "inherit", "font-weight": "inherit", "text-decoration": "none"},
        " a:visited": {"color": "inherit"},
        " a:hover": {"color": "inherit", "text-decoration": "underline"},
        " a:focus-visible": {"color": "inherit", "text-decoration": "underline"},
    },
)
# the brand at the top of the side column: a square mark, the name and a muted line under it
BRAND = htmx.style(
    display="flex",
    align_items="center",
    gap="0.75rem",
    padding="0.25rem 0.5rem",
    overflow="hidden",
    white_space="nowrap",
)
BRAND_MARK = htmx.style(
    display="grid",
    place_items="center",
    flex="none",
    width="2rem",
    height="2rem",
    border_radius="var(--pv-radius-md)",
    background="var(--pv-accent)",
    color="var(--pv-accent-text)",
)
BRAND_NAME = htmx.style(font_size="0.875rem", line_height="1.25rem", font_weight=600)
BRAND_LINE = htmx.style(font_size="0.75rem", line_height="1rem", color="var(--pv-muted)")
# the side column: the navigation above and the member below (the column is as tall as the window,
# less its button and padding, and the member stays in view when the navigation is longer)
SIDE_COLUMN = htmx.style(
    display="flex",
    flex_direction="column",
    justify_content="space-between",
    gap="1rem",
    min_height="calc(100dvh - 6rem)",
)
SIDE_MEMBER = htmx.style(position="sticky", bottom=0, background="var(--pv-surface)")
# the row above the header of a page: the search at its start, the theme and the language at its end
UTILITIES = htmx.style(
    display="flex",
    flex_wrap="wrap",
    align_items="center",
    justify_content="space-between",
    gap="0.25rem 1.5rem",
    margin_bottom="-0.5rem",
)
UTILITY_SEARCH = htmx.style(flex="1 1 16rem", max_width="24rem")
# the answer of the search, under the row; while empty it is out of the flow (taking no room) but
# stays in the accessibility tree, so its first answer is announced as a live region
UTILITY_FOUND = htmx.style(flex="1 0 100%", when={":has(> :empty)": {"position": "absolute"}})
STYLES = Styles.of(
    ROW_ACTIONS,
    ROW_PERSON,
    HIDDEN_HEAD,
    TITLE_LINK,
    BRAND,
    BRAND_MARK,
    BRAND_NAME,
    BRAND_LINE,
    SIDE_COLUMN,
    SIDE_MEMBER,
    UTILITIES,
    UTILITY_SEARCH,
    UTILITY_FOUND,
)

# the name of the application, in the brand at the top of the side column
APP_NAME = "Paive showcase"

# the member whose row ends the side column
MEMBER_NAME = "Ada Lovelace"
MEMBER_EMAIL = "ada@example.com"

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

BULK = Target(id="tasks-bulk")  # the form of the bulk actions, which the row checkboxes join
FOUND = Target(id="found")  # the answer of the search above the header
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
    description: str | None = None,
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
        return _page(
            request,
            title,
            content,
            current,
            crumbs,
            actions,
            status_code,
            guard,
            script,
            description,
        )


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
    description: str | None,
    /,
) -> Response:
    here = request.url.path
    words = ctx.state(ShowcaseTexts)
    # the name of each language is written in it: its own content
    languages = {
        language.tag: language.content_of(ShowcaseTexts)
        for language in ctx.state(Localization).languages
    }

    def theme_link(theme: Theme) -> str:
        # the same page and query, with the theme: it lasts for the request only
        return f"{here}?{urlencode({**request.query_params, 'theme': theme})}"

    return page(
        words.page_title.format(title=title),
        # the search and the choices of the page are content which does not fit the strip of a
        # collapsed side column, so they are here, above the header
        htmx.div(
            htmx.div(
                ui.search(
                    words.find_task,
                    name="find",
                    endpoint=pages.search,
                    target=FOUND,
                    placeholder=words.find_task,
                ),
                css=UTILITY_SEARCH,
            ),
            ui.hstack(
                ui.flow(
                    ui.link(words.light, href=theme_link("light")),
                    ui.link(words.dark, href=theme_link("dark")),
                    label=words.theme,
                ),
                # the same page in each language: `language_address` writes or drops `?lang=`
                ui.flow(
                    *(
                        ui.link(languages[tag].language_name, href=language_address(request, tag))
                        for tag in ctx.state(Localization).tags
                    ),
                    label=words.language,
                ),
                gap="large",
            ),
            htmx.div(ui.region(id=FOUND), css=UTILITY_FOUND),
            css=UTILITIES,
        ),
        ui.header_bar(
            title,
            leading=ui.logo(href=pages.dashboard, size="small"),
            actions=actions,
            description=description,
        ),
        ui.breadcrumbs(*crumbs) if crumbs else None,
        *content,
        side=PageSide(
            content=htmx.div(
                ui.vstack(
                    htmx.div(
                        htmx.div(ui.icon("check"), css=BRAND_MARK),
                        htmx.div(
                            htmx.div(APP_NAME, css=BRAND_NAME),
                            htmx.div(words.brand_line, css=BRAND_LINE),
                        ),
                        css=BRAND,
                    ),
                    ui.nav_list(
                        NavItem(label=words.dashboard, href=pages.dashboard, icon=ui.icon("home")),
                        NavSection(
                            title=words.work,
                            items=[
                                NavItem(
                                    label=words.tasks, href=pages.tasks, icon=ui.icon("folder")
                                ),
                                NavItem(
                                    label=words.activity,
                                    href=pages.activity,
                                    icon=ui.icon("activity"),
                                ),
                                NavItem(
                                    label=words.flow, href=pages.flow, icon=ui.icon("workflow")
                                ),
                                NavItem(label=words.chat, href=pages.chat, icon=ui.icon("mail")),
                            ],
                        ),
                        NavSection(
                            title=words.admin,
                            items=[
                                NavItem(
                                    label=words.authorization,
                                    href=authorization.roles_page,
                                    icon=ui.icon("shield-check"),
                                )
                            ],
                        ),
                        NavSection(
                            title=words.reference,
                            items=[
                                NavItem(
                                    label=words.components,
                                    href=lab.lab,
                                    icon=ui.icon("flask"),
                                    badge=ui.badge(words.new),
                                )
                            ],
                        ),
                        label=words.main,
                        id="main-nav",
                        current=current,
                    ),
                    gap="small",
                ),
                htmx.div(
                    ui.list_view(
                        ui.list_row(
                            MEMBER_NAME,
                            description=MEMBER_EMAIL,
                            leading=ui.avatar(MEMBER_NAME, decorative=True),
                        ),
                        label=words.profile,
                    ),
                    css=SIDE_MEMBER,
                ),
                css=SIDE_COLUMN,
            ),
            collapse=SideCollapse(),
        ),
        width="full",
        theme=theme_of(request),
        guard=guard,
        script=script,
        meta=PageMeta(description=words.description),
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
                busy=tasks_panel.target(),
            ),
            order=query.order if ordered else "none",
        ),
    )


def row_target(task_id: int, /) -> Target:
    """The row of a task in the list: what the row is made with, and an answer removes."""
    return Target(id=f"task-{task_id}-row")


def task_row(task: Task, /) -> Row:
    words = ctx.state(ShowcaseTexts)
    return Row(
        key=str(task.id),
        id=row_target(task.id),
        cells=[
            htmx.span(
                ui.link(task.title, href=Endpoint(pages.task_page, task_id=task.id)), css=TITLE_LINK
            ),
            htmx.div(
                ui.hstack(ui.avatar(task.assignee, size="small", decorative=True), task.assignee),
                css=ROW_PERSON,
            ),
            ui.badge(task.priority, tone=PRIORITY_TONES[task.priority]),
            status_badge(task),
            htmx.div(
                ui.menu(
                    (
                        ui.icon("more", size="small"),
                        htmx.span(
                            words.more_actions_for.format(title=task.title), css=VISUALLY_HIDDEN
                        ),
                    ),
                    MenuLink(
                        label=words.open,
                        href=Endpoint(pages.task_page, task_id=task.id),
                        icon="arrow-right",
                    ),
                    MenuLink(
                        label=words.edit,
                        href=Endpoint(pages.edit_task, task_id=task.id),
                        icon="edit",
                    ),
                    MenuAction(
                        label=words.mark_done,
                        action=Action(endpoint=Endpoint(actions.mark_done, task_id=task.id)),
                        disabled=task.status == "done",
                        icon="check",
                    ),
                    MenuAction(
                        label=words.duplicate,
                        action=Action(endpoint=Endpoint(actions.duplicate_task, task_id=task.id)),
                        icon="copy",
                    ),
                    MenuAction(
                        label=words.export,
                        action=Action(endpoint=Endpoint(actions.export_task, task_id=task.id)),
                        icon="download",
                    ),
                    "separator",
                    MenuAction(
                        label=words.delete,
                        action=Action(
                            endpoint=Endpoint(actions.delete_task, task_id=task.id),
                            confirm=words.delete_task.format(title=task.title),
                        ),
                        variant="danger",
                        icon="trash",
                    ),
                    id=f"task-{task.id}-menu",
                    variant="ghost",
                    size="small",
                    align="end",
                ),
                css=ROW_ACTIONS,
            ),
        ],
    )


@view(name="tasks")  # the list of tasks, which every control of it answers with whole
def tasks_panel(
    query: Query,
    found: Sequence[Task],
    /,
    *,
    notice: str | None = None,
) -> Node:
    """The list: every request of its controls is answered with all of it.

    The selection of the rows is kept by the client script while the list is sorted, filtered and
    paged - ``all`` keeps the keys of the rows which are not shown. A bulk action answers with the
    list again and a ``notice``, with nothing selected.
    """
    words = ctx.state(ShowcaseTexts)
    paging = Paging(total=len(found), per_page=PER_PAGE, number=query.page)
    selection = Selection(form=BULK, scope="all")
    # the region is only where the answers land; the stack lays its parts out apart
    return ui.region(
        ui.vstack(
            ui.message(notice, tone="success") if notice else None,
            ui.nav_tabs(
                *[
                    NavTab(
                        label=words.statuses[status],
                        endpoint=Endpoint(pages.tasks_list, query=query.params(status=status)),
                        # the tab is in the address: a reload and Back show it
                        push_url=Endpoint(pages.tasks, query=query.params(status=status)),
                    )
                    for status in ("all", *STATUSES)
                ],
                current=Endpoint(pages.tasks, query=query.params()),
                target=tasks_panel.target(),
                label=words.status,
            ),
            ui.filters(
                ui.field(words.title, name="q", type="search", value=query.q),
                ui.select(
                    words.assignee,
                    name="assignee",
                    options=ASSIGNEES,
                    value=query.assignee,
                    placeholder=words.anyone,
                ),
                ui.select(
                    words.priority,
                    name="priority",
                    options=[
                        Option(value=name, label=words.priorities[name]) for name in PRIORITIES
                    ],
                    value=query.priority,
                    placeholder=words.any,
                ),
                ui.hidden(name="status", value=query.status),
                endpoint=pages.tasks_list,
                target=tasks_panel.target(),
                label=words.filter_tasks,
            ),
            ui.bulk_actions(
                BulkAction(
                    label=words.bulk_done,
                    action=Action(
                        endpoint=Endpoint(actions.bulk_done, query=query.params(page=query.page)),
                        busy=tasks_panel.target(),
                    ),
                ),
                BulkAction(
                    label=words.export,
                    action=Action(endpoint=Endpoint(actions.bulk_export)),
                    icon="download",
                ),
                BulkAction(
                    label=words.delete,
                    action=Action(
                        endpoint=Endpoint(actions.bulk_delete, query=query.params(page=query.page)),
                        busy=tasks_panel.target(),
                        confirm=words.delete_selected,
                    ),
                    variant="subtle-danger",
                    icon="trash",
                ),
                selection=selection,
            ),
            htmx.div(
                ui.table(
                    [
                        sort_of(query, words.title, "title"),
                        sort_of(query, words.assignee, "assignee"),
                        sort_of(query, words.priority, "priority"),
                        sort_of(query, words.status, "status"),
                        Column(name=words.actions),
                    ],
                    (task_row(task) for task in paging.slice(found)),
                    label=ctx.state(ShowcaseTexts).tasks,
                    empty=words.no_match,
                    row_headers=True,
                    selection=selection,
                ),
                css=HIDDEN_HEAD,
            ),
            ui.pagination(
                paging,
                endpoint=Endpoint(pages.tasks_list, query=query.params()),
                target=tasks_panel.target(),
            ),
        ),
        id=tasks_panel.target(),
        live="off",
        # the list asks for itself again whenever an answer announces that the tasks changed
        refresh=Refresh(
            endpoint=Endpoint(pages.tasks_list, query=query.params(page=query.page)), on="tasks"
        ),
    )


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


@view(name="task-form")
def task_form(
    task: Task | None,
    values: Mapping[str, Sequence[str]],
    errors: Mapping[str, str],
    /,
) -> Node:
    """The summary of the errors above the form, which a refusal replaces together.

    Built from what was sent (or from the task, to start with), so the page, the refused form and
    the live check are the same markup.
    """

    def sent(name: str, default: str = "") -> str:
        return next(iter(values.get(name, ())), default)

    save = Endpoint(actions.save_task, task_id=task.id) if task else actions.save_task

    return ui.region(
        ui.vstack(
            ui.error_summary(
                *(FieldMessage(field=name, message=text) for name, text in errors.items())
            ),
            ui.form(
                title_field(sent("title"), errors.get("title")),
                # in a row of its own width, not stretched across the form
                ui.hstack(
                    ui.button(
                        "Suggest a title",
                        Action(
                            endpoint=actions.suggest_title,
                        ),
                        variant="ghost",
                        size="small",
                    )
                ),
                ui.combobox(
                    "Assignee",
                    name="assignee",
                    # the first two are offered at once, the rest by the server as the user types
                    options=ASSIGNEES[:2],
                    suggestions=Suggestions(endpoint=actions.suggest_assignee),
                    # what was sent may be none of the people: the field echoes only the ones it
                    # knows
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
                label="Task",
                multipart=True,
                native_validation=False,  # the server answers with every error, summary included
            ),
        ),
        id=task_form.target(),
        live="off",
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
        ui.text(task.title, weight="bold", inline=True),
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


# -- the flow page: a graph of a release pipeline

STAGE_TONES: Mapping[str, BadgeTone] = {"waiting": "info", "running": "accent", "done": "success"}


# the links of the pipeline: a branch (build runs the tests and the lint, which join in the
# package), a link which skips a rank (cached), a retry which closes a cycle (unit tests back to the
# build), and two links between the same two stages
def pipeline_links() -> Sequence[GraphLink]:
    """The links of the pipeline, labelled in the language of the request."""
    said = ctx.state(ShowcaseTexts).link_labels
    return (
        GraphLink(start="commit", end="build", label=said["push"]),
        GraphLink(start="build", end="unit", label=said["test"]),
        GraphLink(start="build", end="lint"),
        GraphLink(start="unit", end="build", label=said["retry"], tone="warning"),
        GraphLink(start="unit", end="package", tone="success"),
        GraphLink(start="lint", end="package", tone="success"),
        GraphLink(start="build", end="package", label=said["cached"], line="dashed"),
        GraphLink(start="package", end="deploy", label=said["approve"], tone="success"),
        GraphLink(start="package", end="deploy", label=said["manual"], line="dashed"),
        GraphLink(start="deploy", end="monitor", label=said["live"]),
        # back from the deploy to the build, over three ranks: a link which goes up, with waypoints
        GraphLink(start="deploy", end="build", label=said["rollback"], tone="error"),
    )


def stage_node(
    key: str,
    label: str,
    status: str,
    /,
    *,
    advance: bool,
    note: bool = False,
    optional: bool = False,
    picked: str | None = None,
) -> GraphNode:
    """A stage: its name, a badge for where it is, a line for what comes next and, to move it on,
    a button, or a field for a note. An ``optional`` stage has a dashed edge.

    A stage which moves on is picked by its title too, and its button keeps the stage ``picked``
    (the key of the one picked, if any) picked through the answer.

    ``label`` is the name in the language of the request and ``status`` the key of the state
    (``waiting``, ``running``, ``done``), whose word comes from the texts of the language.

    A control has an id of its own, from the key of the stage: where the whole graph is replaced
    the focus goes back to the control, and a morph keeps the node it is in.
    """
    words = ctx.state(ShowcaseTexts)
    return GraphNode(
        key=key,
        label=label,
        status=GraphStatus(text=words.stage_states[status], tone=STAGE_TONES[status]),
        description=words.stage_notes[status],
        line="dashed" if optional else "solid",
        action=Action(endpoint=Endpoint(actions.pick_stage, key=key)) if advance else None,
        content=ui.vstack(
            ui.button(
                words.advance,
                Action(
                    endpoint=Endpoint(
                        actions.advance_stage,
                        key=key,
                        query={} if picked is None else {"picked": picked},
                    )
                ),
                id=f"advance-{key}",
                variant="secondary",
                size="small",
            )
            if advance
            else None,
            ui.field(words.note, name="note", id=f"note-{key}") if note else None,
            gap="small",
            align="center",
        )
        if advance or note
        else None,
    )


@view(name="pipeline")  # what the buttons of the stages answer with whole
def pipeline(picked: str | None = None) -> Node:
    """The release pipeline with the stage ``picked`` (its key) as the current one, if any."""
    words = ctx.state(ShowcaseTexts)
    return ui.graph(
        *(
            stage_node(
                key,
                words.stages[key],
                PIPELINE[key],
                advance=True,
                optional=key == "lint",
                picked=picked,
            )
            for key in STAGES
        ),
        links=pipeline_links(),
        label=words.pipeline_title,
        current=picked,
        legend=[
            GraphLegendItem(label=words.legend["hands"]),
            GraphLegendItem(label=words.legend["optional"], line="dashed"),
            GraphLegendItem(label=words.legend["approved"], tone="success"),
            GraphLegendItem(label=words.legend["sent_back"], tone="warning"),
            GraphLegendItem(label=words.legend["rolled_back"], tone="error"),
        ],
    )


LIVE_STAGES: Sequence[str] = ("queue", "build", "test", "ship")  # words: ``live_stages``
LIVE_ID = "live-flow"


def live_links(held: bool, /) -> Sequence[GraphLink]:
    """The links of the live build; ``held`` changes the look and the label of the last one only,
    which no node's size follows."""
    said = ctx.state(ShowcaseTexts).link_labels
    return (
        GraphLink(start="queue", end="build"),
        GraphLink(start="build", end="test", label=said["built"], tone="success"),
        GraphLink(start="test", end="ship", label=said["held"], tone="warning", line="dashed")
        if held
        else GraphLink(
            start="test", end="ship", label=said["approved"], tone="success", line="dashed"
        ),
    )


def live_pipeline(finished: int, /, *, held: bool = False) -> Node:
    """The stream's graph with the first ``finished`` stages done and the next one running.

    The page and each message of the stream are the very same call, ``live_endpoint`` included:
    a message which dropped it would take the connection off the root as it is morphed.
    The Build stage has a field for a note, which a message leaves as it is, and is the current
    one in every message.
    """
    words = ctx.state(ShowcaseTexts)
    states = [
        "done" if index < finished else "running" if index == finished else "waiting"
        for index in range(len(LIVE_STAGES))
    ]
    return ui.graph(
        *(
            stage_node(key, words.live_stages[key], state, advance=False, note=key == "build")
            for key, state in zip(LIVE_STAGES, states, strict=True)
        ),
        links=live_links(held),
        label=words.live_title,
        id=LIVE_ID,
        direction="right",
        current="build",
        live_endpoint=pages.flow_events,
    )


# a graph too large for its place, in a viewport: the jobs are in LARGE_RANKS rows of LARGE_WIDTH,
# and each leads to the job below it and to its neighbour there
LARGE_RANKS = 6
LARGE_WIDTH = 6
LARGE_NESTED = 8  # the number of the job which holds a graph
LARGE_KEYS: Sequence[str] = tuple(
    f"job-{number}" for number in range(1, LARGE_RANKS * LARGE_WIDTH + 1)
)


@view(name="large-flow")  # what the button of the page answers with whole: the zoom is kept
def large_pipeline(picked: str | None = None) -> Node:
    """A graph of many plain nodes in a viewport, which opens fitted and zooms; each job is picked
    by a click, the job ``picked`` (its key) is the current one, if any.

    One job holds a small graph of its own, which the zoom of the large one scales too: a click on
    it picks the job.
    """
    words = ctx.state(ShowcaseTexts)
    steps = ui.graph(
        GraphNode(key="build", label=words.stages["build"]),
        GraphNode(key="unit", label=words.stages["unit"]),
        links=[GraphLink(start="build", end="unit")],
        label=words.large_steps,
    )
    links: Sequence[GraphLink] = []
    for index in range(LARGE_WIDTH * (LARGE_RANKS - 1)):
        neighbour = index + LARGE_WIDTH + (1 if (index + 1) % LARGE_WIDTH else -1)
        links = [
            *links,
            GraphLink(start=LARGE_KEYS[index], end=LARGE_KEYS[index + LARGE_WIDTH]),
            GraphLink(start=LARGE_KEYS[index], end=LARGE_KEYS[neighbour]),
        ]
    return ui.graph(
        *(
            GraphNode(
                key=key,
                label=words.large_job.format(number=number),
                content=steps if number == LARGE_NESTED else None,
                action=Action(endpoint=Endpoint(actions.pick_job, key=key)),
            )
            for number, key in enumerate(LARGE_KEYS, start=1)
        ),
        links=links,
        label=words.large_title,
        # large: on a wide window the whole graph fits at the least zoom which keeps every job, a
        # target of the pointer, 24px high
        viewport=GraphViewport(height="large"),
        current=picked,
    )


# -- the services: a graph which is changed by a form and by the button of each node


@view(name="service-form")
def service_form(
    sent: Mapping[str, str] | None = None,
    errors: FormErrors | None = None,
    /,
) -> Node:
    """The form which adds a service, made from ``ServiceForm``: built again after each change, as
    its choices follow them.

    A refused form is this one again with what was sent and the errors; an accepted one, with
    nothing sent.
    """
    words = ctx.state(ShowcaseTexts)
    return ui.model_form(
        ServiceForm,
        endpoint=actions.add_service,
        labels={
            "name": FieldText(
                label=words.service_name,
                hint=words.service_hint.format(limit=SERVICE_LABEL_MAX, max=SERVICE_MAX),
            ),
            "depends_on": FieldText(
                label=words.service_depends_on,
                placeholder=words.service_nothing,
                options=[Option(value=key, label=label) for key, label in SERVICES.items()],
            ),
        },
        submit_label=words.service_add,
        value=sent,
        errors=errors,
        label=words.service_form,
    )


def service_node(key: str, label: str, /) -> GraphNode:
    """A service: its name and a button which removes it, with an id of its own."""
    return GraphNode(
        key=key,
        label=label,
        content=ui.vstack(
            ui.text(label, weight="medium"),
            ui.button(
                ctx.state(ShowcaseTexts).remove,
                Action(endpoint=Endpoint(actions.remove_service, key=key)),
                id=f"remove-{key}",
                variant="danger",
                size="small",
            ),
            gap="small",
            align="center",
        ),
    )


@view(name="services")
def services() -> Node:
    """The graph of the services, from each to the ones it depends on; none is a graph with no
    nodes."""
    return ui.graph(
        *(service_node(key, label) for key, label in SERVICES.items()),
        links=[
            GraphLink(start=start, end=end, tone="success" if index == 0 else "info")
            for index, (start, end) in enumerate(DEPENDENCIES)
        ],
        label=ctx.state(ShowcaseTexts).services_title,
        direction="right",
    )
