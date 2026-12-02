from haiway.starlette import ServerContext, application
from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Route

from paive import Action, Branding, Target, fragment_response, page, routing, shared_routes, ui
from paive.markup import Child, Node

GREETING = Target(id="greeting")


def greeting(*content: Child) -> Node:
    return ui.section(*content, title="Greeting", id=GREETING)


async def home(request: Request) -> Response:
    return page(
        request,
        "Hello",
        ui.header_bar("Hello", description="A page and a fragment, written in Python"),
        ui.card(
            greeting(ui.text("Nothing loaded yet.", tone="muted")),
            ui.button(
                "Greet",
                Action(endpoint=greet, target=GREETING, swap="outerHTML"),
            ),
        ),
    )


async def greet(request: Request) -> Response:
    return fragment_response(greeting(ui.message("Hello from the server.", tone="success")))


app = application(
    ServerContext(Branding(variables={"--pv-accent": "#0a7"})),
    routes=(Route("/", home), Route("/greet", greet), *shared_routes()),
    middleware=[routing()],
)
