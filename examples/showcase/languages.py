"""The languages of the showcase: English, the default, and Polish, chosen with ``?lang=pl``.

A `Language` is the `Texts` of the library, the `Formats` and the application's own strings
(`ShowcaseTexts`) of one language. Polish overrides only some of the words of the library: the rest
keep their English defaults.
"""

from collections.abc import Mapping

from haiway import State

from paive import BindingText, ErrorText, ErrorWording, Formats, Language, Localization, Texts
from paive.components import CalendarText, ChartText


class ShowcaseTexts(State):
    """The strings of the showcase itself; one instance for each language."""

    dashboard: str
    tasks: str
    activity: str
    flow: str
    chat: str
    components: str
    new: str  # the badge of the page of the components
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
    actions: str  # the head of the column of the menu buttons of the rows, not shown
    more_actions_for: str  # "{title}": the name of the menu button of a row
    open: str
    edit: str
    duplicate: str
    export: str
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
    stage_notes: Mapping[str, str]  # the line under the badge of a stage, by state
    legend: Mapping[str, str]  # the legend of the pipeline, by name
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
    admin: str  # the group of the side column which holds the authorization page
    authorization: str
    profile: str  # the label of the member of the side column
    authorization_lead: str
    authorization_views: str  # the label of the tabs
    tab_roles: str
    tab_bindings: str
    tab_effective: str
    roles: str
    new_role: str
    filter_roles: str
    role: str
    permissions: str
    bindings: str
    member: str
    granted_by: str
    no_roles: str  # a permission no role holds
    system: str
    system_note: str
    no_role_match: str
    role_name: str
    role_name_hint: str
    role_description: str
    role_description_hint: str
    permissions_hint: str
    role_used_by: str  # "{count}" bindings
    changes_apply: str  # what a saved role does, under the editor
    brand_line: str  # the muted line under the name of the application
    role_name_pattern: str
    role_name_taken: str
    unknown_permission: str
    permission_descriptions: Mapping[str, str]  # by permission key
    delete_role: str
    delete_role_title: str
    delete_role_message: str  # "{name}"
    discard: str
    save_role: str
    role_saved: str  # "{name}"
    role_deleted: str  # "{name}"
    no_such_role: str
    system_role_kept: str
    role_not_found: str
    to_the_roles: str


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
            new="new",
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
            more_actions_for="More actions for {title}",
            open="Open",
            edit="Edit",
            duplicate="Duplicate",
            export="Export",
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
            stage_notes={"waiting": "in queue", "running": "in progress", "done": "finished"},
            legend={
                "hands": "Hands over",
                "optional": "Optional / cached",
                "approved": "Approved",
                "sent_back": "Sent back",
                "rolled_back": "Rolled back",
            },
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
            admin="Admin",
            authorization="Authorization",
            profile="Profile",
            authorization_lead=(
                "Who can do what in the showcase: roles, who has them, and the resulting "
                "permissions."
            ),
            authorization_views="Authorization views",
            tab_roles="Roles",
            tab_bindings="Bindings",
            tab_effective="Effective permissions",
            roles="Roles",
            new_role="New role",
            filter_roles="Filter roles",
            role="Role",
            permissions="Permissions",
            bindings="Bindings",
            member="Member",
            granted_by="Granted by",
            no_roles="No role",
            system="System",
            system_note="System roles can be edited but not deleted.",
            no_role_match="No role matches.",
            role_name="Name",
            role_name_hint="Lowercase letters, digits and hyphens",
            role_description="Description",
            role_description_hint="Shown when the role is bound",
            permissions_hint="What a holder of the role may do in the showcase.",
            role_used_by="Bindings of this role: {count}",
            changes_apply="Changes apply on the next request",
            brand_line="Tasks and roles",
            role_name_pattern="Use lowercase letters, digits and hyphens",
            role_name_taken="A role of this name exists already",
            unknown_permission="Choose from the permissions listed",
            permission_descriptions={
                "tasks:read": "View tasks and their history",
                "tasks:write": "Create and edit tasks",
                "tasks:assign": "Give a task to someone",
                "tasks:delete": "Delete tasks, one by one or in bulk",
                "activity:read": "View the activity of the showcase",
                "activity:export": "Export the activity as a file",
                "flow:read": "View the release pipeline and the live build",
                "flow:advance": "Move a stage of the pipeline on",
                "flow:configure": "Add and remove services",
                "chat:read": "Read the conversation",
                "chat:send": "Send messages and attach files",
                "chat:moderate": "Stop the replies of others",
                "files:read": "Open the files attached to tasks",
                "files:upload": "Attach files to tasks",
                "files:delete": "Remove attached files",
                "audit:read": "View the audit log",
                "roles:read": "View roles and bindings",
                "roles:admin": "Manage roles and bindings",
            },
            delete_role="Delete role",
            delete_role_title="Delete the role?",
            delete_role_message="{name} and its bindings are removed for good.",
            discard="Discard",
            save_role="Save role",
            role_saved="Role {name} saved.",
            role_deleted="Role {name} deleted.",
            no_such_role="No such role.",
            system_role_kept="A system role cannot be deleted.",
            role_not_found="Nothing is kept under this address.",
            to_the_roles="Back to the roles",
        )
    ],
)

POLISH = Language(
    texts=Texts(
        lang="pl",
        page_skip_label="Przejdź do treści",
        page_menu_label="Menu",
        page_side_label="Panel boczny",
        back_link_label="Wstecz",
        table_empty="Brak danych.",
        code_block_copy_label="Kopiuj",
        code_block_copied_label="Skopiowano",
        copy_button_label="Kopiuj",
        copy_button_copied_label="Skopiowano",
        copy_value_label="Kopiuj {value}",
        # the words of a button, which bandit takes for a password by their name
        password_field_reveal_label="Pokaż: {label}",  # nosec B106
        password_field_hide_label="Ukryj: {label}",
        datetime_field_date_label="{label}: data",
        datetime_field_time_label="{label}: godzina",
        json_view_keys="kluczy: {count}",
        json_view_one_key="1 klucz",
        json_view_items="pozycji: {count}",
        json_view_one_item="1 pozycja",
        json_view_more="{count} więcej",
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
        graph_legend_label="Legenda",
        waterfall_span_text="zaczyna się po {start}, trwa {duration}",
        waterfall_running_text="zaczyna się po {start}, wciąż trwa",
        waterfall_running="w toku",
        waterfall_events_text="Zdarzenia",
        waterfall_events_spoken_text="Zdarzenia: {events}",
        waterfall_mark_text="{label} · {time}",
        meter_warning_text="ostrzeżenie",
        meter_error_text="stan krytyczny",
        waterfall_success_text="zakończony",
        waterfall_warning_text="z ostrzeżeniem",
        waterfall_error_text="nieudany",
        waterfall_more="Pokazano przedziały: {shown} z {total}.",
        filter_button_any_text="Dowolny",
        filter_button_clear_label="Wyczyść filtr {label}",
        filters_clear_label="Wyczyść wszystkie",
        checkbox_set_all_label="Zaznacz wszystko",
        checkbox_set_count_text="{checked} z {total}",
        unsaved_status_text="Niezapisane zmiany: {count}",
        unsaved_status_changed_text="niezapisana zmiana",
        checkbox_group_required_text="wymagane",
        markdown_editor_bold_label="Pogrubienie",
        markdown_editor_italic_label="Kursywa",
        markdown_editor_link_label="Link",
        markdown_editor_list_label="Lista punktowana",
        markdown_editor_code_label="Kod",
        field_counter_text="{count} z {limit}",
        field_counter_left_text="Pozostało znaków: {count}",
        field_counter_over_text="Znaków ponad limit: {count}",
        drop_zone_prompt="Upuść pliki tutaj lub {browse}",
        drop_zone_browse_text="wybierz je z dysku",
        drop_zone_drop_text="Upuść, aby dodać",
        drop_zone_cancel_label="Anuluj wysyłanie {name}",
        drop_zone_uploading="Wysyłanie",
        drop_zone_processing="Przetwarzanie",
        drop_zone_progress_label="Wysyłanie pliku {name}",
        drop_zone_busy="Pliki można dodać po zakończeniu wysyłania.",
        drop_zone_not_sent="Pliki nie zostały wysłane. Spróbuj ponownie.",
        drop_zone_not_received="Nie otrzymano odpowiedzi. Sprawdź, czy pliki zostały zapisane.",
        breadcrumbs_more_label="Pokaż ukryte poziomy",
        confirm_dialog_confirm_label="Potwierdź",
        confirm_dialog_cancel_label="Anuluj",
        calendar=CalendarText(
            open_label="Wybierz: {label}",
            previous_year_label="Poprzedni rok",
            previous_month_label="Poprzedni miesiąc",
            next_month_label="Następny miesiąc",
            next_year_label="Następny rok",
            months=(
                "Styczeń",
                "Luty",
                "Marzec",
                "Kwiecień",
                "Maj",
                "Czerwiec",
                "Lipiec",
                "Sierpień",
                "Wrzesień",
                "Październik",
                "Listopad",
                "Grudzień",
            ),
            weekdays=(
                "Poniedziałek",
                "Wtorek",
                "Środa",
                "Czwartek",
                "Piątek",
                "Sobota",
                "Niedziela",
            ),
            weekdays_short=("Pn", "Wt", "Śr", "Cz", "Pt", "So", "Nd"),
        ),
        chart=ChartText(
            loading="Wczytywanie",
            key_hint="Strzałki przechodzą między wartościami.",
        ),
        typing_text="Pisze…",
        chat_step_pending_text="Pracuje…",
        chat_step_waiting_text="Czeka na Ciebie",
        chat_step_approve_label="Zatwierdź",
        chat_step_reject_label="Odrzuć",
        chat_message_retry_label="Ponów",
        chat_composer_keys_text="Enter wysyła, Shift+Enter dodaje wiersz",
        chat_composer_not_sent_text="Nie wysłano. Sprawdź połączenie i spróbuj ponownie.",
        chat_composer_not_received_text=(
            "Nie otrzymano odpowiedzi. Sprawdź, czy wiadomość została wysłana."
        ),
        chat_composer_wrong_type="Nieobsługiwany",
        chat_composer_too_large="Za duży",
        chat_composer_too_many="Za dużo",
        chat_earlier_loading="Wczytywanie wcześniejszych wiadomości",
        chat_earlier_failed=(
            "Nie udało się wczytać wcześniejszych wiadomości. "
            "Przewiń w górę, aby spróbować ponownie."
        ),
        chat_log_new_text="Nowe wiadomości: {count}",
        binding=BindingText(
            missing_date="Podaj też datę",
            missing_time="Podaj też godzinę",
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
            new="nowe",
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
            more_actions_for="Więcej działań dla {title}",
            open="Otwórz",
            edit="Edytuj",
            duplicate="Duplikuj",
            export="Eksportuj",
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
            stage_notes={"waiting": "w kolejce", "running": "trwa", "done": "zakończone"},
            legend={
                "hands": "Przekazuje",
                "optional": "Opcjonalne / z pamięci",
                "approved": "Zatwierdzone",
                "sent_back": "Odesłane",
                "rolled_back": "Wycofane",
            },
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
            service_hint="Liczba znaków: najwyżej {limit}, liczba usług: najwyżej {max}",
            name_missing="Podaj nazwę",
            name_long="Liczba znaków: najwyżej {limit}",
            services_full="Osiągnięto limit usług ({max}): najpierw usuń jedną",
            unknown_service="Wybierz jedną z usług",
            no_such_service="Nie ma takiej usługi.",
            no_such_stage="Nie ma takiego etapu.",
            admin="Administracja",
            authorization="Uprawnienia",
            profile="Profil",
            authorization_lead=(
                "Kto co może w pokazie: role, kto je ma i wynikające z nich uprawnienia."
            ),
            authorization_views="Widoki uprawnień",
            tab_roles="Role",
            tab_bindings="Przypisania",
            tab_effective="Uprawnienia efektywne",
            roles="Role",
            new_role="Nowa rola",
            filter_roles="Filtruj role",
            role="Rola",
            permissions="Uprawnienia",
            bindings="Przypisania",
            member="Osoba",
            granted_by="Nadają je",
            no_roles="Żadna rola",
            system="Systemowa",
            system_note="Role systemowe można edytować, ale nie usuwać.",
            no_role_match="Żadna rola nie pasuje.",
            role_name="Nazwa",
            role_name_hint="Małe litery, cyfry i myślniki",
            role_description="Opis",
            role_description_hint="Widoczny przy przypisaniu roli",
            permissions_hint="Co może robić w pokazie posiadacz roli.",
            role_used_by="Przypisania tej roli: {count}",
            changes_apply="Zmiany działają od następnego żądania",
            brand_line="Zadania i role",
            role_name_pattern="Użyj małych liter, cyfr i myślników",
            role_name_taken="Rola o tej nazwie już istnieje",
            unknown_permission="Wybierz jedno z wymienionych uprawnień",
            permission_descriptions={
                "tasks:read": "Przeglądanie zadań i ich historii",
                "tasks:write": "Tworzenie i edycja zadań",
                "tasks:assign": "Przydzielanie zadania osobie",
                "tasks:delete": "Usuwanie zadań, pojedynczo i zbiorczo",
                "activity:read": "Przeglądanie aktywności pokazu",
                "activity:export": "Eksport aktywności do pliku",
                "flow:read": "Przeglądanie potoku wydań i budowy na żywo",
                "flow:advance": "Przesuwanie etapu potoku dalej",
                "flow:configure": "Dodawanie i usuwanie usług",
                "chat:read": "Czytanie rozmowy",
                "chat:send": "Wysyłanie wiadomości i plików",
                "chat:moderate": "Zatrzymywanie odpowiedzi innych",
                "files:read": "Otwieranie plików dołączonych do zadań",
                "files:upload": "Dołączanie plików do zadań",
                "files:delete": "Usuwanie dołączonych plików",
                "audit:read": "Przeglądanie dziennika audytu",
                "roles:read": "Przeglądanie ról i przypisań",
                "roles:admin": "Zarządzanie rolami i przypisaniami",
            },
            delete_role="Usuń rolę",
            delete_role_title="Usunąć rolę?",
            delete_role_message="Rola {name} i jej przypisania zostaną usunięte na zawsze.",
            discard="Odrzuć",
            save_role="Zapisz rolę",
            role_saved="Zapisano rolę {name}.",
            role_deleted="Usunięto rolę {name}.",
            no_such_role="Nie ma takiej roli.",
            system_role_kept="Roli systemowej nie można usunąć.",
            role_not_found="Nic nie ma pod tym adresem.",
            to_the_roles="Wróć do ról",
        )
    ],
)

# Which language a request is in is up to its `?lang=` parameter; no cookie, no path prefix.
LOCALIZATION = Localization(languages=[ENGLISH, POLISH], default="en")
