import json
import math
import re
import time
from array import array
from collections import UserString
from collections.abc import Mapping, MutableMapping, MutableSequence, Sequence
from html import unescape
from types import MappingProxyType

import pytest
from haiway import ValidationError, ctx

from paive._hooks import SCROLL_CUE
from paive.components import (
    STYLES,
    Action,
    Column,
    ColumnSort,
    _buttons,  # pyright: ignore[reportPrivateUsage]
    _data,  # pyright: ignore[reportPrivateUsage]
    ui,
)
from paive.components._base import (
    CHEVRON_DOWN,
    CHEVRON_END,
    NARROW,
    PANEL_BACKGROUND,
    PANEL_FILL,
    STATE_MOTION,
    TONES,
)
from paive.components._data import (
    _JSON_BRANCH,  # pyright: ignore[reportPrivateUsage]
    _JSON_FOLD,  # pyright: ignore[reportPrivateUsage]
    _JSON_KEY,  # pyright: ignore[reportPrivateUsage]
    _JSON_LITERAL,  # pyright: ignore[reportPrivateUsage]
    _JSON_NUMBER,  # pyright: ignore[reportPrivateUsage]
    _JSON_PAIR,  # pyright: ignore[reportPrivateUsage]
    _JSON_ROW,  # pyright: ignore[reportPrivateUsage]
    _JSON_SIZE,  # pyright: ignore[reportPrivateUsage]
    _JSON_STRING,  # pyright: ignore[reportPrivateUsage]
    Term,
    code_block,
    json_block,
    json_view,
    key_values,
    table,
)
from paive.markup import MarkupError, Style, htmx, render
from paive.texts import Texts
from tests._helpers import (
    compact,
    composited,
    contrast,
    luminance,
    scheme_values,
    shallow_then_endless,
)
from tests._mixes import resolved, scheme_side

HOSTILE = '"><script>alert(1)</script>'


def _plain(markup: str) -> str:
    return re.sub(r' class="pv-[0-9a-f]+"', "", markup)


def test_code_block_holds_its_text_in_a_code_element_with_the_language() -> None:
    assert _plain(render(code_block("a <b>"))) == "<pre><code>a &lt;b&gt;</code></pre>"
    assert _plain(render(code_block("x", language="python"))) == (
        '<pre><code data-language="python">x</code></pre>'
    )
    assert "<script>" not in render(code_block("x", language=HOSTILE))
    labelled = render(code_block("x", label="Payload", language="json"))
    assert 'role="region"' in labelled
    assert 'aria-label="Payload"' in labelled


def test_json_block_is_the_indented_json_with_text_left_readable() -> None:
    written = _plain(render(json_block({"name": "Zażółć", "list": [1, None]})))
    assert written == (
        '<pre><code data-language="json">{\n'
        "  &quot;name&quot;: &quot;Zażółć&quot;,\n"
        "  &quot;list&quot;: [\n    1,\n    null\n  ]\n}</code></pre>"
    )
    assert 'tabindex="0"' in render(json_block([], label="Body"))
    assert "&lt;script&gt;" in render(json_block({"k": HOSTILE}))


def test_json_block_refuses_what_is_not_json() -> None:
    cyclic: MutableMapping[str, object] = {}
    cyclic["self"] = cyclic
    for value in (object(), {1, 2}, cyclic, {"k": b"x"}):
        with pytest.raises(MarkupError):
            json_block(value)  # pyright: ignore[reportArgumentType]


def test_json_block_writes_any_mapping_and_sequence_as_deep_as_json_writes() -> None:
    value: object = MappingProxyType({"a": range(2)})
    assert "&quot;a&quot;: [\n    0,\n    1\n  ]" in render(json_block(value))  # pyright: ignore[reportArgumentType]
    # no limit of its own: what parse_json_field reads back is shown again
    for _ in range(200):
        value = MappingProxyType({"a": value})

    assert render(json_block(value)).count("&quot;a&quot;: {") == 200  # pyright: ignore[reportArgumentType]

    # what holds itself, what is too deep for json and text which is not a str are refused
    holder: MutableMapping[str, object] = {}
    holder["a"] = MappingProxyType(holder)
    twice: MutableMapping[str, object] = {}
    twice["a"] = twice
    twice["b"] = twice
    endless = shallow_then_endless()
    assert not list(endless)  # read once: endlessly deep from now on
    for refused in (holder, twice, {"a": UserString("ab")}):
        started: float = time.process_time()
        with pytest.raises(MarkupError):
            json_block(refused)  # pyright: ignore[reportArgumentType]

        assert time.process_time() - started < 1

    # recursing until the stack runs out takes a while under the load of the whole suite (the
    # collector walks every object the levels made) - it is refused, its time is not the point
    refused = endless
    with pytest.raises(MarkupError):
        json_block(refused)  # pyright: ignore[reportArgumentType]


def test_json_block_and_json_view_refuse_numbers_which_json_has_no_form_for() -> None:
    for number in (math.nan, math.inf, -math.inf):
        with pytest.raises(MarkupError):
            json_block({"n": number})
        with pytest.raises(MarkupError):
            json_view([number])


def test_json_view_shows_every_type_by_its_form() -> None:
    written = _plain(render(json_view({"s": "a<b", "n": 1.5, "t": True, "f": False, "z": None})))
    assert written.startswith("<div><details open><summary><span>{ 5 keys }</span></summary>")
    assert "&quot;s&quot;</span>:</span> <span>&quot;a&lt;b&quot;</span>" in written
    assert "<span>1.5</span>" in written
    assert "<span>true</span>" in written
    assert "<span>false</span>" in written
    assert "<span>null</span>" in written


def test_json_view_gives_every_type_its_own_style() -> None:
    written = render(json_view(["s", 7, True, None]))
    names = re.findall(
        r'<span class="(pv-[0-9a-f]+)">(?:&quot;s&quot;|7|true|null)</span>', written
    )
    assert len(names) == 4
    # a string and a number and a literal differ, and true and null are of one kind
    assert names[0] != names[1] != names[2]
    assert names[2] == names[3]


def test_json_view_opens_the_levels_it_is_told_to() -> None:
    value = {"a": {"b": {"c": [1]}}}
    assert render(json_view(value, expanded=0)).count("<details open>") == 0
    assert render(json_view(value)).count("<details open>") == 1
    assert render(json_view(value, expanded=2)).count("<details open>") == 2
    assert render(json_view(value, expanded=9)).count("<details open>") == 4


def test_json_view_shows_the_size_of_objects_and_arrays() -> None:
    written = _plain(render(json_view({"a": [1, 2, 3], "b": {"c": 1}, "d": [], "e": {}})))
    assert "<span>[ 3 items ]</span>" in written
    assert "<span>{ 1 key }</span>" in written
    assert "<span>{ 4 keys }</span>" in written
    assert render(json_view([1])).count("[ 1 item ]") == 1
    # an empty one is a row, with nothing to open
    assert written.count("<details") == 3
    assert "<span>[ 0 items ]</span>" in written
    assert "<span>{ 0 keys }</span>" in written


@pytest.mark.asyncio
async def test_json_view_writes_the_sizes_as_the_texts_say() -> None:
    words = Texts(
        json_view_keys="kluczy: {count}",
        json_view_one_key="1 klucz",
        json_view_items="pozycji: {count}",
        json_view_one_item="1 pozycja",
    )
    async with ctx.scope("test", words):
        written = render(json_view({"a": [1], "b": [1, 2], "c": {"d": 1}}))
    assert "{ kluczy: 3 }" in written
    assert "[ 1 pozycja ]" in written
    assert "[ pozycji: 2 ]" in written
    assert "{ 1 klucz }" in written


def test_json_view_keeps_the_colon_of_a_key_in_the_text_muted_by_the_pair() -> None:
    written = render(json_view({"a": 1, "b": [5]}, expanded=2))
    pair, key = _JSON_PAIR.name, _JSON_KEY.name
    # a key has its own colour inside the muted pair, an index is muted with its colon
    assert f'<span class="{pair}"><span class="{key}">&quot;a&quot;</span>:</span> ' in written
    assert f'<span class="{pair}">0:</span> <span' in written
    assert _rule(_JSON_PAIR, "")["color"] == "var(--pv-muted)"
    assert _rule(_JSON_KEY, "")["color"] == "var(--pv-accent-fg)"


def test_json_view_of_a_value_of_1200_by_1200_fits_the_size_of_a_render() -> None:
    # at the default max_items, 200 by 200 rows and the thousand of the folds: every row is as
    # small as it can be, so neither an array of arrays nor an object of objects outgrows the
    # 8 MB a render takes by default
    arrays = render(json_view([list(range(1200)) for _ in range(1200)]))
    assert _plain(arrays).count("<div><span>") == 200 * 200 + 1000
    objects = render(
        json_view({f"key{row}": {f"key{at}": at for at in range(1200)} for row in range(1200)})
    )
    assert len(objects.encode()) < 8 * 1024 * 1024
    assert "1000 more" in objects


def test_json_view_lists_max_items_and_folds_the_rest_behind_a_link() -> None:
    written = _plain(render(json_view(list(range(10)), max_items=3)))
    assert "[ 10 items ]" in written
    # the first three rows are in the tree, the other seven in a closed fold, which is the link
    before, fold = written.split("<details><summary>")
    assert before.count("<div><span>") == 3
    assert fold.startswith("7 more</summary>")
    assert fold.count("<div><span>") == 7
    assert "<details open>" not in fold
    translated = render(
        json_view({str(index): index for index in range(5)}, max_items=1, more="{count} de plus")
    )
    assert "4 de plus" in translated
    assert "more" not in render(json_view(list(range(3)), max_items=3))


def test_json_view_counts_only_the_members_beyond_the_ceiling_of_a_fold() -> None:
    written = _plain(render(json_view(list(range(1500)), max_items=100)))
    assert written.count("<div><span>") == 100 + 1000
    assert "1000 more</summary>" in written
    assert "<div>400 more</div>" in written
    assert "1100:" not in written


def test_json_view_draws_one_thousand_rows_in_folds_for_the_whole_value() -> None:
    # forty lists of 1200: the rows before the folds are drawn as ever, the first fold takes the
    # thousand, the folds after it only count their members - and the page stays within its size
    written = _plain(render(json_view([list(range(1200)) for _ in range(40)])))
    assert written.count("<div><span>") == 40 * 200 + 1000
    assert written.count("1000 more</summary>") == 1
    assert written.count("<div>1000 more</div>") == 39


def test_json_view_of_a_large_nested_value_is_written_fast() -> None:
    started = time.process_time()
    written = _plain(render(json_view([list(range(1200)) for _ in range(1200)], max_items=100)))
    assert time.process_time() - started < 5
    assert written.count("<div><span>") == 100 * 100 + 1000


def test_json_view_spends_the_rows_of_its_folds_at_every_depth(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(_data, "_MAX_JSON_FOLDED", 5)
    written = _plain(render(json_view([[1, 2, 3], [4, 5, 6], [7, 8, 9]], max_items=0)))
    # the first list and its three members, the second list: then the budget is spent, its
    # members and the third list are only counted
    assert written.count("<div><span>") == 3
    assert "2 more</summary>" in written
    assert "<div>3 more</div>" in written
    assert "<div>1 more</div>" in written
    assert "7" not in written.replace("[ 3 items ]", "")


def test_json_view_stops_at_max_depth_and_still_shows_the_value() -> None:
    value: object = "deep"
    for _ in range(100):
        value = [value]
    written = render(json_view(value, max_depth=3, expanded=9, truncated="cut"))  # pyright: ignore[reportArgumentType]
    assert written.count("<details") == 3
    assert "cut" in written
    assert "deep" not in written
    assert "deep" in render(json_view([[["deep"]]], max_depth=3, expanded=9))
    # however deep, what is drawn is no deeper than the renderer allows
    assert render(json_view(value, max_depth=40, expanded=99))  # pyright: ignore[reportArgumentType]


def test_a_value_which_holds_itself_ends_at_the_depth() -> None:
    cyclic: MutableSequence[object] = []
    cyclic.append(cyclic)
    assert "…" in render(json_view(cyclic, max_depth=5, expanded=9))  # pyright: ignore[reportArgumentType]


def test_json_view_escapes_what_it_shows() -> None:
    written = render(json_view({HOSTILE: [HOSTILE]}, expanded=9, label=HOSTILE))
    assert "<script>" not in written
    assert written.count("&lt;script&gt;") >= 3


def test_json_view_with_a_label_is_a_focusable_named_region() -> None:
    labelled = render(json_view({"a": 1}, label="Body"))
    assert 'role="region"' in labelled
    assert 'aria-label="Body"' in labelled
    assert 'tabindex="0"' in labelled
    plain = render(json_view({"a": 1}))
    assert "region" not in plain
    assert "tabindex" not in plain


def test_json_view_shows_a_scalar_and_refuses_what_is_not_json() -> None:
    assert "&quot;x&quot;" in render(json_view("x"))
    assert "<details" not in render(json_view(3))
    # text which is not a str is not shown as its letters, nor bytes as their numbers: as json
    # refuses to write them
    for value in (object(), b"x", {1, 2}, UserString("ab"), array("w", "ab"), memoryview(b"x")):
        with pytest.raises(MarkupError):
            json_view(value)  # pyright: ignore[reportArgumentType]
    assert "[ 2 items ]" in render(json_view(array("i", (1, 2))))  # pyright: ignore[reportArgumentType]
    with pytest.raises(MarkupError):
        json_view({"n": 10**5000})


def test_json_view_refuses_limits_out_of_range() -> None:
    for options in ({"max_depth": 0}, {"max_depth": 41}, {"expanded": -1}, {"max_items": -1}):
        with pytest.raises(MarkupError):
            json_view([], **options)  # pyright: ignore[reportArgumentType]


def test_key_values_are_a_description_list() -> None:
    written = _plain(
        render(key_values(Term(name="Name", value="Ada"), Term(name="Tags", value=htmx.b("x"))))
    )
    assert written == "<dl><dt>Name</dt><dd>Ada</dd><dt>Tags</dt><dd><b>x</b></dd></dl>"
    pairs = _plain(render(key_values(Term(name="a", value="1"), Term(name="a", value="2"))))
    assert pairs == "<dl><dt>a</dt><dd>1</dd><dt>a</dt><dd>2</dd></dl>"
    assert _plain(render(key_values())) == "<dl></dl>"
    assert "<script>" not in render(key_values(Term(name=HOSTILE, value=HOSTILE)))


def test_key_values_in_columns_group_each_pair_and_look_different() -> None:
    term = Term(name="a", value="1")
    columns = _plain(render(key_values(term, layout="columns")))
    assert columns == "<dl><div><dt>a</dt><dd>1</dd></div></dl>"
    assert render(key_values(term, layout="columns")) != render(key_values(term))


def test_key_values_refuse_what_is_not_a_term_or_a_layout() -> None:
    with pytest.raises(MarkupError):
        key_values(Term(name="a", value="1"), layout="grid")  # pyright: ignore[reportArgumentType]
    for items in (
        [{"a": "1"}],
        [[Term(name="a", value="1")]],
        [("a", "1")],
        ["ab"],
        [Term(name="a", value="1"), None],
    ):
        with pytest.raises(MarkupError):
            key_values(*items)  # pyright: ignore[reportArgumentType]


def test_ui_has_the_data_components_and_their_styles_are_declared() -> None:
    declared = STYLES.stylesheet()
    for node in (
        ui.json_view({"a": [1, "b", None, True]}),
        ui.key_values(Term(name="a", value="b")),
        ui.key_values(Term(name="a", value="b"), layout="columns"),
        ui.json_block({"a": 1}),
    ):
        names = re.findall(r"pv-[0-9a-f]{16}", render(node))
        assert names
        assert all(f".{name}" in declared for name in names)


# -- the template of json_view, the width of a copyable block, the baselines


def test_json_view_writes_the_count_of_the_members_left_out_with_its_template() -> None:
    html = render(json_view(list(range(5)), max_items=2, more="další: {count}"))
    assert "další: 3" in html


@pytest.mark.parametrize(
    "more", ["{nope}", "{0}", "{", "{count[0]}", "{count.real.x}", "{count!z}"]
)
def test_json_view_refuses_a_template_with_another_placeholder(more: str) -> None:
    with pytest.raises(MarkupError, match="count"):
        json_view([1], more=more)

    # also where nothing is left out
    with pytest.raises(MarkupError):
        json_view([1, 2, 3], max_items=1, more=more)


def test_json_view_keeps_braces_written_twice() -> None:
    assert "{3}" in render(json_view([1, 2, 3, 4], max_items=1, more="{{{count}}}"))


def test_a_copyable_code_block_is_as_wide_as_a_plain_one() -> None:
    from paive.components._buttons import (
        _COPY_ROW,  # pyright: ignore[reportPrivateUsage]
    )
    from paive.components._data import (
        _CODE_COPYABLE,  # pyright: ignore[reportPrivateUsage]
    )

    # the wrapper does not shrink its children to their text: no justify-items
    assert "justify-items" not in _CODE_COPYABLE.css
    assert "display:grid" in _CODE_COPYABLE.css.replace(": ", ":")
    assert "justify-self:start" in _COPY_ROW.css.replace(": ", ":")
    # the status is 8px from the button, and has a check once it has a text
    assert "gap:0.5rem" in _COPY_ROW.css.replace(": ", ":")
    assert " > [role=status]:not(:empty)::before{" in _COPY_ROW.css.replace(": ", ":")


def test_key_values_put_a_name_and_its_value_on_one_baseline() -> None:
    from paive.components._data import (
        _KEY_VALUES,  # pyright: ignore[reportPrivateUsage]
    )

    assert "align-items:baseline" in _KEY_VALUES.css.replace(": ", ":")


def _sort(order: str = "none") -> ColumnSort:
    return ColumnSort(
        action=Action(endpoint="/rows?sort=name", method="get", target="#rows"),
        order=order,  # pyright: ignore[reportArgumentType]
    )


def test_only_a_sortable_column_needs_a_name() -> None:
    assert "<th" in render(table([Column(name="")], [["a"]], label="T"))
    with pytest.raises(MarkupError, match="sortable column"):
        table([Column(name=" ", sort=_sort())], [["a"]], label="T")


def test_a_sortable_column_is_a_button_sending_its_action() -> None:
    html = render(table([Column(name="Name", sort=_sort())], [["a"]], label="T"))
    head = html[html.index("<th") : html.index("</th>")]
    assert "<button" in head
    assert 'type="button"' in head
    assert 'hx-get="/rows?sort=name"' in head
    assert 'hx-target="#rows"' in head
    assert 'hx-sync="this:drop"' in head
    assert "Name" in head
    assert "aria-sort" not in html
    assert "<svg" not in head


def test_a_sorted_column_tells_its_direction_by_aria_sort_and_a_decorative_chevron() -> None:
    for order in ("ascending", "descending"):
        html = render(table([Column(name="Name", sort=_sort(order))], [["a"]], label="T"))
        head = html[html.index("<th") : html.index("</th>")]
        assert f'aria-sort="{order}"' in head
        assert head.count("<svg") == 1
        assert 'aria-hidden="true"' in head

    asc = render(table([Column(name="N", sort=_sort("ascending"))], [["a"]], label="T"))
    desc = render(table([Column(name="N", sort=_sort("descending"))], [["a"]], label="T"))
    assert asc != desc


def test_the_chevron_of_a_numeric_column_comes_before_its_label() -> None:
    def head(numeric: bool) -> str:
        column = Column(name="Cost", numeric=numeric, sort=_sort("ascending"))
        html = render(table([column], [["1"]], label="T"))
        return html[html.index("<button") : html.index("</button>")]

    assert head(False).index("Cost") < head(False).index("<svg")
    assert head(True).index("<svg") < head(True).index("Cost")


def _panel_grounds(scheme: int) -> Sequence[str]:
    """What the texts of a block of code or JSON are read on: the block, and a row under the
    pointer."""
    colors = scheme_values(scheme)
    panel = resolved(scheme_side(PANEL_FILL, scheme), colors, colors["--pv-surface"])
    return (panel, composited(colors["--pv-fill-ghost-hover"], panel))


def test_code_and_json_are_a_step_lighter_than_a_card_in_the_dark() -> None:
    for style in (
        _data._CODE,  # pyright: ignore[reportPrivateUsage]
        _data._JSON_VIEW,  # pyright: ignore[reportPrivateUsage]
        _buttons._COPY_VALUE_TEXT,  # pyright: ignore[reportPrivateUsage]
    ):
        # the ground of the element around them, where it gives one, as a chat bubble does
        assert _rule(style, "")["background"] == PANEL_BACKGROUND
    dark = scheme_values(1)
    assert _panel_grounds(0)[0] == scheme_values(0)["--pv-bg"]
    assert luminance(_panel_grounds(1)[0]) > luminance(dark["--pv-surface"])


@pytest.mark.parametrize("scheme", [0, 1], ids=["light", "dark"])
def test_the_strings_of_json_are_readable_on_the_ground_of_a_block(scheme: int) -> None:
    colors = scheme_values(scheme)
    found = re.search(r"color:(var\([^;}]*)", _JSON_STRING.css.replace(": ", ":"))
    assert found is not None
    for ground in _panel_grounds(scheme):
        assert contrast(resolved(found.group(1), colors, ground), ground) >= 4.5


@pytest.mark.parametrize("scheme", [0, 1], ids=["light", "dark"])
@pytest.mark.parametrize("style", [_JSON_KEY, _JSON_PAIR, _JSON_NUMBER, _JSON_LITERAL, _JSON_SIZE])
def test_the_marks_of_json_are_readable_on_the_ground_of_a_block(scheme: int, style: Style) -> None:
    colors = scheme_values(scheme)
    found = re.search(r"color:var\((--[\w-]+)\)", style.css.replace(": ", ":"))
    assert found is not None
    for ground in _panel_grounds(scheme):
        assert contrast(colors[found.group(1)], ground) >= 4.5


@pytest.mark.parametrize("scheme", [0, 1], ids=["light", "dark"])
def test_the_tones_are_readable_on_the_ground_of_a_block(scheme: int) -> None:
    # the outcome of a span in its details, the lines and the labels of a graph on its canvas
    colors = scheme_values(scheme)
    ground = _panel_grounds(scheme)[0]
    for tone, (_, paint) in TONES.items():
        if paint is not None:
            assert contrast(resolved(paint.text, colors, ground), ground) >= 4.5, tone
            assert contrast(resolved(paint.color, colors, ground), ground) >= 4.5, tone


def test_an_unsortable_column_has_no_button_and_no_aria_sort() -> None:
    html = render(table(["Name", Column(name="N")], [["a", "b"]], label="T"))
    assert "<button" not in html
    assert "aria-sort" not in html


def test_an_unknown_sort_order_is_refused() -> None:
    with pytest.raises(ValidationError):
        _sort("sideways")


def test_row_headers_make_the_first_cell_of_every_row_a_row_header() -> None:
    html = render(table(["Name", "Qty"], [["a", "1"], ["b", "2"]], label="T", row_headers=True))
    body = html[html.index("<tbody") :]
    assert body.count('<th scope="row">') == 2
    assert body.count("<td") == 2
    assert '<th scope="row">a</th><td>1</td>' in body
    plain = render(table(["Name", "Qty"], [["a", "1"]], label="T"))
    assert 'scope="row"' not in plain


def test_a_numeric_first_column_keeps_its_alignment_as_a_row_header() -> None:
    html = render(table([Column(name="N", numeric=True)], [["1"]], label="T", row_headers=True))
    # the style of the numeric cells, tabular digits included
    header = re.search(r'<th scope="row" data-numeric="" class="(pv-[0-9a-f]{16})">1</th>', html)
    assert header is not None
    cell = render(table([Column(name="N", numeric=True)], [["1"]], label="T"))
    assert f'<td class="{header[1]}">1</td>' in cell


def test_the_sort_button_is_a_target_of_at_least_24px() -> None:
    assert "min-height:24px" in compact(_data.STYLES)


def test_the_quotes_of_a_json_key_are_hidden_but_stay_in_the_text() -> None:
    written = render(json_view({"a": 1, 'say "x"': 2}))
    keys = re.findall(rf'<span class="{_JSON_KEY.name}">([^<]*)</span>', written)
    # as json writes them: what is selected and copied is still JSON
    assert [json.loads(unescape(key)) for key in keys] == ["a", 'say "x"']
    look = _rule(_JSON_KEY, "")
    # one character of the monospace font at each end is clipped, and the room of it taken back
    assert look["clip-path"] == "inset(0 1ch)"
    assert look["margin-inline"] == "-1ch"


def test_the_rows_of_a_json_view_are_as_wide_as_the_view_and_indented_by_their_own_padding() -> (
    None
):
    written = render(json_view({"a": {"b": {"c": 1}}}, expanded=3))
    # the members around a row only say how deep it is
    depths = [_data._JSON_INDENTS[depth] for depth in range(3)]  # pyright: ignore[reportPrivateUsage]
    assert [written.index(f'class="{style.name}"') for style in depths] == sorted(
        written.index(f'class="{style.name}"') for style in depths
    )
    for depth, style in enumerate(depths, start=1):
        assert _rule(style, "") == {"--pvi-json-indent": f"{depth}rem"}
    for style, room in ((_JSON_BRANCH, "0rem"), (_JSON_ROW, "1.25rem"), (_JSON_FOLD, "1.25rem")):
        padding = _rule(style, "")["padding-inline-start"]
        assert padding == f"calc(var(--pvi-json-indent, 0rem) + {room})"


def test_the_key_of_a_json_row_keeps_its_width() -> None:
    assert _rule(_JSON_PAIR, "")["flex"] == "none"
    # a long value goes under its key instead of shrinking to a few characters a line
    assert _rule(_JSON_BRANCH, "")["flex-wrap"] == "wrap"
    assert _rule(_JSON_ROW, "")["flex-wrap"] == "wrap"


def test_a_branch_of_a_json_view_has_its_chevron_turning_where_it_is_open_in_its_own_style() -> (
    None
):
    chevron = _rule(_JSON_BRANCH, "::before")
    assert chevron["transform"] == CHEVRON_END
    assert chevron["border-bottom"] == "2px solid currentcolor"
    assert _rule(_JSON_BRANCH, ":where([open] > *)::before") == {"transform": CHEVRON_DOWN}
    # the view holds no rule of the chevron of its own
    assert "::before" not in _data._JSON_VIEW.css  # pyright: ignore[reportPrivateUsage]


def test_the_fold_of_a_json_view_tells_whether_it_is_open_by_a_chevron_after_its_link() -> None:
    chevron = _rule(_JSON_FOLD, "::after")
    assert chevron["transform"] == CHEVRON_END
    assert chevron["content"] == '""'
    assert _rule(_JSON_FOLD, ":where([open] > *)::after") == {"transform": CHEVRON_DOWN}
    # one chevron for the branches, the fold and the data of a chart
    for key, value in _data.CHEVRON.items():
        assert _rule(_JSON_BRANCH, "::before")[key] == value
        assert chevron[key] == value


def test_the_rows_of_a_json_view_are_targets_of_at_least_24px() -> None:
    assert _rule(_JSON_BRANCH, "")["min-height"] == "24px"
    assert _rule(_JSON_FOLD, "")["min-height"] == "24px"
    assert _rule(_JSON_ROW, "")["min-height"] == "24px"


def test_table_region_carries_the_scroll_cue() -> None:
    written = render(table(["A"], [["x"]], label="Things"))
    assert written.startswith(f'<div data-{SCROLL_CUE}="" ')


def _rule(style: Style, suffix: str, /) -> Mapping[str, str | int]:
    # the declarations of the rule of ``style`` for ``suffix`` outside of any media query
    for rule in style.rules:
        if rule.suffix == suffix and rule.condition is None:
            return dict(rule.declarations)

    raise AssertionError(suffix)


def test_the_cells_of_a_table_are_aligned_by_the_start_and_the_end_of_the_line() -> None:
    css = _data.TABLE.css
    assert "left" not in css
    assert "right" not in css
    assert _rule(_data.TABLE, " th")["text-align"] == "start"
    assert _rule(_data.TABLE, " th[data-numeric]")["text-align"] == "end"
    assert "text-align:end" in _data._NUMERIC.css.replace(": ", ":")  # pyright: ignore[reportPrivateUsage]


def test_the_bar_of_the_current_row_is_on_the_start_side_of_the_line() -> None:
    bar = _rule(_data.TABLE, ' tr[aria-current="true"] > :first-child::before')
    assert bar["inset-inline-start"] == "0"
    assert bar["inset-block"] == "0"
    assert bar["width"] == "3px"
    assert _rule(_data.TABLE, ' tr[aria-current="true"] > :first-child')["position"] == "relative"
    # no physical side, and no shadow which has none
    assert "inset 3px" not in _data.TABLE.css
    assert "left" not in "".join(bar)


def test_a_row_is_the_padding_of_the_board_around_one_line_and_its_cells_are_centred() -> None:
    # 7px + 20px (14px text on 20px) + 7px + the 1px divider is 35px; the 24px of a checkbox or of a
    # small button makes it 7 + 24 + 7 + 1 = 39px, the row of the design
    cell = _rule(_data.TABLE, " td")
    assert cell["padding"] == "0.4375rem 0.625rem"
    assert cell["border-bottom"] == "1px solid var(--pv-border)"
    assert 7 * 2 + 24 + 1 == 39
    assert _rule(_data.TABLE, "")["line-height"] == "calc(20 / 14)"
    # a badge or a title beside an avatar and a name stands at the middle of the row, and a head
    # (a sort button of 24px beside a plain text) is centred the same way
    for suffix in (" td", " th", " tbody th"):
        assert _rule(_data.TABLE, suffix)["vertical-align"] == "middle"
    assert _rule(_data.TABLE, " th")["padding"] == cell["padding"]


def test_the_states_of_a_table_move_by_the_motion_of_a_state() -> None:
    assert _rule(_data.TABLE, " tbody tr")["transition"] == STATE_MOTION
    assert _rule(_data.TABLE, ' tbody tr:not([aria-current="true"]):hover')["background"] == (
        "var(--pv-fill-ghost-hover)"
    )
    assert f"transition:{STATE_MOTION}" in _data._SORT.css.replace(": ", ":")  # pyright: ignore[reportPrivateUsage]


def test_the_key_values_stack_under_the_narrow_breakpoint_of_the_layout() -> None:
    conditions = {rule.condition for rule in _data._KEY_VALUES.rules}  # pyright: ignore[reportPrivateUsage]
    assert NARROW in conditions
    assert "40rem" not in _data._KEY_VALUES.css  # pyright: ignore[reportPrivateUsage]
