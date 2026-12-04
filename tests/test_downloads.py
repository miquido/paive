from collections.abc import AsyncGenerator, Mapping, MutableSequence, Sequence
from pathlib import Path
from typing import Final

import pytest
from haiway import State, ValidationError, ctx
from haiway.starlette import StreamResponse
from starlette.exceptions import HTTPException
from starlette.requests import Request
from starlette.responses import FileResponse, Response
from starlette.routing import Mount, Route

from paive import Download as DownloadAnswer
from paive import Endpoint, download_response, ui, update
from paive.markup import MarkupError, render
from tests._asgi import Serve, call
from tests.test_telemetry import Recorder

_FIXED: Final[Mapping[str, str]] = {
    "Cache-Control": "no-store",
    "X-Content-Type-Options": "nosniff",
    "Content-Security-Policy": "default-src 'none'; sandbox",
}


def _disposition(response: Response, /) -> str:
    return response.headers["Content-Disposition"]


# -- the name


def test_an_ascii_name_is_written_plain_and_whole() -> None:
    response = download_response(b"x", filename="report.csv")
    assert _disposition(response) == (
        "attachment; filename=\"report.csv\"; filename*=UTF-8''report.csv"
    )


def test_a_name_of_another_language_has_a_plain_name_and_the_whole_one() -> None:
    response = download_response(b"x", filename="Müller Übersicht.pdf")
    assert _disposition(response) == (
        'attachment; filename="Muller Ubersicht.pdf"; '
        "filename*=UTF-8''M%C3%BCller%20%C3%9Cbersicht.pdf"
    )
    # headers carry latin-1 only: the whole value is ASCII
    assert _disposition(response).isascii()


def test_a_name_with_no_ascii_stem_gets_a_fixed_stem_in_the_plain_name() -> None:
    assert 'filename="download.pdf"' in _disposition(download_response(b"x", filename="日本語.pdf"))
    assert 'filename="download"' in _disposition(download_response(b"x", filename="日本語"))
    assert "filename*=UTF-8''%E6%97%A5%E6%9C%AC%E8%AA%9E.pdf" in _disposition(
        download_response(b"x", filename="日本語.pdf")
    )


def test_quotes_semicolons_and_percent_signs_are_encoded_not_refused() -> None:
    response = download_response(b"x", filename='a "b"; 100%.txt')
    assert _disposition(response) == (
        "attachment; filename=\"a _b__ 100_.txt\"; filename*=UTF-8''a%20%22b%22%3B%20100%25.txt"
    )


@pytest.mark.parametrize(
    "name",
    [
        "",
        ".",
        "..",
        "a/b.txt",
        "../a.txt",
        "a\\b.txt",
        "a\x00b.txt",
        "a\nb.txt",
        "a\rb.txt",
        "a\tb.txt",
        "a\x7fb.txt",
        "a\x85b.txt",
        "a\u200bb.txt",
        "a\u202eb.txt",
        "a\ud800b.txt",
        "   ",
        "\u00a0\t",
        "...",
    ],
)
def test_a_name_which_is_no_plain_name_is_refused(name: str) -> None:
    with pytest.raises(MarkupError):
        download_response(b"x", filename=name)


def test_the_joiners_of_scripts_and_emoji_are_part_of_a_name() -> None:
    response = download_response(b"x", filename="a\u200d\u200cb.txt")
    assert "filename*=UTF-8''a%E2%80%8D%E2%80%8Cb.txt" in _disposition(response)


def test_the_plain_name_loses_what_folding_turns_into_a_separator_or_a_quote() -> None:
    # the full width characters fold to ``/``, ``"`` and ``;``, which are replaced afterwards
    response = download_response(b"x", filename="a\uff0fb\uff02c\uff1bd.txt")
    assert 'filename="a_b_c_d.txt"' in _disposition(response)


def test_the_plain_name_has_no_trailing_dots_and_keeps_the_stem_rule() -> None:
    assert 'filename="report"' in _disposition(download_response(b"x", filename="report.."))
    assert 'filename="download.txt"' in _disposition(download_response(b"x", filename=" .txt"))
    assert 'filename="download"' in _disposition(download_response(b"x", filename="日本語."))


# -- the type


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("a.csv", "text/csv"),
        ("a.pdf", "application/pdf"),
        ("a.json", "application/json"),
        ("a.unknownext", "application/octet-stream"),
        ("noextension", "application/octet-stream"),
        # a compressed file is not of the type inside it
        ("a.tar.gz", "application/octet-stream"),
        ("a#1?.pdf", "application/pdf"),
    ],
)
def test_the_type_comes_from_the_name_and_is_never_guessed_from_the_content(
    name: str, expected: str
) -> None:
    assert download_response(b"x", filename=name).headers["Content-Type"] == expected


def test_a_given_type_wins_over_the_name() -> None:
    response = download_response(b"x", filename="a.csv", media_type="application/x-custom")
    assert response.headers["Content-Type"] == "application/x-custom"


def test_a_bad_type_is_refused() -> None:
    with pytest.raises(MarkupError):
        download_response(b"x", filename="a.csv", media_type="text/csv\r\nX-Evil: 1")


# -- the content


def test_bytes_are_sent_whole_with_their_length_and_no_charset() -> None:
    response = download_response(b"a,b\n", filename="a.csv")
    assert response.body == b"a,b\n"
    assert response.headers["Content-Length"] == "4"
    # the type of a text file, written as it is: bytes are not claimed to be UTF-8
    assert response.headers["Content-Type"] == "text/csv"


def test_text_is_utf8_and_says_so() -> None:
    response = download_response("zażółć\n", filename="a.csv")
    assert response.body == "zażółć\n".encode()
    assert response.headers["Content-Length"] == str(len("zażółć\n".encode()))
    assert response.headers["Content-Type"] == "text/csv; charset=utf-8"


def test_text_of_a_given_type_with_a_charset_keeps_it() -> None:
    response = download_response("x", filename="a.txt", media_type="text/plain; charset=utf-8")
    assert response.headers["Content-Type"] == "text/plain; charset=utf-8"


@pytest.mark.parametrize(
    "media_type",
    ["text/plain; charset=latin-1", 'text/csv; charset="iso-8859-2"', "text/csv;CHARSET=utf-16"],
)
def test_text_is_always_utf8_so_a_type_naming_another_charset_is_refused(
    media_type: str,
) -> None:
    with pytest.raises(MarkupError, match="UTF-8"):
        download_response("x", filename="a.txt", media_type=media_type)


def test_bytes_may_be_of_any_charset() -> None:
    response = download_response(b"x", filename="a.txt", media_type="text/plain; charset=latin-1")
    assert response.headers["Content-Type"] == "text/plain; charset=latin-1"


async def _chunks(*chunks: bytes, failing: bool = False) -> AsyncGenerator[bytes]:
    for chunk in chunks:
        yield chunk

    if failing:
        raise RuntimeError("the source broke")


class Marker(State):
    value: str


@pytest.mark.asyncio
async def test_chunks_are_streamed_in_the_scope_of_the_request() -> None:
    async def source() -> AsyncGenerator[bytes]:
        # the state of the scope is read while the body is produced, after the handler returned
        yield b"one,"
        yield ctx.state(Marker).value.encode()

    async with ctx.scope("test", Marker(value="two")):
        response = download_response(source(), filename="a.csv")

    assert isinstance(response, StreamResponse)
    async with ctx.scope("test", Marker(value="two")):
        body = b"".join([bytes(chunk) async for chunk in response.body_iterator])  # pyright: ignore[reportArgumentType]

    assert body == b"one,two"
    assert response.headers["Content-Type"] == "text/csv"
    assert "Content-Length" not in response.headers


@pytest.mark.asyncio
async def test_any_async_iterable_of_chunks_is_accepted() -> None:
    class Source:
        def __aiter__(self) -> AsyncGenerator[bytes]:
            return _chunks(b"a", b"b")

    async with ctx.scope("test"):
        response = download_response(Source(), filename="a.bin")
        body = b"".join([bytes(chunk) async for chunk in response.body_iterator])  # pyright: ignore[reportArgumentType, reportAttributeAccessIssue]

    assert body == b"ab"


@pytest.mark.asyncio
async def test_a_failure_of_the_source_ends_the_transfer_with_the_failure() -> None:
    async with ctx.scope("test"):
        response = download_response(_chunks(b"first", failing=True), filename="a.bin")
        received: MutableSequence[bytes] = []
        with pytest.raises(RuntimeError, match="the source broke"):
            async for chunk in response.body_iterator:  # pyright: ignore[reportAttributeAccessIssue]
                received.append(bytes(chunk))  # pyright: ignore[reportArgumentType]

    assert received == [b"first"]


class Closable:
    """An async iterable which is no generator: it can be closed, and tells when it was."""

    def __init__(self) -> None:
        self.closed = False
        self._chunks = _chunks(b"one", b"two", b"three")

    def __aiter__(self) -> AsyncGenerator[bytes]:
        return self._chunks

    async def aclose(self) -> None:
        self.closed = True
        await self._chunks.aclose()


@pytest.mark.asyncio
async def test_an_iterable_is_closed_when_the_client_goes_away() -> None:
    source = Closable()
    async with ctx.scope("test"):
        response = download_response(source, filename="a.bin")
        body = response.body_iterator  # pyright: ignore[reportAttributeAccessIssue]
        assert bytes(await anext(body)) == b"one"
        await body.aclose()

    assert source.closed


@pytest.mark.asyncio
async def test_an_iterable_is_closed_when_it_is_read_to_the_end() -> None:
    source = Closable()
    async with ctx.scope("test"):
        response = download_response(source, filename="a.bin")
        _ = [chunk async for chunk in response.body_iterator]  # pyright: ignore[reportAttributeAccessIssue]

    assert source.closed


@pytest.mark.asyncio
async def test_a_generator_is_given_as_it_is_and_closed_with_the_response() -> None:
    finished: MutableSequence[str] = []

    async def source() -> AsyncGenerator[bytes]:
        try:
            yield b"one"
            yield b"two"

        finally:
            finished.append("closed")

    generator = source()
    async with ctx.scope("test"):
        response = download_response(generator, filename="a.bin")
        body = response.body_iterator  # pyright: ignore[reportAttributeAccessIssue]
        assert body is generator
        assert bytes(await anext(body)) == b"one"
        await body.aclose()

    assert finished == ["closed"]


def test_a_file_is_sent_by_starlette_with_the_headers_of_the_library(tmp_path: Path) -> None:
    path = tmp_path / "stored-name.dat"
    path.write_bytes(b"0123456789")

    response = download_response(path, filename="report.pdf")

    assert isinstance(response, FileResponse)
    assert response.headers["Content-Type"] == "application/pdf"
    assert response.headers["Accept-Ranges"] == "bytes"
    assert _disposition(response) == (
        "attachment; filename=\"report.pdf\"; filename*=UTF-8''report.pdf"
    )


def test_a_file_is_typed_by_the_name_it_is_sent_as_not_by_the_one_on_disk(tmp_path: Path) -> None:
    path = tmp_path / "blob"
    path.write_bytes(b"a,b")

    assert download_response(path, filename="x.csv").headers["Content-Type"] == "text/csv"


def test_a_missing_file_is_a_not_found_when_built_not_an_error_at_send(tmp_path: Path) -> None:
    with pytest.raises(HTTPException) as caught:
        download_response(tmp_path / "gone.csv", filename="a.csv")

    assert caught.value.status_code == 404


def test_a_directory_is_not_a_file(tmp_path: Path) -> None:
    with pytest.raises(HTTPException) as caught:
        download_response(tmp_path, filename="a.csv")

    assert caught.value.status_code == 404


@pytest.mark.asyncio
async def test_a_file_answers_ranges_and_a_missing_one_the_error_page(
    serve: Serve, tmp_path: Path
) -> None:
    path = tmp_path / "data.bin"
    path.write_bytes(b"0123456789")

    async def present(request: Request) -> Response:
        return download_response(path, filename="data.bin")

    async def missing(request: Request) -> Response:
        return download_response(tmp_path / "gone.bin", filename="gone.bin")

    app = await serve([Route("/present", present), Route("/missing", missing)])

    status, headers, body = await call(app, "GET", "/present", headers={"Range": "bytes=2-5"})
    assert status == 206
    assert body == b"2345"
    assert headers["content-range"] == "bytes 2-5/10"
    assert "etag" in headers
    assert headers["content-disposition"].startswith('attachment; filename="data.bin"')
    for name, value in _FIXED.items():
        assert headers[name.lower()] == value

    status, _, _ = await call(app, "GET", "/missing")
    assert status == 404


# -- what every download carries


@pytest.mark.asyncio
async def test_every_kind_of_content_carries_the_fixed_headers(tmp_path: Path) -> None:
    path = tmp_path / "a.bin"
    path.write_bytes(b"x")

    async with ctx.scope("test"):
        responses: Sequence[Response] = [
            download_response(b"x", filename="a.bin"),
            download_response("x", filename="a.bin"),
            download_response(_chunks(b"x"), filename="a.bin"),
            download_response(path, filename="a.bin"),
        ]

    for response in responses:
        for name, value in _FIXED.items():
            assert response.headers[name] == value
        assert _disposition(response).startswith("attachment; ")


@pytest.mark.asyncio
async def test_a_download_records_its_kind_once() -> None:
    recorder = Recorder()
    async with ctx.scope("test", observability=recorder.observability()):
        download_response(b"x", filename="a.bin")
        download_response(_chunks(b"x"), filename="a.bin")

    assert recorder.attributes == [
        {"paive.response.kind": "download"},
        {"paive.response.kind": "download"},
    ]


@pytest.mark.asyncio
async def test_a_refused_download_records_nothing() -> None:
    recorder = Recorder()
    async with ctx.scope("test", observability=recorder.observability()):
        with pytest.raises(MarkupError):
            download_response(b"x", filename="")

    assert recorder.attributes == []


# -- the component and the answer


async def export(request: Request) -> Response:
    return download_response(b"a", filename="a.csv")


async def listed(request: Request) -> Response:
    return Response("listed")


async def submitted(request: Request) -> Response:
    return Response("submitted")


def _routes() -> Sequence[Route]:
    return [
        Route("/export", export),
        Route("/export/{kind}", export),
        Route("/listed", listed, methods=["POST"]),
        Route("/submitted", submitted, methods=["POST"]),
    ]


async def _rendered(serve: Serve, build: object) -> str:
    async def page(request: Request) -> Response:
        assert callable(build)
        try:
            return Response(render(build()))

        except MarkupError as error:
            return Response(f"ERROR {error}", status_code=500)

    app = await serve([*_routes(), Route("/page", page)])
    _, _, content = await call(app, "GET", "/page")
    return content.decode()


@pytest.mark.asyncio
async def test_the_button_is_a_download_link_to_a_route_which_takes_get(serve: Serve) -> None:
    html = await _rendered(serve, lambda: ui.download_button("Export", endpoint=export))

    assert html.startswith("<a ")
    assert 'href="/export"' in html
    assert " download" in html
    assert "Export" in html
    # the download icon, by default
    assert "<svg" in html


@pytest.mark.asyncio
async def test_the_button_can_go_without_its_icon_and_takes_the_look_of_a_button(
    serve: Serve,
) -> None:
    html = await _rendered(
        serve,
        lambda: ui.download_button("Export", endpoint=export, icon=None, variant="primary"),
    )

    assert "<svg" not in html
    assert "pv-" in html


@pytest.mark.asyncio
async def test_the_button_carries_the_query_of_an_endpoint(serve: Serve) -> None:
    html = await _rendered(
        serve,
        lambda: ui.download_button(
            "Export", endpoint=Endpoint(export, kind="csv", query={"year": 2026})
        ),
    )

    assert 'href="/export/csv?year=2026"' in html


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "url", ["https://elsewhere.example/file", "//elsewhere.example/file", "javascript:alert(1)"]
)
async def test_the_button_refuses_an_address_of_another_origin(serve: Serve, url: str) -> None:
    html = await _rendered(serve, lambda: ui.download_button("Export", endpoint=url))

    assert html.startswith("ERROR ")


@pytest.mark.asyncio
async def test_the_button_refuses_a_route_which_takes_no_get(serve: Serve) -> None:
    html = await _rendered(serve, lambda: ui.download_button("Export", endpoint=submitted))

    assert "ERROR The route '/submitted' takes post, not 'get'" in html


@pytest.mark.asyncio
async def test_the_button_takes_an_id_and_data(serve: Serve) -> None:
    html = await _rendered(
        serve,
        lambda: ui.download_button(
            "Export", endpoint="/export", id="export-button", data={"kind": "csv"}
        ),
    )

    assert 'id="export-button"' in html
    assert 'data-kind="csv"' in html


@pytest.mark.asyncio
async def test_the_answer_fires_the_download_event_with_the_address(serve: Serve) -> None:
    async def handler(request: Request) -> Response:
        return update(
            ui.toast("Export ready"),
            navigate=DownloadAnswer(endpoint=Endpoint(export, kind="csv", query={"y": 1})),
        )

    app = await serve([*_routes(), Route("/go", handler, methods=["POST"])])
    status, headers, body = await call(app, "POST", "/go")

    assert status == 200
    assert headers["hx-trigger"] == '{"pv:download":{"url":"/export/csv?y=1"}}'
    assert "Export ready" in body.decode()
    assert headers["hx-reswap"] == "none"


@pytest.mark.asyncio
async def test_the_answer_may_be_a_navigation_alone(serve: Serve) -> None:
    async def handler(request: Request) -> Response:
        return update(navigate=DownloadAnswer(endpoint=export))

    app = await serve([*_routes(), Route("/go", handler, methods=["POST"])])
    status, headers, body = await call(app, "POST", "/go")

    assert status == 200
    assert body == b""
    assert headers["hx-trigger"] == '{"pv:download":{"url":"/export"}}'


@pytest.mark.asyncio
async def test_the_download_does_not_replace_what_changed_announces(serve: Serve) -> None:
    async def handler(request: Request) -> Response:
        return update(navigate=DownloadAnswer(endpoint="/export"), changed="exports")

    app = await serve([*_routes(), Route("/go", handler, methods=["POST"])])
    _, headers, _ = await call(app, "POST", "/go")

    assert headers["hx-trigger"] == '{"exports:changed":{},"pv:download":{"url":"/export"}}'


@pytest.mark.asyncio
async def test_the_address_is_written_below_the_mount_and_the_root_path(serve: Serve) -> None:
    async def handler(request: Request) -> Response:
        return update(navigate=DownloadAnswer(endpoint=export))

    app = await serve([Mount("/m", routes=[Route("/export", export), Route("/go", handler)])])
    _, headers, _ = await call(app, "GET", "/ext/m/go", root_path="/ext")

    assert headers["hx-trigger"] == '{"pv:download":{"url":"/ext/m/export"}}'


@pytest.mark.parametrize(
    "url",
    ["https://elsewhere.example/file", "//elsewhere.example/file", "javascript:alert(1)", "a b"],
)
def test_a_text_address_of_another_origin_is_refused_when_the_answer_is_made(url: str) -> None:
    # checked at construction, as the address of a ``Redirect`` is
    with pytest.raises(ValidationError):
        DownloadAnswer(endpoint=url)


@pytest.mark.asyncio
async def test_a_route_which_takes_no_get_is_refused_by_the_answer(serve: Serve) -> None:
    async def handler(request: Request) -> Response:
        try:
            return update(navigate=DownloadAnswer(endpoint=submitted))

        except MarkupError as error:
            return Response(f"ERROR {error}", status_code=500)

    app = await serve([*_routes(), Route("/go", handler)])
    status, _, body = await call(app, "GET", "/go")

    assert status == 500
    assert b"takes post, not 'get'" in body


def test_an_update_with_neither_a_change_nor_a_navigation_is_still_refused() -> None:
    with pytest.raises(MarkupError, match="at least one change, or a navigation"):
        update()


@pytest.mark.asyncio
async def test_a_handler_is_resolved_and_checked_when_update_is_called(serve: Serve) -> None:
    async def handler(request: Request) -> Response:
        answer = DownloadAnswer(endpoint=export)
        return update(navigate=answer)

    app = await serve([*_routes(), Route("/go", handler)])
    status, headers, _ = await call(app, "GET", "/go")

    assert status == 200
    assert headers["hx-trigger"] == '{"pv:download":{"url":"/export"}}'
