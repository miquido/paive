"""The data of the showcase: tasks kept in memory, and the queries the pages ask of them."""

from collections.abc import Mapping, MutableMapping, MutableSequence, Sequence
from datetime import UTC, date, datetime, timedelta
from itertools import count
from typing import Annotated, Literal

from haiway import State, Verifier, ctx

from examples.showcase.languages import ShowcaseTexts
from paive import Bounds, Control, FieldError, Length
from paive.components import PAGE_PARAM, TimelineEntry, parse_json_field

Status = Literal["open", "in progress", "done"]
Priority = Literal["low", "medium", "high"]
SortKey = Literal["title", "assignee", "priority", "status"]
Order = Literal["ascending", "descending"]

STATUSES: Sequence[Status] = ("open", "in progress", "done")
PRIORITIES: Sequence[Priority] = ("low", "medium", "high")
ASSIGNEES: Sequence[str] = ("Ada Lovelace", "Grace Hopper", "Linus Torvalds", "Margaret Hamilton")
LABELS: Sequence[str] = ("bug", "feature", "docs", "chore")
TEAMS: Sequence[str] = ("Platform", "Design", "Support", "Docs")
PER_PAGE = 8
TITLE_MAX = 80
DESCRIPTION_MAX = 20_000  # what the form takes, and so what the preview renders
ESTIMATE_MAX = 40


class Task(State):
    id: int
    title: str
    status: Status = "open"
    priority: Priority = "medium"
    assignee: str = ASSIGNEES[0]
    team: str = ""
    estimate: int = 1
    due: date | None = None
    labels: Sequence[str] = ()
    notify: bool = False
    urgent: bool = False
    notes: str = ""
    description: str = ""
    previous: str = ""  # the description before the last change, for the diff
    metadata: str = "{}"  # JSON text, as the editor sends it
    attachments: Sequence[str] = ()


def title_error(value: str, /) -> str | None:
    """What is wrong with a title, if anything: the live check and the form say the same."""
    if not value.strip():
        return "Enter a title"

    return f"Use at most {TITLE_MAX} characters" if len(value) > TITLE_MAX else None


def _title(value: str) -> str:
    if (error := title_error(value)) is not None:
        raise FieldError(error)

    return value


def _description(value: str) -> str:
    if len(value) > DESCRIPTION_MAX:
        raise FieldError(f"Use at most {DESCRIPTION_MAX} characters")

    return value


def _estimate(value: int) -> int:
    if not 1 <= value <= ESTIMATE_MAX:
        raise FieldError(f"Estimate between 1 and {ESTIMATE_MAX} hours")

    return value


def _assignee(value: str) -> str:
    # what the combobox of the assignee offers is the team: no other name is kept
    if value not in ASSIGNEES:
        raise FieldError("Choose one of the people")

    return value


def team_error(value: str, /) -> str | None:
    """What is wrong with a team, if anything: none is fine, any other must be one of the teams."""
    return "Choose one of the teams" if value and value not in TEAMS else None


def _team(value: str) -> str:
    if (error := team_error(value)) is not None:
        raise FieldError(error)

    return value


LABEL_MAX = 40


def _labels(value: Sequence[str]) -> Sequence[str]:
    # the labels are any text (the field takes one of its own), but not a blank one or a long one;
    # one chosen twice is kept once
    if any(not item.strip() or len(item) > LABEL_MAX for item in value):
        raise FieldError(f"Use labels of 1 to {LABEL_MAX} characters")

    return tuple(dict.fromkeys(value))


def _metadata(value: str) -> str:
    try:
        parse_json_field(value)

    except ValueError as exc:
        raise FieldError(str(exc)) from None

    return value


class TaskForm(State):
    """What the form of a task sends; ``bind_form`` reads it and says what is wrong."""

    title: Annotated[str, Verifier(_title)]
    assignee: Annotated[str, Verifier(_assignee)]
    team: Annotated[str, Verifier(_team)] = ""
    status: Status = "open"
    priority: Priority = "medium"
    estimate: Annotated[int, Verifier(_estimate)] = 1
    due: date | None = None
    labels: Annotated[Sequence[str], Verifier(_labels)] = ()
    notify: bool = False
    urgent: bool = False
    notes: str = ""
    description: Annotated[str, Verifier(_description)] = ""
    metadata: Annotated[str, Verifier(_metadata)] = "{}"


TITLES: Sequence[str] = (
    "Write the release notes",
    "Fix the login redirect",
    "Review the pricing page",
    "Update the onboarding guide",
    "Migrate the reports",
    "Triage new feedback",
    "Plan the next sprint",
    "Clean up the backlog",
    "Check the nightly build",
    "Draft the support macros",
    "Refresh the dashboards",
    "Audit the access list",
)

_ids = count(1)
TASKS: MutableMapping[int, Task] = {}

# the stages of the release pipeline of the flow page and where each one is: the button of a stage
# moves it to the next state, round to the first
# (their names are words of the language of the request: ``ShowcaseTexts.stages``)
STAGES: Sequence[str] = ("commit", "build", "unit", "lint", "package", "deploy", "monitor")
STAGE_STATES: Sequence[str] = ("waiting", "running", "done")
PIPELINE: MutableMapping[str, str] = {}


def advance_stage(key: str, /) -> str | None:
    """Move a stage to its next state and say which, or ``None`` for a stage there is none of."""
    if key not in PIPELINE:
        return None

    PIPELINE[key] = STAGE_STATES[(STAGE_STATES.index(PIPELINE[key]) + 1) % len(STAGE_STATES)]
    return PIPELINE[key]


# the services of the flow page, a graph the user changes: a key (``svc-<n>``) and the name typed,
# and the links, each from a service to one it depends on
SERVICE_MAX = 12
SERVICE_LABEL_MAX = 24
SERVICES: MutableMapping[str, str] = {}
DEPENDENCIES: MutableSequence[tuple[str, str]] = []
_service_ids = count(1)
START_SERVICES: Sequence[str] = ("gateway", "auth", "orders", "db")
# by position in ``START_SERVICES``: gateway to auth and orders, orders to the db
START_DEPENDENCIES: Sequence[tuple[int, int]] = ((0, 1), (0, 2), (2, 3))


def service_name_error(value: str, /) -> str | None:
    """What is wrong with the name of a new service, if anything, in the language of the request."""
    words = ctx.state(ShowcaseTexts)
    if len(value) > SERVICE_LABEL_MAX:
        return words.name_long.format(limit=SERVICE_LABEL_MAX)

    if len(SERVICES) >= SERVICE_MAX:
        return words.services_full.format(max=SERVICE_MAX)

    return None


def _service_name(value: str) -> str:
    if (error := service_name_error(value)) is not None:
        raise FieldError(error)

    return value


def _service_dependency(value: str) -> str:
    if value and value not in SERVICES:
        raise FieldError(ctx.state(ShowcaseTexts).unknown_service)

    return value


class ServiceForm(State):
    """What the form of a service sends; ``bind_form`` reads it and says what is wrong."""

    name: Annotated[str, Verifier(_service_name)]
    depends_on: Annotated[str, Verifier(_service_dependency)] = ""


# the limits of a note: the markers of ``Note`` and the words of its form are written from these
NOTE_TITLE = Length(min=3, max=40)
NOTE_RATING = Bounds(min=1, max=5)


class Note(State):
    """A note of the lab: its form is ``ui.model_form``, which clears itself once saved."""

    title: Annotated[str, NOTE_TITLE, Control(autocomplete="off")]
    rating: Annotated[int, NOTE_RATING] = 3


# the notes which were saved, newest last
NOTES: MutableSequence[Note] = []


def add_service(label: str, depends_on: str | None, /) -> str:
    """Add a service, depending on another one when ``depends_on`` is its key; gives its key."""
    key = f"svc-{next(_service_ids)}"
    SERVICES[key] = label
    if depends_on:
        DEPENDENCIES.append((key, depends_on))
    return key


def remove_service(key: str, /) -> bool:
    """Remove a service and every link which touches it; ``False`` for one there is none of."""
    if key not in SERVICES:
        return False

    del SERVICES[key]
    DEPENDENCIES[:] = [link for link in DEPENDENCIES if key not in link]
    return True


def reset() -> None:
    """Put the sample tasks back."""
    global _ids, _service_ids  # noqa: PLW0603
    _ids = count(1)
    _service_ids = count(1)
    SERVICES.clear()
    DEPENDENCIES.clear()
    NOTES.clear()
    keys = [add_service(label, None) for label in START_SERVICES]
    DEPENDENCIES.extend((keys[start], keys[end]) for start, end in START_DEPENDENCIES)
    TASKS.clear()
    PIPELINE.clear()
    PIPELINE.update(dict.fromkeys(STAGES, STAGE_STATES[0]))
    for index in range(26):
        number = next(_ids)
        TASKS[number] = Task(
            id=number,
            title=f"{TITLES[index % len(TITLES)]} #{number}",
            status=STATUSES[index % 3],
            priority=PRIORITIES[index % 3],
            assignee=ASSIGNEES[index % len(ASSIGNEES)],
            estimate=1 + index % 8,
            labels=(LABELS[index % len(LABELS)],),
            description=f"## Task {number}\n\nA **sample** task.\n\n- first step\n- second step",
            metadata=f'{{"customer": "acme", "attempts": {index % 4}}}',
        )


reset()


def add(form: TaskForm, attachments: Sequence[str] = ()) -> Task:
    number = next(_ids)
    task = Task(id=number, attachments=attachments, **form.to_mapping())
    TASKS[number] = task
    return task


def duplicate(task: Task, /) -> Task:
    """Keep a copy of a task under a new id; the history of its description starts over."""
    number = next(_ids)
    copy = task.updating(id=number, title=f"{task.title} (copy)", previous="")
    TASKS[number] = copy
    return copy


def save(task: Task, /) -> Task:
    TASKS[task.id] = task
    return task


def update(task: Task, form: TaskForm, attachments: Sequence[str] = ()) -> Task:
    changed = Task(
        id=task.id,
        previous=task.description if form.description != task.description else task.previous,
        attachments=(*task.attachments, *attachments),
        **form.to_mapping(),
    )
    TASKS[task.id] = changed
    return changed


class Query(State):
    """What the list of tasks shows: filters, sorting and the page, all kept in the address."""

    q: str = ""
    status: str = "all"
    assignee: str = ""
    priority: str = ""
    sort: SortKey = "title"
    order: Order = "ascending"
    page: int = 1

    @classmethod
    def of(cls, params: Mapping[str, str], /) -> Query:
        """Read the query string; what is not understood raises a ``ValueError``."""
        # other parameters, such as the theme, are not the business of the list
        return cls.from_mapping(
            {**params, "page": int(params.get(PAGE_PARAM, 1))}, ignore_extra=True
        )

    def params(
        self,
        *,
        status: str | None = None,
        sort: SortKey | None = None,
        order: Order | None = None,
        page: int = 1,
    ) -> Mapping[str, str | int]:
        """The query of an address showing this one, some parameters changed - only what is set."""
        wanted = {
            "q": self.q,
            "status": status or self.status,
            "assignee": self.assignee,
            "priority": self.priority,
            "sort": sort or self.sort,
            "order": order or self.order,
        }
        defaults = Query().to_mapping()
        params: MutableMapping[str, str | int] = {
            name: value for name, value in wanted.items() if value != defaults[name]
        }
        if page > 1:
            params[PAGE_PARAM] = page
        return params


def find(query: Query, /) -> Sequence[Task]:
    tasks = [
        task
        for task in TASKS.values()
        if query.q.lower() in task.title.lower()
        and query.status in ("all", task.status)
        and query.assignee in ("", task.assignee)
        and query.priority in ("", task.priority)
    ]
    rank = {name: index for index, name in enumerate(PRIORITIES)}
    return sorted(
        tasks,
        key=lambda task: (
            rank[task.priority] if query.sort == "priority" else str(getattr(task, query.sort))
        ),
        reverse=query.order == "descending",
    )


def suggest_people(text: str, /) -> Sequence[str]:
    """The people whose name holds the text - what the field of the assignee is offered."""
    return [name for name in ASSIGNEES if text.strip().lower() in name.lower()]


def counts(field: Literal["status", "assignee"], /) -> Mapping[str, int]:
    totals: MutableMapping[str, int] = {}
    for task in TASKS.values():
        key: str = getattr(task, field)
        totals[key] = totals.get(key, 0) + 1

    return totals


# for the activity page, newest first, every five hours back from a fixed moment, so the days
# the timeline groups by - and the page boundary inside one of them - are the same on every run;
# the sample tasks are 1 to 26, and the list goes round
LATEST: datetime = datetime(2026, 3, 12, 15, 30, tzinfo=UTC)
ACTIVITY: Sequence[TimelineEntry] = tuple(
    TimelineEntry(
        title=f"Changed task #{26 - n % 26}",
        at=LATEST - timedelta(hours=5 * n),
        actor=ASSIGNEES[n % 4],
        icon="edit",
        description="Moved it to the next status." if n % 5 == 0 else None,
    )
    for n in range(40)
)
