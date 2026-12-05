"""Every style a module defines is declared in its own ``STYLES`` - else it is unstyled."""

from collections.abc import Iterable, Mapping, MutableMapping, Set
from importlib import import_module
from pkgutil import iter_modules
from types import ModuleType
from typing import cast

import pytest

from paive import components
from paive.markup import Style, Styles

MODULES = (
    "paive.components._base",
    "paive.components._buttons",
    "paive.components._charts",
    "paive.components._chat",
    "paive.components._combobox",
    "paive.components._containers",
    "paive.components._data",
    "paive.components._diff",
    "paive.components._editing",
    "paive.components._drop_zone",
    "paive.components._editors",
    "paive.components._feedback",
    "paive.components._fields",
    "paive.components._forms",
    "paive.components._graph",
    "paive.components._graph_layout",
    "paive.components._icons",
    "paive.components._inputs",
    "paive.components._layout",
    "paive.components._lists",
    "paive.components._markdown",
    "paive.components._menus",
    "paive.components._model_fields",
    "paive.components._namespace",
    "paive.components._navigation",
    "paive.components._overlays",
    "paive.components._text",
    "paive.components._timeline",
    "paive.components._toasts",
    "paive.components._waterfall",
)

# the modules which define no style of their own to check: ``_base`` and ``_namespace`` define none,
# ``_editors`` has one which another module declares as well (the same style, the same name). A
# module not listed here which finds none fails instead of passing unchecked
WITHOUT_STYLES: Set[str] = {
    "paive.components._base",
    "paive.components._editors",
    "paive.components._graph_layout",
    "paive.components._model_fields",
    "paive.components._namespace",
}


def _styles_in(value: object, /) -> Iterable[Style]:
    if isinstance(value, Style):
        return (value,)

    if isinstance(value, Styles):
        return value.styles

    members: Iterable[object]
    if isinstance(value, Mapping):
        members = cast(Mapping[object, object], value).values()

    elif isinstance(value, tuple | list):
        members = cast(Iterable[object], value)

    else:
        return ()

    return tuple(style for member in members for style in _styles_in(member))


def _defined(module: ModuleType, /) -> Mapping[str, str]:
    # style name -> the module level name which defines it, what the other modules declare excluded
    shared: Set[str] = {
        style.name
        for name in MODULES
        if (other := import_module(name)) is not module
        for style in getattr(other, "STYLES", Styles()).styles
    }
    defined: MutableMapping[str, str] = {}
    for name, value in vars(module).items():
        if name == "STYLES" or name.startswith("__"):
            continue

        for style in _styles_in(value):
            if style.name not in shared:
                defined.setdefault(style.name, name)

    return defined


def test_every_module_with_styles_is_covered() -> None:
    found = {f"{components.__name__}.{info.name}" for info in iter_modules(components.__path__)}
    assert found == set(MODULES)


@pytest.mark.parametrize("name", MODULES)
def test_every_style_of_a_module_is_declared_in_its_styles(name: str) -> None:
    module = import_module(name)
    defined = _defined(module)
    if not defined:
        # a module which defines no style of its own has nothing to declare
        assert name in WITHOUT_STYLES, f"{name} defines no styles - is the detection broken?"
        return

    declared = getattr(module, "STYLES", None)
    assert isinstance(declared, Styles), (
        f"{name} defines styles ({', '.join(sorted(set(defined.values())))}) but has no STYLES"
    )
    stylesheet = declared.stylesheet()
    undeclared = sorted(
        variable for style_name, variable in defined.items() if style_name not in stylesheet
    )
    assert undeclared == [], f"{name} does not declare in STYLES: {', '.join(undeclared)}"
