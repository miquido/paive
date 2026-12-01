"""The components page: what the other pages have no use for, each in a small realistic piece."""

from collections.abc import Sequence, Set

from starlette.requests import Request
from starlette.responses import Response

from paive import (
    Action,
    Guard,
    Target,
    fragment_response,
    mount_base,
    read_form_values,
    ui,
)
from paive.components import AccordionItem, BulkAction, Option, Row, Selection
from paive.markup import Node, htmx
from paive.pages import RELEASE

from .data import ASSIGNEES
from .views import FAVICON_PATH, MUTED_NOTE, refusal, shell

NOTICES = Target(id="lab-notices")  # a toast region of its own, besides the one of the page
VIEW = Target(id="lab-view")
PEOPLE = Target(id="lab-people")  # the table: what the buttons above it replace, not the bar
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
LIMIT = 4_096  # bytes of the keys of an action

# a second table with a selection of its own, which reaches across its pages ("all")
PAGES = Target(id="lab-pages")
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

PEOPLE_HEAD = ("Person", "Key")


def team_rows(people: Sequence[tuple[str, str]], /) -> Sequence[Row]:
    return [Row(key=key, cells=[name, key]) for key, name in people]


def people_selection(selected: Set[str] = frozenset()) -> Selection:
    return Selection(form=PEOPLE_BAR, name="people", scope="shown", selected=selected)


def people_bar(base: str) -> Node:
    """The bar of the bulk actions, outside of the table it acts on: a replaced table keeps it."""
    return ui.bulk_actions(
        [
            BulkAction(
                label="Choose",
                action=Action(endpoint=f"{base}lab/people/chosen", method="get", target=CHOSEN),
            ),
            BulkAction(
                label="Remove",
                action=Action(endpoint=f"{base}lab/people/chosen", method="delete", target=CHOSEN),
                variant="danger",
            ),
        ],
        selection=people_selection(),
        label="People",
    )


def people_table(people: Sequence[tuple[str, str]], kept: Set[str] = frozenset(), /) -> Node:
    """The table of the selection: ``shown`` drops the keys of rows which a new table lacks.

    ``kept`` are the keys the server selects itself, which stay whatever the table shows.
    """
    return ui.table(
        PEOPLE_HEAD,
        team_rows(people),
        label="Team",
        row_headers=True,
        selection=people_selection(kept),
    )


def pages_selection() -> Selection:
    return Selection(form=PAGES_BAR, name="scientists", scope="all")


def pages_bar(base: str, part: int, /) -> Node:
    """The bar of the table by pages, outside of it: a replaced table does not replace the bar."""
    return ui.bulk_actions(
        [
            BulkAction(
                label="Dismiss",
                action=Action(
                    endpoint=f"{base}lab/pages/dismiss?part={part}", method="post", target=PAGES
                ),
            )
        ],
        selection=pages_selection(),
        label="Scientists",
    )


def pages_table(part: int, dismissed: Set[str] = frozenset(), /) -> Node:
    start = part * PAGE_SIZE
    shown = [one for one in SCIENTISTS[start : start + PAGE_SIZE] if one[0] not in dismissed]
    return ui.table(
        PEOPLE_HEAD,
        team_rows(shown),
        label="Scientists by pages",
        row_headers=True,
        selection=pages_selection(),
        empty="Nobody is left on this page.",
    )


def sections(base: str) -> Node:
    return htmx.fragment(
        ui.section(
            ui.vstack(
                ui.heading("A heading", level=3, size="large"),
                ui.text("Body text, ", ui.text("inline emphasis", weight="bold", inline=True), "."),
                ui.text("Quiet and small", tone="muted", size="small"),
                ui.text("mono", mono=True, truncate=True),
                ui.link("A link", href="https://example.com", external=True),
                ui.divider("or"),
                ui.flow(
                    ui.icon("star", label="Starred"),
                    ui.badge("beta", tone="warning"),
                    ui.tag(
                        "removable",
                        # the tag is removed by the swap, whatever the answer holds
                        remove=Action(
                            endpoint=f"{base}lab/notice",
                            method="delete",
                            target="closest span",
                            swap="delete",
                        ),
                    ),
                    ui.image(
                        f"{base}{FAVICON_PATH}", "The logo of the application", width=32, height=32
                    ),
                ),
            ),
            ui.link("A page which is guarded", href=f"{base}guarded"),
            title="Text and media",
        ),
        ui.section(
            ui.toolbar(
                ui.icon_button(
                    "refresh",
                    "Reload the people",
                    Action(endpoint=f"{base}lab/view", method="get", target=VIEW),
                ),
                ui.button(
                    "Notify", Action(endpoint=f"{base}lab/notice", method="post", swap="none")
                ),
                ui.spacer(),
                label="Actions",
                end=[ui.link_button("Docs", href="https://example.com", icon="external")],
            ),
            ui.toast_region(id=NOTICES),
            title="Toasts",
            description="A notice lands in a region of its own",
        ),
        ui.section(
            ui.hstack(
                ui.spinner("Working"),
                ui.skeleton(2),
                ui.message("Saved.", tone="success"),
                collapse="narrow",
                wrap=True,
            ),
            ui.steps("Cart", "Address", "Payment", current=1),
            ui.typing("Ada is writing…"),
            title="Feedback",
        ),
        ui.section(
            ui.disclosure(
                "More about this page", htmx.p("Nothing here is stored.", css=MUTED_NOTE)
            ),
            ui.accordion(
                AccordionItem(title="Shipping", content=htmx.p("By post."), open=True),
                AccordionItem(title="Returns", content=htmx.p("Within 30 days.")),
                name="help",
            ),
            ui.scroll_area(htmx.pre("a long\nlog\n" * 20), label="Log", height="small"),
            ui.split_view(
                htmx.p("Filters beside the content.", css=MUTED_NOTE),
                htmx.p("The content takes the rest."),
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
                action=Action(endpoint=f"{base}lab/view", method="get", target=VIEW),
            ),
            htmx.div(ui.vstack(ui.text("People appear here."), gap="small"), id=VIEW.id),
            title="Views",
        ),
        ui.section(
            ui.checkbox_group(
                "Notify me by",
                name="channels",
                options=["Email", "Chat", "SMS"],
                values=["Email"],
                layout="inline",
            ),
            ui.combobox(
                "Fruit",
                name="fruit",
                options=["Apple", "Banana", "Cherry"],
                custom=True,
                hint="Any fruit may be typed",
            ),
            title="Choices",
        ),
        ui.section(
            ui.toolbar(
                ui.button(
                    "Only two",
                    Action(endpoint=f"{base}lab/people?only=2", method="get", target=PEOPLE),
                    variant="ghost",
                ),
                ui.button(
                    "Only two, keeping Margaret",
                    Action(
                        endpoint=f"{base}lab/people?only=2&keep=margaret",
                        method="get",
                        target=PEOPLE,
                    ),
                    variant="ghost",
                ),
                ui.button(
                    "Add the rest",
                    Action(
                        endpoint=f"{base}lab/people/more",
                        method="get",
                        target="#lab-people tbody",
                        swap="beforeend",
                        trigger="click once",
                    ),
                    variant="ghost",
                ),
                label="The table",
            ),
            people_bar(base),
            htmx.div(people_table(TEAM[:TEAM_SHOWN]), id=PEOPLE.id),
            htmx.div(id=CHOSEN.id, aria_live="polite"),
            title="Selection",
            description="Choose rows, then act on them",
        ),
        ui.section(
            ui.toolbar(
                ui.button(
                    "First page",
                    Action(endpoint=f"{base}lab/pages?part=0", method="get", target=PAGES),
                    variant="ghost",
                ),
                ui.button(
                    "Second page",
                    Action(endpoint=f"{base}lab/pages?part=1", method="get", target=PAGES),
                    variant="ghost",
                ),
                label="The pages",
            ),
            pages_bar(base, 0),
            htmx.div(pages_table(0), id=PAGES.id),
            title="Selection across pages",
            description="The keys of the other page are kept, and gone once acted on",
        ),
    )


async def people(request: Request) -> Response:
    only = request.query_params.get("only", "")
    shown = TEAM[: int(only)] if only.isdigit() else TEAM[:TEAM_SHOWN]
    kept = {key for key, _ in TEAM if key in request.query_params.getlist("keep")}
    return fragment_response(people_table(shown, kept))


def part_of(request: Request, /) -> int:
    part = request.query_params.get("part", "0")
    return int(part) if part in ("0", "1") else 0


async def pages(request: Request) -> Response:
    """One page of the table by pages."""
    return fragment_response(pages_table(part_of(request)))


async def dismiss(request: Request) -> Response:
    """The table again without the people dismissed: the keys were acted on."""
    values = await read_form_values(request, limit=LIMIT)
    if values is None:
        return refusal("Too many people selected.", 413)

    return fragment_response(pages_table(part_of(request), set(values.get("scientists", ()))))


async def more_people(request: Request) -> Response:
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
    """What a ``GET`` or a ``DELETE`` of the bar was sent: the keys, in the address or the form."""
    values = await read_form_values(request, limit=LIMIT)
    if values is None:
        return refusal("Too many people selected.", 413)

    keys = [*values.get("people", ()), *request.query_params.getlist("people")]
    verb = "Removed" if request.method == "DELETE" else "Chosen"
    return fragment_response(ui.message(f"{verb}: {', '.join(keys) or 'nobody'}", tone="info"))


async def notice(request: Request) -> Response:
    return fragment_response(ui.toast("Done.", tone="success", region=NOTICES))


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


async def guarded(request: Request) -> Response:
    base = mount_base(request)
    return shell(
        request,
        "A guarded page",
        ui.message("This page was rendered hidden and shown by its script.", tone="info"),
        ui.link("Back to the components", href=f"{base}lab"),
        current="lab",
        guard=Guard(),
        script=htmx.inline_script(RELEASE_SCRIPT),
    )


async def lab(request: Request) -> Response:
    base = mount_base(request)
    return shell(request, "Components", sections(base), current="lab")


async def view(request: Request) -> Response:
    if request.query_params.get("view", "list") == "grid":
        return fragment_response(
            ui.grid(*(ui.card(name) for name in ASSIGNEES), min="small", label="People")
        )

    return fragment_response(
        ui.list_view(*(ui.list_row(name) for name in ASSIGNEES), label="People")
    )
