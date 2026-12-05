# VisionSet agent plugin

VisionSet is an open-source, local-first tool for creating, curating and versioning
computer-vision training datasets. This plugin lets a coding agent (Claude Code, Codex CLI,
Gemini CLI) work in your VisionSet workspace. It starts the local `visionset mcp` server over
stdio and adds eight skills: `setup`, `explore`, `ingest`, `annotate`, `inference`, `release`,
`export` and `report`. It holds no dataset logic; the server is the installed `visionset`
distribution, and nothing is served remotely.

License: Apache-2.0. Source: <https://github.com/Robomous/VisionSet>.

## Install

```bash
claude plugin marketplace add Robomous/VisionSet
claude plugin install visionset@visionset
```

Codex CLI and the other clients are in the
[agent plugin guide](https://github.com/Robomous/VisionSet/blob/main/agent-plugins/README.md#install),
which also covers upgrade and uninstall. A workspace is created with `visionset init`, or by the
agent's `init_workspace` tool in an empty directory. Codex needs `VISIONSET_WORKSPACE` set to its
absolute path.

## What it runs, sends and fetches

- **Runs.** `python3 -I runtime/launch.py`, a standard-library launcher inside this plugin. It
  finds a compatible installed `visionset`, or builds a private virtual environment under the
  plugin's data directory with its own `pip`, then runs `visionset mcp`. It never modifies an
  existing environment, and never passes `--workspace` or `--allow-destructive`.
- **Fetches.** Only on the first start without a compatible `visionset`: `pip` downloads the
  pinned `visionset` and its dependencies from your configured package index (PyPI by default,
  `pypi.org` and `files.pythonhosted.org`). That is about 3 GB on Linux x86_64. Set
  `VISIONSET_PLUGIN_NO_BOOTSTRAP=1` to refuse, or `VISIONSET_PLUGIN_EXECUTABLE` to use your own
  install. Model weights are never fetched by the plugin build; the `inference` skill downloads
  them only after you say yes and see the size.
- **Sends.** Nothing. VisionSet has no telemetry. The only other traffic is what you configure,
  such as a model endpoint, and the `report` skill's single issue to
  `github.com/Robomous/VisionSet` through your own `gh`, created only after you approve the exact
  text.
- **Reads and writes.** Your workspace directory, the image folders you point it at and the export
  folders you name. The tools that delete projects, batches, connections and recipes are not
  offered. The agent changes labels and releases through tools that refuse unsafe requests with a
  stated reason.
- **Supported platforms.** Linux and macOS with Python 3.11 or newer. The launcher refuses Windows.

## Privacy and support

VisionSet keeps your data in your workspace and sends none of it anywhere:
[privacy statement](https://github.com/Robomous/VisionSet/blob/main/docs/content/security.md#telemetry).
Support and bug reports: <https://github.com/Robomous/VisionSet/issues>. Report a vulnerability
privately, as the [security policy](https://github.com/Robomous/VisionSet/blob/main/SECURITY.md)
says.
