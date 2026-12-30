import inspect
import re
import typing
from collections.abc import Mapping, MutableMapping, MutableSequence, Sequence
from html.parser import HTMLParser
from pathlib import Path
from string import Formatter

import pytest
from haiway import State, ValidationError, ctx

from examples.showcase import data, pages
from examples.showcase.app import create_app
from examples.showcase.languages import ENGLISH, POLISH
from paive import (
    BindingText,
    ErrorText,
    ErrorWording,
    Guard,
    Language,
    Localization,
    Texts,
    bind_form,
    ui,
)
from paive.components import (
    Action,
    CalendarText,
    ChartText,
    Datum,
    DiffGutter,
    LazyTab,
    Paging,
    Tab,
)
from paive.markup import MarkupError, render
from paive.pages import no_script_notice
from tests.test_texts_defaults import (
    bound,
    bound_in_a_zone,
    components,
    errors,
    hinted,
    pages_of,
)

SHOWCASE = Path(__file__).resolve().parents[1] / "examples" / "showcase"

# the parameters of ``ui`` which are words of an application, or not words at all, with a string
# default which is no text of the library
NOT_TEXTS = {
    ("chat_composer", "name"),  # the name of the field of the form
    ("checkbox", "value"),  # the value a checkbox sends
    ("switch", "value"),
    ("text_area", "placeholder"),  # nothing, not English
    ("json_view", "truncated"),  # an ellipsis, no language
    ("filters", "trigger"),  # the events of htmx
    ("pagination", "param"),  # the name of a query parameter
}
# the texts which no page of the showcase writes: the states it does not show
NOT_ON_A_PAGE = {
    "table_empty",
    "markdown_table_label",
    "json_view_more",
    "waterfall_more",
    # the showcase has failed spans only, no succeeded one and none with a warning
    "waterfall_success_text",
    "waterfall_warning_text",
    "text_diff_same",
    "text_diff_folded",
    "text_diff_removed_text",
    "text_diff_changed_text",
    "chat_composer_label",
    "typing_text",
    "chat_step_pending_text",
    # the end of a pending chat item, written by a stream answering the composer and no page
    "chat_stopped_text",
    "chat_interrupted_text",
    # the showcase attaches files of 1 MB at most, and its one sample is of a few bytes
    "file_size_kilobytes_text",
    "file_size_megabytes_text",
    "checkbox_group_required_text",
    "model_form_submit_label",
    "confirm_dialog_confirm_label",
    "tabs_loading",
    "spinner_label",
    "bar_chart_empty",
    "grouped_bar_chart_empty",
    "line_chart_empty",
    "donut_chart_empty",
    "sparkline_empty",
    "chart.one_category",
    "chart.donut_zero_summary",
    "binding.missing_choice",
    # a datetime of which only one half was sent
    "binding.missing_date",
    "binding.missing_time",
    "binding.invalid",
    "binding.invalid_float",
    "binding.invalid_date",
    "binding.invalid_datetime",
    "binding.ambiguous_datetime",
    "binding.nonexistent_datetime",
    "binding.invalid_time",
    "binding.invalid_choice",
    # no form of the showcase has a date, time or datetime with bounds
    "binding.too_early",
    "binding.too_late",
    # nor a limit of every kind, whose default hints the samples show
    "binding.hint_length_min",
    "binding.hint_length_exact",
    "binding.hint_number_min",
    "binding.hint_number_max",
    "binding.hint_earliest",
    "binding.hint_latest",
    "binding.hint_period",
    # the showcase answers its failures with the pages of ``error_response`` only by the library
    # and does not use ``paive.application``
    "errors.not_found.title",
    "errors.not_found.message",
    "errors.forbidden.title",
    "errors.forbidden.message",
    "errors.method_not_allowed.title",
    "errors.method_not_allowed.message",
    "errors.too_large.title",
    "errors.too_large.message",
    "errors.client_error.title",
    "errors.client_error.message",
    "errors.server_error.title",
    "errors.server_error.message",
    "errors.home_label",
}
# the fields of ``Texts`` which are not the text of a parameter of a component of ``ui``
OUTSIDE_UI = {
    # the names of the two inputs of a datetime field, which its label is a part of
    "datetime_field_date_label",
    "datetime_field_time_label",
    # the messages the client script says of a file which a drop zone refuses
    "drop_zone_wrong_type",
    "drop_zone_too_large",
    "drop_zone_too_many",
    # the word drawn as a link in the prompt of a drop zone, a part of that text
    "drop_zone_browse_text",
    # the counter of the characters of a field: said from ``Texts`` alone
    "field_counter_text",
    "field_counter_left_text",
    "field_counter_over_text",
    # the word of a file of a drop zone while its form is sent, which no parameter replaces
    "drop_zone_uploading",
    # the one after it, until the server answers, and the name of the bar of the upload
    "drop_zone_processing",
    "drop_zone_progress_label",
    # what it says of a file added while others are sent, of an upload without an answer, and of one
    # whose answer broke off
    "drop_zone_busy",
    "drop_zone_not_sent",
    "drop_zone_not_received",
    # the size of an object or an array of a json_view, said from ``Texts`` alone
    "json_view_keys",
    "json_view_one_key",
    "json_view_items",
    "json_view_one_item",
    "page_skip_label",
    "page_menu_label",
    "page_side_label",
    # the toast the client script shows of a file of another origin which could not be saved
    "download_failed_text",
    "guard_no_script",
    # the labels of the buttons of a ``GraphViewport``, a field of a ``State`` and no parameter
    "graph_zoom_in_label",
    "graph_zoom_out_label",
    "graph_fit_label",
    # the name of the list of the legend of a graph: said from ``Texts`` alone
    "graph_legend_label",
    # what a span of a tone says, of a waterfall: said from ``Texts`` alone, a per-call
    # ``span_text`` does not apply to it
    "waterfall_success_text",
    "waterfall_warning_text",
    "waterfall_error_text",
    # what a meter says of a value in a bad region: said from ``Texts`` alone
    "meter_warning_text",
    "meter_error_text",
    # the running word and the words of the events of a span, said from ``Texts`` alone
    "waterfall_running",
    "waterfall_events_text",
    "waterfall_events_spoken_text",
    "waterfall_mark_text",
    # the pending line of a ``ChatPending`` step, a field of a ``State`` and no parameter
    "chat_step_pending_text",
    # the status and the buttons of a ``ChatApproval`` step, fields of a ``State`` and no parameter
    "chat_step_waiting_text",
    "chat_step_approve_label",
    "chat_step_reject_label",
    # the Retry button of a message, which no parameter replaces
    "chat_message_retry_label",
    # the end of a pending item which a stream left pending, written with the pending line
    "chat_stopped_text",
    "chat_interrupted_text",
    # what a ``chat_earlier`` says once a load failed, which no parameter replaces
    "chat_earlier_failed",
    # the attach button of ``ChatAttachments``, a field of a ``State`` and no parameter
    "chat_composer_attach_label",
    # what the composer says of the files added to it, which no parameter replaces
    "chat_composer_attached_text",
    # the words of the chips of a ``ChatAttachment``, which no parameter replaces
    "chat_attachment_download_label",
    # what the composer says under its field while it holds a message, and of a send which got
    # no answer or lost it, and the words of its refused files: said from ``Texts`` alone
    "chat_composer_keys_text",
    "chat_composer_not_sent_text",
    "chat_composer_not_received_text",
    "chat_composer_wrong_type",
    "chat_composer_too_large",
    "chat_composer_too_many",
    # the button of the messages which arrived while the reader was scrolled up
    "chat_log_new_text",
    "file_size_bytes_text",
    "file_size_kilobytes_text",
    "file_size_megabytes_text",
    "calendar",
    "chart",
    "binding",
    "errors",
}


# the words of the error answers which come as an ``ErrorWording``
WORDINGS = (
    "not_found",
    "forbidden",
    "method_not_allowed",
    "too_large",
    "client_error",
    "server_error",
)


def flat(texts: type[State], /) -> Sequence[str]:
    # the groups, the wordings of ``ErrorText``, and the language, which is a tag and no text
    # the wordings are fields of ``ErrorText`` only: ``BindingText.too_large`` is a text
    wordings = WORDINGS if texts is ErrorText else ()
    groups = {"calendar", "chart", "binding", "errors", "lang", *wordings}
    return [item.name for item in texts.__FIELDS__ if item.name not in groups]


def parameters() -> Mapping[tuple[str, str], inspect.Parameter]:
    found: MutableMapping[tuple[str, str], inspect.Parameter] = {}
    for name, function in vars(ui).items():
        if name.startswith("_") or not callable(function):
            continue

        hints = typing.get_type_hints(function)
        for parameter in inspect.signature(function).parameters.values():
            found[(name, parameter.name)] = parameter.replace(
                annotation=hints.get(parameter.name, inspect.Parameter.empty)
            )

    return found


def is_text(parameter: inspect.Parameter) -> bool:
    return parameter.annotation in (str | None, DiffGutter | None)


def test_every_text_is_the_text_of_a_parameter_and_no_parameter_keeps_an_english_default() -> None:
    found = parameters()
    texts = {
        f"{component}_{name}": (component, name)
        for (component, name), parameter in found.items()
        if is_text(parameter) and parameter.default is None
    }
    for name in flat(Texts):
        if name in OUTSIDE_UI:
            continue

        assert name in texts, f"{name} is the text of no parameter of ui"

    # a text of English letters as a default of a parameter is a text which cannot be translated
    for (component, name), parameter in found.items():
        default = parameter.default
        english = isinstance(default, str) and re.search("[A-Za-z]", default)
        if parameter.annotation is str and english:
            assert (component, name) in NOT_TEXTS, f"ui.{component}({name}={default!r})"


def test_the_texts_given_to_texts_are_the_defaults_of_the_parameters_they_replace() -> None:
    # the fields are English, and are what the components wrote before there were any fields
    defaults = Texts()
    assert defaults.table_empty == "Nothing to show."
    assert defaults.tag_remove_label == "Remove {label}"
    assert defaults.calendar == CalendarText()
    assert defaults.chart == ChartText()
    assert defaults.binding == BindingText()


def marker(name: str, default: str, /) -> str:
    # the placeholders of the English text stay, for the template to be written whole
    fields = (field for _, field, _, _ in Formatter().parse(default) if field)
    return f"⟦{name}|" + "".join(f"{{{field}}}" for field in fields) + "⟧"


def markers() -> Texts:
    def marked(state: type[State], prefix: str, /) -> Mapping[str, object]:
        english = state()
        return {
            name: marker(f"{prefix}{name}", value)
            for name in flat(state)
            if isinstance(value := getattr(english, name), str)
        }

    return Texts(
        **{
            **marked(Texts, ""),
            "text_diff_gutter": DiffGutter(old="⟦g0⟧", change="⟦g1⟧", new="⟦g2⟧"),
        },
        calendar=CalendarText(
            **marked(CalendarText, "calendar."),
            months=[f"⟦m{index}⟧" for index in range(12)],
            weekdays=[f"⟦w{index}⟧" for index in range(7)],
            weekdays_short=[f"⟦s{index}⟧" for index in range(7)],
        ),
        chart=ChartText(**marked(ChartText, "chart.")),
        binding=BindingText(**marked(BindingText, "binding.")),
        errors=ErrorText(
            **marked(ErrorText, "errors."),
            **{
                kind: ErrorWording(
                    title=marker(f"errors.{kind}.title", getattr(ErrorText(), kind).title),
                    message=marker(f"errors.{kind}.message", getattr(ErrorText(), kind).message),
                )
                for kind in WORDINGS
            },
        ),
    )


class Units(HTMLParser):
    """The texts and the values of the attributes of a page - what a person or a reader gets."""

    def __init__(self) -> None:
        super().__init__()
        self.units: MutableSequence[str] = []
        self.hidden = False

    def handle_starttag(self, tag: str, attrs: Sequence[tuple[str, str | None]]) -> None:
        self.hidden = tag in {"style", "script"}
        self.units.extend(value for _, value in attrs if value)

    def handle_endtag(self, tag: str) -> None:
        self.hidden = False

    def handle_data(self, data: str) -> None:
        if not self.hidden and data.strip():
            self.units.append(data)


def units_of(content: str, /) -> Sequence[str]:
    parser = Units()
    parser.feed(content)
    return parser.units


def pattern_of(text: str, /) -> re.Pattern[str]:
    # a template is the words around its placeholders
    parts = re.split(r"\{\w+\}", text.replace("{{", "").replace("}}", ""))
    words = (rf"(?<!\w){re.escape(part)}(?!\w)" if part.strip() else "" for part in parts)
    return re.compile(r".+?".join(words))


def defaults() -> Mapping[str, str]:
    english = Texts()
    found: MutableMapping[str, str] = {}
    for name in flat(Texts):
        value = getattr(english, name)
        if isinstance(value, str):
            found[name] = value

        else:
            assert isinstance(value, DiffGutter)
            # the three headings are a group: written as one, so no marker of a name
            found.update(
                {
                    f"{name}[{index}]": getattr(value, field)
                    for index, field in enumerate(("old", "change", "new"))
                }
            )

    for name in flat(CalendarText):
        value = getattr(english.calendar, name)
        if isinstance(value, str):
            found[f"calendar.{name}"] = value

        else:
            found.update({f"calendar.{name}[{index}]": word for index, word in enumerate(value)})

    found.update({f"chart.{name}": getattr(english.chart, name) for name in flat(ChartText)})
    found.update({f"binding.{name}": getattr(english.binding, name) for name in flat(BindingText)})
    found.update({f"errors.{name}": getattr(english.errors, name) for name in flat(ErrorText)})
    for kind in WORDINGS:
        wording = getattr(english.errors, kind)
        found[f"errors.{kind}.title"] = wording.title
        found[f"errors.{kind}.message"] = wording.message

    return found


def leftovers(rendered: Mapping[str, str], skip: str = "", /) -> Sequence[str]:
    # an English default where it is not the application's own text
    # a template of placeholders alone (``{label} {number}``) has no English word to be left
    patterns = (
        (name, text, pattern_of(text))
        for name, text in defaults().items()
        if re.sub(r"\{\w+\}", "", text).strip()
    )
    # a default which the skipped source holds is left out once, not again for each place
    checked = [
        (name, text, pattern)
        for name, text, pattern in patterns
        if not (skip and pattern.search(skip))
    ]
    found: MutableSequence[str] = []
    for place, content in rendered.items():
        units = units_of(content)
        for name, text, pattern in checked:
            found.extend(f"{place}: {name} {text!r}" for unit in units if pattern.search(unit))

    return found


@pytest.mark.asyncio
async def test_a_context_with_texts_translates_every_component_and_binding_message() -> None:
    texts = markers()
    async with ctx.scope("test", texts):
        written = {**components(), **bound(), **hinted(), **await bound_in_a_zone(), **errors()}

    assert not leftovers(written)


@pytest.mark.asyncio
async def test_a_context_with_texts_translates_the_whole_showcase() -> None:
    texts = markers()
    # the language of the showcase is the one of the context here, the markers
    app = create_app(
        Localization(
            languages=[Language(texts=texts, content=ENGLISH.content), POLISH], default="en"
        )
    )
    data.reset()
    shown = pages.PAUSE
    pages.PAUSE = 0
    try:
        async with ctx.scope("test", texts):
            written = {
                **components(),
                **bound(),
                **hinted(),
                **await bound_in_a_zone(),
                **errors(),
                **await pages_of(app),
            }

    finally:
        pages.PAUSE = shown
        data.reset()

    source = " ".join(path.read_text(encoding="utf-8") for path in SHOWCASE.glob("*.py"))
    page = {name: text for name, text in written.items() if name.startswith(("GET", "POST"))}
    assert not leftovers(page, source)
    whole = "".join(written.values())
    shown = "".join(page.values())
    names = [name for name in defaults() if "[" not in name]
    missing = [name for name in names if f"⟦{name}|" not in whole]
    assert not missing, f"no component or page of the tests writes {missing}"
    # a page which the showcase has is where the texts are met in a context; the rest of them are
    # states it does not show - an empty table, a chart without data - which the samples show
    away = {name for name in names if f"⟦{name}|" not in shown}
    assert away <= NOT_ON_A_PAGE, sorted(away - NOT_ON_A_PAGE)
    documents = {name: text for name, text in page.items() if "<!doctype" in text[:20]}
    assert documents
    assert all("⟦page_skip_label|⟧" in text for text in documents.values())
    assert all(f"⟦g{index}⟧" in whole for index in range(3))
    assert all(f"⟦m{index}⟧" in shown for index in range(12))
    assert all(f"⟦{names}{index}⟧" in shown for names in "ws" for index in range(7))


def test_the_check_finds_an_english_default_which_is_left() -> None:
    assert leftovers({"loading": render(ui.loading())})
    assert not leftovers({"loading": render(ui.loading("Ładowanie"))})


@pytest.mark.asyncio
async def test_a_text_given_wins_and_the_context_wins_over_the_default() -> None:
    assert "Nothing to show." in render(ui.table(["a"], [], label="T"))
    async with ctx.scope("test", Texts(table_empty="Brak danych.")):
        assert "Brak danych." in render(ui.table(["a"], [], label="T"))
        given = render(ui.table(["a"], [], label="T", empty="Pusto."))
        assert "Pusto." in given
        assert "Brak danych." not in given
        # what the context does not word stays English
        assert "Close" in render(ui.dialog("x", id="d", title="T"))

    assert "Nothing to show." in render(ui.table(["a"], [], label="T"))


@pytest.mark.asyncio
async def test_the_texts_of_the_innermost_context_apply() -> None:
    async with ctx.scope("outer", Texts(dialog_close_label="Zamknij")):
        async with ctx.scope("inner", Texts(dialog_close_label="Schließen")):
            assert "Schließen" in render(ui.dialog("x", id="d", title="T"))

        assert "Zamknij" in render(ui.dialog("x", id="d", title="T"))


@pytest.mark.asyncio
async def test_the_charts_take_the_chart_text_of_the_context_unless_given_one() -> None:
    chart = ChartText(category_head="Kategoria", value_head="Wartość")
    texts = Texts(chart=chart, bar_chart_empty="Brak.", sparkline_empty="n/d")
    async with ctx.scope("test", texts):
        assert "Kategoria" in render(ui.bar_chart("T", data=[Datum(label="a", value=1)]))
        given = ChartText(category_head="Rubrik")
        shown = render(ui.bar_chart("T", data=[Datum(label="a", value=1)], text=given))
        assert "Rubrik" in shown
        assert "Kategoria" not in shown
        assert "Brak." in render(ui.bar_chart("T", data=[]))
        assert ">n/d<" in render(ui.sparkline(label="S"))
        assert ">?<" in render(ui.sparkline(label="S", empty="?"))


def test_a_template_with_another_placeholder_is_refused_when_the_texts_are_made() -> None:
    for field, template in (
        ("pagination_status", "{page}"),
        ("json_view_more", "{count!r}"),
        ("json_view_more", "{count:>3}"),
        ("tag_remove_label", "{text}"),
        ("text_diff_folded", "{count[0]}"),
        ("json_editor_invalid", "{"),
        ("json_editor_invalid", "Błąd {{reason}}: {reason}"),
        ("tag_remove_label", " "),
        ("code_block_copy_label", " "),
        ("code_block_copied_label", " "),
        ("copy_button_label", " "),
        ("copy_button_copied_label", " "),
        ("copy_value_label", " "),
        ("copy_value_label", "Copy"),
        ("copy_value_label", "Copy {value!r}"),
        ("password_field_reveal_label", "Show"),
        ("password_field_hide_label", " "),
        ("password_field_hide_label", "Hide {name}"),
        ("datetime_field_date_label", "Date"),
        ("datetime_field_time_label", "{label} {time}"),
        ("json_view_keys", "{count!r}"),
        ("json_view_one_key", "{count}"),
        ("link_new_tab_text", " "),
    ):
        with pytest.raises(ValidationError, match=field):
            Texts(**{field: template})

    with pytest.raises(ValidationError, match="categories"):
        Texts(chart=ChartText(categories="{nope}"))

    with pytest.raises(ValidationError, match="missing"):
        BindingText(missing="{x}")

    with pytest.raises(ValidationError, match="guard_no_script"):
        Texts(guard_no_script=" ")

    assert Texts(pagination_status="{{{number}}}/{count}")


def test_a_text_which_names_a_control_or_is_a_message_is_not_blank() -> None:
    names = (
        "table_select_label",
        "table_select_all_label",
        "markdown_table_label",
        "checkbox_group_required_text",
        "bulk_actions_label",
        "bulk_actions_clear_label",
        "dialog_close_label",
        "sheet_close_label",
        "pagination_label",
        "breadcrumbs_label",
        "breadcrumbs_more_label",
        "pagination_previous_label",
        "load_more_label",
        "page_skip_label",
        "page_side_label",
        "toast_dismiss_label",
        "download_failed_text",
        "waterfall_success_text",
        "waterfall_warning_text",
        "waterfall_error_text",
        "meter_warning_text",
        "meter_error_text",
    )
    for field in names:
        with pytest.raises(ValidationError, match=field):
            Texts(**{field: " "})

    for field in (
        "missing",
        "missing_choice",
        "missing_date",
        "missing_time",
        "invalid",
        "invalid_int",
        "invalid_float",
        "invalid_date",
        "invalid_datetime",
        "invalid_time",
        "invalid_choice",
        "ambiguous_datetime",
        "nonexistent_datetime",
    ):
        with pytest.raises(ValidationError, match=field):
            BindingText(**{field: " "})

    assert Texts(table_select_label="Wybierz").table_select_label == "Wybierz"


def test_a_template_given_to_a_call_is_checked_as_the_field_of_texts_is() -> None:
    action = Action(endpoint="t", method="post")
    for call, bad in (
        (lambda text: ui.tag("x", remove=action, remove_label=text), "{label:>3}"),
        (lambda text: ui.json_view({"a": 1}, more=text), "{count!r}"),
        (lambda text: ui.json_view({"a": 1}, more=text), "{count:d}"),
        (lambda text: ui.waterfall(label="W", span_text=text), "{count}"),
        (lambda text: ui.waterfall(label="W", span_text=text), " "),
        (lambda text: ui.waterfall(label="W", more=text), "{start}"),
        (lambda text: ui.waterfall(label="W", running_text=text), "{duration}"),
        (lambda text: ui.waterfall(label="W", running_text=text), " "),
        (lambda text: ui.text_diff("a", "b", folded=text), "{count[0]}"),
        (lambda text: ui.json_editor("J", name="j", invalid=text), "{{reason}}"),
        (lambda text: ui.multi_select("M", name="m", added_text=text), "{count}"),
        (lambda text: ui.multi_select("M", name="m", removed_text=text), "{label:>2}"),
    ):
        with pytest.raises(MarkupError):
            call(bad)


def test_the_texts_of_a_tag_say_where_its_text_stands() -> None:
    action = Action(endpoint="t", method="post")
    assert 'aria-label="Remove python"' in render(ui.tag("python", remove=action))
    prefixed = render(ui.tag("python", remove=action, remove_label="Usuń"))
    assert 'aria-label="Usuń python"' in prefixed
    assert 'aria-label="python usuń"' in render(
        ui.tag("python", remove=action, remove_label="{label} usuń")
    )
    # a child which is no text has none to place: the name is what is left
    assert 'aria-label="Remove"' in render(ui.tag(ui.text("x", inline=True), remove=action))
    with pytest.raises(MarkupError, match="label"):
        ui.tag("x", remove=action, remove_label="{nope}")


@pytest.mark.asyncio
async def test_the_remove_button_of_a_tag_is_worded_by_the_context() -> None:
    action = Action(endpoint="t", method="post")
    async with ctx.scope("test", Texts(tag_remove_label="Usuń {label}")):
        assert 'aria-label="Usuń python"' in render(ui.tag("python", remove=action))


class Signup(State):
    name: str
    age: int


@pytest.mark.asyncio
async def test_the_messages_of_a_binding_come_from_the_field_the_call_and_the_texts() -> None:
    values = {"age": "x"}
    shown = bind_form(Signup, values)
    assert not isinstance(shown, Signup)
    assert dict(shown.fields) == {"name": "Enter a value", "age": "Enter a whole number"}

    async with ctx.scope(
        "test", Texts(binding=BindingText(missing="Podaj wartość", invalid_int="Podaj liczbę"))
    ):
        translated = bind_form(Signup, values)
        assert not isinstance(translated, Signup)
        assert dict(translated.fields) == {"name": "Podaj wartość", "age": "Podaj liczbę"}
        # a message of the call is before the texts
        asked = bind_form(Signup, values, messages={"age": "Wiek"})
        assert not isinstance(asked, Signup)
        assert dict(asked.fields) == {"name": "Podaj wartość", "age": "Wiek"}


@pytest.mark.asyncio
async def test_the_guard_and_the_notice_say_what_the_texts_say_where_they_are_rendered() -> None:
    assert "JavaScript is required to use this page." in render(no_script_notice())
    assert Guard().no_script is None
    async with ctx.scope("test", Texts(guard_no_script="Włącz JavaScript.")):
        assert "Włącz JavaScript." in render(no_script_notice())
        assert "Inaczej." in render(no_script_notice("Inaczej."))

    with pytest.raises(ValidationError):
        Guard(no_script=" ")


def test_a_lazy_tab_and_the_pagination_use_the_texts_outside_of_a_context() -> None:
    items = [Tab(key="a", label="A", content="x"), LazyTab(key="b", label="B", endpoint="/b")]
    tabs = render(ui.tabs(*items, label="L", id="t"))
    assert "Loading…" in tabs
    paging = Paging(total=50, per_page=10, number=2)
    shown = render(ui.pagination(paging, endpoint="/p", target="t", param="page"))
    assert "Page 2 of 5" in shown


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("open_label", "Choose"),
        ("open_label", " "),
        ("open_label", "{label} {day}"),
        ("previous_year_label", " "),
        ("previous_month_label", ""),
        ("next_month_label", ""),
        ("next_year_label", " "),
        ("month_heading", "{month}"),
        ("month_heading", "{year}"),
        ("month_heading", "{month} {year} {{month}}"),
        ("month_heading", " "),
        ("months", ["x"] * 11),
        ("months", ["x"] * 13),
        ("months", [*["x"] * 11, " "]),
        ("months", "abcdefghijkl"),
        ("weekdays", ["x"] * 6),
        ("weekdays", ["", *["x"] * 6]),
        ("weekdays", "abcdefg"),
        ("weekdays_short", ["x"] * 8),
        ("weekdays_short", "MTWTFSS"),
    ],
)
def test_a_calendar_text_which_a_calendar_cannot_show_is_refused(
    field: str, value: str | Sequence[str]
) -> None:
    with pytest.raises(ValidationError, match=field):
        CalendarText(**{field: value})
