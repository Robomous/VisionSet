# usage: from visionset.server.page import Page
"""The envelope every collection answers with, shared by the wire-model modules."""

from __future__ import annotations

from typing import Generic, TypeVar

from pydantic import BaseModel

T = TypeVar("T")


# Every collection answers with this envelope rather than a bare JSON array,
# because an array cannot grow a field without breaking every client that parsed
# it. ``total`` means "matching the query" rather than "in this page", which is
# what lets ``limit``/``offset`` be added to a route without moving the shape a
# client already parsed.
#
# This class is never a response model itself; a concrete subclass is. FastAPI
# names a parametrised generic ``Page_ProjectOut_`` in the spec, which is not a
# name to hand a client generator. ``Generic[T]`` rather than the PEP 695
# ``class Page[T]`` syntax: the latter is 3.12+ only, and ``requires-python``
# floors at 3.11.
class Page(BaseModel, Generic[T]):
    """One page of a collection."""

    items: list[T]
    total: int
