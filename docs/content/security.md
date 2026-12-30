# Security

This page is VisionSet's threat model: what it protects, where it trusts a caller or an input,
what each boundary already does about it, and what remains. It describes shipped behavior. The
review behind it was a self-review of the source and tests by the maintainers, tracked in
[#1320](https://github.com/Robomous/VisionSet/issues/1320). It was **not** a penetration test,
and nothing here is a certification. To report a vulnerability, follow
[SECURITY.md](../../SECURITY.md).

## What is protected

| Asset | Where it lives |
| --- | --- |
| The workspace: labels, schemas, releases, metadata | `visionset.db` in the workspace directory |
| Media and exports | `blobs/`, `uploads/`, `exports/` in the workspace |
| Stored analytics answers, which can name classes and assets | `derived/` in the workspace |
| API tokens | SHA-256 digests in the workspace store; the secret is shown once |
| The browser session secret | `<workspace>/.ui-session`, mode `0600` |
| Connection credentials (model endpoints, tracking server) | the operator's environment, never the workspace |
| The host running VisionSet | its filesystem and network reach |

## Trust boundaries

```mermaid
flowchart LR
    Browser["Browser\nsession cookie"]
    Client["HTTP client\nbearer token"]
    Operator["CLI · stdio MCP\noperator trust"]
    Launcher["Agent plugin launcher\nprivate runtime"]

    subgraph Host["VisionSet host"]
        Server["visionset.server"]
        Kernel["visionset.kernel"]
        Workspace[("Workspace")]
    end

    Endpoint["HTTP inference endpoint"]
    Hub["Hugging Face downloads"]
    Mlflow["Remote MLflow"]
    Cdn["Browser model CDN"]
    Pip["Package index"]

    Browser -->|"same-origin only"| Server
    Client --> Server
    Operator --> Kernel
    Launcher -->|"pip install, then spawns the CLI"| Pip
    Launcher --> Operator
    Server --> Kernel
    Kernel --> Workspace
    Kernel -.->|"optional, host policy, bearer by env var name"| Endpoint
    Kernel -.->|"optional, pinned commit"| Hub
    Kernel -.->|"optional, off by default"| Mlflow
    Browser -.->|"optional, runtime model fetch"| Cdn
```

Solid arrows are the default; dotted arrows leave the machine only when an operator configures
them. [Architecture](architecture/README.md) shows the same system by package; this diagram
shows it by who is trusted.

### Browser and session cookie

The packaged app and its API share one origin. `GET /session` issues the cookie only to a
loopback peer addressing the server as `localhost`, a loopback IP or `*.localhost`
(`VISIONSET_UI_SESSION=auto`, the default).

- **Threats.** A page on another origin riding the ambient cookie; a LAN client obtaining one.
- **Controls.** `HttpOnly`, `SameSite=Strict`, `Secure` over HTTPS, a 256-bit secret compared in
  constant time (`src/visionset/server/session.py`). `SameSite` ignores the port, so a page on
  another localhost port is same-site; `same_origin_unsafe_ok` therefore refuses an unsafe
  method authenticated by the cookie when `Sec-Fetch-Site` is present and is not `same-origin` or
  `none`. Without that header, `Origin` must equal the request's own origin: the scheme is the
  first value of `X-Forwarded-Proto` when present, and the host is `Host`, so a proxy must forward
  the port the browser typed (the development proxy, `docker/nginx.conf`, does). A request with
  neither header is a non-browser client and has no ambient cookie to abuse. The check runs in
  `require_token` (`src/visionset/server/dependencies.py`). The server sends no CORS headers.
- **Residual.** `VISIONSET_UI_SESSION=always` hands a session to anyone who can reach the port.

### REST bearer token

- **Threats.** Token theft, guessing, replay after a leak.
- **Controls.** 256-bit random secrets, stored only as SHA-256 digests; revocation applies on the
  next request; a single `401` for missing, malformed, unknown and revoked credentials
  (`src/visionset/server/dependencies.py`).
- **Residual.** Any valid token grants the **whole workspace**; there are no scopes or roles.

### CLI and stdio MCP (operator trust)

The CLI and the MCP server call the SDK directly with the invoking user's filesystem access. There
is no token: whoever can start the process already owns the workspace. An agent connected over
MCP is therefore as trusted as the user who launched the server. Its tools take server-side paths
(`ingest`, `import_dataset`, `export_release`).

- **Threats.** A prompt-injected agent deleting data or reading arbitrary local paths; a
  workspace-relative import hijacking the server process
  ([#1308](https://github.com/Robomous/VisionSet/issues/1308), fixed: `visionset mcp`'s child no
  longer imports from the working directory, `src/visionset/cli/mcp.py`). CI plants `mcp/` and
  `visionset/` packages in the working directory of the installed wheel's `visionset mcp`, with
  and without an empty or relative `PYTHONPATH`, and checks the server child does not import
  them (`tests/packaging/test_installed_conformance.py`).
- **Controls.** Destructive tools are absent from the tool list unless the server starts with
  `--allow-destructive` or `VISIONSET_MCP_ALLOW_DESTRUCTIVE=1`; token administration is not
  offered to an agent (`src/visionset/mcp/_surface.py`).
- **Residual.** Non-destructive tools can still read any path the user can. Run an untrusted
  agent in a sandbox or a separate OS account. The fix covers the server child only: the parent
  `visionset` process runs with the caller's environment, so a relative `PYTHONPATH` entry still
  lets a `visionset/` package in the working directory shadow the installed one there. The child
  runs `python -P`, not `-I` ([#1334](https://github.com/Robomous/VisionSet/issues/1334), decided):
  absolute `PYTHONPATH` entries and the user site-packages still apply, because `-I` would stop a
  `pip install --user` install, which the plugin launcher accepts, from starting its own server,
  and the user site is not writable by a hostile project.

### Agent plugin launcher

The bundle under `agent-plugins/` builds a private virtual environment and installs the pinned
`visionset` into it with pip, then runs the installed CLI
([decision](architecture/decisions/an-agent-plugin-wraps-the-installed-cli.md)).

- **Controls.** The version is pinned; only allow-listed `PIP_*` variables are honored and a
  `pip.conf` that redirects the install target fails setup; `VISIONSET_PLUGIN_NO_BOOTSTRAP`
  refuses to create a runtime (`agent-plugins/README.md`).
- **Decision ([#1334](https://github.com/Robomous/VisionSet/issues/1334)).** The install uses
  no forced index and no `--require-hashes`. The requirement is the exact pin
  `visionset==<version>` from the bundle metadata. The bootstrap deliberately honours the user's
  `PIP_INDEX_URL`, `PIP_EXTRA_INDEX_URL`, proxy and `pip.conf` (corporate mirrors, air-gapped
  `PIP_FIND_LINKS`), which forcing PyPI would break. `--require-hashes` needs every transitive
  dependency hashed, which needs a hashed lock of the whole dependency closure, and the
  `visionset` wheel hash is not known when the bundle is built. `agent-plugins/tests/test_bootstrap.py` pins the argv
  policy: `-I`, `--no-user`, `--no-input`, one `visionset==<version>` requirement, and no index,
  find-links, requirements-file or hash flag added by the bootstrap itself.
- **Residual.** The `visionset` version is pinned, but its dependencies resolve from the index
  without hashes (see the table below); a compromised index or mirror can serve other bytes for
  the pinned version. This is an accepted limitation for 1.0.0, not a gate: no hashed lock of the
  closure ships. `uv.lock` and the dependency cool-down already pin and date every artifact the
  project resolves, and the hashes in `uv.lock` are used for scanning (`pip-audit --require-hashes`
  in `.github/workflows/security-scans.yml`), not for the plugin install. Someone who wants a
  hash-checked install can run `uv export --locked --no-emit-project --no-dev --no-header -o
  requirements.txt` in a checkout, which writes the closure with hashes, and install it with
  `pip install --require-hashes -r requirements.txt`; the plugin launcher does not do this for them.

### HTTP inference endpoint (optional)

A connection of type `http` posts images to an operator-named URL. The credential is the *name*
of an environment variable, read at request time and never stored
([inference.md](inference.md#authenticating-to-an-endpoint)).

- **Threats.** The bearer sent to the wrong host or in the clear; a connection aimed at a cloud
  metadata service (SSRF); an endpoint returning hostile or malformed answers.
- **Controls.** A host policy, checked when the endpoint or the credential variable is stored and
  again before every request and every redirect hop
  ([inference.md](inference.md#which-hosts-an-endpoint-may-be)): unspecified and link-local
  addresses and the well-known cloud metadata addresses (`fd00:ec2::254`, `100.100.100.200`) are
  refused in every numeric spelling the resolver accepts; a percent-encoded host, a zone id and a
  host that is not an IP literal or an ASCII name are refused outright; a name that resolves to a
  refused address is refused at call time; and a credential goes over plain `http` only to
  loopback. `VISIONSET_INFERENCE_ALLOWED_HOSTS` exempts named hosts, and a malformed entry refuses
  rather than allows (`endpoint_host_problem`, `src/visionset/kernel/domain/inference.py`).
  Proxies from the environment are ignored, so the host judged is the host contacted. A redirect
  that leaves `http(s)` or would carry an `Authorization` header to another origin is not followed
  (`src/visionset/inference/http_provider.py`). `credential_env` refuses process settings and
  every `VISIONSET_`, `MLFLOW_` and `AWS_` name. The response shape is validated and
  `minimum_confidence` is re-applied locally.
- **Residual.** Closed: reaching an unspecified, link-local or listed metadata address by any
  spelling, redirect or proxy, and sending a credential in cleartext off the machine. Not closed:
  a caller who can create a connection still reaches loopback, the private ranges and any DNS
  name, including any `https` host on the internet, and can name **any process variable outside
  the reserved list** (`HF_TOKEN`, a database password) as the credential, whose value is then
  sent to that host. `VISIONSET_INFERENCE_CREDENTIAL_ENVS` closes that and should be set on a
  shared server. A metadata service at an address not listed is not refused. The resolved address
  is checked and the request then resolves again, so DNS rebinding between the two is narrowed,
  not closed (table below).

### Hugging Face downloads (optional)

- **Controls.** A curated model names a whole 40-character commit hash (`COMMIT_PATTERN`,
  `src/visionset/kernel/domain/inference.py`); a typed connection's revision is passed to the hub
  as given. The hub client checks each file's size as it arrives. A curated revision ships an
  artifact manifest pinning every file it loads by size and SHA-256
  (`src/visionset/inference/checkpoint_manifests/`): the download fetches exactly those files, refuses
  before fetching when the hub's listing contradicts it, and an integrity check compares against
  it. For any other revision, a completed download then
  records the per-file digests the hub publishes for that commit in `visionset-meta/` beside the
  Hugging Face Hub cache (never in a workspace), once, and never replaces an existing record (`src/visionset/inference/digests.py`).
  An integrity check re-reads every file against that record without the network
  (`src/visionset/inference/integrity.py`). A snapshot with no usable record (downloaded before
  records existed, pinned to a revision that is not a whole commit hash, or whose record does not
  parse or names a path outside the repository) is checked against the hub's live listing
  instead; downloading the weights again writes the missing record.
- **Shared cache.** The cache is shared with other workspaces and applications, so an integrity
  check is read-only: it records a damage verdict in `visionset-meta/` and never deletes a file
  (`src/visionset/inference/snapshot_guard.py`). While the verdict stands no workspace loads that
  snapshot. Replacing files takes an explicit repair (`download --repair`, `?repair=true`), which
  re-fetches only the damaged files of that repository and revision through
  `huggingface_hub`'s `force_download` and verifies them again. VisionSet operations on one
  snapshot serialise on a file lock in `visionset-meta/`; other applications using the cache are
  not coordinated with. Deleting a connection, project or workspace never removes weights.
- **Where weights and tokens are not.** Weights are never written inside a workspace, so a
  workspace backup or copy holds the connections' pinned references and no weights. The wheel, the
  development images and release artifacts carry no weights and no token; `HF_TOKEN` is read from
  the environment at run time, and the Docker stack keeps the cache on its own volume
  ([decision](architecture/decisions/weights-belong-to-the-user-not-the-workspace.md)).
- **Residual.** The record is taken from the hub at download time, so it detects corruption,
  truncation and a hub that changes afterwards, not a hub that served bad files with matching
  digests when they were downloaded. A local writer can edit the record, or the damage verdict,
  along with the weights.

### Remote MLflow (optional)

Tracking is off by default; see [tracking.md](tracking.md) and
[#1173](https://github.com/Robomous/VisionSet/issues/1173).

- **Controls.** A cleartext `http://` URI to a non-local host is refused **only when MLflow
  credentials** (`MLFLOW_TRACKING_TOKEN`, `_USERNAME` or `_PASSWORD`) are configured, so a
  credential is never sent in the clear. Local means loopback (including `inet_aton`-style numeric
  spellings), `localhost`, `*.localhost`, `host.docker.internal` or a single-label name; a numeric
  host is never treated as single-label (`_is_local_host`, `src/visionset/tracking/_mlflow.py`).
  Without a credential, plain `http://` to a remote host is accepted. A URI with
  embedded credentials or a query string is refused. A log filter redacts the tracking address.
  MLflow's own variables carry authentication and certificates.
- **Residual.** What is logged to a tracking server is readable by whoever runs it.

### Browser model CDN (optional)

The browser app can fetch an on-device model's files from a content-delivery host at runtime.
Nothing is sent to it but the request itself.

- **Residual.** A model file is code-adjacent data executed by the browser's inference runtime.
  Its integrity depends on the host and on HTTPS; there is no in-app signature check.

## Untrusted imports and media

Datasets and media arrive from outside the trust boundary through ingest, import and upload.

- **No archive extraction exists.** VisionSet never unpacks a zip or tar, so there is no
  zip-slip or archive-bomb path. Upload parts are written to `uploads/<digest>/<index>`; the
  client's filename is reduced to a safe name and never used as a path.
- **Path containment.** Format readers resolve every referenced path and refuse one outside the
  source (`contained`, `src/visionset/formats/_reading.py`; a link that stays inside the source
  keeps working). Directory ingest skips, unread, a symbolic link whose target is outside the
  directory, so a folder of such links ingests nothing
  (`src/visionset/kernel/services/ingest_service.py`). The check comes before the open, so it
  assumes nobody rewrites the source while it is read (see the known limits).
- **Caps.**

| Limit | Value | Where |
| --- | --- | --- |
| One document (COCO, COCO panoptic, CVAT, OpenLane, nuScenes) | 512 MiB | `MAX_DOCUMENT_BYTES` in each reader |
| One Create ML document | 256 MiB | `MAX_DOCUMENT_BYTES`, `formats/createml/reader.py` |
| One Pascal VOC XML or LabelMe JSON file | 128 MiB | `MAX_DOCUMENT_BYTES` in each reader |
| One Open Images box CSV, read a row at a time | 4 GiB, counted as it is read; every box it holds stays in memory until the import returns, so this cap is what bounds the reader's memory | `MAX_BOXES_BYTES`, `formats/open_images/reader.py` |
| Any other text annotation file (YOLO, KITTI, DOTA, MOT, Darknet, classification, label maps, the segmentation descriptor, the Open Images class file) | 128 MiB | `MAX_TEXT_BYTES`, `formats/_reading.py` |
| A TFRecord record | 512 MiB | `MAX_RECORD`, `formats/tfrecord/_wire.py` |
| A gzip TFRecord file, decompressed | 4 GiB per file | `MAX_DECOMPRESSED_BYTES`, `formats/tfrecord/reader.py` |
| All gzip TFRecord files one importer decompresses | 16 GiB total | `MAX_TOTAL_DECOMPRESSED_BYTES`, `formats/tfrecord/reader.py` |
| One part uploaded to a source-upload route | 4 GiB, bounds the staged copy; over it is `413 UPLOAD_TOO_LARGE` and the partial copy is removed | `MAX_PART_BYTES`, `server/uploads.py` |
| One request to a source-upload route (`POST /projects/{id}/sources/images`, `/point-clouds`) | 16 GiB, the whole body with its multipart framing; a declared `Content-Length` over it is refused with `413 UPLOAD_TOO_LARGE` before the body is read | `MAX_REQUEST_BYTES`, `server/uploads.py` |
| Files in one request to a source-upload route | 100,000; the part past it is refused with `413 UPLOAD_TOO_LARGE` as soon as its headers are read, and nothing is staged | `MAX_FILES_PER_REQUEST`, `server/uploads.py` |
| Chunked body to a source-upload route (no `Content-Length`) | the same 16 GiB: the body is counted as it arrives and refused with `413 UPLOAD_TOO_LARGE` once it passes the cap, so the temporary spool never holds more | `CappedUploadRoute` and `_counted`, `server/uploads.py` |
| Image dimensions | Pillow's default `MAX_IMAGE_PIXELS`, 89,478,485 pixels: a still declaring more than twice that (178,956,970) is refused as `UnsupportedMedia` before it is decoded; between the two, Pillow only warns | left untouched in `pillow_image_processor.py` |
| One still's bytes in a directory ingest | none; a file is read whole into memory before it is decoded | `_read_all`, `pillow_image_processor.py` |

Whole-file readers read through `read_capped`, which stops after the cap rather than trusting
`stat`, so a FIFO or a growing file cannot exceed it. A multipart body is spooled to a
temporary file before a handler runs; the source-upload routes use one such file for all the parts
of a request, so many parts do not use up file descriptors. On those routes the request cap is applied
while that body is read, so it bounds the spool as well as the copy VisionSet stages. The cap is
per request and applies before authentication, because route dependencies, the bearer check
among them, run after the body is read: it bounds what one request can make the server spool,
not what several concurrent ones can. `POST /video-imports/{id}/frames` is not one of these
routes; see the known limits below.

- **Parsers.** JSON readers refuse non-finite numbers; the CVAT reader refuses a `DOCTYPE` or
  entity declaration.
- **Residual.** Caps bound a single file, not the disk; an authenticated client can still fill it.
  Every reader returns the whole dataset at once, so peak memory follows the size of what is
  imported, up to the caps above.

## Authentication, bind address and CORS

- The server binds to loopback by default and sends no CORS headers; the cookie rule above covers
  the one cross-origin hole that absence leaves.
- Binding to a non-loopback address makes `visionset server` print a warning that the server
  speaks plain HTTP and that any token owns the workspace (`src/visionset/cli/server.py`).
- **Supported deployment boundary.** One workspace per server. Any valid token, and any session,
  is the whole workspace. TLS termination, a reverse proxy and network access control are the
  operator's. Multi-tenant hosting is not supported.

## Destructive operations

- Deleting a project or a batch needs `confirm=true`; without it the API answers
  `409 CONFIRMATION_REQUIRED` and changes nothing. Deleting a batch also deletes its images and
  their annotations, except images used by another batch, the dataset or a release. A `completed`
  batch cannot be deleted.
- The MCP surface hides every destructive tool unless started with the flag above.
- Other deletes (a connection, a recipe) are gated by authentication and by the batch-state rules
  by design. They destroy configuration, not labels or media.

## Secrets and redaction

| Secret | Handling |
| --- | --- |
| API token | shown once, stored as a SHA-256 digest |
| Session secret | `<workspace>/.ui-session`, mode `0600`; deleting it invalidates cookies |
| Inference credential | environment variable name only; value never stored or logged; process settings such as `PATH` and every `VISIONSET_`, `MLFLOW_` and `AWS_` name are refused as the name, but any other variable the process holds can be named unless `VISIONSET_INFERENCE_CREDENTIAL_ENVS` narrows the names to a list; never sent over plain `http` to a non-loopback host unless that host is operator-allowed |
| Tracking address and credentials | `MLFLOW_*` environment only; a URI with userinfo is refused; cleartext `http://` to a non-local host is refused while a credential is set; log filter redacts the address |
| Credential and redirects | an `Authorization` header is never carried to another origin |

## Telemetry

VisionSet sends none. The only outbound traffic is what an operator configures: a model endpoint,
model downloads, an MLflow server, and the browser's model fetch.

## Model downloads

Weights are fetched at a pinned commit, never a moving branch, and verified as described under
Hugging Face above.

## Supply chain

- **Cool-down.** A new release is not adopted until the ecosystem has had time to look at it
  ([CONTRIBUTING.md](../../CONTRIBUTING.md#adding-a-dependency-the-three-day-cool-down)).
- **Wheel contents.** `tests/packaging/test_wheel.py` fails if the wheel carries `.git/`, `.env`,
  key material (`.pem`, `.key`, `.p12`, `.pfx`), workspace data, tests or source maps.
- **Scans.** `.github/workflows/security-scans.yml` runs on every pull request, on pushes to `main`,
  weekly, on a published release and on demand:
  - `pip-audit` over the locked Python set (the wheel's dependencies, which include the inference runtime, and every optional extra), with
    environment markers removed so a package pinned only for another Python or platform is still
    audited, and a check that every pin was audited rather than skipped;
  - `pnpm audit --prod` once over the whole pnpm workspace: the three published packages, the app the
    wheel bundles, and `@visionset/browser-inference`;
  - a licence check of the Python set and of each of those five packages' production dependencies
    against the allow-list in `security/licences.toml` (`scripts/licence_audit.py`);
  - `gitleaks` over every commit on every ref the checkout fetches, from a release binary pinned by
    version and SHA-256, using only the default rules;
  - CycloneDX SBOMs for the wheel's locked Python set and for each of the five npm packages,
    checked to be CycloneDX with components, uploaded as a workflow artifact and attached to a
    published release.
- **Exceptions.** A finding is excused only by an entry in `security/exceptions.toml`, which needs an
  id in the scan's own format, a scope, an owner, a reason and an expiry no more than a year out; a
  licence id that is a glob must match a locked package. A lapsed or incomplete entry fails the scan
  (`scripts/security_exceptions.py`). For secrets, the scan fails if a `.gitleaksignore` or
  `.gitleaks.toml` is present and ignores `gitleaks:allow` comments, so no other way of excusing one
  exists.
- **Not a merge blocker yet.** The scans report on every pull request, but until the repository's
  ruleset lists them as required checks they do not stop a merge. Making them required is a
  repository setting, separate from this workflow.
- **Related checks.** `ci.yml` runs `actions/dependency-review-action` on pull-request diffs.
  GitHub's vulnerability alerts are enabled for the repository and also cover actions referenced by
  tag. The scans here are in addition to both.
- **Updating the scan tools.** `pip-audit`, `cyclonedx-bom` and `gitleaks` are pinned in the
  workflow's `env:` block, and Dependabot does not see those lines. To move one, choose a release at
  least as old as the cool-down (`bash scripts/cooldown.sh --days`), change the version (and, for
  gitleaks, the SHA-256 from that release's `gitleaks_<version>_checksums.txt`) and run the commands
  below before merging. The cool-down cut-off for the tools' own dependencies is
  `bash scripts/cooldown.sh --cutoff`, so it follows the one rule.

These scans are reproducible evidence that, on the day they ran, the named tools found nothing
unexcused in the named inputs. They are not an external certification, an audit by a third party or
a guarantee that no vulnerable, mislicensed or leaked thing exists. What they do not cover:

- **Advisory freshness.** `pip-audit` and `pnpm audit` read their advisory databases at run time. A
  vulnerability disclosed after a run is not known to it; the weekly run narrows that gap and does
  not close it.
- **Scope.** Development-only dependencies, the documentation site, container images and the
  versions of GitHub Actions themselves are not scanned by these jobs.
- **Reachability.** An advisory is reported whether or not VisionSet calls the affected code.
- **Licences are self-declared.** They come from PyPI and package metadata, not from reading the
  licence texts; a package that declares nothing fails unless excepted, and one that declares wrongly
  passes. Compatibility of a licence with VisionSet's own is not assessed. Nine Python packages that
  declare only the generic classifier "BSD License" are excused one by one, each against the upstream
  licence file or GitHub's licence API.
- **History scan limits.** `gitleaks` matches known token shapes and entropy heuristics, so it can
  miss a secret in an unfamiliar format and flags some harmless strings. It reads this repository's
  fetched commits only: not forks, issues, pull-request text, CI logs or artifacts.
- **SBOMs** list what the lockfiles resolve. They describe the dependency set, not the built wheel's
  or tarballs' bytes, and carry the same self-declared licence data.

## Severity triage

| Level | Meaning |
| --- | --- |
| S1 | Exploitable credential or data compromise in the default configuration |
| S2 | Exploitable only with a precondition (a non-default setting, an authenticated caller, a configured connection) |
| S3 | Hardening: no demonstrated exploit |

Policy: no known S1 at a release candidate; every S2 is fixed or carries a documented exception
with an owner; S3 findings are tracked.

## Known limits and accepted risks

| Limit | Severity | Owner |
| --- | --- | --- |
| An authenticated caller can aim an inference connection at loopback, a private range or any DNS name, including any `https` host on the internet, and name any process variable outside the reserved list as its credential, so that variable's value is sent there. Unspecified, link-local and the listed metadata addresses are refused, and a credential goes over plain `http` only to loopback, unless `VISIONSET_INFERENCE_ALLOWED_HOSTS` says otherwise; `VISIONSET_INFERENCE_CREDENTIAL_ENVS` closes the variable half. The resolved address is checked before the request resolves again, so DNS rebinding between the two is narrowed, not closed | S2 | maintainers, operator, [#1331](https://github.com/Robomous/VisionSet/issues/1331) |
| `POST /video-imports/{id}/frames` has no byte cap on its body, chunked or declared: Starlette spools the whole request before each frame's size is checked, so only a reverse proxy bounds it | S3 | maintainers, reverse proxy, [#1320](https://github.com/Robomous/VisionSet/issues/1320) |
| The parent `visionset` process runs with the caller's environment: with a relative `PYTHONPATH` entry set by the caller, a `visionset/` package planted in the working directory shadows the installed one there and runs. The server child is not affected (`python -P`). The precondition is the caller's own relative `PYTHONPATH`, which already makes every Python started there import the working directory, so it is rated S3 | S3 | maintainers, [#1320](https://github.com/Robomous/VisionSet/issues/1320) |
| The plugin launcher's `pip install` pins `visionset` only: its dependency closure is unpinned and unhashed, by decision ([#1334](https://github.com/Robomous/VisionSet/issues/1334)); no hashed lock of the closure ships for 1.0.0, an accepted limitation ([agent plugin launcher](#agent-plugin-launcher)) | S3 | maintainers, [#1320](https://github.com/Robomous/VisionSet/issues/1320) |
| The recorded model digest is taken, at download time, from the hub that serves the file | S3 | maintainers, [#1320](https://github.com/Robomous/VisionSet/issues/1320) |
| The source distribution ships the whole repository tree (tests, CI workflows, docker files, lockfiles, docs, frontend source) because the sdist excludes only `/agent-plugins` (`[tool.hatch.build.targets.sdist]`). It carries no secret and no workspace data (`workspace-data/` holds only a `.gitkeep`); the wheel holds only `visionset/` and its `dist-info` | S3 | maintainers, [#1320](https://github.com/Robomous/VisionSet/issues/1320) |
| The four npm packages (`@visionset/annotator`, `@visionset/media`, `@visionset/browser-inference`, `@visionset/ui-core`) ship source maps with `sourcesContent` and relative pnpm `node_modules` paths; no home-directory path of a developer is in them. Accepted for an open-source project | S3 | maintainers, [#1320](https://github.com/Robomous/VisionSet/issues/1320) |
| Twelve licence exceptions and six reviewed secret-scan false positives are carried in `security/exceptions.toml`, each with an expiry: the NVIDIA CUDA libraries the inference runtime pulls in on Linux are proprietary, `fsspec` declares no licence and nine packages declare only the generic "BSD License" classifier; the six secret-scan entries are gitleaks `generic-api-key` hits in history (test fixtures with made-up tokens, a `TokenRow` mapping entry, and this file's own quoted reason text), checked by hand | S3 | maintainers, [#1333](https://github.com/Robomous/VisionSet/issues/1333) |
| Time-of-check to time-of-use gaps remain: a format reader resolves a path and checks it against the source, and the reader or the import later opens it by name, so a link swapped in between by a local writer to the source directory is not caught. Closing it needs descriptor-based opens through every reader, the importer contract and the media copy, plus a per-platform check of what the descriptor names, so it is not done | S3 | maintainers, [#1320](https://github.com/Robomous/VisionSet/issues/1320) |
| A source directory that changes during an import or ingest is read as it is at each moment: a file added, removed or replaced mid-run is seen or missed, and nothing takes a snapshot first. Each file is still checked against the source when it is reached | S3 | maintainers, [#1320](https://github.com/Robomous/VisionSet/issues/1320) |
| Staged uploads under `uploads/<digest>/` are never deleted, by the decision in [workspaces.md](workspaces.md); only the `.staging-` and `.parts-` directories a killed request leaves are removed, at the next server start once 24 hours old | S3 | maintainers, [#1320](https://github.com/Robomous/VisionSet/issues/1320) |
| Exports into one directory are isolated by an advisory lock (`flock`) on the directory, held from its creation until the export returns, with shared locks on the directories above it so nested destinations conflict too ([releases.md](releases.md#the-destination-is-the-callers), [#1420](https://github.com/Robomous/VisionSet/issues/1420)): a competing export is refused before it writes, and a failed or cancelled one removes only what it wrote. Where the platform or file system cannot lock a directory (Windows, network file systems such as NFS), the export logs a warning and runs unreserved, and a failed export there can still remove another concurrent export's output in the same new folder. A writer that is not a VisionSet export ignores the lock. The caller is the same local user, never the workspace: an export inside the workspace is refused. `VISIONSET_EXPORT_MAX_FILES` and `VISIONSET_EXPORT_MAX_BYTES` bound recipe exports only | S3 | maintainers, [#1420](https://github.com/Robomous/VisionSet/issues/1420) |
| The locked `pillow` 13.0.0 has a published advisory, `GHSA-rr9w-vmjp-9cg9` (CVE-2026-137940): integer divide and modulo in `ImageMath` can crash the process. The fix ships in Pillow 13.1.0, scheduled for 2027-01-02, and VisionSet never calls `ImageMath`, so `security/exceptions.toml` excuses it until 2027-01-09; remove the entry once 13.1.0 is locked | S3 | maintainers, [#1993](https://github.com/Robomous/VisionSet/issues/1993) |
| `VISIONSET_UI_SESSION=always` and non-loopback binds rely on the operator's front door | S3 | operator |

## Release audit record

Audited base: `516e49ce` (`main` after [#1369](https://github.com/Robomous/VisionSet/pull/1369), which
added only a benchmark script, its test and docs, after the artifact audit at `c01635de`, the
commit of [#1372](https://github.com/Robomous/VisionSet/pull/1372)). The wheel is unaffected by it.

Re-verified at `5f646277` (`main` after 32 further commits). What changed in the audited surface:
the export budget and its preflight ([#1248](https://github.com/Robomous/VisionSet/issues/1248)),
the inference token handling and the offline-weights error ([#1317](https://github.com/Robomous/VisionSet/issues/1317)),
and the `pnpm` override that takes `cross-spawn` 7.1.0 for `GHSA-ghv9-86vm-4v8m`
([#1404](https://github.com/Robomous/VisionSet/pull/1404)). The `wheel-python-versions` CI job now also
checks the built files against `dist/SHA256SUMS` (`scripts/build_dist.sh`): that is the integrity of the
artifact CI built, not a statement of where it came from. Nothing else in the 32 commits changed a
control this page describes. Where a count below was re-taken at `5f646277`, it says so.

**Scope.** What the slices [#1332](https://github.com/Robomous/VisionSet/issues/1332), [#1335](https://github.com/Robomous/VisionSet/issues/1335), [#1331](https://github.com/Robomous/VisionSet/issues/1331), [#1333](https://github.com/Robomous/VisionSet/issues/1333) and [#1334](https://github.com/Robomous/VisionSet/issues/1334) shipped, plus an audit of the built
artifacts. The threat models behind them are [#1308](https://github.com/Robomous/VisionSet/issues/1308)
(the `visionset mcp` child imports from the working directory), [#1266](https://github.com/Robomous/VisionSet/issues/1266)
(plugin conformance and security CI) and [#1173](https://github.com/Robomous/VisionSet/issues/1173)
(optional MLflow tracking).

**Artifact audit.** Method and result:

- The wheel built from that commit has 331 files at `5f646277` (330 before the export budget): `visionset/` (325) and its `dist-info` (6); the new file is `kernel/domain/export_budget.py`. It
  has no `.map` file, tests, fixtures, `.env`, key material, workspace data or personal path. Two
  bundled browser files contain `/home/web_user`, the Emscripten default home, not a developer path.
- `METADATA` declares `Apache-2.0`. The `mlflow` extra is not required by
  default; the `local-inference` extra is an empty alias, and the inference runtime is a default
  dependency on the platforms that publish one.
- In a clean virtual environment with only the wheel installed, `python -I` imports `visionset`,
  `visionset.cli`, `visionset.server`, `visionset.mcp`, `visionset.formats` and
  `visionset.inference`, and none of `torch`, `torchvision`, `transformers`, `accelerate`,
  `huggingface_hub`, `mlflow`, `numpy`, `ultralytics` or `pycocotools` is in `sys.modules`.
- The four npm packages' packed contents were listed (`pnpm pack`) and their source maps
  read: built output, `package.json`, notices and licences, one stylesheet; no model weights or
  secrets. The tracked plugin bundle (`agent-plugins/`) holds the launcher runtime, manifests and skills; no weights or credentials.

**Tracking sends no raw data.** What optional MLflow tracking sends, and that it uploads no
artifact, image, annotation, weight, export archive, credential or absolute path, is stated once, in
[tracking.md](tracking.md#what-is-sent). The limit: no test asserts "no artifact upload" directly; the
an allowlist test covers the payload that is sent, and nothing in the adapter calls an artifact-upload API.

**Severity triage.** No known S1. Every S2 has an owner row in
[Known limits and accepted risks](#known-limits-and-accepted-risks).

**Docs reviewed, no change needed.** `auth.md`, `workspaces.md` (apart from the sweeper wording),
`tracking.md`, `mcp.md`, `cli.md`, `install.md`, `inference.md` and the decision
[an agent plugin wraps the installed CLI](architecture/decisions/an-agent-plugin-wraps-the-installed-cli.md)
were read against this page; each either links here for its threat model or states controls that
match it, and none contradicts the host and credential policy ([#1331](https://github.com/Robomous/VisionSet/issues/1331))
or the bootstrap and child-isolation decisions ([#1334](https://github.com/Robomous/VisionSet/issues/1334)).
The trust-boundary diagram was checked against the same: its inference-endpoint edge now says the host
policy applies.

**Limits of this review.**

- It is a self-review with reproducible checks (below). There was no external penetration test and
  there is no certification.
- The scans report; they are not merge blockers until the `main` ruleset requires them.
- No tool validates Mermaid syntax: `tests/docs/test_doc_snippets.py` ignores `mermaid` fences, and
  only the documentation site build renders them.

## Reproducing the checks

```bash
uv run pytest tests/security -q
uv run pytest tests/formats/test_reading_contained.py tests/kernel/test_ingest_service.py tests/cli/test_server.py tests/tracking/test_tracking_settings.py -q
uv run pytest tests/inference/test_integrity.py tests/formats/test_open_images.py tests/server/test_uploads.py -q
uv run pytest tests/inference/test_http_provider.py tests/kernel/test_inference_connections.py -q
uv run pytest tests/packaging/test_wheel.py -q   # needs a built wheel, see CONTRIBUTING.md
uv run pytest tests/architecture -q
uv run pytest tests/scripts/test_security_exceptions.py tests/scripts/test_licence_audit.py -q
```

The scans, from the repository root (uv 0.12.3, the Node in `.nvmrc`, pnpm from `packageManager`):

```text
python3 -m scripts.security_exceptions check

uv export --locked --no-emit-project --no-dev --all-extras --no-header -o requirements.txt
uv export --locked --no-emit-project --no-dev --all-extras --no-hashes --no-header -o requirements-nohash.txt
python3 -m scripts.scan_reports unmark requirements.txt audit
for layer in audit/layer-*.txt; do
  uvx --exclude-newer "$(bash scripts/cooldown.sh --cutoff)" pip-audit==2.10.1 \
    --requirement "$layer" --require-hashes --disable-pip -f json -o "${layer%.txt}.json"
done
python3 -m scripts.scan_reports pip-audit-report audit
python3 -m scripts.licence_audit python requirements-nohash.txt

pnpm install --frozen-lockfile
pnpm audit --prod
python3 -m scripts.licence_audit npm

python3 -m scripts.security_exceptions ignore secret > gitleaks.ignore
gitleaks git --redact --config security/gitleaks.toml --ignore-gitleaks-allow \
  --gitleaks-ignore-path gitleaks.ignore .   # gitleaks 8.30.1
```

`gitleaks` is the release binary from `github.com/gitleaks/gitleaks/releases`; the workflow checks
its tarball against the SHA-256 recorded in `security-scans.yml`. The SBOM commands are in the
workflow's `sbom` job. Add `--ignore-vuln <id>` or `--ignore <GHSA>` only for an id that has a non-expired
entry in `security/exceptions.toml`.

`tests/security/` holds the session-origin, input-limit and credential-redirect tests. This is a
self-review: it shows these controls behave as described, not that no other flaw exists.
