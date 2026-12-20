"""Export kernel-produced payloads to tests/fixtures/wire_*.json.

Three committed artifacts, one mechanism: the kernel's own answer written as bytes
so a gate that installs no Python can hold a hand-written transcription against
it. `wire_annotations.json` is how the TypeScript annotator proves its mirror of
the wire contract still matches this one; `wire_capabilities.json` is how
`tests/scripts/wire_rosters.test.mjs` proves the two test doubles of
`allowed_actions` still say what `kernel/domain/capabilities.py` says — holding
them only against each other let a member they both lacked pass;
`wire_rle.json` is how the annotator's mask codec proves it writes the kernel's
canonical counts byte for byte.

The annotator cannot read the Python models, and `frontend/annotator` must not
depend on `@visionset/ui-core` at all: the annotator is headless and
transport-free — "no HTTP, no fetching" — and `@visionset/ui-core` is the domain
UI layer, which reaches data through a client its host supplies. Depending on it
to reach a contract would trade the annotator's independence for a type. So the
contract travels as bytes, the way `openapi.json` already does.

Two gates, sharing no toolchain, exactly like the spec and its client:
`tests/server/test_wire_fixtures.py` keeps this file matching the application;
`frontend/annotator/src/core/wire.test.ts` keeps the TypeScript matching this
file. The frontend CI job installs no Python and reads only what is committed.

It carries **the three inputs an annotator document is built from** — an asset, a
schema and the annotations on that asset — rather than annotations alone, because
the document takes a schema as typed input and a hand-written TypeScript schema
fixture would be the second spelling this whole arrangement exists to prevent.
The filename stays `wire_annotations.json`: renaming a committed artifact for
tidiness would churn three paths for nothing.

`wire_pose.json` carries simulated pose labels and proposals for the browser
suites; `build_pose_fixture` says how to seed a real server with them.

`wire_sequences.json` carries the REST exchanges of the sequence parity scenarios
that the editor's propagation hooks replay; `tests/surfaces/_editor_fixture.py`
says how they are recorded.

Usage: uv run python scripts/export_wire_fixtures.py
"""

from __future__ import annotations

import json
import sys
from collections.abc import Callable, Iterable
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any, get_args
from uuid import NAMESPACE_URL, UUID, uuid5

REPO_ROOT = Path(__file__).resolve().parent.parent

# The samples live in `tests/` and stay there — they are test fixtures, not part
# of the distribution — so reaching them from a script needs the repo root on the
# path. Under pytest `pythonpath = ["."]` has already put it there.
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tests.fixtures import pose  # noqa: E402
from tests.fixtures.samples import (  # noqa: E402
    ANNOTATION,
    ASSET,
    GEOMETRIES,
    KEYPOINT_CLASS,
    POLYLINE_WITH_VISIBILITY,
    SCHEMA_VERSION,
    TEXT_CLASS,
)

from visionset.inference.prelabel import (  # noqa: E402
    OutputSelection,
    plan_for,
    resolve_offers,
)
from visionset.inference.proposals import ProposalSet  # noqa: E402
from visionset.kernel.domain import (  # noqa: E402
    IMPLEMENTED_GEOMETRIES,
    Annotation,
    AnnotationJobState,
    AnnotationSchema,
    AssetProgress,
    Attribute,
    BatchState,
    Calibration,
    CameraIntrinsics,
    GeometryType,
    InferenceProvenance,
    KeypointsGeometry,
    LabelClass,
    ModelCapability,
    PlumbBobDistortion,
    Proposal,
    ProposalOrigin,
    SchemaProvenance,
    SensorExtrinsics,
    ServedCapability,
    ServedFamily,
    Task,
    asset_actions,
    asset_withheld,
    batch_actions,
    job_actions,
    proposal_id,
)
from visionset.kernel.domain.rle import (  # noqa: E402
    MAX_MASK_COUNTS_LENGTH,
    MAX_MASK_PIXELS,
    MAX_MASK_SIDE,
    MaskEncodingError,
    decode_counts,
    encode_counts,
    runs_from_bitmap,
)
from visionset.kernel.error_codes import ERROR_CODES  # noqa: E402
from visionset.server.models import (  # noqa: E402
    AnnotationCreate,
    AnnotationOut,
    AssetOut,
    CalibrationOut,
    SchemaVersionOut,
    geometry_of,
)
from visionset.server.proposal_models import ProposalSetOut  # noqa: E402

OUTPUT_PATH = "tests/fixtures/wire_annotations.json"
CAPABILITIES_PATH = "tests/fixtures/wire_capabilities.json"

# `Annotation.id` defaults to `uuid4()` and `samples.ASSET.id` is one too, so
# reusing them verbatim would make this file different on every run and the
# drift gate would fail for a reason nobody chose. Derived rather than typed out,
# so "these are fixed deliberately" is structural.
_ASSET_ID = uuid5(NAMESPACE_URL, "visionset/wire-fixture/asset")
_PROJECT_ID = uuid5(NAMESPACE_URL, "visionset/wire-fixture/project")
_SOURCE_ID = uuid5(NAMESPACE_URL, "visionset/wire-fixture/source")


def _annotation_id(name: str) -> UUID:
    return uuid5(NAMESPACE_URL, f"visionset/wire-fixture/annotation/{name}")


def _schema() -> AnnotationSchema:
    """One class per carryable geometry, and every optional field in both states.

    ``samples.SCHEMA_VERSION``'s single class is fully populated — a colour and a
    ``select`` attribute carrying options and a default — so it proves the
    populated half. The other two exist for the empty half: a mirror where
    ``color`` is never null and ``attributes`` is never empty leaves those
    branches unparsed, which is the same gap the "bare" annotation below closes.

    One class per geometry is not decoration either: an annotator picks a class
    and gets a geometry, so each tool needs one to draw with.

    ``description``, ``created_at`` and ``provenance`` are populated rather than
    left null for the reason the classes are: a fixture carrying ``null`` in a
    nullable field proves the mirror can parse ``null`` and nothing else. The null
    half is covered by ``wire.test.ts``, which is where a hand-written payload
    belongs. The moment is a fixed literal, never ``now()`` — this file is
    committed and diffed, so a clock in it would make every regeneration a change.
    """
    populated = SCHEMA_VERSION.classes[0]
    # Two geometries, so the mirror's parser is exercised on a real set rather
    # than on a list that happens to hold one — a reader dropping everything
    # after the first element would pass against a singleton everywhere.
    assert populated.geometries == (GeometryType.BBOX, GeometryType.POLYGON), (
        "the sample class is the multi-geometry one"
    )
    return AnnotationSchema(
        project_id=_PROJECT_ID,
        version=SCHEMA_VERSION.version,
        description="the fixture's contract: one class per carryable geometry",
        created_at=datetime(2026, 8, 2, 12, 34, 56, 789012, tzinfo=UTC),
        provenance=SchemaProvenance.CURATED,
        classes=(
            populated,
            # No colour, no attributes. A renderer must choose its own colour for
            # this one, and the parser must accept the keys being absent.
            LabelClass(name="lane", geometries=(GeometryType.POLYGON,)),
            # A geometry a class can declare with no drawing tool behind it is a
            # fact about the annotator rather than about the wire — so it appears
            # here exactly like the other three.
            LabelClass(name="centerline", geometries=(GeometryType.POLYLINE,), color="#eb5a47"),
            # Carried and never edited: the annotator loads these and saves them untouched.
            LabelClass(name="lane_3d", geometries=(GeometryType.POLYLINE_3D,)),
            LabelClass(name="car_3d", geometries=(GeometryType.CUBOID_3D,)),
            LabelClass(name="ship", geometries=(GeometryType.OBB,), color="#2f7fd1"),
            LabelClass(name="road", geometries=(GeometryType.MASK,), color="#8c6bd1"),
            # The one class carrying a keypoint spec; every other class's is null.
            KEYPOINT_CLASS,
            # The one class carrying a text designation; every other class's is null.
            TEXT_CLASS,
            # An attribute with every optional at its default: not required, no
            # options, no default. `select` is the only kind that may carry
            # options, so this is the other side of `populated`'s attribute.
            LabelClass(
                name="weather",
                geometries=(GeometryType.CLASSIFICATION_TAG,),
                color="#00ff00",
                attributes=(Attribute(name="note", kind="string"),),
            ),
        ),
    )


_CALIBRATION = Calibration(
    intrinsics=CameraIntrinsics(fx=1000.0, fy=950.0, cx=640.0, cy=360.0, width=1280, height=720),
    extrinsics=SensorExtrinsics(
        rotation=((0.0, 0.0, 1.0), (-1.0, 0.0, 0.0), (0.0, -1.0, 0.0)),
        translation=(1.5, 0.0, 1.6),
    ),
    distortion=PlumbBobDistortion(k1=-0.28, k2=0.09, p1=0.001, p2=-0.0015, k3=-0.012),
)


def build_fixture() -> dict[str, Any]:
    """The payload, as a pure function of the models. Imported by the gate."""
    annotations = [
        # One per implemented geometry: nine components on the wire, and a
        # mirror that dropped `points` would still round-trip through the bbox.
        Annotation(
            id=_annotation_id(geometry.type.value),
            asset_id=_ASSET_ID,
            label_class=ANNOTATION.label_class,
            schema_version=ANNOTATION.schema_version,
            geometry=geometry,
            attributes=dict(ANNOTATION.attributes),
            provenance=ANNOTATION.provenance,
            model_ref=ANNOTATION.model_ref,
            confidence=ANNOTATION.confidence,
            inference=InferenceProvenance(
                model_id="yolo-v8n",
                model_revision="1",
                task=Task.DETECT if geometry.type is GeometryType.BBOX else None,
                prompt=ModelCapability.CLASS_LIST,
                runtime="http",
            ),
        )
        for geometry in GEOMETRIES
    ]
    # And one with every nullable field null and no attributes, so the mirror's
    # `string | null` and its empty-object case are both exercised. A fixture
    # where nothing is ever null leaves half of each optional field unproven.
    annotations.append(
        Annotation(
            id=_annotation_id("bare"),
            asset_id=_ASSET_ID,
            label_class=ANNOTATION.label_class,
            schema_version=1,
            geometry=GEOMETRIES[0],
            attributes={},
            provenance="human",
            model_ref=None,
            confidence=None,
        )
    )
    # And a polyline carrying per-vertex visibility beside the one above that
    # omits it, so a mirror has to accept the key present and absent both.
    annotations.append(
        Annotation(
            id=_annotation_id("polyline-visibility"),
            asset_id=_ASSET_ID,
            label_class=ANNOTATION.label_class,
            schema_version=1,
            geometry=POLYLINE_WITH_VISIBILITY,
            attributes={},
            provenance="human",
            model_ref=None,
            confidence=None,
        )
    )
    # `samples.ASSET` carries three `uuid4()`s, so they are pinned to derived ones
    # for the reason `_ASSET_ID` exists. Everything else — the dimensions the
    # annotator needs, the format, the frame provenance — is the sample's.
    asset = ASSET.model_copy(
        update={"id": _ASSET_ID, "project_id": _PROJECT_ID, "source_id": _SOURCE_ID}
    )
    return {
        # Built through the server's wire models, not `visionset.wire`: the
        # annotator talks HTTP, and these are what `openapi.json` is generated
        # from, so this fixture and the generated client cannot disagree about a
        # field name.
        "annotations": [AnnotationOut.of(a).model_dump(mode="json") for a in annotations],
        "asset": AssetOut.of(asset).model_dump(mode="json"),
        "schema": SchemaVersionOut.of(_schema()).model_dump(mode="json"),
        # What the annotator projects a `polyline_3d` through, with a distortion so
        # the optional half of the mirror is exercised too.
        "calibration": CalibrationOut.of(_CALIBRATION).model_dump(mode="json"),
        # The four `Attribute.kind` values, read off the model rather than typed
        # out — the `geometry_types` bargain, so a fifth kind reaches the
        # annotator as a failing test instead of as a payload it cannot describe.
        "attribute_kinds": sorted(get_args(Attribute.model_fields["kind"].annotation)),
        "geometry_types": sorted(g.value for g in GeometryType),
        "implemented_geometry_types": sorted(g.value for g in IMPLEMENTED_GEOMETRIES),
    }


def build_capabilities() -> dict[str, dict[str, list[str]]]:
    """`allowed_actions` per state, as the two test doubles transcribe it.

    The doubles table the settled projection — a batch with every asset settled,
    a job inside an `in_annotation` batch with every asset settled, an asset
    inside an open job — and apply the
    other dimensions as code, so that is the projection exported.
    `ASSET_WITHHELD` is `asset_withheld` in that same open job, keyed
    `progress/CODE` and listing only what a writable asset withholds. Keyed by the
    names the rosters carry, so the gate matches roster to answer by name and a
    roster it cannot match is reported rather than skipped.
    """

    def names(actions: Iterable[StrEnum]) -> list[str]:
        return [action.value for action in actions]

    return {
        "BATCH_ACTIONS": {
            state.value: names(batch_actions(state, progress={})) for state in BatchState
        },
        "JOB_ACTIONS": {
            state.value: names(
                job_actions(state, batch_state=BatchState.IN_ANNOTATION, progress=[])
            )
            for state in AnnotationJobState
        },
        "ASSET_ACTIONS": {
            progress.value: names(
                asset_actions(
                    progress,
                    batch_state=BatchState.IN_ANNOTATION,
                    job_state=AnnotationJobState.IN_PROGRESS,
                )
            )
            for progress in AssetProgress
        },
        "ASSET_WITHHELD": {
            f"{progress.value}/{ERROR_CODES[refusal]}": names(actions)
            for progress in AssetProgress
            for refusal, actions in asset_withheld(
                progress,
                batch_state=BatchState.IN_ANNOTATION,
                job_state=AnnotationJobState.IN_PROGRESS,
            ).items()
        },
    }


RLE_PATH = "tests/fixtures/wire_rle.json"


def _rows(lit: Callable[[int, int], bool], height: int, width: int) -> list[str]:
    return ["".join("1" if lit(x, y) else "0" for x in range(width)) for y in range(height)]


def _lcg_bits(seed: int, count: int, threshold: int) -> list[bool]:
    state = seed
    out: list[bool] = []
    for _ in range(count):
        state = (state * 1103515245 + 12345) % (1 << 31)
        out.append((state >> 16) % 100 < threshold)
    return out


def build_rle_vectors() -> dict[str, Any]:
    """Masks with the kernel's canonical counts, and inputs its decoder refuses.

    `frontend/annotator/src/core/mask/rle.test.ts` holds the TypeScript codec
    byte for byte against these, so the two encoders cannot drift apart.
    """
    noise = _lcg_bits(1505, 23 * 31, 45)
    shapes: dict[str, tuple[int, int, Callable[[int, int], bool]]] = {
        "empty": (3, 4, lambda x, y: False),
        "full": (3, 4, lambda x, y: True),
        "top_left_pixel": (5, 6, lambda x, y: x == 0 and y == 0),
        "bottom_right_pixel": (5, 6, lambda x, y: x == 5 and y == 4),
        "hole": (5, 5, lambda x, y: 0 < x < 4 and 0 < y < 4 and not (x == 2 and y == 2)),
        "disconnected": (6, 8, lambda x, y: (x < 2 and y < 2) or (x > 5 and y > 3)),
        "one_row": (1, 9, lambda x, y: 2 <= x <= 5 or x == 8),
        "one_column": (9, 1, lambda x, y: y in (0, 3, 4, 8)),
        "checkerboard": (6, 7, lambda x, y: (x + y) % 2 == 0),
        "noise": (23, 31, lambda x, y: noise[y * 31 + x]),
        "large_rect": (70, 90, lambda x, y: 37 <= x < 81 and 11 <= y < 64),
    }
    masks = []
    for name, (height, width, lit) in shapes.items():
        bitmap = bytearray(1 if lit(x, y) else 0 for x in range(width) for y in range(height))
        runs = runs_from_bitmap(bitmap)
        masks.append(
            {
                "name": name,
                "height": height,
                "width": width,
                "rows": _rows(lit, height, width),
                "runs": list(runs),
                "counts": encode_counts(runs),
            }
        )
    non_canonical = []
    for raw, height, width in (([2, 0, 3, 1, 0, 0, 2], 2, 4), ([0, 0, 4, 2], 2, 3)):
        counts = encode_counts(raw)
        runs = decode_counts(counts, height, width)
        non_canonical.append(
            {
                "counts": counts,
                "height": height,
                "width": width,
                "runs": list(runs),
                "canonical": encode_counts(runs),
            }
        )
    refused = []
    for name, counts, height, width in (
        ("empty_string", "", 2, 2),
        ("character_out_of_range", "p", 2, 2),
        ("truncated_value", "P", 2, 2),
        ("too_few_pixels", encode_counts([1, 2]), 2, 2),
        ("too_many_pixels", encode_counts([3, 2]), 2, 2),
        ("negative_run", encode_counts([1, 1, 1, -1]), 2, 2),
        ("zero_height", "4", 0, 4),
        ("side_over_limit", "0", MAX_MASK_SIDE + 1, 1),
        ("pixels_over_limit", "0", 20_000, 20_000),
        ("too_many_groups", "Q" * 8 + "0", 2, 2),
    ):
        try:
            decode_counts(counts, height, width)
        except MaskEncodingError:
            refused.append({"name": name, "counts": counts, "height": height, "width": width})
        else:
            raise AssertionError(f"the kernel accepted the refusal vector {name}")
    return {
        "limits": {
            "max_side": MAX_MASK_SIDE,
            "max_pixels": MAX_MASK_PIXELS,
            "max_counts_length": MAX_MASK_COUNTS_LENGTH,
        },
        "masks": masks,
        "non_canonical": non_canonical,
        "refused": refused,
    }


POSE_PATH = "tests/fixtures/wire_pose.json"
POSE_ASSET_PLACEHOLDER = "<asset_id>"
_POSE_ASSET_ID = uuid5(NAMESPACE_URL, "visionset/wire-fixture/pose-asset")
_POSE_JOB_ID = uuid5(NAMESPACE_URL, "visionset/wire-fixture/pose-job")
_POSE_CONNECTION_ID = uuid5(NAMESPACE_URL, "visionset/wire-fixture/pose-connection")


def build_pose_fixture() -> dict[str, Any]:
    """SIMULATED pose labels and proposals for the browser suites, as the server answers them.

    No model produced any of it: ``tests.fixtures.pose`` draws the people by hand
    and the model reference names no real checkpoint. ``proposal_set`` is what
    ``POST /jobs/{job_id}/assets/{asset_id}/proposals`` answers, for a stubbed
    review; ``seed`` is request bodies a suite against a real server sends to
    build the same state: ``POST /projects/{project_id}/schema/versions`` with
    ``{"classes": seed.classes}``, then ``POST /jobs/{job_id}/annotations`` with
    ``seed.annotations`` once each ``<asset_id>`` is a real asset's id.
    """
    schema = AnnotationSchema(
        project_id=_PROJECT_ID,
        version=1,
        description="simulated pose fixture: a named 17-point person and a class with no spec",
        created_at=datetime(2026, 12, 4, 12, 0, 0, tzinfo=UTC),
        provenance=SchemaProvenance.CURATED,
        classes=(pose.PERSON, pose.LOOSE),
    )
    asset = ASSET.model_copy(
        update={
            "id": _POSE_ASSET_ID,
            "project_id": _PROJECT_ID,
            "source_id": _SOURCE_ID,
            "width": pose.WIDTH,
            "height": pose.HEIGHT,
        }
    )
    carried = KeypointsGeometry(
        points=[(40.0, 40.0), (60.0, 44.0), (52.0, 70.0), (30.0, 90.0), (70.0, 92.0)]
    )
    annotations = [
        Annotation(
            id=_annotation_id("pose-complete"),
            asset_id=_POSE_ASSET_ID,
            label_class=pose.PERSON.name,
            schema_version=1,
            geometry=pose.PEOPLE["complete"],
            provenance="human",
        ),
        Annotation(
            id=_annotation_id("pose-loose"),
            asset_id=_POSE_ASSET_ID,
            label_class=pose.LOOSE.name,
            schema_version=1,
            geometry=carried,
            provenance="import",
        ),
    ]
    poses = ServedFamily(
        offers=(
            ServedCapability(
                task=Task.POSE,
                prompt=ModelCapability.CLASS_LIST,
                produces=frozenset({GeometryType.KEYPOINTS}),
            ),
        )
    )
    plan = plan_for(
        schema, resolve_offers(poses, OutputSelection(), connection_name="simulated pose")
    )
    origin = ProposalOrigin(
        job_id=_POSE_JOB_ID,
        asset_id=_POSE_ASSET_ID,
        content_hash=asset.content_hash,
        schema_version=1,
        connection_id=_POSE_CONNECTION_ID,
        model_id=pose.SIMULATED_MODEL_ID,
        model_revision=pose.SIMULATED_MODEL_REVISION,
        model_ref=pose.SIMULATED_MODEL_REF,
        prompt=ModelCapability.CLASS_LIST,
        task=Task.POSE,
        runtime="simulated",
    )
    proposals = tuple(
        Proposal(
            id=proposal_id(
                origin,
                label_class=pose.PERSON.name,
                confidence=confidence,
                geometry=pose.PEOPLE[role],
                task=Task.POSE,
            ),
            label_class=pose.PERSON.name,
            confidence=confidence,
            geometry=pose.PEOPLE[role],
            task=Task.POSE,
            label=pose.PERSON.name,
        )
        for role, confidence in pose.PROPOSED.items()
    )
    seed = [
        AnnotationCreate(
            asset_id=_POSE_ASSET_ID,
            label_class=pose.PERSON.name,
            geometry=geometry_of(pose.PEOPLE[role]),
            provenance="human" if role not in pose.PROPOSED else "model",
            model_ref=pose.SIMULATED_MODEL_REF if role in pose.PROPOSED else None,
            confidence=pose.PROPOSED.get(role),
        ).model_dump(mode="json", exclude_none=True)
        for role in pose.PEOPLE
    ]
    for body in seed:
        body["asset_id"] = POSE_ASSET_PLACEHOLDER
    return {
        "simulated": (
            "Hand-drawn pose labels standing in for a model's output. No model produced "
            f"them, and {pose.SIMULATED_MODEL_REF} is not a checkpoint VisionSet offers."
        ),
        "asset": AssetOut.of(asset).model_dump(mode="json"),
        "schema": SchemaVersionOut.of(schema).model_dump(mode="json"),
        "annotations": [AnnotationOut.of(a).model_dump(mode="json") for a in annotations],
        "proposal_set": ProposalSetOut.of(
            ProposalSet(origin=origin, proposals=proposals, plan=plan)
        ).model_dump(mode="json"),
        "seed": {
            "classes": [one.model_dump(mode="json") for one in (pose.PERSON, pose.LOOSE)],
            "annotations": seed,
        },
    }


def build_sequence_exchanges() -> dict[str, Any]:
    # Imported here: it builds workspaces and the REST app, which the other builders never need.
    from tests.surfaces._editor_fixture import build

    return build()


SEQUENCES_PATH = "tests/fixtures/wire_sequences.json"

OUTPUTS: dict[str, Callable[[], Any]] = {
    OUTPUT_PATH: build_fixture,
    CAPABILITIES_PATH: build_capabilities,
    RLE_PATH: build_rle_vectors,
    POSE_PATH: build_pose_fixture,
    SEQUENCES_PATH: build_sequence_exchanges,
}


def main() -> None:
    for relative, build in OUTPUTS.items():
        out = REPO_ROOT / relative
        out.write_text(json.dumps(build(), indent=2, sort_keys=True) + "\n")
        print(f"wrote {out}")


if __name__ == "__main__":
    main()
