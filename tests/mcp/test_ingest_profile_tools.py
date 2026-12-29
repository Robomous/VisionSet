"""How the profile tools refuse; the figures are the kernel's."""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

import pytest
from tests.mcp._flow import call, error

from visionset.kernel.services import WorkspaceService


@pytest.mark.parametrize(
    ("tool", "arguments"),
    [
        ("list_ingest_inputs", {"attempt_id": str(uuid4()), "limit": 201}),
        ("get_batch_profile", {"batch_id": str(uuid4()), "max_samples": 0}),
    ],
)
def test_a_parameter_out_of_bounds_is_refused_as_validation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, tool: str, arguments: dict[str, object]
) -> None:
    WorkspaceService.init(tmp_path).close()
    monkeypatch.setenv("VISIONSET_WORKSPACE", str(tmp_path))

    assert error(call(tool, **arguments))["code"] == "VALIDATION_ERROR"
