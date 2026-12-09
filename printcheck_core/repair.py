"""Simple automatic repair: clean up, fill holes, fix normals.

This is deliberately conservative. It fixes the typical small defects that
come out of segmentation or mesh export. It does NOT thicken thin walls or
remove loose parts, because those decisions need a human (a small fragment
may be clinically important).
"""

from dataclasses import dataclass, field
from typing import Dict, List

import numpy as np
import trimesh


@dataclass
class RepairResult:
    """The repaired mesh plus a list of what was done (German, for the user)."""

    mesh: trimesh.Trimesh
    actions: List[str] = field(default_factory=list)


def repair_mesh(mesh: trimesh.Trimesh) -> RepairResult:
    """Return a repaired copy of ``mesh``; the original stays untouched."""
    mesh = mesh.copy()
    actions: List[str] = []

    # 1) Clean-up: merge duplicate points, drop broken and duplicate triangles.
    n_before = len(mesh.faces)
    mesh.merge_vertices()
    mesh.update_faces(mesh.nondegenerate_faces())
    mesh.update_faces(mesh.unique_faces())
    mesh.remove_unreferenced_vertices()
    removed = n_before - len(mesh.faces)
    if removed:
        actions.append(f"{removed} defekte oder doppelte Dreiecke entfernt.")

    # 2) Fill holes. trimesh only closes tiny holes (3-4 edges) ...
    if not mesh.is_watertight:
        n_before = len(mesh.faces)
        mesh.fill_holes()
        # ... so larger holes are closed with our own fan triangulation.
        filled_loops = _fan_fill_holes(mesh)
        added = len(mesh.faces) - n_before
        if added:
            actions.append(f"Löcher geschlossen ({added} neue Dreiecke).")
        if filled_loops < 0:
            actions.append("Mindestens ein Loch hatte eine komplizierte Form und blieb offen.")

    # 3) Normals: make all triangles consistent and point them outwards.
    #    multibody=False keeps inner cavities pointing inwards (as they must).
    was_consistent = mesh.is_winding_consistent
    was_inverted = mesh.is_watertight and mesh.volume < 0
    trimesh.repair.fix_normals(mesh, multibody=False)
    if not was_consistent:
        actions.append("Uneinheitlich ausgerichtete Dreiecke umgedreht.")
    if was_inverted and mesh.volume > 0:
        actions.append("Nach innen zeigende Normalen nach außen gedreht.")

    if not actions:
        actions.append("Nichts automatisch Reparierbares gefunden.")
    return RepairResult(mesh=mesh, actions=actions)


def _boundary_loops(mesh: trimesh.Trimesh) -> List[List[int]]:
    """Find the closed chains of open edges (each chain = rim of one hole).

    We keep the *direction* of every open edge as it appears in its triangle.
    Walking from edge end to edge start, we go around the hole once.
    A rim that branches or does not close is returned as an empty list.
    """
    directed = mesh.faces[:, [0, 1, 1, 2, 2, 0]].reshape(-1, 2)
    undirected = np.sort(directed, axis=1)
    _, inverse, counts = np.unique(undirected, axis=0, return_inverse=True, return_counts=True)
    open_edges = directed[(counts == 1)[inverse.reshape(-1)]]

    # next_vertex[a] = b for every open edge a -> b
    next_vertex: Dict[int, int] = {}
    ambiguous = set()
    for a, b in open_edges.tolist():
        if a in next_vertex:
            ambiguous.add(a)
        next_vertex[a] = b

    loops, visited = [], set()
    for start in list(next_vertex):
        if start in visited:
            continue
        loop, v, ok = [], start, True
        while v not in visited:
            visited.add(v)
            loop.append(v)
            if v in ambiguous or v not in next_vertex:
                ok = False
                break
            v = next_vertex[v]
        if ok and v == start and len(loop) >= 3:
            loops.append(loop)
        elif loop:
            loops.append([])   # marker: a rim we could not close
    return loops


def _fan_fill_holes(mesh: trimesh.Trimesh) -> int:
    """Close every remaining hole with a fan of triangles around its centre.

    Returns the number of filled holes, or -1 if at least one hole could not
    be filled (the mesh is changed in place).
    """
    loops = _boundary_loops(mesh)
    if not loops:
        return 0

    vertices = [mesh.vertices]
    faces = [mesh.faces]
    next_index = len(mesh.vertices)
    filled, failed = 0, False

    for loop in loops:
        if not loop:
            failed = True
            continue
        centre = mesh.vertices[loop].mean(axis=0)
        vertices.append(centre[None, :])
        c = next_index
        next_index += 1
        # The rim edge a->b belongs to an existing triangle; the new triangle
        # must run the other way (b->a) so both sides agree on orientation.
        ring = loop + loop[:1]
        faces.append(np.array([[ring[i + 1], ring[i], c] for i in range(len(loop))]))
        filled += 1

    new = trimesh.Trimesh(np.vstack(vertices), np.vstack(faces), process=False)
    mesh.vertices, mesh.faces = new.vertices, new.faces
    return -1 if failed else filled


def save_mesh(mesh: trimesh.Trimesh, path: str) -> None:
    """Write the mesh as a binary STL file."""
    mesh.export(path, file_type="stl")
