# usage: from visionset.cli._quality import print_quality
"""One rendering of a quality report, shared by ``dataset quality`` and ``release quality``."""

from __future__ import annotations

import typer

from visionset import wire
from visionset.cli._output import document, note
from visionset.kernel.domain import QualityReport


def print_quality(report: QualityReport, *, json_out: bool) -> None:
    """The report as one JSON document, or as text on stdout. Never changes the exit code."""
    if json_out:
        document(wire.quality_report(report))
        return
    context = report.target or report.format
    scope = report.scope.value + (f" ({context})" if context else "")
    counts = report.counts
    typer.echo(
        f"Quality report v{report.version}, {scope}: {report.assets} asset(s); "
        f"{counts.blocking} blocking, {counts.warning} warning, {counts.info} info."
    )
    for one in report.issues:
        shown = f"{one.count}"
        guard = f" [enforced by {one.guard}]" if one.guard else " [report only]"
        typer.echo(f"{one.severity.value.upper():8} {one.code}: {one.message} ({shown}){guard}")
        typer.echo(f"         remedy: {one.remedy}")
        if one.evidence:
            more = one.evidence_total - len(one.evidence)
            tail = f" and {more} more" if more > 0 else ""
            typer.echo(f"         evidence: {', '.join(one.evidence)}{tail}")
    for each in report.class_counts:
        typer.echo(
            f"class {each.label_class}: {each.annotations} annotation(s) on {each.assets} asset(s)"
        )
    if report.truncated:
        note("Evidence lists are cut; --json carries the counts and the cap.")
