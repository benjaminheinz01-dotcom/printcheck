"""Shared test setup: make the project importable and provide STL fixtures."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from printcheck_core.samples import SAMPLES  # noqa: E402


@pytest.fixture
def stl_file(tmp_path):
    """Write a sample model to a temporary STL file and return its path.

    Usage in a test:  path = stl_file("cube_with_hole")
    Going through a real file (instead of using the mesh directly) also
    tests that STL reading and vertex merging work.
    """
    def _make(name: str) -> Path:
        path = tmp_path / f"{name}.stl"
        SAMPLES[name]().export(str(path))
        return path
    return _make
