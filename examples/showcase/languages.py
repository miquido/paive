"""The languages of the showcase: English, the default, and Polish, chosen with ``?lang=pl``.

A `Language` is the `Texts` of the library, the `Formats` and the application's own strings
(`ShowcaseTexts`) of one language. Polish overrides only some of the words of the library: the rest
keep their English defaults.
"""

from collections.abc import Mapping

from haiway import State

from paive import ErrorText, ErrorWording, Formats, Language, Localization, Texts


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
        )
    ],
)

POLISH = Language(
    texts=Texts(
        lang="pl",
        page_skip_label="Przejdź do treści",
        page_menu_label="Menu",
        table_empty="Brak danych.",
        editable_edit_label="Edytuj",
        edit_form_save_label="Zapisz",
        edit_form_cancel_label="Anuluj",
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
        )
    ],
)

# Which language a request is in is up to its `?lang=` parameter; no cookie, no path prefix.
LOCALIZATION = Localization(languages=[ENGLISH, POLISH], default="en")
