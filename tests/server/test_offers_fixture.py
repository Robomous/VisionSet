"""The frontend's server-serialized offers fixture, regenerated from the real wire models.

Regenerate it with `uv run python tests/server/test_offers_fixture.py`.
"""

import importlib
import json
import tempfile
import uuid
from datetime import UTC, datetime
from pathlib import Path
from unittest import mock

from visionset.inference import runtime
from visionset.inference.registry import registered
from visionset.kernel.domain.inference import (
    ConnectionSetupState,
    ConnectionType,
    InferenceConnection,
    Precision,
)
from visionset.server.inference_models import ConnectionOut, ProviderOut

FIXTURE = Path(__file__).parents[2] / "frontend/ui-core/src/testing/serverOffers.fixture.json"
STAMP = datetime(2024, 3, 14, 9, tzinfo=UTC)


def build() -> str:
    profile = runtime.profile_of(
        system="Linux",
        machine="x86_64",
        python_version="3.12.4",
        implementation="CPython",
        versions={
            "torch": "2.10.0",
            "torchvision": "0.25.0",
            "transformers": "5.17.0",
            "accelerate": "1.0.0",
            "huggingface_hub": "1.0.0",
            "safetensors": "0.5.0",
            "numpy": "2.0.0",
        },
        devices=("cpu",),
    )
    drivers = registered().providers.values()
    # An empty cache of its own, so the committed fixture never records what the
    # machine that regenerated it happened to have downloaded.
    constants = importlib.import_module("huggingface_hub.constants")
    with (
        tempfile.TemporaryDirectory() as empty,
        mock.patch.object(constants, "HF_HUB_CACHE", str(Path(empty) / "hub")),
    ):
        providers = [ProviderOut.of(driver, profile) for driver in drivers]
    sam_revision = next(
        entry.model_revision
        for driver in drivers
        for entry in driver.curated
        if entry.model_id == "facebook/sam2.1-hiera-large"
    )

    def connection(
        number: int,
        name: str,
        model_id: str,
        family: str | None,
        state: ConnectionSetupState,
        revision: str,
    ) -> ConnectionOut:
        return ConnectionOut.of(
            InferenceConnection(
                id=uuid.UUID(int=number),
                name=name,
                connection_type=ConnectionType.LOCAL,
                model_id=model_id,
                model_revision=revision,
                device="cpu",
                precision=Precision.FP32,
                setup_state=state,
                model_family=family,
                created_at=STAMP,
                updated_at=STAMP,
            )
        )

    connections = [
        connection(
            1, "stub-ready", "acme/stub", "visionset_stub", ConnectionSetupState.READY, "r1"
        ),
        connection(
            2,
            "sam-unset",
            "facebook/sam2.1-hiera-large",
            None,
            ConnectionSetupState.NOT_SET_UP,
            sam_revision,
        ),
    ]
    payload = {
        "providers": [provider.model_dump(mode="json") for provider in providers],
        "connections": [one.model_dump(mode="json") for one in connections],
    }
    return json.dumps(payload, indent=2, sort_keys=True) + "\n"


def test_the_committed_offers_fixture_is_what_the_server_serializes() -> None:
    assert FIXTURE.read_text() == build(), (
        "regenerate with: uv run python tests/server/test_offers_fixture.py"
    )


if __name__ == "__main__":
    FIXTURE.write_text(build())
