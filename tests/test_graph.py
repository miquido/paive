import re
from collections.abc import Mapping, Sequence
from typing import get_args

import pytest
from haiway import ValidationError, ctx

from paive import STREAM_END, Action, Target, ui, update, view
from paive._hooks import GRAPH_DOWN, GRAPH_RIGHT
from paive.components import (
    GRAPH,
    STYLES,
    GraphDirection,
    GraphLegendItem,
    GraphLink,
    GraphNode,
    GraphStatus,
    GraphViewport,
    IconName,
    Size,
)
from paive.components import (
    _graph as graph_module,
)
from paive.components._base import PANEL_FILL, TONES
from paive.components._graph_layout import (
    GraphLayout,
    Slot,
    Waypoint,
    layout,
    waypoint_id,
    waypoints_of,
)
from paive.markup import MarkupError, Node, htmx, render
from paive.pages import ON_READY
from paive.texts import Texts
from tests._helpers import composited, contrast, scheme_values
from tests._mixes import resolved, scheme_side

HOSTILE = '"><script>alert(1)</script>'


def _node(key: str, label: str | None = None, **more: object) -> GraphNode:
    return GraphNode(key=key, label=label or key.upper(), **more)  # pyright: ignore[reportArgumentType]


def _link(start: str, end: str, **more: object) -> GraphLink:
    return GraphLink(start=start, end=end, **more)  # pyright: ignore[reportArgumentType]


def _keys(slots: Sequence[Slot]) -> Sequence[str]:
    return [slot if isinstance(slot, str) else f"~{waypoint_id(slot)}" for slot in slots]


def _ways(result: GraphLayout, links: int) -> Sequence[Sequence[str]]:
    return [[waypoint_id(point) for point in points] for points in waypoints_of(result, links)]


def _shape(result: GraphLayout) -> Sequence[Sequence[str]]:
    return [_keys(rank) for rank in result.ranks]


# -- the layout


def test_a_chain_is_one_node_to_a_rank() -> None:
    result = layout(["a", "b", "c"], [("a", "b"), ("b", "c")])
    assert _shape(result) == [["a"], ["b"], ["c"]]
    assert _ways(result, 2) == [[], []]


def test_nodes_without_links_share_the_first_rank_in_the_order_given() -> None:
    assert _shape(layout(["c", "a", "b"], [])) == [["c", "a", "b"]]


def test_an_empty_graph_has_no_ranks() -> None:
    result = layout([], [])
    assert len(result.ranks) == 0
    assert _ways(result, 0) == []


def test_a_diamond_puts_the_two_middle_nodes_in_one_rank() -> None:
    result = layout(["a", "b", "c", "d"], [("a", "b"), ("a", "c"), ("b", "d"), ("c", "d")])
    assert _shape(result) == [["a"], ["b", "c"], ["d"]]


def test_a_node_goes_below_the_longest_path_to_it() -> None:
    result = layout(["a", "b", "c"], [("a", "b"), ("b", "c"), ("a", "c")])
    assert _shape(result)[0] == ["a"]
    assert _shape(result)[2] == ["c"]
    assert "b" in _shape(result)[1]


def test_a_long_link_gets_a_waypoint_in_every_rank_it_crosses() -> None:
    result = layout(["a", "b", "c", "d"], [("a", "b"), ("b", "c"), ("c", "d"), ("a", "d")])
    assert [len(rank) for rank in result.ranks] == [1, 2, 2, 1]
    assert _ways(result, 4) == [[], [], [], ["3-0", "3-1"]]
    # the waypoints are in the ranks between the ends of the link, one each
    for rank_index, point in zip((1, 2), waypoints_of(result, 4)[3], strict=True):
        assert point in result.ranks[rank_index]


def test_a_cycle_is_ranked_by_the_links_which_make_none_and_the_closing_link_is_kept() -> None:
    result = layout(["a", "b", "c"], [("a", "b"), ("b", "c"), ("c", "a")])
    assert [rank[-1] for rank in _shape(result)] == ["a", "b", "c"]
    assert [len(rank) for rank in result.ranks] == [1, 2, 1]
    # c -> a closes the cycle: it spans two ranks, upwards, with a waypoint in between
    way = waypoints_of(result, 3)[2]
    assert len(way) == 1
    assert way[0] in result.ranks[1]


def test_the_waypoints_of_a_link_which_goes_up_run_from_its_start_to_its_end() -> None:
    result = layout(["a", "b", "c", "d"], [("a", "b"), ("b", "c"), ("c", "d"), ("d", "a")])
    # d -> a, from the lowest rank to the highest: the first waypoint is the one nearest to d
    ranks_of = {
        slot: index
        for index, rank in enumerate(result.ranks)
        for slot in rank
        if isinstance(slot, Waypoint)
    }
    steps = waypoints_of(result, 4)[3]
    assert [point.step for point in steps] == [0, 1]
    assert ranks_of[steps[0]] == 2
    assert ranks_of[steps[1]] == 1


def test_the_same_pair_may_be_linked_twice() -> None:
    result = layout(["a", "b"], [("a", "b"), ("a", "b")])
    assert _shape(result) == [["a"], ["b"]]
    assert _ways(result, 2) == [[], []]


def test_a_link_between_two_nodes_in_opposite_directions_is_a_cycle_of_two() -> None:
    assert _shape(layout(["a", "b"], [("a", "b"), ("b", "a")])) == [["a"], ["b"]]


def test_the_layout_is_the_same_every_time() -> None:
    keys = [f"n{index}" for index in range(12)]
    links = [
        (keys[index], keys[(index * 5 + 3) % 12])
        for index in range(12)
        if index != (index * 5 + 3) % 12
    ]
    first = layout(keys, links)
    assert layout(keys, links) == first
    assert layout(list(keys), list(links)) == first


def test_the_sweeps_untangle_a_crossing() -> None:
    # a -> d and b -> c cross when the nodes are in the order given; swapping c and d resolves it
    result = layout(["a", "b", "d", "c"], [("a", "d"), ("b", "c")])
    assert _shape(result) == [["a", "b"], ["d", "c"]]
    crossing = layout(["a", "b", "c", "d"], [("a", "d"), ("b", "c")])
    assert _shape(crossing) == [["a", "b"], ["d", "c"]]


def test_every_slot_is_in_exactly_one_rank() -> None:
    keys = ["a", "b", "c", "d", "e"]
    result = layout(keys, [("a", "e"), ("e", "b"), ("b", "c"), ("c", "a"), ("d", "e"), ("a", "c")])
    slots = [slot for rank in result.ranks for slot in rank]
    assert sorted(slot for slot in slots if isinstance(slot, str)) == keys
    waypoints = [slot for slot in slots if isinstance(slot, Waypoint)]
    assert len(waypoints) == len({waypoint_id(point) for point in waypoints})
    assert sorted(waypoint_id(point) for point in waypoints) == sorted(
        waypoint_id(point) for points in waypoints_of(result, 6) for point in points
    )


@pytest.mark.parametrize(
    ("keys", "links", "message"),
    [
        (["a", "a"], [], "two nodes with the key 'a'"),
        (["a"], [("a", "b")], "'b', which is no node"),
        (["a"], [("b", "a")], "'b', which is no node"),
        (["a"], [("a", "a")], "to itself"),
    ],
)
def test_the_layout_refuses_what_is_no_graph(
    keys: Sequence[str], links: Sequence[tuple[str, str]], message: str
) -> None:
    with pytest.raises(MarkupError, match=message):
        layout(keys, links)


# -- the markup


def _graph(**more: object) -> Node:
    return ui.graph(  # pyright: ignore[reportCallIssue]
        _node("a", "Start"),
        _node("b", "Middle"),
        _node("c", "End"),
        links=[_link("a", "b"), _link("b", "c")],
        label="Flow",
        **more,  # pyright: ignore[reportArgumentType]
    )


def test_a_graph_is_a_named_region_with_a_focusable_view_holding_the_layer_and_the_canvas() -> None:
    html = render(_graph(id="flow"))
    assert html.startswith('<div id="flow" data-graph="down"')
    # the name and the focus are on one element, the view, and the root has no role
    assert 'role="region" aria-label="Flow" tabindex="0" data-graph-view=""' in html
    assert html.count("tabindex") == 1
    assert html.count('data-graph="down"') == 1
    assert f"data-{GRAPH}" in html
    assert re.search(r'<svg aria-hidden="true" focusable="false" data-graph-layer=""></svg>', html)
    # the root holds the view, which holds the layer and then the canvas, which holds the ranks
    assert html.index("data-graph-view") < html.index("<svg") < html.index("data-graph-canvas")
    assert html.index("data-graph-canvas") < html.index("data-graph-node=")
    assert html.count("data-graph-node=") == 3
    assert "hx-sse" not in html


def test_the_layer_is_empty_and_hidden_from_assistive_technology() -> None:
    html = render(_graph())
    assert "<path" not in html
    assert "<text" not in html
    assert 'aria-hidden="true"' in html[html.index("<svg") : html.index("</svg>")]


def test_a_node_is_a_named_group_with_an_id_derived_from_the_graph() -> None:
    html = render(_graph(id="flow"))
    assert re.search(r'<div id="flow-a" role="group" aria-label="Start" data-graph-node="a"', html)
    assert 'id="flow-b"' in html
    assert 'id="flow-c"' in html


def test_a_graph_without_an_id_writes_no_node_ids() -> None:
    html = render(_graph())
    assert " id=" not in html
    assert 'data-graph-node="a"' in html


def test_a_node_shows_its_content_or_its_label() -> None:
    html = render(
        ui.graph(
            _node("a", "Plain"),
            _node("b", "Rich", content=htmx.p("Details")),
            label="G",
        )
    )
    assert ">Plain</div>" in html
    assert "<p>Details</p>" in html
    assert html.count("Rich") == 1  # only the aria-label: the content replaces the text


def test_a_node_keeps_its_content_in_normal_flow() -> None:
    html = render(ui.graph(_node("a", "Plain"), label="G"))
    name = re.search(r'class="(pv-[0-9a-f]+)"[^>]*data-graph-node="a"', html) or re.search(
        r'data-graph-node="a"[^>]*class="(pv-[0-9a-f]+)"', html
    )
    assert name is not None
    rule = next(
        part for part in STYLES.stylesheet().splitlines() if part.startswith(f".{name.group(1)}{{")
    )
    # inline content is not split into flex items; block children are spaced by a margin
    assert "display" not in rule.split("}")[0]
    assert f".{name.group(1)} > * + *{{margin-block-start:0.5rem}}" in rule


def test_the_links_of_a_node_are_a_hidden_list_which_is_the_source_of_the_drawing() -> None:
    html = render(_graph())
    assert html.count('<ul aria-label="Links"') == 2
    assert (
        '<li data-graph-link="b" data-graph-via="" data-graph-tone="info" '
        'data-graph-line="solid">Leads to Middle</li>'
    ) in html
    # the node which is the end of every link and starts none has no list
    last = html[html.index('data-graph-node="c"') :]
    assert "<ul" not in last


def test_a_link_with_a_label_says_it_and_marks_the_label_for_the_script() -> None:
    html = render(
        ui.graph(_node("a"), _node("b", "Next"), links=[_link("a", "b", label="ok")], label="G")
    )
    assert 'Leads to Next: <span data-graph-link-label="">ok</span></li>' in html


def test_the_tone_and_the_line_of_a_link_are_data_attributes() -> None:
    html = render(
        ui.graph(
            _node("a"),
            _node("b"),
            links=[_link("a", "b", tone="error", line="dashed")],
            label="G",
        )
    )
    assert 'data-graph-tone="error"' in html
    assert 'data-graph-line="dashed"' in html


def test_the_tones_colour_the_drawing_through_the_styles_of_the_root() -> None:
    sheet = STYLES.stylesheet()
    for colour in ("var(--pv-ok)", "var(--pv-warn)", "var(--pv-bad)"):
        assert colour in sheet

    assert "[data-graph-tone=error]" in sheet
    assert "[data-graph-line=dashed]" in sheet
    assert "stroke-dasharray" in sheet
    assert "paint-order:stroke" in sheet
    assert "[data-graph-focus]" in sheet
    assert "[data-graph-near]" in sheet


def test_a_long_link_passes_a_waypoint_in_every_rank_in_between() -> None:
    html = render(
        ui.graph(
            _node("a"),
            _node("b"),
            _node("c"),
            links=[_link("a", "b"), _link("b", "c"), _link("a", "c", label="skip")],
            label="G",
        )
    )
    assert html.count("data-graph-waypoint=") == 1
    assert 'data-graph-waypoint="2-0"' in html
    assert 'data-graph-via="2-0"' in html
    assert re.search(
        r'<span aria-hidden="true" data-graph-waypoint="2-0" class="[^"]+"></span>', html
    )


def test_a_link_back_is_still_written_from_its_start_to_its_end() -> None:
    html = render(
        ui.graph(
            _node("a"),
            _node("b"),
            links=[_link("a", "b"), _link("b", "a")],
            label="G",
        )
    )
    # b -> a is listed in b and leads to a
    after_b = html[html.index('data-graph-node="b"') :]
    assert 'data-graph-link="a"' in after_b
    assert "Leads to A" in after_b


def test_links_between_the_same_two_nodes_are_drawn_separately() -> None:
    html = render(
        ui.graph(
            _node("a"),
            _node("b"),
            links=[_link("a", "b", label="one"), _link("a", "b", label="two")],
            label="G",
        )
    )
    assert html.count('data-graph-link="b"') == 2
    assert ">one</span>" in html
    assert ">two</span>" in html


def test_the_direction_is_written_and_changes_the_styles() -> None:
    down = render(_graph(direction="down"))
    right = render(_graph(direction="right"))
    assert 'data-graph="down"' in down
    assert 'data-graph="right"' in right
    assert re.sub(r'data-graph="[a-z]+"', "", down) != re.sub(r'data-graph="[a-z]+"', "", right)
    assert 'data-graph="down"' in render(_graph())


def test_an_unknown_direction_is_refused() -> None:
    with pytest.raises(MarkupError):
        _graph(direction="up")


@pytest.mark.asyncio
async def test_the_words_of_the_graph_are_the_texts_of_the_context() -> None:
    texts = Texts(
        graph_links_label="Exits",
        graph_link_text="Goes to {end}",
        graph_link_labelled_text="{label} leads to {end}",
    )
    async with ctx.scope("test", texts):
        html = render(
            ui.graph(
                _node("a"),
                _node("b", "Next"),
                _node("c", "Last"),
                links=[_link("a", "b", label="ok"), _link("a", "c")],
                label="G",
            )
        )

    assert '<ul aria-label="Exits"' in html
    assert '<span data-graph-link-label="">ok</span> leads to Next</li>' in html
    assert "Goes to Last</li>" in html


@pytest.mark.asyncio
async def test_a_text_for_a_labelled_link_without_the_label_is_followed_by_it() -> None:
    async with ctx.scope("test", Texts(graph_link_labelled_text="To {end}")):
        html = render(
            ui.graph(_node("a"), _node("b", "B"), links=[_link("a", "b", label="ok")], label="G")
        )

    assert 'To B <span data-graph-link-label="">ok</span></li>' in html


def test_a_text_of_the_graph_which_uses_another_placeholder_is_refused() -> None:
    with pytest.raises(ValidationError):
        Texts(graph_link_text="Goes to {label}")

    with pytest.raises(ValidationError):
        Texts(graph_links_label=" ")


def test_what_the_application_writes_is_escaped() -> None:
    html = render(
        ui.graph(
            _node("a", HOSTILE, content=HOSTILE),
            _node("b", HOSTILE),
            links=[_link("a", "b", label=HOSTILE)],
            label=HOSTILE,
        )
    )
    assert "<script>" not in html
    assert "&lt;script&gt;" in html


# -- the refusals


def test_a_key_which_is_no_id_part_is_refused() -> None:
    for key in ("", "a b", "a" * 33, "ü", "a.b"):
        with pytest.raises((ValidationError, ValueError)):
            GraphNode(key=key, label="L")

    assert GraphNode(key="a_B-9" + "x" * 27, label="L").key.startswith("a_B-9")


def test_a_blank_label_is_refused_for_a_node_a_link_and_the_graph() -> None:
    for label in ("", "  "):
        with pytest.raises((ValidationError, ValueError)):
            GraphNode(key="a", label=label)

        with pytest.raises((ValidationError, ValueError)):
            GraphLink(start="a", end="b", label=label)

        with pytest.raises(MarkupError):
            ui.graph(label=label)


def test_two_nodes_with_one_key_are_refused() -> None:
    with pytest.raises(MarkupError, match="two nodes with the key 'a'"):
        ui.graph(_node("a"), _node("a", "Other"), label="G")


def test_a_link_to_or_from_no_node_is_refused() -> None:
    with pytest.raises(MarkupError, match="'x', which is no node"):
        ui.graph(_node("a"), links=[_link("a", "x")], label="G")

    with pytest.raises(MarkupError, match="'x', which is no node"):
        ui.graph(_node("a"), links=[_link("x", "a")], label="G")


def test_a_link_from_a_node_to_itself_is_refused() -> None:
    with pytest.raises(MarkupError, match="to itself"):
        ui.graph(_node("a"), links=[_link("a", "a")], label="G")


def test_an_unknown_tone_or_line_is_refused() -> None:
    with pytest.raises((ValidationError, MarkupError)):
        _link("a", "b", tone="loud")

    with pytest.raises((ValidationError, MarkupError)):
        _link("a", "b", line="wavy")


def test_a_bad_id_is_refused_and_a_target_is_accepted() -> None:
    with pytest.raises(MarkupError):
        ui.graph(label="G", id="a b")

    assert 'id="flow"' in render(ui.graph(label="G", id=Target(id="flow")))


def test_an_empty_graph_is_the_root_the_view_the_canvas_and_the_layer() -> None:
    html = render(ui.graph(label="G"))
    assert html.count("<div") == 3
    assert "<svg" in html


# -- live updates


def test_a_live_graph_carries_the_stream_on_its_root_and_morphs_onto_it() -> None:
    html = render(_graph(id="flow", live_endpoint="/events"))
    assert html.startswith('<div id="flow" data-graph="down"')
    assert 'hx-sse:connect="/events"' in html
    assert f'hx-trigger="{ON_READY}"' in html
    assert 'hx-swap="outerMorph"' in html
    assert f'hx-sse:close="{STREAM_END}"' in html
    assert html.count('id="flow"') == 1
    assert html.count("hx-sse:connect") == 1


def test_a_live_graph_needs_an_id_to_be_morphed_by() -> None:
    with pytest.raises(MarkupError, match="needs an id"):
        _graph(live_endpoint="/events")


def test_the_message_of_a_stream_is_the_same_call_and_changes_no_attribute_of_the_root() -> None:
    def graph(finished: bool) -> Node:
        return ui.graph(
            _node("a", "Done" if finished else "Wait"),
            _node("b"),
            links=[_link("a", "b")],
            label="Flow",
            id="flow",
            live_endpoint="/events",
        )

    page, message = render(graph(False)), render(graph(True))
    assert page != message
    assert page[: page.index(">")] == message[: message.index(">")]
    assert 'hx-swap="outerMorph"' in message[: message.index(">")]
    assert 'id="flow-a"' in message


# -- use as a view root


@view()
def _flow() -> Node:
    return ui.graph(_node("a"), _node("b"), links=[_link("a", "b")], label="Flow")


@view()
def _big() -> Node:
    return ui.graph(_node("a"), label="G", viewport=GraphViewport(height="small"))


def test_a_graph_is_the_root_of_a_view_which_gives_it_its_id() -> None:
    identifier = _flow.target().id
    html = render(_flow())
    assert html.startswith(f'<div id="{identifier}" data-graph="down"')
    assert 'role="region" aria-label="Flow"' in html
    assert f'id="{identifier}-a"' in html
    assert f'id="{identifier}-b"' in html


def test_update_replaces_the_graph_by_its_id() -> None:
    identifier = _flow.target().id
    body = bytes(update(_flow()).body).decode()  # pyright: ignore[reportAttributeAccessIssue,reportUnknownMemberType,reportUnknownArgumentType]
    assert body.startswith(f'<hx-partial hx-target="#{identifier}" hx-swap="outerHTML">')
    assert f'<div id="{identifier}" data-graph="down"' in body
    assert f'id="{identifier}-a"' in body


@view()
def _live() -> Node:
    return ui.graph(
        _node("a"), _node("b"), links=[_link("a", "b")], label="Flow", live_endpoint="/events"
    )


def test_a_live_graph_is_the_root_of_a_view_without_an_id_given() -> None:
    identifier = _live.target().id
    html = render(_live())
    assert html.startswith(f'<div id="{identifier}" data-graph="down"')
    assert 'hx-sse:connect="/events"' in html
    assert html.count(f'id="{identifier}"') == 1


@view()
def _nested_live() -> Node:
    return ui.vstack(
        ui.graph(_node("a"), _node("b"), links=[_link("a", "b")], label="Flow", live_endpoint="/x")
    )


@view()
def _nested_live_with_id() -> Node:
    return ui.vstack(
        ui.graph(
            _node("a"),
            _node("b"),
            links=[_link("a", "b")],
            label="Flow",
            live_endpoint="/x",
            id="g",
        )
    )


def test_a_live_graph_without_an_id_inside_a_view_but_not_its_root_is_refused() -> None:
    with pytest.raises(MarkupError, match="needs an id"):
        _nested_live()


def test_a_live_graph_with_an_id_inside_a_view_is_kept() -> None:
    html = render(_nested_live_with_id())
    assert '<div id="g" data-graph="down"' in html


def test_update_replaces_a_live_graph_by_its_id() -> None:
    identifier = _live.target().id
    body = bytes(update(_live()).body).decode()  # pyright: ignore[reportAttributeAccessIssue,reportUnknownMemberType,reportUnknownArgumentType]
    assert body.startswith(f'<hx-partial hx-target="#{identifier}" hx-swap="outerHTML">')
    assert f'<div id="{identifier}" data-graph="down"' in body
    assert 'hx-swap="outerMorph"' in body


# -- the words, given to the component


def test_the_texts_given_win_over_the_texts_of_the_context() -> None:
    html = render(
        ui.graph(
            _node("a"),
            _node("b", "Next"),
            _node("c", "Last"),
            links=[_link("a", "b", label="ok"), _link("a", "c")],
            label="G",
            links_label="Exits",
            link_text="Then {end}",
            link_labelled_text="{label}: {end}",
        )
    )
    assert '<ul aria-label="Exits"' in html
    assert 'data-graph-line="solid"><span data-graph-link-label="">ok</span>: Next</li>' in html
    assert "Then Last</li>" in html
    assert "Leads to" not in html


def test_a_text_given_with_another_placeholder_or_blank_is_refused() -> None:
    node = _node("a")
    with pytest.raises(MarkupError):
        ui.graph(node, label="G", link_text="{label}")

    with pytest.raises(MarkupError):
        ui.graph(node, label="G", link_labelled_text="{start}")

    for blank in ("", "  "):
        for name in ("links_label", "link_text", "link_labelled_text"):
            with pytest.raises(MarkupError):
                ui.graph(node, label="G", **{name: blank})  # pyright: ignore[reportArgumentType]


# -- what the review found


def test_the_directions_are_the_hook_values() -> None:
    assert set(get_args(GraphDirection.__value__)) == {GRAPH_DOWN, GRAPH_RIGHT}


def test_a_text_without_the_end_is_refused_by_the_texts_and_by_the_parameter() -> None:
    with pytest.raises(ValidationError):
        Texts(graph_link_text="Leads on")

    with pytest.raises(ValidationError):
        Texts(graph_link_labelled_text="{label} leads on")

    node = _node("a")
    with pytest.raises(MarkupError):
        ui.graph(node, label="G", link_text="Leads on")

    with pytest.raises(MarkupError):
        ui.graph(node, label="G", link_labelled_text="{label} leads on")


def test_the_colours_of_the_tones_are_on_the_rules_of_the_graph_itself() -> None:
    rules = " ".join(
        str(rule)
        for style in (graph_module._GRAPH_TONES,)
        for rule in style.rules  # pyright: ignore[reportPrivateUsage]
    )
    for tone, colour in (("success", "ok"), ("warning", "warn"), ("error", "bad")):
        assert f"data-graph-tone={tone}" in rules.replace('"', "")
        assert f"var(--pv-{colour})" in rules


def test_a_link_back_over_several_ranks_has_its_waypoints_from_its_start_to_its_end() -> None:
    html = render(
        ui.graph(
            _node("a"),
            _node("b"),
            _node("c"),
            _node("d"),
            links=[_link("a", "b"), _link("b", "c"), _link("c", "d"), _link("d", "a")],
            label="G",
        )
    )
    after_d = html[html.index('data-graph-node="d"') :]
    assert 'data-graph-link="a" data-graph-via="3-0 3-1"' in after_d


def test_a_graph_inside_a_node_has_a_root_of_its_own() -> None:
    inner = ui.graph(_node("x"), label="Inner")
    html = render(ui.graph(_node("a", content=inner), label="Outer"))
    assert html.count("data-graph=") == 2
    assert html.count("data-graph-layer") == 2


# -- the viewport

STEPS = (10, 15, 20, 25, 30, 40, 50, 60, 70, 80, 90, 100, 110, 125, 150, 175, 200)


def test_a_graph_without_a_viewport_has_no_frame_no_tools_and_no_zoom() -> None:
    html = render(_graph())
    for hook in ("steps", "tools", "zoom", "level", "fit"):
        assert f"data-graph-{hook}" not in html

    assert "<button" not in html


def test_a_viewport_has_the_steps_and_the_tools_before_the_view() -> None:
    html = render(_graph(viewport=GraphViewport(height="medium")))
    assert f'data-graph-steps="{" ".join(str(step) for step in STEPS)}"' in html
    # first in the markup, so first in the order of Tab, and in its row by the order alone
    assert html.index("data-graph-tools") < html.index("data-graph-view")
    assert "grid-row" not in graph_module.STYLES.stylesheet()
    tools = html[html.index("data-graph-tools") : html.index("data-graph-view")]
    assert html.count("<button") == 3
    assert '<span aria-live="polite" data-graph-level="">100%</span>' in tools
    assert tools.index("data-graph-zoom-out") < tools.index("data-graph-level")
    assert tools.index("data-graph-level") < tools.index("data-graph-zoom-in")
    assert tools.index("data-graph-zoom-in") < tools.index("data-graph-fit")
    # the buttons are the script's: no request, and no form
    assert "hx-" not in tools
    assert 'type="button"' in tools


def test_the_frame_of_a_viewport_keeps_an_edge_in_forced_colors_mode() -> None:
    sheet = STYLES.stylesheet()
    assert "outline:1px solid transparent;outline-offset:-1px" in sheet


def test_the_buttons_of_a_viewport_are_named_by_the_texts() -> None:
    html = render(_graph(viewport=GraphViewport(height="small")))
    for name in ("Zoom in", "Zoom out", "Fit to view"):
        assert f'aria-label="{name}"' in html


@pytest.mark.asyncio
async def test_the_buttons_of_a_viewport_are_named_by_the_texts_of_the_context() -> None:
    texts = Texts(
        graph_zoom_in_label="Bigger", graph_zoom_out_label="Smaller", graph_fit_label="Whole"
    )
    async with ctx.scope("test", texts):
        html = render(_graph(viewport=GraphViewport(height="large")))

    for name in ("Bigger", "Smaller", "Whole"):
        assert f'aria-label="{name}"' in html

    assert "Zoom in" not in html


def test_the_labels_given_win_over_the_texts() -> None:
    html = render(
        _graph(
            viewport=GraphViewport(
                height="small", zoom_in_label="In", zoom_out_label="Out", fit_label="All"
            )
        )
    )
    for name in ("In", "Out", "All"):
        assert f'aria-label="{name}"' in html

    assert "Zoom in" not in html


@pytest.mark.parametrize("keyword", ["zoom_in_label", "zoom_out_label", "fit_label"])
def test_a_blank_label_of_the_buttons_is_refused(keyword: str) -> None:
    with pytest.raises(ValidationError):
        GraphViewport(**{keyword: "  "})  # pyright: ignore[reportArgumentType]


def test_the_texts_refuse_a_blank_label_of_the_buttons() -> None:
    for field in ("graph_zoom_in_label", "graph_zoom_out_label", "graph_fit_label"):
        with pytest.raises(ValidationError):
            Texts(**{field: " "})


def test_an_unknown_height_of_the_viewport_is_refused() -> None:
    with pytest.raises((MarkupError, ValidationError)):
        _graph(viewport=GraphViewport(height="huge"))  # pyright: ignore[reportArgumentType]


def test_a_viewport_is_a_state_with_a_medium_height_and_no_labels_by_default() -> None:
    viewport = GraphViewport()
    assert viewport.height == "medium"
    assert (viewport.zoom_in_label, viewport.zoom_out_label, viewport.fit_label) == (None,) * 3
    assert render(_graph(viewport=viewport)) == render(
        _graph(viewport=GraphViewport(height="medium"))
    )


def _root_classes(html: str) -> str:
    found = re.search(r'class="([^"]+)"', html)
    assert found is not None
    return found.group(1)


def test_the_heights_are_the_exported_literal_and_fixed_each() -> None:
    assert set(get_args(Size.__value__)) == {"small", "medium", "large"}
    sheet = STYLES.stylesheet()
    for height in ("20rem", "32rem", "max(32rem, 80dvh)"):
        assert f"{{height:{height}}}" in sheet

    heights = {
        height: _root_classes(render(_graph(viewport=GraphViewport(height=height))))
        for height in ("small", "medium", "large")
    }
    assert len(set(heights.values())) == 3


def test_every_step_but_the_full_one_has_a_rule_which_zooms_the_canvas_of_its_own_root() -> None:
    sheet = STYLES.stylesheet()
    for step in STEPS:
        selector = f'[data-graph-zoom="{step}"] > [data-graph-view] > [data-graph-canvas]'
        assert (selector in sheet) is (step != 100)

    assert "{zoom:0.5}" in sheet
    assert "{zoom:2}" in sheet
    # a rule which does not start from the root of the zoom would reach the graph inside a node
    for rule in re.findall(r"[^{}]*data-graph-zoom[^{}]*", sheet):
        assert re.search(r"\]\s>\s\[data-graph-view\]\s>\s\[data-graph-canvas\]$", rule.strip())


def test_the_steps_are_written_from_the_one_list_the_rules_are() -> None:
    assert tuple(graph_module._ZOOM_STEPS) == STEPS  # pyright: ignore[reportPrivateUsage]


def test_a_graph_inside_a_node_of_a_viewport_has_no_viewport_of_its_own() -> None:
    inner = ui.graph(_node("x"), label="Inner")
    html = render(
        ui.graph(_node("a", content=inner), label="Outer", viewport=GraphViewport(height="medium"))
    )
    assert html.count("data-graph-steps") == 1
    assert html.count("data-graph-tools") == 1
    assert html.count("data-graph-view") == 2
    assert html.count("data-graph-canvas") == 2


def test_a_viewport_graph_is_the_root_of_a_view_and_keeps_its_id() -> None:
    html = render(_big())
    assert f'id="{_big.target().id}"' in html
    assert "data-graph-tools" in html


def test_the_fit_icon_is_drawn_with_the_others() -> None:
    assert "fit" in get_args(IconName.__value__)
    assert "<path" in render(ui.icon("fit"))


def test_the_strokes_of_the_links_keep_their_width_at_any_zoom() -> None:
    assert "vector-effect:non-scaling-stroke" in STYLES.stylesheet()


def test_a_button_which_can_go_no_further_is_marked_by_the_script_alone() -> None:
    html = render(_graph(viewport=GraphViewport()))
    assert "aria-disabled" not in html
    assert "disabled" not in html.replace("aria-disabled", "")


def test_a_disabled_zoom_button_has_the_flat_look_of_a_button_without_dimming() -> None:
    # the buttons of the tools are buttons, whose own style draws aria-disabled flat
    from paive.components._graph import _TOOLS

    assert "aria-disabled" not in _TOOLS.css
    assert "opacity" not in _TOOLS.css


def test_a_node_is_a_fixed_width_with_a_gap_and_its_edge_darkens_under_the_pointer() -> None:
    sheet = STYLES.stylesheet()
    assert "width:13rem" in sheet
    assert "gap:0.5rem" in sheet
    assert "border-color:var(--pv-border-strong)" in sheet


def test_the_links_are_one_and_a_half_pixels_and_the_dashes_are_four_four() -> None:
    sheet = STYLES.stylesheet()
    assert "stroke-width:1.5" in sheet
    assert "stroke-dasharray:4 4" in sheet


def test_the_frame_is_the_canvas_with_28px_zoom_buttons() -> None:
    sheet = STYLES.stylesheet()
    # the ground of code: lighter than a card in the dark. The halo of a label is of that ground
    canvas = "light-dark(var(--pv-bg), var(--pv-surface-2))"
    frame = graph_module._VIEWPORT.css.replace(": ", ":")  # pyright: ignore[reportPrivateUsage]
    assert f"background:{canvas}" in frame
    assert f"[data-graph-text]{{stroke:{canvas}}}" in frame
    assert "width:1.75rem" in sheet


# -- the status, the description and the line of a node


def test_a_node_with_a_status_and_a_description_has_a_title_a_badge_and_a_meta_line() -> None:
    html = render(
        ui.graph(
            _node(
                "a",
                "Writer",
                status=GraphStatus(text="Running", tone="accent"),
                description="1.4 s",
            ),
            label="G",
        )
    )
    title = html.index(">Writer</div>")
    assert title < html.index(">Running</span>") < html.index(">1.4 s</div>")
    assert "var(--pv-accent-soft)" in STYLES.stylesheet()


def test_the_content_of_a_node_with_a_status_comes_after_the_meta_line() -> None:
    html = render(
        ui.graph(
            _node(
                "a",
                "Writer",
                status=GraphStatus(text="Running"),
                description="in queue",
                content=htmx.p("Details"),
            ),
            label="G",
        )
    )
    assert html.index("in queue") < html.index("<p>Details</p>")
    assert ">Writer</div>" in html


def test_a_description_alone_has_no_badge() -> None:
    html = render(ui.graph(_node("a", "Writer", description="not needed"), label="G"))
    assert ">Writer</div>" in html
    assert ">not needed</div>" in html
    assert "<span" not in html


def test_a_node_without_a_status_or_description_renders_as_before() -> None:
    html = render(ui.graph(_node("a", "Plain", content=htmx.p("Rich")), label="G"))
    assert "><p>Rich</p></div>" in html
    assert html.count("Plain") == 1  # only the aria-label


def test_the_text_of_a_status_and_of_a_description_is_escaped_and_not_blank() -> None:
    html = render(
        ui.graph(
            _node("a", status=GraphStatus(text=HOSTILE), description=HOSTILE),
            label="G",
        )
    )
    assert "<script>" not in html
    with pytest.raises((ValidationError, MarkupError)):
        GraphStatus(text=" ")

    with pytest.raises((ValidationError, MarkupError)):
        _node("a", description=" ")


def test_an_unknown_status_tone_is_refused() -> None:
    with pytest.raises((ValidationError, MarkupError)):
        GraphStatus(text="x", tone="loud")  # pyright: ignore[reportArgumentType]


def test_a_dashed_node_has_a_dashed_edge_and_the_text_stays_as_it_is() -> None:
    html = render(ui.graph(_node("a", line="dashed"), _node("b"), label="G"))
    dashed = re.search(r'class="([^"]*)"[^>]*data-graph-node="a"', html) or re.search(
        r'data-graph-node="a"[^>]*class="([^"]*)"', html
    )
    solid = re.search(r'data-graph-node="b"[^>]*class="([^"]*)"', html) or re.search(
        r'class="([^"]*)"[^>]*data-graph-node="b"', html
    )
    assert dashed is not None
    assert solid is not None
    assert len(dashed.group(1).split()) == len(solid.group(1).split()) + 1
    sheet = STYLES.stylesheet()
    assert "border-style:dashed" in sheet
    assert "opacity" not in sheet.split("border-style:dashed")[1].split("}")[0]


def test_an_unknown_node_line_is_refused() -> None:
    with pytest.raises((ValidationError, MarkupError)):
        _node("a", line="wavy")


# -- the legend


def _legend_graph(*items: GraphLegendItem, **more: object) -> str:
    return render(
        ui.graph(
            _node("a"),
            _node("b"),
            links=[_link("a", "b"), _link("a", "b", tone="success", line="dashed")],
            label="G",
            legend=items,
            **more,  # pyright: ignore[reportArgumentType]
        )
    )


def test_the_legend_draws_only_the_styles_some_link_uses() -> None:
    html = _legend_graph(
        GraphLegendItem(label="Hands over"),
        GraphLegendItem(label="Optional", line="dashed"),
        GraphLegendItem(label="Approved later", tone="success", line="dashed"),
        GraphLegendItem(label="Failed", tone="error"),
    )
    assert "Hands over" in html
    assert "Approved later" in html
    assert "Optional" not in html
    assert "Failed" not in html
    assert html.index("Hands over") < html.index("Approved later")


def test_a_legend_with_no_style_in_use_is_not_drawn() -> None:
    html = _legend_graph(GraphLegendItem(label="Failed", tone="error"))
    assert 'aria-label="Legend"' not in html
    assert "Failed" not in html
    assert 'aria-label="Legend"' not in _legend_graph()


def test_the_legend_is_a_named_list_after_the_view_and_outside_the_zoom() -> None:
    html = _legend_graph(GraphLegendItem(label="Hands over"), viewport=GraphViewport())
    assert '<ul aria-label="Legend"' in html
    assert html.index("data-graph-tools") < html.index('aria-label="Legend"')
    # the zoom scales the canvas inside the view only: the legend follows the view, a child of the
    # root, which is no part of the view
    assert html.index("data-graph-canvas") < html.index('aria-label="Legend"')


@pytest.mark.asyncio
async def test_the_name_of_the_legend_is_a_text() -> None:
    async with ctx.scope("t", Texts(graph_legend_label="Legenda")):
        assert 'aria-label="Legenda"' in _legend_graph(GraphLegendItem(label="Hands over"))


def test_an_unknown_legend_style_or_a_blank_label_is_refused() -> None:
    with pytest.raises((ValidationError, MarkupError)):
        GraphLegendItem(label="x", tone="loud")  # pyright: ignore[reportArgumentType]

    with pytest.raises((ValidationError, MarkupError)):
        GraphLegendItem(label="x", line="wavy")  # pyright: ignore[reportArgumentType]

    with pytest.raises((ValidationError, MarkupError)):
        GraphLegendItem(label=" ")


def test_the_samples_of_the_legend_are_styled_by_the_rules_of_the_links() -> None:
    html = _legend_graph(
        GraphLegendItem(label="Hands over"),
        GraphLegendItem(label="Approved later", tone="success", line="dashed"),
    )
    legend = html[html.index('aria-label="Legend"') :]
    # a sample is a path of the graph, with the tone and the line of its links: the rules of the
    # root which draw the paths of the links draw it, there are none of its own
    samples = re.findall(r"<line ([^>]*)>", legend)
    assert samples == [
        'x1="0" y1="4" x2="28" y2="4" data-graph-path="" data-graph-tone="info" '
        'data-graph-line="solid"',
        'x1="0" y1="4" x2="28" y2="4" data-graph-path="" data-graph-tone="success" '
        'data-graph-line="dashed"',
    ]
    sample = re.search(r'<svg width="28" height="8" [^>]*class="([^"]+)"', legend)
    assert sample
    assert "stroke" not in STYLES.stylesheet().split(f".{sample.group(1)}{{")[1].split("}")[0]


# -- picking a node: the button of its title and the current node


def _picked(*more: GraphNode, **given: object) -> str:
    return render(
        ui.graph(  # pyright: ignore[reportCallIssue]
            _node("a", "Writer", status=GraphStatus(text="Running"), action=_PICK_A),
            _node("b", "Reader", action=_PICK_B),
            _node("c", "Plain"),
            *more,
            links=[_link("a", "b"), _link("b", "c")],
            label="G",
            **given,  # pyright: ignore[reportArgumentType]
        )
    )


_PICK_A = Action(endpoint="/pick/a", method="post")
_PICK_B = Action(endpoint="/pick/b", method="get", busy=Target(id="panel"))


def _title_buttons(html: str) -> Sequence[str]:
    return re.findall(r"<button [^>]*data-graph-select[^>]*>[^<]*</button>", html)


def test_the_title_of_a_node_with_an_action_is_a_button_which_sends_it() -> None:
    html = _picked(id="flow")
    writer, reader = _title_buttons(html)
    assert 'type="button"' in writer
    assert 'hx-post="/pick/a"' in writer
    assert ">Writer</button>" in writer
    assert 'id="-select-flow-a"' in writer
    assert 'hx-get="/pick/b"' in reader
    assert 'data-busy="panel"' in reader
    # the button is the title, in its wrapper, which has the look of the title
    assert re.search(r'<div class="[^"]+"><button [^>]*>Writer</button></div>', html)
    # a node without a status shows its label as the button alone, with the plain look
    assert re.search(r"<div><button [^>]*>Reader</button></div>", html)
    # the plain node has no button and no current
    plain = html[html.index('data-graph-node="c"') :]
    assert "<button" not in plain.split("</div>")[0]


def test_the_buttons_of_one_graph_are_synced_the_last_pick_winning() -> None:
    html = _picked()
    for button in _title_buttons(html):
        assert 'hx-sync="closest [data-graph]:replace"' in button
        assert "id=" not in button  # a graph without an id gives its buttons none


def test_the_label_of_a_node_with_an_action_and_content_is_its_title_above_the_content() -> None:
    html = render(ui.graph(_node("a", "Job", content=htmx.p("Steps"), action=_PICK_A), label="G"))
    assert html.index(">Job</button>") < html.index("<p>Steps</p>")
    assert "<div><p>Steps</p></div>" in html


def test_the_current_node_with_an_action_is_marked_on_its_button() -> None:
    html = _picked(current="a")
    writer, reader = _title_buttons(html)
    assert 'aria-current="true"' in writer
    assert "aria-current" not in reader
    assert html.count("aria-current") == 1


def test_the_current_node_without_an_action_is_marked_on_the_node() -> None:
    html = _picked(current="c")
    assert re.search(r'<div [^>]*aria-current="true" data-graph-node="c"', html)
    assert html.count("aria-current") == 1


def test_a_current_key_which_names_no_node_is_refused() -> None:
    with pytest.raises(MarkupError, match="The current node 'z' is not the key of a node"):
        _picked(current="z")

    with pytest.raises(MarkupError, match="The current node 'a' is not"):
        render(ui.graph(label="G", current="a"))


def test_nodes_without_an_action_render_as_before() -> None:
    nodes = (
        _node("a", "Writer", status=GraphStatus(text="Running"), description="1.4 s"),
        _node("b", "Reader", content=htmx.p("Rich")),
        _node("c", "Plain"),
    )
    html = render(ui.graph(*nodes, links=[_link("a", "b")], label="G", id="flow"))
    assert "<button" not in html
    assert "aria-current" not in html
    assert "data-graph-select" not in html
    assert ">Writer</div>" in html
    assert "><p>Rich</p></div>" in html


def test_a_picked_node_keeps_its_fill_and_gets_an_accent_edge_and_a_ring_on_focus() -> None:
    sheet = STYLES.stylesheet()
    edge = "light-dark(var(--pv-accent), var(--pv-accent-fg))"
    # forced colours drop the shadow: a transparent outline, drawn there, is the second pixel
    assert f"border-color:{edge};box-shadow:0 0 0 1px {edge};outline:1px solid transparent" in sheet
    # the ring of the focus comes later, so it wins on a picked node with the focus
    assert sheet.index("outline:1px solid transparent}") < sheet.index(
        "[data-graph-select]:focus-visible){outline:2px"
    )
    # on the node which is current itself, and on the node whose title button is
    assert "[data-graph-node][aria-current=true]{" in sheet
    assert ":has(> * > [data-graph-select][aria-current=true]){" in sheet
    # the ring is round the node, not the button, 2px with a gap of 2px
    assert (
        ":has(> * > [data-graph-select]:focus-visible)"
        "{outline:2px solid var(--pv-focus);outline-offset:2px}"
    ) in sheet
    assert "min-height:1.5rem;margin-block:-0.125rem" in sheet
    # the whole node is a target of the pointer
    assert ":has(> * > [data-graph-select]){cursor:pointer}" in sheet


def test_an_action_of_a_node_is_kept_through_a_live_message() -> None:
    def live(current: str) -> str:
        return render(
            ui.graph(
                _node("a", action=_PICK_A),
                _node("b", action=_PICK_B),
                links=[_link("a", "b")],
                label="G",
                id="flow",
                live_endpoint="/events",
                current=current,
            )
        )

    # each message carries the current node it is sent with, the root as it was
    first, second = live("a"), live("b")
    assert 'id="-select-flow-a" type="button" aria-current="true"' in first
    assert 'id="-select-flow-b" type="button" aria-current="true"' in second
    assert first.split("<div", 2)[1] == second.split("<div", 2)[1]


def test_a_graph_with_picked_nodes_is_the_root_of_a_view_whose_id_the_buttons_take() -> None:
    @view
    def flow() -> Node:
        return ui.graph(_node("a", action=_PICK_A), label="G", current="a")

    html = render(flow())
    identifier = flow.target().id
    assert f'id="-select-{identifier}-a"' in html


def test_a_node_takes_an_action() -> None:
    assert _node("a").action is None
    assert _node("a", action=_PICK_A).action == _PICK_A


def test_the_title_is_described_by_the_status_and_the_meta_line_and_says_the_label_once() -> None:
    html = render(
        ui.graph(
            _node(
                "a",
                "Writer",
                status=GraphStatus(text="Running"),
                description="1.4 s",
                action=_PICK_A,
            ),
            _node("b", "Reader", status=GraphStatus(text="Waiting"), action=_PICK_B),
            _node("c", "Plain", description="in queue"),
            label="G",
            id="flow",
        )
    )
    writer, reader = _title_buttons(html)
    assert 'aria-describedby="-status-flow-a -meta-flow-a"' in writer
    assert 'aria-describedby="-status-flow-b"' in reader
    assert re.search(
        r'<div id="-status-flow-a" class="[^"]+"><span [^>]*>Running</span></div>', html
    )
    assert re.search(r'<div id="-meta-flow-a" class="[^"]+">1.4 s</div>', html)
    # the group of a node with an action has no name: the button says the label, once
    assert re.search(r'<div id="flow-a" role="group" data-graph-node="a"', html)
    assert html.count("Writer") == 1
    assert html.count("Reader") == 1
    # a node without an action is still a group named by its label, its parts without ids
    assert re.search(r'<div id="flow-c" role="group" aria-label="Plain" data-graph-node="c"', html)
    assert 'id="-meta-flow-c"' not in html


def test_without_an_id_the_title_button_is_described_by_nothing() -> None:
    html = render(
        ui.graph(
            _node("a", "Writer", status=GraphStatus(text="Running"), action=_PICK_A), label="G"
        )
    )
    assert "aria-describedby" not in html
    assert " id=" not in html
    assert html.count("Writer") == 1


def test_the_ids_of_the_title_buttons_and_their_parts_meet_no_id_of_a_node() -> None:
    # a second graph whose id is the first one's and a suffix, and keys which end as the suffixes
    def picked(*keys: str, graph_id: str) -> Node:
        return ui.graph(
            *(
                _node(key, status=GraphStatus(text="Running"), description="x", action=_PICK_A)
                for key in keys
            ),
            label=graph_id,
            id=graph_id,
        )

    html = render(
        htmx.div(
            picked("a", "a-select", "a-status", "a-meta", graph_id="flow"),
            picked("a", "flow-a", graph_id="flow_select"),
            picked("a", graph_id="select"),
        )
    )
    ids = re.findall(r' id="([^"]+)"', html)
    assert len(ids) == len(set(ids))
    assert len(ids) == 3 + 7 * 4


# the pairs of a text and what it is drawn on which a node writes, over the surface, and the label
# of a far link, drawn on the page
def _far_pairs(colors: Mapping[str, str]) -> Sequence[tuple[str, str]]:
    surface = colors["--pv-surface"]
    paints = [paint for _, paint in TONES.values() if paint is not None]
    node = [
        ("var(--pv-text)", "var(--pv-surface)"),
        ("var(--pv-muted)", "var(--pv-surface)"),
        ("var(--pv-muted)", "var(--pv-fill)"),
        ("var(--pv-accent-fg)", "var(--pv-accent-soft)"),
        *((paint.text, paint.soft) for paint in paints),
    ]
    return [
        (resolved(text, colors, surface), resolved(ground, colors, surface))
        for text, ground in node
    ]


def _faded(color: str, page: str, opacity: float, /) -> str:
    channels = " ".join(str(int(color[index : index + 2], 16)) for index in (1, 3, 5))
    return composited(f"rgb({channels} / {opacity:g})", page)


def test_what_steps_back_keeps_its_text_readable_in_both_schemes() -> None:
    sheet = graph_module.STYLES.stylesheet()
    node = re.search(r"\[data-graph-node\]\[data-graph-far\]\{opacity:([\d.]+)\}", sheet)
    label = re.search(
        r"\[data-graph-focus\] \[data-graph-text\]\[data-graph-far\]"
        r"\{opacity:([\d.]+);fill:var\(--pv-muted\)\}",
        sheet,
    )
    strokes = re.search(
        r"\[data-graph-path\], \[data-graph-head\]\)\[data-graph-far\]\{opacity:([\d.]+)\}", sheet
    )
    assert node is not None
    assert label is not None
    assert strokes is not None
    # the strokes step back further than any text
    assert float(strokes.group(1)) < float(node.group(1))
    for scheme in (0, 1):
        colors = scheme_values(scheme)
        # on the page, and on the canvas of a graph which has a frame
        canvas = resolved(scheme_side(PANEL_FILL, scheme), colors, "#000000")
        for page in (colors["--pv-bg"], canvas):
            for text, ground in _far_pairs(colors):
                faded = float(node.group(1))
                assert contrast(_faded(text, page, faded), _faded(ground, page, faded)) >= 4.5
            faded = float(label.group(1))
            assert contrast(_faded(colors["--pv-muted"], page, faded), page) >= 4.5
