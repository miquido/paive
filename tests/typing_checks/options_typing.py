"""Options which the type checker has to accept and to refuse.

Never executed; the lines carrying ``pyright: ignore`` are the ones which must not type check, as in
``markup_typing``: a ``DescribedOption`` is taken only by the controls which show its description.
The rendering is tested in ``tests/test_checkbox_set.py``.
"""

from paive import ui
from paive.components import DescribedOption, Option, OptionGroup

__all__ = ("accepted", "refused")

DESCRIBED = DescribedOption(value="a", description="The first")


def accepted() -> None:
    ui.checkbox_group("G", name="g", options=[DESCRIBED, Option(value="b"), "c"])
    ui.radio_group("G", name="g", options=[DESCRIBED, Option(value="b"), "c"])
    ui.checkbox_set("G", name="g", options=[DESCRIBED, Option(value="b"), "c"])
    ui.select("S", name="s", options=[Option(value="a"), OptionGroup(label="G", options=["b"])])


def refused() -> None:
    ui.select("S", name="s", options=[DESCRIBED])  # pyright: ignore[reportArgumentType]
    OptionGroup(label="G", options=[DESCRIBED])  # pyright: ignore[reportArgumentType]
    ui.combobox("C", name="c", options=[DESCRIBED])  # pyright: ignore[reportArgumentType]
    ui.combobox("C", name="c", value=DESCRIBED, custom=True)  # pyright: ignore[reportArgumentType]
    ui.multi_select("M", name="m", options=[DESCRIBED])  # pyright: ignore[reportArgumentType]
    ui.multi_select("M", name="m", values=[DESCRIBED])  # pyright: ignore[reportArgumentType]
    ui.suggested(DESCRIBED)  # pyright: ignore[reportArgumentType]
    ui.segmented("S", name="s", options=[DESCRIBED])  # pyright: ignore[reportArgumentType]
