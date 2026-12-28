# usage: from visionset.cli._quality import print_quality
"""Renderings of the quality, image-signal, embedding and annotation-review reports."""

from __future__ import annotations

import typer

from visionset import wire
from visionset.cli._output import document, note
from visionset.kernel.domain import (
    EmbeddingOutlierReport,
    EmbeddingProjectionReport,
    EmbeddingRepresentativenessReport,
    EmbeddingSubsetReport,
    ImageSignalReport,
    MissingAnnotationReport,
    QualityReport,
    ReviewQueue,
    SuspectAnnotationReport,
)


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


def print_image_signals(report: ImageSignalReport, *, json_out: bool) -> None:
    """The image signals as one JSON document, or as text on stdout."""
    if json_out:
        document(wire.image_signal_report(report))
        return
    typer.echo(
        f"Image signals v{report.version}: {report.assets} asset(s), {report.measured} measured, "
        f"{report.skipped} skipped, {report.flagged} flagged. Signals, not confirmed defects."
    )
    if report.unmeasured.total:
        typer.echo(f"Not measured: {'; '.join(report.unmeasured.notes)}.")
    for one in report.signals:
        typer.echo(f"INFO     {one.code}: {one.message} ({one.count})")
        for row in one.evidence:
            value = (
                "unmeasured"
                if row.measured is None
                else f"{row.measured:g} against {row.threshold:g}"
            )
            typer.echo(f"         {row.asset_id}: {value}")
        if one.truncated:
            typer.echo(f"         and {one.count - len(one.evidence)} more")
    if report.truncated:
        note("Evidence lists are cut; --json carries the counts and the cap.")


def print_outliers(report: EmbeddingOutlierReport, *, json_out: bool) -> None:
    """The embedding outliers as one JSON document, or as text on stdout."""
    if json_out:
        document(wire.embedding_outlier_report(report))
        return
    given = report.parameters
    typer.echo(
        f"Embedding outliers v{report.version}, {report.kind.value} vectors of "
        f"{report.model.model_id}@{report.model.revision[:12]}: {report.current} current, "
        f"{report.stale} stale (not judged), {report.unusable} unusable, {report.compared} "
        f"compared; {given.method.value}, k={given.k}. Signals, not confirmed defects."
    )
    if report.reason is not None:
        typer.echo(f"{report.status.value}: {report.reason}")
        return
    typer.echo(f"{report.flagged} flagged.")
    for one in report.outliers:
        region = "" if one.annotation_id is None else f" region {one.annotation_id}"
        typer.echo(
            f"INFO     {one.score:.4f}  {one.asset_id}{region}  "
            f"lof {one.lof:.4f}, knn {one.knn_distance:.4f}"
        )
    if report.truncated:
        note("The list is cut; --json carries the count and the cap.")


def print_representativeness(report: EmbeddingRepresentativenessReport, *, json_out: bool) -> None:
    """The representativeness report as one JSON document, or as text on stdout."""
    if json_out:
        document(wire.embedding_representativeness_report(report))
        return
    given = report.parameters
    typer.echo(
        f"Embedding representativeness v{report.version}, {report.kind.value} vectors of "
        f"{report.model.model_id}@{report.model.revision[:12]}: {report.current} current, "
        f"{report.stale} stale (not scored), {report.unusable} unusable, {report.compared} "
        f"compared, {report.missing} missing; k={given.k}, group by {given.group_by.value}. "
        "Signals, not confirmed defects."
    )
    if report.reason is not None:
        typer.echo(f"{report.status.value}: {report.reason}")
    for group in report.groups:
        name = "all" if group.label is None else group.label
        if group.reason is not None:
            typer.echo(f"{name}: {group.status.value}: {group.reason}")
            continue
        typer.echo(
            f"{name}: {group.compared} compared, {group.missing} missing, "
            f"{len(group.clusters)} clusters, coverage {group.coverage:.4f}"
        )
        for cluster in group.clusters:
            typer.echo(
                f"  cluster {cluster.id}  size {cluster.size} ({cluster.share:.2%})  "
                f"mean distance {cluster.mean_distance:.4f}  medoid {cluster.medoid.asset_id}"
            )
        for one in group.most_unique:
            typer.echo(f"  INFO     {one.uniqueness:.4f}  {one.asset_id}  cluster {one.cluster}")
    if report.truncated:
        note("Lists are cut; --json carries the counts and the cap.")


def print_projection(report: EmbeddingProjectionReport, *, json_out: bool) -> None:
    """The projection as one JSON document, or as text on stdout."""
    if json_out:
        document(wire.embedding_projection_report(report))
        return
    given = report.parameters
    typer.echo(
        f"Embedding projection v{report.version}, {report.kind.value} vectors of "
        f"{report.model.model_id}@{report.model.revision[:12]}: {report.current} current, "
        f"{report.sampled} sampled, {report.stale} stale (not projected), {report.unusable} "
        f"unusable, {report.compared} projected, {report.missing} missing; {given.method.value}, "
        f"limit {given.limit}, seed {given.seed}."
    )
    note(report.note)
    if report.reason is not None:
        typer.echo(f"{report.status.value}: {report.reason}")
        return
    for point in report.points:
        label = "" if point.label_class is None else f"  {point.label_class}"
        region = "" if point.annotation_id is None else f"  annotation {point.annotation_id}"
        if point.occurrence_id is not None:
            region += f"  occurrence {point.occurrence_id}"
        typer.echo(f"{point.x:>10.4f} {point.y:>10.4f}  {point.asset_id}{region}{label}")
    for row in report.classes:
        typer.echo(f"class {row.label}: {row.projected} of {row.members} projected")
    if report.guaranteed_classes is not None:
        typer.echo(f"{report.guaranteed_classes} of {len(report.classes)} classes guaranteed")
    if report.quality is not None:
        first, second = report.quality.explained_variance_ratio
        typer.echo(
            f"trustworthiness {report.quality.trustworthiness:.4f} at k={report.quality.k}, "
            f"explained variance {first:.4f} + {second:.4f}"
        )
    typer.echo(f"digest {report.digest}")


def print_subset(report: EmbeddingSubsetReport, *, json_out: bool) -> None:
    """The subset preview as one JSON document, or as text on stdout."""
    if json_out:
        document(wire.embedding_subset_report(report))
        return
    given = report.parameters
    typer.echo(
        f"Embedding subset v{report.version}, {report.kind.value} vectors of "
        f"{report.model.model_id}@{report.model.revision[:12]}: {report.current} current, "
        f"{report.stale} stale (not chosen), {report.unusable} unusable, {report.compared} "
        f"compared, {report.missing} missing; {given.method.value}, budget {given.budget}, "
        f"seed {given.seed}."
    )
    note(report.note)
    if report.reason is not None:
        typer.echo(f"{report.status.value}: {report.reason}")
        return
    for one in report.picks:
        label = "" if one.label_class is None else f"  {one.label_class}"
        apart = "" if one.distance is None else f"  {one.distance:.4f}"
        region = "" if one.annotation_id is None else f"  annotation {one.annotation_id}"
        if one.occurrence_id is not None:
            region += f"  occurrence {one.occurrence_id}"
        typer.echo(f"{one.rank:>4}  {one.asset_id}{region}{label}{apart}")
    for row in report.classes:
        short = "  short of min_per_class" if row.short else ""
        typer.echo(f"class {row.label}: {row.selected} of {row.members} chosen{short}")
    for measure in (report.quality, *report.baselines):
        if measure is not None:
            typer.echo(
                f"{measure.name:<10} coverage radius {measure.coverage_radius:.4f}, mean distance "
                f"{measure.mean_distance:.4f}, classes "
                f"{measure.classes_selected}/{measure.classes_present}, "
                f"redundancy {measure.redundancy:.2f}"
            )


def print_suspects(report: SuspectAnnotationReport, *, json_out: bool) -> None:
    """The suspect annotations as one JSON document, or as text on stdout."""
    if json_out:
        document(wire.suspect_annotation_report(report))
        return
    typer.echo(
        f"Suspect annotations v{report.version}: {report.annotations} reviewed label(s), "
        f"{report.predictions} prediction(s), {report.count} suspicion(s) on {report.flagged} "
        "label(s). Suspicions, not confirmed errors."
    )
    for one in report.findings:
        typer.echo(f"{one.score:.4f}  {one.kind.value:<9} {one.annotation_id}  {one.reason}")
    if report.truncated:
        note("The list is cut; --json carries the counts and the cap.")


def print_missing(report: MissingAnnotationReport, *, json_out: bool) -> None:
    """The missing-annotation suggestions as one JSON document, or as text on stdout."""
    if json_out:
        document(wire.missing_annotation_report(report))
        return
    typer.echo(
        f"Missing annotations v{report.version}: {report.predictions} prediction(s), "
        f"{report.missing_count} missing and {report.negative_count} on a reviewed negative; "
        f"{report.unreviewed_assets} asset(s) nobody judged. Suggestions, not confirmed omissions."
    )
    for one in report.suggestions:
        typer.echo(f"{one.score:.4f}  {one.kind.value:<17} {one.unit_id}  {one.reason}")
    if report.truncated:
        note("The list is cut; --json carries the counts and the cap.")


def print_review_queue(queue: ReviewQueue, *, json_out: bool) -> None:
    """The review queue as one JSON document, or as text on stdout."""
    if json_out:
        document(wire.review_queue(queue))
        return
    typer.echo(
        f"Review queue v{queue.version}: {queue.queued} of {queue.eligible} candidate(s) queued; "
        f"{queue.reviewed_excluded} reviewed and left out, {queue.gone} gone. "
        "Candidates to review, not confirmed errors."
    )
    for one in queue.items:
        typer.echo(f"{one.rank:>4}  {one.score:.4f}  {one.kind:<17} {one.key}  {one.reason}")
    if queue.held_by_quota:
        note(f"{queue.held_by_quota} candidate(s) held back by a per-class or per-sequence cap.")
