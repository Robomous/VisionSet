# A report is published by the person

Status: **accepted** ([#1459](https://github.com/Robomous/VisionSet/issues/1459)). Implemented and in force.

An agent may offer to help report a VisionSet defect, but publishing stays the person's act,
performed with their own tools on their own machine. Neither the Python distribution nor the
MCP server knows GitHub exists.

## The rule

- **One policy, projected.** [`docs/content/reporting.md`](../../reporting.md) is the reporting
  policy. `agent-plugins/tools/render_manifests.py` projects it, relative links made absolute,
  into the plugin as `reporting/policy.md` and into the package as `visionset/mcp/reporting.md`,
  and `--check` fails when either copy drifts. No other copy of the rules exists; the `report`
  skill and the MCP instructions point at the policy rather than restating it.
- **The server advises, never acts.** The MCP server serves the policy as the read-only resource
  `visionset://reporting` and names it in its `initialize` instructions. It has no tool that
  reaches GitHub, runs a shell or reads a credential, and the distribution takes no GitHub
  dependency.
- **The plugin submits through the person's own CLI.** The `report` skill runs
  `reporting/issue.py`, a standard-library helper in the plugin, which runs the person's
  existing `gh` with argument lists and never a shell string. It never installs `gh`, logs in,
  reads a token or changes an account.
- **Only the approved text is published.** `prepare` redacts the draft and prints a digest of
  the destination, title and body; `submit` refuses any other digest, so an approval cannot
  carry over to text the person did not see. It also refuses text that still holds private
  material or credits an agent. One approval creates one issue.
- **No GitHub, no publication.** Without an authenticated `gh` or a shell, the person gets the
  draft and the issue-form link, and submits it themselves.

```mermaid
sequenceDiagram
    participant Agent
    participant MCP as visionset mcp
    participant Helper as reporting/issue.py
    participant Person
    participant GH as person's gh
    Agent->>MCP: read visionset://reporting
    Agent->>Helper: search (generic words)
    Helper->>GH: gh issue list (read-only)
    Agent->>Helper: prepare (title, draft)
    Helper-->>Agent: redacted draft, approval digest
    Agent->>Person: full title, body, destination
    Person-->>Agent: approves this exact text
    Agent->>Helper: submit (title, draft, digest)
    Helper->>GH: gh issue create
    GH-->>Agent: issue address
```

## What it rules out

- A tool, route, CLI command or background task in `visionset` that creates, searches or
  comments on issues, or a GitHub client library among its dependencies.
- Telemetry or automatic reports of any kind.
- Submitting a draft the person has not seen in full, or reusing one approval for a changed
  draft, a comment, an edit, another issue or a pull request.
- Installing, authenticating or configuring `gh` on the person's behalf.
- A provider-specific copy of the policy: every client reads the same projected file.

## Why

A report is public and close to irreversible: issue history keeps every revision. Only the
person can judge whether a draft exposes their data, so only they can publish it. Keeping
publication out of the server also keeps the server's trust boundary where
[the threat model](../../security.md) draws it: it reads and writes a workspace, and nothing
else on the network on anyone's behalf.

The redaction in the helper is a safety net, not a guarantee. It recognises common paths,
addresses, links and secrets; the agent reads the draft again and the person approves it.
