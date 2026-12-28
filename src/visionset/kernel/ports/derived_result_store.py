from collections.abc import Callable, Iterable, Sequence
from typing import Protocol, runtime_checkable

from visionset.kernel.domain import DerivedResultKey, DerivedResultUsage, PublishOutcome


@runtime_checkable
class DerivedResultStore(Protocol):
    """A bounded store of answers that can be computed again.

    Nothing here is a record: any entry, or the whole store, may vanish at any time, and
    nothing may depend on one being there. No method raises because the store is damaged,
    busy, full or missing.
    """

    def get(self, key: DerivedResultKey) -> bytes | None:
        """The payload published under exactly this key, or ``None``.

        Never writes, repairs or deletes anything, so a query may call it. ``None`` is always
        a legal answer, whatever was published before.
        """
        ...

    def get_many(self, keys: Iterable[DerivedResultKey]) -> dict[DerivedResultKey, bytes]:
        """:meth:`get` for each key, in one pass. A key with nothing published is left out."""
        ...

    def publish(
        self, key: DerivedResultKey, payload: bytes, *, still_current: Callable[[], bool]
    ) -> PublishOutcome:
        """Keep ``payload`` under ``key``, replacing an earlier one whole or not at all.

        This writes, so it belongs to an operation somebody asked for by name, never to a
        query. ``still_current`` reads the evidence again and says whether it still has the
        revisions in ``key``; it runs before any lock is taken, because it may read a whole
        scope. When it says no, nothing is stored. When it raises, as a cancelled job does,
        the exception propagates and nothing is stored.
        """
        ...

    def publish_many(
        self,
        entries: Sequence[tuple[DerivedResultKey, bytes]],
        *,
        still_current: Callable[[], bool],
    ) -> PublishOutcome:
        """:meth:`publish` for several answers at once: all of them are kept, or none.

        ``still_current`` runs once and answers for every key.
        """
        ...

    def clear(self) -> bool:
        """Drop every entry and give the space back. False when the store could not be emptied.

        Needs no free space. A publish running meanwhile may report ``stored`` and lose its entry.
        """
        ...

    def usage(self) -> DerivedResultUsage:
        """What the store holds now. Never writes; a store that cannot be read has no entries."""
        ...
