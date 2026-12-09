# usage: from visionset.mcp._autostart import autostarting
"""Taking a job to ``in_progress`` on the first write, so an agent never has to say so.

Measured on real agent runs: without this, an agent writes every label in a job
and then has ``complete_job`` refuse, because nothing in its loop forced a start
until the very last call. It recovers — the kernel's sentence names the reachable
state — but the round trip is wasted, and a tool description can only warn about
the ceremony, not remove it.

Writes have a job gate of their own, and it leaves that reasoning intact:
``OPEN_JOB_STATES`` holds ``pending``, so a job nobody started is still a job
that may be written into.

**This is adapter policy over a kernel seam.** ``JOB_TRANSITIONS`` is untouched
and ``require_move`` is still the funnel; what this surface decides is only
*that* its writes start the job. The annotator page starts a job when a human
opens it, and this is that behaviour for the surface whose caller is a model.
The other two surfaces keep their explicit start — a CLI's explicitness is its
contract, and REST is what the page drives.

**The start is part of the write.** :meth:`JobService.starting_on_write` makes
the move inside the writer's own transaction, so a write that is refused — an
unknown annotation id, an asset whose labeling is over, a closed batch — rolls
the start back with it: the job stays ``pending`` and the error envelope has no
start to report. A write that changes nothing (an empty ``add_annotations``, a
mark to the state an asset already holds) starts nothing, but one that holds
the job and then finds nothing to do (``confirm_pre_labeled`` with no frame to
confirm) still starts it. Only ``pending``
moves; a job a concurrent caller started first reports no start rather than a
refusal, and a ``completed`` job is refused by the write's own gate
(``JobFinished``).
"""

from __future__ import annotations

from contextlib import AbstractContextManager
from uuid import UUID

from visionset.kernel.services import JobService, JobStart, WorkspaceService


def autostarting(workspace: WorkspaceService, job_id: UUID) -> AbstractContextManager[JobStart]:
    """Wrap one write so it starts the job if it is ``pending``; ``.started`` says whether it did.

    The boolean is the whole point: it is what every write tool reports back, so
    the move is never an invisible side effect of a call the agent made for
    another reason. Read it after the block.
    """
    return JobService(workspace).starting_on_write(job_id)
