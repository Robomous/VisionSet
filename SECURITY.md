# Security policy

## Supported versions

VisionSet is pre-1.0. Only the latest released version, and `main`, receive security fixes.

## Reporting a vulnerability

Please report privately through GitHub's private vulnerability reporting for the
[Robomous/VisionSet](https://github.com/Robomous/VisionSet) repository: open the **Security** tab,
then **Report a vulnerability**. Do not open a public issue, pull request or discussion for a
suspected vulnerability.

Include:

- the affected version or commit, and how VisionSet was installed and started;
- what you did, what you expected and what happened, with the smallest reproduction you can;
- the impact you believe it has and any precondition (configuration, authenticated access);
- whether the report is already public anywhere.

Do not include real credentials, tokens or private data; redact them.

## What to expect

This is a small open-source project. We aim to acknowledge a report within a few working days, to
tell you whether we consider it in scope, and to keep you informed until it is resolved. We cannot
promise a fixed fix time. We will credit you in the release notes if you wish.

## Scope

In scope: the `visionset` Python distribution (SDK, REST server, CLI, MCP server), the packaged
browser app, the agent-plugin launcher and the published npm packages.

Out of scope: a deployment's own TLS, proxy or network configuration; the dev-only Docker Compose
stack; third-party services VisionSet can be pointed at; and the documented limits in the
[threat model](docs/content/security.md#known-limits-and-accepted-risks).

## More

The [threat model](docs/content/security.md) lists what VisionSet protects, its trust boundaries
and the [severity levels](docs/content/security.md#severity-triage) (S1 to S3) used to triage
reports.
