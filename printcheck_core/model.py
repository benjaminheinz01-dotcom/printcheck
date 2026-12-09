"""Data classes that describe the result of a printability check."""

from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional


class Status(Enum):
    """Traffic-light status of a single check (or of the whole report)."""

    PASS = "pass"
    WARN = "warn"
    FAIL = "fail"

    @property
    def label(self) -> str:
        """German label shown to the user."""
        return {"pass": "Bestanden", "warn": "Warnung", "fail": "Fehler"}[self.value]

    @property
    def rank(self) -> int:
        """Severity as a number, so statuses can be compared (higher = worse)."""
        return {"pass": 0, "warn": 1, "fail": 2}[self.value]


@dataclass
class CheckResult:
    """Outcome of one check, e.g. 'Is the model watertight?'."""

    key: str                      # machine-readable id, e.g. "watertight"
    title: str                    # human-readable German title
    status: Status
    message: str                  # one-sentence explanation of the outcome
    details: Dict[str, object] = field(default_factory=dict)
    # Indices of the triangles affected by this problem. Used later to
    # highlight problem areas (e.g. in the web viewer).
    face_indices: List[int] = field(default_factory=list)
    # Problem edges as pairs of vertex indices (e.g. the rims of holes),
    # drawn as lines in the web viewer.
    edges: List[List[int]] = field(default_factory=list)
    # Optional split of face_indices into separate problem objects, e.g. one
    # entry per loose part: {"label", "faces", "percent", "small"}.
    groups: List[Dict[str, object]] = field(default_factory=list)


@dataclass
class Metrics:
    """Key figures of a model. Lengths in mm, volume in cm^3."""

    triangles: int
    vertices: int
    dimensions_mm: List[float]    # [x, y, z] size of the bounding box
    volume_cm3: Optional[float]   # None if the volume is not meaningful
    surface_area_cm2: float


@dataclass
class Report:
    """Everything printcheck found out about one model."""

    filename: str
    metrics: Metrics
    checks: List[CheckResult]
    settings: Dict[str, object] = field(default_factory=dict)

    @property
    def overall(self) -> Status:
        """Worst status of all checks: one error makes the whole model fail."""
        return max((c.status for c in self.checks), key=lambda s: s.rank, default=Status.PASS)

    def counts(self) -> Dict[Status, int]:
        """How many checks ended with each status."""
        return {s: sum(1 for c in self.checks if c.status is s) for s in Status}
