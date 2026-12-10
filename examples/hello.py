from haiway.starlette import ServerContext
from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Route

from paive import Action, Branding, LightDark, application, page, ui, update, view
from paive.markup import Child, Node


@view
def greeting(*content: Child) -> Node:
    return ui.section(*content, title="Greeting")


async def home(request: Request) -> Response:
    return page(
        request,
        "Hello",
        ui.header_bar("Hello", description="A page and its updates, written in Python"),
        ui.card(
            greeting(ui.text("Nothing loaded yet.", tone="muted")),
            ui.button("Greet", Action(endpoint=greet)),
        ),
    )


async def greet(request: Request) -> Response:
    return update(greeting(ui.message("Hello from the server.", tone="success")))


app = application(
    ServerContext(Branding(variables={"--pv-accent": LightDark(light="#007652", dark="#3dc9a0")})),
    routes=(Route("/", home), Route("/greet", greet)),
)
