import json
from collections.abc import Mapping
from pathlib import Path
from typing import get_type_hints

import pytest

from paive.markup import HxAttributes, MarkupError, htmx, render
from paive.markup._css_spec import PROPERTIES, UNITLESS
from paive.markup._elements import GlobalAttributes
from paive.markup._kinds import HistoryUrlKind, ImageSet, Json, Url, UrlList
from paive.markup._spec import SPECS, VOID
from tools import css_spec, html_spec
from tools.generate_markup import PACKAGE, SNAPSHOT, _refuse_helper_names, generated  # pyright: ignore[reportPrivateUsage]

# attributes of the standard which take a URL, or hold URLs. A new one has to be added here
# and given a URL kind, otherwise it would be accepted as free text
URL_ATTRIBUTES = {
    "href": "link",
    "src": "resource",
    "srcset": "image",
    "imagesrcset": "image",
    "poster": "image",
    "cite": "link",
    "action": "resource",
    "formaction": "resource",
    "data": "resource",
    "ping": "resource",
    "manifest": "resource",
    "longdesc": "resource",
    "background": "resource",
    "profile": "resource",
    "itemid": "resource",
    "itemtype": "resource",
}


def test_generated_files_are_up_to_date() -> None:
    for name, content in generated().items():
        assert (PACKAGE / name).read_text(encoding="utf-8") == content, (
            f"{name} is out of date - run `make markup`"
        )


def test_every_attribute_has_one_keyword() -> None:
    for tag, spec in SPECS.items():
        assert len(spec.kinds()) == len(spec.attributes), tag  # one keyword for each name
        for keyword, (name, _) in spec.attributes.items():
            assert keyword == name.replace("-", "_").replace(":", "_") or keyword == f"{name}_", (
                tag,
                name,
            )


def test_elements_are_not_named_as_the_helpers_of_htmx() -> None:
    _refuse_helper_names({"div": {}, "del": {}})
    for helper in ("swap", "trigger", "unsafe", "inline_script"):
        with pytest.raises(SystemExit, match=helper):
            _refuse_helper_names({helper: {}})


def test_every_current_element_of_the_snapshot_has_a_function() -> None:
    snapshot = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    current = {
        tag
        for tag, element in snapshot["elements"].items()
        if element["standard"]
        and not element["deprecated"]
        and not element["experimental"]
        and tag not in html_spec.EXCLUDED_ELEMENTS
    }
    # htmx 4 reads some elements which are not HTML
    assert current | set(html_spec.EXTRA_ELEMENTS) == set(SPECS)
    for tag in SPECS:
        function = {"del": "del_", **html_spec.EXTRA_ELEMENTS}.get(tag, tag)
        assert callable(getattr(htmx, function)), tag


def test_the_refused_elements_and_attributes_are_not_offered() -> None:
    # htmx.style defines a style in code - it is not the element
    assert "style" not in SPECS
    assert "style" not in html_spec.GLOBAL_ATTRIBUTES
    for tag, spec in SPECS.items():
        assert not set(spec.kinds()) & html_spec.EXCLUDED_ATTRIBUTES, tag


def test_a_nonce_is_not_offered() -> None:
    # inline code is allowed by its hash, never by a nonce - one would only be a way around that
    assert "nonce" not in html_spec.GLOBAL_ATTRIBUTES
    assert "nonce" not in GlobalAttributes.__annotations__
    for tag, spec in SPECS.items():
        assert "nonce" not in spec.attributes, tag

    with pytest.raises(MarkupError):
        htmx.script(src="/a.js", nonce="abc")  # pyright: ignore[reportCallIssue]


def test_attributes_which_hold_urls_have_a_url_kind() -> None:
    for tag, spec in SPECS.items():
        for name, kind in spec.kinds().items():
            if name in URL_ATTRIBUTES:
                assert isinstance(kind, Url | UrlList | ImageSet), (tag, name)

            if name.startswith("hx-") and name in {
                "hx-action",
                "hx-delete",
                "hx-get",
                "hx-patch",
                "hx-post",
                "hx-put",
                "hx-query",
            }:
                assert isinstance(kind, Url), (tag, name)


def test_attributes_named_like_urls_are_checked_as_urls() -> None:
    for tag, spec in SPECS.items():
        for name, kind in spec.kinds().items():
            if name.endswith(("url", "uri", "href", "src")):
                assert isinstance(kind, Url | UrlList | ImageSet | HistoryUrlKind), (tag, name)


def test_void_elements_are_the_standard_ones() -> None:
    assert VOID == {tag for tag, content in html_spec.ELEMENT_CONTENT.items() if content == "void"}
    assert all(SPECS[tag].content == "void" for tag in VOID)
    assert not any(spec.content == "void" for tag, spec in SPECS.items() if tag not in VOID)


def test_only_boolean_attributes_and_flags_can_be_bare() -> None:
    bare = {
        name for spec in SPECS.values() for name, kind in spec.kinds().items() if kind.is_boolean()
    }
    assert {"disabled", "checked", "hidden", "required", "autofocus", "hx-ignore"} <= bare
    assert "id" not in bare


def test_htmx_json_attributes() -> None:
    assert isinstance(SPECS["div"].kinds()["hx-vals"], Json)


def test_the_snapshot_records_its_source() -> None:
    snapshot = json.loads(Path(SNAPSHOT).read_text(encoding="utf-8"))
    assert snapshot["source"] == "@mdn/browser-compat-data"
    assert snapshot["version"]


def test_css_properties_are_the_current_ones_of_the_snapshot() -> None:
    snapshot = json.loads(SNAPSHOT.read_text(encoding="utf-8"))["css_properties"]
    assert {"color", "display", "gap", "box-shadow", "container-type"} <= PROPERTIES
    # deprecated and non standard properties are not offered
    assert not {"clip", "page-break-after", "-webkit-nbsp-mode"} & PROPERTIES
    assert all(snapshot[name]["standard"] for name in PROPERTIES - css_spec.ADDED_PROPERTIES)
    assert UNITLESS <= PROPERTIES
    assert {"opacity", "z-index", "line-height"} <= UNITLESS


def test_every_element_function_builds_and_renders() -> None:
    required: Mapping[str, Mapping[str, object]] = {
        "html": {"lang": "en"},
        "img": {"alt": ""},
        "iframe": {"sandbox": ()},
        "script": {"src": "/a.js"},
        "link": {"rel": "icon"},
    }
    for tag, spec in SPECS.items():
        function = getattr(htmx, {"del": "del_", "hx-partial": "partial"}.get(tag, tag))
        attributes = {"id": "x", **required.get(tag, {})}
        childless = spec.content in ("void", "empty")
        node = function(**attributes) if childless else function("text", **attributes)
        written = render(node)
        assert written.startswith(f"<{tag} "), tag
        assert 'id="x"' in written, tag
        assert (written.endswith(f"</{tag}>")) is (spec.content != "void"), tag


def test_hx_attributes_are_the_htmx_ones_of_the_global_attributes() -> None:
    hx = get_type_hints(HxAttributes)
    shared = get_type_hints(GlobalAttributes)
    assert hx
    assert all(name.startswith("hx_") for name in hx)
    # every element takes them, with the types it declares for them
    assert {name: hint for name, hint in shared.items() if name.startswith("hx_")} == hx
