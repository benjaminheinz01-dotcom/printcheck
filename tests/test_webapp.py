"""Tests for the web server API (uses Flask's built-in test client, no browser)."""

import base64
import io
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "webapp"))
from app import app  # noqa: E402


@pytest.fixture
def client():
    return app.test_client()


def decode(b64, dtype):
    return np.frombuffer(base64.b64decode(b64), dtype=dtype)


def upload(stl_file, name):
    return {"file": (io.BytesIO(stl_file(name).read_bytes()), f"{name}.stl")}


def test_examples_are_listed(client):
    names = client.get("/api/examples").get_json()
    assert names == ["Beckenfraktur_PENGWIN-006", "Femur_NIH-3DPX-000168"]


def test_real_example_is_analysed(client):
    # Real CT segmentation (NIH femur): closed and consistently oriented.
    res = client.post("/api/analyze", data={"example": "Femur_NIH-3DPX-000168"})
    assert res.status_code == 200
    body = res.get_json()
    status = {c["key"]: c["status"] for c in body["checks"]}
    assert status["watertight"] == "pass" and status["normals"] == "pass"
    assert body["metrics"]["triangles"] == 33_990


def test_analyze_upload_returns_geometry_and_problem_faces(client, stl_file):
    data = stl_file("cube_with_hole").read_bytes()
    res = client.post("/api/analyze", data={"file": (io.BytesIO(data), "test.stl"), "min_wall": "0,8"},
                      content_type="multipart/form-data")
    assert res.status_code == 200
    body = res.get_json()
    assert body["overall"]["status"] == "fail"

    faces = decode(body["mesh"]["faces"], np.uint32).reshape(-1, 3)
    vertices = decode(body["mesh"]["vertices"], np.float32).reshape(-1, 3)
    assert len(faces) == body["metrics"]["triangles"]
    assert faces.max() < len(vertices)

    holes = next(c for c in body["checks"] if c["key"] == "open_edges")
    hole_faces = decode(holes["faces"], np.uint32)
    hole_edges = decode(holes["edges"], np.uint32).reshape(-1, 2)
    assert len(hole_faces) == holes["face_count"] > 0
    assert hole_faces.max() < len(faces)              # indices point into the sent mesh
    assert len(hole_edges) == 4                       # square hole = 4 rim edges


def test_repair_returns_downloadable_stl(client, stl_file):
    res = client.post("/api/repair", data=upload(stl_file, "cube_with_hole"),
                      content_type="multipart/form-data")
    body = res.get_json()
    assert body["overall"]["status"] == "pass"
    assert body["repaired_filename"] == "cube_with_hole_repariert.stl"
    assert len(base64.b64decode(body["repaired_stl"])) > 84   # binary STL header is 84 bytes


@pytest.mark.parametrize("form, message", [
    ({"example": "../../etc/passwd"}, "Unbekanntes Beispielmodell"),
    ({}, "Keine Datei"),
    ({"example": "Femur_NIH-3DPX-000168", "min_wall": "abc"}, "keine Zahl"),
    ({"example": "Femur_NIH-3DPX-000168", "min_wall": "-1"}, "zwischen 0 und 50"),
])
def test_bad_requests_are_rejected(client, form, message):
    res = client.post("/api/analyze", data=form)
    assert res.status_code == 400
    assert message in res.get_json()["error"]


def test_non_stl_upload_is_rejected(client):
    res = client.post("/api/analyze", data={"file": (io.BytesIO(b"hello"), "notes.txt")},
                      content_type="multipart/form-data")
    assert res.status_code == 400
