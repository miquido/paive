"""The languages of the showcase: English, the default, and Polish, chosen with ``?lang=pl``.

A `Language` is the `Texts` of the library, the `Formats` and the application's own strings
(`ShowcaseTexts`) of one language. Polish overrides only some of the words of the library: the rest
keep their English defaults.
"""

from collections.abc import Mapping

from haiway import State

from paive import BindingText, ErrorText, ErrorWording, Formats, Language, Localization, Texts


class ShowcaseTexts(State):
    """The strings of the showcase itself; one instance for each language."""

    dashboard: str
    tasks: str
    activity: str
    flow: str
    chat: str
    components: str
    work: str
    reference: str
    find_task: str
    theme: str
    light: str
    dark: str
    language: str
    language_name: str  # of this language itself, written in it: what its link says
    main: str  # the label of the main navigation
    page_title: str  # "{title}" is the title of the page
    description: str
    statuses: Mapping[str, str]
    priorities: Mapping[str, str]
    actions: str
    actions_for: str  # "{title}"
    open: str
    edit: str
    mark_done: str
    bulk_done: str
    delete: str
    delete_task: str  # "{title}"
    delete_selected: str
    status: str
    title: str
    assignee: str
    anyone: str
    priority: str
    any: str
    filter_tasks: str
    task: str
    no_match: str
    new_task: str
    edit_task: str  # "{title}"
    overview: str
    description_tab: str
    changes: str
    data: str
    history: str
    pipeline_title: str  # the flow page: the section and the label of its first graph
    live_title: str
    large_title: str  # a graph in a viewport
    large_job: str  # "{number}"
    large_steps: str  # the label of the graph inside a job
    large_rebuild: str
    services_title: str
    stages: Mapping[str, str]  # the stages of the pipeline, by key
    live_stages: Mapping[str, str]
    stage_states: Mapping[str, str]  # waiting, running, done
    advance: str
    remove: str
    note: str
    link_labels: Mapping[str, str]  # the labels of the links of the three graphs, by name
    service_name: str
    service_depends_on: str
    service_nothing: str
    service_add: str
    service_form: str  # the label of the form
    service_hint: str  # "{limit}" characters, "{max}" services
    name_missing: str
    name_long: str  # "{limit}"
    services_full: str  # "{max}"
    unknown_service: str
    no_such_service: str
    no_such_stage: str


ENGLISH = Language(
    texts=Texts(),
    content=[
        ShowcaseTexts(
            dashboard="Dashboard",
            tasks="Tasks",
            activity="Activity",
            flow="Flow",
            chat="Chat",
            components="Components",
            work="Work",
            reference="Reference",
            find_task="Find a task",
            theme="Theme",
            light="Light",
            dark="Dark",
            language="Language",
            language_name="English",
            main="Main",
            page_title="{title} - Tasks",
            description="A small tasks admin built with paive",
            statuses={"all": "All", "open": "Open", "in progress": "In progress", "done": "Done"},
            priorities={"low": "Low", "medium": "Medium", "high": "High"},
            actions="Actions",
            actions_for=" for {title}",
            open="Open",
            edit="Edit",
            mark_done="Mark as done",
            bulk_done="Mark done",
            delete="Delete",
            delete_task="Delete {title}?",
            delete_selected="Delete the selected tasks?",
            status="Status",
            title="Title",
            assignee="Assignee",
            anyone="Anyone",
            priority="Priority",
            any="Any",
            filter_tasks="Filter tasks",
            task="Task",
            no_match="No task matches.",
            new_task="New task",
            edit_task="Edit {title}",
            overview="Overview",
            description_tab="Description",
            changes="Changes",
            data="Data",
            history="History",
            pipeline_title="Release pipeline",
            live_title="Live build",
            large_title="Nightly jobs",
            large_job="Job {number}",
            large_steps="Job steps",
            large_rebuild="Rebuild the jobs",
            services_title="Services",
            stages={
                "commit": "Commit",
                "build": "Build",
                "unit": "Unit tests",
                "lint": "Lint",
                "package": "Package",
                "deploy": "Deploy",
                "monitor": "Monitor",
            },
            live_stages={"queue": "Queue", "build": "Build", "test": "Test", "ship": "Ship"},
            stage_states={"waiting": "waiting", "running": "running", "done": "done"},
            advance="Advance",
            remove="Remove",
            note="Note",
            link_labels={
                "push": "push",
                "test": "test",
                "retry": "retry",
                "cached": "cached",
                "approve": "approve",
                "manual": "manual",
                "live": "live",
                "rollback": "rollback",
                "built": "built",
                "approved": "approved",
                "held": "held",
            },
            service_name="Name",
            service_depends_on="Depends on",
            service_nothing="Nothing",
            service_add="Add service",
            service_form="Add a service",
            service_hint="At most {limit} characters, {max} services",
            name_missing="Enter a name",
            name_long="Use at most {limit} characters",
            services_full="There are {max} services already: remove one first",
            unknown_service="Choose one of the services",
            no_such_service="No such service.",
            no_such_stage="No such stage.",
        )
    ],
)

POLISH = Language(
    texts=Texts(
        lang="pl",
        page_skip_label="Przejdź do treści",
        page_menu_label="Menu",
        page_side_collapse_label="Zwiń panel boczny",
        page_side_expand_label="Rozwiń panel boczny",
        table_empty="Brak danych.",
        code_block_copy_label="Kopiuj",
        code_block_copied_label="Skopiowano",
        copy_button_label="Kopiuj",
        copy_button_copied_label="Skopiowano",
        editable_edit_label="Edytuj",
        edit_form_save_label="Zapisz",
        edit_form_cancel_label="Anuluj",
        model_form_submit_label="Zapisz",
        graph_links_label="Powiązania",
        graph_link_text="Prowadzi do {end}",
        graph_link_labelled_text="Prowadzi do {end}: {label}",
        graph_zoom_in_label="Powiększ",
        graph_zoom_out_label="Pomniejsz",
        graph_fit_label="Dopasuj do widoku",
        waterfall_span_text="zaczyna się po {start}, trwa {duration}",
        waterfall_running_text="zaczyna się po {start}, wciąż trwa",
        waterfall_success_text="zakończony",
        waterfall_warning_text="z ostrzeżeniem",
        waterfall_error_text="nieudany",
        waterfall_more="Pokazano pierwsze {shown} z {total} przedziałów.",
        binding=BindingText(
            too_short="Liczba znaków: co najmniej {count}",
            too_long="Liczba znaków: najwyżej {count}",
            too_small="Wpisz wartość nie mniejszą niż {min}",
            too_large="Wpisz wartość nie większą niż {max}",
            too_early="Wpisz wartość nie wcześniejszą niż {min}",
            too_late="Wpisz wartość nie późniejszą niż {max}",
            hint_length_min="Liczba znaków: co najmniej {min}",
            hint_length_max="Liczba znaków: najwyżej {max}",
            hint_length_range="Liczba znaków: od {min} do {max}",
            hint_length_exact="Liczba znaków: dokładnie {count}",
            hint_number_min="Co najmniej {min}",
            hint_number_max="Najwyżej {max}",
            hint_number_range="Od {min} do {max}",
            hint_earliest="Najwcześniej: {min}",
            hint_latest="Najpóźniej: {max}",
            hint_period="Od {min} do {max}",
        ),
        errors=ErrorText(
            not_found=ErrorWording(title="Nie znaleziono strony", message="Nic tu nie ma."),
            server_error=ErrorWording(title="Błąd serwera", message="Coś poszło nie tak."),
            home_label="Do początku",
        ),
    ),
    formats=Formats(decimal_mark=",", group_mark="\u00a0", date_order="dmy", date_mark="."),
    content=[
        ShowcaseTexts(
            dashboard="Pulpit",
            tasks="Zadania",
            activity="Aktywność",
            flow="Przepływ",
            chat="Czat",
            components="Komponenty",
            work="Praca",
            reference="Materiały",
            find_task="Znajdź zadanie",
            theme="Motyw",
            light="Jasny",
            dark="Ciemny",
            language="Język",
            language_name="Polski",
            main="Główna",
            page_title="{title} - Zadania",
            description="Mały panel zadań zbudowany z paive",
            statuses={
                "all": "Wszystkie",
                "open": "Otwarte",
                "in progress": "W toku",
                "done": "Zrobione",
            },
            priorities={"low": "Niski", "medium": "Średni", "high": "Wysoki"},
            actions="Akcje",
            actions_for=" dla {title}",
            open="Otwórz",
            edit="Edytuj",
            mark_done="Oznacz jako zrobione",
            bulk_done="Oznacz zrobione",
            delete="Usuń",
            delete_task="Usunąć {title}?",
            delete_selected="Usunąć zaznaczone zadania?",
            status="Status",
            title="Tytuł",
            assignee="Osoba",
            anyone="Ktokolwiek",
            priority="Priorytet",
            any="Dowolny",
            filter_tasks="Filtruj zadania",
            task="Zadanie",
            no_match="Żadne zadanie nie pasuje.",
            new_task="Nowe zadanie",
            edit_task="Edycja: {title}",
            overview="Przegląd",
            description_tab="Opis",
            changes="Zmiany",
            data="Dane",
            history="Historia",
            pipeline_title="Potok wydań",
            live_title="Budowa na żywo",
            large_title="Zadania nocne",
            large_job="Zadanie {number}",
            large_steps="Kroki zadania",
            large_rebuild="Zbuduj zadania od nowa",
            services_title="Usługi",
            stages={
                "commit": "Zatwierdzenie",
                "build": "Budowanie",
                "unit": "Testy jednostkowe",
                "lint": "Lint",
                "package": "Pakowanie",
                "deploy": "Wdrożenie",
                "monitor": "Monitoring",
            },
            live_stages={
                "queue": "Kolejka",
                "build": "Budowanie",
                "test": "Testy",
                "ship": "Wysyłka",
            },
            stage_states={"waiting": "czeka", "running": "w toku", "done": "gotowe"},
            advance="Dalej",
            remove="Usuń",
            note="Notatka",
            link_labels={
                "push": "wypchnięcie",
                "test": "testy",
                "retry": "ponów",
                "cached": "z pamięci",
                "approve": "zatwierdź",
                "manual": "ręcznie",
                "live": "na żywo",
                "rollback": "wycofanie",
                "built": "zbudowano",
                "approved": "zatwierdzono",
                "held": "wstrzymano",
            },
            service_name="Nazwa",
            service_depends_on="Zależy od",
            service_nothing="Nic",
            service_add="Dodaj usługę",
            service_form="Dodaj usługę",
            service_hint="Do {limit} znaków, najwyżej {max} usług",
            name_missing="Podaj nazwę",
            name_long="Użyj najwyżej {limit} znaków",
            services_full="Jest już {max} usług: najpierw usuń jedną",
            unknown_service="Wybierz jedną z usług",
            no_such_service="Nie ma takiej usługi.",
            no_such_stage="Nie ma takiego etapu.",
        )
    ],
)

# Which language a request is in is up to its `?lang=` parameter; no cookie, no path prefix.
LOCALIZATION = Localization(languages=[ENGLISH, POLISH], default="en")
