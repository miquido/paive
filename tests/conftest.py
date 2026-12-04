from asyncio import FIRST_COMPLETED as FIRST
from asyncio import Event, Task, create_task, wait
from collections.abc import AsyncIterator, Sequence
from contextlib import AsyncExitStack

import pytest_asyncio
from haiway.starlette import ServerContext, application
from starlette.applications import Starlette
from starlette.routing import BaseRoute

from paive import routing
from tests._asgi import Serve


async def _started(app: Starlette, stack: AsyncExitStack, /) -> None:
    # the lifespan runs in a task of its own, entered and left there, as a server runs it: the
    # setup and the teardown of a fixture run in different contexts, and the scopes of haiway
    # (its jobs runtime) are left only in the context they were entered in
    started: Event = Event()
    stopping: Event = Event()

    async def lifespan() -> None:
        async with app.router.lifespan_context(app):
            started.set()
            await stopping.wait()

    running: Task[None] = create_task(lifespan())
    waiting: Task[bool] = create_task(started.wait())
    await wait((running, waiting), return_when=FIRST)
    if not started.is_set():
        waiting.cancel()
        await running  # raises what failed the start

    async def stop() -> None:
        stopping.set()
        await running

    stack.push_async_callback(stop)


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
            await _started(app, stack)
            return app

        yield serving
