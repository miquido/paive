"""The words of the library, in the language of the application: ``Texts``.

Every text a component, a page or a form binding writes by itself - the label of a close button,
"Nothing to show.", "Enter a value" - has an English default and is one field here. An application
which is not in English puts its own ``Texts`` in the context (``ctx.scope(..., Texts(...))``,
per request or for the whole server), and every component which is given no text of its own writes
those. A text given to a component always wins.
"""

from collections.abc import Sequence, Set
from string import Formatter
from typing import Annotated

from haiway import State, Verifier, Verifying

from paive.markup import MarkupError
from paive.markup._attributes import _LANGUAGE  # pyright: ignore[reportPrivateUsage]

__all__ = (
    "BindingText",
    "CalendarText",
    "ChartText",
    "DiffGutter",
    "ErrorText",
    "ErrorWording",
    "Texts",
)


def _checked_template(
    template: str, allowed: Set[str], /, *, required: Set[str] = frozenset()
) -> str:
    # only plain names - not "{count[0]}", "{count.real}", "{count!r}" or "{count:>5}"; those of
    # ``required`` must all be used
    names: str = ", ".join(f"{{{item}}}" for item in sorted(allowed)) or "no placeholder"
    try:
        parsed = tuple(Formatter().parse(template))

    except ValueError as exc:
        raise ValueError(
            f"The text {template!r} cannot be formatted, it can only use {names}"
        ) from exc

    if any(
        field is not None and (field not in allowed or spec or conversion)
        for _, field, spec, conversion in parsed
    ):
        raise ValueError(f"The text {template!r} can only use {names}")

    missing: Set[str] = required - {field for _, field, _, _ in parsed if field is not None}
    if missing:
        needed: str = ", ".join(f"{{{item}}}" for item in sorted(missing))
        raise ValueError(f"The text {template!r} has to use {needed}")

    return template


def checked_text(template: str, allowed: Set[str], /, *, required: Set[str] = frozenset()) -> str:
    """``template`` as the template of a text given to a component, checked exactly as the field of
    ``Texts`` is (``_checked_template``, the one owner of the rule): only the plain placeholders
    ``allowed``, and every one of ``required`` at least once.

    Raises
    ------
    MarkupError
        When it uses anything else.
    """
    try:
        return _checked_template(template, allowed, required=required)

    except ValueError as exc:
        raise MarkupError(str(exc)) from exc


def _template(*allowed: str) -> Verifying[str]:
    names: Set[str] = frozenset(allowed)

    def verify(value: str) -> str:
        return _checked_template(value, names)

    return verify


def is_blank(value: str, /) -> bool:
    """Whether ``value`` is empty or only whitespace - the one rule of "no text" of the library."""
    return not value.strip()


def _language(value: str) -> str:
    # the rule of the ``lang`` of a page
    if _LANGUAGE.fullmatch(value) is None:
        raise ValueError(f"{value!r} is not a language tag, such as 'en' or 'pt-BR'")

    return value


def _filled(value: str) -> str:
    if is_blank(value):
        raise ValueError("The text must not be empty")

    return value


def _filled_template(*allowed: str, required: Set[str] = frozenset()) -> Verifying[str]:
    names: Set[str] = frozenset(allowed)

    def verify(value: str) -> str:
        return _checked_template(_filled(value), names, required=required)

    return verify


def client_template(template: str, names: Set[str], /, *, required: Set[str] = frozenset()) -> str:
    """The template of a text the client script fills, with the places of ``names`` left in it.

    A text of ``Texts`` which the script fills in the browser (the reason of ``json_editor``, the
    name and the limit of a ``drop_zone``) goes to it as written with the plain placeholders
    ``{name}`` kept and ``{{`` and ``}}`` made single braces. Filling it has to give what
    formatting does - a text which uses a name in any other way (``{reason[0]}``, a literal
    ``{{reason}}``) would be filled differently, so it is refused, as is a name which is not in
    ``names``; every one of ``required`` has to be used.

    Raises
    ------
    ValueError
        When ``template`` uses anything but the plain placeholders ``names`` or lacks one of
        ``required``.
    """
    probe: str = "\x00"
    allowed: str = ", ".join(f"{{{item}}}" for item in sorted(names)) or "no placeholder"
    # the plain placeholders, as the fields of Texts are checked; "{{" and "}}" stay braces
    _checked_template(template, names, required=required)
    written: str = template.format(**{item: f"{{{item}}}" for item in names})
    formatted: str = template.format(**dict.fromkeys(names, probe))

    # a literal "{{name}}" would be filled by the client as a placeholder, which formatting does not
    placeheld: str = written
    for item in names:
        placeheld = placeheld.replace(f"{{{item}}}", probe)

    if placeheld != formatted:
        raise ValueError(f"The text {template!r} can only use {allowed}")

    return written


def checked_client_text(
    template: str, names: Set[str], /, *, required: Set[str] = frozenset()
) -> str:
    """``client_template`` of a text given to a component, as the one rule of its error.

    Raises
    ------
    MarkupError
        When ``client_template`` refuses ``template``.
    """
    try:
        return client_template(template, names, required=required)

    except ValueError as exc:
        raise MarkupError(str(exc)) from exc


def _client_template(*allowed: str) -> Verifying[str]:
    names: Set[str] = frozenset(allowed)

    def verify(value: str) -> str:
        client_template(value, names)
        return value

    return verify


def _filled_client_template(*allowed: str, required: Set[str] = frozenset()) -> Verifying[str]:
    names: Set[str] = frozenset(allowed)

    def verify(value: str) -> str:
        client_template(_filled(value), names, required=required)
        return value

    return verify


def _names(count: int, /) -> Verifying[Sequence[str]]:
    def verify(value: Sequence[str]) -> Sequence[str]:
        # a text is a sequence of its characters: it is never the list
        if isinstance(value, str) or len(value) != count:
            raise ValueError(f"The names are a list of {count} texts")

        return tuple(_filled(name) for name in value)

    return verify


class CalendarText(State):
    """The words of the calendar of ``ui.date_field`` and ``ui.datetime_field`` - to be written in
    the language of the page.

    Every field has an English default and none may be blank. The order of the days in the
    calendar is the ``week_start`` of the ``Formats``, not the one of the names here.

    Parameters
    ----------
    open_label : str
        The name of the button which opens the calendar and of the calendar - ``{label}`` is the
        label of the field, which has to be in it.
    previous_year_label, previous_month_label, next_month_label, next_year_label : str
        The names of the buttons which change the shown month.
    month_heading : str
        The shown month - ``{month}`` (its name in ``months``) and ``{year}``, both of which have
        to be in it.
    months : Sequence[str]
        The names of the 12 months, January first, as they are written beside a year.
    weekdays : Sequence[str]
        The names of the 7 days of a week, Monday first: what assistive technology says of a
        column.
    weekdays_short : Sequence[str]
        The same days as the heads of the columns show them, Monday first.
    """

    open_label: Annotated[str, Verifier(_filled_template("label", required={"label"}))] = (
        "Choose {label}"
    )
    previous_year_label: Annotated[str, Verifier(_filled)] = "Previous year"
    previous_month_label: Annotated[str, Verifier(_filled)] = "Previous month"
    next_month_label: Annotated[str, Verifier(_filled)] = "Next month"
    next_year_label: Annotated[str, Verifier(_filled)] = "Next year"
    month_heading: Annotated[
        str, Verifier(_filled_client_template("month", "year", required={"month", "year"}))
    ] = "{month} {year}"
    months: Annotated[Sequence[str], Verifier(_names(12))] = (
        "January",
        "February",
        "March",
        "April",
        "May",
        "June",
        "July",
        "August",
        "September",
        "October",
        "November",
        "December",
    )
    weekdays: Annotated[Sequence[str], Verifier(_names(7))] = (
        "Monday",
        "Tuesday",
        "Wednesday",
        "Thursday",
        "Friday",
        "Saturday",
        "Sunday",
    )
    weekdays_short: Annotated[Sequence[str], Verifier(_names(7))] = (
        "Mo",
        "Tu",
        "We",
        "Th",
        "Fr",
        "Sa",
        "Su",
    )


class ChartText(State):
    """The words of the charts which are not their data - to be written in the language of the page.

    Every field has an English default. The ``*_summary`` and ``sparkline`` fields are templates
    for the description of a drawing, formatted with the placeholders named below and no others
    (``{{`` and ``}}`` are literal braces); a template which uses another one is refused when the
    ``ChartText`` is made, as a ``ValidationError`` naming the field. The values in the
    placeholders are written by the ``format`` of the chart.

    Parameters
    ----------
    category_head, value_head, total_head, share_head : str
        The heads of the columns of the table under a chart; not empty.
    categories : str
        The number of categories - ``{count}``.
    one_category : str
        The same for one category, with no placeholder.
    bar_summary : str
        A bar chart of one series - ``{categories}`` (the text of the number of them),
        ``{high_label}``, ``{high}``, ``{low_label}``, ``{low}``.
    bars_summary : str
        A bar chart of several series - ``{series}`` (their number), ``{names}``,
        ``{categories}``, ``{low}``, ``{high}``.
    line_summary : str
        A line chart - ``{series}``, ``{names}``, ``{points}``, ``{first}`` and ``{last}`` (the
        first and the last label), ``{low}``, ``{high}``.
    donut_summary : str
        A donut chart - ``{parts}``, ``{total}``, ``{label}`` and ``{share}`` of the largest part.
    donut_zero_summary : str
        A donut chart of zeros - ``{parts}``, ``{total}``.
    sparkline : str
        The accessible name of a sparkline - ``{label}``, ``{count}``, ``{first}``, ``{last}``,
        ``{low}``, ``{high}``.
    loading : str
        What a chart given a ``ChartPending`` without a text of its own says while its data
        is on the way; not empty.
    key_hint : str
        The description of a drawing which takes the focus: how its values are read with the
        keys; not empty.
    """

    category_head: Annotated[str, Verifier(_filled)] = "Category"
    value_head: Annotated[str, Verifier(_filled)] = "Value"
    total_head: Annotated[str, Verifier(_filled)] = "Total"
    share_head: Annotated[str, Verifier(_filled)] = "Share"
    categories: Annotated[str, Verifier(_template("count"))] = "{count} categories"
    one_category: Annotated[str, Verifier(_template())] = "1 category"
    bar_summary: Annotated[
        str, Verifier(_template("categories", "high_label", "high", "low_label", "low"))
    ] = "Bar chart of {categories}. Highest: {high_label}, {high}. Lowest: {low_label}, {low}."
    bars_summary: Annotated[
        str, Verifier(_template("series", "names", "categories", "low", "high"))
    ] = "Bar chart of {series} series ({names}) in {categories}, values from {low} to {high}."
    line_summary: Annotated[
        str, Verifier(_template("series", "names", "points", "first", "last", "low", "high"))
    ] = (
        "Line chart of {series} series ({names}) over {points} points, from {first} to {last}; "
        "values from {low} to {high}."
    )
    donut_summary: Annotated[str, Verifier(_template("parts", "total", "label", "share"))] = (
        "Donut chart of {parts} parts, total {total}. Largest: {label}, {share}."
    )
    donut_zero_summary: Annotated[str, Verifier(_template("parts", "total"))] = (
        "Donut chart of {parts} parts, total {total}. All values are zero."
    )
    sparkline: Annotated[
        str, Verifier(_template("label", "count", "first", "last", "low", "high"))
    ] = "{label}: {count} values, first {first}, last {last}, lowest {low}, highest {high}"
    loading: Annotated[str, Verifier(_filled)] = "Loading"
    key_hint: Annotated[str, Verifier(_filled)] = "Arrow keys move between the values."


class DiffGutter(State):
    """The visually hidden headings of the columns at the left of each text of ``ui.text_diff``.

    Parameters
    ----------
    old : str
        The column of the line numbers of the text before.
    change : str
        The columns of the markers of the kind of change, one at each text.
    new : str
        The column of the line numbers of the text after.
    """

    old: Annotated[str, Verifier(_filled)] = "Line before"
    change: Annotated[str, Verifier(_filled)] = "Change"
    new: Annotated[str, Verifier(_filled)] = "Line after"


class BindingText(State):
    """The messages ``bind_form`` shows for a field when nothing says better - by what went wrong -
    and the hints ``ui.fields_of`` writes for the limits of a field.

    A message a verifier of the field raises as a ``FieldError``, and one given as ``messages`` of
    ``bind_form`` for the field, come first; these are the rest. A ``hint_*`` text is the hint of
    the control of a field with a ``Length`` or ``Bounds`` whose ``FieldText`` gives no ``hint``:
    a hint of the application is shown instead, never together with it. None of them is blank.
    Only the texts of the limits (``too_*``) and of the hints (``hint_*``) have placeholders, each
    those named below and every one of them; no other has one.

    Parameters
    ----------
    missing : str
        A required field which is absent or blank.
    missing_choice : str
        The same for a field of options (an enumeration or a ``Literal``).
    missing_date, missing_time : str
        A date and time of which the reader gave only the time, or only the date.
    invalid : str
        A value of a field which has no message of its own kind - text, ``UUID``, a flag.
    invalid_int, invalid_float, invalid_date, invalid_datetime, invalid_time : str
        A value which is not a whole number, a number, a date, a date and time, a time.
    invalid_choice : str
        A value which is not one of the options.
    ambiguous_datetime, nonexistent_datetime : str
        A date and time without an offset which the clocks of the ``time_zone`` of the ``Formats``
        show twice (they go back), or never (they go forward).
    too_short, too_long : str
        A text with fewer or more characters than its ``Length`` allows - ``{count}`` is the limit;
        a text which reads right for any count.
    too_small, too_large : str
        An ``int`` or a ``float`` below the ``min`` or above the ``max`` of its ``Bounds`` -
        ``{min}`` for ``too_small``, ``{max}`` for ``too_large`` - is the bound, written in the
        ``Formats`` of the context.
    too_early, too_late : str
        A date, time or datetime before the ``min`` or after the ``max`` of its ``Bounds`` -
        ``{min}`` for ``too_early``, ``{max}`` for ``too_late`` - is the bound, written in the
        ``Formats`` of the context: a date in its order and marks, a time on its clock (with the
        seconds when it has some), a datetime as a moment of its time zone and clock.
    hint_length_min, hint_length_max : str
        The hint of a text whose ``Length`` has only a ``min`` - ``{min}`` - or only a ``max`` -
        ``{max}``: the count, written in the ``Formats`` of the context; a text which reads right
        for any count.
    hint_length_range : str
        The hint of a text whose ``Length`` has a ``min`` and a larger ``max`` - ``{min}`` and
        ``{max}``, as above.
    hint_length_exact : str
        The hint of a text whose ``Length`` has a ``min`` equal to its ``max`` - ``{count}``, as
        above.
    hint_number_min, hint_number_max : str
        The hint of an ``int`` or a ``float`` whose ``Bounds`` have only a ``min`` - ``{min}`` - or
        only a ``max`` - ``{max}``: the bound, written in the ``Formats`` of the context exactly as
        ``too_small`` and ``too_large`` write it.
    hint_number_range : str
        The same for ``Bounds`` with both - ``{min}`` and ``{max}`` -, equal ones included.
    hint_earliest, hint_latest : str
        The hint of a date, time or datetime whose ``Bounds`` have only a ``min`` - ``{min}`` - or
        only a ``max`` - ``{max}``: the bound, written in the ``Formats`` of the context exactly as
        ``too_early`` and ``too_late`` write it.
    hint_period : str
        The same for ``Bounds`` with both - ``{min}`` and ``{max}`` -, equal ones included.
    """

    missing: Annotated[str, Verifier(_filled_template())] = "Enter a value"
    missing_choice: Annotated[str, Verifier(_filled_template())] = "Choose an option"
    missing_date: Annotated[str, Verifier(_filled_template())] = "Enter the date too"
    missing_time: Annotated[str, Verifier(_filled_template())] = "Enter the time too"
    invalid: Annotated[str, Verifier(_filled_template())] = "Enter a valid value"
    invalid_int: Annotated[str, Verifier(_filled_template())] = "Enter a whole number"
    invalid_float: Annotated[str, Verifier(_filled_template())] = "Enter a number"
    invalid_date: Annotated[str, Verifier(_filled_template())] = "Enter a date"
    invalid_datetime: Annotated[str, Verifier(_filled_template())] = "Enter a date and time"
    invalid_time: Annotated[str, Verifier(_filled_template())] = "Enter a time"
    invalid_choice: Annotated[str, Verifier(_filled_template())] = "Choose one of the options"
    ambiguous_datetime: Annotated[str, Verifier(_filled_template())] = (
        "This time occurs twice on that day because the clocks go back - enter another time."
    )
    nonexistent_datetime: Annotated[str, Verifier(_filled_template())] = (
        "This time does not exist on that day because the clocks go forward."
    )
    too_short: Annotated[str, Verifier(_filled_template("count", required={"count"}))] = (
        "Characters: at least {count}"
    )
    too_long: Annotated[str, Verifier(_filled_template("count", required={"count"}))] = (
        "Characters: at most {count}"
    )
    too_small: Annotated[str, Verifier(_filled_template("min", required={"min"}))] = (
        "Enter a value of at least {min}"
    )
    too_large: Annotated[str, Verifier(_filled_template("max", required={"max"}))] = (
        "Enter a value of at most {max}"
    )
    too_early: Annotated[str, Verifier(_filled_template("min", required={"min"}))] = (
        "Enter {min} or later"
    )
    too_late: Annotated[str, Verifier(_filled_template("max", required={"max"}))] = (
        "Enter {max} or earlier"
    )
    hint_length_min: Annotated[str, Verifier(_filled_template("min", required={"min"}))] = (
        "Characters: at least {min}"
    )
    hint_length_max: Annotated[str, Verifier(_filled_template("max", required={"max"}))] = (
        "Characters: at most {max}"
    )
    hint_length_range: Annotated[
        str, Verifier(_filled_template("min", "max", required={"min", "max"}))
    ] = "Characters: {min} to {max}"
    hint_length_exact: Annotated[str, Verifier(_filled_template("count", required={"count"}))] = (
        "Characters: exactly {count}"
    )
    hint_number_min: Annotated[str, Verifier(_filled_template("min", required={"min"}))] = (
        "At least {min}"
    )
    hint_number_max: Annotated[str, Verifier(_filled_template("max", required={"max"}))] = (
        "At most {max}"
    )
    hint_number_range: Annotated[
        str, Verifier(_filled_template("min", "max", required={"min", "max"}))
    ] = "From {min} to {max}"
    hint_earliest: Annotated[str, Verifier(_filled_template("min", required={"min"}))] = (
        "Earliest: {min}"
    )
    hint_latest: Annotated[str, Verifier(_filled_template("max", required={"max"}))] = (
        "Latest: {max}"
    )
    hint_period: Annotated[
        str, Verifier(_filled_template("min", "max", required={"min", "max"}))
    ] = "From {min} to {max}"


class ErrorWording(State):
    """The words for one kind of failed request: a title and a message.

    The title is the heading of an error page, the message the text under it and the text of the
    toast an htmx request gets. Neither has a placeholder, and neither is blank.

    Parameters
    ----------
    title : str
        The heading of the error page.
    message : str
        The text under the heading, and the text of the toast.
    """

    title: Annotated[str, Verifier(_filled_template())]
    message: Annotated[str, Verifier(_filled_template())]


class ErrorText(State):
    """The words of the answers to a request which failed - see ``error_response``.

    Each kind of failure has an ``ErrorWording``: a title, which is the heading of an error page,
    and a message, which is the text under it and the text of the toast an htmx request gets. The
    language of the error page is the ``lang`` of ``Texts``.

    Parameters
    ----------
    not_found : ErrorWording
        ``404``: nothing at the address.
    forbidden : ErrorWording
        ``403``, also the answer to a request refused by ``same_origin``.
    method_not_allowed : ErrorWording
        ``405``: the address does not take the method of the request.
    too_large : ErrorWording
        ``413``: what was sent is too large.
    client_error : ErrorWording
        Any other ``4xx``.
    server_error : ErrorWording
        ``500`` and any other ``5xx``.
    home_label : str
        The link on an error page which leads to the start of the application.
    """

    not_found: ErrorWording = ErrorWording(
        title="Page not found", message="There is nothing at this address."
    )
    forbidden: ErrorWording = ErrorWording(
        title="Not allowed", message="This request is not allowed."
    )
    method_not_allowed: ErrorWording = ErrorWording(
        title="Not supported", message="This address does not take this kind of request."
    )
    too_large: ErrorWording = ErrorWording(title="Too large", message="What was sent is too large.")
    client_error: ErrorWording = ErrorWording(
        title="Request not accepted", message="The request could not be handled."
    )
    server_error: ErrorWording = ErrorWording(
        title="Something went wrong",
        message="The server could not handle the request. Try again later.",
    )
    home_label: Annotated[str, Verifier(_filled_template())] = "Back to the start"


class Texts(State):
    """Every default text of the library - what a text parameter of a component says when it is
    not given, and the texts of ``page`` and ``Guard``.

    Put one in the context to write the library in another language, per request or for the
    whole server::

        texts_pl = Texts(table_empty="Brak danych.", dialog_close_label="Zamknij")
        with ctx.scope("request", texts_pl):
            ...

    A text parameter of a component is ``str | None``: given, it is what is written; ``None`` is
    the field of this class which is named after the component and the parameter
    (``ui.table(empty=...)`` is ``table_empty``). Outside a context, and where the context holds
    no ``Texts``, these English defaults apply. A text parameter in which ``None`` means "absent"
    has no field - such as the optional ``label`` of ``vstack``, ``hstack``, ``flow``, ``grid``,
    ``list_view``, ``region``, ``form``, ``code_block``, ``json_view``, ``json_block``,
    ``text_diff`` and ``divider``, the ``title`` of ``card`` and ``popover``, the ``placeholder``
    of a field: ``None`` writes no name, title or placeholder. A text given for a part which is
    not written (``copy_label`` without ``copy=True``) is a ``MarkupError``.

    A text which names a control or is a message (every ``*_label``, the ``BindingText``
    messages) is not blank: it is refused when the ``Texts`` is made, as a ``ValidationError``
    naming the field.

    A template has placeholders in braces - the ones named below, no others, no format
    specification, ``{{`` and ``}}`` for literal braces. One which uses another is refused when
    the ``Texts`` is made, as a ``ValidationError`` naming the field.

    Parameters
    ----------
    lang : str
        The language of the texts, as a language tag (``en``, ``pt-BR``): the default ``lang`` of
        a page, as ``page`` takes it, and the language of the error pages.
    table_empty : str
        ``ui.table`` without rows.
    table_select_label, table_select_all_label : str
        ``ui.table`` and ``ui.table_rows`` with a ``Selection``: the name of the checkbox of a row,
        which is followed by the text of the row ("Select Fix login bug"), and of the one which
        selects every row shown.
    markdown_table_label : str
        ``ui.markdown``: the name of the region of a table written in the text.
    bulk_actions_label, bulk_actions_clear_label : str
        ``ui.bulk_actions``: the name of the bar and its clear button.
    bulk_actions_status : str
        ``ui.bulk_actions``: the count of the keys selected - ``{count}``; a text which reads right
        for one and for many.
    code_block_copy_label : str
        ``ui.code_block``: the copy button, with ``copy=True``.
    code_block_copied_label : str
        ``ui.code_block``: announced once its text was copied.
    copy_button_label : str
        ``ui.copy_button``: the button.
    copy_button_copied_label : str
        ``ui.copy_button``: announced once its text was copied.
    copy_value_label : str
        ``ui.copy_value``: the name of its button - ``{value}``, the text copied.
    json_view_keys, json_view_items : str
        ``ui.json_view``: the size of an object or of an array - ``{count}``.
    json_view_one_key, json_view_one_item : str
        The same for one member, with no placeholder.
    json_view_more : str
        ``ui.json_view``: the link which opens the members beyond ``max_items`` - ``{count}``.
    editable_edit_label : str
        ``ui.editable``: the Edit button.
    edit_form_save_label, edit_form_cancel_label : str
        ``ui.edit_form``: its two buttons.
    model_form_submit_label : str
        ``ui.model_form``: its submit button.
    link_new_tab_text : str
        ``ui.link``: said to assistive technology of a link which opens a new tab.
    tag_remove_label : str
        ``ui.tag``: the name of the button which removes it - ``{label}`` is the text of the tag.
        A text without it is followed by the text of the tag.
    combobox_empty, multi_select_empty, suggested_empty : str
        ``ui.combobox``, ``ui.multi_select`` and ``ui.suggested``: what a list without an option
        says; not empty.
    multi_select_remove_label : str
        ``ui.multi_select``: the name of the button which removes a chip - ``{label}`` is the text
        of the chip, as for ``tag_remove_label``.
    multi_select_added_text, multi_select_removed_text : str
        ``ui.multi_select``: said in its status when a chip is added or removed - ``{label}`` is
        its text; a text without it is followed by the text.
    filter_button_any_text : str
        ``ui.filter_button``: the choice of no value, the first of its list; not empty.
    filter_button_clear_label : str
        ``ui.filter_button``: the name of the button which clears it - ``{label}`` is the name of
        the filter. A text without it is followed by the name.
    filters_clear_label : str
        ``ui.filters``: the button which clears every ``ui.filter_button`` in it.
    download_failed_text : str
        The toast of ``ui.download_button`` and ``Download`` when a file of another origin could
        not be saved - written by ``ui.toast_region``, shown by the script of the page; not empty.
    toast_dismiss_label : str
        ``ui.toast``: the dismiss button.
    checkbox_group_required_text : str
        ``ui.checkbox_group``: said to assistive technology after the legend of a required group.
    checkbox_set_all_label : str
        ``ui.checkbox_set``: the name of the head box, which checks or clears every option.
    checkbox_set_count_text : str
        ``ui.checkbox_set``: the count beside its legend - ``{checked}`` the options checked, which
        has to be in it, and ``{total}`` the options which can be checked; the script writes it
        again as options are checked. A text which reads right for any count.
    unsaved_status_text : str
        ``ui.unsaved_status``: the changes of its form which are not saved - ``{count}``, the
        controls which differ from what the form was given; the script writes it as they change. A
        text which reads right for any count; not empty.
    unsaved_status_changed_text : str
        ``ui.unsaved_status``: said to assistive technology after the label of a checkbox or a radio
        button which differs from what the form was given, with the dot which marks it; not empty.
    value_list_add_label : str
        ``ui.value_list``: the button which adds a row.
    value_list_remove_label : str
        ``ui.value_list``: the name of the button which removes a row - ``{label}`` is the label of
        the list and ``{number}`` the place of the row, counted from 1, which has to be in it: the
        script writes it again as rows are added and removed, so each button has a name of its own.
    value_list_item_text : str
        ``ui.value_list``: the name of the input of a row, written as ``value_list_remove_label``
        is.
    value_list_required_text : str
        ``ui.value_list``: said to assistive technology after the legend of a required list, as
        ``checkbox_group_required_text``.
    password_field_reveal_label, password_field_hide_label : str
        ``ui.password_field``: the name of the button which reveals what was typed, and its tooltip
        while the text is revealed - ``{label}`` is the label of the field, which has to be in each.
    datetime_field_date_label, datetime_field_time_label : str
        ``ui.datetime_field``: the names of its two inputs, the date and the time - ``{label}`` is
        the label of the field, which has to be in each.
    steps_label : str
        ``ui.steps``: the name of the list.
    steps_done_text : str
        ``ui.steps``: said to assistive technology of a step which is done.
    text_diff_old_label, text_diff_new_label : str
        ``ui.text_diff``: the names of the two sides.
    text_diff_same : str
        ``ui.text_diff``: two texts which do not differ.
    text_diff_folded : str
        ``ui.text_diff``: lines of no change which are folded - ``{count}``.
    text_diff_added_text, text_diff_removed_text, text_diff_changed_text : str
        ``ui.text_diff``: said to assistive technology of a line which was added, removed,
        changed.
    text_diff_gutter : DiffGutter
        ``ui.text_diff``: the names of the columns of the line number before, the kind of change
        and the line number after.
    chat_composer_label, chat_composer_send_label, chat_composer_stop_label : str
        ``ui.chat_composer``: the name of the text area, the send button and the button which stops
        an answer while it streams.
    typing_text : str
        ``ui.typing``, and ``ui.chat_message`` while it is pending.
    chat_step_pending_text : str
        ``ui.chat_step`` while it is pending.
    chat_step_waiting_text : str
        ``ui.chat_step`` with a ``ChatApproval``: the status while it waits for the reader.
    chat_step_approve_label, chat_step_reject_label : str
        ``ui.chat_step`` with a ``ChatApproval``: the buttons which approve and reject.
    chat_message_retry_label : str
        ``ui.chat_message`` with ``retry``: the button which sends the message again; it is read
        with the text of the message, which tells two of them apart.
    chat_stopped_text, chat_interrupted_text : str
        The status of a pending ``ui.chat_message`` or ``ui.chat_step`` whose stream ended before
        it was done: stopped by the reader (Stop of ``ui.chat_composer``), or ended otherwise.
    chat_composer_attach_label : str
        ``ui.chat_composer`` with ``ChatAttachments``: the button which chooses files; not empty.
    chat_composer_attached_text : str
        ``ui.chat_composer`` with ``ChatAttachments``: what the script says, politely, of the files
        added by a drop or a paste or put back after a failed send - ``{names}`` is their names,
        joined in the language of the page.
    chat_attachment_download_label : str
        ``ui.chat_message``: the name of the button which saves a ``ChatAttachment`` - ``{name}``
        is the name of the file, and has to be in it.
    chat_composer_keys_text : str
        ``ui.chat_composer``: shown under the field in place of its hint while it holds a text or
        files - what Enter and Shift+Enter do; not empty.
    chat_composer_not_sent_text : str
        ``ui.chat_composer``: its error after a send which got no answer at all; not empty.
    chat_composer_not_received_text : str
        ``ui.chat_composer``: its error after a send whose answer began and broke off, so the server
        may have taken the message - of a stream, before a reply was begun; not empty.
    chat_composer_wrong_type, chat_composer_too_large, chat_composer_too_many : str
        ``ui.chat_composer`` with ``ChatAttachments``: the word on the chip of a file which is
        refused - of a type it does not take, too large, one too many; not empty. The reason in
        full is the error under the field (``drop_zone_wrong_type`` and the others).
    chat_earlier_loading : str
        ``ui.chat_earlier``: what it says while it loads the earlier messages; not empty.
    chat_earlier_failed : str
        ``ui.chat_earlier``: what it says in place of ``chat_earlier_loading`` once a load of the
        earlier messages failed, until the next one begins; not empty.
    chat_log_new_text : str
        ``ui.chat_log``: the button which goes to the messages that arrived while the reader was
        scrolled up - ``{count}`` is their number, and has to be in it.
    file_size_bytes_text, file_size_kilobytes_text, file_size_megabytes_text : str
        ``ui.chat_message``, ``ui.chat_composer``, ``ui.drop_zone``: the size of a file - the
        chips of a ``ChatAttachment``, the files a composer holds and those a drop zone lists -
        ``{size}`` is the number, written by the ``Formats`` of the context (bytes; kilobytes and
        megabytes of 1000 with one decimal at most), and has to be in it.
    dialog_close_label, sheet_close_label : str
        ``ui.dialog``, ``ui.sheet``: the close button.
    confirm_dialog_confirm_label, confirm_dialog_cancel_label : str
        ``ui.confirm_dialog``: its two buttons.
    pagination_previous_label, pagination_next_label, pagination_label : str
        ``ui.pagination``: its two buttons and the name of the navigation.
    pagination_status : str
        ``ui.pagination``: where the reader is - ``{number}`` and ``{count}``.
    drop_zone_prompt : str
        ``ui.drop_zone``: the invitation in the zone; not empty. ``{browse}`` in it is
        ``drop_zone_browse_text``, drawn as a link; a text without it is written as it is.
    drop_zone_browse_text : str
        ``ui.drop_zone``: the word of the invitation which is drawn as a link; not empty.
    drop_zone_drop_text : str
        ``ui.drop_zone``: shown in place of the default invitation while files are held over the
        zone; not empty. Beside a ``drop_zone_prompt`` of your own the default of this one is not
        shown, so no zone is worded in two languages: word both.
    drop_zone_remove_label : str
        ``ui.drop_zone``: the name of the button which removes a file from the list - ``{name}``
        is the name of the file. A text without it is followed by the name.
    drop_zone_cancel_label : str
        ``ui.drop_zone``, and ``ui.chat_composer`` with ``ChatAttachments``: the name of the button
        of a file which cancels the upload of the form while it is sent (of the composer: the whole
        message) - ``{name}`` is the name of the file. A text without it is followed by the name.
    drop_zone_uploading : str
        ``ui.drop_zone``, and ``ui.chat_composer`` with ``ChatAttachments``: what a file says while
        the form is sent.
    drop_zone_processing : str
        The same once all of the form was sent, until the server answers.
    drop_zone_progress_label : str
        ``ui.drop_zone``, and ``ui.chat_composer`` with ``ChatAttachments``: the name of the bar of
        a file which shows how much of the form was sent - ``{name}`` is the name of the file. A
        text without it is followed by the name.
    drop_zone_wrong_type, drop_zone_too_large, drop_zone_too_many : str
        ``ui.drop_zone``: what the script says of a file which is refused - of a type the zone does
        not accept (``{name}``), above the size it takes (``{name}`` and ``{limit}``, the size as a
        number and a unit, in the language of the page) and beyond the number of files it takes
        (``{limit}``).
    drop_zone_busy : str
        ``ui.drop_zone``: its error after an attempt to add a file while the form is sent with the
        files it holds, until that ends; not empty.
    drop_zone_not_sent : str
        ``ui.drop_zone``: its error after a request with its files which got no answer at all; not
        empty.
    drop_zone_not_received : str
        ``ui.drop_zone``: its error after a request with its files whose answer began and broke off,
        so the server may have taken them; not empty.
    graph_links_label : str
        ``ui.graph``: the name of the list of links which leave a node; not empty.
    graph_link_text, graph_link_labelled_text : str
        ``ui.graph``: what is said of a link which leaves a node - ``{end}`` is the label of the
        node it leads to, which both have to use; in the second one, for a link with a label,
        ``{label}`` is the label of the link. A text without ``{label}`` is followed by it.
    graph_zoom_in_label, graph_zoom_out_label, graph_fit_label : str
        ``ui.graph`` with a viewport: the names of the buttons which zoom in, zoom out and fit the
        graph to its view; not empty.
    graph_legend_label : str
        ``ui.graph`` with a legend: the name of the list of its samples; not empty.
    waterfall_span_text : str
        ``ui.waterfall``: what a row says to assistive technology in place of its bar - ``{start}``
        (from the start of the axis) and ``{duration}``, written by the ``format`` of the
        waterfall; both are required.
    waterfall_running_text : str
        ``ui.waterfall``: what the row of a span which is still running (a ``WaterfallRunning``
        duration) says in place of ``waterfall_span_text`` - ``{start}``, which is required, and
        no other placeholder: how long it has run is not said, so the text stays the same from one
        message of a live waterfall to the next.
    waterfall_running : str
        ``ui.waterfall``: the word after the duration so far of a span which is still running,
        shown muted; not empty.
    waterfall_events_text : str
        ``ui.waterfall``: the title of the list of the events (``WaterfallMark``) of a span, in its
        details; not empty.
    waterfall_events_spoken_text : str
        ``ui.waterfall``: the events of a span in the words of its row said to assistive
        technology - ``{events}`` is each event (``waterfall_mark_text``), joined by "; ", and has
        to be in it.
    waterfall_mark_text : str
        ``ui.waterfall``: one event of a span - ``{label}`` and ``{time}`` (from the start of the
        axis, written by the ``format`` of the waterfall); both are required.
    waterfall_success_text, waterfall_warning_text, waterfall_error_text : str
        ``ui.waterfall``: the tone of a span (``success``, ``warning``, ``error``) said to assistive
        technology after its start and duration; not empty. The ``info`` tone says nothing.
    waterfall_more : str
        ``ui.waterfall``: the note when rows are left out - ``{shown}`` and ``{total}``, numbers
        of spans.
    tabs_loading : str
        ``ui.tabs``: a panel of a ``LazyTab`` until it is loaded.
    back_link_label : str
        ``ui.back_link``: what it says; not empty.
    breadcrumbs_label, load_more_label : str
        ``ui.breadcrumbs`` (the name of the navigation) and ``ui.load_more`` (its button).
    breadcrumbs_more_label : str
        ``ui.breadcrumbs`` of more than four items: the name of the button which opens the folded
        levels; not empty.
    error_summary_title : str
        ``ui.error_summary``.
    meter_warning_text, meter_error_text : str
        ``ui.meter``: the state of a value beside the good region of its thresholds, and of one
        beyond that, said to assistive technology after the value; not empty.
    loading_label, spinner_label, skeleton_label : str
        ``ui.loading``, ``ui.spinner``, ``ui.skeleton``.
    bar_chart_data_label, grouped_bar_chart_data_label, line_chart_data_label : str
        The summary of the table under a chart - ``ui.bar_chart``, ``ui.grouped_bar_chart``,
        ``ui.line_chart``.
    donut_chart_data_label : str
        The same for ``ui.donut_chart``.
    bar_chart_empty, grouped_bar_chart_empty, line_chart_empty, donut_chart_empty : str
        What a chart without data says.
    sparkline_empty : str
        What ``ui.sparkline`` says without values - a dash by default.
    field_counter_text : str
        ``ui.field`` and ``ui.text_area`` with a ``counter``: the characters typed and the most of
        them - ``{count}`` and ``{limit}``, which both have to be in it.
    field_counter_left_text, field_counter_over_text : str
        The same: what a screen reader is told as the limit nears - ``{count}`` is how many
        characters are left - and as it is passed - ``{count}`` is how many are too many; a text
        which reads right for one and for many.
    json_editor_invalid : str
        ``ui.json_editor``: said while the text is not JSON - ``{reason}``, the message of the
        browser.
    json_editor_format_label : str
        ``ui.json_editor``: its Format button.
    markdown_editor_write_label, markdown_editor_preview_label, markdown_editor_loading : str
        ``ui.markdown_editor``: its two tabs and the panel of the preview until it is loaded.
    markdown_editor_bold_label, markdown_editor_italic_label, markdown_editor_link_label : str
        ``ui.markdown_editor``: the bold, italic and link buttons of its toolbar.
    markdown_editor_list_label, markdown_editor_code_label : str
        ``ui.markdown_editor``: the list and code buttons of its toolbar.
    page_skip_label : str
        ``page``: the skip link.
    page_menu_label : str
        ``page``: the button which opens the side column on a narrow screen; not empty.
    page_side_label : str
        ``SideCollapse``: the button which collapses the side column of a page; not empty.
    guard_no_script : str
        ``Guard``, ``no_script_notice``: what a browser without JavaScript is told; not empty.
    calendar : CalendarText
        The words of the calendar of ``ui.date_field`` and ``ui.datetime_field``.
    chart : ChartText
        The words of the charts which are not their data.
    binding : BindingText
        The messages of ``bind_form``.
    errors : ErrorText
        The answers to a failed request, see ``error_response``.
    """

    lang: Annotated[str, Verifier(_language)] = "en"
    table_empty: str = "Nothing to show."
    table_select_label: Annotated[str, Verifier(_filled)] = "Select"
    table_select_all_label: Annotated[str, Verifier(_filled)] = "Select all shown rows"
    markdown_table_label: Annotated[str, Verifier(_filled)] = "Table"
    bulk_actions_label: Annotated[str, Verifier(_filled)] = "Bulk actions"
    bulk_actions_status: Annotated[str, Verifier(_template("count"))] = "Selected: {count}"
    bulk_actions_clear_label: Annotated[str, Verifier(_filled)] = "Clear selection"
    code_block_copy_label: Annotated[str, Verifier(_filled)] = "Copy"
    code_block_copied_label: Annotated[str, Verifier(_filled)] = "Copied"
    copy_button_label: Annotated[str, Verifier(_filled)] = "Copy"
    copy_button_copied_label: Annotated[str, Verifier(_filled)] = "Copied"
    copy_value_label: Annotated[str, Verifier(_filled_template("value", required={"value"}))] = (
        "Copy {value}"
    )
    json_view_keys: Annotated[str, Verifier(_template("count"))] = "{count} keys"
    json_view_one_key: Annotated[str, Verifier(_template())] = "1 key"
    json_view_items: Annotated[str, Verifier(_template("count"))] = "{count} items"
    json_view_one_item: Annotated[str, Verifier(_template())] = "1 item"
    json_view_more: Annotated[str, Verifier(_template("count"))] = "{count} more"
    editable_edit_label: Annotated[str, Verifier(_filled)] = "Edit"
    edit_form_save_label: Annotated[str, Verifier(_filled)] = "Save"
    edit_form_cancel_label: Annotated[str, Verifier(_filled)] = "Cancel"
    model_form_submit_label: Annotated[str, Verifier(_filled)] = "Save"
    link_new_tab_text: Annotated[str, Verifier(_filled)] = "(opens in a new tab)"
    tag_remove_label: Annotated[str, Verifier(_filled_template("label"))] = "Remove {label}"
    combobox_empty: Annotated[str, Verifier(_filled)] = "No results"
    multi_select_empty: Annotated[str, Verifier(_filled)] = "No results"
    suggested_empty: Annotated[str, Verifier(_filled)] = "No results"
    multi_select_remove_label: Annotated[str, Verifier(_filled_template("label"))] = (
        "Remove {label}"
    )
    multi_select_added_text: Annotated[str, Verifier(_filled_template("label"))] = "{label} added"
    multi_select_removed_text: Annotated[str, Verifier(_filled_template("label"))] = (
        "{label} removed"
    )
    filter_button_any_text: Annotated[str, Verifier(_filled)] = "Any"
    filter_button_clear_label: Annotated[str, Verifier(_filled_template("label"))] = (
        "Clear {label} filter"
    )
    filters_clear_label: Annotated[str, Verifier(_filled)] = "Clear all"
    toast_dismiss_label: Annotated[str, Verifier(_filled)] = "Dismiss"
    download_failed_text: Annotated[str, Verifier(_filled)] = "The file could not be downloaded."
    checkbox_group_required_text: Annotated[str, Verifier(_filled)] = "required"
    checkbox_set_all_label: Annotated[str, Verifier(_filled)] = "Select all"
    checkbox_set_count_text: Annotated[
        str, Verifier(_filled_client_template("checked", "total", required={"checked"}))
    ] = "{checked} of {total}"
    unsaved_status_text: Annotated[str, Verifier(_filled_client_template("count"))] = (
        "Unsaved changes: {count}"
    )
    unsaved_status_changed_text: Annotated[str, Verifier(_filled)] = "unsaved change"
    value_list_add_label: Annotated[str, Verifier(_filled)] = "Add"
    value_list_remove_label: Annotated[
        str, Verifier(_filled_client_template("label", "number", required={"number"}))
    ] = "Remove {label} {number}"
    value_list_item_text: Annotated[
        str, Verifier(_filled_client_template("label", "number", required={"number"}))
    ] = "{label} {number}"
    value_list_required_text: Annotated[str, Verifier(_filled)] = "required"
    password_field_reveal_label: Annotated[
        str, Verifier(_filled_template("label", required={"label"}))
    ] = "Show {label}"
    password_field_hide_label: Annotated[
        str, Verifier(_filled_template("label", required={"label"}))
    ] = "Hide {label}"
    datetime_field_date_label: Annotated[
        str, Verifier(_filled_template("label", required={"label"}))
    ] = "{label}: date"
    datetime_field_time_label: Annotated[
        str, Verifier(_filled_template("label", required={"label"}))
    ] = "{label}: time"
    steps_label: Annotated[str, Verifier(_filled)] = "Progress"
    steps_done_text: str = "completed"
    text_diff_old_label: Annotated[str, Verifier(_filled)] = "Before"
    text_diff_new_label: Annotated[str, Verifier(_filled)] = "After"
    text_diff_same: str = "No differences."
    text_diff_folded: Annotated[str, Verifier(_template("count"))] = "{count} unchanged lines"
    text_diff_added_text: str = "added"
    text_diff_removed_text: str = "removed"
    text_diff_changed_text: str = "changed"
    text_diff_gutter: DiffGutter = DiffGutter()
    chat_composer_label: Annotated[str, Verifier(_filled)] = "Message"
    chat_composer_send_label: Annotated[str, Verifier(_filled)] = "Send"
    chat_composer_stop_label: Annotated[str, Verifier(_filled)] = "Stop"
    typing_text: str = "Writing…"
    chat_step_pending_text: Annotated[str, Verifier(_filled)] = "Working…"
    chat_step_waiting_text: Annotated[str, Verifier(_filled)] = "Waiting for you"
    chat_step_approve_label: Annotated[str, Verifier(_filled)] = "Approve"
    chat_step_reject_label: Annotated[str, Verifier(_filled)] = "Reject"
    chat_message_retry_label: Annotated[str, Verifier(_filled)] = "Retry"
    chat_stopped_text: Annotated[str, Verifier(_filled)] = "Stopped"
    chat_interrupted_text: Annotated[str, Verifier(_filled)] = "Interrupted"
    chat_composer_attach_label: Annotated[str, Verifier(_filled)] = "Attach files"
    chat_composer_attached_text: Annotated[str, Verifier(_filled_client_template("names"))] = (
        "{names} attached"
    )
    chat_attachment_download_label: Annotated[
        str, Verifier(_filled_template("name", required={"name"}))
    ] = "Download {name}"
    chat_composer_keys_text: Annotated[str, Verifier(_filled)] = (
        "Enter sends, Shift+Enter adds a line"
    )
    chat_composer_not_sent_text: Annotated[str, Verifier(_filled)] = (
        "Not sent. Check the connection and try again."
    )
    chat_composer_not_received_text: Annotated[str, Verifier(_filled)] = (
        "The answer was not received. Check whether the message was sent."
    )
    chat_composer_wrong_type: Annotated[str, Verifier(_filled)] = "Not supported"
    chat_composer_too_large: Annotated[str, Verifier(_filled)] = "Too large"
    chat_composer_too_many: Annotated[str, Verifier(_filled)] = "Too many"
    chat_earlier_loading: Annotated[str, Verifier(_filled)] = "Loading earlier messages"
    chat_earlier_failed: Annotated[str, Verifier(_filled)] = (
        "Couldn't load earlier messages. Scroll up to retry."
    )
    chat_log_new_text: Annotated[
        str, Verifier(_filled_client_template("count", required={"count"}))
    ] = "New messages: {count}"
    file_size_bytes_text: Annotated[str, Verifier(_filled_template("size", required={"size"}))] = (
        "{size} byte"
    )
    file_size_kilobytes_text: Annotated[
        str, Verifier(_filled_template("size", required={"size"}))
    ] = "{size} kB"
    file_size_megabytes_text: Annotated[
        str, Verifier(_filled_template("size", required={"size"}))
    ] = "{size} MB"
    dialog_close_label: Annotated[str, Verifier(_filled)] = "Close"
    sheet_close_label: Annotated[str, Verifier(_filled)] = "Close"
    confirm_dialog_confirm_label: Annotated[str, Verifier(_filled)] = "Confirm"
    confirm_dialog_cancel_label: Annotated[str, Verifier(_filled)] = "Cancel"
    pagination_previous_label: Annotated[str, Verifier(_filled)] = "Previous"
    pagination_next_label: Annotated[str, Verifier(_filled)] = "Next"
    pagination_label: Annotated[str, Verifier(_filled)] = "Pagination"
    pagination_status: Annotated[str, Verifier(_template("number", "count"))] = (
        "Page {number} of {count}"
    )
    drop_zone_prompt: Annotated[str, Verifier(_filled)] = "Drop files here or {browse}"
    drop_zone_browse_text: Annotated[str, Verifier(_filled)] = "browse"
    drop_zone_drop_text: Annotated[str, Verifier(_filled)] = "Drop to upload"
    drop_zone_remove_label: Annotated[str, Verifier(_filled_client_template("name"))] = (
        "Remove {name}"
    )
    drop_zone_cancel_label: Annotated[str, Verifier(_filled_client_template("name"))] = (
        "Cancel upload {name}"
    )
    drop_zone_uploading: Annotated[str, Verifier(_filled)] = "Uploading"
    drop_zone_processing: Annotated[str, Verifier(_filled)] = "Processing"
    drop_zone_progress_label: Annotated[str, Verifier(_filled_client_template("name"))] = (
        "Upload of {name}"
    )
    drop_zone_wrong_type: Annotated[str, Verifier(_filled_client_template("name"))] = (
        "{name} is not a type of file this field takes."
    )
    drop_zone_too_large: Annotated[str, Verifier(_filled_client_template("name", "limit"))] = (
        "{name} is larger than {limit}."
    )
    drop_zone_too_many: Annotated[str, Verifier(_filled_client_template("limit"))] = (
        "Too many files - the limit is {limit}."
    )
    drop_zone_busy: Annotated[str, Verifier(_filled)] = (
        "Files can be added once the upload has ended."
    )
    drop_zone_not_sent: Annotated[str, Verifier(_filled)] = "The files were not sent. Try again."
    drop_zone_not_received: Annotated[str, Verifier(_filled)] = (
        "The answer was not received. Check whether the files were saved."
    )
    graph_links_label: Annotated[str, Verifier(_filled)] = "Links"
    graph_link_text: Annotated[str, Verifier(_filled_template("end", required={"end"}))] = (
        "Leads to {end}"
    )
    graph_link_labelled_text: Annotated[
        str, Verifier(_filled_template("end", "label", required={"end"}))
    ] = "Leads to {end}: {label}"
    graph_zoom_in_label: Annotated[str, Verifier(_filled)] = "Zoom in"
    graph_zoom_out_label: Annotated[str, Verifier(_filled)] = "Zoom out"
    graph_fit_label: Annotated[str, Verifier(_filled)] = "Fit to view"
    graph_legend_label: Annotated[str, Verifier(_filled)] = "Legend"
    waterfall_span_text: Annotated[
        str, Verifier(_filled_template("start", "duration", required={"start", "duration"}))
    ] = "starts at +{start}, lasts {duration}"
    waterfall_running_text: Annotated[
        str, Verifier(_filled_template("start", required={"start"}))
    ] = "starts at +{start}, still running"
    waterfall_running: Annotated[str, Verifier(_filled)] = "running"
    waterfall_events_text: Annotated[str, Verifier(_filled)] = "Events"
    waterfall_events_spoken_text: Annotated[
        str, Verifier(_filled_template("events", required={"events"}))
    ] = "Events: {events}"
    waterfall_mark_text: Annotated[
        str, Verifier(_filled_template("label", "time", required={"label", "time"}))
    ] = "{label} · {time}"
    waterfall_success_text: Annotated[str, Verifier(_filled)] = "succeeded"
    waterfall_warning_text: Annotated[str, Verifier(_filled)] = "with a warning"
    waterfall_error_text: Annotated[str, Verifier(_filled)] = "failed"
    waterfall_more: Annotated[str, Verifier(_template("shown", "total"))] = (
        "Showing the first {shown} of {total} spans."
    )
    tabs_loading: str = "Loading…"
    back_link_label: Annotated[str, Verifier(_filled)] = "Back"
    breadcrumbs_label: Annotated[str, Verifier(_filled)] = "Breadcrumb"
    breadcrumbs_more_label: Annotated[str, Verifier(_filled)] = "Show hidden levels"
    load_more_label: Annotated[str, Verifier(_filled)] = "Load more"
    error_summary_title: str = "There is a problem"
    meter_warning_text: Annotated[str, Verifier(_filled)] = "warning"
    meter_error_text: Annotated[str, Verifier(_filled)] = "critical"
    loading_label: Annotated[str, Verifier(_filled)] = "Loading…"
    spinner_label: Annotated[str, Verifier(_filled)] = "Loading…"
    skeleton_label: Annotated[str, Verifier(_filled)] = "Loading…"
    bar_chart_data_label: Annotated[str, Verifier(_filled)] = "Show data"
    bar_chart_empty: str = "No data to show."
    grouped_bar_chart_data_label: Annotated[str, Verifier(_filled)] = "Show data"
    grouped_bar_chart_empty: str = "No data to show."
    line_chart_data_label: Annotated[str, Verifier(_filled)] = "Show data"
    line_chart_empty: str = "No data to show."
    donut_chart_data_label: Annotated[str, Verifier(_filled)] = "Show data"
    donut_chart_empty: str = "No data to show."
    sparkline_empty: str = "-"
    field_counter_text: Annotated[
        str, Verifier(_filled_client_template("count", "limit", required={"count", "limit"}))
    ] = "{count} / {limit}"
    field_counter_left_text: Annotated[
        str, Verifier(_filled_client_template("count", required={"count"}))
    ] = "Characters left: {count}"
    field_counter_over_text: Annotated[
        str, Verifier(_filled_client_template("count", required={"count"}))
    ] = "Characters over the limit: {count}"
    json_editor_invalid: Annotated[str, Verifier(_client_template("reason"))] = (
        "Not valid JSON: {reason}"
    )
    json_editor_format_label: Annotated[str, Verifier(_filled)] = "Format"
    markdown_editor_write_label: Annotated[str, Verifier(_filled)] = "Write"
    markdown_editor_preview_label: Annotated[str, Verifier(_filled)] = "Preview"
    markdown_editor_loading: str = "Loading preview…"
    markdown_editor_bold_label: Annotated[str, Verifier(_filled)] = "Bold"
    markdown_editor_italic_label: Annotated[str, Verifier(_filled)] = "Italic"
    markdown_editor_link_label: Annotated[str, Verifier(_filled)] = "Link"
    markdown_editor_list_label: Annotated[str, Verifier(_filled)] = "Bulleted list"
    markdown_editor_code_label: Annotated[str, Verifier(_filled)] = "Code"
    page_skip_label: Annotated[str, Verifier(_filled)] = "Skip to content"
    page_menu_label: Annotated[str, Verifier(_filled)] = "Menu"
    page_side_label: Annotated[str, Verifier(_filled)] = "Sidebar"
    guard_no_script: Annotated[str, Verifier(_filled)] = "JavaScript is required to use this page."
    calendar: CalendarText = CalendarText()
    chart: ChartText = ChartText()
    binding: BindingText = BindingText()
    errors: ErrorText = ErrorText()
