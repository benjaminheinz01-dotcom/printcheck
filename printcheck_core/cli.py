"""Command line interface: ``python printcheck.py modell.stl [options]``."""

import argparse
import sys
from pathlib import Path
from typing import List, Optional

from . import __version__, report_html, report_terminal
from .checks import DEFAULT_SAMPLES, analyze, load_mesh
from .model import Status
from .repair import repair_mesh, save_mesh

# Exit codes, so scripts can react to the result (0 = everything fine).
EXIT_CODES = {Status.PASS: 0, Status.WARN: 1, Status.FAIL: 2}
EXIT_INPUT_ERROR = 3


def _positive_float(text: str) -> float:
    value = float(text.replace(",", "."))   # accept German "0,8" too
    if value <= 0:
        raise argparse.ArgumentTypeError("muss größer als 0 sein")
    return value


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="printcheck",
        description="Prüft 3D-Modelle (STL) auf Druckbarkeit.",
        epilog="Exit-Codes: 0 = bestanden, 1 = Warnung, 2 = Fehler, 3 = Datei nicht lesbar.",
    )
    p.add_argument("input", help="Pfad zur STL-Datei")
    p.add_argument("--min-wall", type=_positive_float, default=0.8, metavar="MM",
                   help="Mindestwandstärke in mm (Standard: 0.8)")
    p.add_argument("--report", choices=["terminal", "html"], default="terminal",
                   help="'html' schreibt zusätzlich einen HTML-Bericht (Standard: nur Terminal)")
    p.add_argument("-o", "--output", metavar="DATEI",
                   help="Pfad für den HTML-Bericht (Standard: <modell>_bericht.html)")
    p.add_argument("--repair", action="store_true",
                   help="Löcher füllen, Normalen korrigieren und als neue STL speichern")
    p.add_argument("--repair-output", metavar="DATEI",
                   help="Pfad für die reparierte STL (Standard: <modell>_repariert.stl)")
    p.add_argument("--samples", type=int, default=DEFAULT_SAMPLES, metavar="N",
                   help="Max. Anzahl Dreiecke für die Wandstärkenmessung (Standard: 200000)")
    p.add_argument("--no-color", action="store_true", help="Terminal-Ausgabe ohne Farben")
    p.add_argument("--version", action="version", version=f"printcheck {__version__}")
    return p


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    path = Path(args.input)

    try:
        mesh = load_mesh(path)
    except (FileNotFoundError, ValueError) as err:
        print(f"Fehler: {err}", file=sys.stderr)
        return EXIT_INPUT_ERROR
    except Exception as err:  # unreadable or corrupt file
        print(f"Fehler: Datei konnte nicht gelesen werden ({err})", file=sys.stderr)
        return EXIT_INPUT_ERROR

    report = analyze(mesh, filename=path.name, min_wall=args.min_wall, max_samples=args.samples)
    final_status = report.overall
    repair_actions = None
    extra_lines = []

    if args.repair:
        result = repair_mesh(mesh)
        repair_actions = list(result.actions)
        out = Path(args.repair_output) if args.repair_output else \
            path.with_name(f"{path.stem}_repariert.stl")
        save_mesh(result.mesh, str(out))
        repair_actions.append(f"Gespeichert als: {out}")
        after = analyze(result.mesh, filename=out.name, min_wall=args.min_wall,
                        max_samples=args.samples)
        final_status = after.overall
        extra_lines.append(f"Nach der Reparatur: {after.overall.label}"
                           + ("" if after.overall is Status.PASS else
                              " (verbleibende Probleme lassen sich nicht automatisch beheben)"))

    color = False if args.no_color else None
    print(report_terminal.render(report, color=color, repair_actions=repair_actions))
    for line in extra_lines:
        print(line)

    if args.report == "html":
        out = Path(args.output) if args.output else path.with_name(f"{path.stem}_bericht.html")
        out.write_text(report_html.render(report, repair_actions=repair_actions), encoding="utf-8")
        print(f"HTML-Bericht gespeichert: {out}")

    return EXIT_CODES[final_status]
