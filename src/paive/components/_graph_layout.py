from collections.abc import MutableMapping, MutableSequence, Sequence
from itertools import pairwise
from typing import Final

from haiway import State

from paive.markup import MarkupError

__all__ = (
    "GraphLayout",
    "Slot",
    "Waypoint",
    "layout",
    "waypoint_id",
    "waypoints_of",
)

# how often the order within the ranks is improved, down the ranks and up again
_SWEEPS: Final = 4


class Waypoint(State):
    """A point of a long link in a rank it crosses: the ``step``-th of the link ``link``.

    Parameters
    ----------
    link : int
        The position of the link in the links given to ``layout``.
    step : int
        The place of the point on the link, counted from the start of the link, from 0.
    """

    link: int
    step: int


type Slot = str | Waypoint


class GraphLayout(State):
    """Where the nodes and the waypoints of a graph are.

    Parameters
    ----------
    ranks : Sequence[Sequence[Slot]]
        The ranks in order, each the slots in order - a node key, or a ``Waypoint``. The route of
        a link through its waypoints is ``waypoints_of``.
    """

    ranks: Sequence[Sequence[Slot]]


def waypoints_of(result: GraphLayout, links: int, /) -> Sequence[Sequence[Waypoint]]:
    """For each of the ``links`` links, in the order given, the waypoints it passes in ``result``
    from its start to its end - derived from the ranks, which are where the waypoints are."""
    found: Sequence[MutableSequence[Waypoint]] = [[] for _ in range(links)]
    for rank in result.ranks:
        for slot in rank:
            if isinstance(slot, Waypoint):
                found[slot.link].append(slot)

    return [sorted(points, key=lambda point: point.step) for points in found]


def waypoint_id(waypoint: Waypoint, /) -> str:
    """The id of a waypoint, unique in its graph."""
    return f"{waypoint.link}-{waypoint.step}"


def _checked(keys: Sequence[str], links: Sequence[tuple[str, str]], /) -> Sequence[tuple[int, int]]:
    index: MutableMapping[str, int] = {}
    for key in keys:
        if key in index:
            raise MarkupError(f"A graph has two nodes with the key {key!r}")

        index[key] = len(index)

    edges: MutableSequence[tuple[int, int]] = []
    for start, end in links:
        for key in (start, end):
            if key not in index:
                raise MarkupError(f"A link of a graph leads from or to {key!r}, which is no node")

        if start == end:
            raise MarkupError(f"A link of a graph joins the node {start!r} to itself")

        edges.append((index[start], index[end]))

    return edges


def _reversed_for_ranking(count: int, edges: Sequence[tuple[int, int]], /) -> Sequence[bool]:
    # a depth-first search in the order of the input; a link to a node which is still being
    # visited closes a cycle, and is the one reversed
    leaving: Sequence[MutableSequence[int]] = [[] for _ in range(count)]
    for position, (start, _) in enumerate(edges):
        leaving[start].append(position)

    reversed_links: MutableSequence[bool] = [False] * len(edges)
    state: MutableSequence[int] = [0] * count  # 0 not seen, 1 being visited, 2 done
    for root in range(count):
        if state[root] != 0:
            continue

        state[root] = 1
        stack: MutableSequence[tuple[int, int]] = [(root, 0)]
        while stack:
            node, cursor = stack.pop()
            if cursor == len(leaving[node]):
                state[node] = 2
                continue

            stack.append((node, cursor + 1))
            end: int = edges[leaving[node][cursor]][1]
            if state[end] == 1:
                reversed_links[leaving[node][cursor]] = True

            elif state[end] == 0:
                state[end] = 1
                stack.append((end, 0))

    return reversed_links


def _ranked(count: int, ranking: Sequence[tuple[int, int]], /) -> Sequence[int]:
    # the longest path from a node without predecessors, over links which make no cycle
    waiting: MutableSequence[int] = [0] * count
    following: Sequence[MutableSequence[int]] = [[] for _ in range(count)]
    for before, after in ranking:
        waiting[after] += 1
        following[before].append(after)

    ranks: MutableSequence[int] = [0] * count
    ready: MutableSequence[int] = [node for node in range(count) if waiting[node] == 0]
    while ready:
        node: int = ready.pop(0)
        for after in following[node]:
            ranks[after] = max(ranks[after], ranks[node] + 1)
            waiting[after] -= 1
            if waiting[after] == 0:
                ready.append(after)

    return ranks


def _swept(
    ranks: MutableSequence[MutableSequence[int]],
    neighbours: Sequence[Sequence[int]],
    order: Sequence[int],
    /,
) -> None:
    # the slots with a neighbour in an adjacent rank go to the mean place of their neighbours, ties
    # keeping the place they had; the others stay where they are
    place: MutableMapping[int, int] = {
        slot: position for members in ranks for position, slot in enumerate(members)
    }
    for rank in order:
        members: MutableSequence[int] = ranks[rank]
        movable: Sequence[int] = [slot for slot in members if neighbours[slot]]
        by_mean: Sequence[int] = sorted(
            movable,
            key=lambda slot: (
                sum(place[other] for other in neighbours[slot]) / len(neighbours[slot]),
                place[slot],
            ),
        )
        replacement = iter(by_mean)
        for position, slot in enumerate(members):
            if neighbours[slot]:
                members[position] = next(replacement)

        for position, slot in enumerate(members):
            place[slot] = position


def _chained(
    ranking: Sequence[tuple[int, int]], rank_of: MutableSequence[int], /
) -> Sequence[Sequence[int]]:
    # per link, the slots from its upper end to its lower: the waypoints, which get the numbers
    # after the nodes, and the rank each is in, are added to ``rank_of``
    chains: MutableSequence[Sequence[int]] = []
    for upper, lower in ranking:
        chain: MutableSequence[int] = [upper]
        for step in range(1, rank_of[lower] - rank_of[upper]):
            chain.append(len(rank_of))
            rank_of.append(rank_of[upper] + step)

        chain.append(lower)
        chains.append(chain)

    return chains


def _in_order_given(
    count: int, rank_of: Sequence[int], chains: Sequence[Sequence[int]]
) -> MutableSequence[MutableSequence[int]]:
    # a node, then the waypoints of the links which leave it downwards
    below: Sequence[MutableSequence[int]] = [[] for _ in range(count)]
    for position, chain in enumerate(chains):
        below[chain[0]].append(position)

    ranks: MutableSequence[MutableSequence[int]] = [[] for _ in range(max(rank_of, default=-1) + 1)]
    for node in range(count):
        ranks[rank_of[node]].append(node)
        for position in below[node]:
            for slot in chains[position][1:-1]:
                ranks[rank_of[slot]].append(slot)

    return ranks


def layout(keys: Sequence[str], links: Sequence[tuple[str, str]], /) -> GraphLayout:
    """The ranks of a directed graph and the waypoints of its links - pure and repeatable.

    Cycles are broken by a depth-first search in the order given: a link which closes a cycle is
    reversed for ranking only. Each node is placed in the rank of the longest path to it from a node
    without predecessors; a link which spans more than one rank gets a waypoint in every rank it
    crosses (in the order from its start to its end, also when it goes up). The order within a rank
    starts as the order given and is improved by a fixed number of barycenter sweeps.

    Parameters
    ----------
    keys : Sequence[str]
        The keys of the nodes, in order, each once.
    links : Sequence[tuple[str, str]]
        The links as the keys of their start and end; a pair may be given more than once.

    Returns
    -------
    GraphLayout
        The ranks, and the waypoints of each link.

    Raises
    ------
    MarkupError
        When a key is repeated, a link names a key which is no node, or a link joins a node to
        itself.
    """
    edges: Sequence[tuple[int, int]] = _checked(keys, links)
    count: int = len(keys)
    flipped: Sequence[bool] = _reversed_for_ranking(count, edges)
    # every link as it goes down the ranks: from the upper end to the lower
    ranking: Sequence[tuple[int, int]] = [
        (end, start) if flip else (start, end)
        for (start, end), flip in zip(edges, flipped, strict=True)
    ]
    rank_of: MutableSequence[int] = list(_ranked(count, ranking))
    chains: Sequence[Sequence[int]] = _chained(ranking, rank_of)
    ranks: MutableSequence[MutableSequence[int]] = _in_order_given(count, rank_of, chains)

    above: Sequence[MutableSequence[int]] = [[] for _ in rank_of]
    under: Sequence[MutableSequence[int]] = [[] for _ in rank_of]
    for chain in chains:
        for before, after in pairwise(chain):
            under[before].append(after)
            above[after].append(before)

    downwards: Sequence[int] = range(1, len(ranks))
    upwards: Sequence[int] = range(len(ranks) - 2, -1, -1)
    for _ in range(_SWEEPS):
        _swept(ranks, above, downwards)
        _swept(ranks, under, upwards)

    # the steps of a waypoint are counted from the start of its link: a link which was reversed
    # runs from its start up, so its steps go the other way
    waypoint_of: MutableMapping[int, Waypoint] = {}
    for link, (chain, flip) in enumerate(zip(chains, flipped, strict=True)):
        inner: Sequence[int] = chain[1:-1]
        for step, slot in enumerate(reversed(inner) if flip else inner):
            waypoint_of[slot] = Waypoint(link=link, step=step)

    def slot_of(slot: int, /) -> Slot:
        return keys[slot] if slot < count else waypoint_of[slot]

    return GraphLayout(ranks=[[slot_of(slot) for slot in members] for members in ranks])
