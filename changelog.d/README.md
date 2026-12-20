# Release-note fragments

Each file here is one user-visible change waiting for the next release. Release preparation
assembles them into [CHANGELOG.md](../CHANGELOG.md) and deletes them in the same change; an
ordinary pull request adds its own fragment and never edits `CHANGELOG.md`.

The policy (when a change needs a fragment, how to write it, and the long-entry exception) is in
[CONTRIBUTING.md](../CONTRIBUTING.md#release-notes). In short:

| Name | Use |
| --- | --- |
| `1453.fixed.md` | One change under issue 1453 |
| `1453.fixed.1.md` | A second, distinct change under the same issue and category |
| `+cli-format-list.changed.md` | A change with no issue; the slug is lowercase letters, digits and `-` |

The category is one of `added`, `changed`, `deprecated`, `removed`, `fixed` or `security`. The
body is one paragraph of at most 50 words, without the issue number, which the generator links.

A fragment for an experimental capability, one outside the public contract in the
[support tiers](../docs/content/surfaces.md#support-tiers), starts with `**Experimental:**` and
says where it is unavailable. The check counts the marker toward the word limit and validates
nothing else about it.

```bash
node scripts/changelog.mjs check     # validate the fragments
node scripts/changelog.mjs preview   # print the next release section; writes nothing
```

Assembly and the release notes are steps of the [release runbook](../docs/content/releasing.md).
