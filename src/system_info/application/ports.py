"""Ports implemented by infrastructure adapters."""

from __future__ import annotations

from pathlib import Path
from typing import Optional, Protocol

from ..domain.models import CollectionResult
from ..domain.release import Release


class SystemCollector(Protocol):
    """Collects one system snapshot from the host."""

    def collect(self) -> CollectionResult:
        """Collect the current operating-system and hardware state."""
        ...


class ReportWriter(Protocol):
    """Writes rendered report text to a destination."""

    def write(self, path: Path, text: str) -> None:
        """Write ``text`` to ``path``."""
        ...


class ReleaseFeed(Protocol):
    """Fetches the latest published release metadata."""

    def latest_release(self) -> Optional[Release]:
        """Return the latest release, or None when metadata is malformed."""
        ...
