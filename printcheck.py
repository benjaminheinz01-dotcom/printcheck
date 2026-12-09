#!/usr/bin/env python3
"""Entry point: python printcheck.py modell.stl --min-wall 0.8 --report html"""

import sys

from printcheck_core.cli import main

if __name__ == "__main__":
    sys.exit(main())
