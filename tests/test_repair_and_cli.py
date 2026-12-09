"""Tests for the repair function, the reports and the command line."""

import pytest
import trimesh

from printcheck_core import report_html, report_terminal
from printcheck_core.checks import analyze, load_mesh
from printcheck_core.cli import main
from printcheck_core.model import Status
from printcheck_core.repair import repair_mesh


@pytest.mark.parametrize("name", ["cube_with_hole", "cube_flipped_face", "cube_inverted"])
def test_repair_fixes_holes_and_normals(stl_file, name):
    mesh = load_mesh(stl_file(name))
    repaired = repair_mesh(mesh).mesh
    report = analyze(repaired)
    assert report.overall is Status.PASS
    assert report.metrics.volume_cm3 == pytest.approx(8.0)


def test_repair_closes_large_hole():
    # A sphere with its top cut off has a hole with many edges,
    # which trimesh's own fill_holes() cannot close.
    sphere = trimesh.creation.icosphere(subdivisions=3, radius=10)
    sphere.update_faces(sphere.triangles_center[:, 2] < 7)
    sphere.remove_unreferenced_vertices()
    assert not sphere.is_watertight

    repaired = repair_mesh(sphere).mesh
    assert repaired.is_watertight
    assert repaired.is_winding_consistent
    assert repaired.volume > 0


def test_repair_does_not_change_original(stl_file):
    mesh = load_mesh(stl_file("cube_with_hole"))
    n_faces = len(mesh.faces)
    repair_mesh(mesh)
    assert len(mesh.faces) == n_faces


def test_repair_keeps_cavity(stl_file):
    # The inner cavity of a hollow model must stay a cavity (not be flipped).
    mesh = load_mesh(stl_file("hollow_box"))
    repaired = repair_mesh(mesh).mesh
    assert repaired.volume == pytest.approx(mesh.volume)


def test_terminal_report_without_color(stl_file):
    report = analyze(load_mesh(stl_file("cube_with_hole")), filename="x.stl")
    text = report_terminal.render(report, color=False)
    assert "Fehler" in text and "Wasserdicht" in text
    assert "\033[" not in text                             # no colour codes


def test_html_report_is_complete(stl_file):
    report = analyze(load_mesh(stl_file("two_bodies")), filename="<b>name.stl")
    page = report_html.render(report)
    assert page.startswith("<!DOCTYPE html>")
    assert "Lose Teile" in page
    assert "&lt;b&gt;name.stl" in page                     # file names are escaped


def test_cli_exit_codes(stl_file, capsys):
    assert main([str(stl_file("cube")), "--no-color"]) == 0
    assert main([str(stl_file("two_bodies")), "--no-color"]) == 1
    assert main([str(stl_file("cube_with_hole")), "--no-color"]) == 2
    assert main(["missing.stl"]) == 3


def test_cli_html_and_repair(stl_file, tmp_path, capsys):
    src = stl_file("cube_with_hole")
    html_out = tmp_path / "bericht.html"
    stl_out = tmp_path / "fixed.stl"
    code = main([str(src), "--report", "html", "-o", str(html_out),
                 "--repair", "--repair-output", str(stl_out), "--min-wall", "0,8", "--no-color"])
    assert code == 0                                       # repaired model passes
    assert html_out.exists() and stl_out.exists()
    assert load_mesh(stl_out).is_watertight
    assert "Nach der Reparatur: Bestanden" in capsys.readouterr().out
