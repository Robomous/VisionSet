# usage: from visionset.kernel.domain import ClassSelection, apply_class_selection
"""Which of a release's frozen classes an export writes.

A selection is a value carried by an export request, a queued job's payload and
the export report, and it is resolved against the release's **frozen**
``Manifest.classes``, never the live schema, so a class renamed or removed after
publication still resolves as the release froze it. The release itself is never
changed: :func:`~visionset.kernel.domain.apply_class_selection` returns a new
manifest for the export to hand on.

Excluding a class is not a loss a format inflicts, so its accounting is kept in
:class:`ClassSelectionAccounting` rather than in the compatibility report's
``excluded_*`` counts, and it neither asks for nor grants ``allow_lossy``.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from visionset.kernel.domain.schema import LabelClass
from visionset.kernel.errors import InvalidClassSelection


class ClassSelection(BaseModel):
    """The classes an export keeps (``include``) or removes (``exclude``), by frozen name.

    One policy at a time: naming both is refused rather than merged. Names are
    stripped, deduplicated and sorted, so two requests naming the same classes
    are equal values. Both empty is the unfiltered export.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    include: tuple[str, ...] = ()
    exclude: tuple[str, ...] = ()

    @field_validator("include", "exclude")
    @classmethod
    def _normalized(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        names = [one.strip() for one in value]
        if any(not one for one in names):
            raise ValueError("a class selection cannot name a blank class")
        return tuple(sorted(set(names)))

    @model_validator(mode="after")
    def _one_policy(self) -> ClassSelection:
        if self.include and self.exclude:
            raise ValueError(
                "a class selection either includes or excludes classes, not both; "
                "name the classes to keep, or the classes to remove"
            )
        return self

    @classmethod
    def of(cls, *, include: Iterable[str] = (), exclude: Iterable[str] = ()) -> ClassSelection:
        """The selection a caller asked for, or refuse it the way an export does.

        Raises:
            InvalidClassSelection: a blank name, or both ``include`` and ``exclude``.
        """
        try:
            return cls(include=tuple(include), exclude=tuple(exclude))
        except ValidationError as exc:
            first = exc.errors(include_url=False, include_input=False)[0]
            raise InvalidClassSelection(str(first["msg"]).removeprefix("Value error, ")) from exc

    @property
    def is_unfiltered(self) -> bool:
        """Whether this selection keeps every class."""
        return not self.include and not self.exclude

    def resolve(self, classes: Sequence[LabelClass]) -> ResolvedClassSelection:
        """The retained and excluded class names, each in ``classes``' frozen order.

        Raises:
            InvalidClassSelection: a named class is not in ``classes``, or the
                selection would leave no class.
        """
        declared = [one.name for one in classes]
        unknown = sorted(set(self.include + self.exclude) - set(declared))
        if unknown:
            raise InvalidClassSelection(
                f"the class selection names {_quoted(unknown)}, which the release's frozen "
                f"classes do not declare; it declares {_quoted(declared) or 'no class'}"
            )
        if self.include:
            retained = tuple(name for name in declared if name in self.include)
        else:
            retained = tuple(name for name in declared if name not in self.exclude)
        if not retained:
            raise InvalidClassSelection(
                "the class selection leaves no class to export; keep at least one of "
                f"{_quoted(declared) or 'the release classes'}"
            )
        return ResolvedClassSelection(
            selection=self,
            retained=retained,
            excluded=tuple(name for name in declared if name not in retained),
        )


class ResolvedClassSelection(BaseModel):
    """A selection checked against one release's frozen classes."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    selection: ClassSelection
    retained: tuple[str, ...] = Field(min_length=1)
    excluded: tuple[str, ...] = ()


class ExcludedClass(BaseModel):
    """A class the selection removed, with the labels and assets it removed them from."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str
    annotations: int = Field(default=0, ge=0)
    assets: int = Field(default=0, ge=0)


class ClassSelectionAccounting(BaseModel):
    """What a class selection removed from one export, kept apart from a format's losses.

    ``include`` and ``exclude`` are the selection as normalized, so the record
    alone re-applies it. ``exported_classes`` names the retained classes in the
    release's frozen order; how a format numbers them is the format's own rule,
    and the vocabulary it writes is authoritative. ``excluded_classes``
    lists every removed class, in frozen order, an unused one with zero counts.
    ``removed_annotations`` and ``affected_assets`` count the labels removed and
    the assets that lost at least one; every asset is still exported, so an
    asset left with no label is written as a negative. ``removed_tracks`` counts
    the tracks dropped with their labels.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    include: tuple[str, ...] = ()
    exclude: tuple[str, ...] = ()
    exported_classes: tuple[str, ...] = ()
    excluded_classes: tuple[ExcludedClass, ...] = ()
    removed_annotations: int = Field(default=0, ge=0)
    affected_assets: int = Field(default=0, ge=0)
    removed_tracks: int = Field(default=0, ge=0)

    @property
    def selection(self) -> ClassSelection:
        """The selection this records, by value."""
        return ClassSelection(include=self.include, exclude=self.exclude)


def _quoted(names: Iterable[str]) -> str:
    return ", ".join(repr(one) for one in names)
