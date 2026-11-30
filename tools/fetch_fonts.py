"""Vendor the bundled fonts: Fira Sans and Fira Code, as WOFF2 subsets.

Downloads the pinned files of the fontsource repackaging (``@fontsource/*``, SIL OFL 1.1), checks
each against the sha256 recorded here, and writes them to ``src/paive/fonts/`` together with the
licence text of each family and ``fonts.json``, which holds per file what ``paive.css`` needs to
declare its ``@font-face``. The ``unicode-range`` of a subset is read from the CSS of the same
package version, never written by hand. Run it with ``make fonts`` after changing the pins.
"""

import json
import re
import sys
from collections.abc import Mapping, MutableMapping, MutableSequence, Sequence
from hashlib import sha256
from pathlib import Path
from typing import Final, NamedTuple
from urllib.request import urlopen

from paive.markup._values import check_unicode_range

ROOT: Final = Path(__file__).resolve().parent.parent
TARGET: Final = ROOT / "src" / "paive" / "fonts"
PACKAGE_URL: Final = "https://cdn.jsdelivr.net/npm/@fontsource/{package}@{version}/"
VERSION: Final = "5.3.0"


class Font(NamedTuple):
    family: str
    package: str
    weight: int
    subset: str
    sha256: str

    @property
    def file(self) -> str:
        return f"{self.package}-{self.subset}-{self.weight}-normal.woff2"


FONTS: Final[Sequence[Font]] = (
    Font(
        "Fira Sans",
        "fira-sans",
        400,
        "latin",
        "3e38d8c01fe97529fbf0a086bf958d724b723ca7fc8be77b4ba5745f6259b6ca",
    ),
    Font(
        "Fira Sans",
        "fira-sans",
        400,
        "latin-ext",
        "ed4d0b738d93612b44310bf3f2993d2ce220da28f064c2cdda37b2fcbc23662c",
    ),
    Font(
        "Fira Sans",
        "fira-sans",
        500,
        "latin",
        "88d3e420adee3fa99ae50c15b123e3c9a07ce0ec0c03a01bd6bdd5232822da28",
    ),
    Font(
        "Fira Sans",
        "fira-sans",
        500,
        "latin-ext",
        "630d057d726045ae9b9d5063573862180659d9ce614a5d8ae5418ec799caea15",
    ),
    Font(
        "Fira Sans",
        "fira-sans",
        600,
        "latin",
        "55e09735e30d8492afac5d59ac433c6b367bb7dd00c46e157cfe95c9fb29e833",
    ),
    Font(
        "Fira Sans",
        "fira-sans",
        600,
        "latin-ext",
        "8d1b17f77319ceb145549c9489dedc66b117ac2124cd72d0a4559ada43022510",
    ),
    Font(
        "Fira Code",
        "fira-code",
        400,
        "latin",
        "6dc9da171ccea71d525379ee1cbf51d143e31acac330a251bb71b3d6060e687c",
    ),
    Font(
        "Fira Code",
        "fira-code",
        400,
        "latin-ext",
        "587dcb11badf47fb0abd0415c12ca57da9ff365f665cede22d6523f1cfd6cc61",
    ),
)

# the official licence texts, each with the copyright line of its family - the files themselves
# are not versioned by the URL, so the pin is the digest
LICENCES: Final[Mapping[str, tuple[str, str]]] = {
    "OFL-FiraSans.txt": (
        "https://raw.githubusercontent.com/bBoxType/FiraSans/master/OFL.txt",
        "5c29650250730778eccb5475b112d32a8e0c9dd1860d9509693329652bf8e9eb",
    ),
    "OFL-FiraCode.txt": (
        "https://raw.githubusercontent.com/tonsky/FiraCode/master/LICENSE",
        "1d41e10031ab125302780a05ec4c91d218e47db0c7e37cf315cce5e608cdc25c",
    ),
}


def _download(url: str) -> bytes:
    # only the constant https addresses above are ever requested
    with urlopen(url, timeout=60) as response:  # nosec B310
        return response.read()


def _verified(name: str, content: bytes, expected: str) -> bytes:
    if (digest := sha256(content).hexdigest()) != expected:
        raise SystemExit(f"{name}: sha256 {digest} is not the pinned {expected}")

    return content


def _unicode_range(font: Font, stylesheet: str, /) -> str:
    # the rule of the subset is the one naming its file
    for rule in re.findall(r"@font-face\s*\{[^}]*\}", stylesheet):
        if f"/{font.file})" in rule or f"/{font.file}) " in rule:
            if match := re.search(r"unicode-range:\s*([^;]+);", rule):
                # written into a stylesheet by the library, so nothing but ranges may be in it
                try:
                    return check_unicode_range(match.group(1).strip())

                except ValueError as exc:
                    raise SystemExit(f"{font.file}: {exc}") from exc

    raise SystemExit(f"{font.file}: no unicode-range in the package stylesheet")


def main() -> None:
    TARGET.mkdir(parents=True, exist_ok=True)
    stylesheets: MutableMapping[tuple[str, int], str] = {}
    entries: MutableSequence[Mapping[str, str | int]] = []
    for font in FONTS:
        base: str = PACKAGE_URL.format(package=f"{font.package}", version=VERSION)
        content: bytes = _verified(font.file, _download(f"{base}files/{font.file}"), font.sha256)
        (TARGET / font.file).write_bytes(content)
        if (font.package, font.weight) not in stylesheets:
            stylesheets[font.package, font.weight] = _download(f"{base}{font.weight}.css").decode()

        entries.append(
            {
                "file": font.file,
                "family": font.family,
                "weight": font.weight,
                "subset": font.subset,
                "unicode_range": _unicode_range(font, stylesheets[font.package, font.weight]),
            }
        )
        print(f"{font.file}: {len(content)} bytes")

    for name, (url, expected) in LICENCES.items():
        (TARGET / name).write_bytes(_verified(name, _download(url), expected))

    (TARGET / "fonts.json").write_text(json.dumps(entries, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    sys.exit(main())
