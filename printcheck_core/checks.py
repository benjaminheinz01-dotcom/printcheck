"""Printability checks and key metrics for triangle meshes.

All lengths are interpreted as millimetres. STL files carry no unit, but
slicers and medical segmentation tools (e.g. 3D Slicer) use mm by default.

Every check takes a ``trimesh.Trimesh`` and returns a ``CheckResult`` with a
traffic-light ``Status``. The checks never modify the mesh.
"""

from pathlib import Path
from typing import List, Union

import numpy as np
import trimesh

from .model import CheckResult, Metrics, Report, Status

# A separate body is called a "loose part" if it is smaller than this share
# of the largest body (by volume, or by surface area if it is not closed).
LOOSE_PART_RATIO = 0.01

# Share of the (sampled) surface that may be thinner than the limit before
# the thin-wall check turns from "warning" into "error".
THIN_WALL_FAIL_RATIO = 0.05

# Walls are measured up to this multiple of the minimum wall thickness.
# Thicker walls are simply "thick enough"; not measuring them is what keeps
# the check fast on large models.
SEARCH_FACTOR = 3.0

# Wall thickness is measured on at most this many triangles. Models with
# fewer triangles (most models) are measured completely; this takes about
# 5 s for 330,000 triangles on a laptop.
DEFAULT_SAMPLES = 200_000

# Rays per batch in the wall-thickness check; limits memory use (see
# _short_ray_thickness).
RAY_BATCH = 10_000


# --------------------------------------------------------------------------
# Loading
# --------------------------------------------------------------------------

def load_mesh(path: Union[str, Path]) -> trimesh.Trimesh:
    """Read an STL (or other mesh) file into a single triangle mesh.

    ``process=True`` merges duplicate vertices. This matters for STL files:
    they store every triangle with its own three corner points, so without
    merging no two triangles would be "connected" and every check would fail.
    """
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"Datei nicht gefunden: {path}")
    mesh = trimesh.load(str(path), force="mesh", process=True)
    if not isinstance(mesh, trimesh.Trimesh) or len(mesh.faces) == 0:
        raise ValueError(f"Keine Dreiecke in der Datei gefunden: {path}")
    return mesh


def mesh_from_bytes(data: bytes, file_type: str = "stl") -> trimesh.Trimesh:
    """Like ``load_mesh``, but for file contents already in memory (web upload)."""
    import io
    mesh = trimesh.load(io.BytesIO(data), file_type=file_type, force="mesh", process=True)
    if not isinstance(mesh, trimesh.Trimesh) or len(mesh.faces) == 0:
        raise ValueError("Keine Dreiecke in der Datei gefunden.")
    return mesh


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------

def _edge_usage(mesh: trimesh.Trimesh):
    """Count how many triangles share each (undirected) edge.

    In a closed, clean surface every edge belongs to exactly two triangles.
    1 triangle  -> open edge (border of a hole)
    >2 triangles -> non-manifold edge (surfaces touch in an impossible way)

    Returns (unique_edges, counts, inverse) where ``inverse`` maps every row of
    ``mesh.edges_sorted`` to its row in ``unique_edges``.
    """
    unique, inverse, counts = np.unique(
        mesh.edges_sorted, axis=0, return_inverse=True, return_counts=True
    )
    return unique, counts, inverse.reshape(-1)


def _plural(n: int, singular: str, plural: str) -> str:
    """'1 Loch' / '3 Löcher' - small helper for readable German messages."""
    return f"{n} {singular if n == 1 else plural}"


def _de(value: float, digits: int = 2) -> str:
    """Number with German decimal comma, e.g. 0.8 -> '0,8' (trailing zeros dropped)."""
    text = f"{value:.{digits}f}".rstrip("0").rstrip(".") if digits else f"{value:.0f}"
    return text.replace(".", ",")


def _faces_of_edges(mesh: trimesh.Trimesh, edge_mask: np.ndarray) -> List[int]:
    """Triangle indices that own at least one of the masked edges."""
    # mesh.edges_face[i] is the triangle that edge row i belongs to.
    return sorted(set(mesh.edges_face[edge_mask].tolist()))


def _count_loops(edges: np.ndarray) -> int:
    """Number of connected chains formed by the given edges (= number of holes)."""
    if len(edges) == 0:
        return 0
    return len(trimesh.graph.connected_components(edges, min_len=1))


def _components(mesh: trimesh.Trimesh) -> List[np.ndarray]:
    """Split the mesh into connected bodies; returns triangle indices per body."""
    return trimesh.graph.connected_components(
        mesh.face_adjacency, nodes=np.arange(len(mesh.faces)), min_len=1
    )


# --------------------------------------------------------------------------
# Checks
# --------------------------------------------------------------------------

def check_watertight(mesh: trimesh.Trimesh) -> CheckResult:
    """Is the surface completely closed, so that it encloses a volume?"""
    if mesh.is_watertight:
        return CheckResult("watertight", "Wasserdicht", Status.PASS,
                           "Die Oberfläche ist vollständig geschlossen.")
    return CheckResult(
        "watertight", "Wasserdicht", Status.FAIL,
        "Die Oberfläche ist nicht geschlossen. Der Slicer kann Innen und Außen "
        "nicht sicher unterscheiden.",
    )


def check_open_edges(mesh: trimesh.Trimesh) -> CheckResult:
    """Are there holes (open edges) or non-manifold edges?"""
    unique, counts, inverse = _edge_usage(mesh)
    open_mask_unique = counts == 1
    nonmanifold_mask_unique = counts > 2

    # Map the per-unique-edge masks back to every edge row of the mesh.
    open_rows = open_mask_unique[inverse]
    nonmanifold_rows = nonmanifold_mask_unique[inverse]

    n_open = int(open_mask_unique.sum())
    n_nonmanifold = int(nonmanifold_mask_unique.sum())
    n_holes = _count_loops(unique[open_mask_unique])
    faces = _faces_of_edges(mesh, open_rows | nonmanifold_rows)
    details = {"open_edges": n_open, "holes": n_holes, "non_manifold_edges": n_nonmanifold}

    if n_open == 0 and n_nonmanifold == 0:
        return CheckResult("open_edges", "Löcher & offene Kanten", Status.PASS,
                           "Keine offenen oder mehrfach genutzten Kanten.", details)

    parts = []
    if n_open:
        parts.append(f"{_plural(n_holes, 'Loch', 'Löcher')} mit insgesamt "
                     f"{_plural(n_open, 'offenen Kante', 'offenen Kanten')}")
    if n_nonmanifold:
        parts.append(f"{_plural(n_nonmanifold, 'nicht-mannigfaltige Kante', 'nicht-mannigfaltige Kanten')} "
                     "(mehr als zwei Dreiecke an einer Kante)")
    return CheckResult("open_edges", "Löcher & offene Kanten", Status.FAIL,
                       "Gefunden: " + "; ".join(parts) + ".", details, faces,
                       edges=unique[open_mask_unique | nonmanifold_mask_unique].tolist())


def check_bodies(mesh: trimesh.Trimesh) -> CheckResult:
    """Does the file contain several separate bodies or small loose parts?

    Inner cavities (e.g. the hollow inside of a bone) are separate shells
    too, but they belong to the model. They are recognised by a negative
    volume (normals point into the cavity) and by lying inside another body.
    """
    components = _components(mesh)
    bodies = []        # (face_indices, size) of every real body
    cavities = 0       # inner hollow spaces, which are fine
    solid_bounds = []  # bounding boxes of all bodies that enclose material

    parts = []
    for faces in components:
        sub = mesh.submesh([faces], append=True)
        closed = sub.is_watertight
        volume = float(sub.volume) if closed else None
        parts.append((faces, sub, closed, volume))
        if volume is None or volume > 0:
            solid_bounds.append(sub.bounds)

    for faces, sub, closed, volume in parts:
        if volume is not None and volume < 0 and _inside_any(sub.bounds, solid_bounds):
            cavities += 1
            continue
        size = abs(volume) if volume is not None else float(sub.area)
        bodies.append((faces, size))

    bodies.sort(key=lambda b: b[1], reverse=True)
    details = {"bodies": len(bodies), "cavities": cavities}

    if len(bodies) <= 1:
        msg = "Das Modell besteht aus einem zusammenhängenden Körper."
        if cavities:
            msg += f" Dazu {_plural(cavities, 'innerer Hohlraum', 'innere Hohlräume')} (in Ordnung)."
        details["loose_parts"] = 0
        return CheckResult("bodies", "Lose Teile / getrennte Körper", Status.PASS, msg, details)

    largest = bodies[0][1]
    groups = []
    for number, (part_faces, size) in enumerate(bodies[1:], start=2):
        percent = 100.0 * size / largest if largest > 0 else 0.0
        groups.append({
            "label": f"Teil {number}",
            "faces": sorted(int(f) for f in part_faces),
            "percent": round(percent, 3),
            "small": size < LOOSE_PART_RATIO * largest,
        })
    small = [g for g in groups if g["small"]]
    big = [g for g in groups if not g["small"]]
    details["loose_parts"] = len(small)
    details["separate_parts"] = len(big)
    faces = sorted(f for g in groups for f in g["faces"])

    msg = f"{len(bodies)} getrennte Körper: Hauptkörper"
    if big:
        shown = ", ".join(f"{g['label']} ({_de(g['percent'], 1)} %)" for g in big[:8])
        more = f" und {len(big) - 8} weitere" if len(big) > 8 else ""
        msg += f", {_plural(len(big), 'weiteres großes Teil', 'weitere große Teile')}: {shown}{more}"
    if small:
        msg += (f", dazu {_plural(len(small), 'sehr kleines loses Teil', 'sehr kleine lose Teile')} "
                f"(je < {_de(LOOSE_PART_RATIO * 100)} % des Hauptkörpers)")
    msg += ". Gewollt (z. B. mehrere Fragmente) oder Segmentierungsrest?"
    return CheckResult("bodies", "Lose Teile / getrennte Körper", Status.WARN, msg, details,
                       faces, groups=groups)


def _inside_any(bounds: np.ndarray, others: List[np.ndarray]) -> bool:
    """True if the bounding box ``bounds`` lies inside one of ``others``."""
    for other in others:
        if np.all(bounds[0] >= other[0] - 1e-9) and np.all(bounds[1] <= other[1] + 1e-9) \
                and not np.allclose(bounds, other):
            return True
    return False


def check_normals(mesh: trimesh.Trimesh) -> CheckResult:
    """Are all triangles oriented consistently, with normals pointing outwards?

    Every triangle has a front side, defined by the order of its corners.
    Neighbouring triangles must walk along their shared edge in opposite
    directions - otherwise one of them is "flipped". We find flipped spots
    by looking for directed edges that occur twice.
    """
    directed = mesh.faces[:, [0, 1, 1, 2, 2, 0]].reshape(-1, 2)
    _, inverse, counts = np.unique(directed, axis=0, return_inverse=True, return_counts=True)
    bad_rows = (counts > 1)[inverse.reshape(-1)]
    bad_faces = sorted(set((np.nonzero(bad_rows)[0] // 3).tolist()))

    if bad_faces:
        return CheckResult(
            "normals", "Normalen-Ausrichtung", Status.FAIL,
            f"Umgedrehte Flächen: {_plural(len(bad_faces), 'Dreieck liegt', 'Dreiecke liegen')} "
            "an uneinheitlich ausgerichteten Kanten.",
            {"inconsistent_faces": len(bad_faces)}, bad_faces,
        )
    if mesh.is_watertight and mesh.volume < 0:
        return CheckResult(
            "normals", "Normalen-Ausrichtung", Status.FAIL,
            "Alle Normalen zeigen nach innen (Modell ist 'umgestülpt').",
            {"inverted": True}, list(range(len(mesh.faces))),
        )
    return CheckResult("normals", "Normalen-Ausrichtung", Status.PASS,
                       "Alle Dreiecke sind einheitlich nach außen ausgerichtet.")


def check_thin_walls(mesh: trimesh.Trimesh, min_wall: float = 0.8,
                     max_samples: int = DEFAULT_SAMPLES, seed: int = 0) -> CheckResult:
    """Are there walls thinner than ``min_wall`` millimetres?

    Method: from the centre of a triangle we shoot a ray straight into the
    model (against the normal) and measure how far it travels until it hits
    the opposite wall. That distance is the local wall thickness.

    Only walls up to ``SEARCH_FACTOR * min_wall`` are measured; anything
    thicker is "thick enough" and needs no exact number. Short rays are what
    makes this fast (see ``_short_ray_thickness``).

    For very large models (CT meshes can have >500,000 triangles) we only test a
    random sample of ``max_samples`` triangles to keep it fast. A fixed
    ``seed`` makes the sample - and therefore the result - reproducible.
    """
    n_faces = len(mesh.faces)
    if n_faces > max_samples:
        rng = np.random.default_rng(seed)
        sample = np.sort(rng.choice(n_faces, size=max_samples, replace=False))
    else:
        sample = np.arange(n_faces)

    thickness = _short_ray_thickness(mesh, sample, SEARCH_FACTOR * min_wall)
    measured = np.isfinite(thickness)          # rays that hit nothing -> inf
    thin = measured & (thickness < min_wall)

    areas = mesh.area_faces[sample]
    thin_ratio = float(areas[thin].sum() / areas.sum()) if areas.sum() > 0 else 0.0
    min_measured = float(thickness[measured].min()) if measured.any() else None

    details = {
        "min_wall_mm": min_wall,
        "sampled_faces": int(len(sample)),
        "thin_faces": int(thin.sum()),
        "thin_area_ratio": round(thin_ratio, 4),
        "min_thickness_mm": round(min_measured, 3) if min_measured is not None else None,
    }
    faces = sample[thin].tolist()
    note = "" if mesh.is_watertight else " (Messung unsicher, da Modell nicht geschlossen)"

    if not thin.any():
        msg = f"Keine Wände dünner als {_de(min_wall)} mm gefunden"
        if min_measured is not None:
            msg += f" (dünnste Stelle ca. {_de(min_measured)} mm)"
        return CheckResult("thin_walls", "Wandstärke", Status.PASS, msg + note + ".", details)

    status = Status.FAIL if thin_ratio > THIN_WALL_FAIL_RATIO else Status.WARN
    share = "weniger als 0,1 %" if thin_ratio < 0.001 else f"{_de(thin_ratio * 100, 1)} %"
    msg = (f"{share} der Oberfläche ist dünner als {_de(min_wall)} mm "
           f"(dünnste Stelle ca. {_de(min_measured)} mm){note}.")
    return CheckResult("thin_walls", "Wandstärke", status, msg, details, faces)


def _short_ray_thickness(mesh: trimesh.Trimesh, face_ids: np.ndarray,
                         max_dist: float) -> np.ndarray:
    """Wall thickness behind each given triangle, measured up to ``max_dist``.

    Returns one value per triangle in ``face_ids``; ``inf`` means "no wall
    within ``max_dist``" (i.e. thick enough).

    Why not trimesh's built-in ray casting? It treats rays as infinitely long
    and tests each one against many triangles across the whole model - about
    260 s for a 330,000-triangle model. Here every ray is a short segment, so
    a spatial index (R-tree) returns only the few triangles near it.

    Rays are processed in batches: a model with very small triangles (e.g. a
    detailed skull) can have hundreds of candidate triangles per ray, and
    holding all (ray, triangle) pairs at once would need many gigabytes.
    """
    thickness = np.full(len(face_ids), np.inf)
    tree = mesh.triangles_tree                           # R-tree, built once by trimesh
    for start in range(0, len(face_ids), RAY_BATCH):
        part = face_ids[start:start + RAY_BATCH]
        thickness[start:start + RAY_BATCH] = _ray_batch(mesh, tree, part, max_dist)
    return thickness


def _ray_batch(mesh: trimesh.Trimesh, tree, face_ids: np.ndarray, max_dist: float) -> np.ndarray:
    """Thickness for one batch of rays (see ``_short_ray_thickness``)."""
    origins = mesh.triangles_center[face_ids]
    directions = -mesh.face_normals[face_ids]           # into the material
    ends = origins + directions * max_dist

    # 1) Candidate triangles: those whose bounding box touches the segment's box.
    ray_idx, tri_idx = _segment_candidates(tree, np.minimum(origins, ends),
                                           np.maximum(origins, ends))

    # 2) Exact test for every (ray, triangle) pair: Moeller-Trumbore algorithm.
    #    It solves "where does the line cross the triangle's plane, and is that
    #    point inside the triangle?" for all pairs at once with numpy.
    tris = mesh.triangles[tri_idx]
    o, d = origins[ray_idx], directions[ray_idx]
    e1, e2 = tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]
    p = np.cross(d, e2)
    det = np.einsum("ij,ij->i", e1, p)
    ok = np.abs(det) > 1e-12                             # ray parallel to triangle -> no hit
    inv = np.where(ok, 1.0 / np.where(ok, det, 1.0), 0.0)
    s = o - tris[:, 0]
    u = np.einsum("ij,ij->i", s, p) * inv
    q = np.cross(s, e1)
    v = np.einsum("ij,ij->i", d, q) * inv
    t = np.einsum("ij,ij->i", e2, q) * inv               # distance along the ray

    eps = 1e-9
    hit = (ok & (u >= -eps) & (v >= -eps) & (u + v <= 1 + eps)
           & (t > 1e-6) & (t <= max_dist)
           & (tri_idx != face_ids[ray_idx]))             # ignore the starting triangle

    thickness = np.full(len(face_ids), np.inf)
    np.minimum.at(thickness, ray_idx[hit], t[hit])       # nearest hit per ray
    return thickness


def _segment_candidates(tree, mins: np.ndarray, maxs: np.ndarray):
    """(ray index, triangle index) pairs whose bounding boxes overlap."""
    if hasattr(tree, "intersection_v"):                  # fast vectorised query (rtree >= 1.1)
        ids, counts = tree.intersection_v(mins, maxs)
        ray_idx = np.repeat(np.arange(len(mins)), np.asarray(counts, dtype=np.int64))
        return ray_idx, np.asarray(ids, dtype=np.int64)
    ray_idx, tri_idx = [], []                            # fallback: one query per ray
    for i, box in enumerate(np.hstack([mins, maxs])):
        found = list(tree.intersection(box))
        ray_idx.extend([i] * len(found))
        tri_idx.extend(found)
    return np.asarray(ray_idx, dtype=np.int64), np.asarray(tri_idx, dtype=np.int64)


# --------------------------------------------------------------------------
# Metrics and full run
# --------------------------------------------------------------------------

def compute_metrics(mesh: trimesh.Trimesh) -> Metrics:
    """Key figures: size, volume, number of triangles.

    The volume is only meaningful for a closed, consistently oriented
    surface; otherwise it is None.
    1 cm^3 = 1000 mm^3 and 1 cm^2 = 100 mm^2.
    """
    reliable = mesh.is_watertight and mesh.is_winding_consistent
    volume = abs(float(mesh.volume)) / 1000.0 if reliable else None
    return Metrics(
        triangles=int(len(mesh.faces)),
        vertices=int(len(mesh.vertices)),
        dimensions_mm=[round(float(v), 3) for v in mesh.extents],
        volume_cm3=round(volume, 3) if volume is not None else None,
        surface_area_cm2=round(float(mesh.area) / 100.0, 3),
    )


def analyze(mesh: trimesh.Trimesh, filename: str = "", min_wall: float = 0.8,
            max_samples: int = DEFAULT_SAMPLES) -> Report:
    """Run all checks on a mesh and collect them in one report."""
    checks = [
        check_watertight(mesh),
        check_open_edges(mesh),
        check_thin_walls(mesh, min_wall=min_wall, max_samples=max_samples),
        check_bodies(mesh),
        check_normals(mesh),
    ]
    return Report(
        filename=filename,
        metrics=compute_metrics(mesh),
        checks=checks,
        settings={"min_wall_mm": min_wall, "max_samples": max_samples},
    )
