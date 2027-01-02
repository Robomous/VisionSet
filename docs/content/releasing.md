# Releasing

## What ships

PyPI receives a wheel and source distribution. The wheel includes the Python SDK, CLI, REST API,
MCP server, and compiled browser app. The [packaging tests](../../tests/packaging) verify that the
installed wheel serves the app.

The npm release contains `@visionset/annotator`, `@visionset/media`, and `@visionset/ui-core`.
`@visionset/app` is private and its bundle ships in the Python wheel. `@visionset/browser-inference`
is private too: it is not published to npm, and it ships only inside that app bundle, together with
the ONNX Runtime WebAssembly files and their notices. The agent plugin has its own manifests, generated from the same
repository version, and the GitHub Release carries the Gemini CLI extension archive, because
Gemini installs only from a release asset.

Use the [PyPI release history](https://pypi.org/project/visionset/#history) to find published versions
and [GitHub Releases](https://github.com/Robomous/VisionSet/releases) for the notes tied to each tag.
A published version is immutable. Publish a new version to make a correction.

## The npm scope

Publish with pnpm so it rewrites `workspace:*` dependencies to concrete versions during packing.
Publish annotator and media before ui-core, which depends on both. The media package includes its
browser decoding worker and [third-party notices](../../THIRD-PARTY-NOTICES.md).

The npm workflow's `dist-tag` input defaults to `auto`, which
[`scripts/npm_dist_tag.mjs`](../../scripts/npm_dist_tag.mjs) resolves: a stable version goes to
`latest`, and a prerelease goes to `latest` only while no stable version is published, otherwise to
`beta`. Naming `latest` for a prerelease once a stable version exists is refused. Trusted publishing
can publish a package, but changing a dist-tag after publication requires an authenticated npm session.

## Cutting a release

### 1. Bump the version and assemble the changelog

Release preparation is one pull request titled `chore(release): <version>`. Apart from
`chore(changelog): …` maintenance, it is the only change that may edit [CHANGELOG.md](../../CHANGELOG.md).

Edit the repository's [`VERSION`](../../VERSION) file. Use the [versioning guide](../../CONTRIBUTING.md#versioning)
to map the Python version to npm semver and the Git tag.

```bash
pnpm version:sync
pnpm version:check
python3 agent-plugins/tools/render_manifests.py
uv sync --locked --reinstall-package visionset
uv run python scripts/export_openapi.py
```

Reinstalling refreshes the editable package metadata used by the OpenAPI generator. A version-only
bump updates `info.version` in `openapi.json`. The generated TypeScript client can stay unchanged
because it consumes the API operations and schemas.

Then turn the [release-note fragments](../../changelog.d/README.md) into the version's section,
with the release date stated explicitly:

```bash
node scripts/changelog.mjs preview --date 2026-12-05
node scripts/changelog.mjs assemble --date 2026-12-05
```

`preview` prints the section and writes nothing. `assemble` writes `## [<VERSION>] — <date>` under
`## [Unreleased]`, grouped by category with each issue linked, carries over any release summary
written under `## [Unreleased]`, points the `[Unreleased]` comparison at the new tag, and deletes
exactly the fragments it wrote, all in the working tree for the release pull request to commit.
It refuses an invalid fragment, a missing date, an empty `changelog.d/` and a version that already
has a section, and changes nothing when it does, so it cannot write a release twice. A fragment
merged after assembly stays in `changelog.d/` for the next release. Published sections are never rewritten.

Re-base `MAX_WHEEL_BYTES` in `tests/packaging/test_wheel.py` in the same pull request if the wheel job's summary shows the headroom has shrunk; the policy is in [CONTRIBUTING.md](../../CONTRIBUTING.md#the-wheel-size-ceiling).

### 2. Run the release checks

Follow the [release gate](../../CONTRIBUTING.md#the-release-gate) and make sure CI is green for the
commit you will tag. Exercise the built artifacts locally:

```bash
bash scripts/build_dist.sh
VISIONSET_REQUIRE_WHEEL=1 uv run pytest tests/packaging
uv run python examples/thirty_minute_flow.py
bash scripts/verify_npm_packages.sh
```

The packaging tests install the full local-inference runtime with `--no-cache`, so the temp directory needs that much free space; point `TMPDIR` at another filesystem if it is short. A failing `uv` call now prints its own stderr.

`build_dist.sh` first runs `pnpm install --frozen-lockfile` non-interactively, so a clean checkout needs no separate install step; a failed install stops the build before anything is compiled. It also writes `dist/SHA256SUMS` for the wheel and sdist. The packaging tests refuse a wheel that does not match it, and CI checks it again before testing each Python version.

`tests/packaging` installs the wheel under `uv.lock`'s pins, which protects the test from a dependency release nobody has vetted yet and so says nothing about what `pip install visionset` resolves today. Run the other half on the candidate wheel:

```bash
python scripts/verify_public_install.py --report public-install.md
```

It installs the wheel with plain `pip` into an empty venv, with no constraints, override, cool-down or cache, then checks `pip check`, `visionset --version`, `init`, project and schema creation, ingest, `inference providers --json` and the served `/health` and `/app/`. The report records the platform, interpreter and every resolved version, and verifies only the machine it ran on. It downloads the whole inference runtime, so it is a release-candidate step and not part of routine CI. Run it again when a dependency release is suspected of breaking installs, and attach the report to the candidate's evidence.

### 3. Tag the release

Set `release_tag` to the `v`-prefixed npm version produced by `pnpm version:sync`. Confirm the tagged
commit contains the intended `VERSION` before pushing.

```bash
release_tag="v$(node -p 'require("./frontend/ui-core/package.json").version')"
git tag "$release_tag"
git show "$release_tag:VERSION"
git push origin "$release_tag"
```

### 4. Publish to PyPI and GitHub

Dispatch [the PyPI workflow](../../.github/workflows/publish-pypi.yml) against the release tag. The
workflow refuses a ref that is not the tag derived from `VERSION`, then builds the wheel and source
distribution from that ref and uploads them through PyPI Trusted Publishing. It also builds and checks
the Gemini extension archive, on a dry run too, and uploads it with its `SHA256SUMS` as the workflow
artifact `gemini-extension-<tag>`.

It dry-runs by default: the `dry-run` input is `true` unless you set it to `false`, and a dry run
builds and checks the artifacts but uploads nothing to PyPI. Run it once as a dry run, then dispatch it again
with the upload enabled.

```bash
gh workflow run publish-pypi.yml --ref "$release_tag"
gh workflow run publish-pypi.yml --ref "$release_tag" -f dry-run=false
```

After the workflow succeeds, create the GitHub Release for the same tag. Its notes are the version's
assembled section of [CHANGELOG.md](../../CHANGELOG.md), which `notes` prints with relative links made
absolute to the tag. The command below creates a stable release. Add `--prerelease` only when the
version is a prerelease (`b`, `a`, `rc` or `dev` in `VERSION`); a stable version must never be marked
one.

Attach the Gemini archive from the publishing run. The two files are the same bytes under the
`linux.` and `darwin.` names Gemini selects an asset by. Attach nothing else under a name that starts
with another platform, and do not attach the archive under an unprefixed name next to other assets,
because Gemini then falls back to the source tarball, which cannot install.

```bash
run_id=$(gh run list --workflow publish-pypi.yml --branch "$release_tag" --status success \
  --limit 1 --json databaseId --jq '.[0].databaseId')
rm -rf dist-gemini
gh run download "$run_id" -n "gemini-extension-$release_tag" -D dist-gemini
(cd dist-gemini && sha256sum --check --strict SHA256SUMS)
npm_version="${release_tag#v}"
node scripts/changelog.mjs notes > notes.md
gh release create "$release_tag" --verify-tag \
  --title "VisionSet $(cat VERSION)" --notes-file notes.md \
  "dist-gemini/linux.visionset-gemini-extension-$npm_version.tar.gz" \
  "dist-gemini/darwin.visionset-gemini-extension-$npm_version.tar.gz"
```

The build is reproducible, so `python3 agent-plugins/tools/build_archive.py --out-dir <empty dir>`
from the tagged checkout is an independent check: its first output line, the digest of the
uncompressed tar, must equal the one in the workflow's "Build and check the Gemini CLI extension
archive" step. Compare that line rather than the compressed files, whose bytes can differ with the
zlib on the machine.

### 5. Publish the npm packages

Dispatch [the npm workflow](../../.github/workflows/publish-npm.yml) against the same tag. It applies
the same tag check as the PyPI workflow, packs the packages, checks that their dependencies resolve
to concrete versions, and publishes them in dependency order using npm Trusted Publishing.

It also dry-runs by default. A dry run passes `--dry-run` to each `pnpm publish`, so the packages are
packed and checked but not uploaded. Pass `-f dry-run=false` to publish. The "Resolve the dist-tag"
step prints the tag the packages will be published under.

```bash
gh workflow run publish-npm.yml --ref "$release_tag"
gh workflow run publish-npm.yml --ref "$release_tag" -f dry-run=false
```

### 6. Verify it from outside

Use fresh directories so local workspace packages and editable installs cannot mask a packaging
problem. Run these commands from the tagged checkout after both workflows finish:

```bash
python_version=$(cat VERSION)
npm_version=$(node -p 'require("./frontend/ui-core/package.json").version')

(
  cd "$(mktemp -d)"
  uv venv
  uv pip install --no-cache "visionset==$python_version"
  .venv/bin/visionset --version
  .venv/bin/visionset format list
  .venv/bin/visionset init ./workspace
  .venv/bin/visionset server --workspace ./workspace
)

(
  cd "$(mktemp -d)"
  npm init -y >/dev/null
  npm install --no-save "@visionset/ui-core@$npm_version"
  node -p 'require("./node_modules/@visionset/ui-core/package.json").dependencies'
)
```

For Gemini CLI, install the published archive in a throwaway profile, naming the tag because Gemini
never selects a prerelease as the latest release. This needs a trusted folder and a workspace:

```bash
GEMINI_CLI_HOME="$(mktemp -d)" gemini extensions install https://github.com/Robomous/VisionSet --ref "$release_tag" --consent
```

While the server runs, open `http://127.0.0.1:8000/app` and confirm the browser app loads. Stop the
server to continue to the npm check. The installed ui-core package should list concrete versions
of annotator and media. If npm returns a 404 immediately after publishing, retry after registry
replication has had time to complete.

## Release candidates and the go/no-go

Testing a release and verifying a published one answer different questions, so they are kept apart.

**Before publication**, a release candidate is a pinned commit. Build the wheel, sdist and npm
tarballs from that commit and run the installed-artifact tests against those files, not against the
source tree. The candidate is bound to the tag derived from `VERSION`, and a change to the commit
makes it a new candidate whose evidence starts over. The publish workflows dry-run by default so the
build and the checks can be repeated without uploading, but a dry run is bound to the tag as well: both
workflows refuse any ref other than the tag derived from `VERSION`. Before the tag exists, rehearse with
`scripts/build_dist.sh` and `agent-plugins/tools/build_archive.py`; the dry runs themselves follow the
tag, which follows the go/no-go below.

**After publication**, [step 6](#6-verify-it-from-outside) installs what the registries serve. It can
only confirm what was published. It cannot undo it.

Publication needs a separate maintainer go/no-go. Green checks, a complete evidence index and a
dry run do not authorize it. Tagging, dispatching with `dry-run=false` and creating the GitHub Release
follow the decision; they do not make it.

### Acceptance checklist

Run this on the pinned candidate, in order, and attach each output to the candidate's evidence. Any
change to the commit restarts it. Each step names what a pass means.

| # | Step | Command | A pass is |
| --- | --- | --- | --- |
| 1 | Repository gates | `bash scripts/check.sh` | Every group exits 0 and CI is green on the commit |
| 2 | Artifacts | `bash scripts/build_dist.sh`, then `VISIONSET_REQUIRE_WHEEL=1 uv run pytest tests/packaging` | The wheel matches `dist/SHA256SUMS` and the installed wheel serves the app |
| 3 | Public install | `python scripts/verify_public_install.py --report public-install.md` | Plain `pip` resolves the wheel, `pip check` is clean, and init, ingest, `inference providers` and `/app/` answer |
| 4 | Upgrade from the previous release | Open a workspace written by the previous release with the candidate, then `visionset workspace verify` on the pre-migration backup and `visionset release verify` on each release | The migration runs after its backup, the backup verifies, no release verification regresses ([upgrading](recovery.md#upgrading); the [workspace upgrade checks](#the-workspace-upgrade-checks) below) |
| 5 | Real inference | `python scripts/verify_real_inference.py --out evidence --wheel dist/<wheel> --devices cpu` with the candidate wheel installed ([how](inference-model-reference.md#real-inference-on-demand)) | Every model passes its IoU floor and its release verifies; add each GPU to `--devices` to claim it |
| 6 | Real tracking | `python scripts/verify_real_tracking.py --photo <photo> --photo-licence <licence> --phrase <word> --out evidence --devices cpu` | The run proposes one track over every position, a second run proposes the same ids, and accepting twice writes once |
| 7 | Browser model | `VISIONSET_WEBGPU=1 VISIONSET_REQUIRE_WEBGPU=1 VISIONSET_REQUIRE_BROWSER_MODELS=1 pnpm --filter @visionset/browser-inference test:browser` | Both execution providers pass; without them the matching claim is dropped ([evidence](inference-model-reference.md#browser-execution-evidence)) |
| 8 | Plugins | `bash scripts/check.sh agent-plugins` | The bundle contract tests pass; the install paths of each client are rechecked from [the plugin guide](../../agent-plugins/README.md#install) |
| 9 | Documentation | `uv run pytest tests/docs tests/formats/test_support_matrix_doc.py`, `pnpm test` (the link and sidebar gates) and `bash scripts/check.sh docs` | The links, the sidebar and the built site resolve; the [support matrix](support-matrix.md) pinned commit and version are advanced to the candidate |
| 10 | Sequence and curation workflows | `uv run pytest tests/examples/test_sequence_workflow.py tests/examples/test_sequence_workflow_cli_mcp.py tests/examples/test_curation_reports_read_only.py tests/kernel/test_analytics_lifecycle.py tests/docs/test_executable_examples.py` | Review, stale rejection, cancellation and the curation reports' and analytics' read-only behavior pass on every surface, and the documented examples run. One small dataset keeps its exact counts and members from import through a filtered export, a correction and a second release, and the first release does not change. Every [support tier](surfaces.md#support-tiers) cell matches the candidate: each `unavailable` cell names its open issue or says that no issue tracks it yet, and each `pending` cell has landed and changed tier or is still marked pending |

Steps 5 to 7 need downloaded weights and, for GPU and WebGPU claims, that hardware. They are not in
CI. A step that cannot run is recorded as not run, and the claim it supports is dropped from the
release notes and the support matrix rather than inferred.

### The workspace upgrade checks

Step 4 covers the Alembic cutover. Run these on the pinned candidate with the rest of the
checklist; a failure blocks the candidate.

| Check | Command | A pass is |
| --- | --- | --- |
| One revision chain | `uv run python scripts/check_revisions.py`, and in CI `--against <base commit>` | One head, a total revision-to-format table, no schema drift, and every revision file matches its recorded hash: a released revision is never edited, renamed or removed ([persistence](persistence.md#changing-the-schema-after-the-baseline)) |
| The kernel upgrade matrix | `uv run pytest tests/kernel/test_workspace_upgrade.py tests/kernel/test_workspace_upgrade_history.py tests/kernel/test_workspace_activation.py tests/kernel/test_workspace_bridge.py -q` | Every released fixture upgrades with its rows, blobs and both markers intact, every recorded fold is unchanged, a repeated open does no work, the backup restores, and an interrupted upgrade leaves the workspace whole |
| The installed wheel | `bash scripts/build_dist.sh`, then `VISIONSET_REQUIRE_WHEEL=1 uv run pytest tests/packaging/test_installed_released_workspaces.py tests/packaging/test_installed_revision_chain.py -q` | The packaged revisions, not the source tree's, upgrade the released workspaces and match the manifest |
| Wheel size | the `test_wheel.py` size test in `tests/packaging`, with `MAX_WHEEL_BYTES` re-based in the release-preparation pull request ([the ceiling](../../CONTRIBUTING.md#the-wheel-size-ceiling)) | The wheel, revision files included, is under the ceiling |
| Boundaries | `uv run pytest tests/architecture` and `uv run lint-imports` | Alembic stays inside the persistence adapter and no revision imports the domain |
| A real upgrade | Copy a workspace written by the previous release, run `visionset project list` in the copy, then `visionset workspace verify` on the new `backups/pre-migration-*` directory, `visionset workspace restore <backup> <new directory>` and open the restored one | The first open took one backup and a second took none; the backup verifies; the restored workspace carries the previous release's `format_version` and no `alembic_version` table, and the candidate upgrades it again ([recovering](recovery.md#rolling-an-upgrade-back)) |
| No downgrade | Open the migrated copy with the previous release | `WORKSPACE_FORMAT_TOO_NEW`, the file unchanged ([recovering](recovery.md#opening-a-migrated-workspace-with-an-older-visionset)) |

SQLite is the only supported database in 0.4.1; the candidate claims no other engine
([SQLite boundary](architecture/backend/sqlite-boundary.md)).

### Evidence index

One row per gate. A gate is recorded when its evidence names the pinned commit, the commands run with
their results, the known limitations, and the pull request or decision record. The
[support matrix](support-matrix.md) is the page the candidate is judged against.

| Gate | Tracking issue | Evidence | Status |
| --- | --- | --- | --- |
| Scope and support matrix frozen | [#1311](https://github.com/Robomous/VisionSet/issues/1311) | [Support matrix](support-matrix.md) version 2, ratified 2026-12-01 at `30140db9`; [#1418](https://github.com/Robomous/VisionSet/pull/1418) | Recorded |
| Support matrix matches the candidate | [#1311](https://github.com/Robomous/VisionSet/issues/1311), [#2112](https://github.com/Robomous/VisionSet/issues/2112) | The 0.2.0 change reconciled every row of the [support matrix](support-matrix.md) against `431d71cc`. The 0.3.0 one checked version numbers and the not-supported list against `5884737d`, not the evidence behind every row, and the 0.3.1, 0.4.0 and 0.4.1 ones did the same against `e6abab89`, `747a4a6d` and `11232a8c`. Version 2 stays the ratified header until a maintainer ratifies version 3 and advances the pinned commit | In progress |
| 0.2.0 candidate gates | [#1711](https://github.com/Robomous/VisionSet/issues/1711) | Two earlier runs predate parts of the candidate. The first, on `2eb37ed9` (base `431d71cc`), ran before main gained depth maps ([#1714](https://github.com/Robomous/VisionSet/issues/1714)); the second, on `2a05769d` (base `76fe5bbd`, depth maps included), is recorded below. Main has since gained [#1796](https://github.com/Robomous/VisionSet/issues/1796) and the branch was rebased onto `a6edc09b`: it adds migration 37, so the workspace format is now 37, and manifest version 17, the depth origin and the `--exclude-estimated-depth` publish option. The upgrade and migration rehearsal (format 31 to 36), packaging, public-install and `scripts/check.sh` results below do not cover that change and must be re-run on the final candidate, as must the browser and inference results. Linux x86_64, Python 3.13. Passed on `2eb37ed9`, before depth maps: `pnpm -r build` and `pnpm test`; `scripts/check.sh` (Python 15458 passed, Playwright suites executed); `scripts/build_dist.sh` with verified `SHA256SUMS`; `examples/thirty_minute_flow.py`; `scripts/verify_npm_packages.sh`; `verify_public_install.py` (`pip check` clean, version, init, ingest, `/health`, `/app/`, `[onnx]` extra) and the documented opt-out; upgrade of a real 0.1.0 workspace (format 31 to 35) with pre-migration backup, `workspace verify`, `release verify`, restore, and 0.1.0 refusing the migrated workspace; Gemini archives reproducible; npm packs on concrete 0.2.0 dependencies; real inference for SlimSAM and SAM 2.1 on cpu and cuda; browser EfficientSAM-Ti with `VISIONSET_WEBGPU=1 VISIONSET_REQUIRE_WEBGPU=1 VISIONSET_REQUIRE_BROWSER_MODELS=1` (19 passed, WebGPU executed on an NVIDIA adapter). On `2eb37ed9`, `tests/packaging`: one test, `test_reinstall_and_uninstall_leave_the_workspace_untouched`, failed once in the full run on `uv pip install --no-cache --reinstall` with the cause not captured, then passed twice on its own; treated as unexplained and unreproduced. On `2a05769d`: `pnpm -r build` and `pnpm test` passed (6277 and 241 tests). `scripts/check.sh` failed one step only, the annotator and app end-to-end step: 8 `browserSuggestion` Playwright tests fail when locally built EfficientSAM-Ti artifacts are present, because the spec pins the published model sha256 hashes and a local export has identical sizes but different hashes; with the artifacts absent the end-to-end suite passed (451 passed, 12 skipped). Python 15912 passed and the documentation gate passed. `scripts/build_dist.sh` with checksums, `examples/thirty_minute_flow.py` and `scripts/verify_npm_packages.sh` passed. `tests/packaging`: 46 passed and 1 failed, `test_reinstall_and_uninstall_leave_the_workspace_untouched`, with `Disk quota exceeded` writing a downloaded CUDA wheel into the machine's temporary directory; it passes with `TMPDIR` on another filesystem, an environment limit, and the whole directory was not re-run that way. The public install and the documented opt-out passed. The upgrade of a real 0.1.0 workspace from format 31 to 36 with the default local-inference runtime passed (pre-migration backup, `workspace verify`, release hash, restore, 0.1.0 refusing the migrated workspace), and so did the depth checks: attach, a manifest version 16 release verifies, depth blobs counted by verify, backup and restore, a corrupted blob caught, and a `depth-tiff` export refused without `--allow-lossy`. Gemini archives reproducible, npm packs and the plugin contract passed; real inference for SlimSAM and SAM 2.1 on cpu and cuda passed; the browser EfficientSAM-Ti WebGPU suite passed (19 passed with the three environment flags). Not run on `2a05769d`: the TIPSv2 B/14 DPT depth real-inference check (no documented command). Also not run: real inference for the other model families, real tracking, per-client plugin installs, the desktop UI smoke test, the REST, MCP and browser workflows, and the main CI, security and licence checks. Any later change to the candidate invalidates the affected rows, and the rebase onto `a6edc09b` is one. | Closed: 0.2.0 is published |
| 0.3.0 candidate gates | [#2112](https://github.com/Robomous/VisionSet/issues/2112) | Linux x86_64, Python 3.13, on the release-preparation branch. On base `5884737d`: Python suite 12965 passed, 95 skipped; frontend tests and lint, ruff, mypy, import contracts, revision chain, generated-file drift, plugin contract and documentation site passed; `scripts/build_dist.sh` with verified `SHA256SUMS`; `tests/packaging` 52 passed; `examples/thirty_minute_flow.py`, `scripts/verify_npm_packages.sh` and `verify_public_install.py` passed; an empty project's workspace written by the published 0.2.0 went from format 37 to 44 with one backup, which verified and restored, and 0.2.0 refused the migrated workspace. After a rebase onto `94cb2fd3`, which changes no packaged file: app end-to-end 326 passed, 12 skipped; browser cycle 29 passed; media 25 passed; browser inference 6 passed, 14 skipped, without model artifacts or a WebGPU adapter. Not run: real inference, real tracking, the browser model on WebGPU, per-client plugin installs. These results predate [#2117](https://github.com/Robomous/VisionSet/issues/2117), [#2118](https://github.com/Robomous/VisionSet/issues/2118), [#2120](https://github.com/Robomous/VisionSet/issues/2120) and [#2125](https://github.com/Robomous/VisionSet/issues/2125), and the last one moves the workspace format to 45. All of it is repeated on the commit to tag | In progress |
| 0.3.1 candidate gates | | On base `e6abab89`, on the release-preparation branch. Linux x86_64, Python 3.13: `verify_public_install.py` passed on the candidate wheel. macOS x86_64: frontend tests and lint, ruff, import contracts, revision chain, plugin contract, documentation site, wheel contents and size, `scripts/verify_npm_packages.sh` and `examples/thirty_minute_flow.py` passed. A workspace written by the published 0.3.0 opened without a migration or backup, and 0.3.0 opened it again except for the recipes [recovery](recovery.md#from-030) names. The full Python, packaging and browser suites are CI's, on Linux. Not run: real inference, real tracking, the browser model on WebGPU, per-client plugin installs. All of it is repeated on the commit to tag | In progress |
| 0.4.0 candidate gates | | On base `747a4a6d`, on the release-preparation branch. Linux x86_64, Python 3.13: Python suite 14168 passed, 95 skipped; frontend tests and lint, ruff, mypy, import contracts, revision chain, generated-file drift, plugin contract and documentation site passed; `scripts/build_dist.sh` with verified `SHA256SUMS`; `tests/packaging` 52 passed; `verify_public_install.py` passed; `examples/thirty_minute_flow.py` and `scripts/verify_npm_packages.sh` passed. A labeled workspace with one release, written by the published 0.3.1, went from format 45 to 50 with one backup, which verified and restored; its release verifies, 0.3.1 refused the migrated workspace unchanged and opened the restored one. The browser suites are CI's. Not run: real inference, real tracking, the browser model on WebGPU, per-client plugin installs. All of it is repeated on the commit to tag | In progress |
| 0.4.1 candidate gates | | On base `11232a8c`, on the release-preparation branch. Linux x86_64, Python 3.13: Python suite 14295 passed, 96 skipped; frontend tests and lint, ruff, mypy, import contracts, revision chain, generated-file drift, plugin contract and documentation site passed; `scripts/build_dist.sh` with verified `SHA256SUMS`; `tests/packaging` 52 passed; `verify_public_install.py` passed; `examples/thirty_minute_flow.py` and `scripts/verify_npm_packages.sh` passed. A labeled workspace with one release, written by the published 0.4.0, opened without a migration or backup, and its release verifies; 0.4.0 opened it again, verified the release and repeated its own export, and each version downloaded the export archives the other made. The browser suites are CI's. Not run: real inference, real tracking, the browser model on WebGPU, per-client plugin installs. All of it is repeated on the commit to tag | In progress |
| Security, privacy and dependency audit | [#1320](https://github.com/Robomous/VisionSet/issues/1320) | | Not yet recorded |
| Installed-artifact SDK, REST, CLI and MCP conformance | [#1318](https://github.com/Robomous/VisionSet/issues/1318) | | Not yet recorded |
| External consumers and real-data workflows | [#1322](https://github.com/Robomous/VisionSet/issues/1322) | | Not yet recorded |
| Durability, backup, migration and interrupted jobs | [#1319](https://github.com/Robomous/VisionSet/issues/1319) | | Not yet recorded |
| Workspace migration | [#1922](https://github.com/Robomous/VisionSet/pull/1922), [#1923](https://github.com/Robomous/VisionSet/pull/1923) | The `wheel (build, install, serve)` job of CI run 50574266792 on `a272e500`: `VISIONSET_REQUIRE_WHEEL=1`, `tests/packaging` 52 tests passed and none skipped, including `test_installed_released_workspaces.py`. The [workspace upgrade checks](#the-workspace-upgrade-checks) still run on the final release candidate | In progress |
| Performance and resource budgets | [#1321](https://github.com/Robomous/VisionSet/issues/1321) | | Not yet recorded |
| README and documentation accuracy | [#1325](https://github.com/Robomous/VisionSet/issues/1325) | | Not yet recorded |
| Curation, membership and correction-to-release integrity | [#1326](https://github.com/Robomous/VisionSet/issues/1326) | | Not yet recorded |
| Open-bug triage | | | Not yet recorded |
| Release channel and maintainer go/no-go | | Proposed: stable 0.4.1, published to npm `latest`. Not approved | Not yet recorded |
| P2 deferrals ([#1250](https://github.com/Robomous/VisionSet/issues/1250), [#1251](https://github.com/Robomous/VisionSet/issues/1251), [#1252](https://github.com/Robomous/VisionSet/issues/1252), [#1269](https://github.com/Robomous/VisionSet/issues/1269)) | | [Support matrix](support-matrix.md) version 2, approved future work 2026-12-01; [#1418](https://github.com/Robomous/VisionSet/pull/1418); [#1251's design gate](architecture/decisions/an-augmentation-is-a-registered-version.md#amendment-mixup-cutmix-and-copy-paste) | Recorded |

## Rollback, yank and deprecation

A published version is immutable, so there is no rollback to a previous state. The correction is a new
version, cut by the steps above, that supersedes the bad one. Until it ships, the tools below limit
who picks up the bad version. None of them removes it.

**PyPI.** Yank the release from its page on pypi.org. A yanked version stays downloadable and installs
only when requested by an exact pin such as `visionset==VERSION`, so an unpinned `pip install` or
`uv pip install` skips it. Yanking is reversible.

**npm.** Mark each affected version deprecated. Installing it prints the message, and the version
stays installable.

```bash
npm deprecate "@visionset/ui-core@$npm_version" "Use the corrected release. Reason: ..."
```

An empty message clears the deprecation. If the bad version holds a dist-tag, move the tag to a good
version with `npm dist-tag add "@visionset/ui-core@$good_version" latest`. Both commands need an
authenticated npm session, because trusted publishing authorizes `npm publish` only. Do the same for
each of `@visionset/annotator`, `@visionset/media` and `@visionset/ui-core` that shipped the bad version.

Do not unpublish. It breaks every install that pins the version, and an unpublished version number can
never be reused.

Edit the GitHub Release notes for the bad tag to name the corrected version, and leave the tag in
place.

## Release announcement checklist

The announcement is written after step 6 passes, from the published artifacts. It states:

- The exact version, in its PyPI and npm spellings, and the tag.
- The channel: stable or prerelease, and the npm dist-tag it was published under.
- A link to the [support matrix](support-matrix.md) for what it supports.
- Each sequence and curation capability labelled `supported`, `experimental` or `unavailable`,
  in the words and with the meanings of the [support tiers](surfaces.md#support-tiers), with the
  issue each `unavailable` one cites. A `pending` cell is announced as pending, never as supported.
- The known limitations, linked from [limitations](limitations.md), including any gate whose evidence
  records a limit.
- The upgrade note: the workspace format and migration behavior from the previous version, and any
  breaking change under the [compatibility rules](compatibility.md).
- Where to report a problem.
