"""The model ports stay implementable somewhere other than here.

Each owes a dual test: every element of its shape
must hold for a runner in this process **and** for a service across a network.
Most of that is a design argument and lives in the port's docstring. One part of
it is mechanical, and this file is that part.

**Both ports, swept the same way.** `ModelProvider` answers in geometry and
`PointSegmenter` answers in masks, and the rule below is indifferent to which:
neither may name a filesystem, a device, or an array library. Parametrizing over
the module rather than writing the checks twice is what keeps a third port from
arriving unchecked — `PORTS` is the list, and adding to it is the whole of what a
new one owes this file.

**What the port imports is what a hosted adapter has to satisfy.** A signature
naming a `Path` says there is a filesystem in common; one naming a tensor says
there is an array library in common; one naming a `ProgressReporter` or a
`JobQueue` says the caller is organised a particular way. None of those survives
a network. So the rule is narrow and checkable: the port module may import the
kernel's own domain, and the standard library, and nothing else.

Read by parsing rather than by grepping. A previous test in this area matched its
own docstring — the word it was searching for was in the prose above the code —
and the lesson is that "does this module import X" is a question about the import
statements and not about the text.
"""

from __future__ import annotations

import ast
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import get_type_hints

import pytest

from visionset.kernel.domain import (
    AssetDepthEstimate,
    AssetPoses,
    AssetPrediction,
    AssetRecognition,
    AssetSegmentation,
    OccurrencePrediction,
    PredictionRequest,
    SequenceRequest,
)
from visionset.kernel.ports import (
    depth_estimator,
    keypoint_estimator,
    model_provider,
    point_segmenter,
    sequence_segmenter,
    text_recognizer,
)

PORTS = {
    "model_provider": Path(model_provider.__file__),
    "point_segmenter": Path(point_segmenter.__file__),
    "keypoint_estimator": Path(keypoint_estimator.__file__),
    "depth_estimator": Path(depth_estimator.__file__),
    "text_recognizer": Path(text_recognizer.__file__),
    "sequence_segmenter": Path(sequence_segmenter.__file__),
}
"""Every port a model is asked through. A new one is added here, not exempted."""

ALLOWED_PREFIX = "visionset.kernel.domain"
"""The one first-party package the port may name.

Not `visionset.kernel` at large: importing another *port* would be the coupling
this file exists to prevent — it is how a progress channel or a queue would get
into a signature — and importing a service would invert the direction the whole
architecture runs in.
"""


def imported_modules(source: Path) -> set[str]:
    """Every module name this file imports, from its syntax tree.

    `ast.Import` and `ast.ImportFrom` both, and `ast.walk` rather than a scan of
    the top level, so an import tucked inside a function is seen too.
    """
    tree = ast.parse(source.read_text(encoding="utf-8"))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
    return names


@pytest.mark.parametrize("port", list(PORTS.values()), ids=list(PORTS))
def test_the_port_imports_only_the_domain_and_the_standard_library(port: Path) -> None:
    outside = {
        name
        for name in imported_modules(port)
        if name.split(".")[0] not in sys.stdlib_module_names and not name.startswith(ALLOWED_PREFIX)
    }
    assert outside == set()


@pytest.mark.parametrize("port", list(PORTS.values()), ids=list(PORTS))
def test_the_port_names_no_filesystem_device_or_process_type(port: Path) -> None:
    """The three things a hosted adapter cannot have in common with this machine.

    A `Path` in a signature is a claim about a shared filesystem, and it is the
    claim the previous placeholder's `predict(asset, schema)` made implicitly by
    handing over an `Asset` and letting the provider find the bytes. The current
    shape carries the bytes instead, which is what makes the same call work in
    both places.
    """
    banned = {"pathlib", "os", "subprocess", "multiprocessing", "socket", "tempfile"}
    assert imported_modules(port) & banned == set()


@pytest.mark.parametrize("port", list(PORTS.values()), ids=list(PORTS))
@pytest.mark.parametrize("library", ["torch", "transformers", "numpy", "accelerate", "PIL"])
def test_the_port_names_no_array_or_model_library(library: str, port: Path) -> None:
    """Machine-enforced by import-linter for the whole kernel, and asserted here
    at the modules where a signature could smuggle one in as a type.

    It is the live risk for `PointSegmenter` in particular: a mask is what an
    array library is *for*, so the temptation to type one as a tensor is real and
    would end the port's implementability across a network in one line.
    """
    assert not any(name.split(".")[0] == library for name in imported_modules(port))


def test_the_protocol_takes_a_request_and_yields_answers() -> None:
    """The two shapes that make the port implementable remotely, asserted on the
    annotations.

    Per-batch rather than per-asset, so a hosted provider pays one round trip for
    a chunk instead of one per image; an iterator rather than a materialised
    sequence, so a slow provider has somewhere to be and a caller has somewhere
    to report progress from. A prose docstring can drift from either; this
    cannot.
    """
    signature = get_type_hints(model_provider.ModelProvider.predict)
    assert signature["request"] is PredictionRequest
    assert signature["return"] == Iterator[AssetPrediction]


def test_the_segmenter_takes_the_same_request_and_yields_masks() -> None:
    """The same two shapes, and the one difference that is the point of the port.

    It shares `PredictionRequest`, because a segmenter is asked in the same terms
    as anything else — targets, a prompt, a confidence floor — and what changes is
    only what comes back. `AssetSegmentation` carries pixels, so no choice about
    turning them into a shape can be made behind this line.
    """
    signature = get_type_hints(point_segmenter.PointSegmenter.segment)
    assert signature["request"] is PredictionRequest
    assert signature["return"] == Iterator[AssetSegmentation]


def test_the_estimator_takes_the_same_request_and_yields_poses() -> None:
    """Joints and the model's own scores come back, never a schema's keypoints."""
    signature = get_type_hints(keypoint_estimator.KeypointEstimator.estimate)
    assert signature["request"] is PredictionRequest
    assert signature["return"] == Iterator[AssetPoses]


def test_the_depth_estimator_takes_the_same_request_and_yields_rasters() -> None:
    """Metres on the image's grid come back, never an annotation."""
    signature = get_type_hints(depth_estimator.DepthEstimator.estimate_depth)
    assert signature["request"] is PredictionRequest
    assert signature["return"] == Iterator[AssetDepthEstimate]


def test_the_text_recognizer_takes_the_same_request_and_yields_texts_with_their_regions() -> None:
    """Regions come back each with its transcription, never an annotation."""
    signature = get_type_hints(text_recognizer.TextRecognizer.recognize)
    assert signature["request"] is PredictionRequest
    assert signature["return"] == Iterator[AssetRecognition]


def test_the_sequence_segmenter_opens_a_session_that_yields_one_answer_per_frame() -> None:
    """A whole ordered run is the request, and answers stream rather than arrive as a list."""
    opened = get_type_hints(sequence_segmenter.SequenceSegmenter.open_session)
    assert opened["request"] is SequenceRequest
    assert opened["return"] is sequence_segmenter.SequenceSession
    propagated = get_type_hints(sequence_segmenter.SequenceSession.propagate)
    assert propagated["return"] == Iterator[OccurrencePrediction]
    assert getattr(sequence_segmenter.SequenceSession, "_is_runtime_protocol", False)


@pytest.mark.parametrize(
    "protocol",
    [
        model_provider.ModelProvider,
        point_segmenter.PointSegmenter,
        keypoint_estimator.KeypointEstimator,
        depth_estimator.DepthEstimator,
        text_recognizer.TextRecognizer,
        sequence_segmenter.SequenceSegmenter,
    ],
    ids=list(PORTS),
)
def test_the_protocol_is_runtime_checkable(protocol: type) -> None:
    """So the composition root's product can be asserted against it on an
    instance — the check `formats/registry.py` already relies on."""
    assert getattr(protocol, "_is_runtime_protocol", False)
