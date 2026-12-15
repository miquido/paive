from haiway.starlette import ServerContext
from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Route

from paive import Action, Branding, Child, LightDark, Node, application, page, ui, update, view


@view
def greeting(*content: Child) -> Node:
    return ui.section(*content, title="Greeting")


async def home(request: Request) -> Response:
    return page(
        "Hello",
        ui.header_bar("Hello", description="A page and its updates, written in Python"),
        ui.card(
            greeting(ui.text("Nothing loaded yet.", tone="muted")),
            ui.button("Greet", Action(endpoint=greet)),
        ),
    )


async def greet(request: Request) -> Response:
    return update(greeting(ui.message("Hello from the server.", tone="success")))


# a green accent: the fill of a primary button and its hover, the accent as a text, its tint
# and the focus ring
BRANDING = Branding(
    variables={
        "--pv-accent": "#15803d",
        "--pv-accent-hover": "#166534",
        "--pv-accent-fg": LightDark(light="#166534", dark="#4ade80"),
        "--pv-accent-soft": LightDark(light="#dcfce7", dark="rgb(21 128 61 / 0.2)"),
        "--pv-focus": LightDark(light="#166534", dark="#4ade80"),
    }
)

app = application(ServerContext(BRANDING), routes=(Route("/", home), Route("/greet", greet)))
