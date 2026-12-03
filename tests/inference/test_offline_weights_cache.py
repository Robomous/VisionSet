# usage: uv run pytest tests/inference/test_offline_weights_cache.py
"""A ready connection whose weights are gone from the cache fails with a sentence
a person can act on, and heals when the weights come back."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import Any
from uuid import uuid4

import pytest
from tests.fixtures.local_inference import require_local_inference
from tests.inference.stubs import PNG, StubTorch

from visionset.inference import sam_provider, transformers_provider
from visionset.inference.sam_provider import LocalSamProvider
from visionset.inference.transformers_provider import LocalTransformersProvider
from visionset.kernel.domain import (
    PointPrompt,
    PredictionRequest,
    PredictionTarget,
    TextPrompt,
)
from visionset.kernel.errors import VisionSetError

TOKEN = "hf_s3cret-token-4471"

OFFLINE_MISS = (
    "We couldn't connect to 'https://huggingface.co' to load the files, and couldn't find them "
    "in the cached files.\nCheck your internet connection or see how to run the library in "
    "offline mode at 'https://huggingface.co/docs/transformers/installation#offline-mode'."
)


class _Cache:
    """A ``transformers`` whose every class reads one cache, empty until ``fill``."""

    def __init__(self) -> None:
        self.filled = False
        self.options: list[dict[str, Any]] = []
        self.failure: OSError = OSError(f"{OFFLINE_MISS} Authorization: Bearer {TOKEN}")

    def fill(self) -> None:
        self.filled = True

    def __getattr__(self, name: str) -> Any:
        cache = self

        class _Class:
            @staticmethod
            def from_pretrained(model_id: str, **options: Any) -> Any:
                cache.options.append(options)
                if not cache.filled:
                    raise cache.failure
                return _Loaded()

        return _Class


class _Loaded:
    def to(self, _device: str) -> _Loaded:
        return self

    def eval(self) -> _Loaded:
        return self


def _sam() -> LocalSamProvider:
    return LocalSamProvider(
        "some/segmenter",
        "abc123",
        family="sam2",
        device="cpu",
        precision=None,
        connection_name="offline-sam",
    )


def _dino() -> LocalTransformersProvider:
    return LocalTransformersProvider(
        "some/detector",
        "abc123",
        device="cpu",
        precision=None,
        connection_name="offline-dino",
    )


def _ask(provider: LocalSamProvider | LocalTransformersProvider) -> None:
    target = PredictionTarget(asset_id=uuid4(), content=PNG, media_type="image/png")
    if isinstance(provider, LocalSamProvider):
        list(
            provider.segment(
                PredictionRequest(targets=(target,), prompt=PointPrompt(positive=((0.0, 0.0),)))
            )
        )
    else:
        list(
            provider.predict(
                PredictionRequest(targets=(target,), prompt=TextPrompt(phrases=("cat",)))
            )
        )


CASES: list[tuple[str, Any, Callable[[], Any]]] = [
    ("sam", sam_provider, _sam),
    ("grounding-dino", transformers_provider, _dino),
]


@pytest.fixture()
def cache(monkeypatch: pytest.MonkeyPatch) -> Iterator[_Cache]:
    monkeypatch.setenv("HF_TOKEN", TOKEN)
    yield _Cache()


@pytest.mark.parametrize(("name", "module", "make"), CASES, ids=[c[0] for c in CASES])
def test_an_empty_cache_is_one_actionable_sentence_with_no_credential(
    name: str,
    module: Any,
    make: Callable[[], Any],
    cache: _Cache,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    require_local_inference()
    monkeypatch.setattr(module, "imported", lambda lib: StubTorch() if lib == "torch" else cache)
    with pytest.raises(VisionSetError) as refused:
        _ask(make())
    message = str(refused.value)
    assert "download_weights" in message
    assert TOKEN not in message
    assert all(options["local_files_only"] is True for options in cache.options)


@pytest.mark.parametrize(("name", "module", "make"), CASES, ids=[c[0] for c in CASES])
def test_the_same_provider_loads_once_the_weights_arrive(
    name: str,
    module: Any,
    make: Callable[[], Any],
    cache: _Cache,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    require_local_inference()
    monkeypatch.setattr(module, "imported", lambda lib: StubTorch() if lib == "torch" else cache)
    provider = make()
    with pytest.raises(VisionSetError):
        provider._ready()
    cache.fill()
    assert provider._ready()[1] is not None


@pytest.mark.parametrize(("name", "module", "make"), CASES, ids=[c[0] for c in CASES])
def test_a_permission_error_is_not_relabelled_as_a_missing_download(
    name: str,
    module: Any,
    make: Callable[[], Any],
    cache: _Cache,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    require_local_inference()
    monkeypatch.setattr(module, "imported", lambda lib: StubTorch() if lib == "torch" else cache)
    cache.failure = PermissionError(13, "Permission denied")
    with pytest.raises(PermissionError):
        _ask(make())


@pytest.mark.parametrize(("name", "module", "make"), CASES, ids=[c[0] for c in CASES])
def test_the_operating_systems_reason_is_kept_when_there_is_one(
    name: str,
    module: Any,
    make: Callable[[], Any],
    cache: _Cache,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    require_local_inference()
    monkeypatch.setattr(module, "imported", lambda lib: StubTorch() if lib == "torch" else cache)
    cache.failure = FileNotFoundError(2, "No such file or directory")
    with pytest.raises(VisionSetError) as refused:
        _ask(make())
    assert "No such file or directory" in str(refused.value)
    assert "download_weights" in str(refused.value)
