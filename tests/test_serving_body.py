"""``read_body`` and ``read_form`` cap what they hold in memory, not only what they parse."""

from collections.abc import Iterable, MutableMapping, MutableSequence, Sequence
from time import perf_counter
from typing import Any
from urllib.parse import parse_qsl

import pytest
from starlette.exceptions import HTTPException
from starlette.requests import Request

from paive import MultipartForm, read_body, read_form, read_form_values, read_multipart
from paive._bodies import _grouped  # pyright: ignore[reportPrivateUsage]

pytestmark = pytest.mark.asyncio


class Stream:
    """A request body arriving in chunks, counting what has been taken from it."""

    def __init__(self, chunks: Iterable[bytes]) -> None:
        self._chunks: Sequence[bytes] = list(chunks)
        self.taken: int = 0

    async def receive(self) -> MutableMapping[str, Any]:
        if self.taken >= len(self._chunks):
            return {"type": "http.request", "body": b"", "more_body": False}

        chunk: bytes = self._chunks[self.taken]
        self.taken += 1
        return {"type": "http.request", "body": chunk, "more_body": self.taken < len(self._chunks)}


def request_of(
    stream: Stream,
    *,
    length: str | None = None,
    content_type: str | None = "application/x-www-form-urlencoded",
) -> Request:
    headers: MutableSequence[tuple[bytes, bytes]] = []
    if content_type is not None:
        headers.append((b"content-type", content_type.encode()))

    if length is not None:
        headers.append((b"content-length", length.encode()))

    return Request(
        {"type": "http", "method": "POST", "path": "/", "headers": headers},
        stream.receive,
    )


async def test_a_body_up_to_the_limit_is_read() -> None:
    stream = Stream([b"abc", b"de", b"f"])
    assert await read_body(request_of(stream), limit=6) == b"abcdef"
    assert stream.taken == 3


async def test_an_empty_body_is_read() -> None:
    assert await read_body(request_of(Stream([])), limit=0) == b""


async def test_a_declared_oversize_body_is_refused_without_reading() -> None:
    stream = Stream([b"abc"])
    assert await read_body(request_of(stream, length="7"), limit=6) is None
    assert stream.taken == 0


@pytest.mark.parametrize("declared", ["-1", "many", "", "1.5", "0x10"])
async def test_a_content_length_which_is_not_a_size_is_refused_without_reading(
    declared: str,
) -> None:
    stream = Stream([b"abc"])
    assert await read_body(request_of(stream, length=declared), limit=6) is None
    assert stream.taken == 0


async def test_an_undeclared_oversize_body_is_refused_as_soon_as_it_exceeds_the_limit() -> None:
    stream = Stream([b"abcd"] * 1000)
    assert await read_body(request_of(stream), limit=6) is None
    # never more than the limit and one chunk - the other chunks were not taken
    assert stream.taken == 2


async def test_a_lying_content_length_does_not_widen_the_limit() -> None:
    stream = Stream([b"abcd"] * 1000)
    assert await read_body(request_of(stream, length="3"), limit=6) is None
    assert stream.taken == 2


async def test_a_form_is_parsed_and_the_last_value_wins() -> None:
    stream = Stream([b"a=1&b=2&a=3"])
    assert await read_form(request_of(stream), limit=100) == {"a": "3", "b": "2"}


async def test_blank_values_are_dropped_unless_kept() -> None:
    assert await read_form(request_of(Stream([b"a=&b=2"])), limit=100) == {"b": "2"}
    assert await read_form(request_of(Stream([b"a=&b=2"])), limit=100, keep_blank_values=True) == {
        "a": "",
        "b": "2",
    }


async def test_a_form_with_invalid_utf8_is_read_with_replacements() -> None:
    form = await read_form(request_of(Stream([b"a=%FF&b=\xff"])), limit=100)
    assert form is not None
    assert form["a"] == "�"
    assert form["b"] == "�"


async def test_an_oversize_form_is_refused() -> None:
    stream = Stream([b"a=bcd", b"&e=fgh"] * 100)
    assert await read_form(request_of(stream), limit=8) is None
    assert stream.taken == 2


def multipart(*parts: bytes, boundary: str = "BND") -> tuple[bytes, str]:
    body = b"".join(b"--" + boundary.encode() + b"\r\n" + part + b"\r\n" for part in parts)
    return body + b"--" + boundary.encode() + b"--\r\n", f"multipart/form-data; boundary={boundary}"


def multipart_request(body: bytes, content_type: str | None) -> Request:
    headers: MutableSequence[tuple[bytes, bytes]] = [(b"content-length", str(len(body)).encode())]
    if content_type is not None:
        headers.append((b"content-type", content_type.encode()))

    return Request(
        {"type": "http", "method": "POST", "path": "/", "headers": headers},
        Stream([body]).receive,
    )


async def test_read_form_values_keeps_every_value_of_a_key() -> None:
    stream = Stream([b"tags=a&tags=b&name=x&blank="])
    request = request_of(stream)
    assert await read_form_values(request, limit=100) == {"tags": ("a", "b"), "name": ("x",)}
    kept = await read_form_values(
        request_of(Stream([b"a=&a=1"])), limit=100, keep_blank_values=True
    )
    assert kept == {"a": ("", "1")}
    assert await read_form_values(request_of(Stream([b"x" * 50])), limit=10) is None


async def test_read_multipart_reads_fields_and_files() -> None:
    body, content_type = multipart(
        b'Content-Disposition: form-data; name="title"\r\n\r\nHello \xc3\xa9',
        b'Content-Disposition: form-data; name="tag"\r\n\r\na',
        b'Content-Disposition: form-data; name="tag"\r\n\r\nb',
        b'Content-Disposition: form-data; name="doc"; filename="a.txt"\r\n'
        b"Content-Type: text/plain\r\n\r\nline1\r\nline2",
        b'Content-Disposition: form-data; name="doc"; filename="b.bin"\r\n'
        b"Content-Type: application/octet-stream\r\n\r\n\x00\xff",
    )
    form = await read_multipart(multipart_request(body, content_type), limit=10_000)
    assert form is not None
    assert form.fields == {"title": ("Hello é",), "tag": ("a", "b")}
    first, second = form.files["doc"]
    assert (first.name, first.filename, first.content_type) == ("doc", "a.txt", "text/plain")
    assert first.data == b"line1\r\nline2"
    assert second.data == b"\x00\xff"


async def test_read_multipart_keeps_the_limit_of_read_body() -> None:
    body, content_type = multipart(b'Content-Disposition: form-data; name="a"\r\n\r\n' + b"x" * 500)
    assert await read_multipart(multipart_request(body, content_type), limit=100) is None


@pytest.mark.parametrize(
    "content_type",
    [None, "application/json", "multipart/form-data", "multipart/mixed; boundary=BND"],
)
async def test_read_multipart_refuses_a_body_which_is_no_multipart_form(
    content_type: str | None,
) -> None:
    body, _ = multipart(b'Content-Disposition: form-data; name="a"\r\n\r\nx')
    with pytest.raises(HTTPException) as caught:
        await read_multipart(multipart_request(body, content_type), limit=10_000)

    assert caught.value.status_code == 400


@pytest.mark.parametrize(
    "body",
    [
        b"",
        b"garbage without any boundary",
        # no closing boundary
        b'--BND\r\nContent-Disposition: form-data; name="a"\r\n\r\nx',
        # a part without a name
        b"--BND\r\nContent-Disposition: form-data\r\n\r\nx\r\n--BND--\r\n",
        # a part which is no form-data
        b'--BND\r\nContent-Disposition: attachment; name="a"\r\n\r\nx\r\n--BND--\r\n',
        # a nested multipart
        b'--BND\r\nContent-Disposition: form-data; name="a"\r\n'
        b"Content-Type: multipart/mixed; boundary=IN\r\n\r\n"
        b'--IN\r\nContent-Disposition: form-data; name="b"\r\n\r\ny\r\n--IN--\r\n--BND--\r\n',
    ],
)
async def test_read_multipart_refuses_malformed_bodies(body: bytes) -> None:
    with pytest.raises(HTTPException) as caught:
        await read_multipart(
            multipart_request(body, "multipart/form-data; boundary=BND"), limit=10_000
        )

    assert caught.value.status_code == 400


async def test_read_multipart_refuses_too_many_parts() -> None:
    body, content_type = multipart(
        *(b'Content-Disposition: form-data; name="a"\r\n\r\nx' for _ in range(1001))
    )
    with pytest.raises(HTTPException) as caught:
        await read_multipart(multipart_request(body, content_type), limit=1_000_000)

    assert caught.value.status_code == 400


async def test_a_form_of_many_repeated_values_of_one_key_is_grouped_in_linear_time() -> None:
    body = b"&".join(b"k=v" for _ in range(100_000))
    started = perf_counter()
    grouped = _grouped(parse_qsl(body.decode(), max_num_fields=100_000))
    assert perf_counter() - started < 1
    assert len(grouped["k"]) == 100_000
    assert isinstance(grouped["k"], tuple)


async def test_read_form_values_keeps_the_order_of_a_key() -> None:
    assert await read_form_values(request_of(Stream([b"a=1&b=2&a=3&a=4"])), limit=100) == {
        "a": ("1", "3", "4"),
        "b": ("2",),
    }


async def test_a_form_of_too_many_fields_is_refused() -> None:
    many = b"&".join(b"a=1" for _ in range(1001))
    for read in (read_form, read_form_values):
        with pytest.raises(HTTPException) as caught:
            await read(request_of(Stream([many])), limit=1_000_000)

        assert caught.value.status_code == 400

    allowed = b"&".join(b"a=1" for _ in range(1000))
    assert await read_form_values(request_of(Stream([allowed])), limit=1_000_000) is not None


async def read_multipart_of(*parts: bytes) -> MultipartForm | None:
    body, content_type = multipart(*parts)
    return await read_multipart(multipart_request(body, content_type), limit=1_000_000)


async def test_parts_are_counted_before_the_parser_runs() -> None:
    # more delimiters than parts can ever be allowed: refused without parsing - which would
    # otherwise find them malformed for another reason
    body = b"--BND\r\n" * 1002
    with pytest.raises(HTTPException) as caught:
        await read_multipart(
            multipart_request(body, "multipart/form-data; boundary=BND"), limit=1_000_000
        )

    assert caught.value.status_code == 400
    assert caught.value.detail == "Malformed form: too many parts"


async def test_a_boundary_in_quotes_is_counted_as_the_parser_reads_it() -> None:
    body = b"--a b\r\n" * 1002
    with pytest.raises(HTTPException) as caught:
        await read_multipart(
            multipart_request(body, 'multipart/form-data; boundary="a b"'), limit=1_000_000
        )

    assert caught.value.detail == "Malformed form: too many parts"


async def test_a_form_of_the_most_parts_is_read() -> None:
    form = await read_multipart_of(
        *(b'Content-Disposition: form-data; name="a"\r\n\r\nx' for _ in range(1000))
    )
    assert form is not None
    assert len(form.fields["a"]) == 1000


async def test_a_part_nested_deeply_is_refused_with_400_not_500() -> None:
    depth = 1500
    inner = b'Content-Disposition: form-data; name="a"\r\n\r\nx'
    for level in reversed(range(depth)):
        boundary = f"L{level}".encode()
        inner = (
            b'Content-Disposition: form-data; name="n"\r\n'
            b"Content-Type: multipart/mixed; boundary=" + boundary + b"\r\n\r\n"
            b"--" + boundary + b"\r\n" + inner + b"\r\n--" + boundary + b"--"
        )

    with pytest.raises(HTTPException) as caught:
        await read_multipart_of(inner)

    assert caught.value.status_code == 400


async def test_a_nested_multipart_part_is_refused_by_its_content_type() -> None:
    with pytest.raises(HTTPException) as caught:
        await read_multipart_of(
            b'Content-Disposition: form-data; name="a"\r\n'
            b"Content-Type: multipart/mixed\r\n\r\nplain text, no boundary"
        )

    assert caught.value.status_code == 400


@pytest.mark.parametrize("encoding", ["base64", "quoted-printable", "x-uuencode", "BASE64"])
async def test_a_part_with_a_content_transfer_encoding_is_refused(encoding: str) -> None:
    with pytest.raises(HTTPException) as caught:
        await read_multipart_of(
            b'Content-Disposition: form-data; name="a"\r\n'
            b"Content-Transfer-Encoding: " + encoding.encode() + b"\r\n\r\nYQ=="
        )

    assert caught.value.status_code == 400


@pytest.mark.parametrize("encoding", ["7bit", "8BIT", "Binary"])
async def test_a_part_with_an_identity_transfer_encoding_is_read(encoding: str) -> None:
    form = await read_multipart_of(
        b'Content-Disposition: form-data; name="a"\r\n'
        b"Content-Transfer-Encoding: " + encoding.encode() + b"\r\n\r\nYQ=="
    )
    assert form is not None
    assert form.fields == {"a": ("YQ==",)}


@pytest.mark.parametrize(
    "disposition",
    [
        b"filename=\"plain.txt\"; filename*=UTF-8''%C3%A9.txt",
        b"filename*=UTF-8''%C3%A9.txt; filename=\"plain.txt\"",
    ],
)
async def test_an_encoded_filename_wins_over_the_plain_one(disposition: bytes) -> None:
    form = await read_multipart_of(
        b'Content-Disposition: form-data; name="f"; ' + disposition + b"\r\n\r\nx"
    )
    assert form is not None
    assert form.files["f"][0].filename == "é.txt"


async def test_a_file_input_with_no_file_chosen_is_left_out() -> None:
    form = await read_multipart_of(
        b'Content-Disposition: form-data; name="empty"; filename=""\r\n'
        b"Content-Type: application/octet-stream\r\n\r\n",
        b'Content-Disposition: form-data; name="doc"; filename="a.txt"\r\n\r\nx',
        b'Content-Disposition: form-data; name="empty"; filename="zero.txt"\r\n\r\n',
    )
    assert form is not None
    assert form.fields == {}
    assert "doc" in form.files
    # a named file which is empty is still a file
    assert [file.filename for file in form.files["empty"]] == ["zero.txt"]


async def refused_multipart(
    body: bytes, content_type: str = "multipart/form-data; boundary=BND"
) -> None:
    with pytest.raises(HTTPException) as caught:
        await read_multipart(multipart_request(body, content_type), limit=10_000_000)

    assert caught.value.status_code == 400


@pytest.mark.parametrize(
    "headers",
    [
        b"Content-Disposition: form-data; name=\"f\"; filename*=utf\x00-8''y.txt",
        b"Content-Disposition: form-data; name=\"f\"; filename*=nosuchcharset''y.txt",
        b'Content-Disposition: form-data; name="f"\r\nContent-Type: text/plain; x*\r\n'
        b"Content-Type: text/plain",
        b'Content-Disposition: form-data; name="f"; filename="a\x00b"',
        b'Content-Disposition: form-data; name="f"; filename="a\nb"',
        b"Content-Disposition: form-data; name=\"f\"; filename*=UTF-8''a%00b",
        b"Content-Disposition: form-data; name=\"f\"; filename*=UTF-8''a%0Ab",
        b'Content-Disposition: form-data; name="f"\r\nContent-Disposition: form-data; name="g"',
    ],
)
async def test_headers_which_are_refused_are_a_400(headers: bytes) -> None:
    body, _ = multipart(headers + b"\r\n\r\nx")
    await refused_multipart(body)


@pytest.mark.parametrize(
    "content_type",
    [
        "multipart/form-data; boundary=é",
        "multipart/form-data; boundary*=utf-8''%C3%A9",
        "multipart/form-data; boundary=;Bboundary*",
        "multipart/form-data; boundary=" + "b" * 71,
        "multipart/form-data; boundary=",
    ],
)
async def test_a_content_type_with_an_unreadable_boundary_is_a_400(content_type: str) -> None:
    await refused_multipart(
        b'--BND\r\nContent-Disposition: form-data; name="a"\r\n\r\nx\r\n--BND--', content_type
    )


async def test_a_nested_multipart_of_many_parts_is_refused_without_parsing_it() -> None:
    inner = b"".join(
        b'--I\r\nContent-Disposition: form-data; name="x"\r\n\r\ny\r\n' for _ in range(30_000)
    )
    body, _ = multipart(
        b'Content-Disposition: form-data; name="n"\r\n'
        b"Content-Type: multipart/mixed; boundary=I\r\n\r\n" + inner + b"--I--"
    )
    started = perf_counter()
    await refused_multipart(body)
    assert perf_counter() - started < 0.2


async def test_a_header_block_of_many_parameters_is_refused_before_it_is_parsed() -> None:
    params = b"; ".join(b"p%d=1" % number for number in range(50_000))
    body, _ = multipart(b'Content-Disposition: form-data; name="f"; ' + params + b"\r\n\r\nx")
    started = perf_counter()
    await refused_multipart(body)
    assert perf_counter() - started < 0.2


async def test_a_header_block_at_the_limit_is_read() -> None:
    padding = b"x" * 8000
    form = await read_multipart_of(
        b'Content-Disposition: form-data; name="f"\r\nX-Padding: ' + padding + b"\r\n\r\nv"
    )
    assert form is not None
    assert form.fields == {"f": ("v",)}


async def test_a_part_with_only_a_content_type_name_is_a_field() -> None:
    form = await read_multipart_of(
        b'Content-Disposition: form-data; name="f"\r\n'
        b'Content-Type: text/plain; name="z.txt"\r\n\r\nv'
    )
    assert form is not None
    assert form.fields == {"f": ("v",)}
    assert form.files == {}


async def test_a_quoted_semicolon_does_not_make_a_filename() -> None:
    form = await read_multipart_of(
        b"Content-Disposition: form-data; name=\"f; filename*=utf-8''evil\r\n\r\nv"
    )
    assert form is not None
    assert form.files == {}


async def test_an_empty_encoded_filename_falls_back_to_the_plain_one() -> None:
    form = await read_multipart_of(
        b'Content-Disposition: form-data; name="f"; filename*=UTF-8\'\'; filename="a.txt"\r\n\r\nv'
    )
    assert form is not None
    assert form.files["f"][0].filename == "a.txt"


async def test_a_binary_file_survives_the_split_byte_for_byte() -> None:
    data = bytes(range(256)) * 3 + b"\r\n--BN\r\nFrom x\r\n\r"
    form = await read_multipart_of(
        b'Content-Disposition: form-data; name="f"; filename="b.bin"\r\n\r\n' + data
    )
    assert form is not None
    assert form.files["f"][0].data == data
    assert form.files["f"][0].content_type == "text/plain"


@pytest.mark.parametrize(
    "headers",
    [
        b'Content-Disposition: form-data; name="f"; filename*',
        b'Content-Disposition: form-data; name="f"\r\nContent-Type: text/plain; x*',
    ],
)
async def test_parameters_without_a_value_are_read_and_never_fail(headers: bytes) -> None:
    form = await read_multipart_of(headers + b"\r\n\r\nx")
    assert form is not None
    assert len(form.fields) + len(form.files) == 1


async def test_names_and_filenames_written_raw_in_utf8_are_read() -> None:
    form = await read_multipart_of(
        'Content-Disposition: form-data; name="zażółć"; filename="żółw.txt"\r\n\r\nx'.encode(),
        'Content-Disposition: form-data; name="imię"\r\n\r\nJan'.encode(),
    )
    assert form is not None
    assert form.files["zażółć"][0].filename == "żółw.txt"
    assert form.fields == {"imię": ("Jan",)}


async def test_headers_which_are_not_utf8_are_a_400() -> None:
    body, _ = multipart(b'Content-Disposition: form-data; name="\xff\xfe"\r\n\r\nx')
    await refused_multipart(body)


async def test_a_backslash_is_a_character_and_a_quote_ends_the_string() -> None:
    form = await read_multipart_of(
        b'Content-Disposition: form-data; name="x\\"; filename="y.txt"\r\n\r\nv'
    )
    assert form is not None
    assert list(form.files) == ["x\\"]
    assert form.files["x\\"][0].filename == "y.txt"
    assert form.fields == {}


async def test_an_escaped_quote_is_read_back_and_no_other_escape_is() -> None:
    form = await read_multipart_of(
        b'Content-Disposition: form-data; name="a%22b"; filename="c%22d%0Ae"\r\n\r\nv'
    )
    assert form is not None
    assert form.files['a"b'][0].filename == 'c"d%0Ae'


@pytest.mark.parametrize(
    "headers",
    [
        b'Content-Disposition: form-data; name="a"; name="b"',
        b'Content-Disposition: form-data; name="a"; filename="b"; filename="c"',
        b'Content-Disposition: form-data; name="a\x01b"',
        b'Content-Disposition: form-data; name="a\x7fb"',
        b'Content-Disposition: form-data; name="a"\nX: y',
        b'Content-Disposition: form-data; name="a"\rX: y',
        b'Content-Disposition: form-data; name="a"\n\nX: y',
    ],
)
async def test_ambiguous_or_control_headers_are_a_400(headers: bytes) -> None:
    body, _ = multipart(headers + b"\r\n\r\nx")
    await refused_multipart(body)


async def test_a_defect_without_text_still_gives_a_reason() -> None:
    body, _ = multipart(b"Content-Disposition form-data; name=a\r\n\r\nx")
    with pytest.raises(HTTPException) as caught:
        await read_multipart(
            multipart_request(body, "multipart/form-data; boundary=BND"), limit=1_000
        )

    assert caught.value.status_code == 400
    assert caught.value.detail.strip() != "Malformed form:"


async def test_many_parts_with_long_headers_are_refused_quickly() -> None:
    header = b'Content-Disposition: form-data; name="a"\r\nX: ' + b"x" * 8000
    body, _ = multipart(*(header + b"\r\n\r\nv" for _ in range(1000)))
    started = perf_counter()
    await refused_multipart(body)
    assert perf_counter() - started < 0.2


async def test_many_parts_of_ordinary_headers_are_parsed_quickly() -> None:
    started = perf_counter()
    form = await read_multipart_of(
        *(b'Content-Disposition: form-data; name="a"\r\n\r\nv' for _ in range(1000))
    )
    assert form is not None
    assert perf_counter() - started < 0.2


@pytest.mark.parametrize("read", [read_form, read_form_values])
@pytest.mark.parametrize(
    "content_type",
    ["multipart/form-data; boundary=x", "text/plain", "application/json", "application/x-www-form"],
)
async def test_a_form_reader_refuses_a_body_which_is_not_urlencoded(
    read: Any, content_type: str
) -> None:
    stream = Stream([b"a=1"])
    with pytest.raises(HTTPException) as caught:
        await read(request_of(stream, content_type=content_type), limit=100)

    assert caught.value.status_code == 400
    assert caught.value.detail == "Malformed form: not urlencoded"
    # refused by the header, before the body is read
    assert stream.taken == 0


@pytest.mark.parametrize("read", [read_form, read_form_values])
async def test_a_form_reader_refuses_a_body_without_a_content_type(read: Any) -> None:
    with pytest.raises(HTTPException) as caught:
        await read(request_of(Stream([b"a=1"]), content_type=None), limit=100)

    assert caught.value.detail == "Malformed form: not urlencoded"


@pytest.mark.parametrize("read", [read_form, read_form_values])
async def test_a_form_reader_accepts_parameters_and_an_empty_body_without_a_content_type(
    read: Any,
) -> None:
    typed = request_of(
        Stream([b"a=1"]), content_type="Application/X-WWW-Form-Urlencoded; charset=UTF-8"
    )
    assert await read(typed, limit=100) is not None
    assert await read(request_of(Stream([]), content_type=None), limit=100) == {}
