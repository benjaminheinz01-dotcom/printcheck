#!/usr/bin/env python3
"""Write the self-generated example models to examples/*.stl.

Run from the project folder:  python examples/generate_examples.py
"""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))          # make printcheck_core importable

from printcheck_core.samples import SAMPLES  # noqa: E402


def main() -> None:
    for name, make in SAMPLES.items():
        target = HERE / f"{name}.stl"
        make().export(str(target))
        print(f"geschrieben: {target.relative_to(HERE.parent)}")


if __name__ == "__main__":
    main()
