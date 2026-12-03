"""Names of the packages only the inference runtime needs, one per line.

Read from uv.lock: the closure of the runtime's roots minus the closure of everything else
the project, every one of its extras and its dev group depend on. `--roots` prints the roots
themselves. Shared by the CI action beside it and by the dev images, so the excluded set moves
with the lock instead of being copied.
"""

import sys
import tomllib

RUNTIME = {"torch", "torchvision", "transformers", "accelerate", "huggingface-hub"}


def closure(packages, seeds):
    seen, todo = set(), list(seeds)
    while todo:
        dependency = todo.pop()
        name = dependency["name"]
        if name not in packages:
            continue
        if name not in seen:
            seen.add(name)
            todo += packages[name].get("dependencies", [])
        for extra in dependency.get("extra", []):
            todo += packages[name].get("optional-dependencies", {}).get(extra, [])
    return seen


def main(lock_path):
    with open(lock_path, "rb") as handle:
        packages = {p["name"]: p for p in tomllib.load(handle)["package"]}
    root = packages["visionset"]
    dependencies = root.get("dependencies", [])
    base = [d for d in dependencies if d["name"] not in RUNTIME]
    base += root.get("dev-dependencies", {}).get("dev", [])
    for extra in root.get("optional-dependencies", {}).values():
        base += [d for d in extra if d["name"] not in RUNTIME]
    runtime = [d for d in dependencies if d["name"] in RUNTIME]
    print("\n".join(sorted(closure(packages, runtime) - closure(packages, base))))


if __name__ == "__main__":
    if sys.argv[1:] == ["--roots"]:
        print("\n".join(sorted(RUNTIME)))
    else:
        main(sys.argv[1] if len(sys.argv) > 1 else "uv.lock")
