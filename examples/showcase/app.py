"""The showcase application: a small admin of tasks, kept in memory.

Run it from the root of the repository: ``uvicorn examples.showcase.app:app --reload``.
"""

from collections.abc import Sequence

from haiway.starlette import ServerContext
from starlette.applications import Starlette
from starlette.routing import BaseRoute, Route

from examples.showcase import actions, lab, pages
from examples.showcase.common import CHIME_PATH, FAVICON, FILES_ORIGIN
from examples.showcase.languages import LOCALIZATION
from examples.showcase.views import LOGO, LOGO_DARK, STYLES
from paive import (
    Branding,
    DownloadSources,
    LightDark,
    Localization,
    MediaSources,
    application,
    static_route,
)


def create_app(localization: Localization = LOCALIZATION) -> Starlette:
    """The application; a function so that tests can start as many as they need."""
    return application(
        # The context holds what every request needs: the look (`Branding`, `Styles`).
        ServerContext(
            Branding(
                # the colours are given for both schemes: the dark ones are lighter, to keep
                # their contrast with the dark background
                variables={
                    "--pv-accent": LightDark(light="#0b7a5c", dark="#34c79a"),
                    "--pv-accent-soft": LightDark(light="#e3f4ee", dark="#16322a"),
                },
            ),
            STYLES,
            # the origins besides its own the pages save files from: see `common.FILES_ORIGIN`
            DownloadSources(origins=(FILES_ORIGIN,)),
            # and plays media from: the browser test plays a sound of this origin (the sound of
            # the lab itself is same-site)
            MediaSources(origins=(FILES_ORIGIN,)),
        ),
        # handlers are addresses: `Action(endpoint=handler)`, `Endpoint(handler, task_id=7)`
        routes=routes(),
        # the language of a request is chosen by `?lang=`; see `languages`
        localization=localization,
    )


def routes() -> Sequence[BaseRoute]:
    return (
        Route("/", pages.dashboard),
        Route("/tasks", pages.tasks),
        Route("/tasks", actions.save_task, methods=["POST"]),
        Route("/tasks/bulk", actions.bulk_delete, methods=["DELETE"]),
        Route("/tasks/bulk/done", actions.bulk_done, methods=["POST"]),
        Route("/tasks/list", pages.tasks_list),
        Route("/tasks/new", pages.new_task),
        Route("/tasks/preview", actions.preview, methods=["POST"]),
        Route("/tasks/assignees", actions.suggest_assignee),
        Route("/tasks/suggest-title", actions.suggest_title),
        Route("/tasks/validate-title", actions.validate_title, methods=["POST"]),
        Route("/tasks/validate-team", actions.validate_team, methods=["POST"]),
        Route("/tasks/{task_id:int}", pages.task_page),
        Route("/tasks/{task_id:int}", actions.save_task, methods=["PUT"]),
        Route("/tasks/{task_id:int}", actions.delete_task, methods=["DELETE"]),
        Route("/tasks/{task_id:int}/edit", pages.edit_task),
        Route("/tasks/{task_id:int}/done", actions.mark_done, methods=["POST"]),
        Route("/tasks/{task_id:int}/delete", actions.delete_and_leave, methods=["POST"]),
        Route("/tasks/{task_id:int}/details", pages.task_details),
        Route("/tasks/{task_id:int}/history", pages.task_history),
        Route("/tasks/{task_id:int}/title/edit", pages.task_title_edit),
        Route("/tasks/{task_id:int}/title", pages.task_title),
        Route("/tasks/{task_id:int}/title", actions.rename, methods=["PUT"]),
        Route("/search", pages.search),
        Route("/activity", pages.activity),
        Route("/activity/more", pages.activity_more),
        Route("/activity/events", pages.activity_events),
        Route("/activity/export", pages.activity_download),
        Route("/activity/export", actions.export_activity, methods=["POST"]),
        Route("/activity/export/elsewhere", actions.export_elsewhere, methods=["POST"]),
        Route("/files/missing", pages.missing_file),
        Route("/flow", pages.flow),
        Route("/flow/events", pages.flow_events),
        Route("/flow/jobs/rebuild", actions.rebuild_jobs, methods=["POST"]),
        Route("/flow/{key}/advance", actions.advance_stage, methods=["POST"]),
        Route("/flow/services", actions.add_service, methods=["POST"]),
        Route("/flow/services/{key}/remove", actions.remove_service, methods=["POST"]),
        Route("/chat", pages.chat),
        Route("/chat/send", actions.chat_send, methods=["POST"]),
        Route("/chat/events", pages.chat_events),
        Route("/lab", lab.lab),
        Route("/lab/view", lab.view),
        Route("/lab/spans/{key}", lab.examine),
        Route("/lab/trace/events", lab.trace_events),
        Route("/lab/people", lab.people),
        Route("/lab/people/more", lab.more_people),
        Route("/lab/names", lab.more_names),
        Route("/lab/reviewers", lab.add_reviewer, methods=["POST"]),
        Route("/lab/figures", lab.figures),
        Route("/lab/pages", lab.pages),
        Route("/lab/pages/dismiss", lab.dismiss, methods=["POST"]),
        Route("/lab/people/chosen", lab.chosen, methods=["GET", "DELETE"]),
        Route("/lab/owner", lab.set_owner, methods=["POST"]),
        Route("/lab/reviewer", lab.check_reviewer, methods=["POST"]),
        Route("/lab/profile", lab.save_profile, methods=["POST"]),
        Route("/lab/tags", lab.save_tags, methods=["POST"]),
        Route("/lab/notes", lab.add_note, methods=["POST"]),
        Route("/guarded", lab.guarded),
        Route("/lab/notice", lab.notice, methods=["POST"]),
        Route("/lab/tag", lab.forget_tag, methods=["DELETE"]),
        Route("/lab/refuse", lab.refuse, methods=["POST"]),
        Route(f"/{CHIME_PATH}", lab.chime),
        static_route("/favicon.svg", FAVICON, "image/svg+xml"),
        static_route("/logo.svg", LOGO, "image/svg+xml"),
        static_route("/logo-dark.svg", LOGO_DARK, "image/svg+xml"),
    )


app = create_app()
