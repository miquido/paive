import re
import string
import unicodedata
from bisect import bisect_left
from collections.abc import Callable, MutableMapping, MutableSequence, Sequence
from typing import Final, NamedTuple

from paive._context import state_of
from paive._hooks import SCROLL_CUE
from paive.components._base import TEXT_STYLES, accessible_name
from paive.components._data import TABLE, TABLE_WRAP, code_block
from paive.components._fields import CHECKBOX
from paive.markup import Child, MarkupError, Node, Rule, Style, Styles, check_url, htmx
from paive.texts import Texts

_TASK_INPUT: Final = 'li[data-task="true"] input'

# the look of rendered Markdown: a flowing text with the rhythm of a document. Lists, quotes,
# code and tables take the look of the other components; alignment of table cells is set by the
# attribute, which is more specific than the rule of the table
PROSE: Final = htmx.style(
    TEXT_STYLES["paragraph-medium"],
    overflow_wrap="anywhere",
    when={
        " > :first-child": {"margin-top": 0},
        " > :last-child": {"margin-bottom": 0},
        " p": {"margin": "0 0 0.5rem"},
        " h1": {**TEXT_STYLES["heading-large"], "margin": "1.25rem 0 0.5rem"},
        " h2": {**TEXT_STYLES["heading-medium"], "margin": "1.25rem 0 0.5rem"},
        " h3": {**TEXT_STYLES["heading-small"], "margin": "1rem 0 0.4rem"},
        # below the third level the heading is the body size, set apart by its weight (as base.css)
        " h4": {**TEXT_STYLES["paragraph-medium"], "font-weight": 600, "margin": "1rem 0 0.4rem"},
        " h5": {**TEXT_STYLES["paragraph-medium"], "font-weight": 600, "margin": "1rem 0 0.4rem"},
        " h6": {
            **TEXT_STYLES["paragraph-medium"],
            "font-weight": 600,
            "margin": "1rem 0 0.4rem",
            "color": "var(--pv-muted)",
        },
        " ul": {"margin": "0 0 0.5rem", "padding-left": "1.25rem"},
        " ol": {"margin": "0 0 0.5rem", "padding-left": "1.25rem"},
        " li > ul": {"margin-bottom": 0},
        " li > ol": {"margin-bottom": 0},
        " li > p": {"margin-bottom": "0.4rem"},
        " blockquote": {
            "margin": "0 0 0.5rem",
            "padding": "0 0 0 0.75rem",
            "border-left": "3px solid var(--pv-border)",
            "color": "var(--pv-muted)",
        },
        " hr": {"border": 0, "border-top": "1px solid var(--pv-border)", "margin": "1.25rem 0"},
        " code": {
            **TEXT_STYLES["code-medium"],
            "padding": "0 0.25rem",
            "background": "var(--pv-surface-2)",
            "border-radius": "var(--pv-radius-sm)",
        },
        " pre": {"margin": "0 0 0.5rem"},
        " pre code": {
            "padding": 0,
            "background": "none",
            "font-size": "inherit",
            "line-height": "inherit",
        },
        " a": {"color": "var(--pv-accent-fg)", "text-decoration": "underline"},
        " img": {"max-width": "100%", "height": "auto"},
        " table": {"margin": 0},
        # the heads are the small medium-weight labels of the design, a line under them and a
        # fainter one between the rows; the first column has no padding at its start
        " table th": {"font-weight": 500, "padding": "0.375rem 0.75rem"},
        " table td": {
            "padding": "0.375rem 0.75rem",
            "border-bottom-color": "var(--pv-surface-2)",
        },
        " table tr > :first-child": {"padding-left": 0},
        " table tbody tr:last-child td": {"border-bottom-width": 0},
        ' [data-align="right"]': {"text-align": "right", "font-variant-numeric": "tabular-nums"},
        ' [data-align="center"]': {"text-align": "center"},
        ' li[data-task="true"]': {"list-style": "none", "margin-left": "-1.25rem"},
        f" {_TASK_INPUT}": {
            "margin": "-0.25rem 0.25rem -0.25rem -0.25rem",
            "vertical-align": "middle",
        },
        " del": {"color": "var(--pv-muted)"},
    },
)

# the checkbox of a task list item is the ``CHECKBOX`` of the fields. A class on each item is more
# than a text of tasks only could afford (see the limit of ``markdown``), so the rules of
# ``CHECKBOX`` are written once for the inputs of the items, on the root of what ``markdown`` makes
# and before the margin of ``PROSE``, which they would overwrite
_TASK_CHECKBOX: Final = Style(
    rules=tuple(
        Rule(
            declarations=rule.declarations,
            suffix=f" {_TASK_INPUT}{rule.suffix}",
            condition=rule.condition,
        )
        for rule in CHECKBOX.rules
    )
)

# every style above, for the application to declare them
STYLES: Final = Styles.of(_TASK_CHECKBOX, PROSE)

# at most this many nested quotes and lists - what is nested deeper is text; the nesting of
# elements stays far below what the renderer allows
_MAX_BLOCK_DEPTH: Final = 8
# at most this many nested emphasis - deeper ones are written as the marks they are made of
_MAX_INLINE_DEPTH: Final = 12
# a link's destination and title are read within this many characters, which keeps a hostile text
# of many unfinished links from being read again and again
_LINK_SPAN: Final = 2048
# an inline text is put together of at most this many items (text, marks, links, code spans) - what
# comes after is plain text. The nodes of one element stay far below what the renderer accepts,
# whatever the text, and the output stays within a bound of its length
_MAX_INLINE_ITEMS: Final = 10_000
_PAIR: Final = 2  # the size of strong emphasis, of strikethrough, of the delimiter of a table
_HARD_BREAK: Final = 2  # trailing spaces which make a line break
_INDENTED: Final = 4  # spaces of indentation which make a block no more than a continuation
_THEMATIC_MARKS: Final = 3
_MAX_OFFSET: Final = 5
_LEVELS: Final = (htmx.h1, htmx.h2, htmx.h3, htmx.h4, htmx.h5, htmx.h6)

_FORBIDDEN: Final = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\ud800-\udfff]")
_LEADING: Final = re.compile(r"[ \t]*")
_FENCE: Final = re.compile(r" {0,3}(`{3,}|~{3,})(.*)")
_FENCE_END: Final = re.compile(r" {0,3}(`{3,}|~{3,})[ \t]*")
_HEADING: Final = re.compile(r" {0,3}(#{1,6})(?:[ \t]+|$)")
_QUOTE: Final = re.compile(r" {0,3}> ?")
_ITEM: Final = re.compile(r"( {0,3})(?:([-+*])|(\d{1,9})([.)]))( +|\t|$)")
_TASK: Final = re.compile(r"\[([ xX])\](?:[ \t]+|$)")
_DELIMITER_CELL: Final = re.compile(r":?-+:?")
_CELL_SPLIT: Final = re.compile(r"(?<!\\)\|")
_LANGUAGE: Final = re.compile(r"[\w+#.\-]{1,32}")
_SPECIAL: Final = re.compile(r"[\\`*_~\[\]!<\n]")
_RUN: Final = re.compile(r"\*+|_+|~+")
_TICKS: Final = re.compile(r"`+")
_ESCAPE: Final = re.compile(r"\\([!-/:-@\[-`{-~])")
_AUTOLINK: Final = re.compile(r"<([A-Za-z][A-Za-z0-9+.\-]{1,31}:[^\s<>]*)>")
_EMAIL: Final = re.compile(r"<([A-Za-z0-9._+\-]+@[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)*)>")
_LINK_TAIL: Final = re.compile(
    r"\(\s*(?:<(?P<angle>[^<>\n\\]*(?:\\.[^<>\n\\]*)*)>"
    r"|(?P<raw>(?:[^\s()\\]|\\.|\((?:[^\s()\\]|\\.)*\))*))"
    r"(?:\s+(?:\"(?P<double>[^\"\\]*(?:\\.[^\"\\]*)*)\""
    r"|'(?P<single>[^'\\]*(?:\\.[^'\\]*)*)'"
    r"|\((?P<paren>[^()\\]*(?:\\.[^()\\]*)*)\)))?\s*\)"
)
_PUNCTUATION: Final = frozenset(string.punctuation)
_REL: Final = "nofollow noopener noreferrer"


def _unescaped(value: str) -> str:
    return _ESCAPE.sub(r"\1", value)


def _is_space(char: str) -> bool:
    return char.isspace() or unicodedata.category(char) == "Zs"


def _is_punctuation(char: str) -> bool:
    return char in _PUNCTUATION or unicodedata.category(char)[0] in "PS"


class _Run:
    """A run of ``*``, ``_`` or ``~`` of the text, and what the matching made of it."""

    __slots__ = (
        "can_close",
        "can_open",
        "char",
        "closes",
        "count",
        "next",
        "opens",
        "previous",
        "remaining",
    )

    def __init__(self, char: str, count: int, *, can_open: bool, can_close: bool) -> None:
        self.char: str = char
        self.count: int = count
        self.remaining: int = count
        self.can_open: bool = can_open
        self.can_close: bool = can_close
        # the sizes of the elements opened here, innermost first, and closed here, innermost first
        self.opens: MutableSequence[int] = []
        self.closes: MutableSequence[int] = []
        self.previous: _Run | None = None
        self.next: _Run | None = None


class _Built(NamedTuple):
    """An inline node already made, and the text it stands for in an image's description."""

    node: Node
    plain: str


class _Bracket(NamedTuple):
    position: int  # of the opening bracket in the items
    runs: int  # how many runs there were before it
    serial: int
    image: bool


class _Frame:
    """An element of emphasis being filled, while the items are put together."""

    __slots__ = ("char", "children", "demoted", "plain", "size", "text")

    def __init__(
        self,
        size: int,
        char: str,
        children: MutableSequence[Node],
        plain: MutableSequence[str],
        text: MutableSequence[str],
        *,
        demoted: bool,
    ) -> None:
        self.size: int = size
        self.char: str = char
        self.children: MutableSequence[Node] = children
        self.plain: MutableSequence[str] = plain
        self.text: MutableSequence[str] = text
        self.demoted: bool = demoted

    def add_text(self, value: str) -> None:
        self.text.append(value)
        self.plain.append(value)

    def add_node(self, built: _Built) -> None:
        self.flush()
        self.children.append(built.node)
        self.plain.append(built.plain)

    def flush(self) -> None:
        if self.text:
            self.children.append("".join(self.text))
            self.text.clear()


type _Item = str | _Run | _Built

_EMPHASIS: Final = {1: htmx.em, 2: htmx.strong}


def _unlink(run: _Run) -> None:
    if run.previous is not None:
        run.previous.next = run.next

    if run.next is not None:
        run.next.previous = run.previous


def _opener_for(closer: _Run, floor: _Run | None) -> _Run | None:
    opener: _Run | None = closer.previous
    while opener is not None and opener is not floor:
        if (
            opener.char == closer.char
            and opener.can_open
            and opener.remaining > 0
            # the rule of three: a run which can open and close matches the other only when the
            # lengths do not add up to a multiple of three
            and not (
                (closer.can_open or opener.can_close)
                and closer.count % 3 != 0
                and (opener.count + closer.count) % 3 == 0
            )
            and (closer.char != "~" or opener.remaining == closer.remaining == _PAIR)
        ):
            return opener

        opener = opener.previous

    return None


def _match_emphasis(runs: Sequence[_Run]) -> None:
    # CommonMark's way: closers look back for an opener, and where one is not found, the next of
    # the same kind does not look past where this one did - which keeps it linear
    for index, run in enumerate(runs):
        run.previous = runs[index - 1] if index else None
        run.next = runs[index + 1] if index + 1 < len(runs) else None

    floors: MutableMapping[tuple[str, bool, int], _Run | None] = {}
    closer: _Run | None = runs[0] if runs else None
    while closer is not None:
        if not closer.can_close:
            closer = closer.next
            continue

        key = (closer.char, closer.can_open, closer.count % 3)
        opener = _opener_for(closer, floors.get(key))
        if opener is None:
            floors[key] = closer.previous
            following = closer.next
            if not closer.can_open:
                _unlink(closer)

            closer = following
            continue

        size = _PAIR if opener.remaining >= _PAIR and closer.remaining >= _PAIR else 1
        opener.opens.append(size)
        closer.closes.append(size)
        opener.remaining -= size
        closer.remaining -= size
        # whatever lay between the two is no emphasis any more
        opener.next = closer
        closer.previous = opener
        if opener.remaining == 0:
            _unlink(opener)

        if closer.remaining == 0:
            following = closer.next
            _unlink(closer)
            closer = following


def _open(frames: MutableSequence[_Frame], size: int, char: str) -> None:
    top = frames[-1]
    if len(frames) > _MAX_INLINE_DEPTH:
        # too deep - the marks stay as text, and the matching close writes them as such
        top.add_text(char * size)
        frames.append(_Frame(size, char, top.children, top.plain, top.text, demoted=True))
        return

    top.flush()
    frames.append(_Frame(size, char, [], [], [], demoted=False))


def _close(frames: MutableSequence[_Frame], size: int, char: str) -> None:
    frame = frames.pop()
    top = frames[-1]
    if frame.demoted:
        top.add_text(char * size)
        return

    frame.flush()
    element = htmx.del_ if char == "~" else _EMPHASIS[size]
    top.add_node(_Built(element(*frame.children), "".join(frame.plain)))


def _put_together(items: Sequence[_Item]) -> tuple[Sequence[Node], str]:
    frames: MutableSequence[_Frame] = [_Frame(0, "", [], [], [], demoted=False)]
    for item in items:
        if isinstance(item, str):
            frames[-1].add_text(item)
        elif isinstance(item, _Built):
            frames[-1].add_node(item)
        else:
            for size in item.closes:
                _close(frames, size, item.char)

            if item.remaining:
                frames[-1].add_text(item.char * item.remaining)

            for size in reversed(item.opens):
                _open(frames, size, item.char)

    root = frames[0]
    root.flush()
    return tuple(root.children), "".join(root.plain)


class _Inline:
    """The inline content of one text: one pass over it, with a stack of the runs of emphasis
    marks and one of the open brackets, which are put together when they are closed."""

    def __init__(self, text: str, *, images: bool, breaks: bool) -> None:
        self.text: str = text
        self.images: bool = images
        self.breaks: bool = breaks
        self.items: MutableSequence[_Item] = []
        self.runs: MutableSequence[_Run] = []
        self.brackets: MutableSequence[_Bracket] = []
        self.buffer: MutableSequence[str] = []
        self.serial: int = 0
        # links do not hold links: openers made before the last link are spent
        self.spent_before: int = 0
        self.ticks: MutableMapping[int, MutableSequence[int]] | None = None

    def parse(self) -> Sequence[Node]:
        text = self.text
        size = len(text)
        position = 0
        while position < size:
            found = _SPECIAL.search(text, position)
            if found is None or len(self.items) >= _MAX_INLINE_ITEMS:
                self.buffer.append(text[position:])
                break

            start = found.start()
            chunk = text[position:start]
            char = found.group()
            if char == "\n":
                kept = chunk.rstrip(" ")
                self.buffer.append(kept)
                if self.breaks or len(chunk) - len(kept) >= _HARD_BREAK:
                    self._hard_break()
                else:
                    self.buffer.append("\n")

                position = start + 1
                continue

            self.buffer.append(chunk)
            position = self._special(char, start)

        self._flush()
        _match_emphasis(self.runs)
        return _put_together(self.items)[0]

    def _flush(self) -> None:
        if self.buffer:
            self.items.append("".join(self.buffer))
            self.buffer.clear()

    def _hard_break(self) -> None:
        self._flush()
        self.items.append(_Built(htmx.br(), " "))

    def _special(self, char: str, start: int) -> int:
        match char:
            case "\\":
                return self._escape(start)

            case "`":
                return self._code(start)

            case "*" | "_" | "~":
                return self._emphasis(start)

            case "[" | "!":
                return self._bracket(char, start)

            case "]":
                return self._closing(start)

            case _:
                return self._autolink(start)

    def _bracket(self, char: str, start: int) -> int:
        if char == "[":
            return self._opening(start, start + 1, image=False)

        if self.text.startswith("![", start):
            return self._opening(start, start + 2, image=True)

        self.buffer.append("!")
        return start + 1

    def _escape(self, start: int) -> int:
        following = self.text[start + 1 : start + 2]
        if following == "\n":
            self._hard_break()
            return start + 2

        if following and following in _PUNCTUATION:
            self.buffer.append(following)
            return start + 2

        self.buffer.append("\\")
        return start + 1

    def _backtick_runs(self) -> MutableMapping[int, MutableSequence[int]]:
        if self.ticks is None:
            positions: MutableMapping[int, MutableSequence[int]] = {}
            for found in _TICKS.finditer(self.text):
                positions.setdefault(found.end() - found.start(), []).append(found.start())

            self.ticks = positions

        return self.ticks

    def _code(self, start: int) -> int:
        ticks = _TICKS.match(self.text, start)
        if ticks is None:  # a backtick is what was found
            raise MarkupError("Markdown reading went wrong")

        length = ticks.end() - start
        candidates = self._backtick_runs().get(length, ())
        index = bisect_left(candidates, ticks.end())
        if index == len(candidates):
            self.buffer.append(ticks.group())
            return ticks.end()

        content = self.text[ticks.end() : candidates[index]].replace("\n", " ")
        if content.startswith(" ") and content.endswith(" ") and content.strip(" "):
            content = content[1:-1]

        self._flush()
        self.items.append(_Built(htmx.code(content), content))
        return candidates[index] + length

    def _emphasis(self, start: int) -> int:
        text = self.text
        marks = _RUN.match(text, start)
        if marks is None:  # a mark is what was found
            raise MarkupError("Markdown reading went wrong")

        end = marks.end()
        char = text[start]
        if char == "~" and end - start != _PAIR:
            self.buffer.append(marks.group())
            return end

        before = text[start - 1] if start else " "
        after = text[end] if end < len(text) else " "
        after_space, before_space = _is_space(after), _is_space(before)
        after_punctuation, before_punctuation = _is_punctuation(after), _is_punctuation(before)
        left = not after_space and (not after_punctuation or before_space or before_punctuation)
        right = not before_space and (not before_punctuation or after_space or after_punctuation)
        if char == "_":
            opens = left and (not right or before_punctuation)
            closes = right and (not left or after_punctuation)
        else:
            opens, closes = left, right

        if not opens and not closes:
            self.buffer.append(marks.group())
            return end

        self._flush()
        run = _Run(char, end - start, can_open=opens, can_close=closes)
        self.runs.append(run)
        self.items.append(run)
        return end

    def _opening(self, start: int, end: int, *, image: bool) -> int:
        self._flush()
        self.items.append(self.text[start:end])
        self.serial += 1
        self.brackets.append(_Bracket(len(self.items) - 1, len(self.runs), self.serial, image))
        return end

    def _closing(self, start: int) -> int:
        self._flush()
        end = start + 1
        if not self.brackets:
            self.buffer.append("]")
            return end

        opener = self.brackets.pop()
        tail = (
            _LINK_TAIL.match(self.text, end, min(len(self.text), end + _LINK_SPAN))
            if self.text.startswith("(", end)
            and (opener.image or opener.serial > self.spent_before)
            else None
        )
        if tail is None:
            self.buffer.append("]")
            return end

        self._link(opener, tail)
        return tail.end()

    def _link(self, opener: _Bracket, tail: re.Match[str]) -> None:
        inner = self.items[opener.position + 1 :]
        runs = self.runs[opener.runs :]
        _match_emphasis(runs)
        children, plain = _put_together(inner)
        del self.items[opener.position :]
        del self.runs[opener.runs :]
        destination = _unescaped(
            tail.group("angle") if tail.group("angle") is not None else tail.group("raw") or ""
        )
        title = next(
            (
                _unescaped(found)
                for found in (tail.group("double"), tail.group("single"), tail.group("paren"))
                if found is not None
            ),
            None,
        )
        if opener.image:
            self.items.append(self._image(destination, plain, title))
            return

        self.spent_before = self.serial
        self.items.append(self._anchor(destination, children, plain, title))

    def _image(self, source: str, alt: str, title: str | None) -> _Item:
        if self.images and _image_url(source):
            return _Built(htmx.img(src=source, alt=alt, title=title, loading="lazy"), alt)

        return alt

    def _anchor(
        self,
        destination: str,
        children: Sequence[Node],
        plain: str,
        title: str | None,
    ) -> _Item:
        url = _link_url(destination)
        if url is None:
            return _Built(htmx.fragment(*children), plain)

        return _Built(htmx.a(*children, href=url, title=title, rel=_REL), plain)

    def _autolink(self, start: int) -> int:
        found = _AUTOLINK.match(self.text, start)
        url = found.group(1) if found else None
        if found is None:
            found = _EMAIL.match(self.text, start)
            url = f"mailto:{found.group(1)}" if found else None

        if found is None or (target := _link_url(url or "")) is None:
            self.buffer.append("<")
            return start + 1

        shown = found.group(1)
        self._flush()
        self.items.append(_Built(htmx.a(shown, href=target, rel=_REL), shown))
        return found.end()


def _link_url(url: str) -> str | None:
    if not url:
        return None

    try:
        return check_url(url, "link", what="Link")

    except MarkupError:
        return None


def _image_url(url: str) -> bool:
    # https and the site's own addresses - not the embedded images, nor addresses relative to
    # the page the text is shown in
    if not (url.startswith("https://") or (url.startswith("/") and not url.startswith("//"))):
        return False

    try:
        check_url(url, "image", what="Image")

    except MarkupError:
        return False

    return True


def _inline(text: str, *, images: bool, breaks: bool) -> Sequence[Node]:
    return _Inline(text, images=images, breaks=breaks).parse()


class _Paragraph(NamedTuple):
    # its text is read when the block is built, as a tight list shows it without the paragraph
    text: str


type _Block = Node | _Paragraph


class _Marker(NamedTuple):
    ordered: bool
    kind: str  # the bullet, or the delimiter after the number
    number: int
    width: int  # where the content of the item begins
    rest: str


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def _cut(line: str, width: int) -> str:
    return line[min(width, _indent(line)) :]


def _marker(line: str) -> _Marker | None:
    found = _ITEM.match(line)
    if found is None:
        return None

    _, bullet, number, delimiter, gap = found.groups()
    start = found.start(5)  # where the gap after the mark begins
    rest = line[found.end() :]
    if not rest.strip():
        width, rest = start + 1, ""

    elif len(gap) > _INDENTED:
        # five or more spaces make the content an indented code, which is not read: one is the gap
        width, rest = start + 1, line[start + 1 :]

    else:
        width = start + len(gap)

    return _Marker(
        ordered=bullet is None,
        kind=bullet or delimiter,
        number=int(number) if number else 0,
        width=width,
        rest=rest,
    )


def _is_thematic(line: str) -> bool:
    if _indent(line) >= _INDENTED:
        return False

    marks = line.replace(" ", "").replace("\t", "")
    return (
        len(marks) >= _THEMATIC_MARKS and marks[0] in "-*_" and marks.count(marks[0]) == len(marks)
    )


def _same_list(line: str, first: _Marker) -> bool:
    marker = _marker(line)
    return (
        marker is not None
        and marker.ordered == first.ordered
        and marker.kind == first.kind
        and not _is_thematic(line)
    )


def _is_blank(line: str) -> bool:
    return _LEADING.fullmatch(line) is not None


def _cells(line: str) -> Sequence[str]:
    stripped = line.strip()
    if stripped.startswith("|"):
        stripped = stripped[1:]

    if stripped.endswith("|") and not stripped.endswith("\\|"):
        stripped = stripped[:-1]

    return tuple(cell.strip().replace("\\|", "|") for cell in _CELL_SPLIT.split(stripped))


def _alignments(line: str) -> Sequence[str | None] | None:
    if "|" not in line or _indent(line) >= _INDENTED:
        return None

    cells = _cells(line)
    if not all(_DELIMITER_CELL.fullmatch(cell) for cell in cells):
        return None

    return tuple(
        "center"
        if cell.startswith(":") and cell.endswith(":")
        else "right"
        if cell.endswith(":")
        else None
        for cell in cells
    )


def _is_table(lines: Sequence[str], index: int) -> bool:
    return (
        index + 1 < len(lines)
        and "|" in lines[index]
        and _indent(lines[index]) < _INDENTED
        and (alignments := _alignments(lines[index + 1])) is not None
        and len(alignments) == len(_cells(lines[index]))
    )


def _language(info: str) -> str | None:
    words = info.split(None, 1)
    return words[0] if words and _LANGUAGE.fullmatch(words[0]) else None


def _heading_text(rest: str) -> str:
    text = rest.strip(" \t")
    if text.endswith("#"):
        stripped = text.rstrip("#")
        if not stripped:
            return ""

        if stripped[-1] in " \t":
            return stripped.rstrip(" \t")

    return text


class _Document:
    """The blocks of a text, read line by line; what is nested is read again as lines of its own,
    to the depth which is allowed."""

    def __init__(
        self, *, offset: int, images: bool, breaks: bool, table_label: str, copy: bool
    ) -> None:
        self.offset: int = offset
        self.copy: bool = copy
        self.table_label: str = table_label
        # the tables read so far, in the order of the text: each one after the first is numbered
        self.tables: int = 0
        self.images: bool = images
        self.breaks: bool = breaks

    def inline(self, text: str) -> Sequence[Node]:
        return _inline(text, images=self.images, breaks=self.breaks)

    def blocks(self, lines: Sequence[str], depth: int) -> tuple[Sequence[_Block], bool]:
        # whether a blank line lay between two of the blocks - it makes a list loose
        found: MutableSequence[_Block] = []
        gap = False
        blank = False
        index = 0
        while index < len(lines):
            if _is_blank(lines[index]):
                blank = True
                index += 1
                continue

            gap = gap or (blank and bool(found))
            blank = False
            block, index = self._block(lines, index, depth)
            found.append(block)

        return found, gap

    def build(self, block: _Block, *, tight: bool = False) -> Child:
        if isinstance(block, _Paragraph):
            children = self.inline(block.text)
            return children if tight else htmx.p(*children)

        return block

    def _block(self, lines: Sequence[str], index: int, depth: int) -> tuple[_Block, int]:
        for read in (self._fence, self._heading, self._thematic, self._quote, self._list):
            found = read(lines, index, depth)
            if found is not None:
                return found

        if _is_table(lines, index):
            return self._table(lines, index)

        return self._paragraph(lines, index, depth)

    def _fence(self, lines: Sequence[str], index: int, depth: int) -> tuple[_Block, int] | None:
        del depth
        opening = _FENCE.fullmatch(lines[index])
        if opening is None:
            return None

        mark, info = opening.groups()
        if mark[0] == "`" and "`" in info:
            return None

        indent = _indent(lines[index])
        content: MutableSequence[str] = []
        index += 1
        while index < len(lines):
            closing = _FENCE_END.fullmatch(lines[index])
            if closing is not None and closing[1][0] == mark[0] and len(closing[1]) >= len(mark):
                index += 1
                break

            content.append(_cut(lines[index], indent))
            index += 1

        return (
            code_block("\n".join(content), language=_language(info), copy=self.copy),
            index,
        )

    def _heading(self, lines: Sequence[str], index: int, depth: int) -> tuple[_Block, int] | None:
        del depth
        found = _HEADING.match(lines[index])
        if found is None:
            return None

        level = min(len(found.group(1)) + self.offset, 6)
        text = _heading_text(lines[index][found.end() :])
        return _LEVELS[level - 1](*self.inline(text)), index + 1

    def _thematic(self, lines: Sequence[str], index: int, depth: int) -> tuple[_Block, int] | None:
        del depth
        return (htmx.hr(), index + 1) if _is_thematic(lines[index]) else None

    def _quote(self, lines: Sequence[str], index: int, depth: int) -> tuple[_Block, int] | None:
        if depth >= _MAX_BLOCK_DEPTH or _QUOTE.match(lines[index]) is None:
            return None

        inner: MutableSequence[str] = []
        while index < len(lines):
            found = _QUOTE.match(lines[index])
            if found is None:
                break

            inner.append(lines[index][found.end() :])
            index += 1

        blocks, _ = self.blocks(inner, depth + 1)
        return htmx.blockquote(*(self.build(block) for block in blocks)), index

    def _list(self, lines: Sequence[str], index: int, depth: int) -> tuple[_Block, int] | None:
        first = _marker(lines[index])
        if depth >= _MAX_BLOCK_DEPTH or first is None or _is_thematic(lines[index]):
            return None

        items: MutableSequence[Sequence[_Block]] = []
        loose = False
        while True:
            content, end = self._item(lines, index, _marker(lines[index]) or first)
            blocks, gap = self.blocks(content, depth + 1)
            items.append(blocks)
            loose = loose or gap
            index = end
            follower = end
            while follower < len(lines) and _is_blank(lines[follower]):
                follower += 1

            # blank lines after the last item belong to what follows the list
            if follower >= len(lines) or not _same_list(lines[follower], first):
                break

            loose = loose or follower > end
            index = follower

        built = tuple(self._list_item(blocks, tight=not loose) for blocks in items)
        if first.ordered:
            return htmx.ol(*built, start=first.number if first.number != 1 else None), index

        return htmx.ul(*built), index

    def _item(self, lines: Sequence[str], index: int, marker: _Marker) -> tuple[Sequence[str], int]:
        content: MutableSequence[str] = [marker.rest]
        index += 1
        end = index
        while index < len(lines):
            line = lines[index]
            if _is_blank(line):
                index += 1
                continue

            if _indent(line) < marker.width:
                break

            content.extend([""] * (index - end))
            content.append(_cut(line, marker.width))
            index += 1
            end = index

        return content, end

    def _list_item(self, blocks: Sequence[_Block], *, tight: bool) -> Node:
        if blocks and isinstance(blocks[0], _Paragraph):
            task = _TASK.match(blocks[0].text)
            if task is not None and blocks[0].text[task.end() :].strip():
                label = htmx.label(
                    htmx.input(type="checkbox", checked=task.group(1) != " ", disabled=True),
                    *self.inline(blocks[0].text[task.end() :]),
                )
                first = label if tight else htmx.p(label)
                return htmx.li(
                    first,
                    *(self.build(block, tight=tight) for block in blocks[1:]),
                    data={"task": "true"},
                )

        return htmx.li(*(self.build(block, tight=tight) for block in blocks))

    def _interrupts(self, lines: Sequence[str], index: int) -> bool:
        line = lines[index]
        if _is_blank(line):
            return True

        if _FENCE.fullmatch(line) or _HEADING.match(line) or _QUOTE.match(line):
            return True

        if _is_thematic(line):
            return True

        marker = _marker(line)
        if (
            marker is not None
            and marker.rest.strip()
            and (not marker.ordered or marker.number == 1)
        ):
            return True

        return _is_table(lines, index)

    def _paragraph(self, lines: Sequence[str], index: int, depth: int) -> tuple[_Block, int]:
        del depth
        text: MutableSequence[str] = [lines[index].lstrip(" \t")]
        index += 1
        while index < len(lines) and not self._interrupts(lines, index):
            text.append(lines[index].lstrip(" \t"))
            index += 1

        return _Paragraph("\n".join(text).rstrip(" \t")), index

    def _table(self, lines: Sequence[str], index: int) -> tuple[Node, int]:
        head = _cells(lines[index])
        aligned = _alignments(lines[index + 1]) or ()
        rows: MutableSequence[Sequence[str]] = []
        index += 2
        while index < len(lines) and not self._ends_table(lines[index]):
            cells = _cells(lines[index])
            rows.append(cells[: len(head)])
            index += 1

        def cell(tag: Callable[..., Node], text: str, column: int, **extra: str) -> Node:
            align = aligned[column]
            return tag(
                *self.inline(text),
                data={"align": align} if align else None,
                **extra,
            )

        table = htmx.table(
            htmx.thead(
                htmx.tr(
                    *(cell(htmx.th, text, column, scope="col") for column, text in enumerate(head))
                )
            ),
            htmx.tbody(
                *(
                    htmx.tr(*(cell(htmx.td, text, column) for column, text in enumerate(row)))
                    for row in rows
                )
            )
            if rows
            else None,
            css=TABLE,
        )
        # a table which scrolls is reached by keyboard only when its wrapper takes the focus, and
        # one without a name is announced as nothing: a named region, as in ``table``. The regions
        # of a text are told apart by number - "Table", "Table 2", "Table 3" - as the text is read
        # once, so the first does not know whether others follow
        self.tables += 1
        name: str = self.table_label if self.tables == 1 else f"{self.table_label} {self.tables}"
        return (
            htmx.div(
                table,
                css=TABLE_WRAP,
                data={SCROLL_CUE: ""},
                role="region",
                aria_label=name,
                tabindex=0,
            ),
            index,
        )

    def _ends_table(self, line: str) -> bool:
        return (
            _is_blank(line)
            or _FENCE.fullmatch(line) is not None
            or _HEADING.match(line) is not None
            or _QUOTE.match(line) is not None
            or _is_thematic(line)
        )


def _normalized(text: str) -> Sequence[str]:
    lines: MutableSequence[str] = []
    for line in (
        _FORBIDDEN.sub("\ufffd", text).replace("\r\n", "\n").replace("\r", "\n").split("\n")
    ):
        # a tab in the indentation counts as the spaces up to the next stop of four
        indent = len(line) - len(line.lstrip(" \t"))
        lines.append(
            line[:indent].expandtabs(_INDENTED) + line[indent:] if "\t" in line[:indent] else line
        )

    return lines


def markdown(
    text: str,
    *,
    heading_offset: int = 1,
    images: bool = False,
    breaks: bool = False,
    max_length: int = 200_000,
    table_label: str | None = None,
    copy: bool = False,
) -> Node:
    """A safe rendering of Markdown, for text which comes from users.

    Raw HTML is never read: it is shown as text. Links are checked as the library checks any
    address and become text where one is refused; they open nothing of their own and carry
    ``rel="nofollow noopener noreferrer"``. Images are shown only with ``images=True``, and
    only from ``https`` or the site's own addresses, lazily loaded; otherwise they show their
    description as text. See ``images`` for what showing them risks.

    Supported are ATX headings, paragraphs with soft and hard line breaks (two trailing spaces or
    a backslash), emphasis, strong emphasis and ``~~strikethrough~~``, code spans, fenced code
    (the first word of the info string is the ``data-language`` of the code, nothing is
    highlighted), block quotes, bullet and ordered lists (an ordered one keeps its first number;
    nested by indentation; tight or loose), task list items (``[ ]``, ``[x]``: disabled
    checkboxes, inside the label of the item), thematic breaks, tables (alignment included, the
    head cells are column headers), backslash escapes, ``<https://...>`` and ``<mail@...>``
    autolinks and inline links with an optional title.

    A row of a table has the cells it is written with, at most as many as the head has; short
    rows are not padded.

    Not supported, and shown as the text they are: indented code blocks (indented text is a
    paragraph), setext headings (``===`` and ``---`` under a line), reference-style links and
    their definitions, raw HTML, footnotes, bare addresses without ``<>``, lazy continuation of
    quotes and list items (a continuation line has to be indented, or marked by ``>``), and
    HTML entities (``&amp;`` stays as written, shown as written). A link is read when its
    destination and title are no longer than 2048 characters, its destination has at most one
    level of parentheses and an empty one is text. Quotes and lists nest to 8 levels, emphasis to
    12; what is nested deeper is shown as text.

    A text of inline content (a paragraph, a heading, a cell) is read for its first 10 000 items -
    pieces of text, emphasis marks, links, code spans; what follows is shown as plain text. So a
    text within ``max_length`` never fails for the number of its nodes, and the output stays within
    about 12 times the length of the text (task list items are the densest) - a limit of
    ``max_length`` is also a limit of the size of the page it makes.

    Parameters
    ----------
    text : str
        The Markdown. Control characters are replaced by U+FFFD.
    heading_offset : int
        Added to the level of every heading, from 0 to 5, so the page's own h1 stays the only one:
        with the default ``1`` a ``#`` is an ``h2``. Levels past ``h6`` are ``h6``.
    images : bool
        Whether images are shown. It is an opt-in with consequences: an image from the site's own
        address makes the reader's browser send an authenticated, same-site ``GET`` to a path the
        author of the text chose (it may have side effects on a careless endpoint), and an
        ``https`` image tells its host that, when and from where the text was read - tracking.
        Turn it on for text whose authors you trust with that, not for anonymous input.
    breaks : bool
        Whether a soft line break (a newline within a paragraph) is a ``br`` - the way chat
        messages are written, with Shift+Enter. Otherwise it is whitespace, as in CommonMark.
    max_length : int
        The longest text accepted, in characters.
    table_label : str | None
        The name of the region each table of the text is wrapped in: it scrolls, so it takes the
        focus and needs a name; ``Texts.markdown_table_label`` when not given. The tables after
        the first are told apart by their number in the text: "Table", "Table 2", "Table 3".
    copy : bool
        Whether each fenced code block has a copy button under it, as ``code_block(copy=True)``
        gives it - with its words, ``Texts.code_block_copy_label`` and
        ``Texts.code_block_copied_label``. Code spans are not given one.

    Returns
    -------
    Node
        A container styled by ``PROSE``, which is declared with the styles of the components.

    Raises
    ------
    MarkupError
        When the text is longer than ``max_length`` or the offset is out of range.
    """
    if len(text) > max_length:
        raise MarkupError(f"Markdown is longer than {max_length} characters")

    if not 0 <= heading_offset <= _MAX_OFFSET:
        raise MarkupError("The offset of headings has to be from 0 to 5")

    if table_label is None:
        table_label = state_of(Texts).markdown_table_label

    table_label = accessible_name(table_label, what="A table label")

    document = _Document(
        offset=heading_offset,
        images=images,
        breaks=breaks,
        table_label=table_label,
        copy=copy,
    )
    blocks, _ = document.blocks(_normalized(text), 0)
    return htmx.div(*(document.build(block) for block in blocks), css=[PROSE, _TASK_CHECKBOX])
