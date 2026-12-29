from collections.abc import Callable, Mapping, Sequence, Set
from dataclasses import dataclass
from typing import Self, final
from urllib.parse import parse_qsl, urlencode

from starlette.exceptions import HTTPException

from paive._context import state_of
from paive._routing import Address, Carried, Endpoint, ServedScreen, own_query, served_screen
from paive.markup import MarkupError

__all__ = (
    "Link",
    "parent_screen",
    "served_item",
)


@final
@dataclass(frozen=True, slots=True)
class Link:
    """An address as it is written, to compare with others (internal).

    A handler resolves with the parameters the request carries and a text address does not: two
    addresses of the same page are compared without, and written with. Only a parameter with the
    very name and value carried is left out - one an ``Endpoint`` or a text sets to another value
    is part of the address, and so is one of a declared handler (``own``), which is never carried.
    """

    address: str
    own: Set[str]

    @classmethod
    def to(cls, target: Address, address: str, /) -> Self:
        """The link to ``target``, resolved to ``address``."""
        return cls(address, own_query(target))

    def __str__(self) -> str:
        """The address without what the request carries."""
        return self._without_carried(self.own)

    def same_as(self, other: Link, /) -> bool:
        """Whether both are one address, as text."""
        own: Set[str] = self.own | other.own
        return self._without_carried(own) == other._without_carried(own)

    @property
    def path(self) -> str:
        return self.address.partition("#")[0].partition("?")[0]

    def query(self, own: Set[str], /) -> Sequence[tuple[str, str]]:
        """What the query says, with ``own`` a part of the address too: the order of two names
        says nothing, the one of the values of a name does.
        """
        _, _, query = self.address.partition("#")[0].partition("?")
        return sorted(_uncarried(query, self.own | own), key=lambda pair: pair[0])

    def _without_carried(self, own: Set[str], /) -> str:
        if not state_of(Carried).query:
            return self.address

        path, _, query = self.address.partition("?")
        kept: Sequence[tuple[str, str]] = _uncarried(query, own)
        return f"{path}?{urlencode(kept)}" if kept else path


def _uncarried(query: str, own: Set[str], /) -> Sequence[tuple[str, str]]:
    carried: Mapping[str, str] = state_of(Carried).query
    return [
        (name, value)
        for name, value in parse_qsl(query, keep_blank_values=True)
        if name in own or carried.get(name) != value
    ]


def _if_any[Value](made: Callable[[], Value], /) -> Value | None:
    # a screen without an address - routed below a ``Host``, or served with what no address is
    # written with - is one no item leads to, not an error
    try:
        return made()

    except MarkupError:
        return None


def served_item(items: Sequence[Sequence[Link]], /) -> int | None:
    """Which of the ``items`` leads to the screen being served (internal).

    An item is the addresses it leads to. The one whose path is that of the screen, else that of
    its nearest ancestor which an item has; of more with that path the one with its query too, and
    ``None`` unless it is one. ``None`` as well when no declared screen serves the request.
    """
    served: ServedScreen | None = served_screen()
    while served is not None:
        path: str | None = _if_any(served.path)
        leading: Sequence[int] = [
            index for index, links in enumerate(items) if any(link.path == path for link in links)
        ]
        if len(leading) == 1:
            return leading[0]

        if leading:
            endpoint: Endpoint | None = _if_any(served.endpoint)
            if endpoint is None:
                return None

            shown = Link.to(endpoint, f"{path}?{urlencode(endpoint.query, doseq=True)}")
            exact: Sequence[int] = [
                index
                for index in leading
                if any(
                    link.path == path and link.query(shown.own) == shown.query(link.own)
                    for link in items[index]
                )
            ]
            return exact[0] if len(exact) == 1 else None

        served = _if_any(served.parent)

    return None


def parent_screen() -> Endpoint:
    """The address of the parent of the screen being served (internal).

    Raises
    ------
    MarkupError
        When no declared screen is served, or it has no parent.
    HTTPException
        ``404`` when the request has a value no address of the parent holds, such as ``..`` in the
        path: one made by hand, which names nothing.
    """
    served: ServedScreen | None = served_screen()
    if served is None:
        raise MarkupError(
            "There is no parent screen to lead back to, as no declared screen is being served: a "
            "fragment, an action and a handler of a Route are none, and the routing() middleware "
            "has to be there. Give the address, href="
        )

    try:
        parent: ServedScreen | None = served.parent()
        endpoint: Endpoint | None = None if parent is None else parent.endpoint()

    except MarkupError as exc:
        raise HTTPException(status_code=404) from exc

    if endpoint is None:
        raise MarkupError(
            f"There is no parent screen to lead back to, as {served.screen.parameters.name} has "
            "none: declare it, @screen(path, parent=...), or give the address, href="
        )

    return endpoint
