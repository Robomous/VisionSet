# usage: from visionset.server.prelabel_models import JobPreLabelRequest
"""A job's pre-label request on the wire: the shared request, plus a window over the job's assets.

Beside ``models.py`` rather than in it, for the reason ``sequence_models.py`` is: that
module is at its size ceiling. A class docstring ships verbatim in ``openapi.json``.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, StrictInt

from visionset.server.models import PreLabelRequest


class PreLabelRangeBody(BaseModel):
    """A window over one job's assets, in the job's stored membership order."""

    model_config = ConfigDict(extra="forbid")

    #: The first position the window covers, from 0.
    start: StrictInt
    #: How many positions it covers, 1 to 1000; a window running past the job's
    #: last asset ends there.
    count: StrictInt


class JobPreLabelRequest(PreLabelRequest):
    """A pre-label request for one job, which may narrow the run to a window of its assets."""

    #: Only the job's assets at these positions are candidates, counted in the
    #: job's stored membership order; inside the window the entry rule is unchanged. Absent or
    #: `null`: the whole job. A window starting at a position the job does not
    #: hold, or covering more than 1000 assets, is 422 `INVALID_PRE_LABEL_RANGE`.
    #: The range is part of what a run is asked, so a live run over another range
    #: is 409 `PRE_LABEL_RUN_CONFLICT`.
    asset_range: PreLabelRangeBody | None = None
