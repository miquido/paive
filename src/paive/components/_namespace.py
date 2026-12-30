from typing import final

from paive.components._buttons import (
    button,
    copy_button,
    copy_value,
    download_button,
    icon_button,
    link_button,
)
from paive.components._charts import (
    bar_chart,
    donut_chart,
    grouped_bar_chart,
    line_chart,
    sparkline,
)
from paive.components._chat import (
    chat_closed,
    chat_composer,
    chat_earlier,
    chat_log,
    chat_message,
    chat_notice,
    chat_step,
    chat_stream,
    typing,
)
from paive.components._combobox import combobox, multi_select, suggested
from paive.components._containers import (
    accordion,
    disclosure,
    header_bar,
    section,
    split_view,
    toolbar,
)
from paive.components._data import (
    bulk_actions,
    code_block,
    json_block,
    json_view,
    key_values,
    table,
    table_rows,
)
from paive.components._diff import text_diff
from paive.components._drop_zone import drop_zone
from paive.components._editing import edit_form, editable
from paive.components._editors import json_editor, markdown_editor
from paive.components._feedback import (
    badge,
    empty_state,
    lazy,
    loading,
    message,
    meter,
    progress,
    skeleton,
    spinner,
)
from paive.components._fields import (
    checkbox,
    checkbox_group,
    checkbox_set,
    date_field,
    datetime_field,
    field,
    field_target,
    file_field,
    hidden,
    month_field,
    number_field,
    password_field,
    radio_group,
    select,
    slider,
    switch,
    text_area,
    time_field,
    value_list,
    week_field,
)
from paive.components._forms import (
    error_summary,
    fieldset,
    filter_button,
    filters,
    form,
    form_actions,
    unsaved_status,
)
from paive.components._graph import graph
from paive.components._icons import icon
from paive.components._inputs import search, segmented
from paive.components._layout import (
    button_group,
    card,
    columns,
    flow,
    grid,
    hstack,
    region,
    scroll_area,
    spacer,
    stat,
    stats,
    vstack,
)
from paive.components._lists import list_row, list_view, nav_list, steps
from paive.components._markdown import markdown
from paive.components._menus import menu
from paive.components._model_fields import fields_of, model_form
from paive.components._navigation import (
    back_link,
    breadcrumbs,
    load_more,
    nav_tabs,
    pagination,
    tabs,
)
from paive.components._overlays import (
    confirm_dialog,
    dialog,
    dialog_body,
    open_dialog,
    popover,
    sheet,
    tooltip,
)
from paive.components._text import (
    avatar,
    avatar_group,
    code,
    divider,
    heading,
    image,
    kbd,
    link,
    logo,
    tag,
    text,
    visually_hidden,
)
from paive.components._timeline import timeline, timeline_entries
from paive.components._toasts import toast, toast_region
from paive.components._waterfall import waterfall


@final
class ui:
    """Every component to put in a page, built on ``htmx``: pages and fragments are made of them.

    Each one is a function returning a ``Node``, for example ``ui.button("Save", "submit")`` or
    ``ui.card(ui.stat("open", value="3"), title="Tickets")``. They are the shared look of the
    application, written with the elements of ``htmx`` and styled by ``STYLES``.

    A text parameter which says what it names - a label, an empty state, a close button - is
    ``str | None``: given, it is what is written; ``None`` is the text of ``Texts`` in the context,
    English where there is none.

    A text parameter of a part which may be left out - such as the optional ``label`` of ``vstack``,
    ``hstack``, ``flow``, ``grid``, ``list_view``, ``region``, ``form``, ``code_block``,
    ``json_view``, ``json_block``, ``text_diff`` and ``divider``, the ``title`` of ``card`` and
    ``popover``, the ``placeholder`` of a field - is ``str | None`` too, but ``None`` means the part
    is absent (no name, no title, no placeholder), and no ``Texts`` field stands behind it. A text
    override given for a part which is not written (``copy_label`` without ``copy=True``) is a
    ``MarkupError``, never silently ignored.
    """

    accordion = staticmethod(accordion)
    avatar = staticmethod(avatar)
    avatar_group = staticmethod(avatar_group)
    back_link = staticmethod(back_link)
    badge = staticmethod(badge)
    bar_chart = staticmethod(bar_chart)
    breadcrumbs = staticmethod(breadcrumbs)
    bulk_actions = staticmethod(bulk_actions)
    button = staticmethod(button)
    button_group = staticmethod(button_group)
    card = staticmethod(card)
    chat_closed = staticmethod(chat_closed)
    chat_composer = staticmethod(chat_composer)
    chat_earlier = staticmethod(chat_earlier)
    chat_log = staticmethod(chat_log)
    chat_message = staticmethod(chat_message)
    chat_notice = staticmethod(chat_notice)
    chat_step = staticmethod(chat_step)
    chat_stream = staticmethod(chat_stream)
    checkbox = staticmethod(checkbox)
    checkbox_group = staticmethod(checkbox_group)
    checkbox_set = staticmethod(checkbox_set)
    code = staticmethod(code)
    code_block = staticmethod(code_block)
    copy_button = staticmethod(copy_button)
    copy_value = staticmethod(copy_value)
    columns = staticmethod(columns)
    combobox = staticmethod(combobox)
    confirm_dialog = staticmethod(confirm_dialog)
    date_field = staticmethod(date_field)
    datetime_field = staticmethod(datetime_field)
    dialog = staticmethod(dialog)
    dialog_body = staticmethod(dialog_body)
    disclosure = staticmethod(disclosure)
    divider = staticmethod(divider)
    donut_chart = staticmethod(donut_chart)
    download_button = staticmethod(download_button)
    drop_zone = staticmethod(drop_zone)
    edit_form = staticmethod(edit_form)
    editable = staticmethod(editable)
    empty_state = staticmethod(empty_state)
    error_summary = staticmethod(error_summary)
    field = staticmethod(field)
    fields_of = staticmethod(fields_of)
    field_target = staticmethod(field_target)
    fieldset = staticmethod(fieldset)
    file_field = staticmethod(file_field)
    filters = staticmethod(filters)
    filter_button = staticmethod(filter_button)
    flow = staticmethod(flow)
    form = staticmethod(form)
    form_actions = staticmethod(form_actions)
    graph = staticmethod(graph)
    grid = staticmethod(grid)
    grouped_bar_chart = staticmethod(grouped_bar_chart)
    header_bar = staticmethod(header_bar)
    heading = staticmethod(heading)
    hidden = staticmethod(hidden)
    hstack = staticmethod(hstack)
    icon = staticmethod(icon)
    icon_button = staticmethod(icon_button)
    image = staticmethod(image)
    json_block = staticmethod(json_block)
    json_editor = staticmethod(json_editor)
    json_view = staticmethod(json_view)
    kbd = staticmethod(kbd)
    key_values = staticmethod(key_values)
    lazy = staticmethod(lazy)
    line_chart = staticmethod(line_chart)
    link = staticmethod(link)
    link_button = staticmethod(link_button)
    list_row = staticmethod(list_row)
    list_view = staticmethod(list_view)
    load_more = staticmethod(load_more)
    loading = staticmethod(loading)
    logo = staticmethod(logo)
    markdown = staticmethod(markdown)
    markdown_editor = staticmethod(markdown_editor)
    menu = staticmethod(menu)
    message = staticmethod(message)
    meter = staticmethod(meter)
    model_form = staticmethod(model_form)
    month_field = staticmethod(month_field)
    multi_select = staticmethod(multi_select)
    nav_list = staticmethod(nav_list)
    nav_tabs = staticmethod(nav_tabs)
    number_field = staticmethod(number_field)
    open_dialog = staticmethod(open_dialog)
    pagination = staticmethod(pagination)
    password_field = staticmethod(password_field)
    popover = staticmethod(popover)
    progress = staticmethod(progress)
    radio_group = staticmethod(radio_group)
    region = staticmethod(region)
    scroll_area = staticmethod(scroll_area)
    search = staticmethod(search)
    section = staticmethod(section)
    segmented = staticmethod(segmented)
    select = staticmethod(select)
    sheet = staticmethod(sheet)
    skeleton = staticmethod(skeleton)
    slider = staticmethod(slider)
    spacer = staticmethod(spacer)
    sparkline = staticmethod(sparkline)
    spinner = staticmethod(spinner)
    split_view = staticmethod(split_view)
    stat = staticmethod(stat)
    stats = staticmethod(stats)
    steps = staticmethod(steps)
    suggested = staticmethod(suggested)
    switch = staticmethod(switch)
    table = staticmethod(table)
    table_rows = staticmethod(table_rows)
    tabs = staticmethod(tabs)
    tag = staticmethod(tag)
    text = staticmethod(text)
    text_area = staticmethod(text_area)
    text_diff = staticmethod(text_diff)
    time_field = staticmethod(time_field)
    timeline = staticmethod(timeline)
    timeline_entries = staticmethod(timeline_entries)
    toast = staticmethod(toast)
    toast_region = staticmethod(toast_region)
    toolbar = staticmethod(toolbar)
    tooltip = staticmethod(tooltip)
    typing = staticmethod(typing)
    unsaved_status = staticmethod(unsaved_status)
    value_list = staticmethod(value_list)
    visually_hidden = staticmethod(visually_hidden)
    vstack = staticmethod(vstack)
    waterfall = staticmethod(waterfall)
    week_field = staticmethod(week_field)
