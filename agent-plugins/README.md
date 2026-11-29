# Agent plugins

This tree packages VisionSet as a plugin for coding-agent clients. The plugin starts the
local `visionset mcp` server and ships end-user skills; it holds no dataset logic. The rule,
and what it rules out, is
[An agent plugin wraps the installed CLI](../docs/content/architecture/decisions/an-agent-plugin-wraps-the-installed-cli.md).

## Three things called "plugin" or "skill"

| What | Where | Who it is for |
| --- | --- | --- |
| Entry-point plugins: `visionset.formats`, `visionset.preprocessing`, `visionset.providers` | `pyproject.toml`, installed Python distributions | VisionSet itself, at runtime |
| Maintainer skills | `.agents/skills/`, linked per tool by `scripts/setup_agents.sh` | agents working on this repository |
| The agent plugin and its end-user skills | this tree | people using VisionSet from an agent client |

`setup_agents.sh` never links a skill from this tree, and nothing here is loaded by the
Python distribution.

## Layout

| Path | What it is |
| --- | --- |
| `metadata.json` | The one hand-edited source of the plugin's metadata, including the compatibility range `=={VERSION}` |
| `packages/visionset/` | The plugin root. Every client installs this directory, and nothing outside it |
| `packages/visionset/.claude-plugin/plugin.json`, `.mcp.json` | Claude Code manifest and server declaration, **generated** |
| `packages/visionset/.codex-plugin/plugin.json`, `codex.mcp.json` | Codex manifest and server declaration, **generated** |
| `packages/visionset/runtime/` | The launcher, standard library only; `bundle.json` in it is **generated** and carries the rendered compatibility range |
| `packages/visionset/runtime/launch.py` | The command both clients run (`python3 -I runtime/launch.py`): a prelude that parses on any Python 3, which refuses a Python older than 3.11 and runs `launcher.py` |
| `packages/visionset/runtime/launcher.py` | Finds or builds the runtime within a bounded time, re-checks it and supervises `visionset mcp` |
| `packages/visionset/runtime/discover.py` | Finds a compatible installed `visionset`: the `VISIONSET_PLUGIN_EXECUTABLE` override, then user, project and plugin-cached installs |
| `packages/visionset/runtime/bootstrap.py` | Builds the plugin-owned runtime when discovery finds nothing: a private virtual environment under the plugin's data directory, populated by its own pip with the pinned `visionset` |
| `packages/visionset/skills/` | End-user skills, shared by every client |
| `schemas/` | Hand-written schemas for the files the generator emits, each citing its source |
| `tools/` | `render_manifests.py` (generator), `validate_manifests.py` (schema and containment check) |
| `tests/` | Contract tests; they run on a bare interpreter and never import `visionset` |

## Working on it

The version is never written here. It is the repository `VERSION`, mapped to semver the
way the frontend packages map it (`0.0.1b4` is `0.0.1-beta.4`).

```bash
python3 agent-plugins/tools/render_manifests.py          # after editing metadata.json or VERSION
python3 agent-plugins/tools/render_manifests.py --check  # exit 1 when a generated file is stale
python3 agent-plugins/tools/validate_manifests.py
bash scripts/check.sh agent-plugins                      # the tests, ruff and mypy, as CI runs them
```

Never edit a generated file by hand; change `metadata.json` or the generator and render again.

## The plugin-owned runtime

`bootstrap.py` keeps its state under one data root: `VISIONSET_PLUGIN_DATA`, else
`CLAUDE_PLUGIN_DATA`, else the user's data directory followed by `visionset-agent-plugin`.

| Path under the data root | What it is |
| --- | --- |
| `runtimes/<base>-r<n>/venv/` | One generation's virtual environment, where `<base>` is `<version>-py<MAJOR><MINOR>-<tag>`. Created in place and never moved. A broken generation is superseded by `-r<n+1>`, never rebuilt in place, and a generation holding any `ready.json` is never removed. One whose data root moved is superseded too. At most five directories per base |
| `runtimes/<base>-r<n>/.owner`, `runtimes/<base>-r<n>/ready.json` | The ownership marker, written first, and the readiness sentinel, written last |
| `runtimes/.trash-<base>-*` | An unpublished generation moved aside before removal |
| `locks/<base>.lock` | The cross-process lock, inherited by every process that writes into a generation |
| `logs/<base>.log` | Redacted output of every setup step, mode 0600 |

| Variable | Effect |
| --- | --- |
| `VISIONSET_PLUGIN_DATA` | Absolute data root, for operators and tests |
| `VISIONSET_PLUGIN_NO_BOOTSTRAP` | Any value except `0`, `false`, `no` or `off` refuses to create a runtime and prints the manual `pipx install` command instead |
| `PIP_INDEX_URL`, `PIP_EXTRA_INDEX_URL`, `PIP_FIND_LINKS`, `PIP_NO_INDEX`, `PIP_CONFIG_FILE` and the other allow-listed index and network variables, `pip.conf`, netrc | Honoured as pip honours them. Every other `PIP_*` variable is dropped, and a `pip.conf` that sets `target`, `prefix`, `root`, `user` and similar fails setup with `BAD_PIP_CONFIG` |

A `VISIONSET_PLUGIN_DATA` inside the project is refused, even when the project is the home
directory; `CLAUDE_PLUGIN_DATA` and the OS default under home are accepted there. After
`GENERATIONS_EXHAUSTED`, remove the superseded `runtimes/<base>-r*` directories by hand.

The rules, and what the tests prove, are in the decision record's "Settled by bootstrap"
section. The real-install tests run on Linux, and one of them builds this checkout's wheel with
`uv build`.

## The launcher

`launch.py` never writes to stdout, which belongs to the MCP protocol; its messages and
bootstrap's progress go to stderr, where clients keep a server's log. It never passes
`--workspace` or `--allow-destructive`. The server gets `PYTHONSAFEPATH=1`, so a module
planted in the project directory is never imported.

| Exit | Meaning |
| --- | --- |
| 2 | Unsupported OS (anything but Linux and macOS, so Windows too), Python older than 3.11, or an unknown argument |
| 3 | No runtime: none found, bootstrap failed or was turned off, another start's build held the lock for 300 s (`LOCK_TIMEOUT`), the start deadline passed, or the chosen file changed before it started |
| 4 | `VISIONSET_PLUGIN_EXECUTABLE` cannot be used; nothing else is tried |
| 5 | `runtime/bundle.json` is damaged; reinstall the plugin |
| other | The server's own status, 128 plus the signal number when a signal ended it |

Run `python3 -I <plugin root>/runtime/launch.py --prepare` once to build the runtime ahead of
time. A first build can take longer than a client waits. A normal start gives up on its own
after the launcher's start deadline (2010 s), stopping its pip, and Codex waits up to the
2100 s the declaration asks for, which the generator derives from that deadline. Claude Code
waits `MCP_TIMEOUT` milliseconds (30000 by default), which only the user can raise.

**Which workspace.** The usual rule applies (`VISIONSET_WORKSPACE`, then the nearest workspace
at or above the server's working directory). Claude Code starts the server in the project, so
a workspace there, or above it, is found. Codex starts it in the plugin's own directory, which
says nothing about the project and is never searched, so Codex users set `VISIONSET_WORKSPACE`
to the workspace's absolute path in the environment Codex runs in; the launcher says so on
stderr when it is missing.

**The override.** `VISIONSET_PLUGIN_EXECUTABLE` is used only when it is absolute; it, and the
file it links to, lie outside the checkout of the named project and of the directory the client
started in; it is a regular executable file; and it, every directory above the file and above
the link up to the root, and every symbolic link on the way, is owned by you or root, carries
no POSIX access list, and is writable by no one else. Your group may write when no other account
belongs to it (the per-user groups of Ubuntu's `002` umask), not when it is shared, like macOS's
`staff`. A directory with the sticky bit, like `/tmp`, may be writable by everyone, but its owner
is still checked. Access lists cannot be read on macOS, so there none is assumed. No binary inside the project's checkout is ever run otherwise, because no client
tells a server that the project is trusted.

**Codex passes a server almost nothing.** Its declaration names, in `env_vars`, the variables
the plugin reads: `VISIONSET_WORKSPACE`, the `VISIONSET_PLUGIN_*` variables, the proxy
variables and bootstrap's `PIP_*` allow-list. Anything else the server needs, such as MLflow
settings, goes into your own Codex configuration.

**A manual `visionset` server as well as the plugin.** In Claude Code the manual entry hides the
plugin's server only when both commands are identical; otherwise both run. In Codex a trusted
project's `[mcp_servers.visionset]` replaces the plugin's. Keep one of the two.
