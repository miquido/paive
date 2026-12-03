from collections.abc import AsyncIterator, Sequence
from contextlib import AsyncExitStack

import pytest_asyncio
from haiway.starlette import ServerContext, application
from starlette.applications import Starlette
from starlette.routing import BaseRoute

from paive import routing
from tests._asgi import Serve


@pytest_asyncio.fixture
async def serve() -> AsyncIterator[Serve]:
    # an application of haiway with its lifespan started, for as long as the test runs
    async with AsyncExitStack() as stack:

        async def serving(routes: Sequence[BaseRoute], *, middleware: bool = True) -> Starlette:
            app = application(
                ServerContext(),
                routes=routes,
                middleware=(routing(),) if middleware else (),
            )
            await stack.enter_async_context(app.router.lifespan_context(app))
            return app

        yield serving
