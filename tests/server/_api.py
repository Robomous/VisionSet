"""A real application, over a real workspace, holding a real token.

The opposite of `_probe.py`, and a separate module for that reason: a probe app
carries one *fake* route and must never be confused with the shipped route set,
while everything here exercises exactly what `openapi.json` describes. One
private module per concern is the `_probe.py` / `_openapi.py` precedent, and
there is still no `conftest.py` anywhere — each test module wraps these in its
own two-line fixture.

The workspace is initialised, a token minted through `TokenService`, and the
workspace closed again before the application opens it. That is the same
sequence `test_auth.py::test_a_persisted_token_authenticates` uses, and it is
what makes these tests exercise real authentication rather than an override.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Final

from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.datastructures import State
from tests.server._jobs import ManualDispatcher
from tests.server._probe import handle_for

from visionset.kernel.services import TokenService, WorkspaceService
from visionset.server.dependencies import DispatcherHandle, WorkspaceHandle
from visionset.server.main import create_app

TOKEN_NAME: Final = "api-tests"

#: Applications whose lifespan has ended, ready to serve another test. Building one
#: re-analyses every route, which cost more than most tests that asked for it.
#: Each is held with the state ``create_app`` left on it.
_idle: Final[dict[FastAPI, dict[str, Any]]] = {}


def _application() -> FastAPI:
    """The shipped application with nothing left over: an idle one reset, or a new one."""
    if _idle:
        app, built = _idle.popitem()
        app.state = State(dict(built))
        # As ``create_app`` leaves it: on a handle of its own, so it finds no job to run.
        app.state.job_runner = DispatcherHandle(WorkspaceHandle())
        app.dependency_overrides.clear()
        return app

    app = create_app()
    built = dict(app.state._state)
    lifespan = app.router.lifespan_context

    @asynccontextmanager
    async def returned_when_over(served: Any) -> AsyncIterator[Any]:
        _idle.pop(app, None)
        async with lifespan(served) as state:
            yield state
        _idle[app] = built

    app.router.lifespan_context = returned_when_over
    return app


def served_app(root: Path, *, dispatcher: ManualDispatcher | None = None) -> FastAPI:
    """The shipped application, serving the workspace at ``root``.

    The handle is replaced rather than the environment patched, so the test says
    which workspace it means instead of relying on process-wide state. The
    dispatcher is replaced the same way and for the same reason; the one
    ``create_app`` built has started no thread and opened no workspace, so
    dropping it costs nothing.

    **Left alone, no job ever runs**, and that is the honest default: the real
    dispatcher only starts inside the lifespan, and a ``TestClient`` used without
    its context manager never runs one. A test that wants work done passes an
    ``InlineDispatcher``; one that wants to watch a launch *before* the work
    passes a ``ManualDispatcher``.
    """
    app = _application()
    app.state.workspace_handle = handle_for(root)
    if dispatcher is not None:
        dispatcher.bind(app.state.workspace_handle)
        app.state.job_runner = dispatcher
    return app


def api_workspace(root: Path) -> str:
    """Initialise a workspace at ``root``, mint a token, close it. Returns the secret."""
    workspace = WorkspaceService.init(root)
    try:
        return TokenService(workspace).create(TOKEN_NAME).secret
    finally:
        workspace.close()


def api_client(root: Path, *, dispatcher: ManualDispatcher | None = None) -> TestClient:
    """A client for a fresh workspace at ``root``, authenticated on every request.

    Use it as a context manager: the lifespan is what closes the workspace and
    stops the dispatcher, and a `visionset.db-wal` left behind would outlive the
    test's ``tmp_path``.
    """
    secret = api_workspace(root)
    return TestClient(
        served_app(root, dispatcher=dispatcher), headers={"Authorization": f"Bearer {secret}"}
    )
