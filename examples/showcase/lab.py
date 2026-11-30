"""The components page: what the other pages have no use for, each in a small realistic piece."""

from starlette.requests import Request
from starlette.responses import Response

from paive import Action, Guard, Target, fragment_response, mount_base, ui
from paive.components import AccordionItem, Option
from paive.markup import Node, htmx
from paive.pages import RELEASE

from .data import ASSIGNEES
from .views import FAVICON_PATH, MUTED_NOTE, shell

NOTICES = Target(id="lab-notices")  # a toast region of its own, besides the one of the page
VIEW = Target(id="lab-view")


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
    )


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
