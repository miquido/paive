"""What a browser sends from the controls of a page, for the tests of forms built from a State."""

from collections.abc import Mapping, MutableMapping, MutableSequence, Sequence
from html.parser import HTMLParser


def _sanitized(kind: str, value: str, /) -> str:
    # what a browser does to the value of an input before it sends it: a text input has no line
    # breaks, a number input holds a number or nothing
    if kind == "number":
        try:
            float(value)

        except ValueError:
            return ""

        return value

    if kind in {"text", "password", "search", "email", "tel", "url"}:
        return value.replace("\r", "").replace("\n", "")

    return value


class _Controls(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.sent: MutableMapping[str, MutableSequence[str]] = {}
        self.select: str | None = None
        self.options: MutableSequence[tuple[str, bool]] = []
        self.text_area: str | None = None
        self.typed = ""

    def handle_starttag(self, tag: str, attrs: Sequence[tuple[str, str | None]]) -> None:
        found: Mapping[str, str | None] = dict(attrs)
        name = found.get("name")
        if tag == "select" and "disabled" not in found:
            self.select = name
            self.options = []

        elif tag == "option" and self.select is not None:
            self.options.append((found.get("value") or "", "selected" in found))

        elif tag == "textarea" and name is not None and "disabled" not in found:
            self.text_area = name
            self.typed = ""

        elif tag == "input" and name is not None and "disabled" not in found:
            kind = found.get("type") or "text"
            if kind in {"submit", "button", "reset", "image", "file"}:
                return

            if kind in {"checkbox", "radio"}:
                if "checked" in found:
                    self.sent.setdefault(name, []).append(found.get("value") or "on")

                return

            self.sent.setdefault(name, []).append(_sanitized(kind, found.get("value") or ""))

    def handle_data(self, data: str) -> None:
        if self.text_area is not None:
            self.typed += data

    def handle_endtag(self, tag: str) -> None:
        if tag == "select" and self.select is not None:
            # the option which is selected, else the first one, as a browser shows a select
            chosen = [value for value, selected in self.options if selected]
            if not chosen and self.options:
                chosen = [self.options[0][0]]

            self.sent.setdefault(self.select, []).extend(chosen)
            self.select = None

        elif tag == "textarea" and self.text_area is not None:
            self.sent.setdefault(self.text_area, []).append(self.typed)
            self.text_area = None


def sent_by(html: str, /) -> Mapping[str, Sequence[str]]:
    """The values a browser sends for the controls in ``html``, by name."""
    parser = _Controls()
    parser.feed(html)
    return parser.sent
