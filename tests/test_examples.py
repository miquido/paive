import ast
import re
from collections.abc import (
    AsyncIterator,
    Iterator,
    Mapping,
    MutableMapping,
    MutableSequence,
    MutableSet,
    Sequence,
    Set,
)
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlencode, urljoin, urlsplit

import pytest
import pytest_asyncio
from starlette.applications import Starlette
from starlette.routing import Match, Route

from examples.hello import app as hello
from examples.showcase import actions, data, lab, pages, roles, views
from examples.showcase.app import create_app
from examples.showcase.languages import ENGLISH
from paive import Localization, ui
from paive.components._chat import _BUBBLE
from tests._asgi import call
from tools.docs_examples import ROOT, blocks_of

SHOWCASE = ROOT / "examples" / "showcase"
FORM = {"content-type": "application/x-www-form-urlencoded"}
SSE_END = "event: pv:end\ndata: \n\n"


@pytest.fixture(autouse=True)
def fresh_data(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    data.reset()
    roles.reset()
    monkeypatch.setattr(pages, "PAUSE", 0)
    monkeypatch.setattr(pages, "FLOW_PAUSE", 0)
    monkeypatch.setattr(lab, "TRACE_PAUSE", 0)
    monkeypatch.setattr(actions, "CHAT_PACE", 0)
    monkeypatch.setattr(actions, "CHAT_SLOW_PACE", 0)
    yield
    data.reset()
    roles.reset()


@pytest_asyncio.fixture
async def showcase() -> AsyncIterator[Starlette]:
    app = create_app()
    async with app.router.lifespan_context(app):
        yield app


async def request(
    app: Starlette,
    method: str,
    target: str,
    *,
    headers: Mapping[str, str] | None = None,
    body: bytes = b"",
) -> tuple[int, Mapping[str, str], str]:
    status, response_headers, content = await call(app, method, target, headers=headers, body=body)
    return status, response_headers, content.decode()


def form_of(**fields: str | Sequence[str]) -> bytes:
    return urlencode(fields, doseq=True).encode()


async def send_chat(
    showcase: Starlette,
    fields: Mapping[str, str],
    files: Mapping[str, tuple[str, bytes]] | None = None,
) -> tuple[int, Mapping[str, str], str]:
    # what the composer of the chat sends: a multipart form, as it takes files
    headers, body = multipart_of(fields, files)
    return await request(showcase, "POST", "/chat/send", headers=headers, body=body)


def multipart_of(
    fields: Mapping[str, str | Sequence[str]],
    files: Mapping[str, tuple[str, bytes]] | None = None,
) -> tuple[Mapping[str, str], bytes]:
    boundary = "x-boundary"
    parts: MutableSequence[bytes] = []
    for name, value in fields.items():
        for item in [value] if isinstance(value, str) else value:
            parts.append(
                (
                    f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"'
                    f"\r\n\r\n{item}\r\n"
                ).encode()
            )

    for name, (filename, content) in (files or {}).items():
        parts.append(
            (
                f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"; '
                f'filename="{filename}"\r\nContent-Type: text/plain\r\n\r\n'
            ).encode()
            + content
            + b"\r\n"
        )

    parts.append(f"--{boundary}--\r\n".encode())
    return {"content-type": f"multipart/form-data; boundary={boundary}"}, b"".join(parts)


VALID = {
    "title": "Plan the launch",
    "assignee": "Ada Lovelace",
    "status": "open",
    "priority": "high",
    "estimate": "3",
    "labels": ["docs", "bug"],
    "description": "## Plan\n\nA **plan**.",
    "metadata": '{"a": 1}',
}


def test_hello_is_the_quick_start_of_the_readme() -> None:
    quick_start = next(iter(blocks_of((ROOT / "README.md").read_text(encoding="utf-8"))))[1]
    assert (ROOT / "examples" / "hello.py").read_text(encoding="utf-8") == quick_start


@pytest.mark.asyncio
async def test_hello_serves_its_page_the_fragment_and_the_assets() -> None:
    async with hello.router.lifespan_context(hello):
        status, _, body = await request(hello, "GET", "/")
        assert status == 200
        assert "Nothing loaded yet." in body

        status, _, body = await request(hello, "GET", "/greet")
        assert status == 200
        assert body.startswith('<hx-partial hx-target="#greeting-')
        assert 'hx-swap="outerHTML"' in body
        assert "Hello from the server." in body

        for asset in ("/assets/paive.css", "/assets/paive.js"):
            assert (await request(hello, "GET", asset))[0] == 200

        assert (await request(hello, "GET", "/missing"))[0] == 404


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "target",
    [
        "/",
        "/?theme=dark",
        "/tasks",
        "/tasks?theme=dark",
        "/tasks/list?theme=dark",
        "/tasks/1?theme=light",
        "/tasks?status=open&sort=priority&order=descending&page=2",
        "/tasks/list",
        "/tasks/list?q=fix&priority=high&assignee=Ada+Lovelace",
        "/tasks/list?q=nothing-matches",
        "/tasks/new",
        "/tasks/1",
        "/tasks/1/edit",
        "/tasks/1/details",
        "/tasks/1/history",
        "/tasks/1/title",
        "/tasks/1/title/edit",
        "/search?find=release",
        "/search?find=zzzz",
        "/search",
        "/activity",
        "/activity/more?after=10",
        "/activity/more?after=30",
        "/chat",
        "/chat/earlier?page=x",
        "/authorization",
        "/authorization?lang=pl",
        "/authorization/new",
        "/authorization/roles/editor",
        "/authorization/bindings",
        "/authorization/effective",
        "/authorization/panel/roles",
        "/authorization/panel/bindings",
        "/authorization/panel/effective",
        "/authorization/filter?filter=ed&role=editor",
        "/authorization/filter",
        "/lab",
        "/guarded",
        "/tasks/suggest-title",
        "/tasks/assignees",
        "/tasks/assignees?query=lin",
        "/tasks/assignees?query=zzz",
        "/lab/handbook",
        "/lab/handbook/colour",
        "/lab/handbook/colour/words?lang=pl",
        "/lab/view?view=grid",
        "/lab/view",
        "/lab/names",
        "/lab/figures",
        "/favicon.svg",
        "/assets/paive.css",
        "/assets/paive.js",
    ],
)
async def test_the_showcase_answers_every_page_and_fragment(
    showcase: Starlette, target: str
) -> None:
    status, _, body = await request(showcase, "GET", target)
    assert status == 200, target
    assert body


@pytest.mark.asyncio
async def test_a_page_is_whole_and_a_fragment_is_not(showcase: Starlette) -> None:
    _, headers, page_body = await request(showcase, "GET", "/tasks")
    assert page_body.startswith("<!doctype html>")
    assert "content-security-policy" in headers
    _, _, fragment = await request(showcase, "GET", "/tasks/list")
    assert "<html" not in fragment


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "target",
    [
        "/nothing",
        "/tasks/9999",
        "/tasks/9999/edit",
        "/tasks/9999/history",
        "/tasks/x",
        "/tasks/list?sort=nothing",
        "/tasks/list?page=99",
        "/tasks/list?page=x",
        "/tasks?status=nothing",
        "/tasks/list?status=nothing",
        "/tasks?assignee=nobody",
        "/tasks?priority=nothing",
        "/tasks?page=0",
        f"/tasks/{'9' * 5_000}",
        "/activity/more?after=x",
        "/authorization/roles/nothing",
        "/lab/handbook/nothing",
    ],
)
async def test_the_showcase_answers_what_does_not_exist_with_404(
    showcase: Starlette, target: str
) -> None:
    status, _, _ = await request(showcase, "GET", target)
    assert status == 404


@pytest.mark.asyncio
async def test_the_lab_sound_is_a_wav_of_the_own_site(showcase: Starlette) -> None:
    status, headers, sound = await call(showcase, "GET", "/lab/chime.wav")

    assert status == 200
    assert headers["content-type"] == "audio/wav"
    assert sound.startswith(b"RIFF")


@pytest.mark.asyncio
async def test_the_page_of_a_missing_task_is_a_page(showcase: Starlette) -> None:
    status, _, body = await request(showcase, "GET", "/tasks/9999")
    assert status == 404
    assert "No such task" in body


@pytest.mark.asyncio
async def test_the_list_filters_sorts_and_pages(showcase: Starlette) -> None:
    _, _, body = await request(showcase, "GET", "/tasks/list?status=done&sort=title")
    assert "done" in body
    assert "Page 1 of" in body
    _, _, empty = await request(showcase, "GET", "/tasks/list?q=nothing-matches")
    assert "No task matches." in empty


@pytest.mark.asyncio
async def test_a_valid_form_creates_a_task_and_navigates_to_it(showcase: Starlette) -> None:
    headers, body = multipart_of(VALID, {"attachments": ("notes.txt", b"hello")})
    status, response, _ = await request(showcase, "POST", "/tasks", headers=headers, body=body)
    assert status == 200
    assert response["hx-redirect"] == "/tasks/27"
    created = data.TASKS[27]
    assert created.title == "Plan the launch"
    assert created.attachments == ("notes.txt",)
    assert (await request(showcase, "GET", "/tasks/27"))[0] == 200


@pytest.mark.asyncio
async def test_the_assignees_are_suggested_for_the_text_typed(showcase: Starlette) -> None:
    _, _, all_of_them = await request(showcase, "GET", "/tasks/assignees")
    assert all_of_them.count('role="option"') == 4
    _, _, found = await request(showcase, "GET", "/tasks/assignees?query=LIN")
    assert found.count('role="option"') == 1
    assert 'data-value="Linus Torvalds"' in found
    _, _, none = await request(showcase, "GET", "/tasks/assignees?query=zzz")
    assert none == '<li role="option" aria-disabled="true" data-empty="">No results</li>'


@pytest.mark.asyncio
async def test_the_labels_and_the_team_of_the_form_are_read_as_sent(showcase: Starlette) -> None:
    # a label which is none of the listed ones and a repeated key: what the multi-select sends
    sent = {**VALID, "labels": ["docs", "a label of my own"], "team": "Platform"}
    headers, body = multipart_of(sent)
    status, _, _ = await request(showcase, "POST", "/tasks", headers=headers, body=body)
    assert status == 200
    assert data.TASKS[27].labels == ("docs", "a label of my own")
    assert data.TASKS[27].team == "Platform"
    _, _, page = await request(showcase, "GET", "/tasks/27/edit")
    assert '<option value="a label of my own" selected>a label of my own</option>' in page
    assert '<option value="Platform" selected>Platform</option>' in page


@pytest.mark.asyncio
async def test_a_choice_which_is_none_of_the_options_is_a_field_error_never_a_500(
    showcase: Starlette,
) -> None:
    for field, value, said in (
        ("team", "Nope", "Choose one of the teams"),
        ("assignee", "Nobody", "Choose one of the people"),
        ("labels", ["bug", "x" * 41], "Use labels of 1 to 40 characters"),
        ("status", "Nope", 'href="#pv-status"'),
        ("priority", "Nope", 'href="#pv-priority"'),
        ("estimate", "\N{SUPERSCRIPT TWO}", 'href="#pv-estimate"'),
    ):
        headers, body = multipart_of({**VALID, field: value})
        status, _, answer = await request(showcase, "POST", "/tasks", headers=headers, body=body)
        assert status == 422, field
        assert said in answer, field
        assert "<form" in answer, field
        # what is none of the options is not echoed into the control, and nothing is kept
        assert "Nope" not in answer
        assert len(data.TASKS) == 26


@pytest.mark.asyncio
async def test_a_label_chosen_twice_is_kept_once(showcase: Starlette) -> None:
    headers, body = multipart_of({**VALID, "labels": ["bug", "bug", "docs", "bug"]})
    status, _, _ = await request(showcase, "POST", "/tasks", headers=headers, body=body)
    assert status == 200
    assert data.TASKS[27].labels == ("bug", "docs")
    # the form refused for another reason echoes them once as well
    headers, body = multipart_of({**VALID, "title": " ", "labels": ["bug", "bug"]})
    status, _, answer = await request(showcase, "POST", "/tasks", headers=headers, body=body)
    assert status == 422
    assert answer.count('<option value="bug" selected>') == 1


@pytest.mark.asyncio
async def test_the_team_is_checked_live(showcase: Starlette) -> None:
    status, _, answer = await request(
        showcase, "POST", "/tasks/validate-team", headers=FORM, body=form_of(team="Design")
    )
    assert status == 200
    assert '<option value="Design" selected>' in answer
    assert 'aria-invalid="true"' not in answer
    status, _, answer = await request(
        showcase, "POST", "/tasks/validate-team", headers=FORM, body=form_of(team="Nope")
    )
    assert status == 200
    assert "Choose one of the teams" in answer
    assert 'aria-invalid="true"' in answer
    assert "Nope" not in answer.replace("Choose one of the teams", "")


@pytest.mark.asyncio
async def test_a_refusal_which_htmx_would_swap_in_says_so_and_swaps_nothing(
    showcase: Starlette,
) -> None:
    # htmx 4 swaps an error response: an empty body would wipe the table, the form or the field
    big = b"selected=1&" * 7_000
    for method, target, body in (
        ("POST", "/tasks/bulk/done", big),
        ("POST", "/tasks/validate-title", big),
        ("POST", "/tasks/validate-team", big),
        ("POST", "/tasks/preview", big),
        ("PUT", "/tasks/1/title", big),
        ("DELETE", "/lab/people/chosen", big * 10),
        ("POST", "/tasks/999/done", b""),
        ("DELETE", "/tasks/999", b""),
        ("POST", "/tasks/999/delete", b""),
        ("PUT", "/tasks/999/title", form_of(title="x")),
        ("GET", "/tasks/999/details", b""),
        ("GET", "/tasks/999/history", b""),
        ("GET", "/tasks/999/title/edit", b""),
        ("GET", "/tasks/999/title", b""),
        ("GET", "/tasks/list?page=99", b""),
        ("GET", "/activity/more?after=x", b""),
    ):
        status, headers, answer = await request(
            showcase, method, target, headers={**FORM, "HX-Request": "true"}, body=body
        )
        assert status >= 400, (method, target, status)
        assert headers.get("hx-reswap") == "none", (method, target, status)
        assert 'role="alert"' in answer, (method, target)


@pytest.mark.asyncio
async def test_a_bulk_action_which_empties_the_last_page_answers_the_page_before(
    showcase: Starlette,
) -> None:
    # tasks 25 and 26 are the whole of page 4
    status, _, answer = await request(
        showcase,
        "DELETE",
        "/tasks/bulk?page=4&selected=25&selected=26",
    )
    assert status == 200
    assert "Deleted: 2." in answer
    assert 25 not in data.TASKS


@pytest.mark.parametrize("query", ["page=0", "page=x", "status=nothing", "assignee=nobody"])
@pytest.mark.asyncio
async def test_a_bulk_action_with_an_address_of_no_list_changes_nothing(
    showcase: Starlette, query: str
) -> None:
    before = dict(data.TASKS)
    body = form_of(selected=["1", "2"])
    for method, target in (("POST", "/tasks/bulk/done"), ("DELETE", "/tasks/bulk")):
        status, _, _ = await request(
            showcase, method, f"{target}?{query}&{body.decode()}", headers=FORM, body=body
        )
        assert (status, dict(data.TASKS)) == (404, before), method


@pytest.mark.asyncio
async def test_selected_keys_of_no_task_are_skipped_and_repeated_ones_count_once(
    showcase: Starlette,
) -> None:
    # a digit which is no decimal one, and a number longer than Python converts
    keys = ["1", "1", "\N{SUPERSCRIPT TWO}", "9" * 5_000, "x"]
    status, _, answer = await request(
        showcase, "GET", f"/tasks/export?{form_of(selected=keys).decode()}"
    )
    assert (status, len(answer.splitlines())) == (200, 2)
    status, headers, _ = await request(
        showcase, "POST", "/tasks/bulk/export", headers=FORM, body=form_of(selected=keys)
    )
    assert (status, headers["hx-trigger"].count("selected=")) == (200, 1)
    # as htmx sends a ``DELETE``: the keys in the address
    status, _, answer = await request(
        showcase, "DELETE", f"/tasks/bulk?{form_of(selected=keys).decode()}"
    )
    assert (status, "Deleted: 1." in answer, 1 in data.TASKS) == (200, True, False)


@pytest.mark.asyncio
async def test_an_action_on_a_number_no_task_can_have_is_refused(showcase: Starlette) -> None:
    task = f"/tasks/{'9' * 5_000}"
    for method, target in (("PUT", task), ("DELETE", task), ("POST", f"{task}/done")):
        status, _, _ = await request(
            showcase, method, target, headers=FORM, body=form_of(title="x")
        )
        assert status == 404, method


@pytest.mark.asyncio
async def test_tasks_are_exported_as_a_file_from_a_row_and_from_a_selection(
    showcase: Starlette,
) -> None:
    status, headers, answer = await request(showcase, "POST", "/tasks/3/export")
    assert status == 200
    assert "/tasks/export?selected=3" in headers["hx-trigger"]
    assert "Export ready" in answer
    status, headers, _ = await request(
        showcase,
        "POST",
        "/tasks/bulk/export",
        headers=FORM,
        body=form_of(selected=["1", "2", "99"]),
    )
    assert status == 200
    assert "/tasks/export?selected=1&selected=2" in headers["hx-trigger"].replace("\\u0026", "&")
    assert (await request(showcase, "POST", "/tasks/999/export"))[0] == 404

    status, headers, answer = await request(
        showcase, "GET", "/tasks/export?selected=1&selected=2&selected=99&selected=x"
    )
    assert status == 200
    assert "attachment" in headers["content-disposition"]
    assert answer.splitlines()[0] == "id,title,status,priority,assignee"
    assert [line.split(",")[0] for line in answer.splitlines()[1:]] == ["1", "2"]


@pytest.mark.asyncio
async def test_a_task_is_duplicated_with_a_notice_and_an_event(showcase: Starlette) -> None:
    status, headers, answer = await request(showcase, "POST", "/tasks/1/duplicate")
    assert status == 200
    assert "tasks:changed" in headers["hx-trigger"]
    assert "duplicated." in answer
    assert len(data.TASKS) == 27
    copy = data.TASKS[max(data.TASKS)]
    assert copy.title == f"{data.TASKS[1].title} (copy)"
    assert (copy.assignee, copy.priority) == (data.TASKS[1].assignee, data.TASKS[1].priority)
    assert (await request(showcase, "POST", "/tasks/999/duplicate"))[0] == 404


@pytest.mark.asyncio
async def test_an_invalid_form_is_answered_with_422_summary_and_form(showcase: Starlette) -> None:
    headers, body = multipart_of({**VALID, "title": " ", "estimate": "99", "metadata": "{"})
    status, _, answer = await request(showcase, "POST", "/tasks", headers=headers, body=body)
    assert status == 422
    assert "There is a problem" in answer
    assert "Enter a title" in answer  # a blank title is absent
    assert "Estimate between 1 and 40 hours" in answer
    assert "<form" in answer
    assert len(data.TASKS) == 26


@pytest.mark.asyncio
async def test_an_edit_changes_the_task_and_keeps_the_last_description(showcase: Starlette) -> None:
    headers, body = multipart_of({**VALID, "title": "Renamed"})
    status, _, _ = await request(showcase, "PUT", "/tasks/1", headers=headers, body=body)
    assert status == 200
    assert data.TASKS[1].title == "Renamed"
    assert "A **sample** task." in data.TASKS[1].previous
    status, _, _ = await request(showcase, "PUT", "/tasks/999", headers=headers, body=body)
    assert status == 404


@pytest.mark.asyncio
async def test_a_title_is_checked_live_and_edited_in_place(showcase: Starlette) -> None:
    status, _, answer = await request(
        showcase, "POST", "/tasks/validate-title", headers=FORM, body=form_of(title="")
    )
    assert (status, "Enter a title" in answer) == (200, True)
    status, _, answer = await request(
        showcase, "PUT", "/tasks/1/title", headers=FORM, body=form_of(title="")
    )
    assert (status, "Enter a title" in answer) == (422, True)
    status, _, answer = await request(
        showcase, "PUT", "/tasks/1/title", headers=FORM, body=form_of(title="Shorter")
    )
    assert (status, "Shorter" in answer) == (200, True)
    assert data.TASKS[1].title == "Shorter"
    assert (
        await request(showcase, "PUT", "/tasks/999/title", headers=FORM, body=form_of(title="x"))
    )[0] == 404


@pytest.mark.asyncio
async def test_the_markdown_preview_is_rendered_by_the_server(showcase: Starlette) -> None:
    status, _, answer = await request(
        showcase, "POST", "/tasks/preview", headers=FORM, body=form_of(description="**bold**")
    )
    assert (status, "<strong>bold</strong>" in answer) == (200, True)
    status, _, _ = await request(
        showcase, "POST", "/tasks/preview", headers=FORM, body=form_of(description="x" * 30_000)
    )
    assert status == 422
    # counted as the form of the task counts it: what it saves is shown
    text = "a \N{GRINNING FACE} " * 4_200
    status, _, _ = await request(
        showcase, "POST", "/tasks/preview", headers=FORM, body=form_of(description=text)
    )
    assert status == 200


@pytest.mark.asyncio
async def test_a_task_is_marked_done_and_deleted_with_a_notice_and_an_event(
    showcase: Starlette,
) -> None:
    status, headers, answer = await request(showcase, "POST", "/tasks/1/done")
    assert status == 200
    assert data.TASKS[1].status == "done"
    assert "tasks:changed" in headers["hx-trigger"]
    assert "is done." in answer
    assert (await request(showcase, "POST", "/tasks/999/done"))[0] == 404
    assert (await request(showcase, "DELETE", "/tasks/999"))[0] == 404
    assert (await request(showcase, "POST", "/tasks/999/delete"))[0] == 404

    status, headers, _ = await request(showcase, "DELETE", "/tasks/2")
    assert (status, 2 in data.TASKS, "tasks:changed" in headers["hx-trigger"]) == (200, False, True)
    status, headers, _ = await request(showcase, "POST", "/tasks/3/delete")
    assert (status, 3 in data.TASKS) == (200, False)
    assert headers["hx-redirect"] == "/tasks"


@pytest.mark.asyncio
async def test_the_chat_answers_a_message_with_a_stream_and_refuses_an_empty_one(
    showcase: Starlette,
) -> None:
    status, headers, answer = await send_chat(showcase, {"message": "hi there"})
    assert (status, headers["content-type"]) == (200, "text/event-stream; charset=utf-8")
    assert answer.endswith(SSE_END)
    # after the comment every stream starts with
    messages = answer.removesuffix(SSE_END).removesuffix("\n\n").split("\n\n")[1:]
    # the message sent, the step and the reply come as they are once, every later change morphs
    # an item in place
    first = [message for message in messages if 'hx-swap="outerMorph"' not in message]
    kinds = [re.match(r'data: <\w+ id="(chat-\w+)-', message) for message in first]
    assert [kind.group(1) if kind else None for kind in kinds] == [
        "chat-sent",
        "chat-step",
        "chat-reply",
    ]
    assert "hi there" in first[0]
    assert len(messages) > len(first)
    reply = messages[-1]
    assert "Press Stop" in reply
    assert "aria-busy" not in reply
    status, _, _ = await send_chat(showcase, {"message": "  "})
    assert status == 422


@pytest.mark.asyncio
async def test_a_failing_reply_of_the_chat_ends_its_stream_with_the_reply_pending(
    showcase: Starlette,
) -> None:
    status, _, answer = await send_chat(showcase, {"message": "please fail"})
    assert status == 200
    assert answer.endswith(SSE_END)
    *_, pending, notice = answer.removesuffix(SSE_END).removesuffix("\n\n").split("\n\n")
    assert 'id="chat-reply-' in pending
    assert "aria-busy" in pending
    # the failure is said in the log too, as a notice of its own
    assert ">Interrupted</span></p>" in notice
    assert "Press Stop" not in answer


@pytest.mark.asyncio
async def test_the_chat_page_retries_a_failed_message_and_answers_the_approval(
    showcase: Starlette,
) -> None:
    _, _, page = await request(showcase, "GET", "/chat")
    assert 'aria-label="Retry Is a refund possible for order 1042?"' in page
    key = re.search(r'<details id="chat-refund-(page-\w{12})" open data-chat-approval=""', page)
    assert key is not None
    assert f'hx-post="/chat/refund/{key[1]}/approve"' in page
    status, _, answer = await request(showcase, "POST", "/chat/retry")
    assert status == 200
    assert '<article id="chat-unsent"' in answer
    assert ">Sent</span>" in answer
    assert "Retry" not in answer
    # the first choice holds: a second one, from another tab, is answered with the first
    for path in ("approve", "reject"):
        status, _, answer = await request(showcase, "POST", f"/chat/refund/{key[1]}/{path}")
        assert status == 200
        assert f'<details id="chat-refund-{key[1]}"' in answer
        assert "Approved</span>" in answer
        assert "Rejected" not in answer
        assert "data-chat-approval" not in answer

    # another page asks anew
    _, _, again = await request(showcase, "GET", "/chat")
    other = re.search(r'id="chat-refund-(page-[0-9a-f]{12})"', again)
    assert other is not None
    assert other[1] != key[1]
    status, _, answer = await request(showcase, "POST", f"/chat/refund/{other[1]}/reject")
    assert status == 200
    assert "Rejected</span>" in answer

    status, _, _ = await request(showcase, "POST", "/chat/refund/x%20y/approve")
    assert status == 404


@pytest.mark.asyncio
async def test_a_reply_about_a_refund_morphs_its_step_into_an_approval(showcase: Starlette) -> None:
    status, _, answer = await send_chat(showcase, {"message": "a refund please"})
    assert status == 200
    pending, waiting = (
        message for message in answer.split("\n\n") if 'id="chat-refund-' in message
    )
    assert "data-chat-pending" in pending
    assert "outerMorph" in waiting
    assert "open data-chat-approval" in waiting


@pytest.mark.asyncio
async def test_the_chat_takes_files_with_a_text_or_alone_and_shows_them_as_chips(
    showcase: Starlette,
) -> None:
    status, _, answer = await send_chat(
        showcase, {"message": "with a file"}, {"attachments": ("notes<b>.txt", b"hello")}
    )
    assert status == 200
    _, sent, *_ = answer.split("\n\n")
    assert "with a file" in sent
    assert 'title="notes&lt;b&gt;.txt"' in sent
    assert "5 byte" in sent
    # the showcase keeps no file: a chip of a sent message saves nothing
    assert "download" not in sent

    status, _, answer = await send_chat(
        showcase, {"message": " "}, {"attachments": ("alone.txt", b"x")}
    )
    assert status == 200
    _, sent, *_ = answer.split("\n\n")
    assert "alone.txt" in sent
    # a message of files alone has no bubble, and its reply quotes the names
    assert _BUBBLE.name not in sent
    assert "You said: <strong>alone.txt</strong>" in answer


@pytest.mark.asyncio
async def test_the_chat_refuses_a_file_too_large_and_a_body_beyond_its_limit(
    showcase: Starlette,
) -> None:
    large = b"x" * (actions.CHAT_FILE_SIZE + 1)
    status, _, answer = await send_chat(
        showcase, {"message": ""}, {"attachments": ("a.txt", large)}
    )
    too_large = f"A file is larger than {actions.CHAT_FILE_SIZE // 1_000_000} MB."
    assert (status, answer.startswith(too_large)) == (422, True)

    status, _, answer = await send_chat(
        showcase, {"message": "x"}, {"attachments": ("a.txt", b"x" * actions.CHAT_LIMIT)}
    )
    assert (status, answer.startswith("The message and its files are too large.")) == (413, True)

    status, _, answer = await send_chat(showcase, {"message": "x" * 9_000})
    assert (status, answer.startswith("The message is too long.")) == (413, True)


@pytest.mark.asyncio
async def test_the_chat_refuses_a_file_without_a_name_or_of_a_type_it_does_not_take(
    showcase: Starlette,
) -> None:
    # a name is what the browser sent: none, or only spaces, is refused and not a failure
    for filename in ("", "  "):
        status, _, answer = await send_chat(
            showcase, {"message": "x"}, {"attachments": (filename, b"x")}
        )
        assert (status, answer.startswith("A file has no name.")) == (422, True)

    # the types the composer takes are checked again: by the extension, or by the type sent
    status, _, answer = await send_chat(
        showcase, {"message": "x"}, {"attachments": ("run.exe", b"x")}
    )
    assert (status, answer.startswith("A file is not of a type the chat takes.")) == (422, True)


@pytest.mark.asyncio
async def test_the_live_feed_streams_events_and_ends(showcase: Starlette) -> None:
    status, headers, body = await request(showcase, "GET", "/activity/events")
    assert status == 200
    assert headers["content-type"].startswith("text/event-stream")
    assert body.count("data: ") >= 3
    assert "Deployed." in body
    assert body.endswith(SSE_END)


@pytest.mark.asyncio
async def test_the_chat_receives_messages_of_the_server_and_the_stream_ends(
    showcase: Starlette,
) -> None:
    status, _, body = await request(showcase, "GET", "/chat/events")
    assert status == 200
    assert "Support is online." in body
    assert body.endswith(SSE_END)


@pytest.mark.asyncio
async def test_the_live_build_streams_its_graph_again_and_ends(showcase: Starlette) -> None:
    status, headers, body = await request(showcase, "GET", "/flow/events")
    assert status == 200
    assert headers["content-type"].startswith("text/event-stream")
    assert body.count("data: ") >= len(views.LIVE_STAGES)
    # a message is the very same graph, connection included: the morph changes no attribute
    assert body.count("hx-sse:connect") == body.count("data: <div") >= len(views.LIVE_STAGES)
    assert "held" in body
    assert body.endswith(SSE_END)


@pytest.mark.asyncio
async def test_the_live_trace_streams_its_waterfall_again_and_ends(showcase: Starlette) -> None:
    status, headers, body = await request(showcase, "GET", "/lab/trace/events")
    assert status == 200
    assert headers["content-type"].startswith("text/event-stream")
    # a message is the very same waterfall, connection included: the morph changes no attribute
    assert body.count("hx-sse:connect") == body.count("data: <div") == lab.LIVE_TRACE_STEPS
    messages = body.split("data: <div")[1:]
    # the spans run, then the last message has every one of them ended
    assert "still running" in messages[0]
    assert "still running" not in messages[-1]
    assert messages[-1].count("<li ") == 6
    assert body.endswith(SSE_END)


@pytest.mark.asyncio
async def test_the_jobs_are_rebuilt_and_the_graph_in_a_viewport_is_the_answer(
    showcase: Starlette,
) -> None:
    status, _, answer = await request(showcase, "POST", "/flow/jobs/rebuild")
    assert status == 200
    assert 'hx-target="#large-flow"' in answer
    assert 'data-graph-steps="' in answer
    assert answer.count("data-graph-tools") == 1


@pytest.mark.asyncio
async def test_a_stage_is_moved_on_and_the_graph_is_the_answer(showcase: Starlette) -> None:
    assert data.PIPELINE["build"] == "waiting"
    status, _, answer = await request(showcase, "POST", "/flow/build/advance")
    assert (status, data.PIPELINE["build"]) == (200, "running")
    assert 'id="advance-build"' in answer
    assert "<hx-partial" in answer

    assert (await request(showcase, "POST", "/flow/nothing/advance"))[0] == 404
    assert data.PIPELINE["build"] == "running"


async def add_service(showcase: Starlette, name: str, depends_on: str = "") -> tuple[int, str]:
    status, _, answer = await request(
        showcase,
        "POST",
        "/flow/services",
        headers=FORM,
        body=form_of(name=name, depends_on=depends_on),
    )
    return status, answer


@pytest.mark.asyncio
async def test_a_service_is_added_with_its_dependency_and_the_form_is_emptied(
    showcase: Starlette,
) -> None:
    start = len(data.SERVICES)
    status, answer = await add_service(showcase, "billing", "svc-4")
    assert status == 200
    assert data.SERVICES["svc-5"] == "billing"
    assert ("svc-5", "svc-4") in data.DEPENDENCIES
    assert len(data.SERVICES) == start + 1
    # the graph and the form come back, the form with the new service among its choices, no name
    assert 'data-graph-node="svc-5"' in answer
    assert '<option value="svc-5"' in answer
    assert 'value="billing"' not in answer


@pytest.mark.asyncio
async def test_a_service_is_removed_with_every_link_which_touches_it(showcase: Starlette) -> None:
    status, _, answer = await request(showcase, "POST", "/flow/services/svc-3/remove")
    assert status == 200
    assert "svc-3" not in data.SERVICES
    assert not any("svc-3" in link for link in data.DEPENDENCIES)
    assert ("svc-1", "svc-2") in data.DEPENDENCIES
    assert 'data-graph-node="svc-3"' not in answer
    assert 'id="remove-svc-2"' in answer


@pytest.mark.asyncio
async def test_removing_every_service_leaves_a_graph_with_no_nodes(showcase: Starlette) -> None:
    for key in list(data.SERVICES):
        status, _, answer = await request(showcase, "POST", f"/flow/services/{key}/remove")
        assert status == 200

    assert not data.SERVICES
    assert "data-graph-node=" not in answer
    assert 'aria-label="Services"' in answer


@pytest.mark.asyncio
async def test_an_unknown_service_is_a_404(showcase: Starlette) -> None:
    assert (await request(showcase, "POST", "/flow/services/svc-99/remove"))[0] == 404
    assert len(data.SERVICES) == len(data.START_SERVICES)


@pytest.mark.asyncio
async def test_a_blank_name_and_an_unknown_dependency_are_field_errors(
    showcase: Starlette,
) -> None:
    status, answer = await add_service(showcase, "  ")
    assert (status, "Enter a name" in answer) == (422, True)
    status, answer = await add_service(showcase, "x", "svc-99")
    assert (status, "Choose one of the services" in answer) == (422, True)
    assert len(data.SERVICES) == len(data.START_SERVICES)


@pytest.mark.asyncio
async def test_the_number_of_services_is_capped(showcase: Starlette) -> None:
    for number in range(data.SERVICE_MAX - len(data.SERVICES)):
        assert (await add_service(showcase, f"extra {number}"))[0] == 200

    status, answer = await add_service(showcase, "one too many")
    assert (status, "services already" in answer) == (422, True)
    assert len(data.SERVICES) == data.SERVICE_MAX


POLISH_PAGE = {"HX-Request": "true", "HX-Current-URL": "http://testserver/flow?lang=pl"}


@pytest.mark.asyncio
async def test_the_flow_page_in_polish_has_the_polish_words_and_the_language_in_its_stream(
    showcase: Starlette,
) -> None:
    status, _, html = await request(showcase, "GET", "/flow?lang=pl")
    assert status == 200
    for word in (
        "Potok wydań",
        "Budowa na żywo",
        "Usługi",
        "Testy jednostkowe",
        "wypchnięcie",
        "czeka",
        "Dalej",
        "Dodaj usługę",
        "Zależy od",
        "Nic",
    ):
        assert word in html
    # the hidden list of the links of a node, in the words of the library
    assert "Powiązania" in html
    assert "Prowadzi do Budowanie: <span" in html
    assert "Leads to" not in html
    # the stream connects with the language, as every address of a handler does
    assert 'hx-sse:connect="/flow/events?lang=pl"' in html
    # and in English, as before
    _, _, english = await request(showcase, "GET", "/flow")
    assert "Release pipeline" in english
    assert 'hx-sse:connect="/flow/events"' in english
    assert "Leads to Build: " in english


@pytest.mark.asyncio
async def test_the_stream_of_the_live_build_sends_polish_messages(showcase: Starlette) -> None:
    status, _, body = await request(showcase, "GET", "/flow/events?lang=pl")
    assert status == 200
    assert "zbudowano" in body
    assert "wstrzymano" in body
    assert "Wysyłka" in body
    assert "Prowadzi do" in body
    assert "Leads to" not in body
    assert body.endswith(SSE_END)


@pytest.mark.asyncio
async def test_the_answers_of_the_flow_page_take_the_language_of_their_page(
    showcase: Starlette,
) -> None:
    status, _, answer = await request(showcase, "POST", "/flow/build/advance", headers=POLISH_PAGE)
    assert status == 200
    assert "Dalej" in answer
    assert "w toku" in answer
    assert "Advance" not in answer
    status, _, answer = await request(
        showcase,
        "POST",
        "/flow/services",
        headers={**FORM, **POLISH_PAGE},
        body=form_of(name="billing", depends_on="svc-4"),
    )
    assert status == 200
    assert "billing" in answer
    assert "Usuń" in answer
    assert "Dodaj usługę" in answer


@pytest.mark.asyncio
async def test_the_refusals_of_the_services_are_polish(showcase: Starlette) -> None:
    headers = {**FORM, **POLISH_PAGE}
    _, _, answer = await request(
        showcase, "POST", "/flow/services", headers=headers, body=form_of(name=" ")
    )
    assert "Podaj nazwę" in answer
    _, _, answer = await request(
        showcase,
        "POST",
        "/flow/services",
        headers=headers,
        body=form_of(name="x", depends_on="nope"),
    )
    assert "Wybierz jedną z usług" in answer
    for number in range(data.SERVICE_MAX - len(data.SERVICES)):
        await add_service(showcase, f"extra {number}")

    _, _, answer = await request(
        showcase, "POST", "/flow/services", headers=headers, body=form_of(name="more")
    )
    assert "Osiągnięto limit usług (12)" in answer
    status, _, answer = await request(
        showcase, "POST", "/flow/services/svc-99/remove", headers=POLISH_PAGE
    )
    assert (status, "Nie ma takiej usługi." in answer) == (404, True)
    status, _, answer = await request(
        showcase, "POST", "/flow/nothing/advance", headers=POLISH_PAGE
    )
    assert (status, "Nie ma takiego etapu." in answer) == (404, True)


@pytest.mark.asyncio
async def test_a_notice_goes_to_the_region_of_the_page(showcase: Starlette) -> None:
    status, _, answer = await request(showcase, "POST", "/lab/notice")
    # a page holds one region: the notice of the lab goes to the one of the page
    assert (status, "#toasts" in answer, "lab-notices" in answer) == (200, True, False)


@pytest.mark.asyncio
async def test_a_reviewer_is_added_at_the_end_or_at_the_start_of_the_list(
    showcase: Starlette,
) -> None:
    for at, swap in (("end", "beforeend"), ("start", "afterbegin")):
        status, headers, answer = await request(showcase, "POST", f"/lab/reviewers?at={at}")
        assert (status, headers["hx-reswap"]) == (200, "none")
        # the answer names its own transition, longer than the one of the application
        assert answer.startswith(
            f'<hx-partial hx-target="#lab-added" hx-swap="{swap} pvFade:500ms">'
        )
        assert f"Reviewer added at the {at}" in answer


@pytest.mark.asyncio
async def test_the_sheet_of_an_answer_stays_open_when_refused_and_closes_once_saved(
    showcase: Starlette,
) -> None:
    status, _, answer = await request(showcase, "GET", "/lab/preferences?side=bottom")
    assert (status, 'id="lab-preferences"' in answer) == (200, True)
    status, headers, answer = await request(
        showcase, "POST", "/lab/preferences", headers=FORM, body=form_of(signature=" ")
    )
    assert (status, 'role="alert"' in answer, "hx-trigger" in headers) == (422, True, False)
    status, headers, _ = await request(
        showcase, "POST", "/lab/preferences", headers=FORM, body=form_of(signature="Ada")
    )
    assert (status, "lab-preferences" in headers["hx-trigger"]) == (200, True)


@pytest.mark.asyncio
async def test_a_contact_is_edited_and_deleted_in_dialogs_the_answers_open(
    showcase: Starlette,
) -> None:
    status, headers, answer = await request(showcase, "GET", "/lab/contact?name=Ada&phone=1")
    assert (status, "hx-trigger" in headers) == (200, False)
    assert answer.startswith('<hx-partial hx-target="body" hx-swap="beforeend"><dialog ')
    assert 'value="Ada"' in answer

    status, headers, answer = await request(
        showcase, "POST", "/lab/contact", headers=FORM, body=form_of(name=" ", phone="1")
    )
    # refused: the form alone, the dialog is left open
    assert (status, "hx-trigger" in headers, "<dialog" in answer) == (422, False, False)
    assert 'aria-invalid="true"' in answer

    status, headers, answer = await request(
        showcase, "POST", "/lab/contact", headers=FORM, body=form_of(name="Grace", phone="")
    )
    assert (status, "Grace" in answer, "No phone" in answer) == (200, True, True)
    assert "lab-contact-editor" in headers["hx-trigger"]

    status, _, answer = await request(showcase, "GET", "/lab/contact/removal")
    assert (status, 'role="alertdialog"' in answer) == (200, True)
    status, headers, answer = await request(showcase, "DELETE", "/lab/contact")
    assert (status, 'hx-target="#lab-contact" hx-swap="delete' in answer) == (200, True)
    assert "lab-contact-editor" in headers["hx-trigger"]


@pytest.mark.asyncio
async def test_an_answer_fades_for_the_transition_of_the_application(showcase: Starlette) -> None:
    status, _, answer = await request(showcase, "DELETE", "/lab/tag")
    assert status == 200
    assert 'hx-swap="delete pvFade:330ms"' in answer


@pytest.mark.asyncio
async def test_a_wrong_method_is_refused(showcase: Starlette) -> None:
    assert (await request(showcase, "GET", "/chat/send"))[0] == 405
    assert (await request(showcase, "POST", "/tasks/list"))[0] == 405


def ui_names_used(directory: Path, /) -> Set[str]:
    names: MutableSet[str] = set()
    for path in directory.glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if (
                isinstance(node, ast.Attribute)
                and isinstance(node.value, ast.Name)
                and node.value.id == "ui"
            ):
                names.add(node.attr)

    return names


# what `page` writes on every page itself, so a page of the showcase never calls it: a page holds
# one toast region, as a second one in the same corner would overlap it
WRITTEN_BY_PAGE: Set[str] = {"toast_region"}


def test_the_showcase_uses_every_component() -> None:
    public = {name for name in vars(ui) if not name.startswith("_")}
    assert sorted(public - WRITTEN_BY_PAGE - ui_names_used(SHOWCASE)) == [], (
        "a component without an example: use it in examples/showcase"
    )
    assert sorted(ui_names_used(SHOWCASE) - public) == []


@pytest.mark.asyncio
async def test_every_page_of_the_showcase_holds_the_one_toast_region(showcase: Starlette) -> None:
    for path in ("/", "/tasks", "/lab", "/authorization"):
        _, _, answer = await request(showcase, "GET", path)
        assert answer.count("data-toast-region") == 1, path


# Every address the markup holds, by the attribute and the method it asks with
URL_ATTRIBUTES = {
    "href": "GET",
    "src": "GET",
    "action": "GET",
    "hx-get": "GET",
    "hx-post": "POST",
    "hx-put": "PUT",
    "hx-patch": "PATCH",
    "hx-delete": "DELETE",
    "hx-sse:connect": "GET",
}


class Addresses(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.found: MutableSequence[tuple[str, str, str]] = []
        self.body_hidden = False

    def handle_starttag(self, tag: str, attrs: Sequence[tuple[str, str | None]]) -> None:
        if tag == "body":
            self.body_hidden = any(name == "hidden" for name, _ in attrs)

        for name, value in attrs:
            if value and name in URL_ATTRIBUTES:
                self.found.append((tag, name, value))


def routed(app: Starlette, path: str, method: str, /) -> bool:
    """Whether a route of the application answers the method at the path."""
    scope = {"type": "http", "path": path, "method": method}
    return any(
        isinstance(route, Route) and route.matches(scope)[0] == Match.FULL for route in app.routes
    )


async def check_addresses(
    app: Starlette,
    root: str,
    method: str,
    target: str,
    *,
    body: bytes = b"",
    headers: Mapping[str, str] | None = None,
) -> str:
    """Request, then resolve every address of the answer as a browser would, from its address."""
    status, response_headers, content = await call(
        app, method, f"{root}{target}", headers=headers, body=body, root_path=root
    )
    assert status in (200, 404, 422), target
    page_url = f"http://test{root}{target}"
    text = content.decode()
    parser = Addresses()
    parser.feed(text)
    found = [(f"{tag} {name}", value, name) for tag, name, value in parser.found]
    found += [
        (header, response_headers[header], "href")
        for header in ("hx-redirect", "hx-location")
        if header in response_headers
    ]
    for where, value, name in found:
        resolved = urlsplit(urljoin(page_url, value))
        if resolved.netloc not in ("", "test"):
            continue  # another site

        if resolved.fragment and not resolved.path.strip("/") and not value.startswith("/"):
            continue

        path = resolved.path
        assert path.startswith(root), f"{target}: {where} {value!r} leaves the application: {path}"
        assert routed(app, path.removeprefix(root), URL_ATTRIBUTES[name]), (
            f"{target}: {where} {value!r} resolves to {path}, which no route answers"
        )

    return text


PAGES = [
    "/",
    "/tasks",
    "/tasks?status=open&sort=priority&order=descending&page=2",
    "/tasks/list?q=fix",
    "/tasks/new",
    "/tasks/1",
    "/tasks/1/edit",
    "/tasks/1/details",
    "/tasks/1/history",
    "/tasks/1/title/edit",
    "/tasks/1/title",
    "/tasks/suggest-title",
    "/tasks/9999",
    "/search?find=release",
    "/activity",
    "/activity/more?after=10",
    "/flow",
    "/chat",
    "/lab",
    "/lab/handbook",
    "/lab/handbook/motion/words",
    "/lab/view?view=grid",
    "/guarded",
]


@pytest.mark.asyncio
@pytest.mark.parametrize("root", ["", "/app"])
@pytest.mark.parametrize("target", PAGES)
async def test_every_address_of_a_page_resolves_to_a_route_at_any_depth_and_mount(
    root: str, target: str
) -> None:
    app = create_app()
    async with app.router.lifespan_context(app):
        await check_addresses(app, root, "GET", target)


@pytest.mark.asyncio
@pytest.mark.parametrize("root", ["", "/app"])
async def test_the_addresses_of_answers_to_forms_resolve_too(root: str) -> None:
    app = create_app()
    async with app.router.lifespan_context(app):
        headers, body = multipart_of({**VALID, "title": ""})
        refused = await check_addresses(app, root, "POST", "/tasks", headers=headers, body=body)
        assert "There is a problem" in refused
        headers, body = multipart_of({"message": "hello"})
        await check_addresses(app, root, "POST", "/chat/send", headers=headers, body=body)
        headers, body = multipart_of(VALID)
        status, response_headers, _ = await call(
            app, "POST", f"{root}/tasks", headers=headers, body=body, root_path=root
        )
        assert response_headers["hx-redirect"] == f"{root}/tasks/27"
        assert status == 200


@pytest.mark.asyncio
@pytest.mark.parametrize("target", PAGES)
async def test_a_page_is_hidden_only_when_its_own_script_releases_it(target: str) -> None:
    app = create_app()
    async with app.router.lifespan_context(app):
        status, _, content = await call(app, "GET", target)

    parser = Addresses()
    parser.feed(content.decode())
    assert parser.body_hidden == (target == "/guarded")
    if parser.body_hidden:
        assert "pv:release" in content.decode()
        assert "document.body.hidden = false" in content.decode()

    assert status in (200, 404)


@pytest.mark.asyncio
@pytest.mark.parametrize("target", PAGES)
async def test_no_page_holds_one_id_twice(target: str) -> None:
    app = create_app()
    async with app.router.lifespan_context(app):
        _, _, content = await call(app, "GET", target)

    ids = re.findall(r'\sid="([^"]*)"', content.decode())
    assert len(ids) == len(set(ids)), f"{target}: {sorted({i for i in ids if ids.count(i) > 1})}"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "target",
    [*PAGES, "/authorization", "/authorization/bindings", "/authorization/effective"],
)
async def test_the_later_style_of_an_element_is_declared_later(target: str) -> None:
    # an element is given its base look first and what changes it after: a later style which sets
    # a property of an earlier one has to stand after it in the stylesheet, or the base wins
    app = create_app()
    async with app.router.lifespan_context(app):
        _, _, sheet = await call(app, "GET", "/assets/paive.css")
        _, _, content = await call(app, "GET", target)

    position: MutableMapping[str, int] = {}
    properties: MutableMapping[str, Set[str]] = {}
    for number, line in enumerate(sheet.decode().splitlines()):
        if (rule := re.match(r"\.(pv-[0-9a-f]+)\{([^{}]*)\}", line)) is not None:
            position.setdefault(rule[1], number)
            properties.setdefault(
                rule[1], {part.split(":")[0] for part in rule[2].split(";") if ":" in part}
            )

    wrong: MutableSet[tuple[str, str, str]] = set()
    for classes in re.findall(r'\sclass="([^"]*)"', content.decode()):
        styles = [name for name in classes.split() if name in position]
        for index, earlier in enumerate(styles):
            for later in styles[index + 1 :]:
                shared = properties[earlier] & properties[later]
                if shared and position[later] < position[earlier]:
                    wrong.add((earlier, later, ",".join(sorted(shared))))

    assert not wrong, f"{target}: {sorted(wrong)}"


@pytest.mark.asyncio
async def test_the_showcase_is_in_polish_when_asked_to(showcase: Starlette) -> None:
    status, _, polish = await request(showcase, "GET", "/?lang=pl")
    assert status == 200
    assert '<html lang="pl"' in polish
    assert "Pulpit" in polish
    assert "Zadania" in polish

    _, _, english = await request(showcase, "GET", "/")
    assert '<html lang="en"' in english
    assert "Dashboard" in english
    assert "Pulpit" not in english
    # the switch leads to the other language and back
    assert 'href="/?lang=pl"' in english
    assert 'href="/?lang=en"' in polish


@pytest.mark.asyncio
async def test_the_showcase_works_with_one_language() -> None:
    app = create_app(Localization(languages=[ENGLISH], default="en"))
    async with app.router.lifespan_context(app):
        for target in ("/", "/tasks", "/tasks/1", "/tasks/new"):
            status, _, content = await call(app, "GET", target)
            assert status == 200, target
            assert "English" in content.decode()
            assert "Polski" not in content.decode()


@pytest.mark.asyncio
async def test_a_span_of_the_trace_answers_with_its_details_and_is_marked_selected(
    showcase: Starlette,
) -> None:
    status, _, answer = await request(showcase, "GET", "/lab/spans/d1")
    assert status == 200
    assert "<hx-partial" in answer
    assert 'aria-current="true"' in answer
    assert "gen_ai.request.model" in answer
    assert "first.token" in answer
    assert 'aria-label="Events"' in answer
    # the row examined is current, and every row has the id which brings the focus back to it
    assert answer.count('aria-current="true"') == 1
    assert 'id="lab-trace-d1"' in answer
    assert 'id="lab-trace-a1"' in answer

    assert (await request(showcase, "GET", "/lab/spans/nothing"))[0] == 404


@pytest.mark.asyncio
async def test_a_refused_note_is_the_form_with_a_422_and_a_saved_one_the_list_and_a_fresh_form(
    showcase: Starlette,
) -> None:
    from examples.showcase import data

    status, _, refused = await request(
        showcase, "POST", "/lab/notes", headers=FORM, body=form_of(title="a", rating="9")
    )
    assert status == 422
    assert 'id="lab-note-form"' in refused
    assert "Characters: at least 3" in refused
    assert "Enter a value of at most 5" in refused
    assert data.NOTES == []

    status, _, saved = await request(
        showcase, "POST", "/lab/notes", headers=FORM, body=form_of(title="  Kept  ", rating="4")
    )
    assert status == 200
    assert 'id="lab-notes"' in saved
    assert "Kept" in saved
    # the list and a fresh form: nothing typed, no error
    assert 'id="lab-note-form"' in saved
    assert "Kept" not in saved.split('id="lab-note-form"')[1]
    assert "There is a problem" not in saved
    assert [note.title for note in data.NOTES] == ["Kept"]


@pytest.mark.asyncio
async def test_a_saved_deploy_key_leaves_the_form_and_a_refused_one_is_the_form_as_sent(
    showcase: Starlette,
) -> None:
    sent = {"name": "Robot", "expiry": "never", "environment": "production", "pv-lists": "scopes"}
    status, _, saved = await request(
        showcase, "POST", "/lab/key", headers=FORM, body=form_of(**sent, scopes=["workflow"])
    )
    assert status == 200
    # a toast alone: the form stays in the page as it is, and counts from what it sent
    assert "Key saved." in saved
    assert 'id="lab-key"' not in saved

    status, _, refused = await request(
        showcase,
        "POST",
        "/lab/key",
        headers=FORM,
        body=form_of(**{**sent, "name": ""}, scopes=["workflow", "admin:org", "other"]),
    )
    assert status == 422
    assert 'id="lab-key"' in refused
    assert 'value="production" checked' in refused
    # what was sent of the scopes, as far as an enabled option has it
    assert 'value="workflow" checked' in refused
    assert 'value="repo:read" checked' not in refused
    assert 'value="admin:org" checked' not in refused
    assert "data-unsaved=" in refused


ROLE = {
    "name": "support",
    "description": "Answers the chat",
    "permissions": ["chat:read", "chat:send"],
}


def role_form(**fields: str | Sequence[str]) -> bytes:
    return form_of(**{**ROLE, "pv-lists": "permissions", **fields})


@pytest.mark.asyncio
async def test_the_roles_page_counts_what_each_role_holds_and_who_is_bound(
    showcase: Starlette,
) -> None:
    assert len(roles.ALL_PERMISSIONS) == 18
    assert {name: len(role.permissions) for name, role in roles.ROLES.items()} == {
        "admin": 18,
        "editor": 9,
        "reviewer": 5,
        "viewer": 6,
        "auditor": 3,
    }
    assert {name: roles.bound(name) for name in roles.ROLES} == {
        "admin": 1,
        "editor": 3,
        "reviewer": 2,
        "viewer": 4,
        "auditor": 1,
    }
    status, _, body = await request(showcase, "GET", "/authorization/roles/editor")
    assert status == 200
    assert "Bindings of this role: 3" in body
    assert body.count('aria-current="true"') >= 1
    assert body.count("pv-lists") == len(roles.PERMISSIONS)


@pytest.mark.asyncio
async def test_a_role_is_created_changed_renamed_and_deleted(showcase: Starlette) -> None:
    status, response, answer = await request(
        showcase, "POST", "/authorization/roles", headers=FORM, body=role_form()
    )
    assert status == 200
    assert response["hx-replace-url"] == "/authorization/roles/support"
    assert "Role support saved." in answer
    assert roles.ROLES["support"].permissions == ("chat:read", "chat:send")
    assert list(roles.ROLES)[-1] == "support"

    # a rename keeps its place and its bindings
    roles.BINDINGS.append(roles.Binding(member="Ada Lovelace", role="support"))
    status, response, _ = await request(
        showcase,
        "PUT",
        "/authorization/roles/support",
        headers=FORM,
        body=role_form(name="helpdesk", permissions=["chat:read", "chat:send", "files:read"]),
    )
    assert status == 200
    assert response["hx-replace-url"] == "/authorization/roles/helpdesk"
    assert list(roles.ROLES)[-1] == "helpdesk"
    assert "support" not in roles.ROLES
    assert roles.ROLES["helpdesk"].permissions == ("chat:read", "chat:send", "files:read")
    assert roles.bound("helpdesk") == 1

    status, response, answer = await request(showcase, "DELETE", "/authorization/roles/helpdesk")
    assert status == 200
    assert response["hx-replace-url"] == "/authorization/roles/auditor"
    assert "Role helpdesk deleted." in answer
    assert "helpdesk" not in roles.ROLES
    assert roles.bound("helpdesk") == 0


@pytest.mark.asyncio
async def test_a_set_with_none_checked_is_a_role_with_no_permission(showcase: Starlette) -> None:
    status, _, _ = await request(
        showcase,
        "POST",
        "/authorization/roles",
        headers=FORM,
        body=form_of(name="empty", **{"pv-lists": "permissions"}),
    )
    assert status == 200
    assert roles.ROLES["empty"].permissions == ()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("fields", "said"),
    [
        ({"name": ""}, "Enter a name"),
        ({"name": "Bad Name"}, "Use lowercase letters, digits and hyphens"),
        ({"name": "a" * 41}, "Use at most 40 characters"),
        ({"name": "editor"}, "A role of this name exists already"),
        ({"description": "d" * 121}, "Use at most 120 characters"),
        ({"permissions": ["chat:read", "nothing:at-all"]}, "Choose from the permissions listed"),
    ],
)
async def test_a_role_which_is_refused_is_the_editor_again_with_the_error(
    showcase: Starlette, fields: Mapping[str, str | Sequence[str]], said: str
) -> None:
    status, _, answer = await request(
        showcase, "POST", "/authorization/roles", headers=FORM, body=role_form(**fields)
    )
    assert status == 422
    assert said in answer
    assert "<form" in answer
    assert "nothing:at-all" not in answer
    assert list(roles.ROLES) == ["admin", "editor", "reviewer", "viewer", "auditor"]


@pytest.mark.parametrize(
    "target", ["", "/new", "/bindings", "/effective", "/roles/editor", "/roles/nothing"]
)
@pytest.mark.asyncio
async def test_every_page_of_the_authorization_marks_its_item_of_the_navigation(
    showcase: Starlette, target: str
) -> None:
    _, _, answer = await request(showcase, "GET", f"/authorization{target}")
    item = re.search(r'<a href="/authorization"[^>]*>', answer)
    assert item is not None
    assert 'aria-current="page"' in item[0]


@pytest.mark.asyncio
async def test_a_role_may_keep_its_own_name(showcase: Starlette) -> None:
    status, _, _ = await request(
        showcase,
        "PUT",
        "/authorization/roles/editor",
        headers=FORM,
        body=role_form(name="editor", description="Changed"),
    )
    assert status == 200
    assert roles.ROLES["editor"].description == "Changed"


@pytest.mark.asyncio
async def test_what_is_not_there_or_not_allowed_is_refused_without_a_change(
    showcase: Starlette,
) -> None:
    for method, target in (
        ("PUT", "/authorization/roles/nothing"),
        ("DELETE", "/authorization/roles/nothing"),
    ):
        status, _, _ = await request(showcase, method, target, headers=FORM, body=role_form())
        assert status == 404, target

    status, _, answer = await request(showcase, "DELETE", "/authorization/roles/admin")
    assert status == 409
    assert "A system role cannot be deleted." in answer
    assert "admin" in roles.ROLES
    status, _, _ = await request(showcase, "GET", "/authorization/panel/nothing")
    assert status == 404
    status, _, _ = await request(
        showcase, "POST", "/authorization/roles", headers=FORM, body=b"x" * 20_000
    )
    assert status == 413


@pytest.mark.asyncio
async def test_the_filter_keeps_the_role_which_is_open_current(showcase: Starlette) -> None:
    _, _, answer = await request(showcase, "GET", "/authorization/filter?filter=ED&role=editor")
    assert "editor" in answer
    assert "reviewer" not in answer
    assert 'aria-current="true"' in answer
    _, _, none = await request(showcase, "GET", "/authorization/filter?filter=zzz")
    assert "No role matches." in none


@pytest.mark.asyncio
async def test_the_effective_permissions_name_the_roles_which_grant_them(
    showcase: Starlette,
) -> None:
    assert roles.granting("audit:read") == ["admin", "auditor"]
    roles.ROLES.clear()
    roles.ROLES["empty"] = roles.Role(name="empty", description="", permissions=())
    _, _, answer = await request(showcase, "GET", "/authorization/effective")
    assert "No role" in answer
