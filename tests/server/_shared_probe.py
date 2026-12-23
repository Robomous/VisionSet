"""One probe application per process, handed out as if freshly built.

Building one re-analyses every route, which costs far more than the requests
most authentication tests make. A test that needs two applications at once, or
one that has never served anything, calls ``probe_app`` itself.
"""

from functools import lru_cache
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from starlette.datastructures import State
from tests.server._probe import handle_for, probe_app

from visionset.server.dependencies import DispatcherHandle, WorkspaceHandle


@lru_cache(maxsize=1)
def _built() -> tuple[FastAPI, dict[str, Any]]:
    app = probe_app()
    return app, dict(app.state._state)


def shared_probe(root: Path | None = None) -> FastAPI:
    """The probe application with nothing left over, serving ``root`` when given one."""
    app, built = _built()
    app.state = State(dict(built))
    app.state.workspace_handle = WorkspaceHandle() if root is None else handle_for(root)
    app.state.job_runner = DispatcherHandle(WorkspaceHandle())
    app.dependency_overrides.clear()
    return app
