"""Build the synthetic missing-object discovery fixture manifest, reproducibly.

A seeded generator lays out scenes of boxes and polygons on a 640x480 canvas: dense crowds,
sparse scenes, small objects and occluded pairs, with ignored and negative regions in some.
Adaptive scenes may feed example banks; held-out scenes are complete and carry no
unverified reference. The manifest is values only: no image is written, and an image's
content hash is the SHA-256 of its canonical scene description, so the same seed gives the
same manifest byte for byte. The manifest is checked for isolation before it is written.

Usage:
    uv run python scripts/build_discovery_fixture.py --out fixture.json
    uv run python scripts/build_discovery_fixture.py --seed 7 --adaptive 8 --held-out 8
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
from pathlib import Path
from typing import Final
from uuid import UUID

from visionset.kernel.domain.discovery_fixtures import (
    DiscoveryFixture,
    FixtureImage,
    FixtureReference,
    FixtureRegion,
    Partition,
    Provenance,
    Scenario,
    Verification,
)
from visionset.kernel.domain.geometry import BboxGeometry, PolygonGeometry
from visionset.kernel.domain.schema import GeometryType

FIXTURE_ID: Final = "discovery-synthetic"
SEED: Final = 1908
WIDTH: Final = 640
HEIGHT: Final = 480
CELL: Final = 80
CLASSES: Final = ("car", "person", "van")
VERIFIER: Final = "construction-and-recount"
KINDS: Final = (Scenario.DENSE, Scenario.SPARSE, Scenario.SMALL, Scenario.OCCLUDED)


def _cells() -> list[tuple[int, int]]:
    return [(x, y) for x in range(0, WIDTH, CELL) for y in range(0, HEIGHT, CELL)]


def _box(x: float, y: float, width: float, height: float) -> BboxGeometry:
    return BboxGeometry(x=x, y=y, width=width, height=height)


def _reference(
    rng: random.Random, index: int, box: BboxGeometry, verification: Verification, polygon: bool
) -> FixtureReference:
    geometry = None
    if polygon:
        x, y, w, h = box.x, box.y, box.width, box.height
        geometry = PolygonGeometry(
            points=[(x + w / 2, y), (x + w, y + h / 2), (x + w / 2, y + h), (x, y + h / 2)]
        )
    return FixtureReference(
        id=f"o{index}",
        label_class=rng.choice(CLASSES),
        kind=GeometryType.POLYGON if polygon else GeometryType.BBOX,
        bbox=box,
        geometry=geometry,
        verification=verification,
        verified_by=VERIFIER if verification is Verification.VERIFIED else None,
    )


def _scene(
    rng: random.Random, scenario: Scenario, partition: Partition
) -> tuple[list[FixtureReference], list[FixtureRegion], list[FixtureRegion]]:
    cells = _cells()
    rng.shuffle(cells)
    boxes: list[BboxGeometry] = []
    ambiguous_last = False
    if scenario is Scenario.DENSE:
        for x, y in cells[:14]:
            boxes.append(_box(x + 10, y + 10, rng.uniform(40, 60), rng.uniform(40, 60)))
    elif scenario is Scenario.SPARSE:
        for x, y in cells[: rng.randint(1, 2)]:
            boxes.append(_box(x + 10, y + 10, rng.uniform(50, 60), rng.uniform(50, 60)))
    elif scenario is Scenario.SMALL:
        for x, y in cells[:5]:
            boxes.append(_box(x + 20, y + 20, rng.uniform(10, 16), rng.uniform(10, 16)))
    else:
        for x, y in cells[:3]:
            front = _box(x + 10, y + 10, 50, 50)
            boxes += [front, _box(x + 30, y + 15, 40, 45)]
        ambiguous_last = True
    used = len(boxes) if scenario is not Scenario.OCCLUDED else 3
    spare = cells[used + 1 :] if scenario is not Scenario.DENSE else []
    ignored = [FixtureRegion(bbox=_box(spare[0][0], spare[0][1], CELL, CELL))] if spare else []
    negatives = (
        [FixtureRegion(bbox=_box(spare[1][0], spare[1][1], CELL, CELL), label_class="person")]
        if len(spare) > 1
        else []
    )
    references = []
    for index, box in enumerate(boxes):
        hidden = ambiguous_last and index % 2 == 1
        if hidden:
            state = Verification.AMBIGUOUS
        elif partition is Partition.ADAPTIVE and index % 5 == 4:
            state = Verification.UNVERIFIED
        else:
            state = Verification.VERIFIED
        references.append(_reference(rng, index, box, state, polygon=index % 4 == 3))
    return references, ignored, negatives


def _image(
    rng: random.Random, seed: int, partition: Partition, index: int, scenario: Scenario
) -> FixtureImage:
    references, ignored, negatives = _scene(rng, scenario, partition)
    name = f"{partition.value}-{index:02d}-{scenario.value}"
    description = json.dumps(
        {
            "seed": seed,
            "name": name,
            "references": [one.model_dump(mode="json") for one in references],
        },
        sort_keys=True,
    )
    unverified = any(one.verification is Verification.UNVERIFIED for one in references)
    return FixtureImage(
        name=name,
        group=name,
        source_id=UUID(int=rng.getrandbits(128), version=4),
        content_hash=hashlib.sha256(description.encode()).hexdigest(),
        width=WIDTH,
        height=HEIGHT,
        partition=partition,
        scenarios=(scenario,),
        complete=not unverified,
        references=tuple(references),
        ignored=tuple(ignored),
        negatives=tuple(negatives),
    )


def build_fixture(seed: int = SEED, adaptive: int = 6, held_out: int = 8) -> DiscoveryFixture:
    rng = random.Random(seed)
    images = [
        _image(rng, seed, partition, index, KINDS[index % len(KINDS)])
        for partition, count in ((Partition.ADAPTIVE, adaptive), (Partition.HELD_OUT, held_out))
        for index in range(count)
    ]
    provenance = Provenance(
        origin="synthetic",
        licence="CC0-1.0",
        description="Seeded boxes and polygons on a blank canvas; no external data.",
        seed=seed,
    )
    counts = DiscoveryFixture.model_construct(images=tuple(images)).counts()
    fixture = DiscoveryFixture(
        id=FIXTURE_ID, provenance=provenance, images=tuple(images), denominators=counts
    )
    fixture.assert_isolated()
    return fixture


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--adaptive", type=int, default=6)
    parser.add_argument("--held-out", type=int, default=8)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    text = build_fixture(args.seed, args.adaptive, args.held_out).model_dump_json(indent=2) + "\n"
    if args.out is None:
        sys.stdout.write(text)
    else:
        args.out.write_text(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
