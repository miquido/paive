import copy
import random
import re
import time
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, Literal, get_args, get_type_hints

import pytest
from haiway import State, ValidationError
from starlette.requests import Request

from paive.markup import (
    Intersection,
    Location,
    MarkupError,
    Poll,
    PushUrl,
    Redirect,
    ReplaceUrl,
    ScrollTo,
    Swap,
    Trigger,
    htmx,
    render,
)
from paive.markup import _htmx_values as values_module
from paive.markup._elements import Div
from paive.markup._htmx import SwapModifiers, TriggerModifiers
from paive.markup._htmx_values import (
    _FETCH_CONFIG,  # pyright: ignore[reportPrivateUsage]
    _SETTINGS,  # pyright: ignore[reportPrivateUsage]
    _TRIGGER_TOKENS,  # pyright: ignore[reportPrivateUsage]
    FetchConfig,
    HtmxSettings,
    _split_triggers,  # pyright: ignore[reportPrivateUsage]
    check_hx_config,
    check_scroll_targets,
    check_select_oob,
    check_settings,
    check_swap,
    check_sync,
    check_trigger,
    triggers_text,
)
from paive.markup._spec import SPECS
from paive.markup._values import MAX_GRAMMAR_LENGTH
from tests._asgi import request_of

BUILD = Path(__file__).parent.parent / "src" / "paive" / "htmx.min.js"
SSE_BUILD = Path(__file__).parent.parent / "src" / "paive" / "hx-sse.min.js"


def test_the_typed_htmx_attributes_are_the_ones_of_the_vendored_build() -> None:
    in_build = set(re.findall(r"hx-[a-z-]+", BUILD.read_text(encoding="utf-8")))
    # hx-on is code and hx-status: is given as a mapping, "hx-" alone is a prefix
    in_build -= {"hx-", "hx-on", "hx-status"}
    # the attributes of the bundled hx-sse extension, which has the same tag as the core
    in_sse = set(re.findall(r"hx-sse:[a-z]+", SSE_BUILD.read_text(encoding="utf-8")))
    assert in_sse == {"hx-sse:connect", "hx-sse:close"}
    offered = {name for name in SPECS["div"].kinds() if name.startswith("hx-")}
    assert {name for name in offered if not name.endswith(":inherited")} == in_build | in_sse
    # inherited are the ones htmx looks up through the parents: read by its attribute lookup,
    # by its JSON values reader, or as the verb of a request
    text: str = BUILD.read_text(encoding="utf-8")
    looked_up = set(re.findall(r'#(?:E|q)\([a-z.]+,"(hx-[a-z-]+)"', text)) - {"hx-"}
    verbs = {f"hx-{verb}" for verb in ("get", "post", "put", "patch", "delete", "query")}
    assert {f"{name}:inherited" for name in looked_up | verbs} == {
        name for name in offered if name.endswith(":inherited")
    }


def test_every_element_takes_htmx_attributes() -> None:
    for tag, spec in SPECS.items():
        assert "hx-get" in spec.kinds(), tag
        assert "hx-swap" in spec.kinds(), tag


def test_hx_on_is_not_available() -> None:
    kwargs: Mapping[str, Any] = {"hx_on": "alert(1)"}
    with pytest.raises(MarkupError):
        htmx.div(**kwargs)

    with pytest.raises(MarkupError):
        htmx.div(**{"hx_on:click": "x"})


def test_swap_values() -> None:
    assert render(htmx.div(hx_swap="outerHTML")) == '<div hx-swap="outerHTML"></div>'
    swap = htmx.swap("innerHTML", swap_delay="100ms", transition=True, scroll="top", target="#x")
    assert render(htmx.div(hx_swap=swap)) == (
        '<div hx-swap="innerHTML swap:100ms scroll:top target:#x transition:true"></div>'
    )
    # text with modifiers is as good as a ``Swap``, and checked the same
    assert render(htmx.div(hx_swap="outerHTML transition:true")) == (
        '<div hx-swap="outerHTML transition:true"></div>'
    )
    assert swap == Swap(
        style="innerHTML", swap_delay="100ms", transition=True, scroll="top", target="#x"
    )


@pytest.mark.parametrize(
    "swap",
    ["nope", "innerHTML swap:soon", "innerHTML scroll:left", "innerHTML foo:bar", "innerHTML swap"],
)
def test_bad_swaps_are_refused(swap: str) -> None:
    with pytest.raises(MarkupError):
        htmx.div(hx_swap=swap)


def test_triggers() -> None:
    assert render(htmx.div(hx_trigger="pv:ready from:body")) == (
        '<div hx-trigger="pv:ready from:body"></div>'
    )
    built = htmx.trigger("input", changed=True, delay="500ms")
    polled = htmx.every("2s")
    assert render(htmx.div(hx_trigger=[built, polled])) == (
        '<div hx-trigger="input changed delay:500ms, every 2s"></div>'
    )
    assert render(htmx.div(hx_trigger=htmx.trigger("click", from_="form input"))) == (
        '<div hx-trigger="click from:&quot;form input&quot;"></div>'
    )
    assert isinstance(built, Trigger)
    assert isinstance(polled, Poll)


@pytest.mark.parametrize(
    "trigger",
    [
        "click[ctrlKey]",
        "keyup[key=='Enter']",
        "js:evil()",
        "click from:body[x]",
        "{x}",
        "click delay:soon",
        "click wat",
        "every soon",
        "",
        "1click",
        "click, ",
    ],
)
def test_filters_and_code_in_triggers_are_refused(trigger: str) -> None:
    with pytest.raises(MarkupError):
        htmx.div(hx_trigger=trigger)


# the parts the split of the vendored htmx gives, recorded by running it under node: the
# expression looks at the text after each comma, so unbalanced text is cut as it decides
@pytest.mark.parametrize(
    ("text", "parts"),
    [
        ("", [""]),
        (",", ["", ""]),
        ("a,", ["a", ""]),
        (",a", ["", "a"]),
        ("a,,b", ["a", "", "b"]),
        (" a , b ,c ", [" a ", " b ", "c "]),
        ("click, keyup", ["click", " keyup"]),
        ("click,\nkeyup", ["click", "\nkeyup"]),
        ('click from:"a, b", keyup', ['click from:"a, b"', " keyup"]),
        ("click from:'a, b', keyup", ["click from:'a, b'", " keyup"]),
        ("click[ctrlKey, shiftKey], keyup", ["click[ctrlKey, shiftKey]", " keyup"]),
        ("click from:div:is(.a,.b), keyup", ["click from:div:is(.a,.b)", " keyup"]),
        ("every 2s [x], click", ["every 2s [x]", " click"]),
        ("load, revealed threshold:0.5", ["load", " revealed threshold:0.5"]),
        ("(a,(b),c)", ["(a", "(b),c)"]),
        ("click, keyup)", ["click, keyup)"]),
        ("click, keyup]", ["click, keyup]"]),
        ("click, keyup[", ["click", " keyup["]),
        ("click[, keyup", ["click[", " keyup"]),
        ("click[a,(b]),c", ["click[a,(b])", "c"]),
        ("a,]b[,c", ["a,]b[", "c"]),
        ("a,)b(,c", ["a,)b(", "c"]),
        ('a"b,c', ['a"b', "c"]),
        ("a'b,c", ["a'b", "c"]),
        ('a"b,c"d,e', ['a"b,c"d', "e"]),
        ("a'b\",c'd,e", ["a'b\",c'd", "e"]),
        ("'\",\"',x", ["'\",\"'", "x"]),
        ('","', ['","']),
        ("x,y/>", ["x,y/>"]),
        ("x,<y/>", ["x", "<y/>"]),
        ("x,y/><z", ["x,y/><z"]),
        ("x,<a,b/>", ["x", "<a,b/>"]),
        ("a,b/,c>", ["a", "b/", "c>"]),
        ("a,/>b<,c", ["a,/>b<", "c"]),
        ("<,/>", ["<,/>"]),
        ("ą,ü,日本,😀,x", ["ą", "ü", "日本", "😀", "x"]),
        ('😀",😀"', ['😀",😀"']),
    ],
)
def test_a_trigger_is_cut_where_htmx_cuts_it(text: str, parts: Sequence[str]) -> None:
    assert list(_split_triggers(text)) == parts


def test_a_trigger_is_cut_as_the_expression_of_the_vendored_htmx_cuts_it() -> None:
    # the expression itself, read from the build, decides: an upgrade which cuts otherwise fails
    found = re.search(r"split:e=>e\.split\(/(.+?)/\),merge\(", BUILD.read_text(encoding="utf-8"))
    assert found is not None
    expression = re.compile(found.group(1))
    generator = random.Random(20261209)
    for _ in range(5000):
        text = "".join(generator.choice(",[]()<>/\"' ab") for _ in range(generator.randint(0, 24)))
        assert list(_split_triggers(text)) == expression.split(text), text


def test_the_longest_trigger_is_cut_in_linear_time() -> None:
    # every comma is a cut to consider: htmx's expression takes quadratic time over such a text,
    # some 60ms for each of these, which one scan reads in well under a millisecond
    texts = [f"{',' * (MAX_GRAMMAR_LENGTH - 2)}{n:02}" for n in range(50)]
    started = time.perf_counter()
    for text in texts:
        with pytest.raises(MarkupError):
            check_trigger(text)

    assert time.perf_counter() - started < 0.5


def test_a_trigger_needs_an_event_and_polling_is_its_own_value() -> None:
    with pytest.raises(ValidationError):
        Trigger()  # pyright: ignore[reportCallIssue]

    with pytest.raises(TypeError):
        Trigger(event="a", every="1s")  # pyright: ignore[reportCallIssue]

    assert Poll(every="2s").text() == "every 2s"
    with pytest.raises(ValidationError):
        Poll(every="soon")


def test_code_prefixes_are_refused() -> None:
    for attribute in ("hx_confirm", "hx_include", "hx_target", "hx_select", "hx_indicator"):
        with pytest.raises(MarkupError):
            htmx.div(**{attribute: "js:alert(1)"})  # pyright: ignore[reportArgumentType]


def test_selectors() -> None:
    assert render(htmx.div(hx_target="closest .container")) == (
        '<div hx-target="closest .container"></div>'
    )
    for selector in ("this", "#results", "next", "find input.x", "body"):
        htmx.div(hx_target=selector)

    for bad in ("a\nb", "x{y}", "x;y", "<b>", ""):
        with pytest.raises(MarkupError):
            htmx.div(hx_target=bad)


def test_booleans_and_switches() -> None:
    assert render(htmx.div(hx_boost=True)) == '<div hx-boost="true"></div>'
    assert render(htmx.div(hx_ignore=True, hx_preserve=True)) == "<div hx-ignore hx-preserve></div>"
    with pytest.raises(MarkupError):
        htmx.div(hx_boost="yes")  # pyright: ignore[reportArgumentType]


def test_status_attributes_take_a_mapping() -> None:
    assert render(htmx.div(hx_status={404: "target:#missing", "4xx": "swap:none"})) == (
        '<div hx-status:404="target:#missing" hx-status:4xx="swap:none"></div>'
    )
    with pytest.raises(MarkupError):
        htmx.div(hx_status={"abc": "x"})


def test_oob_swaps() -> None:
    assert render(htmx.div(hx_swap_oob="true")) == '<div hx-swap-oob="true"></div>'
    assert (
        render(htmx.div(hx_swap_oob="beforeend:#list"))
        == '<div hx-swap-oob="beforeend:#list"></div>'
    )
    with pytest.raises(MarkupError):
        htmx.div(hx_swap_oob="nope")


def test_json_attributes_are_built_from_data() -> None:
    assert (
        render(htmx.div(hx_headers={"X-A": "1"}))
        == '<div hx-headers="{&quot;X-A&quot;:&quot;1&quot;}"></div>'
    )
    with pytest.raises(MarkupError):
        htmx.div(hx_config="timeout:5")  # pyright: ignore[reportArgumentType]


def _request(headers: Mapping[str, str]) -> Request:
    return request_of(headers=headers)


def test_requests_are_read_from_the_headers() -> None:
    assert htmx.request(_request({})) is None
    assert htmx.request(_request({"HX-Request": "false"})) is None
    request = htmx.request(
        _request(
            {
                "HX-Request": "true",
                "HX-Request-Type": "full",
                "HX-Boosted": "true",
                "HX-Target": "main",
                "HX-Current-URL": "https://x.test/a",
                "HX-Source": "button#go",
            }
        )
    )
    assert request is not None
    assert (request.partial, request.boosted, request.history_restore) == (False, True, False)
    assert (request.target, request.current_url, request.source) == (
        "main",
        "https://x.test/a",
        "button#go",
    )
    partial = htmx.request(_request({"HX-Request": "true", "HX-Request-Type": "partial"}))
    assert partial is not None
    assert partial.partial


def test_responses_carry_htmx_headers() -> None:
    response = htmx.respond(
        htmx.p("x"),
        status_code=422,
        retarget="#errors",
        reswap="innerHTML",
        reselect="#form",
        trigger={"saved": {"id": 1}},
        headers={"Cache-Control": "no-store"},
    )
    assert response.status_code == 422
    assert response.body == b"<p>x</p>"
    assert response.headers["hx-retarget"] == "#errors"
    assert response.headers["hx-reswap"] == "innerHTML"
    assert response.headers["hx-reselect"] == "#form"
    assert response.headers["hx-trigger"] == '{"saved":{"id":1}}'
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["content-type"].startswith("text/html")

    redirect = htmx.respond(htmx.fragment(), navigate=Redirect(url="/app/"))
    assert redirect.headers["hx-redirect"] == "/app/"
    assert "hx-location" not in redirect.headers
    assert "hx-refresh" not in redirect.headers
    location = htmx.respond(htmx.fragment(), navigate=Location(url="/b"))
    assert location.headers["hx-location"] == '{"path":"/b"}'
    assert "hx-redirect" not in location.headers
    refresh = htmx.respond(htmx.fragment(), navigate="refresh")
    assert refresh.headers["hx-refresh"] == "true"
    assert "hx-redirect" not in refresh.headers
    assert "hx-refresh" not in htmx.respond(htmx.fragment()).headers
    assert htmx.respond(htmx.fragment(), reswap=htmx.swap("none")).headers["hx-reswap"] == "none"
    assert htmx.respond(htmx.fragment(), trigger="done").headers["hx-trigger"] == "done"


@pytest.mark.parametrize(
    "arguments",
    [
        {"navigate": "reload"},
        {"retarget": "js:x"},
        {"reswap": "nope"},
        {"reselect": "x{y}"},
        {"trigger": "a\nb"},
        {"trigger": {"x": float("nan")}},
    ],
)
def test_response_headers_are_checked(arguments: Mapping[str, Any]) -> None:
    with pytest.raises(MarkupError):
        htmx.respond(htmx.fragment(), **arguments)


def test_a_failing_render_never_answers() -> None:
    node = htmx.div("x")
    for _ in range(20):
        node = htmx.div(node)

    from paive.markup import html_response

    assert html_response(node).status_code == 200
    with pytest.raises(MarkupError):
        from paive.markup import render as render_node

        render_node(node, max_depth=3)


def test_modifier_keywords_of_the_helpers_are_the_fields_of_their_values() -> None:
    from paive.markup import Swap, Trigger
    from paive.markup._htmx import (
        SwapModifiers,
        TriggerModifiers,
    )

    assert set(SwapModifiers.__annotations__) == set(Swap.__ALLOWED_FIELDS__) - {"style"}
    assert set(TriggerModifiers.__annotations__) == set(Trigger.__ALLOWED_FIELDS__) - {"event"}


def test_fetch_config_keywords_are_the_options_hx_config_accepts() -> None:
    from paive.markup._htmx_values import (
        _FETCH_CONFIG,  # pyright: ignore[reportPrivateUsage]
        FetchConfig,
    )

    assert set(FetchConfig.__annotations__) == set(_FETCH_CONFIG)


@pytest.mark.parametrize(
    "values",
    [
        {"swap_delay": "soon"},
        {"settle_delay": "1 s"},
        {"target": "a b"},
        {"target": "#a" * 10_000},
    ],
)
def test_a_swap_is_checked_when_made(values: Mapping[str, Any]) -> None:
    with pytest.raises(MarkupError):
        htmx.swap("innerHTML", **values)

    with pytest.raises(ValidationError):
        Swap(**values)


@pytest.mark.parametrize(
    ("event", "values"),
    [
        ("every", {}),
        ("every", {"delay": "1s"}),
        ("js:alert(1)", {}),
        ("click[ctrlKey]", {}),
        ("two words", {}),
        ("click", {"delay": "soon"}),
        ("click", {"throttle": "1.5.2s"}),
        ("click", {"from_": "a[b]"}),
        ("click", {"from_": "js:x"}),
        ("click", {"from_": "{x}"}),
        ("click", {"from_": 'it\'s a "both" x'}),
        ("click", {"target": 'a"b'}),
    ],
)
def test_a_trigger_is_checked_when_made(event: str, values: Mapping[str, Any]) -> None:
    with pytest.raises(MarkupError):
        htmx.trigger(event, **values)

    with pytest.raises(ValidationError):
        Trigger(event=event, **values)


@pytest.mark.parametrize(
    "values",
    [
        {"event": "intersect", "threshold": "2"},
        {"event": "intersect", "root_margin": "10px;"},
        {"event": "revealed", "root": "js:x"},
        {"event": "revealed", "root": "a[b]"},
        {"event": "click", "threshold": "0.5"},
        {"event": "every"},
    ],
)
def test_an_intersection_is_checked_when_made(values: Mapping[str, Any]) -> None:
    with pytest.raises(ValidationError):
        Intersection(**values)

    with pytest.raises(ValidationError):
        Intersection.from_mapping(values)

    with pytest.raises(ValidationError):
        Trigger.from_mapping({"event": values})


@pytest.mark.parametrize(
    ("event", "options", "text"),
    [
        ("intersect", {"threshold": "0.5"}, "intersect threshold:0.5"),
        ("revealed", {"root": "#a"}, "revealed root:#a"),
        ("intersect", {"root_margin": "10px 5%"}, 'intersect rootMargin:"10px 5%"'),
        (
            "revealed",
            {"root": ".a .b", "root_margin": "0px", "threshold": ".25"},
            'revealed root:".a .b" rootMargin:0px threshold:.25',
        ),
    ],
)
def test_the_options_of_intersection_are_written_as_before(
    event: Literal["intersect", "revealed"], options: Mapping[str, str], text: str
) -> None:
    # the text the helper wrote when it took ``root``, ``root_margin`` and ``threshold`` itself
    trigger = htmx.trigger(Intersection(event=event, **options))
    assert trigger.text() == text
    assert check_trigger(text) == text
    assert render(htmx.div(hx_trigger=trigger)) == render(htmx.div(hx_trigger=text))
    # the modifiers of the trigger come before the options, as they did
    assert htmx.trigger(Intersection(event=event, **options), once=True, delay="1s").text() == (
        text.replace(event, f"{event} once delay:1s", 1)
    )
    # an intersection without options is the plain event
    assert htmx.trigger(Intersection(event=event)).text() == htmx.trigger(event).text() == event


@pytest.mark.parametrize("option", ["root", "rootMargin", "threshold"])
def test_the_options_of_intersection_belong_to_the_events_which_observe_it(option: str) -> None:
    value = {"root": "#a", "rootMargin": "10px", "threshold": "0.5"}[option]
    # a trigger holds them only in an ``Intersection``, which names one of its own events; the text
    # of the attribute is held to the same rule
    with pytest.raises(MarkupError, match=option):
        htmx.div(hx_trigger=f"click {option}:{value}")

    with pytest.raises(MarkupError, match=option):
        htmx.div(hx_trigger="every 2s " + f"{option}:{value}")

    for event in ("intersect", "revealed"):
        assert htmx.div(hx_trigger=f"{event} {option}:{value}")


def test_a_trigger_takes_no_options_of_intersection_of_its_own() -> None:
    for option in ("root", "root_margin", "threshold"):
        with pytest.raises(TypeError):
            Trigger(event="intersect", **{option: "0.5"})

        with pytest.raises(TypeError):
            htmx.trigger("intersect", **{option: "0.5"})

    with pytest.raises(TypeError):
        Trigger(evnt="click")  # pyright: ignore[reportCallIssue]


def test_a_trigger_cannot_leave_the_rules_by_any_way_of_making_it() -> None:
    trigger = htmx.trigger(Intersection(event="intersect", threshold="0.5"))
    with pytest.raises(ValidationError):
        trigger.updating(delay="soon")

    with pytest.raises(ValidationError):
        copy.replace(trigger, delay="soon")

    with pytest.raises(ValidationError):
        copy.replace(trigger, event="every")

    with pytest.raises(ValidationError):
        Trigger.from_mapping({"event": {"event": "click", "threshold": "0.5"}})

    with pytest.raises(ValueError, match="event"):
        Trigger.from_json('{"event": {"event": "intersect", "threshold": "2"}}')

    with pytest.raises(ValidationError):
        Swap.from_mapping({"style": "innerHTML", "swap_delay": "soon"})

    with pytest.raises(ValidationError):
        copy.replace(htmx.swap("none"), target="a b")

    assert trigger.updating(delay="1s").text() == "intersect delay:1s threshold:0.5"
    revealed = copy.replace(trigger, event=Intersection(event="revealed", threshold="0.5"))
    assert revealed.text() == "revealed threshold:0.5"
    # an event of its own leaves the options behind: they belong to the intersection
    assert copy.replace(trigger, event="click").text() == "click"
    assert Trigger.from_json(trigger.to_json()) == trigger
    assert Trigger.from_json('{"event": "click"}') == htmx.trigger("click")


@pytest.mark.parametrize("url", ["javascript:alert(1)", "//evil.test", "data:text/html,x", "\n/x"])
def test_navigation_is_checked_when_made(url: str) -> None:
    with pytest.raises(ValidationError):
        Redirect(url=url)

    with pytest.raises(ValidationError):
        Location(url=url)

    with pytest.raises(ValidationError):
        Redirect.from_mapping({"url": url})


@pytest.mark.parametrize("every", ["soon", "1.5s", "50ms", "2h", "", "1s 2s"])
def test_polling_is_checked_when_made(every: str) -> None:
    with pytest.raises(MarkupError):
        htmx.every(every)

    with pytest.raises(ValidationError):
        Poll(every=every)


def test_every_field_of_a_value_written_is_text_htmx_accepts() -> None:
    swap = htmx.swap(
        "outerHTML",
        swap_delay="100ms",
        settle_delay="1s",
        transition=True,
        ignore_title=False,
        scroll=ScrollTo(edge="top", target="#a"),
        show="bottom",
        strip=True,
        focus_scroll=False,
        swap_empty=True,
        target="#t",
        fade="200ms",
    )
    intersection = Intersection(
        event="intersect", root="#r", root_margin="10px 5%", threshold="0.5"
    )
    trigger = htmx.trigger(
        intersection,
        once=True,
        changed=True,
        prevent=True,
        stop=True,
        consume=True,
        halt=True,
        capture=True,
        passive=True,
        delay="1s",
        throttle="2s",
        from_="form input",
        target="div:is(.a,.b)",
    )
    assert check_swap(swap.text()) == swap.text()
    assert check_trigger(trigger.text()) == trigger.text()
    assert check_trigger(Poll(every="2s").text()) == "every 2s"
    # every field is written, so every field is in the text
    own = set(get_type_hints(Swap)) - set(get_type_hints(State))
    assert len(swap.text().split(" ")) == len(own) + 1  # a scroll target comes with its edge
    own = set(get_type_hints(Trigger)) - set(get_type_hints(State))
    options = set(get_type_hints(Intersection)) - set(get_type_hints(State)) - {"event"}
    assert len(_TRIGGER_TOKENS.findall(trigger.text())) == len(own) + len(options)


def test_the_text_of_a_value_is_only_written(monkeypatch: pytest.MonkeyPatch) -> None:
    swap = htmx.swap("outerHTML", swap_delay="1s")
    trigger = htmx.trigger("click", delay="1s")
    poll = htmx.every("2s")

    def refuse(_: str, /) -> str:
        raise AssertionError("checked again")

    monkeypatch.setattr(values_module, "check_swap", refuse)
    monkeypatch.setattr(values_module, "check_trigger", refuse)
    assert swap.text() == "outerHTML swap:1s"
    assert trigger.text() == "click delay:1s"
    assert poll.text() == "every 2s"
    assert triggers_text([trigger, poll]) == "click delay:1s, every 2s"


def test_text_given_to_an_element_is_checked_whatever_wrote_it() -> None:
    # a node built directly has no value to trust: the text of the attribute is checked once
    # more, which is also how the text of a value which exists is checked
    with pytest.raises(ValidationError):
        Div(attributes={"hx-swap": "innerHTML swap:soon"})

    with pytest.raises(ValidationError):
        Div(attributes={"hx-trigger": "click, every 1.5s"})

    assert render(Div(attributes={"hx-swap": htmx.swap("none").text()})) == (
        '<div hx-swap="none"></div>'
    )


@pytest.mark.parametrize(
    ("modifiers", "state", "leading"),
    [(SwapModifiers, Swap, "style"), (TriggerModifiers, Trigger, "event")],
)
def test_the_typed_modifiers_are_the_fields_of_the_values(
    modifiers: type, state: type, leading: str
) -> None:
    typed = get_type_hints(modifiers)
    # without what every State has
    fields = {
        name: hint
        for name, hint in get_type_hints(state).items()
        if name != leading and name not in get_type_hints(State)
    }
    assert set(typed) == set(fields)
    for name, hint in fields.items():
        # a modifier left out is a field left ``None``: the typed dict has no ``None`` of its own
        assert hint in (typed[name], typed[name] | None), name


def test_the_options_of_hx_config_are_the_ones_fetch_config_declares() -> None:
    hints = get_type_hints(FetchConfig)
    assert set(_FETCH_CONFIG) == set(hints)
    for key, hint in hints.items():
        rule = _FETCH_CONFIG[key]
        assert rule.flag == (hint is bool)
        assert rule.number == (hint is int)
        assert rule.texts == (set() if hint in (bool, int) else set(get_args(hint)))

    assert check_hx_config({"cache": "no-store", "keepalive": True, "timeout": 5})
    for bad in ({"cache": "nope"}, {"keepalive": 1}, {"timeout": True}, {"credentials": ""}):
        with pytest.raises(MarkupError):
            check_hx_config(bad)


def test_the_settings_of_htmx_are_the_ones_htmx_settings_declares() -> None:
    hints = get_type_hints(HtmxSettings)
    assert set(_SETTINGS) == set(hints)
    assert _SETTINGS["defaultSwap"].texts == set(values_module.SWAP_STYLES)
    # history is on, off, or "reload": pushed as on, restored by a full load
    assert _SETTINGS["history"].flag
    assert _SETTINGS["history"].texts == {"reload"}
    assert _SETTINGS["defaultTimeout"].number
    for good in (
        {"history": "reload"},
        {"history": False},
        {"defaultSwap": "outerHTML", "defaultTimeout": 100, "logAll": True},
    ):
        assert check_settings(good) == good

    for bad in (
        {"history": "replace"},
        {"history": 1},
        {"defaultSwap": "nope"},
        {"defaultTimeout": True},
        {"defaultTimeout": -1},
        {"logAll": "true"},
        {"prefix": "x-"},
    ):
        with pytest.raises(MarkupError):
            check_settings(bad)


@pytest.mark.parametrize("edge", ["scroll", "show"])
def test_a_scroll_or_show_target_needs_its_edge_in_the_text_too(edge: str) -> None:
    # one rule, the text of hx-swap follows it as the value type does
    with pytest.raises(MarkupError, match=f"{edge}Target"):
        check_swap(f"innerHTML {edge}Target:#a")

    with pytest.raises(MarkupError, match=f"{edge}Target"):
        htmx.div(hx_swap=f"innerHTML {edge}Target:#a")

    with pytest.raises(MarkupError, match=f"{edge}Target"):
        check_scroll_targets([f"{edge}Target"])

    assert check_swap(f"innerHTML {edge}:top {edge}Target:#a")
    assert check_swap(f"innerHTML {edge}:top")
    # an edge of the other kind does not stand for it
    other = "show" if edge == "scroll" else "scroll"
    with pytest.raises(MarkupError):
        check_swap(f"innerHTML {other}:top {edge}Target:#a")

    check_scroll_targets([edge, f"{edge}Target"])


def test_select_oob_is_read_as_htmx_reads_it() -> None:
    for good in ("#a", "#a:outerHTML", "#a, .b:beforeend", "[name=x]", "#a:none,#b"):
        assert check_select_oob(good) == good

    for bad in ("#a:hover", "li:nth-child(2)", "#a:nope", "#a:", "#a,", ",#a", "js:x", ""):
        with pytest.raises(MarkupError):
            check_select_oob(bad)

    assert 'hx-select-oob="#a:outerHTML"' in render(htmx.div(hx_select_oob="#a:outerHTML"))
    with pytest.raises(MarkupError):
        htmx.div(hx_select_oob="a:hover")


def test_sync_takes_a_strategy_htmx_knows() -> None:
    for strategy in ("drop", "abort", "replace", "queue", "queue first", "queue last", "queue all"):
        assert check_sync(strategy) == strategy
        assert check_sync(f"this:{strategy}") == f"this:{strategy}"
        assert check_sync(f"closest form:{strategy}")

    # the strategy is what follows the last colon, so a selector may hold pseudo-classes
    assert check_sync("a:hover:drop")
    for bad in ("this", "#a", "this:nope", "this:queue firstly", "drop:this", "this:", ":drop", ""):
        with pytest.raises(MarkupError):
            check_sync(bad)

    assert 'hx-sync="closest nav:replace"' in render(htmx.div(hx_sync="closest nav:replace"))
    with pytest.raises(MarkupError):
        htmx.div(hx_sync="this:later")


def test_a_trigger_refuses_the_options_of_intersection_for_other_events_in_every_form() -> None:
    # the text, the value type and the helper agree
    with pytest.raises(MarkupError, match="intersect"):
        check_trigger("click threshold:0.5")

    with pytest.raises(ValidationError):
        Intersection(event="click", threshold="0.5")  # pyright: ignore[reportArgumentType]

    assert check_trigger("revealed threshold:0.5, click")


def test_header_names_which_differ_only_in_case_are_refused() -> None:
    with pytest.raises(MarkupError, match="twice"):
        htmx.respond(htmx.fragment(), headers={"X-A": "1", "x-a": "2"})

    assert htmx.respond(htmx.fragment(), headers={"X-A": "1", "X-B": "2"})


def test_the_events_of_a_mapping_trigger_are_named_as_a_text_trigger_is() -> None:
    assert htmx.respond(htmx.fragment(), trigger={"a:b": 1}).headers["hx-trigger"] == '{"a:b":1}'
    for events in ({"a b": 1}, {"": 1}, {"a\nb": 1}, {"1a": 1}, {1: 1}):
        with pytest.raises(MarkupError):
            htmx.respond(htmx.fragment(), trigger=events)  # pyright: ignore[reportArgumentType]


def test_a_response_changes_the_history_by_header() -> None:
    pushed = htmx.respond(htmx.fragment(), navigate=PushUrl(url="/items?page=2"))
    assert pushed.headers["hx-push-url"] == "/items?page=2"
    assert "hx-replace-url" not in pushed.headers
    replaced = htmx.respond(htmx.fragment(), navigate=ReplaceUrl(url="/items/ł"))
    assert replaced.headers["hx-replace-url"] == "/items/%C5%82"
    assert "hx-push-url" not in replaced.headers
    kept = htmx.respond(htmx.fragment(), navigate="keep")
    assert kept.headers["hx-push-url"] == "false"
    assert "hx-replace-url" not in kept.headers
    assert "hx-push-url" not in htmx.respond(htmx.fragment()).headers


@pytest.mark.parametrize(
    "url", ["https://example.com/a", "//example.com/a", "javascript:x", "data:,"]
)
def test_history_addresses_of_another_site_are_refused(url: str) -> None:
    with pytest.raises(ValidationError):
        PushUrl(url=url)
    with pytest.raises(ValidationError):
        ReplaceUrl(url=url)


def test_history_addresses_true_and_false_are_refused() -> None:
    for url in ("true", "false"):
        with pytest.raises(ValidationError):
            PushUrl(url=url)
        with pytest.raises(ValidationError):
            ReplaceUrl(url=url)

    assert PushUrl(url="/true").url == "/true"


def test_navigation_is_checked() -> None:
    with pytest.raises(MarkupError, match="Navigation"):
        htmx.respond(htmx.fragment(), navigate="push")  # pyright: ignore[reportArgumentType]


def test_a_partial_is_placed_into_its_own_target() -> None:
    assert (
        render(htmx.place("#row-3", htmx.p("x")))
        == '<hx-partial hx-target="#row-3" hx-swap="innerHTML"><p>x</p></hx-partial>'
    )
    assert (
        render(htmx.place("#row-3", swap="delete"))
        == '<hx-partial hx-target="#row-3" hx-swap="delete"></hx-partial>'
    )
    several = render(
        htmx.fragment(
            htmx.place("#a", "one", swap="outerHTML"),
            htmx.place(".b > li", htmx.b("two"), swap="beforeend"),
        )
    )
    assert several == (
        '<hx-partial hx-target="#a" hx-swap="outerHTML">one</hx-partial>'
        '<hx-partial hx-target=".b &gt; li" hx-swap="beforeend"><b>two</b></hx-partial>'
    )


def test_a_partial_takes_a_swap_with_modifiers() -> None:
    placed = render(htmx.place("#a", "x", swap=htmx.swap("innerHTML", transition=True)))
    assert 'hx-swap="innerHTML transition:true"' in placed


@pytest.mark.parametrize("target", ["", "#a{", "javascript:alert(1)", "a;b", "#a\n#b"])
def test_a_partial_refuses_a_hostile_target(target: str) -> None:
    with pytest.raises(MarkupError):
        htmx.place(target, "x")
