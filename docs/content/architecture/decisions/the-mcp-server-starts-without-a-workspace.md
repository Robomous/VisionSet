# The MCP server starts without a workspace

Status: **accepted** ([#1457](https://github.com/Robomous/VisionSet/issues/1457)). Amends the
[MCP guide](../../mcp.md)'s earlier rule that workspace creation is never offered to an agent.

## The rule

**`visionset mcp` starts when the place it resolves holds no workspace yet, and one tool,
`init_workspace`, creates the workspace there.** Three consequences hold together:

- **A server that exits is a failure the client remembers.** Claude Code reports a server that
  exits as failed, shows none of its stderr, and caches the failure for fifteen minutes, so
  "not a workspace, run `visionset init`" never reached the agent and a `visionset init` run
  afterwards changed nothing. The server therefore never exits for this reason. Every other tool
  answers `NOT_A_WORKSPACE`, whose hint names `init_workspace`, and a call made after the
  workspace exists works with no restart, because the server opens the workspace per call.
- **The pre-flight open stays for everything that is not "nothing there".** A workspace that
  exists is still opened (and migrated) before the server starts, and a path that is a file, a
  backup, a corrupt database or a workspace from a later version still ends at a terminal with
  one sentence at exit 1. `WorkspaceService.is_absent` is the kernel's one test for "nothing
  there": a missing path, or a directory with neither a database nor a backup manifest.
- **`init_workspace` takes no path.** The server has no workspace parameter by design, and an
  agent has no way to know a path. It creates the workspace the server resolved
  (`VISIONSET_WORKSPACE`, `--workspace`, or the project directory), through the same
  `WorkspaceService.init` that `visionset init` calls, so the kernel's refusals are unchanged:
  anything but a missing or empty directory is `WORKSPACE_NOT_EMPTY`, and a workspace that
  exists is `WORKSPACE_ALREADY_EXISTS`. A project directory that holds files is therefore
  refused, and the person points `VISIONSET_WORKSPACE` at a new directory instead.

## Why creation is allowed now

The earlier rule withheld creation because tokens are a privilege-escalation primitive and
`init` was assumed to be one of the same kind. It is not: creating an empty workspace in an empty
directory the person started the server in grants no access to anything that exists, writes
nothing outside that directory, and is undone by deleting it. Tokens stay never offered.

## Not chosen

- **A launcher that only prints the CLI's message.** The client drops it, so this fixes nothing
  a user sees. The launcher is unchanged and still passes the server's stderr through.
- **A `path` argument.** It would put a location an agent guessed into a write, and the server
  would have to remember it between calls, which per-call opening exists to avoid.
- **A separate status tool.** `NOT_A_WORKSPACE` already says what is missing and what to call.
