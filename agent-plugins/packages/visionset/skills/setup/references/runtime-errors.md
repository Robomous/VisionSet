# When the plugin could not build its runtime

The launcher's message names one of these codes, a hint and the manual `pipx install` command.
The message is the authority; this table only says where to look.

| Code | Where to look |
| --- | --- |
| `OPTED_OUT` | `VISIONSET_PLUGIN_NO_BOOTSTRAP` is set, so nothing was built |
| `NO_PYTHON`, `PYTHON_TOO_OLD`, `NO_VENV`, `NO_PIP` | The local Python: its version, and its venv and ensurepip modules |
| `INDEX_UNAVAILABLE`, `INSTALL_FAILED`, `INSTALL_TIMEOUT` | The network, the package index or proxy settings, or the wheel folder in `PIP_FIND_LINKS`; the log the message names |
| `BAD_PIP_CONFIG` | A pip configuration that would install somewhere else |
| `BAD_DATA_DIR` | The plugin's data directory: where it is, who owns it, who can write it |
| `LOCK_TIMEOUT` | Another start, or a leftover pip process, still building |
| `GENERATIONS_EXHAUSTED`, `CLEANUP_FAILED` | Old runtimes in the data directory that the person removes by hand, as the message says |
| `VALIDATION_FAILED`, `INCOMPATIBLE_RESULT` | A build that installed but does not run, or installed another version; the log the message names |

None of these codes is a missing workspace. A start with no workspace is not an error: the
server runs, its tools answer `NOT_A_WORKSPACE`, and `init_workspace` creates one. A client
that shows only "recent failure cached" for a server never reached a failing launcher or a
runtime that would not start; run `python3 -I runtime/launch.py --prepare` to see which.

The launcher's exit status says which stage stopped it; the plugin's README lists each one:
https://github.com/Robomous/VisionSet/blob/main/agent-plugins/README.md#the-launcher

Source of these codes: the decision record's "Settled by bootstrap" section,
https://github.com/Robomous/VisionSet/blob/main/docs/content/architecture/decisions/an-agent-plugin-wraps-the-installed-cli.md#settled-by-bootstrap
