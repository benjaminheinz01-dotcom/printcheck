# printcheck

**Prüft 3D-Modelle (STL) auf Druckbarkeit, bevor sie auf den Drucker gehen.**

Gedacht für den medizinischen 3D-Druck: Modelle, die aus CT-Bildern segmentiert wurden (z. B. Knochen für die OP-Planung in der Unfallchirurgie), haben oft typische Fehler wie Löcher, lose Segmentierungsreste, umgedrehte Flächen oder zu dünne Strukturen. printcheck findet diese Fehler, zeigt sie als Ampel-Bericht an und repariert einfache Fälle automatisch.

```
printcheck – Druckbarkeitsprüfung
Datei: cube_with_hole.stl

Kennzahlen
  Abmessungen   20,0 × 20,0 × 20,0 mm
  Volumen       –  (nicht bestimmbar: Oberfläche offen oder Normalen uneinheitlich)
  Oberfläche    20,00 cm²
  Dreiecke      10

Prüfungen
  ✖ Fehler     Wasserdicht
               Die Oberfläche ist nicht geschlossen. ...
  ✖ Fehler     Löcher & offene Kanten
               Gefunden: 1 Loch mit insgesamt 4 offenen Kanten.
  ✔ Bestanden  Wandstärke
  ✔ Bestanden  Lose Teile / getrennte Körper
  ✔ Bestanden  Normalen-Ausrichtung

Gesamt: ✖ FEHLER  (3 bestanden, 0 Warnungen, 2 Fehler)
```

![printcheck Web-Oberfläche: Demo-Knochenmodell mit markiertem Loch (gelb), zu dünner Wand (orange) und losen Splittern (lila)](docs/web-oberflaeche.jpg)

## Funktionen

| Prüfung | Was wird geprüft? | Ampel |
|---|---|---|
| **Wasserdicht** | Ist die Oberfläche vollständig geschlossen? | Fehler, wenn offen |
| **Löcher & offene Kanten** | Kanten, die nur zu einem Dreieck gehören (Lochränder), und „nicht-mannigfaltige“ Kanten mit mehr als zwei Dreiecken | Fehler |
| **Wandstärke** | Stellen dünner als die Mindestwandstärke (Standard 0,8 mm) | Warnung bis 5 % der Oberfläche, darüber Fehler |
| **Lose Teile / getrennte Körper** | Mehrere getrennte Körper, sehr kleine Reste (< 1 % des Hauptkörpers). Innere Hohlräume (z. B. Markhöhle) werden erkannt und **nicht** als Fehler gewertet | Warnung |
| **Normalen-Ausrichtung** | Umgedrehte Dreiecke oder ein komplett „umgestülptes“ Modell | Fehler |

Dazu **Kennzahlen**: Abmessungen (mm), Volumen (cm³), Oberfläche (cm²), Anzahl Dreiecke.

**Berichte:** farbig im Terminal und optional als HTML-Datei (eine Datei, funktioniert offline, mit Dark Mode).

**Web-Oberfläche:** STL hochladen, Modell im Browser drehen und Problemstellen farbig markiert sehen (siehe unten).

**Reparatur (optional):** entfernt defekte und doppelte Dreiecke, schließt Löcher, richtet Normalen einheitlich nach außen und speichert das Ergebnis als neue STL. Dünne Wände und lose Teile werden **bewusst nicht** automatisch verändert: Ob ein kleines Fragment entfernt werden darf, muss fachlich entschieden werden.

## Installation

Voraussetzung: Python 3.9 oder neuer.

```bash
git clone https://github.com/benjaminheinz01-dotcom/printcheck.git
cd printcheck
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Benutzung

```bash
# Prüfen, Bericht im Terminal
python printcheck.py modell.stl

# Eigene Mindestwandstärke + HTML-Bericht (modell_bericht.html)
python printcheck.py modell.stl --min-wall 0.8 --report html

# Zusätzlich reparieren (modell_repariert.stl)
python printcheck.py modell.stl --repair
```

| Option | Bedeutung |
|---|---|
| `--min-wall MM` | Mindestwandstärke in mm (Standard `0.8`, auch `0,8` geht) |
| `--report html` | zusätzlich HTML-Bericht schreiben |
| `-o DATEI` | Pfad für den HTML-Bericht |
| `--repair` | einfache Reparatur durchführen und als neue STL speichern |
| `--repair-output DATEI` | Pfad für die reparierte STL |
| `--samples N` | max. Anzahl Dreiecke für die Wandstärkenmessung (Standard 200.000; kleinere Modelle werden vollständig gemessen) |
| `--no-color` | Terminal-Ausgabe ohne Farben |

**Exit-Codes** (praktisch für Skripte): `0` bestanden · `1` Warnung · `2` Fehler · `3` Datei nicht lesbar. Mit `--repair` zählt das Ergebnis *nach* der Reparatur.

## Web-Oberfläche

```bash
python webapp/app.py
```

Dann im Browser **http://127.0.0.1:8765** öffnen.

- STL-Datei hineinziehen oder ein Beispielmodell wählen
- Modell mit der Maus drehen (ziehen), verschieben (Rechtsklick oder ⇧) und zoomen (scrollen)
- Problemstellen sind farbig markiert: **rot** = Dreiecke am Loch, **gelbe Linie** = offene Kante, **orange** = zu dünn, **lila** = lose Teile, **türkis** = umgedrehte Flächen
- Pro Prüfung: Markierung ein/aus und „Zeigen“ (Kamera fliegt zur Problemstelle)
- **Röntgen**-Modus macht das Modell durchsichtig (z. B. um Hohlräume zu sehen), **Gitter** zeigt die Dreiecke
- **Automatisch reparieren**, dann zwischen Original und reparierter Version umschalten und die reparierte STL herunterladen
- HTML-Bericht herunterladen

Der Server läuft nur auf dem eigenen Rechner (`127.0.0.1`), Dateien werden im Arbeitsspeicher verarbeitet und nirgends gespeichert. three.js liegt im Projekt (`webapp/static/vendor/`), die Seite braucht also keine Internetverbindung.

## Beispielmodelle

Im Ordner `examples/` liegen selbst erzeugte Testmodelle mit je einem typischen Fehler (neu erzeugen mit `python examples/generate_examples.py`):

| Datei | Inhalt | Erwartetes Ergebnis |
|---|---|---|
| `cube.stl` | sauberer Würfel 20 mm | Bestanden |
| `cube_with_hole.stl` | Würfel mit fehlender Deckfläche | Fehler (Loch) |
| `cube_flipped_face.stl` | ein Dreieck umgedreht | Fehler (Normalen) |
| `cube_inverted.stl` | alle Normalen nach innen | Fehler (Normalen) |
| `hollow_box.stl` | Hohlkörper, 2 mm Wand | Bestanden (Hohlraum erkannt) |
| `thin_wall_box.stl` | Hohlkörper, 0,4 mm Wand | Fehler (Wandstärke) |
| `two_bodies.stl` | Würfel + kleines loses Teil | Warnung (loses Teil) |
| `demo_bone.stl` | stilisierter Röhrenknochen (Rotationskörper) mit Markhöhle, einseitig zu dünner Wand, Loch und 3 Splittern – **kein Patientenmodell** | Fehler (Loch, Wandstärke), Warnung (lose Teile) |

## Tests

```bash
python -m pytest
```

## Wie funktioniert das? (kurz)

- **STL** speichert ein Modell als Liste von Dreiecken. Beim Einlesen werden doppelte Eckpunkte zusammengeführt, damit erkennbar ist, welche Dreiecke Nachbarn sind.
- **Löcher:** In einer geschlossenen Oberfläche gehört jede Kante zu genau zwei Dreiecken. Kanten mit nur einem Dreieck bilden den Rand eines Lochs.
- **Normalen:** Jedes Dreieck hat eine Vorderseite (festgelegt durch die Reihenfolge seiner Ecken). Zwei Nachbarn müssen ihre gemeinsame Kante in entgegengesetzter Richtung durchlaufen, sonst ist einer umgedreht.
- **Wandstärke:** Von der Mitte eines Dreiecks wird ein kurzer Strahl ins Material geschickt. Trifft er innerhalb von 3 × Mindestwandstärke auf die Gegenwand, ist der Abstand die lokale Wandstärke. Ein räumlicher Index (R-Baum) sorgt dafür, dass auch Modelle mit mehreren hunderttausend Dreiecken in wenigen Sekunden geprüft werden.
- **Lose Teile vs. Hohlräume:** Die Oberfläche wird in zusammenhängende Teile zerlegt. Ein Teil mit negativem Volumen, das in einem anderen liegt, ist ein Hohlraum (gehört zum Modell), sonst ein eigener Körper.

## Grenzen

- STL-Dateien enthalten keine Einheit; printcheck geht von **Millimetern** aus.
- Die Wandstärke wird bei sehr großen Modellen (über 200.000 Dreiecke) an einer Stichprobe gemessen (reproduzierbar, fester Zufallswert).
- Die automatische Lochfüllung ist für kleine bis mittlere, annähernd ebene Löcher gedacht.
- printcheck ist ein Hilfswerkzeug und **kein Medizinprodukt**. Es ersetzt nicht die fachliche Kontrolle eines Modells vor dem klinischen Einsatz.

## Datenschutz

Das Repository enthält **keine Patientendaten**, nur selbst erzeugte Testmodelle. Echte Scans oder daraus abgeleitete Modelle gehören nicht in dieses Repository (der Ordner `private/` und DICOM/NIfTI-Dateien sind per `.gitignore` ausgeschlossen).

## Projektstruktur

```
printcheck.py              Startpunkt für die Kommandozeile
printcheck_core/
  checks.py                Prüfungen und Kennzahlen
  repair.py                automatische Reparatur
  report_terminal.py       Terminal-Bericht
  report_html.py           HTML-Bericht
  samples.py               Erzeugung der Testmodelle
  model.py                 Datenstrukturen (Status, Ergebnis, Bericht)
  cli.py                   Kommandozeilen-Optionen
webapp/
  app.py                   lokaler Webserver (Flask) mit API
  static/                  Oberfläche (HTML, CSS, JavaScript) + three.js
examples/                  Beispiel-STLs + Generator
tests/                     automatische Tests (pytest)
```

## Verwendete Bibliotheken

[trimesh](https://trimesh.org), NumPy, SciPy, networkx, Rtree, [Flask](https://flask.palletsprojects.com) und [three.js](https://threejs.org) (MIT-Lizenz, liegt unverändert in `webapp/static/vendor/`).

---

Entwickelt mit KI-Unterstützung (Claude Code).

## Lizenz

[MIT](LICENSE) – frei verwendbar, auch zum Weiterentwickeln.
