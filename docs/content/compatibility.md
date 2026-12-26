# Backwards compatibility

What a user of the SDK, the REST API, the CLI or MCP may rely on across releases, what counts as
a breaking change, and what a change owes before it merges. The snapshots below make the policy
a test rather than a promise: an unannounced change to a public surface fails CI.

## What is public

| Surface | Public means | Pinned by |
| --- | --- | --- |
| **SDK** | The service classes exported from `visionset.kernel.services` (`__all__`), their public methods and properties, the exceptions in `visionset.kernel.errors`, and `visionset.kernel.error_codes`. | `tests/fixtures/public_surface/sdk.json` |
| **REST API** | The operations, parameters, request bodies and response bodies in [`openapi.json`](../../openapi.json). | `openapi.json` and `tests/server/test_openapi_contract.py` ([api.md](api.md)) |
| **CLI** | Every command path, argument, option, its type, default, choices and flag-ness, as `visionset --help` lists them. Exit codes, and the document each `--json` command prints and its refusal, nested fields included. | `tests/fixtures/public_surface/cli.json` and `cli_json.json` |
| **MCP** | Tool names and their input schemas, the default read/write/destroy annotation, and the whole structured result each tool declares: nested fields, their types, nullability and requiredness, list items, and the refusal alternative. | `tests/fixtures/public_surface/mcp.json` and `mcp_outputs.json` |
| **Error codes** | The `code` on every refusal, on every surface. | [error-codes.md](error-codes.md), which is generated |

Anything else is **not** public and may change in any release without notice: underscore-prefixed
names, the rest of `visionset.kernel` (domain models, ports, adapters), `visionset.server`,
`visionset.cli`, `visionset.mcp` and the other packages as Python imports, the wording of an
error message or a tool description, the browser app's markup and routes, and anything not in the
snapshots above. Code that imports an internal module is on its own.

A new documented entry point is not public until a snapshot lists it; regenerating the snapshots
is what makes it so.

## What is breaking

| Breaking | Not breaking |
| --- | --- |
| Removing or renaming a service, method, command, option, tool, parameter, route or error code. | Adding a service method, command, option, tool or route. |
| Making an optional parameter required, or adding a required one. | Adding an optional parameter with a default that keeps today's behavior. |
| Narrowing a parameter type or an accepted value set, or changing a default so a call without it behaves differently. | Widening a parameter type or an accepted value set. |
| Changing or removing a field of a response or a `--json` shape, or changing its type. | Adding a response field: clients ignore unknown keys ([api.md](api.md)). A vocabulary marked `x-visionset-open` may gain members. |
| Changing the `code` a given refusal carries, or the exit code a command ends with. | Adding an error code. |
| Refusing something that used to succeed. | Making something that used to be refused succeed. |

Branch on an error `code`, never on its sentence ([error-codes.md](error-codes.md)). The sentence
is prose and may be reworded.

## Versions

The repository-root `VERSION` is the single source of truth, in PEP 440 form, and the npm
packages carry the equivalent semver (see CONTRIBUTING.md).

- **Before 1.0.0** (today's `0.x` releases), a breaking change may land in any release. It
  still has to be announced: a [release-note fragment](../../CONTRIBUTING.md#release-notes), a regenerated snapshot in the same change,
  and, where an alias is cheap, the deprecation window below.
- **From 1.0.0**, a breaking change ships only in a major version, after a deprecation window
  in an earlier release. A minor adds, a patch fixes.

## Deprecation

A renamed or retired name keeps working for **one release** after the release that renames it,
and says so: the CLI prints a deprecation line on stderr naming the current name. The
`yolo` format name, now `ultralytics`, is the worked example: it has been removed, and every
surface refuses it naming the replacement ([cli.md](cli.md), [releases.md](releases.md)).
REST and MCP responses carry no deprecation text, because a response has no field for one; their
alias is documented in the page that owns the route ([api.md](api.md)) and in a `deprecated`
release-note fragment. The following release removes the alias, announced in a `removed` fragment.

## Error codes

A code, once published, names one refusal for good. The set grows; a code is not renamed, reused
for something else or silently dropped. A removal follows the deprecation window above.
`error-codes.md` is generated from the kernel's own tables, so a code cannot be added without the
reference showing it.

## Persistence

A workspace written by one release opens in every later one: migrations run forward, on open,
after a backup of the file. There is **no downgrade**: a workspace a newer build has
migrated is refused by an older one with `WorkspaceFormatTooNew`
([what that looks like](recovery.md#opening-a-migrated-workspace-with-an-older-visionset)). The way
back is the pre-migration backup ([rolling an upgrade back](recovery.md#rolling-an-upgrade-back)).
SQLite is the only supported database in 0.3.1
([SQLite boundary](architecture/backend/sqlite-boundary.md)). See
[persistence.md](persistence.md#migrations-and-format_version).

## How the snapshots enforce this

`scripts/export_public_surface.py` writes `tests/fixtures/public_surface/{sdk,cli,mcp}.json`
from the code itself: names, parameter kinds, annotations, defaults, choices and input schemas,
never prose. `tests/surfaces/test_public_surface_snapshots.py` regenerates each in process and
compares it, so a drifted surface fails with the command to run.

In `cli.json` a parameter lists `secondary_opts`, `required`, `multiple`, `nargs`, `envvar`,
`is_flag` and `hidden` only when the value is not its default (`[]`, `false`, `1`, `null`), so an
absent key means the default.

Two more files pin what the surfaces answer:

- `mcp_outputs.json` holds every tool's output schema as the server publishes it, with and
  without the destructive tools registered. A shape several tools share is written once under
  `$defs` and referenced by name.
- `cli_json.json` holds the contract of every command that offers `--json`, and the refusal
  document every one of them prints. It is derived from the type each command's document
  already has (a `visionset.wire` shape, the matching MCP result, or a document only the CLI
  prints, declared in `visionset.cli._shapes`), named per command in the script's `CLI_JSON`.
  A command whose output is not a document of its own is listed with a reason instead: the
  release manifest is streamed as stored, so it is `transport`. The pre-label commands'
  report is listed as `undeclared` until it has a type. Adding `--json` to a command that
  `CLI_JSON` does not name fails generation.

Both drop descriptions, titles and examples, and sort lists whose order carries no meaning,
such as `required`, `enum` and the alternatives of `anyOf`. Rewording a tool description or a
docstring therefore changes neither file. A property whose *name* is `description` or `title` is
a field and stays. Because each test compares against the committed file rather than against a
schema generated now, an implementation and its declared type that change together still fail.

A change to a public surface therefore:

1. Regenerate with `uv run python scripts/export_public_surface.py` and commit the diff. The
   diff is what a reviewer reads, and removed or changed lines are the breaking ones. In
   `mcp_outputs.json` and `cli_json.json`, a new property in a result is additive. These are
   breaking: a removed or renamed property, a changed `type`, a name added to `required` in an
   input or removed from it in a result, a `null` alternative added to a result field, and an
   `enum` that loses a member. A shared shape renamed under `$defs`, with the same body, is not
   a change to the wire.
2. Add a [release-note fragment](../../CONTRIBUTING.md#release-notes) in `changelog.d/` under
   `added`, `changed`, `deprecated` or `removed`.
3. If it is breaking, follow the version and deprecation rules on this page, and say in the
   fragment what a caller must do instead.

Regenerating to make a red test pass, without the other two, is the failure this policy exists
to prevent. REST is gated the same way by `openapi.json`; do not hand-edit it ([api.md](api.md)).

## Known asymmetries

The surfaces deliberately do not offer the same operations. [surfaces.md](surfaces.md) lists
them, and `tests/surfaces` pins them by name. A gap there is a stated limit, not a compatibility
promise: closing one is an addition.
