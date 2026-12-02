# usage: from visionset.mcp import workspaces
"""Creating the workspace this server is pointed at, when there is none yet.

``visionset mcp`` starts without a workspace so that a client never records a failed
connection it cannot retry; this is the way out of that state, and the only way a tool
makes one. It takes no path: the server has no workspace parameter by design, so it
creates the one the server resolves (``VISIONSET_WORKSPACE``, or the project directory)
and every later call finds it there with no restart.
"""

from __future__ import annotations

from typing import Annotated

from pydantic import Field

from visionset import wire
from visionset.kernel.services import WorkspaceService, resolve_workspace_root
from visionset.wire import shapes


def init_workspace(
    name: Annotated[
        str | None,
        Field(description="The workspace's name. Defaults to its directory's own name."),
    ] = None,
) -> shapes.InitializedWorkspace:
    """Create the VisionSet workspace this server is pointed at, when it has none.

    Use it when a tool answers `NOT_A_WORKSPACE`. It creates the workspace at the place that
    error names and returns its `path`; the other tools work on the next call, with no
    restart. The place must be missing or empty: a directory that holds anything is refused
    with `WORKSPACE_NOT_EMPTY`, and one that already is a workspace with
    `WORKSPACE_ALREADY_EXISTS`. Then the person sets `VISIONSET_WORKSPACE` to a new or empty
    directory, or runs `visionset init <directory>`, and restarts the server.
    """
    workspace = WorkspaceService.init(resolve_workspace_root(), name=name)
    try:
        return wire.initialized_workspace(str(workspace.root), workspace.workspace.name)
    finally:
        workspace.close()
