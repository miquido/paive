"""The showcase application: a small admin of tasks, kept in memory.

Run it from the root of the repository: ``uvicorn examples.showcase.app:app --reload``.
"""

from collections.abc import Sequence

from haiway.starlette import ServerContext
from starlette.applications import Starlette
from starlette.routing import BaseRoute, Route

from examples.showcase import actions, authorization, lab, pages
from examples.showcase.common import FAVICON, FILES_ORIGIN
from examples.showcase.languages import LOCALIZATION
from examples.showcase.views import LOGO, LOGO_DARK, STYLES
from paive import (
    Branding,
    DownloadSources,
    Localization,
    MediaSources,
    Motion,
    application,
    declared,
    static_route,
)


def create_app(localization: Localization = LOCALIZATION) -> Starlette:
    """The application; a function so that tests can start as many as they need."""
    return application(
        # The context holds what every request needs: the look (`Branding`, `Styles`).
        ServerContext(
            # the default design: no token is overridden (the quick start of the README shows an
            # override of the accent)
            Branding(),
            STYLES.merged(authorization.STYLES),
            # the origins besides its own the pages save files from: see `common.FILES_ORIGIN`
            DownloadSources(origins=(FILES_ORIGIN,)),
            # and plays media from: the browser test plays a sound of this origin (the sound of
            # the lab itself is same-site)
            MediaSources(origins=(FILES_ORIGIN,)),
            # every answer of `update` fades its changes for 0.33s unless it names its own
            # `transition` (the reviewers of the lab do); nothing moves under reduced motion
            Motion(transition=0.33),
            # the choices of the refund steps of the chat page, one record of this application
            actions.Refunds(decided=actions.Decisions()),
        ),
        # handlers are addresses: `Action(endpoint=handler)`, `handler.at(task_id=7)` of a declared
        # one, `Endpoint(handler, task_id=7)` of the handler of a `Route`
        routes=routes(),
        # the language of a request is chosen by `?lang=`; see `languages`
        localization=localization,
    )


def routes() -> Sequence[BaseRoute]:
    return (
        # every handler declares its own address
        *declared(pages, actions, authorization, lab),
        # but for one, which answers two methods: a plain route stands beside them
        Route("/lab/people/chosen", lab.chosen, methods=["GET", "DELETE"]),
        static_route("/favicon.svg", FAVICON, "image/svg+xml"),
        static_route("/logo.svg", LOGO, "image/svg+xml"),
        static_route("/logo-dark.svg", LOGO_DARK, "image/svg+xml"),
    )


app = create_app()
