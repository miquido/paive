"""The components page: what the other pages have no use for, each in a small realistic piece."""

import asyncio
import wave
from collections.abc import AsyncIterator, Mapping, MutableMapping, MutableSequence, Sequence, Set
from datetime import UTC, date, datetime, time
from io import BytesIO
from typing import Annotated, Literal
from uuid import uuid4

from haiway import Default, State
from starlette.requests import Request
from starlette.responses import Response

from examples.showcase import actions, views
from examples.showcase.common import CHIME_PATH, FAVICON_PATH
from examples.showcase.data import ASSIGNEES, NOTE_RATING, NOTES, Note
from paive import (
    Action,
    Append,
    Bounds,
    Child,
    Close,
    Control,
    FormErrors,
    Guard,
    Length,
    Node,
    Open,
    Prepend,
    Remove,
    ServerEvent,
    Submitted,
    Target,
    action,
    current_request,
    event_stream_response,
    fragment,
    fragment_response,
    mount_base,
    read_form_values,
    refusal,
    screen,
    ui,
    update,
)
from paive import view as view_of
from paive.components import (
    AccordionItem,
    BulkAction,
    ChatEmpty,
    Crumb,
    DescribedOption,
    FieldText,
    LazyTab,
    MenuAction,
    MenuLink,
    NavItem,
    Option,
    OptionGroup,
    Row,
    Selection,
    SheetSide,
    Suggestions,
    Tab,
    Term,
    WaterfallMark,
    WaterfallRunning,
    WaterfallSpan,
)
from paive.formatting import moment
from paive.markup import htmx
from paive.pages import RELEASE

REFUSED = Target(id="lab-refused")  # what the refused action targets, which a refusal leaves be
PEOPLE_BAR = Target(id="lab-people-bar")
CHOSEN = Target(id="lab-chosen")  # what the actions of the bar answer
# the people of the table: the first ones are shown, the rest is added by a request
TEAM: Sequence[tuple[str, str]] = (
    ("ada", "Ada Lovelace"),
    ("grace", "Grace Hopper"),
    ("linus", "Linus Torvalds"),
    ("margaret", "Margaret Hamilton"),
    ("alan", "Alan Turing"),
    ("barbara", "Barbara Liskov"),
)
TEAM_SHOWN = 4
NAMES_SHOWN = 2  # of the scientists, before the button which loads the rest
LIMIT = 4_096  # bytes of the keys of an action

# a second table with a selection of its own, which reaches across its pages ("all")
PAGES_BAR = Target(id="lab-pages-bar")
SCIENTISTS: Sequence[tuple[str, str]] = (
    ("katherine", "Katherine Johnson"),
    ("dorothy", "Dorothy Vaughan"),
    ("mary", "Mary Jackson"),
    ("hedy", "Hedy Lamarr"),
    ("annie", "Annie Easley"),
    ("radia", "Radia Perlman"),
)
PAGE_SIZE = 3
type Part = Annotated[int, Bounds(min=0, max=1)]  # a page of the table by pages

# the owner of a form which takes any text: what is sent is the key, what is shown the name
OWNERS: Sequence[Option] = (
    Option(value="usr_42", label="Ada Lovelace"),
    Option(value="usr_7", label="Grace Hopper"),
    Option(value="usr_19", label="Linus Torvalds"),
)

# the reviewers: a combobox which takes any text and is checked live, in a form and outside one
REVIEWERS: Sequence[Option] = (
    Option(value="rev_1", label="Edsger Dijkstra"),
    Option(value="rev_2", label="Donald Knuth"),
)

PEOPLE_HEAD = ("Person", "Key")


# -- a trace, as an observability backend stores one: flat records which name their parent


class TraceEvent(State):
    name: str
    at: float  # seconds from the start of the trace, like the span's own times
    attributes: Mapping[str, str] = Default(factory=dict[str, str])


class TraceRecord(State):
    span_id: str
    parent_id: str | None
    name: str
    service: str
    start: float  # offsets from the start of the trace, not epoch seconds: they stay exact
    duration: float
    failed: bool = False
    attributes: Mapping[str, str] = Default(factory=dict[str, str])
    events: Sequence[TraceEvent] = ()


TRACE: Sequence[TraceRecord] = (
    TraceRecord(
        span_id="a1",
        parent_id=None,
        name="POST /chat",
        service="web",
        start=0,
        duration=1.82,
        attributes={"http.request.method": "POST", "http.response.status_code": "200"},
    ),
    TraceRecord(
        span_id="b1",
        parent_id="a1",
        name="auth.verify",
        service="web",
        start=0.01,
        duration=0.06,
        attributes={"enduser.id": "usr_42"},
    ),
    TraceRecord(
        span_id="c1",
        parent_id="a1",
        name="SELECT history",
        service="db",
        start=0.08,
        duration=0.12,
        attributes={"db.system": "postgresql", "db.operation": "SELECT", "db.rows": "38"},
    ),
    TraceRecord(
        span_id="d1",
        parent_id="a1",
        name="llm.chat",
        service="llm",
        start=0.22,
        duration=1.4,
        attributes={"gen_ai.request.model": "large-1", "gen_ai.usage.output_tokens": "212"},
        events=(
            TraceEvent(name="prompt.sent", at=0.25, attributes={"tokens": "1840"}),
            TraceEvent(name="first.token", at=0.61),
            TraceEvent(name="completion.done", at=1.6, attributes={"finish_reason": "stop"}),
        ),
    ),
    TraceRecord(
        span_id="e1",
        parent_id="d1",
        name="tool.search",
        service="search",
        start=0.7,
        duration=0.5,
        failed=True,
        attributes={"exception.message": "upstream timed out after 500 ms"},
        events=(TraceEvent(name="exception", at=1.2, attributes={"exception.type": "Timeout"}),),
    ),
    TraceRecord(
        span_id="f1",
        parent_id="a1",
        name="INSERT message",
        service="db",
        start=1.65,
        duration=0.15,
        attributes={"db.system": "postgresql", "db.operation": "INSERT"},
    ),
    # its parent was never received: a partial trace
    TraceRecord(
        span_id="g1",
        parent_id="lost",
        name="cache.warm",
        service="worker",
        start=1.7,
        duration=0.1,
    ),
)


# -- a trace which is still being recorded: the stream shows the spans as they start, grow and end

LIVE_TRACE_ID = "lab-live-trace"
LIVE_TRACE_STEP = 0.3  # seconds of the trace between two messages
LIVE_TRACE_STEPS = 8  # the messages of the stream: the trace has ended at the last one
TRACE_PAUSE = 0.5  # seconds between the messages of the live trace


class LiveSpan(State):
    key: str
    name: str
    start: float
    end: float
    detail: str | None = None
    children: Sequence[LiveSpan] = ()


LIVE_TRACE = LiveSpan(
    key="answer",
    name="POST /answer",
    start=0,
    end=2.4,
    detail="Answers a question from the documents it finds.",
    children=(
        LiveSpan(key="auth", name="auth.verify", start=0.05, end=0.25),
        LiveSpan(
            key="retrieve",
            name="retrieve",
            start=0.3,
            end=1.1,
            detail="Searches the documents for the question.",
            children=(LiveSpan(key="search", name="vector.search", start=0.35, end=0.95),),
        ),
        LiveSpan(key="generate", name="llm.generate", start=1.1, end=2.2),
        LiveSpan(key="flush", name="stream.flush", start=2.2, end=2.35),
    ),
)


def live_span(span: LiveSpan, at: float, /) -> WaterfallSpan:
    """A span as the trace has it ``at`` seconds from its start: running until its end."""
    return WaterfallSpan(
        key=span.key,
        label=span.name,
        start=span.start,
        duration=span.end - span.start
        if span.end <= at
        else WaterfallRunning(elapsed=at - span.start),
        detail=None if span.detail is None else ui.text(span.detail),
        # only the spans which have started by then
        children=[live_span(child, at) for child in span.children if child.start <= at],
    )


def live_trace(step: int, /) -> Node:
    """The trace after ``step`` messages; the page and each message are the very same call."""
    return ui.waterfall(
        live_span(LIVE_TRACE, step * LIVE_TRACE_STEP),
        label="A live trace",
        id=LIVE_TRACE_ID,
        live_endpoint=trace_events,
    )


async def trace_steps() -> AsyncIterator[Node | ServerEvent]:
    for step in range(1, LIVE_TRACE_STEPS + 1):
        await asyncio.sleep(TRACE_PAUSE)
        yield live_trace(step)  # morphed over the waterfall of the page

    # the stream ends here: `pv:end` is written and the waterfall closes it


@fragment("/lab/trace/events")
async def trace_events() -> Response:
    return event_stream_response(trace_steps())


# the length of a name: the marker of ``Profile`` and the hint of its field (which says more than
# the default hint of a limit) are written from it
PROFILE_NAME = Length(min=2, max=40)


class Profile(State):
    """A profile: the form of it is made from this ``State`` by ``ui.fields_of``."""

    name: Annotated[str, PROFILE_NAME, Control(autocomplete="name")]
    age: Annotated[int, Bounds(min=0, max=150)] = 30
    birthday: date | None = None
    role: Literal["admin", "editor", "viewer"] = "viewer"
    # a default to clear: a list whose every row is removed is saved empty, not as its default
    nicknames: Sequence[str] = ("Sunny",)
    bio: Annotated[str, Length(max=200), Control(lines=3, counter=True)] = ""
    newsletter: bool = False


class Tagged(State):
    """The tags of a list of values: in the order they were sent, a repeated one kept."""

    tags: Sequence[str]


class Scoped(State):
    """The scopes of an access key, from a checkbox set: none checked is an empty list - not the
    default, which is for a form without the set - and one which is not offered is refused."""

    scopes: Sequence[Literal["repo:read", "repo:write", "workflow"]] = ("repo:read",)


# the scopes of an access key: names of code, so the set writes them in the monospace font
SCOPES: Sequence[Option | DescribedOption] = (
    DescribedOption(value="repo:read", description="Read the code and the issues"),
    DescribedOption(value="repo:write", description="Push commits and open pull requests"),
    Option(value="workflow"),
    DescribedOption(value="admin:org", description="Only an owner may grant it", disabled=True),
)


class DeployKey(State):
    """The settings of a deploy key: its name, how long it lasts, where it deploys and what it may
    do - the scopes are those of an access key."""

    name: Annotated[str, Length(min=1, max=40)]
    expiry: Literal["30 days", "90 days", "never"] = "30 days"
    environment: Literal["staging", "production"] = "staging"
    scopes: Sequence[Literal["repo:read", "repo:write", "workflow"]] = ("repo:read",)
    note: Annotated[str, Control(lines=3)] = ""


DEPLOY_KEY = DeployKey(name="Release bot")
ENVIRONMENTS: Sequence[str] = ("staging", "production")
KEY_LABELS: Mapping[str, str | FieldText] = {
    "name": "Name",
    "expiry": "Expires after",
    "environment": "Environment",
    "scopes": "Permissions",
    "note": "Note",
}


class Contact(State):
    """A contact, edited in a dialog the server opens."""

    name: Annotated[str, Length(min=1, max=40)]
    phone: Annotated[str, Length(max=20)] = ""


# when a maintenance may start: in this year, in the time zone of the formats
type MaintenanceStart = Annotated[
    datetime,
    Bounds(min=datetime(2026, 1, 1, tzinfo=UTC), max=datetime(2026, 12, 31, 23, 59, tzinfo=UTC)),
]


class MaintenanceStarts(State):
    """The start alone, which is checked live."""

    starts: MaintenanceStart


class Maintenance(State):
    """A planned maintenance: each moment is sent as a date and a time."""

    starts: MaintenanceStart
    ends: datetime | None = None


CONTACT_LABELS: Mapping[str, str | FieldText] = {"name": "Full name", "phone": "Phone"}
CONTACT_EDITOR = Target(id="lab-contact-editor")
CONTACT_REMOVAL = Target(id="lab-contact-removal")
SHEET_SIDES: Sequence[SheetSide] = ("end", "start", "bottom")
PREFERENCES = Target(id="lab-preferences")
# enough of them to fill a sheet, which scrolls behind its buttons
PREFERENCE_LABELS: Mapping[str, str] = {
    "display_name": "Display name",
    "pronouns": "Pronouns",
    "job": "Job title",
    "team": "Team",
    "office": "Office",
    "building": "Building",
    "desk": "Desk",
    "extension": "Extension",
    "website": "Website",
    "backup": "Who stands in",
    "signature": "Signature",
}

PROFILE_LABELS: Mapping[str, str | FieldText] = {
    "name": FieldText(
        label="Name",
        hint=f"How people know you, {PROFILE_NAME.min} to {PROFILE_NAME.max} characters",
    ),
    "age": "Age",
    "birthday": "Birthday",
    "role": FieldText(label="Role", placeholder="No role"),
    "nicknames": FieldText(label="Other names", hint="Any number of them"),
    "bio": "About you",
    "newsletter": "Send me the newsletter",
}
NOTE_LABELS: Mapping[str, str | FieldText] = {
    "title": "Note",
    "rating": "Rating",
}


def team_rows(people: Sequence[tuple[str, str]], /) -> Sequence[Row]:
    return [Row(key=key, cells=[name, key]) for key, name in people]


def people_selection(selected: Set[str] = frozenset()) -> Selection:
    return Selection(form=PEOPLE_BAR, name="people", scope="shown", selected=selected)


@view_of(name="lab-owner")
def owner_form(owner: str | Option, /) -> Node:
    """The owner, which is one of the people or any text: the form says what it was sent."""
    return ui.region(
        ui.vstack(
            ui.form(
                ui.combobox(
                    "Owner",
                    name="owner",
                    options=OWNERS,
                    value=owner,
                    custom=True,
                    hint="A person, or any text",
                ),
                ui.button("Save owner", "submit"),
                endpoint=set_owner,
                label="Owner",
            ),
            ui.message(f"Owner: {owner if isinstance(owner, str) else owner.value}", tone="info"),
            gap="small",
        ),
        id=owner_form.target(),
        live="off",
    )


@view_of()
def profile_form(
    value: Profile | Mapping[str, str | Sequence[str]] | None = None,
    errors: FormErrors | None = None,
    /,
) -> Node:
    """The profile form, laid out by hand from the controls of ``fields_of``: two of them side by
    side. A refused form is this one again with what was sent and the errors."""
    fields = ui.fields_of(
        Profile,
        labels=PROFILE_LABELS,
        value=value,
        errors=None if errors is None else errors.fields,
    )
    return ui.form(
        ui.message("Saved.", tone="success") if isinstance(value, Profile) else None,
        ui.error_summary(*(() if errors is None else errors.messages)),
        ui.columns(fields["name"], fields["age"]),
        fields["birthday"],
        fields["role"],
        fields["nicknames"],
        fields["bio"],
        fields["newsletter"],
        ui.form_actions(ui.button("Save profile", "submit")),
        endpoint=save_profile,
        label="Profile",
        native_validation=False,
    )


@view_of(name="lab-note-form")
def note_form(
    sent: Mapping[str, str | Sequence[str]] | None = None,
    errors: FormErrors | None = None,
    /,
) -> Node:
    """The form of a note. A refused one is this form again with the errors and what was typed; a
    saved one is answered with a fresh form, and the list of notes."""
    return ui.model_form(
        Note,
        endpoint=add_note,
        labels=NOTE_LABELS,
        submit_label="Add note",
        value=sent,
        errors=errors,
        label="Note",
    )


@view_of(name="lab-notes")
def notes_view() -> Node:
    """The notes saved so far."""
    return ui.list_view(
        *(
            ui.list_row(note.title, trailing=f"{note.rating} of {NOTE_RATING.max}")
            for note in NOTES
        ),
        label="Notes",
    )


@view_of(name="lab-tags")
def tags_form(
    sent: Sequence[str] = ("design", "release"),
    saved: Tagged | None = None,
    error: str | None = None,
    /,
) -> Node:
    """A list of values in a form: rows are added and removed in the page, and the answer says what
    ``bind_form`` read - or the form again, with what was sent and the error."""
    return ui.region(
        ui.form(
            ui.value_list(
                "Tags",
                name="tags",
                values=sent,
                required=True,
                placeholder="A tag",
                hint="One tag in each row, in the order you want",
                error=error,
            ),
            ui.button("Save tags", "submit"),
            endpoint=save_tags,
            label="Tags",
            native_validation=False,
        ),
        None if saved is None else ui.message(f"Tags: {', '.join(saved.tags)}", tone="success"),
        id=tags_form.target(),
        live="off",
    )


@view_of(name="lab-scopes")
def scopes_form(
    sent: Sequence[str] = ("repo:read",),
    saved: Scoped | None = None,
    error: str | None = None,
    /,
) -> Node:
    """A checkbox set in a form: the head box checks or clears every scope it may, and the answer
    says what ``bind_form`` read - or the form again, with what was sent and the error."""
    return ui.region(
        ui.form(
            ui.checkbox_set(
                "Scopes",
                name="scopes",
                options=SCOPES,
                values=sent,
                mono=True,
                hint="What the key may do",
                error=error,
            ),
            ui.hstack(
                ui.button("Save scopes", "submit"),
                ui.button("Reset", "reset", variant="secondary"),
            ),
            endpoint=save_scopes,
            label="Access key",
        ),
        None
        if saved is None
        else ui.message(f"Scopes: {', '.join(saved.scopes) or 'none'}", tone="success"),
        id=scopes_form.target(),
        live="off",
    )


@view_of(name="lab-key")
def key_form(
    sent: Mapping[str, Sequence[str]] | None = None,
    errors: FormErrors | None = None,
    /,
) -> Node:
    """The settings of a deploy key in an area which scrolls, its buttons pinned to the bottom with
    the status of what is not saved. A saved form stays as it is - a toast says so - and a refused
    one is this form again with what was sent and the errors."""
    fields = ui.fields_of(
        DeployKey,
        labels=KEY_LABELS,
        value=DEPLOY_KEY if sent is None else sent,
        errors=None if errors is None else errors.fields,
        prefix="lab-key",
    )
    # what was sent of the choices written by hand, as far as they are among the options
    environment = (
        DEPLOY_KEY.environment
        if sent is None
        else next((value for value in sent.get("environment", ()) if value in ENVIRONMENTS), None)
    )
    known = {option.value for option in SCOPES if not option.disabled}
    scopes = (
        DEPLOY_KEY.scopes
        if sent is None
        else [value for value in sent.get("scopes", ()) if value in known]
    )
    return ui.scroll_area(
        ui.form(
            fields["name"],
            fields["expiry"],
            ui.radio_group(
                "Environment",
                name="environment",
                id="lab-key-environment",
                options=ENVIRONMENTS,
                value=environment,
                layout="inline",
            ),
            ui.checkbox_set(
                "Permissions",
                name="scopes",
                id="lab-key-scopes",
                options=SCOPES,
                values=scopes,
                mono=True,
            ),
            fields["note"],
            ui.password_field(
                "Passphrase",
                name="passphrase",
                id="lab-key-passphrase",
                autocomplete="new-password",
                hint="Protects the private key",
            ),
            ui.form_actions(
                ui.button(
                    "Delete key", Action(endpoint=notice, swap="none"), variant="subtle-danger"
                ),
                ui.spacer(),
                ui.unsaved_status(),
                ui.button("Discard", "reset", variant="secondary"),
                ui.button("Save key", "submit"),
                sticky=True,
            ),
            endpoint=save_key,
            label="Deploy key",
            native_validation=False,
        ),
        label="Deploy key settings",
    )


@view_of(name="lab-contact")
def contact_view(contact: Contact, /) -> Node:
    """A contact with the button which edits it. The contact is not stored: the button carries it.
    Its id is what the focus finds it by once a save replaced this view."""
    return ui.toolbar(
        ui.text(contact.name, weight="bold"),
        ui.text(contact.phone or "No phone", tone="muted"),
        ui.spacer(),
        ui.button(
            "Edit contact",
            Action(endpoint=edit_contact.at(contact)),
            id="lab-contact-edit",
            variant="secondary",
        ),
        label="The contact",
    )


@view_of(name="lab-contact-form")
def contact_form(
    value: Contact | Mapping[str, Sequence[str]], errors: FormErrors | None = None, /
) -> Node:
    """The form of a contact, in the dialog. A refused one is this form again, with what was sent
    and the errors, while the dialog stays open."""
    fields = ui.fields_of(
        Contact,
        labels=CONTACT_LABELS,
        value=value,
        errors=None if errors is None else errors.fields,
        prefix="lab-contact-form",
    )
    return ui.form(
        fields["name"],
        fields["phone"],
        ui.form_actions(
            ui.button(
                "Delete contact",
                Action(endpoint=ask_to_delete_contact),
                variant="subtle-danger",
            ),
            ui.spacer(),
            ui.unsaved_status(),
            ui.button("Save contact", "submit"),
        ),
        endpoint=save_contact,
        label="Contact",
        native_validation=False,
    )


class Shifts(State):
    """What the shifts are filtered by."""

    q: str = ""
    worker: str | None = None
    day: date | None = None
    since: datetime | None = None


@view_of(name="lab-shifts")
def shifts(asked: Shifts, /) -> Node:
    """What the filters asked for: a date and a moment ask once they are left, or on Enter."""
    return ui.key_values(
        Term(name="Search", value=asked.q),
        Term(name="Worker", value=asked.worker or "Anyone"),
        Term(name="Day", value="Any" if asked.day is None else asked.day.isoformat()),
        Term(name="Since", value="Ever" if asked.since is None else moment(asked.since)),
    )


def maintenance_start(
    value: datetime | Mapping[str, str | Sequence[str]] | None, error: str | None, /
) -> Node:
    """The start of a maintenance, checked live: a moment, or what was sent, one half of it too."""
    return ui.datetime_field(
        "Starts",
        name="starts",
        value=value,
        min=datetime(2026, 1, 1, tzinfo=UTC),
        max=datetime(2026, 12, 31, 23, 59, tzinfo=UTC),
        picker="calendar",
        required=True,
        hint="Any time in 2026",
        error=error,
        validate_endpoint=check_maintenance_start,
    )


@view_of(name="lab-maintenance")
def maintenance_form(
    sent: Mapping[str, str | Sequence[str]] | None = None,
    refused: FormErrors | None = None,
    saved: Maintenance | None = None,
    /,
) -> Node:
    """Two moments in a form which the server checks: refused, it shows what was sent."""
    errors: Mapping[str, str] = {} if refused is None else refused.fields
    return ui.region(
        ui.form(
            None
            if refused is None
            else ui.error_summary(*refused.messages, id="lab-window-errors"),
            maintenance_start(sent, errors.get("starts")),
            ui.datetime_field("Ends", name="ends", value=sent, error=errors.get("ends")),
            ui.form_actions(
                ui.unsaved_status(),
                ui.button("Plan it", "submit"),
                ui.button("Reset", "reset", variant="secondary"),
            ),
            endpoint=plan_maintenance,
            label="Maintenance",
            native_validation=False,
        ),
        None
        if saved is None
        else ui.message(f"Planned from {moment(saved.starts)}", tone="success"),
        id=maintenance_form.target(),
        live="off",
    )


def reviewer_field(name: str, sent: str, /) -> Node:
    """The reviewer, checked live: ``reviewer`` is in a form, ``approver`` is outside of one."""
    return ui.combobox(
        "Reviewer" if name == "reviewer" else "Approver",
        name=name,
        id=f"lab-{name}",
        options=REVIEWERS,
        value=next((person for person in REVIEWERS if person.value == sent), sent or None),
        custom=True,
        hint=f"Sent: {sent}" if sent else "A person, or any text",
        validate_endpoint=check_reviewer,
    )


def reviewers() -> Node:
    return ui.vstack(
        ui.form(
            reviewer_field("reviewer", ""),
            endpoint=check_reviewer,
            target=ui.field_target("lab-reviewer"),
            label="Reviewer",
        ),
        reviewer_field("approver", ""),
    )


def people_bar() -> Node:
    """The bar of the bulk actions, outside of the table it acts on: a replaced table keeps it."""
    return ui.bulk_actions(
        BulkAction(
            label="Choose",
            action=Action(endpoint=chosen, method="get", target=CHOSEN),
        ),
        BulkAction(
            label="Remove",
            action=Action(endpoint=chosen, method="delete", target=CHOSEN),
            variant="danger",
        ),
        selection=people_selection(),
        label="People",
    )


@view_of(name="lab-people")
def people_table(people: Sequence[tuple[str, str]], kept: Set[str] = frozenset(), /) -> Node:
    """The table of the selection: ``shown`` drops the keys of rows which a new table lacks.

    ``kept`` are the keys the server selects itself, which stay whatever the table shows. The
    buttons above it replace the table, not the bar.
    """
    return ui.region(
        ui.table(
            PEOPLE_HEAD,
            team_rows(people),
            label="Team",
            row_headers=True,
            selection=people_selection(kept),
        ),
        id=people_table.target(),
        live="off",
    )


@view_of(name="lab-view")
def people_view(*content: Child) -> Node:
    """Where the people are shown, as a list or a grid."""
    return ui.region(*content, id=people_view.target(), live="off")


@view_of(name="lab-added")
def added_reviewers() -> Node:
    """The reviewers added so far: an answer adds one at an end, never sends the others again."""
    return ui.vstack(ui.text("Add a reviewer at either end.", tone="muted"), gap="small")


def pages_selection() -> Selection:
    return Selection(form=PAGES_BAR, name="scientists", scope="all")


def pages_bar(part: int, /) -> Node:
    """The bar of the table by pages, outside of it: a replaced table does not replace the bar."""
    return ui.bulk_actions(
        BulkAction(
            label="Dismiss",
            action=Action(endpoint=dismiss.at(part), busy=pages_table.target()),
        ),
        selection=pages_selection(),
        label="Scientists",
    )


@view_of(name="lab-pages")
def pages_table(part: int, dismissed: Set[str] = frozenset(), /) -> Node:
    start = part * PAGE_SIZE
    shown = [one for one in SCIENTISTS[start : start + PAGE_SIZE] if one[0] not in dismissed]
    return ui.region(
        ui.table(
            PEOPLE_HEAD,
            team_rows(shown),
            label="Scientists by pages",
            row_headers=True,
            selection=pages_selection(),
            empty="Nobody is left on this page.",
        ),
        id=pages_table.target(),
        live="off",
    )


@view_of()
def removable_tag() -> Node:
    # the answer names the tag by its view and removes it: no id and no swap written here
    return ui.tag("removable", remove=Action(endpoint=forget_tag))


def sections(base: str) -> Node:
    return htmx.fragment(
        ui.section(
            ui.vstack(
                ui.heading("A heading", level=3, size="large"),
                ui.text("Body text, ", ui.text("inline emphasis", weight="bold", inline=True), "."),
                ui.text("Quiet and small", tone="muted", size="small"),
                ui.text("mono", mono=True, truncate=True),
                ui.text("Run ", ui.code("make check"), " before a release."),
                ui.text("Copy the selected text with ", ui.kbd("Control+C Meta+C"), "."),
                ui.text("v2.4", ui.visually_hidden(", the current version")),
                ui.link("A link", href="https://example.com", external=True),
                ui.divider("or"),
                ui.flow(
                    ui.icon("star", label="Starred"),
                    ui.badge("beta", tone="warning"),
                    removable_tag(),
                    ui.avatar_group(
                        *(ui.avatar(name) for name in ASSIGNEES[:3]),
                        label="Reviewers",
                    ),
                    ui.image(
                        f"{base}{FAVICON_PATH}", "The logo of the application", width=32, height=32
                    ),
                ),
                # the policy lets a page play the sound of its own site
                htmx.audio(
                    controls=True, src=f"{base}{CHIME_PATH}", aria_label="A short chime", id="chime"
                ),
            ),
            ui.flow(
                ui.link("A page which is guarded", href=guarded),
                ui.link("The handbook", href=handbook),
            ),
            title="Text and media",
        ),
        ui.section(
            ui.toolbar(
                ui.icon_button(
                    "refresh",
                    "Reload the people",
                    Action(endpoint=view, busy=people_view.target()),
                ),
                ui.button("Notify", Action(endpoint=notice, swap="none")),
                ui.button("Warn, with an action", Action(endpoint=notice_with_action, swap="none")),
                ui.button(
                    "Refuse",
                    Action(endpoint=refuse, target=REFUSED, swap="innerHTML"),
                ),
                ui.spacer(),
                label="Actions",
                actions=ui.link_button("Docs", href="https://example.com", icon="external"),
            ),
            ui.message("Nothing was refused.", tone="info", id=REFUSED),
            title="Toasts",
            description="Notices, warnings and refusals share the one region of the page",
        ),
        ui.section(
            ui.menu(
                "Document",
                MenuAction(
                    label="Export",
                    action=Action(endpoint=notice, swap="none"),
                    shortcut="Control+E",
                ),
                MenuLink(label="Open the components", href=lab, shortcut="Control+O"),
                id="lab-document-menu",
            ),
            ui.breadcrumbs(
                Crumb(label="Home", href=lab),
                Crumb(label="Projects", href=lab),
                Crumb(label="Platform", href=lab),
                Crumb(label="Services", href=lab),
                Crumb(label="Billing", href=lab),
                Crumb(label="Invoices"),
                id="lab-path",
            ),
            title="Menu and path",
            description="Keys shown beside the entries; a long path folds its middle into a menu",
        ),
        ui.section(
            ui.tabs(
                Tab(
                    key="summary",
                    label="Summary",
                    icon="home",
                    content=ui.text("What the page is about.", tone="muted"),
                ),
                LazyTab(
                    key="figures",
                    label="Figures",
                    icon="gauge",
                    count=2,
                    endpoint=figures,
                    placeholder=ui.skeleton(2),
                ),
                label="Sections",
                id="lab-tabs",
            ),
            title="Tabs with icons",
        ),
        ui.section(
            ui.tabs(
                Tab(
                    key="traces",
                    label="Traces",
                    count=1204,
                    content=ui.text("Traces of the last hour."),
                ),
                Tab(key="costs", label="Costs", content=ui.text("Costs of the last hour.")),
                label="Measures",
                id="lab-small-tabs",
                size="small",
            ),
            title="Small tabs",
            description="26px high, for the toolbar of a card",
        ),
        ui.section(
            ui.empty_state(
                "Nothing has been shared with you yet.",
                title="No files",
                icon="folder",
                heading_level=3,
            ),
            title="Nothing to show",
        ),
        ui.section(
            ui.hstack(
                ui.spinner("Working"),
                ui.skeleton(2),
                ui.message("Saved.", tone="success"),
                collapse="narrow",
                wrap=True,
            ),
            ui.meter("Storage used", value=0.86, high=0.8),
            ui.meter("Error budget spent", value=0.95, low=0.5, high=0.8, optimum=0),
            ui.steps("Cart", "Address", "Payment", current=1),
            ui.typing("Ada is writing…"),
            title="Feedback",
        ),
        ui.section(
            # an empty conversation shows who it is with until the first message
            ui.chat_log(
                label="A new conversation",
                id="lab-chat",
                empty=ChatEmpty(
                    title="Ask support",
                    description="Orders, refunds and deliveries. Type below to start.",
                ),
            ),
            # and one which takes no message any more says why in place of the composer
            ui.chat_closed("This conversation is closed. Start a new one to ask support."),
            # a composer which does not take the focus when the page opens
            ui.chat_composer(
                endpoint=actions.chat_send,
                target="#lab-chat",
                label="Lab message",
                id="lab-message",
            ),
            title="Chat states",
        ),
        ui.section(
            ui.disclosure("More about this page", ui.text("Nothing here is stored.", tone="muted")),
            ui.accordion(
                AccordionItem(title="Shipping", content=ui.text("By post."), open=True),
                AccordionItem(title="Returns", content=ui.text("Within 30 days.")),
                name="help",
            ),
            ui.scroll_area(htmx.pre("a long\nlog\n" * 20), label="Log", height="small"),
            ui.split_view(
                ui.text("Filters beside the content.", tone="muted"),
                ui.text("The content takes the rest."),
                label="Filters",
                width="small",
            ),
            title="Containers",
        ),
        ui.section(
            ui.segmented(
                "View",
                name="view",
                options=[Option(value="list", label="List"), Option(value="grid", label="Grid")],
                value="list",
                action=Action(endpoint=view, busy=people_view.target()),
            ),
            people_view(ui.vstack(ui.text("People appear here."), gap="small")),
            title="Views",
        ),
        ui.section(
            ui.time_field(
                "Stand-up",
                name="standup",
                value=time(9, 30),
                min=time(8),
                max=time(18),
                step=300,
                hint="Between 08:00 and 18:00, in steps of 5 minutes",
            ),
            ui.datetime_field(
                "Release",
                name="release",
                # off the steps, which are counted from midnight: 14:15 can be chosen
                value=datetime(2026, 3, 2, 14, 7, tzinfo=UTC),
                min=datetime(2026, 1, 1, tzinfo=UTC),
                step=900,
                hint="In the time zone of the formats of the application",
            ),
            ui.month_field(
                "Billing month",
                name="billing",
                value=date(2026, 3, 1),
                min=date(2026, 1, 1),
                max=date(2026, 12, 1),
            ),
            ui.week_field(
                "Sprint",
                name="sprint",
                # a week the step reaches: the browser counts steps from the first week of 1970
                value=date(2026, 3, 9),
                step=2,
                hint="Every other week",
            ),
            title="Times",
        ),
        ui.section(
            ui.filters(
                ui.field("Search", name="q", type="search"),
                ui.filter_button("Worker", name="worker", options=ASSIGNEES),
                ui.date_field("Day", name="day", picker="calendar"),
                ui.datetime_field("Since", name="since"),
                endpoint=filtered_shifts,
                target=shifts.target(),
                label="Filter shifts",
            ),
            shifts(Shifts()),
            title="Shifts",
            description="Filters with a date and a moment",
        ),
        ui.section(
            maintenance_form(),
            title="Maintenance",
            description="A date and a time under one label, checked together",
        ),
        ui.section(
            ui.waterfall(
                WaterfallSpan(
                    label="GET /orders",
                    description="gateway",
                    start=0,
                    duration=1.24,
                    marks=[
                        WaterfallMark(label="request received", at=0.02),
                        WaterfallMark(label="response sent", at=1.22),
                    ],
                    children=[
                        WaterfallSpan(
                            label="Authorize",
                            description="auth",
                            start=0.01,
                            duration=0.18,
                        ),
                        WaterfallSpan(
                            label="Load the orders",
                            description="orders",
                            start=0.2,
                            duration=0.9,
                            detail=ui.key_values(
                                Term(name="Service", value="orders"),
                                Term(
                                    name="Statement", value="SELECT * FROM orders WHERE owner = ?"
                                ),
                            ),
                            children=[
                                WaterfallSpan(
                                    label="Query",
                                    description="database",
                                    start=0.25,
                                    duration=0.31,
                                ),
                                WaterfallSpan(
                                    label="Query the prices",
                                    description="timed out",
                                    start=0.6,
                                    duration=0.45,
                                    tone="error",
                                ),
                                WaterfallSpan(
                                    label="Query the stock",
                                    description="2 retries",
                                    start=0.6,
                                    duration=0.3,
                                    tone="warning",
                                ),
                            ],
                        ),
                        WaterfallSpan(
                            label="Render",
                            description="web",
                            start=1.1,
                            duration=WaterfallRunning(elapsed=0.14),
                        ),
                    ],
                ),
                WaterfallSpan(label="Log", description="audit", start=1.25, duration=0.0004),
                label="A request",
            ),
            title="Waterfall",
            description="Spans of time on one axis, nested; a row with details opens",
        ),
        ui.section(
            ui.vstack(trace(), span_panel()),
            title="Examining spans",
            description="A trace of flat records, nested; a click answers with the span's details",
        ),
        ui.section(
            ui.list_view(
                *(ui.list_row(name) for _, name in SCIENTISTS[:NAMES_SHOWN]),
                ui.load_more(endpoint=more_names, container="li", auto=False),
                label="Scientists",
            ),
            title="Load more",
        ),
        ui.section(
            ui.checkbox_group(
                "Notify me by",
                name="channels",
                options=["Email", "Chat", "SMS"],
                values=["Email"],
                layout="inline",
            ),
            scopes_form(),
            ui.combobox(
                "Fruit",
                name="fruit",
                options=["Apple", "Banana", "Cherry"],
                custom=True,
                hint="Any fruit may be typed",
            ),
            ui.select(
                "Region",
                name="region",
                options=["Europe", "Asia", "Africa"],
                placeholder="Any region",
            ),
            ui.multi_select(
                "Modules",
                name="modules",
                options=[
                    OptionGroup(label="Content", options=["Instructions", "Knowledge"]),
                    OptionGroup(
                        label="Quality",
                        options=[
                            "Evaluation",
                            "Guardrails",
                            Option(value="Observability", disabled=True),
                        ],
                    ),
                ],
                values=["Instructions"],
                placeholder="Search…",
            ),
            ui.multi_select(
                "Members",
                name="members",
                options=ASSIGNEES[:2],
                suggestions=Suggestions(endpoint=actions.suggest_assignee),
            ),
            owner_form("usr_42"),
            reviewers(),
            ui.file_field("Document", name="document", accept=[".pdf"], hint="A PDF file"),
            title="Choices",
        ),
        ui.section(
            tags_form(),
            title="A list of values",
            description="Rows are added and removed in the page, and sent in their order",
        ),
        ui.section(
            profile_form(),
            title="A form from a State",
            description="The controls come from the fields of one State",
        ),
        ui.section(
            key_form(),
            title="Unsaved changes",
            description="What differs from the saved settings is counted; the buttons stay in view",
        ),
        ui.section(
            note_form(),
            notes_view(),
            title="A form which adds to a list",
            description="A saved note answers with the list and a fresh form",
        ),
        ui.section(
            ui.toolbar(
                ui.button(
                    "Only two",
                    Action(endpoint=people.at(only=2), busy=people_table.target()),
                    variant="ghost",
                ),
                ui.button(
                    "Only two, keeping Margaret",
                    Action(
                        endpoint=people.at(only=2, keep=["margaret"]),
                        busy=people_table.target(),
                    ),
                    variant="ghost",
                ),
                ui.button(
                    "Add the rest",
                    Action(
                        endpoint=more_people,
                        target="#lab-people tbody",
                        swap="beforeend",
                        trigger="click once",
                    ),
                    variant="ghost",
                ),
                label="The table",
            ),
            people_bar(),
            people_table(TEAM[:TEAM_SHOWN]),
            ui.region(id=CHOSEN),
            title="Selection",
            description="Choose rows, then act on them",
        ),
        ui.section(
            ui.toolbar(
                ui.button(
                    "First page",
                    Action(endpoint=pages.at(0), busy=pages_table.target()),
                    variant="ghost",
                ),
                ui.button(
                    "Second page",
                    Action(endpoint=pages.at(1), busy=pages_table.target()),
                    variant="ghost",
                ),
                label="The pages",
            ),
            pages_bar(0),
            pages_table(0),
            title="Selection across pages",
            description="The keys of the other page are kept, and gone once acted on",
        ),
        ui.section(
            ui.toolbar(
                ui.button(
                    "Add at the end",
                    Action(
                        endpoint=add_reviewer.at("end"),
                        busy=added_reviewers.target(),
                    ),
                    variant="ghost",
                ),
                ui.button(
                    "Add at the start",
                    Action(
                        endpoint=add_reviewer.at("start"),
                        busy=added_reviewers.target(),
                    ),
                    variant="ghost",
                ),
                label="The reviewers",
            ),
            added_reviewers(),
            title="A list which grows",
            description="Each answer adds one field at an end, the others stay as they are",
        ),
        ui.section(
            contact_view(Contact(name="Karen Jones", phone="555 0142")),
            title="Dialogs opened by an answer",
            description="Asked for when needed, closed by the answer which saves",
        ),
        ui.section(
            ui.toolbar(
                *(
                    ui.button(
                        f"Preferences, {side}",
                        Action(endpoint=edit_preferences.at(side)),
                        variant="secondary",
                    )
                    for side in SHEET_SIDES
                ),
                label="Sheets",
            ),
            title="Sheets opened by an answer",
            description="Docked to an edge; the toasts are at the top meanwhile, off the buttons",
        ),
        ui.section(
            ui.date_field(
                "Review day",
                name="review",
                value=date(2026, 3, 10),
                min=date(2026, 1, 12),
                max=date(2026, 12, 18),
                hint="From 12 January to 18 December 2026",
                picker="calendar",
            ),
            title="A calendar",
            description="In place of the picker of the browser, where the pointer is a mouse",
        ),
        ui.section(
            ui.lazy(endpoint=figures),
            title="Loaded later",
            description="Asked for once, as soon as it is in the page",
        ),
        # last: it grows while it is recorded, which would move what is below it under the pointer
        ui.section(
            live_trace(0),
            title="A live trace",
            description="Spans appear, grow while they run and end, morphed in by a stream",
        ),
    )


@screen("/lab")
async def lab() -> Response:
    return views.shell("Components", sections(mount_base(current_request())))


@fragment("/lab/people")
async def people(
    only: Annotated[int, Bounds(min=0)] = TEAM_SHOWN, keep: Sequence[str] = ()
) -> Response:
    kept = {key for key, _ in TEAM if key in keep}
    return update(people_table(TEAM[:only], kept))


@fragment("/lab/pages")
async def pages(part: Part) -> Response:
    """One page of the table by pages."""
    return update(pages_table(part))


class Dismissed(State):
    """The keys of the selected scientists, as a repeated field."""

    scientists: Sequence[str] = ()


@action("/lab/pages/dismiss", limit=LIMIT)
async def dismiss(submitted: Submitted[Dismissed], part: Part) -> Response:
    """The table again without the people dismissed: the keys were acted on."""
    return update(pages_table(part, set(submitted.values.get("scientists", ()))))


@fragment("/lab/names")
async def more_names() -> Response:
    """The rest of the list, which replaces the button that loaded it."""
    return fragment_response(
        htmx.fragment(*(ui.list_row(name) for _, name in SCIENTISTS[NAMES_SHOWN:]))
    )


@fragment("/lab/people/more")
async def more_people() -> Response:
    """The rows after the ones shown, for the end of the table: they come unchecked."""
    return fragment_response(
        ui.table_rows(
            PEOPLE_HEAD,
            team_rows(TEAM[TEAM_SHOWN:]),
            row_headers=True,
            selection=people_selection(),
        )
    )


async def chosen(request: Request) -> Response:
    """What a ``GET`` or a ``DELETE`` of the bar was sent: the keys, in the address or the form.

    The one handler of the showcase which is not declared: ``app.py`` lists it as a ``Route``,
    the fallback for what a declaration does not say. It answers two methods, and reads the body of
    a ``DELETE``.
    """
    values = await read_form_values(request, limit=LIMIT)
    if values is None:
        return refusal("Too many people selected.", status_code=413)

    keys = [*values.get("people", ()), *request.query_params.getlist("people")]
    verb = "Removed" if request.method == "DELETE" else "Chosen"
    return fragment_response(ui.message(f"{verb}: {', '.join(keys) or 'nobody'}", tone="info"))


class OwnerForm(State):
    """The owner: the value of a person, or any text."""

    owner: str = ""


@action("/lab/owner", limit=LIMIT)
async def set_owner(submitted: Submitted[OwnerForm]) -> Response:
    sent = actions.sent(submitted, "owner")
    # a person is written again with the name, any other text as it was typed
    return update(owner_form(next((person for person in OWNERS if person.value == sent), sent)))


@action("/lab/profile", limit=LIMIT)
async def save_profile(submitted: Submitted[Profile]) -> Response:
    match submitted.result:
        case FormErrors() as refused:
            return update(profile_form(submitted.values, refused), status_code=422)

        case saved:
            return update(profile_form(saved))


@action("/lab/tags", limit=LIMIT)
async def save_tags(submitted: Submitted[Tagged]) -> Response:
    """The tags of the list of values: what was read, or the form again as ``422``."""
    match submitted.result:
        case FormErrors() as refused:
            sent = [tag for tag in submitted.values.get("tags", ()) if tag]
            return update(tags_form(sent, None, refused.fields.get("tags")), status_code=422)

        case saved:
            return update(tags_form(saved.tags, saved))


@action("/lab/scopes", limit=LIMIT)
async def save_scopes(submitted: Submitted[Scoped]) -> Response:
    """The scopes of the checkbox set: what was read, or the form again as ``422``."""
    match submitted.result:
        case FormErrors() as refused:
            known = {option.value for option in SCOPES if not option.disabled}
            sent = [value for value in submitted.values.get("scopes", ()) if value in known]
            return update(scopes_form(sent, None, refused.fields.get("scopes")), status_code=422)

        case saved:
            return update(scopes_form(saved.scopes, saved))


@action("/lab/key", limit=LIMIT)
async def save_key(submitted: Submitted[DeployKey]) -> Response:
    """The settings of the deploy key: saved, the form stays as it is and a toast says so; refused,
    the form again with what was sent and the errors, as ``422``."""
    match submitted.result:
        case FormErrors() as refused:
            return update(key_form(submitted.values, refused), status_code=422)

        case _:
            return update(ui.toast("Key saved.", tone="success"))


@action("/lab/notes", limit=LIMIT, strip=True)
async def add_note(submitted: Submitted[Note]) -> Response:
    """Save a note: the list of notes, or the form again with the errors, as ``422``."""
    match submitted.result:
        case FormErrors() as refused:
            return update(note_form(submitted.values, refused), status_code=422)

        case saved:
            NOTES.append(saved)
            return update(notes_view(), note_form())


@fragment("/lab/preferences")
async def edit_preferences(side: SheetSide) -> Response:
    """Open the sheet of the preferences at the side asked for."""
    return update(
        Open(
            dialog=ui.sheet(
                ui.form(
                    *(ui.field(label, name=name) for name, label in PREFERENCE_LABELS.items()),
                    ui.form_actions(
                        ui.button("Save preferences", "submit"), align="end", sticky=True
                    ),
                    endpoint=save_preferences,
                    label="Preferences",
                ),
                id=PREFERENCES,
                title="Preferences",
                side=side,
            )
        )
    )


class Preferences(State):
    """What is read of the preferences: the signature they are not saved without."""

    signature: str


@action("/lab/preferences", limit=LIMIT)
async def save_preferences(submitted: Submitted[Preferences]) -> Response:
    """Refuse without a signature, by a toast over the sheet, which stays; else close the sheet."""
    match submitted.result:
        case FormErrors():
            return update(
                ui.toast("Enter a signature to save the preferences.", tone="error"),
                status_code=422,
            )

        case Preferences():
            return update(Close(target=PREFERENCES), ui.toast("Preferences saved.", tone="success"))


@fragment("/lab/contact")
async def edit_contact(contact: Contact) -> Response:
    """Open the dialog with the form of the contact."""
    return update(
        Open(dialog=ui.dialog(contact_form(contact), id=CONTACT_EDITOR, title="Edit the contact"))
    )


@action("/lab/contact", limit=LIMIT, strip=True)
async def save_contact(submitted: Submitted[Contact]) -> Response:
    """Save the contact: its view, and the dialog closed; or the form again with the errors, as
    ``422``, in the dialog which stays open."""
    match submitted.result:
        case FormErrors() as refused:
            return update(contact_form(submitted.values, refused), status_code=422)

        case saved:
            return update(
                contact_view(saved),
                Close(target=CONTACT_EDITOR),
                ui.toast("Contact saved.", tone="success"),
            )


@fragment("/lab/contact/removal")
async def ask_to_delete_contact() -> Response:
    """Open a second dialog above the one of the form, which asks first."""
    return update(
        Open(
            dialog=ui.confirm_dialog(
                id=CONTACT_REMOVAL,
                title="Delete the contact?",
                message="It is gone from the list, with its phone.",
                action=Action(endpoint=delete_contact),
                confirm_label="Delete",
            )
        )
    )


@action("/lab/contact", method="delete")
async def delete_contact() -> Response:
    """Take the contact out, and close the dialog of its form: the one which asked closed itself."""
    return update(
        Remove(target=contact_view.target()),
        Close(target=CONTACT_EDITOR),
        ui.toast("Contact deleted.", tone="success"),
    )


@fragment("/lab/shifts")
async def filtered_shifts(asked: Shifts) -> Response:
    """What the filters ask for, read from the address."""
    return update(shifts(asked))


@action("/lab/maintenance", limit=LIMIT)
async def plan_maintenance(submitted: Submitted[Maintenance]) -> Response:
    """The form again: what was read, or what was sent with what is wrong."""
    match submitted.result:
        case FormErrors() as refused:
            return update(maintenance_form(submitted.values, refused), status_code=422)

        case planned:
            return update(maintenance_form(submitted.values, None, planned))


@action("/lab/maintenance/start", limit=LIMIT)
async def check_maintenance_start(submitted: Submitted[MaintenanceStarts]) -> Response:
    """The live check of the start: the whole field again, with what was sent."""
    return fragment_response(
        maintenance_start(submitted.values, actions.error_of(submitted, "starts"))
    )


class ReviewerForm(State):
    """The one of the two fields which is checked: both are asked for by the same handler."""

    reviewer: str = ""
    approver: str = ""


@action("/lab/reviewer", limit=LIMIT)
async def check_reviewer(submitted: Submitted[ReviewerForm]) -> Response:
    """The live check of a reviewer: the whole field again, with what was sent."""
    for name in ("reviewer", "approver"):
        if sent := actions.sent(submitted, name):
            return fragment_response(reviewer_field(name, sent))

    return refusal("Nobody was sent.", status_code=422)


@action("/lab/reviewers")
async def add_reviewer(at: Literal["start", "end"]) -> Response:
    """One more reviewer, at the end or at the start of the list: only the new field is sent."""
    field = ui.combobox(
        f"Reviewer added at the {at}",
        name="reviewers",
        # a field of its own: an id no other answer gives
        id=f"lab-added-{uuid4().hex[:12]}",
        options=REVIEWERS,
        custom=True,
    )
    target = added_reviewers.target()
    return update(
        Prepend(target=target, content=[field])
        if at == "start"
        else Append(target=target, content=[field]),
        # longer than the default of the application (its `Motion`), which the other answers use
        transition=0.5,
    )


@fragment("/lab/figures")
async def figures() -> Response:
    """What ``ui.lazy`` asks for: the answer takes the place of the placeholder."""
    return fragment_response(
        ui.stats(
            ui.stat("Reviews", value="12"),
            ui.stat("Waiting", value="3"),
        )
    )


@action("/lab/notice")
async def notice() -> Response:
    return fragment_response(ui.toast("Done.", tone="success"))


@action("/lab/notice/action")
async def notice_with_action() -> Response:
    # a toast with an action stays until it is dismissed: a fading one refuses an action
    return fragment_response(
        ui.toast(
            "The report could not be sent.",
            title="Sending failed",
            action=ui.link("Open the components", href=lab),
            tone="warning",
        )
    )


@action("/lab/tag", method="delete")
async def forget_tag() -> Response:
    return update(Remove(target=removable_tag.target()))


# A guarded page is rendered hidden: its own script has to show it, then announce `pv:release`,
# which is what the client script waits for before the page loads its data.
RELEASE_SCRIPT = f"""\
const release = () => {{
  document.body.hidden = false;
  document.dispatchEvent(new CustomEvent("{RELEASE}"));
}};
if (document.readyState === "loading") {{
  document.addEventListener("DOMContentLoaded", release);
}} else {{
  release();
}}
"""


@screen("/guarded", parent=lab)
async def guarded() -> Response:
    return views.shell(
        "A guarded page",
        ui.message("This page was rendered hidden and shown by its script.", tone="info"),
        ui.link("Back to the components", href=lab),
        guard=Guard(),
        script=htmx.inline_script(RELEASE_SCRIPT),
    )


def trace_spans() -> Sequence[WaterfallSpan]:
    """The nested spans of the flat ``TRACE``: a span whose parent is missing becomes a root."""
    known = {record.span_id for record in TRACE}
    children: MutableMapping[str | None, MutableSequence[TraceRecord]] = {}
    for record in TRACE:
        parent = record.parent_id if record.parent_id in known else None
        children.setdefault(parent, []).append(record)

    def build(record: TraceRecord, /) -> WaterfallSpan:
        return WaterfallSpan(
            key=record.span_id,
            label=record.name,
            # the outcome is said in words, the tone only hints at it
            description=f"{record.service} - error" if record.failed else record.service,
            start=record.start,
            # a clock which is skewed can end a span before it starts: a duration is not negative
            duration=max(0, record.duration),
            tone="error" if record.failed else "info",
            # an event may lie outside its span (skew again): it is drawn at the nearer end
            marks=[WaterfallMark(label=event.name, at=event.at) for event in record.events],
            detail=Action(endpoint=examine.at(record.span_id)),
            children=[build(child) for child in children.get(record.span_id, ())],
        )

    return [build(root) for root in children.get(None, ())]


@view_of(name="lab-trace")
def trace(selected: str | None = None) -> Node:
    return ui.waterfall(*trace_spans(), label="A trace", current=selected)


@view_of(name="lab-span")
def span_panel(selected: str | None = None) -> Node:
    record = next((item for item in TRACE if item.span_id == selected), None)
    if record is None:
        return ui.card(ui.text("Choose a span to see its details.", tone="muted"), title="Span")

    return ui.card(
        ui.key_values(
            Term(name="Service", value=record.service),
            Term(name="Status", value="error" if record.failed else "ok"),
            *(Term(name=name, value=value) for name, value in record.attributes.items()),
        ),
        # a list, not a table: its rows fit a narrow screen, which a table of three columns would
        # scroll sideways
        ui.list_view(
            *(
                ui.list_row(
                    event.name,
                    description=", ".join(
                        f"{name}={value}" for name, value in event.attributes.items()
                    )
                    or None,
                    trailing=f"+{event.at:.2f} s",
                )
                for event in record.events
            ),
            label="Events",
        )
        if record.events
        else ui.text("No events.", tone="muted"),
        title=record.name,
    )


@fragment("/lab/spans/{key}")
async def examine(key: str) -> Response:
    """A span clicked: its details beside the trace, which marks the span as selected."""
    if not any(record.span_id == key for record in TRACE):
        return refusal("No such span.", status_code=404)

    return update(trace(key), span_panel(key))


type Chapter = Literal["colour", "spacing", "motion"]
CHAPTERS: Mapping[Chapter, tuple[str, str]] = {
    "colour": ("Colour", "Every colour is a token, with a light and a dark value."),
    "spacing": ("Spacing", "One gap between the blocks of a page, a smaller one within them."),
    "motion": ("Motion", "What changes fades, and nothing moves under reduced motion."),
}


def handbook_page(title: str, *content: Node) -> Response:
    # the item of the page shown is found from the screen which serves the request, else from its
    # parent: no `current=` is given
    chapters = ui.nav_list(
        NavItem(label="All chapters", href=handbook),
        *(
            NavItem(label=label, href=chapter_page.at(chapter))
            for chapter, (label, _) in CHAPTERS.items()
        ),
        label="Handbook",
        orientation="horizontal",
    )
    return views.shell(title, ui.vstack(chapters, *content, gap="large"))


@screen("/lab/handbook", parent=lab)
async def handbook() -> Response:
    return handbook_page("Handbook", ui.text("How the components are made, in three chapters."))


@screen("/lab/handbook/{chapter}", parent=handbook)
async def chapter_page(chapter: Chapter) -> Response:
    label, text = CHAPTERS[chapter]
    return handbook_page(
        f"Handbook: {label}",
        # the link leads to the parent of the screen
        ui.header_bar(label, heading_level=2, leading=ui.back_link()),
        ui.text(text),
        ui.link("The words of the chapter", href=words_page.at(chapter)),
    )


@screen("/lab/handbook/{chapter}/words", parent=chapter_page)
async def words_page(chapter: Chapter) -> Response:
    label, _ = CHAPTERS[chapter]
    return handbook_page(
        f"Words: {label}",
        ui.header_bar("Words", heading_level=2, leading=ui.back_link(label)),
        ui.text("No item leads here: the one of the chapter is marked."),
    )


@fragment("/lab/view")
async def view(view: Literal["list", "grid"] = "list") -> Response:
    if view == "grid":
        return update(
            people_view(
                ui.grid(*(ui.card(name) for name in ASSIGNEES), min="small", label="People")
            )
        )

    return update(
        people_view(ui.list_view(*(ui.list_row(name) for name in ASSIGNEES), label="People"))
    )


# A tiny sound for the lab to play, built once: a tenth of a second of a square wave of about
# 440 Hz, 8-bit mono at 8 kHz. Served by `chime` at `CHIME_PATH`.
_RATE = 8000
_HALF_PERIOD = _RATE // 880


def _chime() -> bytes:
    sound = BytesIO()
    with wave.open(sound, "wb") as writer:
        writer.setnchannels(1)
        writer.setsampwidth(1)
        writer.setframerate(_RATE)
        writer.writeframes(bytes(160 if i // _HALF_PERIOD % 2 else 96 for i in range(_RATE // 10)))

    return sound.getvalue()


CHIME = _chime()


@fragment(f"/{CHIME_PATH}")
async def chime() -> Response:
    return Response(CHIME, media_type="audio/wav")


@action("/lab/refuse")
async def refuse() -> Response:
    """An action which is always refused: the toast says so and the target stays as it is."""
    return refusal("This action is refused.", status_code=422)
