#!/usr/bin/env python3
"""Small local web server for printcheck.

Start:   .venv/bin/python webapp/app.py
Open:    http://127.0.0.1:8765

The server only listens on 127.0.0.1 (this computer). Uploaded files are
processed in memory and never stored or sent anywhere.

API
  GET  /api/examples            -> list of bundled example models
  POST /api/analyze             -> check a model (form: file or example, min_wall)
  POST /api/repair              -> repair a model and check the result
"""

import base64
import sys
from pathlib import Path

import numpy as np
from flask import Flask, jsonify, request, send_from_directory

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from printcheck_core import report_html  # noqa: E402
from printcheck_core.checks import analyze, load_mesh, mesh_from_bytes  # noqa: E402
from printcheck_core.repair import repair_mesh  # noqa: E402

STATIC = Path(__file__).resolve().parent / "static"
EXAMPLES = ROOT / "examples"
MAX_UPLOAD_MB = 200

app = Flask(__name__, static_folder=None)
app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD_MB * 1024 * 1024


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------

def _b64(array: np.ndarray, dtype) -> str:
    """Pack a numpy array as base64 text.

    Sending raw binary numbers is ~5x smaller and much faster to decode in
    the browser than a JSON list like [1.25, 3.5, ...].
    """
    return base64.b64encode(np.ascontiguousarray(array, dtype=dtype).tobytes()).decode("ascii")


class InputError(Exception):
    """Problem with the request (wrong file, missing data) -> HTTP 400."""


def _read_request():
    """Get (mesh, filename, min_wall) from an upload or an example name."""
    try:
        min_wall = float(request.form.get("min_wall", "0.8").replace(",", "."))
    except ValueError:
        raise InputError("Mindestwandstärke ist keine Zahl.")
    if not 0 < min_wall <= 50:
        raise InputError("Mindestwandstärke muss zwischen 0 und 50 mm liegen.")

    example = request.form.get("example")
    if example:
        # Only allow names from the list - never build paths from user input.
        available = {p.stem: p for p in EXAMPLES.glob("*.stl")}
        if example not in available:
            raise InputError("Unbekanntes Beispielmodell.")
        return load_mesh(available[example]), available[example].name, min_wall

    upload = request.files.get("file")
    if upload is None or not upload.filename:
        raise InputError("Keine Datei hochgeladen.")
    if not upload.filename.lower().endswith(".stl"):
        raise InputError("Bitte eine STL-Datei hochladen.")
    try:
        mesh = mesh_from_bytes(upload.read(), "stl")
    except ValueError as err:
        raise InputError(str(err))
    except Exception as err:  # corrupt or unsupported file
        raise InputError(f"Die Datei konnte nicht gelesen werden ({err}).")
    return mesh, Path(upload.filename).name, min_wall


def _report_to_json(mesh, report, repair_actions=None) -> dict:
    """Everything the browser needs: results, key figures and the geometry."""
    checks = []
    for c in report.checks:
        checks.append({
            "key": c.key,
            "title": c.title,
            "status": c.status.value,
            "label": c.status.label,
            "message": c.message,
            "details": c.details,
            "face_count": len(c.face_indices),
            "faces": _b64(np.asarray(c.face_indices), np.uint32),
            "edges": _b64(np.asarray(c.edges).reshape(-1), np.uint32),
            "groups": [{
                "label": g["label"],
                "percent": g["percent"],
                "small": g["small"],
                "face_count": len(g["faces"]),
                "faces": _b64(np.asarray(g["faces"]), np.uint32),
            } for g in c.groups],
        })
    m = report.metrics
    return {
        "filename": report.filename,
        "overall": {"status": report.overall.value, "label": report.overall.label},
        "counts": {s.value: n for s, n in report.counts().items()},
        "metrics": {
            "triangles": m.triangles,
            "vertices": m.vertices,
            "dimensions_mm": m.dimensions_mm,
            "volume_cm3": m.volume_cm3,
            "surface_area_cm2": m.surface_area_cm2,
        },
        "settings": report.settings,
        "checks": checks,
        "mesh": {
            # Exactly the triangles the checks were run on, so the face
            # numbers in "checks" point to the right triangles.
            "vertices": _b64(mesh.vertices, np.float32),
            "faces": _b64(mesh.faces, np.uint32),
        },
        "repair_actions": repair_actions,
        "report_html": report_html.render(report, repair_actions=repair_actions),
    }


# --------------------------------------------------------------------------
# Routes
# --------------------------------------------------------------------------

@app.get("/")
def index():
    return send_from_directory(STATIC, "index.html")


@app.get("/static/<path:name>")
def static_files(name):
    return send_from_directory(STATIC, name)


@app.get("/api/examples")
def examples():
    return jsonify(sorted(p.stem for p in EXAMPLES.glob("*.stl")))


@app.post("/api/analyze")
def api_analyze():
    mesh, name, min_wall = _read_request()
    report = analyze(mesh, filename=name, min_wall=min_wall)
    return jsonify(_report_to_json(mesh, report))


@app.post("/api/repair")
def api_repair():
    mesh, name, min_wall = _read_request()
    result = repair_mesh(mesh)
    repaired_name = f"{Path(name).stem}_repariert.stl"
    report = analyze(result.mesh, filename=repaired_name, min_wall=min_wall)
    data = _report_to_json(result.mesh, report, repair_actions=result.actions)
    # The repaired model as a ready-to-download binary STL.
    data["repaired_stl"] = base64.b64encode(result.mesh.export(file_type="stl")).decode("ascii")
    data["repaired_filename"] = repaired_name
    return jsonify(data)


@app.errorhandler(InputError)
def input_error(err):
    return jsonify({"error": str(err)}), 400


@app.errorhandler(413)
def too_large(_err):
    return jsonify({"error": f"Datei zu groß (max. {MAX_UPLOAD_MB} MB)."}), 413


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="printcheck Web-Oberfläche")
    parser.add_argument("--port", type=int, default=8765)  # 5000 is taken by AirPlay on macOS
    args = parser.parse_args()
    print(f"printcheck läuft auf http://127.0.0.1:{args.port}  (Beenden: ctrl+C)")
    app.run(host="127.0.0.1", port=args.port, debug=False)
