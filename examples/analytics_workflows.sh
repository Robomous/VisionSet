#!/usr/bin/env bash
# The five analytics workflows from a shell: the same questions, dataset and numbers as
# analytics_workflows.ipynb, asked through `visionset` with --json.
#
#     uv run bash examples/analytics_workflows.sh [DESTINATION]
#
# `uv run bash` puts the virtualenv's `bin/` on PATH, so `visionset` and `python3` are the same
# installation. No jq: python3 reads the JSON and compares it with the numbers that
# analytics_fixture.py states. Every answer stays in DESTINATION/answers.

set -euo pipefail

HERE=$(cd "$(dirname "$0")" && pwd)
DEST=${1:-"$HERE/workspace-data/analytics-workflows-cli"}
NAMED=${1:+yes}

say() { printf '\n=== %s\n' "$*"; }

# Only ever removes a directory this script made, and only when it was not
# named on the command line.
if [[ -z "${NAMED:-}" && -e "$DEST" ]]; then
  if [[ -f "$DEST/ws/visionset.db" ]]; then
    rm -rf "$DEST"
  else
    echo "$DEST exists and is not a workspace this example made; refusing to clear it" >&2
    exit 1
  fi
fi

say "0. a small dataset, its images drawn now, and one published release"
VISIONSET_WORKSPACE=$(python3 "$HERE/analytics_fixture.py" "$DEST")
export VISIONSET_WORKSPACE
DEST=$(dirname "$VISIONSET_WORKSPACE")
A="$DEST/answers"
mkdir -p "$A"
PROJECT=street-scenes
TAG=v1.0

# Runs the Python on stdin with `answer(name)` and the fixture's numbers at hand.
check() {
  python3 -c '
import json
import sys
from pathlib import Path

sys.path.insert(0, sys.argv[1])
import analytics_fixture as fixture

dest = Path(sys.argv[2])


def answer(name):
    return json.loads((dest / "answers" / f"{name}.json").read_text(encoding="utf-8"))


def values(result):
    return {bucket["key"]: bucket["value"] for bucket in result["buckets"]}


exec(compile(sys.stdin.read(), "check", "exec"))
' "$HERE" "$DEST"
}

say "1. profile the dataset"
visionset analytics query -p "$PROJECT" --metric class_distribution --json > "$A/profile.json"
visionset analytics query -p "$PROJECT" --metric reviewed_negatives --json > "$A/negatives.json"
check <<'PY'
profile = answer("profile")
print(values(profile), values(answer("negatives")))
assert values(profile) == fixture.LABELS, profile
assert {one["key"]: one["assets"] for one in profile["buckets"]} == fixture.IMAGES_WITH, profile
assert values(answer("negatives"))["reviewed_empty"] == fixture.REVIEWED_NEGATIVES
PY

say "2. compare the folds"
visionset release split-report "$TAG" -p "$PROJECT" --json > "$A/split-report.json"
for FOLD in train val test; do
  visionset analytics query -p "$PROJECT" --release "$TAG" --metric class_counts \
    --split "$FOLD" --json > "$A/fold-$FOLD.json"
done
check <<'PY'
report = answer("split-report")
for fold, images in fixture.FOLD_IMAGES.items():
    counted = report[fold]["annotations"]
    print(fold, counted)
    assert report[fold]["assets"] == images, report
    assert values(answer(f"fold-{fold}")) == {label: n for label, n in counted.items() if n}
without = [fold for fold in fixture.FOLD_IMAGES if not report[fold]["annotations"][fixture.RARE_CLASS]]
assert len(without) == 2, without
PY

say "3. inspect the small objects, down to the images"
visionset analytics query -p "$PROJECT" --metric geometry_distribution \
  --group-by geometry_anomaly --json > "$A/shapes.json"
TOKEN=$(check <<'PY'
print(next(one["selection"]["token"] for one in answer("shapes")["buckets"] if one["key"] == "tiny"))
PY
)
visionset analytics occurrences "$TOKEN" --json > "$A/tiny-images.json"
visionset analytics query -p "$PROJECT" --metric geometry_distribution \
  --group-by geometry_anomaly --min-relative-area 0.01 --json > "$A/shapes-wider.json"
check <<'PY'
print(values(answer("shapes")), [one["asset_id"] for one in answer("tiny-images")["items"]])
assert values(answer("shapes"))["tiny"] == fixture.TINY_BOXES
assert answer("tiny-images")["assets"] == fixture.TINY_BOXES
assert values(answer("shapes-wider"))["tiny"] == fixture.BOXES_UNDER_ONE_PERCENT
PY

say "4. check your own limits"
# VisionSet has no built-in policy evaluation yet: the limits and the comparison are this script's.
check <<'PY'
MIN_LABELS_PER_CLASS = 4
MAX_TINY_SHARE = 0.05
shapes, report = answer("shapes"), answer("split-report")
in_folds = [n for fold in fixture.FOLD_IMAGES for n in report[fold]["annotations"].values()]
checks = {
    "enough labels in every class": min(values(answer("profile")).values()) >= MIN_LABELS_PER_CLASS,
    "every class in every fold": all(in_folds),
    "few tiny boxes": values(shapes)["tiny"] / shapes["denominator"]["value"] <= MAX_TINY_SHARE,
    "some reviewed negatives": values(answer("negatives"))["reviewed_empty"] >= 1,
}
for name, passed in checks.items():
    print("pass" if passed else "FAIL", name)
assert list(checks.values()) == [False, False, False, True], checks
PY

say "5. trace an export"
# --check writes nothing and exits 1 when the export would lose something.
lossy=0
visionset export --check -p "$PROJECT" --release "$TAG" --format coco --json \
  > "$A/export-check.json" || lossy=$?
[[ "$lossy" -eq 1 ]] || { echo "expected the check to exit 1, got $lossy" >&2; exit 1; }
visionset export -p "$PROJECT" --release "$TAG" --format coco --allow-lossy \
  --out "$DEST/export" --json > "$A/export.json"
visionset release show "$TAG" -p "$PROJECT" --json > "$A/release.json"
visionset release verify "$TAG" -p "$PROJECT"
check <<'PY'
report = json.loads((dest / "export" / "visionset-export-report.json").read_text(encoding="utf-8"))
release = answer("release")
assert report["release_id"] == release["id"], report
assert report["excluded_annotations"] == answer("export-check")["excluded_annotations"] == fixture.TAGS
written = sum(
    len(json.loads(path.read_text(encoding="utf-8"))["annotations"])
    for path in (dest / "export" / "annotations").glob("*.json")
)
print(f"{written} labels written, {report['excluded_annotations']} dropped")
assert written == fixture.BOXES, written
assert written + report["excluded_annotations"] == release["annotation_count"], release
PY

say "done: the workspace is at $VISIONSET_WORKSPACE and the answers are in $A"
