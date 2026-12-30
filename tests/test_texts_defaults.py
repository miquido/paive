import json
import re
from collections.abc import AsyncIterator, Mapping, MutableMapping, Sequence
from datetime import date, datetime, time
from enum import Enum
from pathlib import Path
from typing import Annotated
from uuid import UUID

import pytest
import pytest_asyncio
from haiway import State, ctx
from starlette.applications import Starlette

from examples.showcase import data, pages
from examples.showcase.app import create_app
from paive import Bounds, FieldMessage, Formats, Length, bind_form, error_response, ui
from paive.components import (
    Action,
    BulkAction,
    ChatApproval,
    ChatAttachment,
    ChatAttachments,
    ChatPending,
    Crumb,
    Datum,
    GraphLink,
    GraphNode,
    LazyTab,
    Paging,
    Row,
    Selection,
    Series,
    Tab,
    Target,
    WaterfallRunning,
    WaterfallSpan,
)
from paive.markup import render
from paive.pages import no_script_notice
from tests._asgi import call, request_of
from tests.test_examples import VALID, multipart_of

BASELINE = Path(__file__).with_name("texts_baseline.json")


class Named(State):
    name: str


TARGETS: Sequence[str] = (
    "/",
    "/tasks",
    "/tasks?status=open&sort=priority&order=descending&page=2",
    "/tasks/list?q=fix&priority=high&assignee=Ada+Lovelace",
    "/tasks/list?q=nothing-matches",
    "/tasks/new",
    "/tasks/1",
    "/tasks/1/edit",
    "/tasks/1/details",
    "/tasks/1/history",
    "/tasks/1/title",
    "/tasks/1/title/edit",
    "/tasks/9999",
    "/search?find=release",
    "/search?find=zzzz",
    "/search",
    "/activity",
    "/activity/more?after=10",
    "/flow",
    "/chat",
    "/lab",
    "/lab/handbook/colour",
    "/guarded",
    "/tasks/suggest-title",
    "/tasks/assignees?query=lin",
    "/tasks/assignees?query=zzzz",
    "/lab/view?view=grid",
    "/lab/view",
)

# the moment a page was made at is not part of what it says
MOMENT = re.compile(r"<time datetime=\"[^\"]*\">[^<]*</time>")
# nor is the day it was made on, which a calendar marks as today
TODAY = re.compile(r"(?<=data-calendar-today=\")[^\"]*")
# the key of the refund step of the chat page, new on each page shown
REFUND = re.compile(r"(?<=refund[-/]page-)[0-9a-f]{12}")

# nor is the version in the address of the stylesheet and the script, new with any change of theirs
ASSET = re.compile(r"(?:(?<=/assets/paive\.css\?v=)|(?<=/assets/paive\.js\?v=))[0-9a-f]{12}")

FORM = {"content-type": "application/x-www-form-urlencoded"}


class Colour(Enum):
    RED = "red"
    BLUE = "blue"


class Probe(State):
    name: str
    number: int
    ratio: float
    day: date
    moment: datetime
    clock: time
    identity: UUID
    colour: Colour
    other: Colour


class Limited(State):
    short: Annotated[str, Length(min=3, max=5)]
    count: Annotated[int, Bounds(min=1, max=9)]
    day: Annotated[date, Bounds(min=date(2026, 1, 1), max=date(2026, 12, 31))]


class Hinted(State):
    fewest: Annotated[str, Length(min=2)]
    most: Annotated[str, Length(max=9)]
    between: Annotated[str, Length(min=2, max=9)]
    exact: Annotated[str, Length(min=4, max=4)]
    low: Annotated[int, Bounds(min=1)]
    high: Annotated[int, Bounds(max=9)]
    span: Annotated[int, Bounds(min=1, max=9)]
    start: Annotated[date, Bounds(min=date(2026, 1, 1))]
    end: Annotated[date, Bounds(max=date(2026, 12, 31))]
    hours: Annotated[time, Bounds(min=time(8), max=time(18))]


def selections() -> Mapping[str, str]:
    """What the components of the selection of a table write with every default text of theirs."""
    selection = Selection(form=Target(id="bar"))
    rows = [Row(cells=["x"], key="x")]
    action = BulkAction(label="Go", action=Action(endpoint="/t", method="post"))
    return {
        "table selection": render(ui.table(["a"], rows, label="T", selection=selection)),
        "table_rows selection": render(ui.table_rows(["a"], rows, selection=selection)),
        "bulk_actions": render(ui.bulk_actions(action, selection=selection)),
    }


def choices() -> Mapping[str, str]:
    """What the controls which are searched by typing write with every default text of theirs."""
    return {
        "combobox": render(ui.combobox("C", name="c", options=["a"])),
        "multi_select": render(ui.multi_select("M", name="m", options=["a"])),
        "suggested empty": render(ui.suggested()),
        "filter_button": render(ui.filter_button("F", name="f", options=["a"], value="a")),
        "drop_zone": render(ui.drop_zone("D", name="d")),
        "checkbox_group required": render(
            ui.checkbox_group("G", name="g", options=["a"], required=True)
        ),
        "password_field": render(ui.password_field("P", name="p")),
        "date_field calendar": TODAY.sub(
            "<today>", render(ui.date_field("F", name="f", picker="calendar"))
        ),
        "value_list required": render(ui.value_list("V", name="v", values=["a"], required=True)),
        "model_form": render(ui.model_form(Named, endpoint="/m", labels={"name": "Name"})),
    }


def graphs() -> Mapping[str, str]:
    """What a graph says of its links, with and without a label."""
    graph = ui.graph(
        GraphNode(key="a", label="A"),
        GraphNode(key="b", label="B"),
        links=[GraphLink(start="a", end="b", label="L"), GraphLink(start="b", end="a")],
        label="G",
    )
    return {"graph": render(graph)}


def waterfalls() -> Mapping[str, str]:
    """What a waterfall says of a row, a running one, its tone and the rows it leaves out."""
    waterfall = ui.waterfall(
        WaterfallSpan(label="a", start=0, duration=1),
        WaterfallSpan(label="b", start=1, duration=1),
        label="W",
        max_spans=1,
    )
    toned = ui.waterfall(
        WaterfallSpan(label="a", start=0, duration=1, tone="success"),
        WaterfallSpan(label="b", start=1, duration=1, tone="warning"),
        WaterfallSpan(label="c", start=2, duration=1, tone="error"),
        label="W",
    )
    running = ui.waterfall(
        WaterfallSpan(label="a", start=0, duration=WaterfallRunning(elapsed=1)),
        label="W",
    )
    return {
        "waterfall": render(waterfall),
        "waterfall tones": render(toned),
        "waterfall running": render(running),
    }


def components() -> Mapping[str, str]:
    """What the components write with every default text of theirs."""
    written: MutableMapping[str, str] = {}
    written["table"] = render(ui.table(["a"], [], label="T"))
    written.update({**selections(), **choices(), **graphs(), **waterfalls()})
    written.update(
        {
            "code_block": render(ui.code_block("x", copy=True)),
            "copy_button": render(ui.copy_button(value="x")),
            "copy_value": render(ui.copy_value("x")),
        }
    )
    written["json_view more"] = render(ui.json_view([1, 2, 3, 4], max_items=1))
    written["json_view truncated"] = render(ui.json_view({"a": {"b": {"c": 1}}}, max_depth=1))
    written["editable"] = render(ui.editable("x", id="e", endpoint="/e"))
    written["edit_form"] = render(
        ui.edit_form(ui.text("x"), id="e", endpoint="/e", cancel_endpoint="/c"),
    )
    written["link external"] = render(ui.link("x", href="https://example.com", external=True))
    action = Action(endpoint="/t", method="post")
    sent = Action(endpoint="/t", method="post", target=Target(id="t"))
    written["tag removable"] = render(ui.tag("python", remove=action))
    written["tag removable node"] = render(ui.tag(ui.text("x", inline=True), remove=action))
    written["toast"] = render(ui.toast("x"))
    written["steps"] = render(ui.steps("A", "B", "C", current=2))
    old, new = "a\nb\nc\nd\ne\nf\ng\nh\n", "a\nB\nc\nd\ne\nf\ng\nh\ni\n"
    written["text_diff"] = render(ui.text_diff(old, new, context=1))
    written["text_diff removed"] = render(ui.text_diff("a\nb\nc\n", "a\nc\n"))
    written["text_diff same"] = render(ui.text_diff("a", "a"))
    written.update(
        {
            "chat_composer": render(ui.chat_composer(endpoint="/c", target="log")),
            "typing": render(ui.typing()),
            "chat_message pending": render(ui.chat_message("x", author="A", status=ChatPending())),
            "chat_step pending": render(ui.chat_step("x", status=ChatPending())),
            "chat_step approval": render(
                ui.chat_step(
                    "x",
                    status=ChatApproval(prompt="p", approve=action, reject=action),
                    id="step",
                )
            ),
            "chat_message retry": render(
                ui.chat_message("x", author="A", id="message", retry=action)
            ),
            "chat_composer attachments": render(
                ui.chat_composer(endpoint="/c", target="log", attachments=ChatAttachments())
            ),
            "chat_message attachments": render(
                ui.chat_message(
                    None,
                    author="A",
                    attachments=[
                        ChatAttachment(name="a.txt", size=7),
                        ChatAttachment(name="b.txt", size=1_550),
                        ChatAttachment(name="c.txt", size=2_000_000, endpoint="/c.txt"),
                    ],
                )
            ),
        }
    )
    written["dialog"] = render(ui.dialog("x", id="d", title="T"))
    written["sheet"] = render(ui.sheet("x", id="s", title="T"))
    written["confirm_dialog"] = render(
        ui.confirm_dialog(id="c", title="T", message="M", action=sent)
    )
    written["pagination"] = render(
        ui.pagination(
            Paging(total=50, per_page=10, number=2), endpoint="/p", target="t", param="page"
        )
    )
    written["tabs lazy"] = render(
        ui.tabs(
            Tab(key="a", label="A", content="x"),
            LazyTab(key="b", label="B", endpoint="/b"),
            label="L",
            id="tabs",
        )
    )
    written["breadcrumbs"] = render(
        ui.breadcrumbs(
            *[Crumb(label=f"L{index}", href="/") for index in range(4)],
            Crumb(label="Here"),
            id="crumbs",
        )
    )
    written["load_more"] = render(ui.load_more(endpoint="/m"))
    written["error_summary"] = render(ui.error_summary(FieldMessage(field="a", message="Wrong")))
    written["unsaved_status"] = render(ui.unsaved_status())
    written["loading"] = render(ui.loading())
    written["spinner"] = render(ui.spinner())
    written["skeleton"] = render(ui.skeleton())
    data_ = (Datum(label="a", value=1), Datum(label="b", value=3))
    series = (Series(name="x", values=(1, 2)), Series(name="y", values=(3, 4)))
    written["bar"] = render(ui.bar_chart("B", data=data_))
    written["bar one"] = render(ui.bar_chart("B", data=data_[:1]))
    written["bar empty"] = render(ui.bar_chart("B", data=[]))
    written["grouped"] = render(ui.grouped_bar_chart("G", labels=["p", "q"], series=series))
    written["grouped empty"] = render(ui.grouped_bar_chart("G", labels=[], series=[]))
    written["line"] = render(ui.line_chart("L", labels=["p", "q"], series=series))
    written["line empty"] = render(ui.line_chart("L", labels=[], series=[]))
    written["donut"] = render(ui.donut_chart("D", data=data_))
    written["donut empty"] = render(ui.donut_chart("D", data=[]))
    written["donut zeros"] = render(ui.donut_chart("D", data=[Datum(label="a", value=0)]))
    written.update(
        {
            "sparkline": render(ui.sparkline(1, 3, label="S")),
            "sparkline empty": render(ui.sparkline(label="S")),
        }
    )
    written["json_editor"] = render(ui.json_editor("J", name="j"))
    written["markdown_editor"] = render(
        ui.markdown_editor("M", name="m", preview_endpoint="/preview")
    )
    written["markdown table"] = render(ui.markdown("| a |\n|---|\n| 1 |"))
    written["no_script_notice"] = render(no_script_notice())
    return written


def errors() -> Mapping[str, str]:
    """The answers to failed requests, as a page and as a toast, with every default text."""
    written: MutableMapping[str, str] = {}
    for kind, headers in (("page", {}), ("toast", {"hx-request": "true"})):
        request = request_of(headers=headers)
        for status in (403, 404, 405, 413, 418, 500):
            written[f"error {kind} {status}"] = bytes(error_response(request, status).body).decode()

    return written


def bound() -> Mapping[str, str]:
    """The messages of a form which is bound with what its fields refuse, by default."""
    values: Mapping[str, str] = {
        "number": "x",
        "ratio": "x",
        "day": "x",
        "moment": "x",
        "clock": "x",
        "identity": "x",
        "colour": "green",
    }
    result = bind_form(Probe, values)
    written = {} if isinstance(result, Probe) else dict(result.fields)
    for name, sent in (
        ("below", {"short": "a", "count": "0", "day": "2025-12-31"}),
        ("above", {"short": "abcdefg", "count": "10", "day": "2027-01-01"}),
    ):
        limited = bind_form(Limited, sent)
        if not isinstance(limited, Limited):
            written.update({f"{name} {key}": text for key, text in limited.fields.items()})

    for name, sent in (("no date", {"moment-time": "8:05"}), ("no time", {"moment-date": "x"})):
        half = bind_form(Probe, sent)
        if not isinstance(half, Probe):
            written[f"{name} moment"] = half.fields["moment"]

    return written


def hinted() -> Mapping[str, str]:
    """The controls of a form from a ``State``, with the default hint of every kind of limit."""
    fields = ui.fields_of(Hinted, labels={name: name for name in Hinted.__annotations__})
    return {f"hint {name}": render(node) for name, node in fields.items()}


async def bound_in_a_zone() -> Mapping[str, str]:
    """The messages of a moment which the clocks of a time zone show twice, and never."""
    written: MutableMapping[str, str] = {}
    async with ctx.scope("zone", Formats(time_zone="Europe/Warsaw")):
        for name, text in (("twice", "2026-10-25T02:30"), ("never", "2026-03-29T02:30")):
            result = bind_form(Probe, {"moment": text})
            if not isinstance(result, Probe):
                written[f"moment {name}"] = result.fields["moment"]

    return written


async def pages_of(app: Starlette) -> Mapping[str, str]:
    """Every page and fragment of the showcase, and the answers to the forms it refuses."""
    written: MutableMapping[str, str] = {}
    async with app.router.lifespan_context(app):
        for target in TARGETS:
            status, _, content = await call(app, "GET", target)
            shown = REFUND.sub("<key>", MOMENT.sub("<time>", content.decode()))
            shown = TODAY.sub("<today>", shown)
            written[f"GET {target}"] = f"{status} {shown}"

        headers, body = multipart_of({**VALID, "title": " ", "estimate": "99", "metadata": "{"})
        status, _, content = await call(app, "POST", "/tasks", headers=headers, body=body)
        written["POST /tasks refused"] = f"{status} {content.decode()}"
        # a field left out and a number which is none
        refused = {k: v for k, v in VALID.items() if k != "assignee"} | {"estimate": "x"}
        headers, body = multipart_of(refused)
        status, _, content = await call(app, "POST", "/tasks", headers=headers, body=body)
        written["POST /tasks refused by kind"] = f"{status} {content.decode()}"
        headers, body = multipart_of({"message": ""})
        status, _, content = await call(app, "POST", "/chat/send", headers=headers, body=body)
        written["POST /chat/send empty"] = f"{status} {content.decode()}"
        # a refusal answers with the composer and a toast
        headers, body = multipart_of({"message": "x" * 9_000})
        status, _, content = await call(app, "POST", "/chat/send", headers=headers, body=body)
        written["POST /chat/send too long"] = f"{status} {content.decode()}"
        # the limits of a form made from a State: too short and too large, then too long and small
        for name, path, body in (
            ("note", "/lab/notes", b"title=a&rating=9"),
            ("profile", "/lab/profile", b"name=" + b"x" * 41 + b"&age=-1"),
        ):
            status, _, content = await call(app, "POST", path, headers=FORM, body=body)
            written[f"POST {path} {name} outside the limits"] = f"{status} {content.decode()}"
    return {name: ASSET.sub("<version>", text) for name, text in written.items()}


async def samples(app: Starlette) -> Mapping[str, str]:
    data.reset()
    shown = pages.PAUSE
    pages.PAUSE = 0
    try:
        written: MutableMapping[str, str] = {
            **{f"ui {name}": text for name, text in components().items()},
            **{f"bound {name}": text for name, text in bound().items()},
            **hinted(),
            **await pages_of(app),
        }
    finally:
        pages.PAUSE = shown
        data.reset()

    return written


@pytest_asyncio.fixture
async def app() -> AsyncIterator[Starlette]:
    yield create_app()


@pytest.mark.asyncio
async def test_defaults_write_what_they_always_did(app: Starlette) -> None:
    assert await samples(app) == json.loads(BASELINE.read_text(encoding="utf-8"))
