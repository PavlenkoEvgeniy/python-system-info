"""Use case: collect a system snapshot."""

from __future__ import annotations

from ..domain.models import CollectionResult
from .ports import SystemCollector


class CollectSystemSnapshot:
    """Collect one snapshot through the configured port."""

    def __init__(self, collector: SystemCollector) -> None:
        self._collector = collector

    def execute(self) -> CollectionResult:
        """Return the collector's snapshot and notes."""
        return self._collector.collect()
