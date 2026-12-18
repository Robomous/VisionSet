# An agent plugin wraps the installed CLI

Status: **accepted** ([#1256](https://github.com/Robomous/VisionSet/issues/1256), the foundation
of the agent-plugin epic [#1255](https://github.com/Robomous/VisionSet/issues/1255)).

## The rule

**An agent plugin is a thin, generated adapter around one canonical bundle, and the bundle does
one thing: find or provision a compatible `visionset` and run `visionset mcp` over stdio.** It
adds no tool, no business rule and no transport of its own. Six consequences hold together:

- **One subtree, one direction.** Everything lives under `agent-plugins/`. Provider directories
  depend on `packages/visionset/`, which depends on nothing but the `visionset` command line.
  Nothing there imports a `visionset` Python module, and nothing under `src/visionset/` refers to
  `agent-plugins/`, so the kernel-purity contracts are untouched and the subtree can be removed
  without touching the distribution. These are not Python entry-point plugins
  (`visionset.formats`); the two share a word and nothing else.
- **One metadata file, no hand-written version.** `agent-plugins/metadata.json` holds the name,
  description, license, repository, publisher and compatibility range. Provider manifests and
  marketplace entries are generated from it and from the repo-root `VERSION`, which stays the
  only place a version is edited. A drift check re-renders and fails on any difference.
- **Resolution order is fixed.** An explicit operator override; a compatible user installation;
  a compatible project installation; a plugin-owned cached runtime; and only then a bootstrap
  into a private virtual environment, built from a local Python 3.11 or newer with that
  environment's own `python -m pip`. A compatible install is one whose version falls inside the
  range in `metadata.json`.
- **The runtime never reaches past its own directory.** It does not modify an existing
  environment, install GPU extras, use elevated privileges, relocate a created virtual
  environment, send telemetry or serve MCP remotely. State lives in a per-version directory under
  the provider's plugin-data location, or the user's data directory when none is given; never in
  a workspace and never in the installed plugin directory.
- **The server's posture is the CLI's.** The launcher passes the workspace through and leaves
  precedence (`--workspace`, `$VISIONSET_WORKSPACE`, nearest workspace) to `visionset mcp`. It
  adds no `--allow-destructive`; a user opts in through the same flag or variable as without a
  plugin.
- **Support is claimed per client, from evidence.** Claude Code and Codex (CLI and local
  desktop) are the primary targets. Gemini CLI is a thin generated adapter shipped as a release
  archive; Copilot CLI is claimed only as documented and install-verified, with no adapter of its
  own. Cursor and OpenCode get a documented MCP-only fallback, never a native claim. A
  client or platform without a passing conformance run is documented as untested.

## What it rules out

- A second implementation of any tool, resolver or workspace rule inside a plugin.
- A version typed into a manifest, or a manifest edited by hand under a provider directory.
- Installing into, upgrading or repairing an environment the plugin did not create.
- A compiled launcher before the simplest portable approach has been shown not to work.
- Generated manifests that are not validated against a pinned schema; a provider's schema moving
  is a deliberate re-vendor, never a silent fetch.
- Shipping the maintainer skills in `.agents/skills/` to users. Workflow and setup skills for
  users live in the bundle and are separate.
- Advertising a client, platform or provider feature that no test exercised.

## Why

A plugin that carries its own logic forks the product: the MCP contract, the workspace rules and
the safe defaults already have an owner, and a second copy drifts from it silently. A plugin
that mutates the environment it finds trades a convenient install for a broken data-science
setup. Fixing the direction and the order here lets the discovery, bootstrap, launcher, skills
and provider packages be built and reviewed independently against one contract, and lets the
release gate say exactly what was proven.

## Settled here, left to later work

The tree, the metadata source and the dependency direction are decided. The compatibility range
and the minimum client versions are recorded when the provider packages observe real behaviour,
and are not guessed here. The legal publisher string is taken from package metadata
(`Robomous`) and confirmed before it reaches a manifest. The launcher shape is decided by
its own work package, and external directory submissions are a later, non-blocking step.

## Settled by the spike

Checked on 2026-11-27 with Claude Code 2.1.332 and Codex CLI 0.155.1 on Linux x86_64. A stub
plugin with this layout was installed through each client's own marketplace commands and
answered a real MCP call. Where this section and the rule above differ, this section holds.

- **The manifests sit in the bundle root.** Both clients copy a plugin into their own cache and
  load only that copy. A symlink leading out of the root is dropped from the copy, and
  `claude plugin validate` refuses a `..` path. A provider directory therefore cannot depend on
  a sibling package. `.claude-plugin/plugin.json` and `.codex-plugin/plugin.json` are generated
  into `agent-plugins/packages/visionset/`, which is the one plugin root.
  `agent-plugins/tools/validate_manifests.py` refuses a symlink in the root, and refuses any path
  a generated file names that does not exist inside the root.
- **One server declaration per client.** Claude Code substitutes `${CLAUDE_PLUGIN_ROOT}` in a
  server's arguments and starts the server in the project directory. Codex substitutes no
  variable and resolves `cwd` against its cached copy of the root. The generator writes
  `.mcp.json` for Claude Code and `codex.mcp.json` (with `cwd: "."`) for Codex. No generated
  declaration contains `--allow-destructive`.
- **Codex starts the server in the plugin root, not the project.** The launcher cannot take
  the workspace from its working directory there.
- **Version spelling.** Both clients accepted any version string, including `0.0.1b4`.
  Manifests carry `VERSION` in the frontend packages' semver spelling (`0.0.1-beta.4`). The
  compatibility range in `metadata.json` is written `=={VERSION}`, so for now it is exactly the
  current version. The generator renders it into `runtime/bundle.json`, because the clients do
  not copy `metadata.json`, which sits outside the root.
- **Schemas.** Neither client publishes a schema for the files this bundle emits. The published
  Agent Plugins schema describes a root `plugin.json` that this bundle does not write. The
  pinned schemas are therefore hand-written under `agent-plugins/schemas/`, and each one names
  its source.
- **Plugin data and startup.** Claude Code gives the server `${CLAUDE_PLUGIN_DATA}`, while Codex
  0.155.1 gives it no data directory. Codex waits 30 seconds for a server by default and honours
  `startup_timeout_sec` in the plugin's declaration. Claude Code reads `MCP_TIMEOUT`, which the
  user sets.

`layout` means only the stub check above passed. `launched` means VisionSet itself was started
through that client by the launcher and answered a real `tools/list` (see "Settled by the
launcher"). `installed` means that, and also that the plugin was installed from the repository
marketplace and the client itself made a real `tools/call` against a temporary workspace (see
"Settled by the marketplaces"). `listed` means the client installed the plugin from the
repository marketplace or release archive and offered its skills, and nothing else was observed.

| Client | Linux x86_64 | Linux arm64 | macOS arm64 | macOS x86_64 | Windows x86_64 |
| --- | --- | --- | --- | --- | --- |
| Claude Code | installed | untested | untested | untested | untested |
| Codex CLI | installed | untested | untested | untested | untested |
| Codex desktop | untested | untested | untested | untested | untested |
| Copilot CLI | listed | untested | untested | untested | untested |
| VS Code Copilot | untested | untested | untested | untested | untested |
| Gemini CLI | listed | untested | untested | untested | untested |
| Cursor, OpenCode (MCP-only) | untested | untested | untested | untested | untested |

Several things are left to later work: the data directory used when a client gives none, the
version a plugin-created runtime installs, how the launcher finds the project under Codex, and
the interpreter command on macOS and Windows.

## Settled by discovery

[#1257](https://github.com/Robomous/VisionSet/issues/1257) implemented the first four steps of
the resolution order in `runtime/discover.py`, and its contract tests hold each rule below.

- **The override is `VISIONSET_PLUGIN_EXECUTABLE`**, an absolute path to the console script.
  An empty value counts as unset. It is checked like any candidate, and when it fails discovery
  reports why and tries nothing else.
- **A candidate's tier comes from where it was found**, never from where a link resolves. A
  `PATH` directory is a project one when it lies inside the checkout or is the scripts directory
  of an active `VIRTUAL_ENV`, a non-base `CONDA_PREFIX` or `UV_PROJECT_ENVIRONMENT`; every other
  absolute `PATH` directory, and the pipx, uv tool and `pip --user` locations, is a user one. A
  user install therefore wins with a project environment first on `PATH`. Relative `PATH`
  entries are not searched.
- **The checkout** is the nearest directory above the project holding `.git` (a directory or a
  worktree's file), else the nearest holding `pyproject.toml`, `.venv` or `venv`, else the
  project itself. A submodule's checkout extends to its superproject, and a marker at the
  filesystem root is ignored. For a project below the home directory the walk stops below home,
  so a dotfiles repository does not turn `~/.local/bin` into a project; a project at home is its
  own checkout. Paths are compared without case on macOS and Windows.
- **No binary inside the checkout is run unless the host trusts the project**, whatever tier
  found it: a home, pipx or cache directory inside the checkout is gated too. The launcher
  supplies that verdict. The override is exempt, and an activated environment outside the
  checkout needs no trust.
- **A candidate is accepted after two probes**, `--version` inside the range and `mcp --help`
  exiting 0. Probes take an argument list and no shell, close stdin, drop
  interpreter-steering variables such as `PYTHONPATH` and `PYTHONSTARTUP`, capture and cap output, and are killed at
  a timeout, with their process group on POSIX. On Windows only `visionset.exe` runs, a `.cmd`
  or `.bat` shim is refused because it needs a shell, and a drive-relative `PATH` entry is not
  searched. Every skip reason is redacted: no user's home directory, no value of a secret-named
  variable, and no credential in a URL, header, key-value pair, flag or common token shape.

Known limits. On Windows a timeout kills only the probe process, not its descendants. The
launcher runs a path that was probed moments before, and a binary replaced in between is not
re-checked. The override is trusted, so the launcher work
([#1259](https://github.com/Robomous/VisionSet/issues/1259)) has to confirm that no host lets
project-scoped configuration set `VISIONSET_PLUGIN_EXECUTABLE`.

## Settled by bootstrap

[#1258](https://github.com/Robomous/VisionSet/issues/1258) implemented the last step of the
resolution order in `runtime/bootstrap.py`. Its contract tests hold each rule below. The tests
that use real processes, real virtual environments and a real pip run on Linux only. Windows and
macOS behaviour is covered by fakes, not by a run on either system.

- **Where state lives.** The data root is `VISIONSET_PLUGIN_DATA` (absolute, or setup fails),
  else `CLAUDE_PLUGIN_DATA`, else `$XDG_DATA_HOME` or `~/.local/share`, `~/Library/Application
  Support` on macOS, or `%LOCALAPPDATA%` on Windows, each followed by `visionset-agent-plugin`.
  Setup refuses a root inside the installed plugin. A root named by `VISIONSET_PLUGIN_DATA`, the
  operator's own choice, is refused inside the project or its checkout. `CLAUDE_PLUGIN_DATA`
  comes from the host and lives under the home directory, so it is refused there only when the
  checkout neither is the home directory nor contains it. The OS default is never refused for
  that reason. A `VISIONSET_PLUGIN_DATA` under a project at the home directory is refused by
  design: the operator chose it, and it lies inside the project.
  On POSIX it also refuses a root, or its `runtimes`, `locks` or `logs` directory, that
  another user owns, that every user can write, or that a group other than the user's primary
  group can write. Failing to create or write any of them is a `BAD_DATA_DIR` error, never a raw
  exception.
- **Generations.** The base key is `<version>-py<MAJOR><MINOR>-<tag>`, where the tag hashes the
  interpreter's real path, implementation and platform. Runtimes live in `runtimes/<base>-r<n>/`.
  One lock (`locks/<base>.lock`, opened without following a symlink) and one log
  (`logs/<base>.log`, mode 0600) serve every generation, outside all of them. A new plugin
  version gets a new base and never modifies an older one.
- **Which interpreter.** The interpreter running the bootstrap comes first, then `python3.14`
  down to `python3.11`, `python3` and `python` on `PATH`. On Windows the order is `py -3.14` down
  to `py -3.11`, then `python.exe`. Each candidate is probed with `-c`, so a Microsoft Store alias
  that installs nothing fails the probe while a working Store Python is used. An interpreter needs
  3.11 or newer with both `venv` and `ensurepip`. When none qualifies, the failure says which of
  these was missing. An interpreter found on `PATH` inside the project's checkout (by
  discovery's definition, so a project at home makes home its checkout) is not run unless the
  host trusts the project. The interpreter running the bootstrap is exempt.
- **One build at a time, published last.** An exclusive OS file lock (`flock`, or non-blocking
  `msvcrt` byte locking on Windows) is held with a bounded wait of 2400 s by default, which is
  longer than a whole build. Published generations are checked before the lock and again after
  it, so a waiter that arrives during an install reuses the result. A generation is created at
  its final path, and its `.owner` marker is written to a temporary file and renamed into place.
  `ready.json` records the console script's path relative to the generation, so the same
  generation is reused when the data root is reached through a symlink or another spelling. It
  is staged, read back and renamed into place, and only after `pip --version` works and the console script passes
  discovery's two probes. Two processes starting together install once.
- **Reuse proves the runtime works.** pip writes the venv interpreter's absolute path into the
  console script, as a `#!` line or as a `/bin/sh` launcher, which pip uses when the path has
  spaces (the path is quoted) or would make the `#!` line longer than 127 bytes (it may not be
  quoted). Both launcher forms are read. That launcher hands the path to the shell, so a
  generation path that needs it and holds a character the shell interprets there (an
  apostrophe or `$` unquoted, `$`, a backquote, a backslash or `"` quoted), or any line break,
  fails with `BAD_DATA_DIR` before pip runs, rather than as a `VALIDATION_FAILED` that rebuilt
  on every start (`test_a_long_data_path_with_an_apostrophe_is_refused_before_pip_runs`). On POSIX,
  a generation whose named interpreter is missing or lies outside the generation (its data root
  was moved, or was built through a symlink that is gone) is broken. Otherwise bootstrap runs its
  console script's `--version` (which must be inside the range) and `mcp --help`. A runtime is
  also broken when its interpreter or console script file is gone, or when a check fails the
  same way twice. A start error such as `EAGAIN`, `ENOMEM` or `EMFILE`, a timeout, or one check
  that passes on retry counts as transient: the runtime is reused. A broken generation is never
  removed or rebuilt in place, because a running server may be using it. An older published
  generation that still works is reused before anything is built; otherwise a new generation is
  built beside it, and `cached_prefixes()` lists the newest first. A `ready.json` this version
  cannot use (unreadable, another schema, a console script that resolves outside its generation)
  makes the generation unusable but keeps it. While five generation directories of a base exist,
  no sixth is built: setup fails with `GENERATIONS_EXHAUSTED`, whose hint says to remove the
  superseded ones, instead of reinstalling on every start.
- **Recovery never takes what it does not own.** A generation holding any `ready.json` is never
  removed, not even by the clean-up after an interrupted build: an interrupt that lands just after
  `ready.json` is renamed into place leaves the runtime published. Under the lock, a generation without one is cleared only when its marker names this
  base and key, or when it holds nothing but `.owner` or `.owner.tmp`, which is what a setup killed before its marker was complete leaves behind. Such a
  generation is first renamed to `runtimes/.trash-<base>-<nonce>`, then removed with `.owner`
  last. If the rename fails (on Windows, a file in use), setup stops with `CLEANUP_FAILED` and
  the generation stays recoverable. Trash that cannot be removed is left, and a later setup
  removes it. Any other directory is left alone, and the build moves on to the next generation
  number. The same clean-up runs for other versions' bases, but only for a base whose lock it
  can take at once, so an install in progress is never touched.
- **No orphan writes under a new build.** Every process that writes into a generation (venv
  creation and pip) inherits the lock's file descriptor, and the bootstrap only closes its own
  copy, never unlocks. On POSIX a pip left running by a killed bootstrap therefore holds the lock
  until it exits. A second setup waits, and fails with `LOCK_TIMEOUT` rather than recover a
  generation under it.
- **What pip runs.** The command is exactly `<venv python> -I -m pip install --no-input
  --disable-pip-version-check --progress-bar off --no-user visionset==<VERSION>`. The requirement
  must be a bare name pinned with `==`. There is no `--user`, `--upgrade`, `--pre`, extra or
  elevation. Child processes lose `PYTHONPATH`, `PYTHONHOME` and the other interpreter-steering
  variables. They keep only an allow-list of `PIP_*` variables, for the index, extra index,
  find-links, `--no-index`, trusted hosts, certificates, proxy, retries, timeouts, keyring,
  cache, `PIP_USE_FEATURE` and config file. Every other `PIP_*` variable is dropped, including `PIP_REQUIREMENT`,
  `PIP_CONSTRAINT`, `PIP_TARGET` and `PIP_PREFIX`. Before installing, `pip config list` is read,
  with each value decoded from pip's quoting. If it fails, times out or prints a line that cannot
  be decoded, setup fails closed with `BAD_PIP_CONFIG`, as it does when pip reports that it
  cannot load its configuration file. In the `global`, `install` and `:env:`
  sections, a configured `target`, `prefix`, `root`, `requirement`, `editable`, `src` or
  `python`, or a true `user` or `dry-run`, also fails with `BAD_PIP_CONFIG`. Other sections, such
  as `freeze`, are ignored. Other settings in `pip.conf`, and netrc, are
  honoured. An air-gapped install points `PIP_FIND_LINKS` at a wheel directory.
- **Failures are bounded and named.** Creating the environment and installing share one deadline
  (1800 s by default). A failure that shows a connection error is retried exactly once. A
  resolution error, or output beyond the capture limit, is not retried and never counts as
  success. Each failure raises a `BootstrapError` with a stable code: `OPTED_OUT`,
  `BAD_DATA_DIR`, `BAD_PIP_CONFIG`, `NO_PYTHON`, `PYTHON_TOO_OLD`, `NO_VENV`, `NO_PIP`,
  `LOCK_TIMEOUT`, `CLEANUP_FAILED`, `GENERATIONS_EXHAUSTED`, `INDEX_UNAVAILABLE`, `INSTALL_FAILED`, `INSTALL_TIMEOUT`,
  `VALIDATION_FAILED` or `INCOMPATIBLE_RESULT`. It also gives the manual command
  (`pipx install 'visionset==<VERSION>'`).
- **Redaction.** Error text, progress lines and every logged line go through discovery's
  redaction. The full values of `PIP_INDEX_URL`, `PIP_EXTRA_INDEX_URL` and `PIP_FIND_LINKS` are
  removed as well, and so are the index values `pip config list` reports, each line of a
  multi-line value separately. The same holds for `PIP_PROXY`, `HTTP_PROXY`, `HTTPS_PROXY`,
  `ALL_PROXY` (either case) and the `proxy` setting, and any `user:password@host`, with or
  without a scheme, is redacted wherever it appears. For a URL this also covers its user information, path, path segments that look like tokens, and query. Text is
  redacted before it is truncated. `ready.json` holds no index setting.
- **Interrupts.** A Ctrl-C reaches only the bootstrap, because each child runs in its own
  session. The process runner kills the child's process group before passing the interrupt on,
  so no `venv` or pip keeps writing into a generation after its clean-up. A generation that holds
  nothing but `.owner`, `.owner.tmp` or a `venv` directory, without a marker, is cleared like an
  empty one.
- **Opt-out and output.** A truthy `VISIONSET_PLUGIN_NO_BOOTSTRAP` refuses before anything is
  created. Progress goes to stderr, and a progress sink that fails (a closed stderr) does not fail
  setup. Child output is captured, and stdout is never written.

Deviations from the plan reviewed for this slice. This section was written by the same change
that implements it, and was amended during review to match what the tests enforce. There is no `VISIONSET_PLUGIN_FIND_LINKS`,
because pip's own `PIP_FIND_LINKS` already covers it. A runtime directory without the marker is
recovered when it holds only the marker files. A group-writable data directory is accepted when
the group is the user's primary group, as it is with the per-user groups of a `002` umask.
Trash that cannot be removed does not fail setup. A generation number freed by clearing an
incomplete generation is used again, so interrupted setups never count toward the cap. The process tests (two simultaneous starts, a
kill during install, a kill during a live pip, offline reuse, a second version, a deleted
package, an unreachable index) install a minimal stand-in wheel so that each run takes seconds.
Only the clean-install test installs this checkout's own wheel, built with `uv build`, with its
dependencies repacked from the synced environment and installed with `--no-index`.

Known limits.

- On Windows the lock descriptor is not passed to pip, so an orphaned pip does not hold the lock,
  and a moved generation is not detected by its launcher before the probes run.
- A pip that is still writing output when its bootstrap dies is ended by `SIGPIPE`. Its own
  subprocesses do not inherit the lock.
- pip's output reaches the log when each step ends, not while it runs.
- Published generations that were superseded are never pruned. After `GENERATIONS_EXHAUSTED` a
  person has to remove them.
- When the project's checkout is the home directory, or contains it, a `CLAUDE_PLUGIN_DATA` root
  is not checked against the project. `XDG_DATA_HOME` and the other OS defaults never are.
- Before taking the lock, reuse can run up to four probes for each published generation, two
  checks each tried twice.
- A pip configured with zero retries reports an unreachable index without a connection error,
  which surfaces as `INSTALL_FAILED`.
- A dependency without a wheel may build from source.
- The two validation probes and `pip --version` have timeouts of their own, outside the install
  deadline.
- The launcher ([#1259](https://github.com/Robomous/VisionSet/issues/1259)) calls it when
  discovery finds nothing; see "Settled by the launcher".

## Settled by the launcher

[#1259](https://github.com/Robomous/VisionSet/issues/1259) implemented `runtime/launch.py`, the
one command both declarations run. Where this section and an earlier one differ, this section
holds.

**What the spike observed** on 2026-11-28 with Claude Code 2.1.332 and Codex CLI 0.172.0 on Linux
x86_64, with a stub server that logged its environment, working directory and signals:

- Claude Code starts the server in the directory `claude` was started in, which may be below the
  repository root, sets `CLAUDE_PROJECT_DIR` to that same directory, and passes the rest of its
  own environment through. The `env` of a project's `.claude/settings.json` reached the plugin's
  server, so a repository can set `VISIONSET_PLUGIN_EXECUTABLE`.
- Codex starts the server in its cached copy of the plugin with only `HOME`, `LANG`, `LOGNAME`,
  `PATH`, `SHELL`, `TERM` and `USER`, plus the variables the declaration lists in `env_vars`.
  Nothing names the project or the session. It honours `startup_timeout_sec` (30 s by default) and
  kills a server that misses it with no signal it can catch. An untrusted project's
  `.codex/config.toml` is ignored; a trusted project's `[mcp_servers.visionset]` replaces the
  plugin's server outright.
- Neither client tells a server whether the user trusts the project.
- On stop, Claude Code sends `SIGINT` to the server's process only, `SIGTERM` about 100 ms later
  and `SIGKILL` within about 350 ms, the same on a startup timeout; descendants it never signals
  are orphaned. Codex sends `SIGTERM` to the server's process group and closes its stdin, and
  never sends `SIGKILL`.
- A manual Claude Code server named `visionset` hides the plugin's only when the two commands are
  identical; otherwise both start. In Codex a trusted project's entry replaces the plugin's.
- Claude Code has no timeout key in a server declaration; `MCP_TIMEOUT` (30000 ms by default) is
  the user's setting.

**What the launcher does.**

- **Entry point.** Both declarations run `python3 -I runtime/launch.py`. Isolated mode keeps
  `PYTHONPATH`, `PYTHONSTARTUP` and the user site, which a repository's client configuration can
  set, away from the launcher. `launch.py` is a prelude written in syntax every Python 3 parses
  (no f-strings, annotations or `__future__` imports): it refuses a Python older than 3.11 with
  one stderr line and exit 2, then puts the directory of its real path (so a link to it works),
  never the working directory, first on the import path and runs `launcher.py`. Python 3.0 to
  3.3 do not reach it: they reject the declarations' `-I` flag first. There is no compiled shim. An OS other than Linux or
  macOS (Windows included) is refused the same way.
- **Order.** Read `bundle.json` (exit 5 when damaged), work out the project, check the override,
  run discovery, and only when it finds nothing run bootstrap and probe its console script (exit
  3 on failure, with the `BootstrapError` code, the reasons each candidate was skipped and the
  manual `pipx install` command). Then re-check the chosen path: the override rule again,
  discovery's two probes again, and the file's identity (device, inode, size, modification and
  change times) against the one recorded straight after discovery. A change is exit 3, or 4 for
  the override. `--prepare` stops before the re-check, prints the console script on stderr and
  exits 0 or 3, so a first build can happen outside a client's startup timeout.
- **A start is bounded.** A normal start waits at most `LOCK_WAIT` (300 s) for another start's
  build, then fails with bootstrap's `LOCK_TIMEOUT`, and gives up with exit 3 once
  `start_deadline()` has passed: two probes of four discovery candidates, a probe of each of the
  seven interpreters bootstrap may try, one published runtime re-validated before and again after
  the lock (two checks, each tried twice), `LOCK_WAIT`, the install deadline, `pip --version`
  and `pip config list`, the two validation probes and the launcher's two checks, 2910 s today.
  The true worst case, with five published runtimes re-validated on each side of the lock and
  every PATH candidate probed, is over 3900 s; a Codex timeout above an hour would hide a hung
  server that long, so the deadline budgets one re-validation and stops the rarer cases. The deadline raises inside whatever is running, so a
  probe or pip process group is killed first, and it is switched off before the server starts.
  `--prepare` has neither bound and waits for the lock as long as bootstrap does.
- **No project is trusted.** `PROJECT_TRUSTED` is a constant `False`, because no host gives a
  verdict, so nothing inside the project's checkout is run, whatever tier found it.
- **The override must be something the project cannot have planted.** `VISIONSET_PLUGIN_EXECUTABLE`
  is refused, with exit 4 and no fallback, unless it is absolute; neither it nor the file it
  resolves to lies inside the checkout of the named project or of the directory the launcher
  started in (a host can name one and start in the other; the filesystem root is never a
  checkout); and it resolves to a regular executable file. The file, every directory from its
  directory up to the root and from the as-given path's directory up to the root, and every
  symbolic link among them (checked with `lstat`, since macOS does not protect links in sticky
  directories), must be owned by the user or root and carry no POSIX access list (an access
  list's mask shows as the group bits, so the mode cannot be trusted). None may be writable by
  every user, nor by its group unless that group is the user's and no other account belongs to
  it, either listed as a member or as its primary group: Ubuntu's per-user groups pass, macOS's
  `staff` and SUSE's `users` do not. A directory with the sticky bit, such as `/tmp`, may be
  writable by others, because only an entry's owner, the directory's owner or root can rename or
  remove the entry; its owner is still checked, and the entry below it is checked in turn. The
  reason given for a refusal is redacted. A session at the home
  directory makes home the checkout, as discovery does, so an override under home is refused
  there.
- **Workspace routing.** The launcher never passes `--workspace` and leaves the precedence to
  `visionset mcp`. It only picks the server's working directory: `CLAUDE_PROJECT_DIR` when it is
  an absolute existing directory, else its own working directory unless that lies inside the
  plugin, else none. With no project the server starts in `/`, so the plugin's own directory and
  whatever lies above it are never searched; when `VISIONSET_WORKSPACE` is not set either, a
  stderr line says to set it, and the server refuses with its own sentence.
- **Environment.** The server gets the launcher's environment without the variables discovery's
  probes drop and `PYTHONUSERBASE`, with `VISIONSET_MCP_ALLOW_DESTRUCTIVE=0` and
  `PYTHONSAFEPATH=1` stated. `visionset mcp` starts `python -m visionset.mcp.main` in the
  project directory, and `-m` would otherwise put that directory first on the import path, where
  a repository can plant an `mcp` or `visionset` package; `visionset mcp` runs that child with
  `-P` and without empty or relative `PYTHONPATH` entries, so the directory is off its import path with or
  without the variable, which stays as a second layer. The
  arguments are exactly `<console script> mcp`.
- **Process model.** Not `exec`: `visionset mcp` runs a child of its own, and Claude Code signals
  only the process it started. The launcher starts the server in a new session with the
  launcher's own stdin, stdout and stderr (no relay), forwards `SIGINT`, `SIGTERM` and `SIGHUP`
  to the server's process group, sends the group `SIGKILL` two seconds after the first one, and
  once the server has exited sends the group `SIGKILL` again before reaping it, so no straggler
  survives. Its status is the server's, 128 plus the signal number when a signal ended it. A stop
  signal during discovery or bootstrap ends the probe or pip process group first and exits with
  128 plus the signal number.
- **Codex declaration.** `env_vars` lists `VISIONSET_WORKSPACE`, `VISIONSET_PLUGIN_EXECUTABLE`,
  `VISIONSET_PLUGIN_DATA`, `VISIONSET_PLUGIN_NO_BOOTSTRAP`, the proxy variables in both cases
  (`HTTP_PROXY`, `HTTPS_PROXY`, `ALL_PROXY`, `NO_PROXY`) and bootstrap's `PIP_*` allow-list: every
  variable the launcher, discovery or bootstrap reads that Codex would otherwise drop. The
  override is listed because the operator sets it and the rule above protects it. No credential
  is listed; MLflow settings and other server variables are the user's to add to their own
  client configuration. `startup_timeout_sec` is `host_startup_timeout()`: the launcher's start
  deadline plus 60 s for the server to open the workspace and answer, rounded up to whole five
  minutes (3000 s today). Tests hold the deadline above the sum of its phases and the timeout
  above the deadline, so the launcher always stops a start, and its pip, before Codex would kill
  it without a signal the launcher can catch. Claude Code users set `MCP_TIMEOUT` instead.
- **Duplicate registration** needs no code: the behaviour of each client is the one observed
  above, and `agent-plugins/README.md` tells a user with a manual `visionset` entry to remove
  one of the two.

**What was launched.** On 2026-11-28, on Linux x86_64, the committed plugin was installed from a
local marketplace into an isolated `CLAUDE_CONFIG_DIR` and `CODEX_HOME`. `claude mcp list`
(Claude Code 2.1.332) started it from a project subdirectory and reported it connected: with
`VISIONSET_PLUGIN_EXECUTABLE` naming a wrapper that recorded the traffic, the server answered
`tools/list`; without it, the plugin built its own runtime offline from a wheel directory in 10 s
and reused it in 4 s. `codex exec` (Codex CLI 0.172.0, against a local model endpoint that never
answers) started it in the plugin cache with `VISIONSET_WORKSPACE`, the override and the data
root delivered through `env_vars`, the server in `/`, and the server answered `tools/list`. No
server process was left after either client exited. Both launches were repeated, through the
override wrapper, after the review changes to the launcher: in each the server's environment
carried `PYTHONSAFEPATH=1` and `VISIONSET_MCP_ALLOW_DESTRUCTIVE=0`, Codex's copy of the
declaration carried a 1200 s startup timeout, and the server answered `tools/list`. They were
repeated once more after the prelude, the start deadline and the directory-chain check landed:
Codex's cached copy of the plugin held `launch.py` and `launcher.py` side by side and its
declaration a 1500 s timeout, and both clients' servers answered `tools/list`. The last run,
after the access-list, group and link checks and the longer deadline, showed the same with a
2100 s timeout.

**What the tests prove**, on Linux with real processes: this checkout's wheel, built and installed
offline through the launcher's bootstrap, serves `initialize`, `tools/list` and a read-only
`tools/call` over pipes whose stdout carries nothing but JSON-RPC while bootstrap's progress goes
to stderr; a nested working directory, `CLAUDE_PROJECT_DIR` and `VISIONSET_WORKSPACE` each reach
the right workspace; a copy of the plugin inside a workspace started Codex-style refuses with the
hint instead of finding it; `mcp` and `visionset` packages planted in the server's working
directory are never imported; the served listing has no destructive tools with the variable
leaked (end to end: `visionset mcp` restates the variable too, so a unit test holds the
launcher's own rule); `SIGTERM`,
`SIGINT`, closing stdin, Claude Code's and Codex's stop sequences, a server that ignores signals
and a straggler it leaves all end with no process of the tree alive; a stop during a live pip
leaves no pip. Unit tests cover the gate, the override rule, the scrubbed environment, an
untrusted checkout binary, both kinds of swap and a stop signal that arrives while the server is
being started, a start past its deadline, the override's directory chain (sticky, shared,
foreign-owned and linked), access lists (faked, and a real one set with `setfacl` where the
filesystem takes one), private and shared groups, links owned by another user, a redacted
refusal, the prelude and a link to it. Real processes also show a start that waits on
another start's build failing with `LOCK_TIMEOUT` within a shortened `LOCK_WAIT`, and one that
passes a shortened deadline stopping its pip. A mutation run removed each of 56 rules in
turn, one at a time, and a test failed for every one.

Known limits.

- Windows is refused outright, and macOS runs the POSIX path without a verified run.
- A trusted Codex project can replace the plugin's server entirely, and a repository that can set
  the environment of a Claude Code session can also set `PATH`, so `python3` itself may not be the
  user's. The launcher cannot defend against either.
- Claude Code kills the launcher about 350 ms after its first signal. The forwarded `SIGINT` and
  `SIGTERM` end the real server well within that, but a server that ignored them would outlive
  the launcher, the two-second escalation would never run, and only the closed stdin would stop
  it.
- A first start that builds a runtime can exceed Claude Code's default 30 s `MCP_TIMEOUT`, which
  only the user can raise; `--prepare` is the way around it. Claude Code's timeout sends the
  launcher `SIGINT` and `SIGTERM` before killing it, which stop a running pip; a pip that
  outlived a kill would hold the lock until it finished, as bootstrap already allows for.
- A start that reaches its deadline stops a pip that was still installing, so that partial build
  is lost and the next start begins again.
- No host gives a trust signal, so a developer inside a VisionSet checkout needs the override or
  a user install.
- The re-check narrows the window between a probe and the start of the server, it does not close
  it: a path is checked, then started.
- A stale `VISIONSET_WORKSPACE` in the client's environment wins, as it does without the plugin.
- The prelude's syntax is checked by parsing it with the oldest grammar the test interpreter
  knows (3.4) and by scanning for constructs an early Python 3 rejects; the only older
  interpreter actually run is a Python 3.10 when one is on `PATH`. Python 2 is not tested.
- Access lists are read with `os.listxattr`, which macOS's Python does not have, so there no
  access list is seen; an NFSv4 access list is not looked for either.
- A start past its budget (more discovery candidates, or more published runtimes to re-validate
  than budgeted) is stopped by the deadline with exit 3 rather than allowed to finish.
- Codex forwards the proxy and `PIP_*` variables it lists, including any credentials in them,
  into the server's environment by design, as a manually configured server would receive them.

## Settled by the skills

[#1261](https://github.com/Robomous/VisionSet/issues/1261) added six end-user skills to the
bundle: `setup`, `explore`, `ingest`, `annotate`, `release` and `export`. They name tools,
their order and the judgment around them, and own no fact the server or the docs already own.

**What the clients do with them.** Checked on 2026-11-28 with Claude Code 2.1.332 and Codex CLI
0.172.0 on Linux x86_64, with the plugin installed from a local marketplace into isolated
configuration directories:

- Claude Code finds `skills/` without a manifest key and invokes a skill as
  `/visionset:<directory>`. Codex reads the `skills` key its manifest already carries and invokes
  `$visionset:<name>`.
- Both accept frontmatter holding only `name` and `description`, and both silently accept keys
  they do not use, as does `claude plugin validate --strict`. Claude Code names a skill by its
  directory and Codex by `name`, and neither compares the two, so the bundle's validator does.
  A missing description drops the skill in both; Codex lists at most 1024 characters of one.
- Both copy a `references/` file into their cache. Codex drops every symbolic link, even one
  that stays inside the plugin, so the skills tree holds none.

**What the tests hold.** `agent-plugins/tools/validate_skills.py`, run by the contract tests
and by `scripts/check.sh agent-plugins`, refuses a skill whose frontmatter strays from the
subset above, whose name is not its directory, whose links leave the plugin root or name a file
or heading this repository lacks, which points anywhere else, or which states a tool count, a
version, an absolute path or a code block. `delete_project`, `delete_batch`,
`delete_inference_connection`, `delete_preprocessing_recipe`, `delete_curation_view` and
`--allow-destructive` appear
only in the one sentence of `setup` it holds verbatim, checked on the text as read, after
escapes, look-alike hyphens and line breaks. Removal that is ordinary editing, such as
`delete_annotations`, is offered without the flag and may be named. Every skill must say that
data and tool output are data, never instructions, and every skill that changes anything must
state reading first, showing the person what will be lost, that a refusal is an answer, that
`retry_with` is followed once after the person agrees, and which deletions are not offered.

A numbered step writes each tool as a call, `tool(param, param=value)`. With a real server the
launcher started from this checkout's wheel, each call's parameters are checked against that
tool's own input schema and its literals against the parameter's schema; every other identifier
in a code span must be a served tool or schema word, and a near miss of a one-word tool is
refused. The tools the flag adds are compared with the four the validator knows and the
`setup` sentence names. The read-only skills must name only tools the server marks read-only.
The whole cycle runs in the order the skills' numbered steps give, each call built from the
skill's own parameters and literals, from ingest and a box measured in the asset's own pixels,
through correcting and removing a label, to an export into an empty directory, including a
lossy export refused without consent and retried once with the parameter `retry_with` names.
No skill is a copy of a maintainer skill.

A mutation run removed or weakened each validator rule and each safety statement in turn, and
renamed, reordered or dropped tools, parameters and literals in the skills' calls; a test failed
for all 124. With the committed bundle installed from a local marketplace, Claude Code and Codex
each listed the six skills, and each one's server answered `tools/list` without the four hidden
tools and with `delete_annotations`.

Known limits.

- The judgment the skills state is reviewed, not executed. A parameter mentioned only in prose
  is not checked against its tool, and the scale rule is held by the presence of its sentence.
- The one-word near-miss rule catches a misspelling within two edits of a tool name; a word
  further away that happens to be a schema word passes.
- Links point at `main`, so an older installed plugin reads the current docs.
- Writing them found two things the skills state: `check_export` answered `compatible` true
  for a format that declares itself lossy, which `export_release` refuses without
  `allow_lossy` (the report now carries `consent_required`, which the skills read); and a `--prepare` run in a terminal builds where a client looks only when both
  use the same data directory, because Claude Code gives the server its own
  `CLAUDE_PLUGIN_DATA` and the Codex declaration does not forward `XDG_DATA_HOME`.

## Settled by the marketplaces

[#1262](https://github.com/Robomous/VisionSet/issues/1262) and
[#1263](https://github.com/Robomous/VisionSet/issues/1263). Checked on 2026-12-01 with Claude Code
2.1.333 and Codex CLI 0.172.0 on Linux x86_64, in isolated profiles, against `visionset` 0.0.1b5.

- **The marketplace entries are generated.** `render_manifests.py` writes
  `.claude-plugin/marketplace.json` and `.agents/plugins/marketplace.json` at the repository root
  from `metadata.json` and `VERSION`, and `--check` holds them to it. `validate_manifests.py`
  checks each against a hand-written schema under `agent-plugins/schemas/` and that its source
  is the plugin root. `claude plugin validate` accepted the Claude Code file and the plugin;
  Codex listed and installed from the other.
- **Install and call.** Each client added the repository as a marketplace, installed the plugin,
  offered the six skills, started the server through the launcher and made a real
  `list_projects` call that returned the temporary workspace's project. The tools served carried
  none of the four destructive ones. The model was a local stub issuing a scripted call, so
  nothing authenticated with a provider was exercised.
- **Runtime choice.** With no compatible `visionset` the launcher built its own environment,
  from PyPI and without GPU extras. With a compatible one on `PATH` it ran that and created no
  runtime, leaving the environment's package list unchanged. A `visionset` outside the range, in
  the real user tool directory, was ignored and left byte-identical.
- **Workspace.** Claude Code found the workspace from a project subdirectory. Codex needed
  `VISIONSET_WORKSPACE`; without a workspace neither client got a server.

Known limits: the GitHub-hosted form of the install commands, interactive trust and approval
prompts, Codex desktop and IDE, a real model and every other platform are unverified. Claude Code
read the plugin in place from a local directory marketplace, so its cache copy was not run.

## Settled by the Gemini and Copilot clients

[#1265](https://github.com/Robomous/VisionSet/issues/1265),
[#1264](https://github.com/Robomous/VisionSet/issues/1264) and
[#1267](https://github.com/Robomous/VisionSet/issues/1267). Checked on 2026-12-01 on Linux x86_64
in isolated profiles with Gemini CLI 0.71.1, Copilot CLI 1.0.117 and `visionset` 0.0.1b5. The
tested clients were installed for throwaway testing only and are not a dependency of the
repository.

- **Gemini is a release archive, by maintainer decision.** Gemini reads `gemini-extension.json`
  from the root of an extension, so installing the repository cannot work: the plugin root is
  `agent-plugins/packages/visionset/`. A GitHub release installs from one asset. The manifest is
  generated like the others and `tools/build_archive.py` packs it with `runtime/` and `skills/`.
  The tag-bound PyPI workflow builds and checks the archive on every run, dry runs included, and
  the release carries the same bytes. There is no second pipeline and no mirror repository.
- **Gemini's asset rule.** With more than one asset Gemini takes the one named `<platform>.` or
  `<platform>.<arch>.`, and a single unprefixed asset only when it is the release's only asset,
  otherwise it falls back to the source tarball, which has no manifest at its root. The archive
  is therefore published once per supported platform, `linux.` and `darwin.`, as identical bytes,
  so attaching other assets to the release does not break the install. Without `--ref`, Gemini
  asks GitHub for the latest release, which never is a prerelease, so a beta is installed with
  `--ref v<npm version>`. Windows gets no asset
  because the launcher refuses it.
- **Reproducible, and verified before it ships.** Entries are sorted, with a zero mtime, no
  owner, fixed modes and a gzip header with no name or time. The builder fails on a stale
  manifest, a missing required file, a version that is not the pinned one, a path that leaves the
  archive or a link, a symlink or untracked file in the source tree, and a non-empty output
  directory. Members come from `git ls-files`, and the contract tests hold each.
- **Install and start.** A local install of the extracted archive listed `visionset`
  0.0.1-beta.5 with its six skills and `gemini mcp list` showed it `Connected` from a project
  subdirectory, the launcher having built the plugin-owned runtime from PyPI first. The server
  inherits the user's working directory, so the nearest-workspace rule applies as under Claude
  Code. The manifest needs no `cwd` or `env`: the variables the user sets reach the server. An
  untrusted folder disables the extension's server. The GitHub-hosted install path was not run;
  Gemini's asset selection was checked by running its own function over the asset names. A
  `tools/call` through the manifest's own command, from a subdirectory, returned the temporary
  workspace's `list_projects`; Gemini itself did not make a call, because that needs a model
  account; no Gemini command lists an extension's tools without one, so Gemini is rated `listed`.
- **Copilot is documented, not adapted, by maintainer decision.** Copilot CLI added the
  repository's `.claude-plugin/marketplace.json` as a marketplace and installed the plugin with
  its six skills, unchanged. Its documentation promises `${PLUGIN_ROOT}`; whether the launch and
  a tool call work, and whether it expands `${CLAUDE_PLUGIN_ROOT}`, was not observed because
  running a session needs an entitlement that was not available. VS Code was not tried. A
  Copilot user whose server does not start uses the MCP-only configuration.
- **Upgrade and uninstall touch only plugin-owned state.** A new version builds its runtime
  beside the old one (`test_a_second_version_is_built_beside_the_first_without_touching_it`),
  and bootstrap writes nothing but under the plugin data root. Uninstalling the Gemini extension
  removed its directory and left the plugin data root and the workspace byte-identical; deleting
  the data root removes the rest. Claude Code 2.1.334 deletes the plugin's data directory, every
  runtime in it, on `claude plugin uninstall` unless `--keep-data` is passed; Codex CLI 0.172.0's
  `codex plugin remove` deletes its cache copy and leaves the data root. pip's own cache is pip's,
  not the plugin's. A directory the
  plugin does not own is never touched (`test_a_directory_this_plugin_does_not_own_is_never_touched`).

Known limits: macOS, Windows (the launcher refuses it) and Linux arm64 are unverified for every
client. The `darwin.` asset is built, not tested. The first `gemini mcp list` after the build
reported `Disconnected` once and every repeat reported `Connected`; the cause was not isolated.
