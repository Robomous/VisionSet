# server

[`src/visionset/server/`](../../../../src/visionset/server/) is FastAPI over the
kernel. A handler resolves a workspace, calls one or two services, and shapes the
answer. It decides no domain rule, and it interprets no error.

## A request

```mermaid
sequenceDiagram
    participant C as Client
    participant R as route
    participant D as dependencies
    participant S as kernel service
    participant E as error handler

    C->>R: HTTP request
    R->>D: WorkspaceDep
    D-->>R: open WorkspaceService
    R->>S: one call
    alt the domain accepts
        S-->>R: domain value
        R-->>C: 200, a wire model
    else the domain refuses
        S-->>E: VisionSetError
        E-->>C: 4xx, ErrorBody{code, message, …}
    end
```

The refusal path is the point. A route never catches a domain error and never
translates one: it raises, and the handlers `create_app()` installed turn every
`VisionSetError` into an `ErrorBody` with a stable `code`. The status mapping is
one table, `ERROR_RULES` in
[`errors.py`](../../../../src/visionset/server/errors.py), and the code and
`detail` come from the kernel's
[`error_codes.py`](../../../../src/visionset/kernel/error_codes.py), so a code
cannot be invented at a call site and the CLI and MCP publish the same one.

## What is in the package

| Module | Holds |
| --- | --- |
| [`main.py`](../../../../src/visionset/server/main.py) | `create_app()`, the static bundle mount, the SPA deep-link fallback |
| [`routes/`](../../../../src/visionset/server/routes/) | one module per resource - projects, schemas, sources, ingest, video imports, video ingests, batches, jobs, annotations, assets, datasets, releases, formats and export targets, preprocessing recipes, background jobs, inference, tracks, geometries, the composed home summary, the provider listing, the read-only process settings - plus `_prelabel.py`, the shared pre-label launch logic, which carries no router |
| [`models.py`](../../../../src/visionset/server/models.py) | the pydantic request and response models `openapi.json` is generated from, except the inference ones |
| [`inference_models.py`](../../../../src/visionset/server/inference_models.py) | the inference wire models: providers, connections, suggestions, detections and the runtime profile. Split out of `models.py` so the inference contract grows on its own; the pre-label wire models are due to move here when #1490 to #1492 land, and `models.py` can become a package later |
| [`page.py`](../../../../src/visionset/server/page.py) | the `Page` envelope every collection answers with, shared by both wire-model modules |
| [`errors.py`](../../../../src/visionset/server/errors.py) | `ERROR_RULES` - every domain error's status, with its code from the kernel |
| [`dependencies.py`](../../../../src/visionset/server/dependencies.py) | which workspace a request serves, and the bearer-token gate |
| [`session.py`](../../../../src/visionset/server/session.py) | the cookie the server issues to the page it served |
| [`uploads.py`](../../../../src/visionset/server/uploads.py) | staging multipart bytes under a digest of the part set, so a path exists for `SourceService` to register, and refusing a part past `MAX_PART_BYTES` or a body past `MAX_REQUEST_BYTES` or `MAX_FILES_PER_REQUEST` with a 413 |

## `openapi.json` is a committed artifact

[`openapi.json`](../../../../openapi.json) at the repository root is generated from
these models and **committed**. It is the contract two things are built from: the
TypeScript client in `frontend/ui-core/src/generated/`, and any third-party
program. Regenerate it with

```
uv run python scripts/export_openapi.py
```

and commit the diff. A CI drift gate fails when the file and the application
disagree, which is what makes a wire change a reviewable event rather than
something a client discovers.

Handlers are `def` rather than `async def` throughout: every kernel call
underneath is a blocking SQLite call, and a coroutine would run it on the event
loop.

## Related

[`docs/content/api.md`](../../api.md) is the REST surface itself - the conventions, the
error body, what decides 404 / 409 / 422, and which codes are worth retrying.
[`docs/content/auth.md`](../../auth.md) covers tokens and the one identical 401.
