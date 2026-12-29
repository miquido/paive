import re
from collections.abc import Iterator, Mapping, MutableSequence, MutableSet
from inspect import isfunction
from typing import Any, get_type_hints

from haiway import State

import paive
from paive import Address, components
from paive.components import ui

# the names of the parameters and fields which hold where a request goes or a link leads
ADDRESS_NAME = re.compile(
    r"endpoint|.+_endpoint|href|validate|load|current|more|.*_url|src|.*_src|icon|canonical|image"
)

# what is called like an address and is none, by the owner and the name, with the reason: an
# annotation other than ``Address`` is only allowed here
OTHERWISE: Mapping[tuple[str, str], str] = {
    ("ui.list_row", "current"): "whether the row is the current one, which has the href",
    ("ui.steps", "current"): "the index of the step in progress",
    ("ui.json_view", "more"): "the text said of the members which are not listed",
    ("ui.tabs", "current"): "the key of the tab shown first",
    ("ui.waterfall", "current"): "the key of the span being examined",
    ("ui.graph", "current"): "the key of the node which is picked",
    ("ui.waterfall", "more"): "the text said of the spans which are not listed",
    ("Row", "current"): "whether the row is the current one",
    ("Action", "push_url"): "the URL of the browser history: write it with ``address()``",
    ("ui.image", "src"): "a static asset, which is no route of the application",
    ("Logo", "src"): "a static asset, which is no route of the application",
    ("Logo", "dark_src"): "a static asset, which is no route of the application",
    ("Branding", "icon"): "a static asset, which is no route of the application",
    ("PageMeta", "icon"): "a static asset, which is no route of the application",
    ("PageMeta", "canonical"): "an absolute URL, which is no address of the application",
    ("PageMeta", "image"): "an absolute URL, which is no address of the application",
    ("ui.avatar", "image"): "a static asset, which is no route of the application",
    ("ui.button", "icon"): "the name of an icon",
    ("ui.empty_state", "icon"): "the name of an icon",
    ("ui.download_button", "icon"): "the name of an icon",
    ("ui.icon_button", "icon"): "the name of an icon",
    ("ui.link_button", "icon"): "the name of an icon",
    ("NavItem", "icon"): "an icon shown before the label",
    ("TimelineEntry", "icon"): "the name of an icon",
    ("Tab", "icon"): "the name of an icon",
    ("LazyTab", "icon"): "the name of an icon",
    ("NavTab", "icon"): "the name of an icon",
    ("MenuAction", "icon"): "the name of an icon",
    ("BulkAction", "icon"): "the name of an icon",
    ("MenuLink", "icon"): "the name of an icon",
}


def _owners() -> Iterator[tuple[str, Mapping[str, Any]]]:
    for name, function in vars(ui).items():
        if not name.startswith("_"):
            yield f"ui.{name}", get_type_hints(function)

    for module in (components, paive):
        for name in module.__all__:
            value = getattr(module, name)
            if isinstance(value, type) and issubclass(value, State):
                yield name, get_type_hints(value)

            elif module is paive and isfunction(value):
                # the public functions of the package, such as ``page``
                yield name, get_type_hints(value)


def test_every_address_of_a_public_signature_is_an_address() -> None:
    wrong: MutableSequence[str] = []
    seen: MutableSet[tuple[str, str]] = set()
    for owner, hints in _owners():
        for name, annotation in hints.items():
            if ADDRESS_NAME.fullmatch(name) is None:
                continue

            if (owner, name) in OTHERWISE:
                seen.add((owner, name))
                assert annotation not in (Address, Address | None), (owner, name)
                continue

            if annotation not in (Address, Address | None):
                wrong.append(f"{owner}.{name}: {annotation}")

    assert not wrong, sorted(wrong)
    assert seen == set(OTHERWISE)


def test_the_address_parameters_of_the_components_are_found() -> None:
    # the guard above must not pass for lack of anything to look at
    names = {
        f"{owner}.{name}"
        for owner, hints in _owners()
        for name in hints
        if ADDRESS_NAME.fullmatch(name) is not None
    }
    assert {
        "ui.form.endpoint",
        "ui.filters.endpoint",
        "ui.link.href",
        "ui.back_link.href",
        "ui.nav_list.current",
        "ui.nav_tabs.current",
        "ui.field.validate_endpoint",
        "ui.markdown_editor.preview_endpoint",
        "ui.edit_form.cancel_endpoint",
        "NavItem.href",
        "NavTab.endpoint",
        "Crumb.href",
        "MenuLink.href",
        "LazyTab.endpoint",
        "ui.lazy.endpoint",
        "Refresh.endpoint",
        "Suggestions.endpoint",
        "Action.endpoint",
    } <= names
