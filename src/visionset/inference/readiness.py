# usage: from visionset.inference import ready_connection
"""Whether a connection can run here, asked before anything is queued or recorded."""

from __future__ import annotations

from uuid import UUID

from visionset.inference._extra import require as require_local_inference
from visionset.inference.providers import not_set_up_message
from visionset.inference.runtime import admit
from visionset.inference.stub_provider import STUB_MODEL_ID
from visionset.inference.weights import with_families
from visionset.kernel.domain import ConnectionSetupState, ConnectionType, InferenceConnection
from visionset.kernel.errors import InferenceConnectionNotSetUp
from visionset.kernel.services import InferenceConnectionService, WorkspaceService


def ready_connection(workspace: WorkspaceService, connection_id: UUID) -> InferenceConnection:
    """The connection, once it is known to be set up here, whatever it answers.

    Raises:
        InferenceConnectionNotFound: no such connection.
        InferenceConnectionNotSetUp: its weights are not here, or its endpoint
            has not been asked what it answers.
        LocalInferenceUnavailable: a local connection on a machine without the
            optional runtime.
        UnsupportedPlatform: no inference runtime is published for this platform.
        UnsupportedRuntimeVersion: the installed versions are not a supported pair.
        BrokenRuntimeDependency: a runtime package is missing or will not import.
        InferenceSecurityRestricted: the installed runtime carries a model-loading advisory.
        InferenceDeviceUnavailable: a local connection whose device is not here.
    """
    connection = InferenceConnectionService(workspace).get(connection_id)
    (connection,) = with_families(workspace, [connection])
    if connection.connection_type is ConnectionType.LOCAL and connection.model_id != STUB_MODEL_ID:
        require_local_inference()
        admit(connection)
    if connection.setup_state is not ConnectionSetupState.READY or not connection.model_family:
        raise InferenceConnectionNotSetUp(not_set_up_message(connection))
    return connection
