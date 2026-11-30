from haiway.starlette import ServerContext, application
from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Route

from paive import Action, Branding, Target, fragment_response, page, shared_routes, ui
from paive.markup import htmx

GREETING = Target(id="greeting")


async def home(request: Request) -> Response:
    return page(
        request,
        "Hello",
        htmx.h1("Hello"),
        ui.card(
            htmx.p("Nothing loaded yet.", id=GREETING.id),
            ui.button(
                "Greet",
                Action(endpoint="greet", method="get", target=GREETING, swap="outerHTML"),
            ),
        ),
    )


async def greet(request: Request) -> Response:
    return fragment_response(htmx.p("Hello from the server.", id=GREETING.id))


app = application(
    ServerContext(Branding(variables={"--pv-accent": "#0a7"})),
    routes=(Route("/", home), Route("/greet", greet), *shared_routes()),
)
