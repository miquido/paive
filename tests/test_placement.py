import json
import math
import os
import re
import subprocess
import sys
from collections.abc import AsyncIterator, Callable, Hashable, Mapping, MutableSequence, Sequence

import pytest
from haiway import ValidationError, ctx
from starlette.endpoints import HTTPEndpoint
from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Mount, Route
from starlette.types import ASGIApp

from paive import (
    Action,
    Append,
    Close,
    Download,
    Endpoint,
    Motion,
    Open,
    Prepend,
    Remove,
    Target,
    View,
    address,
    event_stream_response,
    ui,
    update,
    view,
)
from paive._events import DIALOG_CLOSE, DOWNLOAD
from paive._hooks import DIALOG_CLOSE_IDS, DIALOG_OPENED, DOWNLOAD_FOREIGN, DOWNLOAD_URL, FADE
from paive.components import Datum
from paive.components._base import BUSY
from paive.markup import Child, MarkupError, Node, Redirect, htmx, render
from tests._asgi import Serve, call
from tests._roots import ROOTS


def _body(response: object) -> str:
    return bytes(response.body).decode()  # pyright: ignore[reportAttributeAccessIssue,reportUnknownMemberType,reportUnknownArgumentType]


@view()
def greeting(*content: Child) -> Node:
    return htmx.section(*content)


@view()
def _row(number: int) -> Node:
    return htmx.li(str(number))


row = _row.keyed(lambda number: number)


@view()
def _tile(label: str, size: int = 1) -> Node:
    return htmx.div(label, str(size))


tile = _tile.keyed(lambda label: label)


def _paragraph() -> Node:
    return htmx.p()


@view(name="pinned")
def pinned() -> Node:
    return htmx.p("pinned")


# -- update


def test_an_element_with_an_id_replaces_the_element_of_that_id() -> None:
    response = update(greeting("hello"))

    identifier = greeting.target().id
    assert _body(response) == (
        f'<hx-partial hx-target="#{identifier}" hx-swap="outerHTML">'
        f'<section id="{identifier}">hello</section></hx-partial>'
    )
    assert response.status_code == 200


def test_the_answer_leaves_the_main_swap_alone_and_is_never_cached() -> None:
    response = update(greeting())

    assert response.headers["HX-Reswap"] == "none"
    assert response.headers["Cache-Control"] == "no-store"
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert "hx-trigger" not in response.headers


def test_an_element_which_places_itself_is_passed_on_at_the_top_level() -> None:
    toast = ui.toast("Saved.", tone="success")
    response = update(greeting(), toast)

    body = _body(response)
    assert body.endswith(render(toast))
    # a toast inside a partial would not be placed out of band
    assert body.count("<hx-partial") == 1
    assert body.index("</hx-partial>") < body.index("hx-swap-oob")


def test_a_toast_alone_is_an_answer() -> None:
    body = _body(update(ui.toast("Saved.")))

    assert "<hx-partial" not in body
    assert "hx-swap-oob" in body


def test_remove_takes_an_element_out() -> None:
    response = update(Remove(target=Target(id="gone")))

    assert _body(response) == '<hx-partial hx-target="#gone" hx-swap="delete"></hx-partial>'


def test_several_changes_are_several_partials_in_order() -> None:
    body = _body(update(greeting(), row(1), Remove(target=row.target(2))))

    targets = re.findall(r'hx-target="#([^"]+)" hx-swap="(\w+)"', body)
    assert targets == [
        (greeting.target().id, "outerHTML"),
        (row.target(1).id, "outerHTML"),
        (row.target(2).id, "delete"),
    ]


def test_the_status_the_navigation_and_the_announcement_are_given_as_headers() -> None:
    response = update(
        greeting(),
        status_code=422,
        navigate=Redirect(url="/done"),
        changed="tasks",
    )

    assert response.status_code == 422
    assert response.headers["HX-Redirect"] == "/done"
    assert response.headers["HX-Trigger"] == "tasks:changed"
    assert response.headers["HX-Reswap"] == "none"


# -- update: the page of a handler


async def _task_page(request: Request) -> Response:
    return Response("task")


async def _tasks_page(request: Request) -> Response:
    return Response("tasks")


async def _submitted(request: Request) -> Response:
    return Response("submitted")


async def _unrouted(request: Request) -> Response:
    return Response("unrouted")


_PAGES = (
    Route("/tasks", _tasks_page),
    Route("/tasks/{task_id:int}", _task_page),
    Route("/submitted", _submitted, methods=["POST"]),
)


def _refused(answer: Callable[[], Response], /) -> Callable[[Request], Response]:
    def handler(request: Request) -> Response:
        try:
            return answer()

        except MarkupError as error:
            return Response(f"ERROR {error}", status_code=500)

    return handler


async def _answer(
    app: ASGIApp, target: str, /, *, root_path: str = ""
) -> tuple[int, Mapping[str, str], bytes]:
    # the answer to a POST, without the id of its trace, which is new for every request
    status, headers, body = await call(app, "POST", target, root_path=root_path)
    return status, {name: value for name, value in headers.items() if name != "trace-id"}, body


@pytest.mark.asyncio
async def test_a_handler_navigates_as_the_redirect_written_by_hand(serve: Serve) -> None:
    def by_handler(request: Request) -> Response:
        return update(greeting("saved"), navigate=_tasks_page, changed="tasks")

    def by_hand(request: Request) -> Response:
        return update(
            greeting("saved"), navigate=Redirect(url=address(_tasks_page)), changed="tasks"
        )

    routes = [
        *_PAGES,
        Route("/handler", by_handler, methods=["POST"]),
        Route("/hand", by_hand, methods=["POST"]),
    ]
    app = await serve([Mount("/m", routes=routes)])
    handled = await _answer(app, "/ext/m/handler", root_path="/ext")
    written = await _answer(app, "/ext/m/hand", root_path="/ext")

    assert handled[1]["hx-redirect"] == "/ext/m/tasks"
    assert handled == written


@pytest.mark.asyncio
async def test_an_endpoint_navigates_to_its_path_and_query(serve: Serve) -> None:
    target = Endpoint(_task_page, task_id=7, query={"tab": "history", "tag": ["a", "b"]})

    def by_endpoint(request: Request) -> Response:
        return update(navigate=target)

    def by_hand(request: Request) -> Response:
        return update(navigate=Redirect(url=address(target)))

    app = await serve(
        [
            *_PAGES,
            Route("/endpoint", by_endpoint, methods=["POST"]),
            Route("/hand", by_hand, methods=["POST"]),
        ]
    )
    status, headers, body = handled = await _answer(app, "/endpoint")

    assert status == 200
    assert body == b""
    assert headers["hx-redirect"] == "/tasks/7?tab=history&tag=a&tag=b"
    assert handled == await _answer(app, "/hand")


class _Settings(HTTPEndpoint):
    async def get(self, request: Request) -> Response:
        return Response("settings")


@pytest.mark.asyncio
async def test_a_class_based_endpoint_is_a_page_as_its_route_tells_no_methods(
    serve: Serve,
) -> None:
    def by_class(request: Request) -> Response:
        return update(navigate=_Settings)

    app = await serve([Route("/settings", _Settings), Route("/go", by_class, methods=["POST"])])
    status, headers, _ = await _answer(app, "/go")

    assert status == 200
    assert headers["hx-redirect"] == "/settings"


@pytest.mark.asyncio
async def test_a_route_which_takes_no_get_is_no_page_to_navigate_to(serve: Serve) -> None:
    answer = _refused(lambda: update(navigate=_submitted))
    app = await serve([*_PAGES, Route("/go", answer)])
    status, _, body = await call(app, "GET", "/go")

    assert status == 500
    assert body.decode() == (
        "ERROR tests.test_placement._submitted is no page to navigate to: "
        "The route '/submitted' takes post, not 'get'"
    )


@pytest.mark.asyncio
async def test_a_handler_without_a_route_is_refused_when_update_is_called(serve: Serve) -> None:
    unrouted = _refused(lambda: update(navigate=_unrouted))
    unmatched = _refused(lambda: update(navigate=Endpoint(_task_page, task_id="x")))
    app = await serve([*_PAGES, Route("/unrouted", unrouted), Route("/unmatched", unmatched)])
    _, _, missing = await call(app, "GET", "/unrouted")
    _, _, wrong = await call(app, "GET", "/unmatched")

    assert missing.decode().startswith(
        "ERROR tests.test_placement._unrouted is not the handler of any route of the application"
    )
    assert "cannot take 'x' as the path parameter 'task_id'" in wrong.decode()


def test_a_handler_is_not_resolved_outside_a_request() -> None:
    with pytest.raises(MarkupError, match="outside a request"):
        update(navigate=_tasks_page)


@pytest.mark.parametrize(
    "bad",
    ["tasks changed", "", "a,b"],
)
def test_a_key_which_is_no_event_name_is_refused(bad: str) -> None:
    with pytest.raises(MarkupError):
        update(greeting(), changed=bad)


def test_nothing_to_change_is_refused() -> None:
    with pytest.raises(MarkupError, match="at least one"):
        update()


def test_an_element_without_an_id_is_refused_with_what_to_do() -> None:
    with pytest.raises(MarkupError, match="has none: make it with a view, or give it an id"):
        update(htmx.p("no id"))


@pytest.mark.parametrize(
    "bad",
    ["a text", 3, None, htmx.fragment(htmx.p(id="a"), htmx.p(id="b")), htmx.comment("x")],
)
def test_what_is_no_element_is_refused(bad: Node) -> None:
    with pytest.raises(MarkupError, match="update takes elements with an id"):
        update(bad)


def test_an_id_a_selector_cannot_hold_is_refused() -> None:
    with pytest.raises(MarkupError, match="The id of an updated element"):
        update(htmx.div(id="a.b"))


def test_an_id_given_twice_is_refused() -> None:
    with pytest.raises(MarkupError, match=r"changes '.*' twice"):
        update(greeting(), greeting("again"))

    with pytest.raises(MarkupError, match=r"changes 'gone' twice"):
        update(htmx.div(id="gone"), Remove(target=Target(id="gone")))

    with pytest.raises(MarkupError, match="twice"):
        update(Remove(target=row.target(1)), Remove(target=row.target(1)))


# -- transitions


def _swaps(response: Response, /) -> Sequence[str]:
    return re.findall(r'hx-swap="([^"]+)"', _body(response))


def _every_change() -> Sequence[Node | Remove | Append | Prepend]:
    listed = Target(id="listed")
    return (
        greeting("hello"),
        Remove(target=row.target(2)),
        Append(target=listed, content=[htmx.li("3")]),
        Prepend(target=listed, content=[htmx.li("1")]),
    )


def test_a_transition_fades_every_kind_of_change_for_its_milliseconds() -> None:
    response = update(*_every_change(), ui.toast("Saved."), transition=0.2)

    assert _swaps(response) == [
        f"outerHTML {FADE}:200ms",
        f"delete {FADE}:200ms",
        f"beforeend {FADE}:200ms",
        f"afterbegin {FADE}:200ms",
    ]
    # the toast places itself and never fades
    assert _body(response).count(FADE) == 4
    assert FADE == "pvFade"


def test_a_transition_is_written_in_whole_milliseconds() -> None:
    assert _swaps(update(greeting(), transition=1.5)) == [f"outerHTML {FADE}:1500ms"]
    assert _swaps(update(greeting(), transition=0.0126)) == [f"outerHTML {FADE}:13ms"]
    # less than half of one is none
    assert _swaps(update(greeting(), transition=0.0004)) == ["outerHTML"]


@pytest.mark.parametrize("none", [None, 0, 0.0])
def test_no_transition_writes_nothing(none: float | None) -> None:
    assert _swaps(update(*_every_change(), transition=none)) == [
        "outerHTML",
        "delete",
        "beforeend",
        "afterbegin",
    ]


def test_by_default_an_answer_does_not_fade() -> None:
    assert FADE not in _body(update(*_every_change()))
    assert Motion().transition is None


@pytest.mark.parametrize("bad", [-0.1, -math.inf, math.inf, math.nan, True, False])
def test_a_transition_which_is_no_duration_is_refused(bad: float) -> None:
    with pytest.raises(MarkupError, match="finite number of seconds"):
        update(greeting(), transition=bad)

    with pytest.raises(ValidationError):
        Motion(transition=bad)


@pytest.mark.parametrize("long", [2147483.648, 1e308, sys.float_info.max])
def test_a_transition_longer_than_a_browser_timer_waits_is_refused(long: float) -> None:
    with pytest.raises(MarkupError, match="the longest a browser timer waits"):
        update(greeting(), transition=long)

    with pytest.raises(ValidationError):
        Motion(transition=long)


def test_the_longest_transition_is_what_a_browser_timer_waits() -> None:
    assert _swaps(update(greeting(), transition=2147483.647)) == [f"outerHTML {FADE}:2147483647ms"]
    assert Motion(transition=2147483.647).transition == 2147483.647


@pytest.mark.asyncio
async def test_the_motion_of_the_context_is_the_default_of_every_answer() -> None:
    async with ctx.scope("test", Motion(transition=0.25)):
        assert _swaps(update(*_every_change())) == [
            f"outerHTML {FADE}:250ms",
            f"delete {FADE}:250ms",
            f"beforeend {FADE}:250ms",
            f"afterbegin {FADE}:250ms",
        ]
        assert _swaps(update(greeting(), transition="default")) == [f"outerHTML {FADE}:250ms"]
        # an answer which names its own wins, either way
        assert _swaps(update(greeting(), transition=0.5)) == [f"outerHTML {FADE}:500ms"]
        assert _swaps(update(greeting(), transition=None)) == ["outerHTML"]
        assert _swaps(update(greeting(), transition=0)) == ["outerHTML"]

    async with ctx.scope("test", Motion(transition=0.5)):
        assert _swaps(update(greeting(), transition=0.1)) == [f"outerHTML {FADE}:100ms"]

    async with ctx.scope("test", Motion()):
        assert _swaps(update(greeting())) == ["outerHTML"]
        assert _swaps(update(greeting(), transition=0.1)) == [f"outerHTML {FADE}:100ms"]


@pytest.mark.asyncio
async def test_only_update_follows_the_motion_of_the_context() -> None:
    item = ui.chat_notice("Joined", id="joined")

    async def items() -> AsyncIterator[Node]:
        yield item
        yield item

    async with ctx.scope("test", Motion(transition=0.25)):
        response = event_stream_response(ui.chat_stream(items()))
        streamed = "".join(
            [
                chunk if isinstance(chunk, str) else bytes(chunk).decode()
                async for chunk in response.body_iterator
            ]
        )

    # the second time the item is morphed, which never fades
    assert 'hx-swap="outerMorph"' in streamed
    assert FADE not in streamed


def test_a_fade_is_a_modifier_of_the_swap_htmx_keeps() -> None:
    swap = htmx.swap("delete", swap_delay="1s", fade="200ms")

    assert swap.text() == f"delete swap:1s {FADE}:200ms"
    assert render(htmx.place("#gone", swap=swap)) == (
        f'<hx-partial hx-target="#gone" hx-swap="delete swap:1s {FADE}:200ms"></hx-partial>'
    )
    # text with the modifier is as good as a ``Swap``
    assert render(htmx.div(hx_swap=f"outerHTML {FADE}:2s")) == (
        f'<div hx-swap="outerHTML {FADE}:2s"></div>'
    )


@pytest.mark.parametrize("bad", ["soon", "-1ms", "1 s", "2h", ""])
def test_a_fade_which_is_no_time_is_refused(bad: str) -> None:
    with pytest.raises(MarkupError):
        htmx.swap("outerHTML", fade=bad)

    with pytest.raises(MarkupError):
        htmx.div(hx_swap=f"outerHTML {FADE}:{bad}")


def test_append_and_prepend_add_their_nodes_at_an_end_of_the_element_in_order() -> None:
    listed = Target(id="listed")
    body = _body(
        update(
            Append(target=listed, content=[htmx.li("3"), htmx.li("4")]),
            Prepend(target=listed, content=[htmx.li("1"), htmx.fragment(htmx.li("2"))]),
        )
    )

    assert body == (
        '<hx-partial hx-target="#listed" hx-swap="beforeend"><li>3</li><li>4</li></hx-partial>'
        '<hx-partial hx-target="#listed" hx-swap="afterbegin"><li>1</li><li>2</li></hx-partial>'
    )


def test_append_and_prepend_take_the_target_of_a_view_and_go_with_other_changes() -> None:
    response = update(
        pinned(),
        Append(target=greeting.target(), content=["text", row(5)]),
        ui.toast("Added."),
        changed="rows",
    )

    body = _body(response)
    targets = re.findall(r'hx-target="#([^"]+)" hx-swap="(\w+)"', body)
    # a view replaced and another one added to, in the order given
    assert targets == [("pinned", "outerHTML"), (greeting.target().id, "beforeend")]
    assert f"text{render(row(5))}</hx-partial>" in body
    assert response.headers["HX-Reswap"] == "none"
    assert response.headers["HX-Trigger"] == "rows:changed"
    assert "hx-swap-oob" in body


def test_append_to_a_view_adds_to_the_view_which_holds_the_rows() -> None:
    body = _body(update(Append(target=pinned.target(), content=[row(1), row(2)])))

    assert body == (
        '<hx-partial hx-target="#pinned" hx-swap="beforeend">'
        f"{render(row(1))}{render(row(2))}</hx-partial>"
    )


@pytest.mark.parametrize("change", [Append, Prepend])
@pytest.mark.parametrize(
    "content",
    [[], [""], ["  "], [htmx.fragment()], [htmx.fragment(""), None]],
    ids=["none", "empty-text", "blank-text", "empty-fragment", "nothing-nested"],
)
def test_content_which_renders_nothing_is_refused_when_made(
    change: type[Append] | type[Prepend], content: Sequence[Node]
) -> None:
    with pytest.raises(ValidationError, match="renders nothing"):
        change(target=Target(id="listed"), content=content)


@pytest.mark.parametrize(
    "content",
    [
        [ui.toast("Added.")],
        [htmx.li(ui.toast("Added."))],
        [htmx.fragment(htmx.li("x"), ui.toast("Added."))],
    ],
    ids=["top", "nested", "fragment"],
)
@pytest.mark.parametrize("change", [Append, Prepend])
def test_a_toast_in_the_content_of_an_addition_is_refused(
    change: type[Append] | type[Prepend], content: Sequence[Node]
) -> None:
    with pytest.raises(MarkupError, match="out of band"):
        update(change(target=Target(id="listed"), content=content))


def test_an_id_is_added_to_once_at_each_end() -> None:
    listed = Target(id="listed")
    with pytest.raises(
        MarkupError, match=r"changes 'listed' twice: give all the nodes to one Append"
    ):
        update(Append(target=listed, content=["a"]), Append(target=listed, content=["b"]))

    with pytest.raises(
        MarkupError, match=r"changes 'listed' twice: give all the nodes to one Prepend"
    ):
        update(Prepend(target=listed, content=["a"]), Prepend(target=listed, content=["b"]))


@pytest.mark.parametrize(
    "changes",
    [
        lambda: (htmx.ul(id="listed"), Append(target=Target(id="listed"), content=["a"])),
        lambda: (Append(target=Target(id="listed"), content=["a"]), htmx.ul(id="listed")),
        lambda: (Prepend(target=Target(id="listed"), content=["a"]), htmx.ul(id="listed")),
        lambda: (
            Remove(target=Target(id="listed")),
            Prepend(target=Target(id="listed"), content=["a"]),
        ),
        lambda: (
            Append(target=Target(id="listed"), content=["a"]),
            Prepend(target=Target(id="listed"), content=["b"]),
            Remove(target=Target(id="listed")),
        ),
    ],
    ids=["replace-append", "append-replace", "prepend-replace", "remove-prepend", "both-remove"],
)
def test_an_id_replaced_or_removed_is_not_added_to_in_the_same_answer(
    changes: Callable[[], Sequence[Node | Remove | Append | Prepend]],
) -> None:
    with pytest.raises(MarkupError, match=r"replaces, removes, .* 'listed' and adds to it"):
        update(*changes())


# -- dialogs


_EDITOR = Target(id="editor")


@view(name="editor")
def editor(*content: Child) -> Node:
    return ui.dialog(*content, id=editor.target(), title="Edit")


def _confirm(identifier: str) -> Node:
    action = Action(endpoint="t", method="post")
    return ui.confirm_dialog(id=identifier, title="T", message="M", action=action)


@pytest.mark.parametrize(
    "dialog",
    [
        lambda: ui.dialog("x", id=_EDITOR, title="T"),
        lambda: ui.sheet("x", id=_EDITOR, title="T", side="start"),
        lambda: _confirm("editor"),
        lambda: editor("x"),
    ],
    ids=["dialog", "sheet", "confirm", "view"],
)
def test_an_opened_dialog_is_placed_marked_at_the_end_of_the_body(
    dialog: Callable[[], Node],
) -> None:
    written = render(dialog())
    response = update(Open(dialog=dialog()), transition=0.2)
    body = _body(response)

    # its own fade: the one of the answer is not written
    opening = '<hx-partial hx-target="body" hx-swap="beforeend"><dialog '
    assert body.startswith(opening)
    # the dialog as it is, but for the mark
    assert body.count(f' data-{DIALOG_OPENED}=""') == 1
    unmarked = body.replace(f' data-{DIALOG_OPENED}=""', "")
    assert unmarked == f'<hx-partial hx-target="body" hx-swap="beforeend">{written}</hx-partial>'
    assert response.headers["HX-Reswap"] == "none"
    assert "HX-Trigger" not in response.headers


@pytest.mark.parametrize(
    "content",
    [
        lambda: ui.section("x", id="editor", title="T"),
        lambda: htmx.dialog("x"),
        lambda: htmx.fragment(ui.dialog("x", id="editor", title="T")),
        lambda: "text",
        lambda: ui.toast("Saved."),
    ],
    ids=["element", "no-id", "fragment", "text", "toast"],
)
def test_only_a_dialog_with_an_id_is_opened(content: Callable[[], Node]) -> None:
    with pytest.raises(ValidationError, match="Open takes a dialog with an id"):
        Open(dialog=content())


def test_a_dialog_which_is_open_already_is_not_opened() -> None:
    with pytest.raises(ValidationError, match="remove its open attribute"):
        Open(dialog=htmx.dialog("x", id="editor", open=True))

    Open(dialog=htmx.dialog("x", id="editor", open=False))


def test_an_opened_dialog_with_an_id_no_selector_holds_is_refused() -> None:
    with pytest.raises(MarkupError, match="The id of an opened dialog"):
        update(Open(dialog=htmx.dialog("x", id="a.b")))


def test_a_toast_in_an_opened_dialog_is_refused() -> None:
    with pytest.raises(MarkupError, match=r"in the dialog 'editor': pass it to update"):
        update(Open(dialog=editor(ui.toast("Saved."))))


def test_a_close_is_an_event_and_an_answer_by_itself() -> None:
    response = update(Close(target=_EDITOR))

    assert _body(response) == ""
    assert response.headers["HX-Reswap"] == "none"
    assert json.loads(response.headers["HX-Trigger"]) == {
        DIALOG_CLOSE: {DIALOG_CLOSE_IDS: ["editor"]}
    }


def test_closes_go_with_every_other_change_in_the_one_header() -> None:
    response = update(
        greeting("saved"),
        Close(target=_EDITOR),
        ui.toast("Saved."),
        Close(target=Target(id="other")),
        Open(dialog=ui.dialog("x", id="next", title="Next")),
        changed="tasks",
        navigate=Download(endpoint="/file"),
    )

    # the dialogs close before what listens to the change asks for its content
    assert list(json.loads(response.headers["HX-Trigger"]).items()) == [
        (DIALOG_CLOSE, {DIALOG_CLOSE_IDS: ["editor", "other"]}),
        ("tasks:changed", {}),
        (DOWNLOAD, {DOWNLOAD_URL: "/file", DOWNLOAD_FOREIGN: False}),
    ]
    assert _swaps(response) == ["outerHTML", "beforeend"]


@pytest.mark.parametrize(
    "changes",
    [
        lambda: (Open(dialog=editor()), Open(dialog=editor())),
        lambda: (Close(target=_EDITOR), Close(target=_EDITOR)),
        lambda: (Open(dialog=editor()), Close(target=_EDITOR)),
        lambda: (Close(target=_EDITOR), Open(dialog=editor())),
        lambda: (editor(), Open(dialog=editor())),
        lambda: (Close(target=_EDITOR), Remove(target=_EDITOR)),
        lambda: (Open(dialog=editor()), Append(target=_EDITOR, content=["a"])),
        lambda: (Prepend(target=_EDITOR, content=["a"]), Close(target=_EDITOR)),
    ],
    ids=[
        "open-open",
        "close-close",
        "open-close",
        "close-open",
        "replace-open",
        "close-remove",
        "open-append",
        "prepend-close",
    ],
)
def test_a_dialog_opened_or_closed_has_no_other_change_in_the_answer(
    changes: Callable[[], Sequence[Node | Remove | Append | Prepend | Open | Close]],
) -> None:
    with pytest.raises(MarkupError, match=r"changes 'editor' twice|opens or closes 'editor'"):
        update(*changes())


# -- view ids


def test_the_id_is_the_name_of_the_function_and_a_hash_of_where_it_is() -> None:
    assert re.fullmatch(r"greeting-[0-9a-f]{6}", greeting.target().id)
    assert re.fullmatch(r"row-[0-9a-f]{6}-7", row.target(7).id)
    assert greeting.target().id == greeting.target().id
    assert f'id="{greeting.target().id}"' in render(greeting())


def test_the_hash_tells_two_functions_of_one_name_apart() -> None:
    @view()
    def greeting() -> Node:
        return htmx.p()

    assert greeting.target().id != globals()["greeting"].target().id


def test_view_written_bare_is_view_called_without_a_name() -> None:
    def note() -> Node:
        return ui.section(ui.text("note"), title="Note")

    bare = view(note)
    called = view()(note)

    assert isinstance(bare, View)
    assert bare.target() == called.target()
    assert render(bare()) == render(called())
    assert f'aria-labelledby="{bare.target().id}-title"' in render(bare())


def test_a_name_is_the_id_as_it_is() -> None:
    assert pinned.target().id == "pinned"
    assert render(pinned()) == '<p id="pinned">pinned</p>'


def test_an_underscore_and_digits_in_the_name_of_the_function_stay_valid_ids() -> None:
    @view()
    def _1st_row_() -> Node:
        return htmx.p()

    assert re.fullmatch(r"view-1st-row-[0-9a-f]{6}", _1st_row_.target().id)


@pytest.mark.parametrize("bad", ["1a", "a.b", "a b", ""])
def test_a_name_which_is_no_id_is_refused_when_decorating(bad: str) -> None:
    with pytest.raises(MarkupError):
        view(name=bad)(_paragraph)


def test_a_number_or_a_short_id_text_is_written_into_the_id_as_it_is() -> None:
    base = row.target(0).id.removesuffix("-0")
    assert row.target(12).id == f"{base}-12"
    assert row.target(-3).id == f"{base}--3"
    assert tile.target("a").id.startswith("-tile-"[1:])

    @view()
    def _named(name: str) -> Node:
        return htmx.p(name)

    named = _named.keyed(lambda name: name)

    prefix = named.target("ada_1-x").id.removesuffix("-ada_1-x")
    assert named.target("ada_1-x").id == f"{prefix}-ada_1-x"


@pytest.mark.parametrize("key", ["two words", "a" * 33, "", "ü", ("a b", 1), (1, "x y")])
def test_a_text_which_is_no_id_is_a_short_hash_which_is_the_same_every_time(key: Hashable) -> None:
    @view()
    def _keyed(key: Hashable) -> Node:
        return htmx.p()

    keyed = _keyed.keyed(lambda key: key)

    identifier = keyed.target(key).id
    assert re.search(r"-[0-9a-f]{10}", identifier)
    assert keyed.target(key).id == identifier
    assert keyed.target("other").id != identifier


@pytest.mark.parametrize(
    "key", [True, 1.5, None, frozenset({1}), object(), (), (1, 1.5), ((1,), 2)]
)
def test_a_key_without_a_canonical_text_is_refused(key: Hashable) -> None:
    with pytest.raises(MarkupError, match="The key of a view is a number, a text or a tuple"):
        row.target(key)


def test_a_tuple_key_joins_its_parts_with_a_dash() -> None:
    base = row.target(0).id.removesuffix("-0")
    assert row.target((3, "ada")).id == f"{base}-3-ada"


def test_the_id_of_every_kind_of_key_is_the_same_in_every_process() -> None:
    code = (
        "from paive import view\n"
        "from paive.markup import htmx\n"
        "@view()\n"
        "def f(key):\n    return htmx.p()\n"
        "r = f.keyed(lambda key: key)\n"
        "print([r.target(k).id for k in (7, -1, 'ada', 'two words', '', ('a', 3), ('x y', 'z'))])"
    )
    answers = {
        subprocess.run(
            [sys.executable, "-c", code],
            capture_output=True,
            check=True,
            text=True,
            env={**os.environ, "PYTHONHASHSEED": seed},
        ).stdout
        for seed in ("0", "1", "12345")
    }
    assert len(answers) == 1


def test_the_key_is_made_of_the_arguments_of_the_call() -> None:
    assert f'id="{row.target(5).id}"' in render(row(5))
    # the key comes from the first argument, whatever else is given - by keyword as well
    assert f'id="{tile.target("x").id}"' in render(tile("x", 2))
    assert f'id="{tile.target("x").id}"' in render(tile("x", size=3))
    assert f'id="{tile.target("x").id}"' in render(tile(label="x"))


def test_a_keyed_view_is_called_with_its_first_argument() -> None:
    with pytest.raises(MarkupError, match="called with its first argument"):
        tile()  # pyright: ignore[reportCallIssue]


def test_a_view_without_a_first_positional_parameter_cannot_be_keyed() -> None:
    @view()
    def alone() -> Node:
        return htmx.p()

    @view()
    def only_keywords(*, label: str) -> Node:
        return htmx.p(label)

    with pytest.raises(MarkupError, match="nothing to key it by"):
        alone.keyed(lambda x: x)  # pyright: ignore[reportAttributeAccessIssue, reportUnknownLambdaType, reportUnknownMemberType]

    with pytest.raises(MarkupError, match="nothing to key it by"):
        only_keywords.keyed(lambda x: x)  # pyright: ignore[reportAttributeAccessIssue, reportUnknownLambdaType, reportUnknownMemberType]


def test_a_keyed_view_of_a_pinned_view_has_the_name_as_its_base() -> None:
    @view(name="pinned-row")
    def _pinned_row(number: int) -> Node:
        return htmx.li(str(number))

    pinned_row = _pinned_row.keyed(lambda number: number)
    assert pinned_row.target(3).id == "pinned-row-3"
    assert render(pinned_row(3)) == '<li id="pinned-row-3">3</li>'
    assert _pinned_row.target().id == "pinned-row"


def test_a_view_is_made_by_view_and_keyed_only() -> None:
    from paive import KeyedView, View

    with pytest.raises(TypeError):
        View(_paragraph, None)  # pyright: ignore[reportCallIssue]

    with pytest.raises(MarkupError, match="not by its class"):
        View(_paragraph, None, made=object())  # pyright: ignore[reportArgumentType]

    with pytest.raises(MarkupError, match="not by its class"):
        KeyedView(_paragraph, "x", str, made=object())  # pyright: ignore[reportArgumentType]


def test_one_view_twice_in_a_page_needs_distinct_keys() -> None:
    with pytest.raises(MarkupError, match="Duplicate id"):
        render(htmx.div(greeting(), greeting()))

    with pytest.raises(MarkupError, match="Duplicate id"):
        render(htmx.ul(row(1), row(1)))

    assert render(htmx.ul(row(1), row(2))).count("<li") == 2


def test_a_view_owns_the_id_of_its_element() -> None:
    @view()
    def taken() -> Node:
        return htmx.p(id="mine")

    with pytest.raises(MarkupError, match="takes its id from the view"):
        taken()


@pytest.mark.parametrize("written", ["text", 1, None, htmx.fragment(htmx.p())])
def test_a_view_writes_one_element(written: Node) -> None:
    @view()
    def wrong() -> Node:
        return written

    with pytest.raises(MarkupError, match="A view writes one element"):
        wrong()


def test_the_attributes_and_the_children_of_the_element_stay() -> None:
    @view()
    def card(*content: Child) -> Node:
        return htmx.div(*content, class_="card", title="x")

    assert render(card("a", htmx.b("b"))) == (
        f'<div class="card" title="x" id="{card.target().id}">a<b>b</b></div>'
    )


# -- the busy hint


def test_an_action_names_the_element_to_mark_busy() -> None:
    action = Action(endpoint="/go", method="post", busy=Target(id="region"))

    assert action.attributes()["data"] == {"busy": "region"}
    assert 'data-busy="region"' in render(ui.button("Go", action))
    assert 'data-busy="region"' in render(ui.icon_button("refresh", "Go", action))


def test_an_action_without_a_hint_writes_none() -> None:
    action = Action(endpoint="/go", method="post")

    assert "data" not in action.attributes()
    assert "data-busy" not in render(ui.button("Go", action))


def test_the_data_of_a_control_and_the_hint_of_its_action_are_both_written() -> None:
    action = Action(endpoint="/go", method="post", busy=Target(id="region"))

    written = render(ui.button("Go", action, data={"kind": "x"}))
    assert 'data-kind="x"' in written
    assert 'data-busy="region"' in written
    assert 'data-kind="x"' in render(
        ui.button("Go", Action(endpoint="/go", method="post"), data={"kind": "x"})
    )


def test_the_hint_is_a_target_like_any_other() -> None:
    with pytest.raises(ValidationError, match="busy"):
        Action(endpoint="/go", method="post", busy="region")  # pyright: ignore[reportArgumentType]


# -- the id of a row


def test_a_row_of_a_table_may_have_an_id_which_an_answer_names() -> None:
    from paive.components import Row

    row_id = Target(id="task-3-row")
    written = render(
        ui.table(["A"], [Row(cells=["x"], id=row_id), Row(cells=["y"], id="plain")], label="T")
    )

    assert '<tr id="task-3-row">' in written
    assert '<tr id="plain">' in written
    assert _body(update(Remove(target=row_id))).startswith('<hx-partial hx-target="#task-3-row"')
    assert "<tr>" in render(ui.table(["A"], [Row(cells=["z"])], label="T"))


@pytest.mark.parametrize("bad", ["1a", "a.b", "a b", ""])
def test_the_id_of_a_row_follows_the_one_rule_of_ids(bad: str) -> None:
    from paive.components import Row

    with pytest.raises(ValidationError, match="row id"):
        Row(cells=["x"], id=bad)


# -- a component as the root of a view takes the id whole


calls: MutableSequence[int] = []


@view()
def titled(*content: Child) -> Node:
    calls.append(1)
    return ui.section(*content, title="Greeting")


@view()
def _titled_row(number: int) -> Node:
    return ui.section(f"row {number}", title=f"Row {number}")


titled_row = _titled_row.keyed(lambda number: number)


def test_a_component_root_is_made_with_the_id_so_what_it_derives_from_it_is_right() -> None:
    written = render(titled("hello"))
    explicit = render(ui.section("hello", title="Greeting", id=titled.target()))

    assert written == explicit
    assert f'id="{titled.target().id}-title"' in written
    assert f'aria-labelledby="{titled.target().id}-title"' in written


def test_the_function_of_a_view_runs_once_for_a_call() -> None:
    calls.clear()
    titled("x")
    assert len(calls) == 1


def test_a_keyed_view_with_a_component_root_is_made_with_its_keyed_id() -> None:
    assert render(titled_row(4)) == render(
        ui.section("row 4", title="Row 4", id=titled_row.target(4))
    )


def test_components_inside_the_root_are_not_touched() -> None:
    @view()
    def panel() -> Node:
        return ui.card(
            ui.button("Go", Action(endpoint="/go", method="post")),
            ui.section("inner", title="Inner"),
            ui.field("Name", name="name"),
            title="Panel",
        )

    explicit = ui.card(
        ui.button("Go", Action(endpoint="/go", method="post")),
        ui.section("inner", title="Inner"),
        ui.field("Name", name="name"),
        title="Panel",
        id=panel.target(),
    )
    assert render(panel()) == render(explicit)


def test_a_component_which_must_have_an_id_is_given_the_one_of_its_view() -> None:
    @view()
    def region() -> Node:
        return ui.region("x", id=region.target(), live="off")

    assert render(region()) == f'<div id="{region.target().id}">x</div>'


def test_a_view_in_a_view_keeps_the_id_of_each() -> None:
    @view()
    def outer() -> Node:
        return ui.section(titled("a"), title="Outer")

    written = render(outer())
    assert f'id="{outer.target().id}"' in written
    assert f'id="{titled.target().id}"' in written
    assert written == render(ui.section(titled("a"), title="Outer", id=outer.target()))


def test_a_root_which_is_no_component_has_the_id_set() -> None:
    @view()
    def plain() -> Node:
        return htmx.div(ui.section("x", title="T"), ui.text("t"))

    assert f'<div id="{plain.target().id}">' in render(plain())


def test_a_component_given_a_generator_cannot_be_made_again_and_has_the_id_set() -> None:
    # a child is never a generator, but a typed sequence of another argument may be given one
    @view()
    def chart() -> Node:
        return ui.bar_chart(
            "T",
            data=(Datum(label=label, value=1) for label in ("alpha", "beta")),  # pyright: ignore[reportArgumentType]
        )

    written = render(chart())
    assert f'id="{chart.target().id}"' in written
    assert "alpha" in written
    assert "beta" in written


def test_a_root_with_another_id_is_refused_even_for_a_component() -> None:
    @view()
    def other() -> Node:
        return ui.section("x", title="T", id="mine")

    with pytest.raises(MarkupError, match="takes its id from the view"):
        other()


def test_every_component_with_an_optional_id_adopts_the_id_of_its_view() -> None:
    import inspect

    adopting = [
        name
        for name in vars(ui)
        if not name.startswith("_")
        and (parameter := inspect.signature(getattr(ui, name)).parameters.get("id")) is not None
        and parameter.default is None
    ]

    assert len(adopting) > 40
    assert [name for name in adopting if not hasattr(getattr(ui, name), "__wrapped__")] == []


# -- what can be the root of a view


CONTROLS = frozenset(
    "chat_composer checkbox checkbox_group checkbox_set combobox date_field datetime_field "
    "drop_zone field file_field filter_button json_editor markdown_editor month_field multi_select "
    "number_field password_field radio_group select slider switch text_area time_field value_list "
    "week_field".split()
)


def _optional_id_components() -> Sequence[str]:
    return [
        name
        for name in vars(ui)
        if not name.startswith("_") and hasattr(getattr(ui, name), "__wrapped__")
    ]


def test_every_component_which_marks_a_view_root_is_tried_here() -> None:
    assert set(_optional_id_components()) == set(ROOTS)
    assert CONTROLS <= set(ROOTS)


@pytest.mark.parametrize("name", sorted(set(ROOTS) - CONTROLS - {"logo"}))
def test_the_root_element_of_a_component_carries_the_id_of_its_view(name: str) -> None:
    @view(name="probe-view")
    def probe() -> Node:
        return ROOTS[name]()

    assert probe().parts()[1]["id"] == "probe-view"


@pytest.mark.parametrize("name", sorted(CONTROLS))
def test_a_component_whose_id_names_its_control_cannot_be_the_root(name: str) -> None:
    @view(name="probe-view")
    def probe() -> Node:
        return ROOTS[name]()

    with pytest.raises(MarkupError, match=rf"ui\.{name} cannot be the root of a view"):
        probe()


def test_a_control_inside_a_container_is_fine() -> None:
    @view()
    def form_part() -> Node:
        return ui.vstack(ui.field("Name", name="name"))

    assert f'id="{form_part.target().id}"' in render(form_part())


def test_a_component_which_writes_no_single_element_is_refused() -> None:
    @view()
    def mark() -> Node:
        return ui.logo()

    with pytest.raises(MarkupError, match="A view writes one element"):
        mark()


@pytest.mark.parametrize(
    "stack",
    [
        lambda: ui.vstack([htmx.p("a"), (htmx.p(str(n)) for n in range(2))]),
        lambda: ui.vstack((htmx.p("a"), iter([htmx.p("b"), htmx.p("c")]))),
        lambda: ui.vstack(htmx.p("a"), [[htmx.p("b"), iter([htmx.p("c")])]]),
    ],
)
def test_a_one_shot_iterator_at_any_depth_of_the_children_is_refused(
    stack: Callable[[], Node],
) -> None:
    @view()
    def holder() -> Node:
        return stack()

    with pytest.raises(MarkupError, match="is not a valid child"):
        holder()


def test_an_element_placed_out_of_band_inside_a_changed_element_is_refused() -> None:
    @view()
    def holder() -> Node:
        return htmx.div(ui.toast("x"))

    with pytest.raises(MarkupError, match="pass it to update as a change of its own"):
        update(holder())

    update(htmx.div(htmx.p("x"), id="ok"), ui.toast("x"))


def test_the_hint_is_what_the_client_script_reads() -> None:
    assert f'data-{BUSY}="region"' in render(
        ui.button("Go", Action(endpoint="/go", method="post", busy=Target(id="region")))
    )
