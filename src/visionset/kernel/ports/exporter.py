from collections.abc import Callable, Mapping
from pathlib import Path
from typing import BinaryIO, Final, Protocol, runtime_checkable

from visionset.kernel.domain import (
    DepthWriting,
    ExportTarget,
    GeometryType,
    Manifest,
    Release,
    SplitAssignment,
)
from visionset.kernel.errors import (
    ExportTargetConflict,
    ExportTargetNotFound,
    InvalidExportTarget,
)

ContentReader = Callable[[str], BinaryIO]
"""Resolve one content hash to the bytes behind it, for the duration of a call.

A :class:`Manifest` names every asset by ``content_hash`` and by a workspace-local
``uri``, and **neither of those is a file an exporter can open**. A ``uri`` is
where the bytes were first *seen*: the original ingest path, which may have been
deleted since, or — for a frame cut out of a clip — a locator like
``/clips/drive.mp4#frame=12`` that was never a file at all. The bytes live in the
blob store, under a layout only the blob store knows.

So a format that lays out images gets this, and nothing wider. It is a plain
callable rather than the :class:`~visionset.kernel.ports.BlobStore` port because
the difference is authority: a reader can read, where the port can also ``put``,
and a plugin that could write into the content store could give a release bytes
nobody published. ``ReleaseService.export`` composes it, so the plugin never sees
a workspace, a path layout or a port.

**It raises rather than returning ``None``** when the bytes are gone — a released
asset whose blob is missing is damage, and an exporter that swallowed it would
write a training set quietly missing images, which is why this signature has no
error branch to ignore.

The handle is open and positioned at the start; the caller closes it. A file
already read once must be re-requested rather than rewound, because nothing
promises two calls return the same object.
"""


@runtime_checkable
class Exporter(Protocol):
    """A dataset-format exporter plugin.

    Implementations are discovered via the ``visionset.formats`` entry-point
    group, so third-party distributions can plug in. Any coordinate
    normalization a format requires happens here — never in the domain.

    The manifest comes in beside the release rather than off it. A ``Release``
    only *names* its manifest, because the document lives in the blob store and
    can be megabytes; an exporter given the release alone would hold a hash and
    no way to resolve it, since the kernel hands its plugins domain values and
    never a port. ``ReleaseService.manifest`` is what a caller resolves it with.

    ``content`` is how a format that lays out images gets them; see
    :data:`ContentReader` for why a ``uri`` is not a file and why this is a
    callable rather than a port. A format writing only labels ignores it.

    ``assignment`` is the release's split recipe cut over its **whole** frozen
    manifest - the folds ``ReleaseService.assignment`` reports - or ``None`` for
    a release published without one. A plugin places assets by it and never
    cuts its own: the manifest it is handed may hold fewer assets than the
    release froze, and a cut by count over fewer assets draws other boundaries.
    A plugin whose ``export`` does not accept the keyword is called without it.

    ``export`` writes into ``dest``, which the caller has already created, and
    returns nothing. Counting what was written is ``ReleaseService.export``'s job
    precisely because it must not be the plugin's: a number reported by the thing
    it describes is not checkable.

    **``dest`` exists and may already hold an earlier run's output.** Nothing
    promises it is empty — the kernel will not delete files under a path a caller
    named — so an implementation laying out subdirectories creates them with
    ``exist_ok=True``, and one writing a file writes it rather than appending. A
    caller that needs the directory to describe exactly one run clears it first;
    the REST surface does, because it owns the path it passes.
    """

    format_name: str

    #: Whether this format drops information the kernel can represent.
    #:
    #: A property of the **format**, not of a particular release: a bbox-only
    #: format loses a polygon whether or not today's dataset happens to hold one,
    #: and asking per release would mean re-answering on every export and getting
    #: a different answer as the data drifted. Declared once, in the plugin, by
    #: whoever knows what the format can express.
    #:
    #: Everything the domain allows counts — geometry variants, attribute kinds,
    #: per-annotation provenance and confidence. A format carrying all of it sets
    #: ``False`` and never thinks about this again; ``LossyExportNotConsented`` is
    #: what a ``True`` costs the caller, unless ``loses`` below says what it covers.
    lossy: bool

    #: Which geometries this format can write.
    #:
    #: The **checkable** half of ``lossy``. The flag above is a blanket statement
    #: a plugin makes about itself and nobody can verify; this is a list a report
    #: can be computed against, which is what turns "this format is lossy" into
    #: "this release loses 1,204 polygon annotations across 310 assets".
    #:
    #: Declared over ``GeometryType`` — every name the domain can address, not
    #: only the three an ``Annotation`` may carry today — so a format that will
    #: one day write masks says so once and the report widens with the union
    #: rather than with a second edit here.
    #:
    #: A format supporting everything still sets ``lossy`` honestly: the two
    #: answer different questions, and attributes, confidence and provenance are
    #: outside what a geometry list can see.
    supported_geometries: frozenset[GeometryType]

    #: Which geometries this format writes, but not as they stand.
    #:
    #: Without it, ``supported_geometries`` gets read with two intents.
    #: ``_compatibility`` reads "not supported" as *absent from the output*, while
    #: the YOLO and VOC exporters read it as *convert to something I can write*
    #: and emit a polygon as its axis-aligned bounding box under the polygon's own
    #: class name. Both readings are defensible, which is what makes the report
    #: wrong rather than the code buggy: the model had no word for **carried, but
    #: reduced**.
    #:
    #: Declare a geometry here when an annotation of it reaches the output having
    #: lost something the kernel could represent. Declare it in
    #: ``supported_geometries`` when it arrives intact, and in **neither** when it
    #: is not written at all. The two sets are disjoint — a geometry cannot be
    #: both intact and reduced — and ``_compatibility`` lets ``supported`` win if
    #: a plugin says both, because writing something whole is the weaker claim to
    #: doubt.
    #:
    #: Empty is the right answer for most formats, and for both reasons: COCO
    #: writes a polygon as a polygon, and a format writing nothing reduces nothing.
    #: A format that converts silently is the one this field exists to stop.
    degraded_geometries: frozenset[GeometryType]

    # Optional, read with ``getattr`` so existing plugins need not declare it:
    # ``solitary_geometries: frozenset[GeometryType]`` names supported geometries
    # written only when the export carries no other geometry. The compatibility
    # report counts them dropped whenever anything else is written.

    # Optional, read with ``getattr``: ``loses: frozenset[ExportFacet]`` is
    # everything ``lossy = True`` covers beyond the geometry sets. Consent is
    # then asked only when the written labels hold one of them; a lossy format
    # declaring none asks every time, since its loss cannot be checked.
    # ``loses_in(manifest: Manifest) -> frozenset[ExportFacet]`` adds the facets
    # only some releases lose, such as tracks of a sequence the format cannot
    # lay out; the report reads it beside ``loses``. A loss of
    # ``vertex_visibility`` reports ``unjudged_vertices`` with it, not beside it.

    # Optional, read with ``getattr``: ``export_notes: tuple[str, ...]`` are
    # sentences the compatibility report carries as ``format_notes``, for what
    # every export of the format writes in place of something no release holds.
    # ``notes_in(manifest: Manifest) -> tuple[str, ...]`` adds the ones only
    # some releases earn, after ``export_notes``: a label written past its
    # picture's edge, say. It is handed the release as the export writes it,
    # without the labels the report counts dropped and with a recipe's base
    # images in place of the stored ones, so a count it makes is of the output.

    # Optional, read with ``getattr``: ``tracked_only: bool`` says the format
    # writes a label only as an observation of a released track, as a MOT
    # sequence does. The compatibility report counts every other label dropped.

    # Optional, read with ``getattr``: ``text_only: bool`` says the format writes a
    # label only when its class designates a transcription. The compatibility
    # report counts every other label dropped.

    # Optional, read with ``getattr``: ``single_tag: bool`` says the format
    # writes one classification tag per asset, the one the domain's
    # ``single_tag`` keeps, and leaves an asset with none out. The compatibility
    # report counts the other tags dropped and those assets in ``untagged_assets``.

    # Optional, read with ``getattr``: ``judged_as: Mapping[GeometryType, LabelKind]``
    # names the gated label kind the format writes a geometry as, as
    # ``coco-panoptic`` writes masks and polygons as panoptic segments. A recipe's steps are
    # then judged over those labels as ``resolve_augmentation`` judges the kind.

    # Optional, read with ``getattr``: ``writes_composites: bool`` says the format
    # writes every box of an image composed from several train images, such as a
    # ``mosaic`` variant, as an independent object with no sequence or track
    # identity. A recipe step that reads donors is refused for a format without it.

    # Optional, read through :func:`supported_modalities_of`:
    # ``supported_modalities: frozenset[str]`` names the asset modalities this
    # format can write. A plain ``str`` set, matching ``Asset.modality``: a
    # modality is a value a *format* declares, and a build that has never heard
    # of one should report it as unsupported rather than refuse to load the
    # plugin. A plugin declaring none writes images, as every plugin did before
    # scans existed. A version-5 ``ManifestAsset`` records its modality, and an
    # asset whose modality is not in this set is reported dropped by
    # ``_compatibility`` in ``release_service.py`` and never handed to the plugin.

    # Optional, read through :func:`depth_writing_of`: ``writes_depth: DepthWriting``
    # says the format writes an image's depth map, exactly or quantised. It reads
    # the map's VSDEPTH1 bytes through ``content`` under ``ManifestAsset.depth``'s
    # hash. A format declaring none writes no depth map, and the compatibility
    # report counts a release's maps as the ``depth`` facet uncarried; a quantising
    # one is reported as ``depth_precision``. Both ask consent.

    # Optional, read with ``getattr``: ``writes_text: bool`` says the format writes
    # a text region's transcription and its unreadable mark. A format declaring
    # none is reported as not carrying the ``transcription`` facet whenever a
    # written label is of a class that designates text, and that asks consent
    # whatever the format's ``lossy`` or ``loses``. ``keeps_text_attributes: bool``
    # says a format without ``writes_text`` still writes every string and boolean
    # attribute whole and reads it back, so the string survives and only the class's
    # text designation does not: the report notes that and asks nothing.

    # Optional, read with ``getattr``: ``refusal_in(manifest: Manifest) -> str | None``
    # is the sentence ``export`` would raise as ``ExportSourceUnreadable`` for the
    # manifest it is handed, whatever the consent, so the check reports it as
    # ``refusal`` first. The caller keeps the answer, so it must depend on the
    # manifest alone. It runs on previews: prefer one pass over the manifest.
    # ``reduces_in(manifest: Manifest) -> Collection[UUID]`` names labels written
    # reduced though their geometry is supported, which the report counts degraded.
    # ``drops_in(manifest: Manifest) -> Collection[UUID]`` names labels left out
    # though their geometry is written, such as a polygon with no height in a boxes
    # format, which the report counts dropped. An export is handed the
    # manifest without them.

    #: Which models a person can train on this format's output.
    #:
    #: At least one, so every installed format is reachable through the one
    #: target control a surface renders — an exporter with no target would be a
    #: format nothing can address. A non-YOLO format declares a single target
    #: named after its own ``format_name``, family ``other``, so exporting to it
    #: is the same gesture as exporting to a trainer.
    #:
    #: Names are unique across every installed plugin — :func:`resolve_target`
    #: is what turns one into an exporter — and each target's
    #: ``supported_geometries`` stays within the exporter's own, which
    #: :func:`validate_targets` checks: a target is a promise about this
    #: exporter's output, and one promising a geometry the format never writes
    #: would make the catalog describe files that do not appear.
    targets: frozenset[ExportTarget]

    def export(
        self,
        release: Release,
        manifest: Manifest,
        dest: Path,
        *,
        content: ContentReader,
        assignment: SplitAssignment | None,
    ) -> None: ...


#: What a plugin that declares no ``supported_modalities`` writes.
DEFAULT_SUPPORTED_MODALITIES: Final[frozenset[str]] = frozenset({"image"})


def supported_modalities_of(exporter: Exporter) -> frozenset[str]:
    """The modalities ``exporter`` writes: its declaration, or images alone."""
    declared: frozenset[str] = getattr(
        exporter, "supported_modalities", DEFAULT_SUPPORTED_MODALITIES
    )
    return declared


def depth_writing_of(exporter: Exporter) -> DepthWriting | None:
    """How ``exporter`` writes a depth map, or ``None`` when it writes none."""
    declared: DepthWriting | None = getattr(exporter, "writes_depth", None)
    return None if declared is None else DepthWriting(declared)


def validate_targets(exporter: Exporter) -> None:
    """Check an exporter's target declarations against the exporter itself.

    There must be at least one, because the target control is the one gesture
    every surface renders and an exporter declaring none would be installed
    yet unreachable. Every target's ``supported_geometries`` must stay within
    what the exporter writes at all — its ``supported_geometries`` and its
    ``degraded_geometries`` together — so a defective declaration is refused
    where it can be named rather than surfacing as a catalog entry whose
    exports are missing what it promised. Degraded counts because a target
    carries what reaches the output, reduced or not: a format writing every
    lane resampled still has a target that carries lanes.

    Raises:
        InvalidExportTarget: the exporter declares no target, or a target
            claims a geometry, or depth maps, the exporter does not write.
    """
    if not exporter.targets:
        raise InvalidExportTarget(
            f"format {exporter.format_name!r} declares no export target, so nothing "
            f"can address it; declare at least one"
        )
    written = exporter.supported_geometries | exporter.degraded_geometries
    for target in exporter.targets:
        if target.carries_depth and depth_writing_of(exporter) is None:
            raise InvalidExportTarget(
                f"format {exporter.format_name!r} declares target {target.name!r} "
                f"carrying depth maps, and writes none"
            )
        undeliverable = target.supported_geometries - written
        if undeliverable:
            claimed = ", ".join(sorted(one.value for one in undeliverable))
            raise InvalidExportTarget(
                f"format {exporter.format_name!r} declares target {target.name!r} "
                f"supporting geometries it does not write: {claimed}"
            )


def validate_installed(installed: Mapping[str, Exporter]) -> None:
    """Check every installed exporter's declarations, and that no target name is shared.

    The registry-wide half of the contract :func:`validate_targets` checks per
    plugin: a target name resolves to exactly one exporter, so two plugins
    declaring one name would make the catalog ambiguous before anybody asked
    for it.

    Raises:
        InvalidExportTarget: a plugin declares a target it cannot deliver.
        ExportTargetConflict: two plugins declare a target under one name.
    """
    declared_by: dict[str, str] = {}
    for exporter in installed.values():
        validate_targets(exporter)
        for target in exporter.targets:
            other = declared_by.setdefault(target.name, exporter.format_name)
            if other != exporter.format_name:
                formats = ", ".join(sorted((other, exporter.format_name)))
                raise ExportTargetConflict(
                    f"target {target.name!r} is declared by more than one installed format "
                    f"({formats}); remove one of the distributions"
                )


def resolve_target(installed: Mapping[str, Exporter], name: str) -> tuple[Exporter, ExportTarget]:
    """The exporter declaring that target, and the declaration itself.

    Pure resolution over exporters already in hand, the way ``pick`` resolves a
    format name: the kernel may not scan entry points, so whoever composed the
    call passes what is installed.

    Raises:
        ExportTargetNotFound: no installed exporter declares the name.
        ExportTargetConflict: more than one installed exporter declares it.
    """
    matches = [
        (exporter, target)
        for exporter in installed.values()
        for target in exporter.targets
        if target.name == name
    ]
    if not matches:
        every = tuple(
            sorted(target.name for exporter in installed.values() for target in exporter.targets)
        )
        known = ", ".join(every) or "none"
        raise ExportTargetNotFound(
            f"no installed exporter declares target {name!r}; installed targets: {known}",
            installed=every,
        )
    if len(matches) > 1:
        formats = ", ".join(sorted(exporter.format_name for exporter, _ in matches))
        raise ExportTargetConflict(
            f"target {name!r} is declared by more than one installed format ({formats}); "
            "remove one of the distributions, or export by format name"
        )
    return matches[0]
