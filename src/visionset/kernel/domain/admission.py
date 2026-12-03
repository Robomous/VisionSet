"""Whether a checkpoint may be offered or run: the verdict, apart from what it can do."""

from enum import StrEnum

from pydantic import BaseModel, ConfigDict


class AdmissionState(StrEnum):
    """What the project has decided about one exact checkpoint revision.

    ``unreviewed`` is what an existing connection or a typed-in model id has: it
    keeps running, and it is never offered in a curated list. ``pending`` is
    evidence still missing, and is never read as ``admitted``.
    """

    ADMITTED = "admitted"
    PENDING = "pending"
    DENIED = "denied"
    UNREVIEWED = "unreviewed"


class AdmissionVerdict(BaseModel):
    """One checkpoint revision's admission, with the sentence that explains it."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    state: AdmissionState
    reason: str | None = None

    @property
    def curatable(self) -> bool:
        return self.state is AdmissionState.ADMITTED
