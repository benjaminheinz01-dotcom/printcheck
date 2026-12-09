"""Readable, coloured report for the terminal (traffic-light style)."""

import sys
from typing import List, Optional

from .model import Report, Status

# ANSI escape codes: invisible control characters that tell the terminal
# to switch colour. "\033[0m" resets to the default colour.
_COLORS = {
    Status.PASS: "\033[32m",   # green
    Status.WARN: "\033[33m",   # yellow
    Status.FAIL: "\033[31m",   # red
}
_BOLD, _DIM, _RESET = "\033[1m", "\033[2m", "\033[0m"
_SYMBOL = {Status.PASS: "✔", Status.WARN: "▲", Status.FAIL: "✖"}


def _fmt_number(value: Optional[float], unit: str, digits: int = 2) -> str:
    """Format a number German-style (comma as decimal separator)."""
    if value is None:
        return "–"
    return f"{value:,.{digits}f}".replace(",", "X").replace(".", ",").replace("X", ".") + f" {unit}"


def render(report: Report, color: Optional[bool] = None, repair_actions: Optional[List[str]] = None) -> str:
    """Build the report text. ``color=None`` means: colour only in a real terminal."""
    if color is None:
        color = sys.stdout.isatty()

    def c(text: str, code: str) -> str:
        return f"{code}{text}{_RESET}" if color else text

    m = report.metrics
    lines = [
        "",
        c("printcheck – Druckbarkeitsprüfung", _BOLD),
        c(f"Datei: {report.filename}", _DIM),
        "",
        c("Kennzahlen", _BOLD),
        f"  Abmessungen   {' × '.join(_fmt_number(v, '', 1).strip() for v in m.dimensions_mm)} mm",
        f"  Volumen       {_fmt_number(m.volume_cm3, 'cm³')}"
        + ("" if m.volume_cm3 is not None else c("  (nicht bestimmbar: Oberfläche offen oder Normalen uneinheitlich)", _DIM)),
        f"  Oberfläche    {_fmt_number(m.surface_area_cm2, 'cm²')}",
        f"  Dreiecke      {m.triangles:,}".replace(",", "."),
        "",
        c("Prüfungen", _BOLD),
    ]

    for check in report.checks:
        badge = c(f"{_SYMBOL[check.status]} {check.status.label:<9}", _COLORS[check.status])
        lines.append(f"  {badge}  {check.title}")
        lines.append(c(f"               {check.message}", _DIM))

    if repair_actions:
        lines += ["", c("Reparatur", _BOLD)] + [f"  • {a}" for a in repair_actions]

    counts = report.counts()
    overall = report.overall
    summary = (f"Gesamt: {_SYMBOL[overall]} {overall.label.upper()}  "
               f"({counts[Status.PASS]} bestanden, "
               f"{counts[Status.WARN]} {'Warnung' if counts[Status.WARN] == 1 else 'Warnungen'}, "
               f"{counts[Status.FAIL]} Fehler)")
    lines += ["", c(summary, _BOLD + _COLORS[overall]), ""]
    return "\n".join(lines)
