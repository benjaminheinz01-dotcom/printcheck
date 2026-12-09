"""Self-contained HTML report (one file, no internet connection needed)."""

import html
from datetime import datetime
from typing import List, Optional

from . import __version__
from .model import Report, Status

_COLOR = {Status.PASS: "var(--pass)", Status.WARN: "var(--warn)", Status.FAIL: "var(--fail)"}
_SYMBOL = {Status.PASS: "✔", Status.WARN: "▲", Status.FAIL: "✖"}

# Labels for the technical details that some checks provide.
_DETAIL_LABELS = {
    "open_edges": "Offene Kanten",
    "holes": "Löcher",
    "non_manifold_edges": "Nicht-mannigfaltige Kanten",
    "bodies": "Körper",
    "cavities": "Innere Hohlräume",
    "loose_parts": "Lose Teile",
    "inconsistent_faces": "Betroffene Dreiecke",
    "inverted": "Umgestülpt",
    "min_wall_mm": "Mindestwandstärke (mm)",
    "sampled_faces": "Geprüfte Dreiecke",
    "thin_faces": "Zu dünne Dreiecke",
    "thin_area_ratio": "Anteil zu dünn",
    "min_thickness_mm": "Dünnste Stelle (mm)",
}


def _num(value: Optional[float], digits: int = 2) -> str:
    """German number format: 1.234,56"""
    if value is None:
        return "–"
    return f"{value:,.{digits}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _detail_value(key: str, value: object) -> str:
    if key == "thin_area_ratio" and isinstance(value, (int, float)):
        return f"{value:.1%}".replace(".", ",")
    if isinstance(value, bool):
        return "ja" if value else "nein"
    if isinstance(value, float):
        return _num(value, 3)
    return "–" if value is None else str(value)


def render(report: Report, repair_actions: Optional[List[str]] = None) -> str:
    """Return the full HTML document as a string."""
    e = html.escape
    m = report.metrics
    overall = report.overall
    counts = report.counts()

    metric_cards = [
        ("Abmessungen", " × ".join(_num(v, 1) for v in m.dimensions_mm), "mm"),
        ("Volumen", _num(m.volume_cm3), "cm³"),
        ("Oberfläche", _num(m.surface_area_cm2), "cm²"),
        ("Dreiecke", f"{m.triangles:,}".replace(",", "."), ""),
    ]
    metrics_html = "".join(
        f'<div class="card metric"><div class="label">{e(label)}</div>'
        f'<div class="value">{e(value)} <span class="unit">{e(unit)}</span></div></div>'
        for label, value, unit in metric_cards
    )

    rows = []
    for check in report.checks:
        details = "".join(
            f"<li><span>{e(_DETAIL_LABELS.get(k, k))}</span><b>{e(_detail_value(k, v))}</b></li>"
            for k, v in check.details.items()
        )
        rows.append(
            f'<div class="card check" style="--c:{_COLOR[check.status]}">'
            f'<div class="badge">{_SYMBOL[check.status]} {e(check.status.label)}</div>'
            f'<div class="body"><h3>{e(check.title)}</h3><p>{e(check.message)}</p>'
            + (f'<ul class="details">{details}</ul>' if details else "")
            + "</div></div>"
        )

    repair_html = ""
    if repair_actions:
        items = "".join(f"<li>{e(a)}</li>" for a in repair_actions)
        repair_html = f'<h2>Reparatur</h2><div class="card"><ul class="repair">{items}</ul></div>'

    volume_note = "" if m.volume_cm3 is not None else (
        '<p class="note">Volumen nicht bestimmbar: Die Oberfläche ist offen oder '
        "die Normalen sind uneinheitlich.</p>")

    return _TEMPLATE.format(
        title=e(f"printcheck – {report.filename}"),
        filename=e(report.filename),
        date=datetime.now().strftime("%d.%m.%Y, %H:%M"),
        min_wall=_num(float(report.settings.get("min_wall_mm", 0.8)), 1),
        overall_color=_COLOR[overall],
        overall_symbol=_SYMBOL[overall],
        overall_label=e(overall.label),
        n_pass=counts[Status.PASS], n_warn=f"{counts[Status.WARN]} {'Warnung' if counts[Status.WARN] == 1 else 'Warnungen'}", n_fail=counts[Status.FAIL],
        metrics=metrics_html,
        volume_note=volume_note,
        checks="".join(rows),
        repair=repair_html,
        version=__version__,
    )


# Plain CSS, light and dark mode. Double braces {{ }} are literal braces,
# because the template is filled with str.format().
_TEMPLATE = """<!DOCTYPE html>
<html lang="de">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>
  :root {{
    --bg: #f4f6fb; --fg: #172033; --muted: #5b6579; --card: #ffffff; --line: #e3e7ef;
    --pass: #12a150; --warn: #d98e04; --fail: #dc2f45; --accent: #4f46e5;
  }}
  @media (prefers-color-scheme: dark) {{
    :root {{
      --bg: #0d1117; --fg: #e8ecf3; --muted: #97a1b3; --card: #161c26; --line: #263041;
      --pass: #34d27b; --warn: #f5b33d; --fail: #ff5d73; --accent: #8b85ff;
    }}
  }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; background: var(--bg); color: var(--fg);
         font: 15px/1.5 -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }}
  main {{ max-width: 880px; margin: 0 auto; padding: 32px 16px 48px; }}
  header {{ border-radius: 18px; padding: 28px; color: #fff;
           background: linear-gradient(135deg, #4f46e5 0%, #0ea5e9 100%); }}
  header .brand {{ font-weight: 700; letter-spacing: .02em; opacity: .9; }}
  header h1 {{ margin: 6px 0 4px; font-size: 26px; word-break: break-all; }}
  header .meta {{ opacity: .85; font-size: 13px; }}
  .verdict {{ display: inline-flex; align-items: center; gap: 10px; margin-top: 18px;
             background: rgba(255,255,255,.95); color: {overall_color}; padding: 8px 16px;
             border-radius: 999px; font-weight: 700; }}
  .verdict small {{ color: #5b6579; font-weight: 500; }}
  h2 {{ font-size: 17px; margin: 32px 0 12px; }}
  .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 12px; }}
  .card {{ background: var(--card); border: 1px solid var(--line); border-radius: 14px; padding: 16px; }}
  .metric .label {{ color: var(--muted); font-size: 13px; }}
  .metric .value {{ font-size: 20px; font-weight: 650; margin-top: 4px; }}
  .metric .unit {{ font-size: 13px; color: var(--muted); font-weight: 500; }}
  .note {{ color: var(--muted); font-size: 13px; }}
  .check {{ display: flex; gap: 16px; align-items: flex-start; margin-bottom: 12px;
           border-left: 5px solid var(--c); }}
  .badge {{ flex: 0 0 auto; min-width: 112px; color: var(--c); font-weight: 700; }}
  .check h3 {{ margin: 0 0 4px; font-size: 16px; }}
  .check p {{ margin: 0; color: var(--muted); }}
  .details {{ list-style: none; padding: 0; margin: 10px 0 0; display: flex; flex-wrap: wrap; gap: 6px; }}
  .details li {{ background: var(--bg); border-radius: 8px; padding: 3px 10px; font-size: 13px; }}
  .details li span {{ color: var(--muted); margin-right: 6px; }}
  .repair {{ margin: 0; padding-left: 20px; }}
  footer {{ margin-top: 32px; color: var(--muted); font-size: 12px; }}
  @media (max-width: 560px) {{ .check {{ flex-direction: column; gap: 6px; }} }}
</style>
</head>
<body>
<main>
  <header>
    <div class="brand">printcheck</div>
    <h1>{filename}</h1>
    <div class="meta">Geprüft am {date} · Mindestwandstärke {min_wall} mm</div>
    <div class="verdict">{overall_symbol} {overall_label}
      <small>{n_pass} bestanden · {n_warn} · {n_fail} Fehler</small></div>
  </header>

  <h2>Kennzahlen</h2>
  <div class="grid">{metrics}</div>
  {volume_note}

  <h2>Prüfungen</h2>
  {checks}
  {repair}

  <footer>Erstellt mit printcheck {version}. Längen in mm (STL-Dateien enthalten keine Einheit).
  Die Prüfung ersetzt keine fachliche Kontrolle des Modells.</footer>
</main>
</body>
</html>
"""
