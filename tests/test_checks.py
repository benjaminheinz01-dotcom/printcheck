"""Tests for the individual checks, using self-generated models."""

import pytest

from printcheck_core.checks import analyze, load_mesh
from printcheck_core.model import Status


def statuses(path, **kwargs):
    """Run all checks and return {check key: status}."""
    report = analyze(load_mesh(path), filename=path.name, **kwargs)
    return {c.key: c.status for c in report.checks}, report


def test_clean_cube_passes_everything(stl_file):
    result, report = statuses(stl_file("cube"))
    assert all(s is Status.PASS for s in result.values())
    assert report.overall is Status.PASS


def test_cube_metrics(stl_file):
    _, report = statuses(stl_file("cube"))
    m = report.metrics
    assert m.triangles == 12
    assert m.dimensions_mm == [20.0, 20.0, 20.0]
    assert m.volume_cm3 == pytest.approx(8.0)          # 20^3 mm^3 = 8 cm^3


def test_hole_is_detected(stl_file):
    result, report = statuses(stl_file("cube_with_hole"))
    assert result["watertight"] is Status.FAIL
    assert result["open_edges"] is Status.FAIL
    hole_check = next(c for c in report.checks if c.key == "open_edges")
    assert hole_check.details["holes"] == 1
    assert hole_check.details["open_edges"] == 4
    assert report.metrics.volume_cm3 is None             # no volume for open surfaces


def test_flipped_triangle_is_detected(stl_file):
    result, report = statuses(stl_file("cube_flipped_face"))
    assert result["normals"] is Status.FAIL
    assert report.metrics.volume_cm3 is None             # volume would be wrong


def test_inverted_model_is_detected(stl_file):
    result, _ = statuses(stl_file("cube_inverted"))
    assert result["normals"] is Status.FAIL


def test_thin_walls_are_detected(stl_file):
    result, report = statuses(stl_file("thin_wall_box"), min_wall=0.8)
    assert result["thin_walls"] is Status.FAIL
    check = next(c for c in report.checks if c.key == "thin_walls")
    assert check.details["min_thickness_mm"] == pytest.approx(0.4, abs=0.01)


def test_min_wall_threshold_is_respected(stl_file):
    # The same 0.4 mm walls are fine if we only require 0.3 mm.
    result, _ = statuses(stl_file("thin_wall_box"), min_wall=0.3)
    assert result["thin_walls"] is Status.PASS


def test_hollow_model_is_not_reported_as_loose_parts(stl_file):
    # A cavity (like a marrow cavity) is a second shell but not a loose part.
    result, report = statuses(stl_file("hollow_box"))
    assert result["bodies"] is Status.PASS
    check = next(c for c in report.checks if c.key == "bodies")
    assert check.details["cavities"] == 1
    assert report.overall is Status.PASS


def test_loose_part_is_detected(stl_file):
    result, report = statuses(stl_file("two_bodies"))
    assert result["bodies"] is Status.WARN
    check = next(c for c in report.checks if c.key == "bodies")
    assert check.details["bodies"] == 2
    assert check.details["loose_parts"] == 1
    assert len(check.face_indices) == 12                 # the 12 triangles of the small cube
    assert len(check.groups) == 1 and check.groups[0]["small"]


def test_each_fragment_is_reported_separately():
    # Like a fracture: a main body, two larger fragments and one tiny crumb.
    import trimesh
    from printcheck_core.checks import analyze
    parts = [trimesh.creation.box((20, 20, 20))]
    for i, edge in enumerate((10.0, 8.0, 1.0)):
        b = trimesh.creation.box((edge, edge, edge))
        b.apply_translation([30.0 * (i + 1), 0, 0])
        parts.append(b)
    report = analyze(trimesh.util.concatenate(parts), "fraktur.stl", 0.8)
    check = next(c for c in report.checks if c.key == "bodies")
    assert [g["small"] for g in check.groups] == [False, False, True]
    assert check.groups[0]["percent"] == pytest.approx(12.5)        # 10^3 / 20^3
    assert all(len(g["faces"]) == 12 for g in check.groups)       # faces kept per part
    assert check.details["separate_parts"] == 2 and check.details["loose_parts"] == 1
    assert "Teil 2 (12,5 %)" in check.message


def test_missing_file_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_mesh(tmp_path / "does_not_exist.stl")
