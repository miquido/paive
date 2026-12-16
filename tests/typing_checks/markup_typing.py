"""Calls which the type checker has to accept and to refuse.

Never executed. The lines carrying ``pyright: ignore`` are the ones which must not type check:
``reportUnnecessaryTypeIgnoreComment`` is an error in this project, so lint fails when one of
them stops being refused. Each is mirrored by a runtime check in ``tests/test_markup_*``.
"""

from starlette.requests import Request
from starlette.responses import Response

from paive.components import Action, Endpoint
from paive.markup import HxAttributes, Intersection, Trigger, htmx, svg

__all__ = ("accepted", "refused", "refused_actions", "refused_triggers")


async def _handler(request: Request) -> Response:
    return Response()


def _sync_handler(request: Request) -> Response:
    return Response()


def accepted() -> None:
    htmx.div("text", htmx.b("x"), class_="box", id="a", hx_get="nav", data={"k": "v"})
    htmx.a("Home", href="/app/", target="_blank", rel=["noopener"])
    htmx.button(
        "Go", type="submit", hx_post="token", hx_swap=htmx.swap("outerHTML", transition=True)
    )
    htmx.input(type="checkbox", checked=True, disabled=False, name=None)
    htmx.img(src="/a.png", alt="")
    htmx.iframe(src="/x", sandbox=["allow-forms"])
    htmx.label("x", for_="a", aria_label="y")
    htmx.object(data_="/x.pdf")
    htmx.td("x", colspan=2)
    htmx.div(hx_trigger=[htmx.trigger("input", changed=True, delay="500ms"), htmx.every("2s")])
    htmx.div(hx_trigger=htmx.trigger(Intersection(event="revealed", threshold="0.5"), once=True))
    Trigger(event=Intersection(event="intersect", root="#a"), delay="1s")
    htmx.document(htmx.head(htmx.title("T")), htmx.body(), lang="en")
    htmx.ul(*(htmx.li(str(item)) for item in range(3)))
    htmx.div(hx_status={404: "target:#x"}, hx_vals={"a": [1, "b", None]})
    htmx.partial(htmx.li("x"), hx_target="#list", hx_swap="beforeend")
    htmx.div(hx_swap="outerHTML transition:true", hx_swap_oob="outerHTML target:#a")
    htmx.form(hx_target_inherited="#out", hx_boost_inherited=True)
    htmx.div(hidden="until-found", popover=True, contenteditable=True, aria_expanded=False)
    htmx.input(type="number", min=0, max=10.5, step="any", value=3)
    htmx.img(src="/a.png", alt="", srcset=["/a.png", ("/b.png", "2x")])
    htmx.div(role=["button", "link"], class_=["a", None, False])
    htmx.button(hx_config={"timeout": 1000, "credentials": "include"}, hx_headers={"X-A": "b"})
    htmx.style(margin=0, width="10rem", opacity=0.5, z_index=2, continue_="auto")
    htmx.style(opacity=1, starting={"": {"opacity": 0}, "[open]": {"opacity": 0}})
    sent: HxAttributes = {"hx_get": "items", "hx_swap": htmx.swap("none"), "hx_boost": True}
    htmx.button("Go", **sent)
    htmx.form(**Action(endpoint="items", method="put", swap="outerHTML").attributes())
    Action(endpoint=_handler)
    Action(endpoint=_handler, method="post")
    Action(endpoint=Endpoint(_handler, item_id=1, query={"tag": ["a", "b"]}))
    Action(endpoint=_sync_handler)
    htmx.figure(
        svg.svg(
            svg.title("Sales"),
            svg.rect(x=0, y=0, width="50%", height=20.5, css=htmx.style(fill="red")),
            svg.g(svg.path(d="M0 0L1 1"), svg.polyline(points=[(0, 0), (1, 2.5)]), fill="none"),
            svg.text("Total", svg.tspan("1", dy=-1), text_anchor="middle"),
            view_box=(0, 0, 100, 50),
            role="img",
            aria_labelledby="t",
            focusable=False,
        )
    )


def refused_actions() -> None:
    # a text address names its method; a callable which is no handler is no address
    Action(endpoint="items")  # pyright: ignore[reportArgumentType]
    Action(endpoint=len)  # pyright: ignore[reportArgumentType]


def refused_triggers() -> None:
    # a misspelt field, and the options of intersection anywhere but in an ``Intersection``
    Trigger(evnt="click")  # pyright: ignore[reportCallIssue]
    Trigger(event="intersect", threshold="0.5")  # pyright: ignore[reportCallIssue]
    htmx.trigger("intersect", threshold="0.5")  # pyright: ignore[reportCallIssue]
    Intersection(event="click")  # pyright: ignore[reportArgumentType]


def refused_children() -> None:
    # children are nodes or sequences of them: an iterator, a mapping or a set is no child
    htmx.ul(htmx.li(str(item)) for item in range(3))  # pyright: ignore[reportArgumentType]
    htmx.ul(iter([htmx.li("x")]))  # pyright: ignore[reportArgumentType]
    htmx.ul({"x": htmx.li("x")})  # pyright: ignore[reportArgumentType]
    htmx.ul({htmx.li("x")})  # pyright: ignore[reportArgumentType]


def refused() -> None:
    htmx.div(clazz="x")  # pyright: ignore[reportCallIssue]
    htmx.div(href="/x")  # pyright: ignore[reportCallIssue]
    htmx.div(onclick="x()")  # pyright: ignore[reportCallIssue]
    htmx.div(style="color: red")  # pyright: ignore[reportCallIssue]
    htmx.div(hx_on="x()")  # pyright: ignore[reportCallIssue]
    htmx.button("x", type="nope")  # pyright: ignore[reportArgumentType]
    htmx.a("x", href="/", target=3)  # pyright: ignore[reportArgumentType]
    htmx.td("x", colspan="2")  # pyright: ignore[reportArgumentType]
    htmx.input(checked="yes")  # pyright: ignore[reportArgumentType]
    htmx.div(hx_swap=3)  # pyright: ignore[reportArgumentType]
    htmx.div(hx_boost="yes")  # pyright: ignore[reportArgumentType]
    htmx.img(src="/a.png")  # pyright: ignore[reportCallIssue]
    htmx.iframe(src="/x")  # pyright: ignore[reportCallIssue]
    htmx.script()  # pyright: ignore[reportCallIssue]
    htmx.script("alert(1)", src="/a.js")  # pyright: ignore[reportCallIssue]
    htmx.br("child")  # pyright: ignore[reportCallIssue]
    htmx.p(1.5)  # pyright: ignore[reportArgumentType]
    htmx.p(object())  # pyright: ignore[reportArgumentType]
    htmx.title(htmx.b("x"))  # pyright: ignore[reportArgumentType]
    htmx.document(htmx.head(), htmx.body())  # pyright: ignore[reportCallIssue]
    htmx.document(htmx.div(), htmx.body(), lang="en")  # pyright: ignore[reportArgumentType]
    htmx.style(color=object())  # pyright: ignore[reportArgumentType]
    htmx.style(colour="red")  # pyright: ignore[reportCallIssue]
    htmx.style(width=100)  # pyright: ignore[reportArgumentType]
    htmx.div(css="color: red")  # pyright: ignore[reportArgumentType]
    htmx.div(hidden="nope")  # pyright: ignore[reportArgumentType]
    htmx.div(hx_config={"action": "x"})  # pyright: ignore[reportArgumentType]
    htmx.div(hx_headers={"X": 1})  # pyright: ignore[reportArgumentType]
    htmx.div(hx_on_inherited="x")  # pyright: ignore[reportCallIssue]
    htmx.input(value=object())  # pyright: ignore[reportArgumentType]
    htmx.div(role="nonsense")  # pyright: ignore[reportArgumentType]
    wrong_value: HxAttributes = {"hx_swap": 3}  # pyright: ignore[reportAssignmentType]
    wrong_name: HxAttributes = {"class_": "x"}  # pyright: ignore[reportAssignmentType]
    htmx.div(**wrong_value)
    htmx.div(**wrong_name)
    svg.rect(onclick="x()")  # pyright: ignore[reportCallIssue]
    svg.rect(href="/x")  # pyright: ignore[reportCallIssue]
    svg.rect(style="fill: red")  # pyright: ignore[reportCallIssue]
    svg.rect(d="M0 0")  # pyright: ignore[reportCallIssue]
    svg.rect(hx_get="x")  # pyright: ignore[reportCallIssue]
    svg.rect("child")  # pyright: ignore[reportCallIssue]
    svg.circle(r="1")  # pyright: ignore[reportArgumentType]
    svg.g(stroke_linecap="arrow")  # pyright: ignore[reportArgumentType]
    svg.g(vector_effect="fixed")  # pyright: ignore[reportArgumentType]
    svg.svg(view_box=(0, 0, 1))  # pyright: ignore[reportArgumentType]
    svg.svg(view_box="0 0 1 1")  # pyright: ignore[reportArgumentType]
    svg.polyline(points="0,0 1,1")  # pyright: ignore[reportArgumentType]
    svg.text(dominant_baseline="top")  # pyright: ignore[reportArgumentType]
    svg.text(svg.rect())  # pyright: ignore[reportArgumentType]
    svg.title(svg.desc("x"))  # pyright: ignore[reportArgumentType]
