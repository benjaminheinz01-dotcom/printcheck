"""Small, self-generated test models (no patient data).

Each function returns a ``trimesh.Trimesh`` with one typical defect. The
models are used by the tests and by ``examples/generate_examples.py``.
All sizes are in millimetres.
"""

from typing import Callable, Dict

import numpy as np
import trimesh


def cube(size: float = 20.0) -> trimesh.Trimesh:
    """A clean, closed cube - should pass every check."""
    return trimesh.creation.box((size, size, size))


def cube_with_hole(size: float = 20.0) -> trimesh.Trimesh:
    """A cube with one side face removed (two triangles) -> one square hole."""
    mesh = cube(size)
    # Find the two triangles of the top side (normal points up, +Z).
    top = np.nonzero(mesh.face_normals[:, 2] > 0.99)[0]
    keep = np.ones(len(mesh.faces), dtype=bool)
    keep[top] = False
    mesh.update_faces(keep)
    mesh.remove_unreferenced_vertices()
    return mesh


def cube_flipped_face(size: float = 20.0) -> trimesh.Trimesh:
    """A closed cube where one triangle is turned the wrong way round."""
    mesh = cube(size)
    faces = mesh.faces.copy()
    faces[0] = faces[0][::-1]          # reversing the corner order flips the normal
    return trimesh.Trimesh(mesh.vertices, faces, process=False)


def cube_inverted(size: float = 20.0) -> trimesh.Trimesh:
    """A closed cube whose normals all point inwards ('inside out')."""
    mesh = cube(size)
    mesh.invert()
    return mesh


def hollow_box(size: float = 20.0, wall: float = 2.0) -> trimesh.Trimesh:
    """A box with a closed inner cavity and walls of thickness ``wall``.

    Built from an outer box plus a smaller inner box whose normals point
    inwards - this is how hollow objects (e.g. a bone with marrow cavity)
    are represented in STL files.
    """
    outer = trimesh.creation.box((size, size, size))
    inner = trimesh.creation.box((size - 2 * wall,) * 3)
    inner.invert()
    return trimesh.util.concatenate([outer, inner])


def thin_wall_box(size: float = 20.0) -> trimesh.Trimesh:
    """A hollow box with 0.4 mm walls - too thin for most printers."""
    return hollow_box(size, wall=0.4)


def two_bodies(size: float = 20.0) -> trimesh.Trimesh:
    """A cube plus a tiny separate cube next to it (a 'loose part')."""
    main = cube(size)
    crumb = trimesh.creation.box((1.0, 1.0, 1.0))
    crumb.apply_translation([size, 0, 0])
    return trimesh.util.concatenate([main, crumb])


def _revolve_profile(radius_fn, z_min: float, z_max: float, steps: int, sections: int) -> trimesh.Trimesh:
    """Closed body of revolution: a side profile r(z) spun around the Z axis.

    Like turning wood on a lathe. Because every ring has the same number of
    points, neighbouring triangles always share their corners exactly, so the
    surface is closed (watertight) by construction.
    """
    t = np.linspace(-1.0, 1.0, steps)
    # Cosine spacing puts more rings near the rounded ends, where the profile bends.
    z = z_min + (z_max - z_min) * (np.sin(t * np.pi / 2) + 1) / 2
    r = radius_fn(z)
    r[0] = r[-1] = 0.0                              # close both ends on the axis
    mesh = trimesh.creation.revolve(np.column_stack([r, z]), sections=sections)
    mesh.merge_vertices()
    mesh.update_faces(mesh.nondegenerate_faces())   # drop zero-area triangles at the poles
    mesh.remove_unreferenced_vertices()
    if mesh.volume < 0:
        mesh.invert()
    return mesh


def demo_bone() -> trimesh.Trimesh:
    """A stylised long bone with typical segmentation defects (for demos).

    Not anatomically exact and not derived from any patient data:
    * 72 mm long: thick rounded ends (like joint ends), slim shaft,
    * a marrow cavity in the shaft, shifted sideways -> one side of the
      wall is only ~0.5 mm thick,
    * a small hole in the outer surface,
    * three tiny loose "bone splinters" next to it.
    """
    half = 36.0

    def outer_r(z):
        u = np.abs(z) / half                        # 0 in the middle, 1 at the ends
        return (5.5 + 3.0 * u ** 6) * np.sqrt(np.clip(1 - u ** 16, 0, None))

    def cavity_r(z):
        u = np.abs(z) / 26.0
        return 4.5 * np.sqrt(np.clip(1 - u ** 8, 0, None))

    outer = _revolve_profile(outer_r, -half, half, steps=160, sections=96)
    cavity = _revolve_profile(cavity_r, -26.0, 26.0, steps=120, sections=96)
    cavity.apply_translation([0.5, 0.0, 0.0])      # wall: ~0.5 mm on +x, ~1.5 mm on -x
    cavity.invert()                                # cavity normals point inwards

    # Punch a small hole into the outer surface (remove nearby triangles).
    hole_centre = np.array([-5.5, 0.0, 12.0])
    outer.update_faces(np.linalg.norm(outer.triangles_center - hole_centre, axis=1) > 1.5)
    outer.remove_unreferenced_vertices()

    splinters = []
    for pos, size in [([-10.0, 3.0, -20.0], 0.8), ([-9.0, -3.0, -25.0], 0.6), ([9.0, 1.0, 18.0], 0.7)]:
        s = trimesh.creation.icosphere(subdivisions=2, radius=size)
        s.apply_translation(pos)
        splinters.append(s)

    return trimesh.util.concatenate([outer, cavity] + splinters)


# Name -> generator; used to write the example files.
SAMPLES: Dict[str, Callable[[], trimesh.Trimesh]] = {
    "cube": cube,
    "cube_with_hole": cube_with_hole,
    "cube_flipped_face": cube_flipped_face,
    "cube_inverted": cube_inverted,
    "hollow_box": hollow_box,
    "thin_wall_box": thin_wall_box,
    "two_bodies": two_bodies,
    "demo_bone": demo_bone,
}
