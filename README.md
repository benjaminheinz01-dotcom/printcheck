# printcheck

**Prüft 3D-Modelle (STL) auf Druckbarkeit, bevor sie auf den Drucker gehen.**

Gedacht für den medizinischen 3D-Druck: Modelle, die aus CT-Bildern segmentiert wurden (z. B. Knochen für die OP-Planung in der Unfallchirurgie), haben oft typische Fehler wie Löcher, lose Segmentierungsreste, umgedrehte Flächen oder zu dünne Strukturen. printcheck findet diese Fehler, zeigt sie als Ampel-Bericht an und repariert einfache Fälle automatisch.

Beispiel: eine **echte Beckenfraktur** aus einem CT (öffentlicher Datensatz, siehe [Beispielmodelle](#beispielmodelle)):

```
printcheck – Druckbarkeitsprüfung
Datei: Beckenfraktur_PENGWIN-006.stl

Kennzahlen
  Abmessungen   249,5 × 144,8 × 188,0 mm
  Oberfläche    1.380,35 cm²
  Dreiecke      538.964

Prüfungen
  ✖ Fehler     Wasserdicht
  ✖ Fehler     Löcher & offene Kanten
               Gefunden: 215 nicht-mannigfaltige Kanten (mehr als zwei Dreiecke an einer Kante).
  ▲ Warnung    Wandstärke
               1,1 % der Oberfläche ist dünner als 0,8 mm ...
  ▲ Warnung    Lose Teile / getrennte Körper
               252 getrennte Körper: Hauptkörper, 6 weitere große Teile: Teil 2 (93,7 %), Teil 3 (7,8 %), ...
               dazu 245 sehr kleine lose Teile (je < 1 % des Hauptkörpers). Gewollt (z. B. mehrere
               Fragmente) oder Segmentierungsrest?
  ✖ Fehler     Normalen-Ausrichtung

Gesamt: ✖ FEHLER  (0 bestanden, 2 Warnungen, 3 Fehler)
```

Die Fehler sind typisch für Fraktur-Segmentierungen: Die Fragmente liegen ohne Spalt aneinander, sodass an den Bruchflächen Kanten von mehr als zwei Dreiecken geteilt werden. Dazu kommen hunderte winzige Segmentierungsreste. So gedruckt, würde der Slicer die Bruchflächen falsch deuten.

![printcheck Web-Oberfläche: echte Beckenfraktur, jedes Fragment in eigener Farbe markiert](docs/web-oberflaeche.jpg)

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

Im Ordner `examples/` liegen zwei **echte CT-Segmentierungen** aus öffentlichen, anonymisierten Datensätzen (Herkunft und Lizenzen: [`examples/QUELLEN.md`](examples/QUELLEN.md)):

| Datei | Inhalt | Ergebnis |
|---|---|---|
| `Beckenfraktur_PENGWIN-006.stl` | Becken mit Fraktur, Kreuzbein in 4 und rechtes Hüftbein in 2 Fragmenten (PENGWIN-Challenge, CC BY 4.0) | Fehler: Fragmente berühren sich ohne Spalt, viele kleine Segmentierungsreste |
| `Femur_NIH-3DPX-000168.stl` | Oberschenkelknochen aus dem CT eines Beins (NIH 3D, Public Domain) | Warnung: nur winzige dünne Stellen, sonst druckfertig |

Die automatischen Tests verwenden zusätzlich kleine, selbst erzeugte Modelle mit je einem bekannten Fehler (Würfel mit Loch, umgedrehte Fläche, zu dünne Wand …). Sie entstehen bei jedem Testlauf neu aus `printcheck_core/samples.py`.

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

Das Repository enthält **keine eigenen Patientendaten**. Die beiden Beispielmodelle stammen aus öffentlichen, anonymisierten Forschungsdatensätzen mit freier Lizenz (siehe [`examples/QUELLEN.md`](examples/QUELLEN.md)). Eigene Scans oder daraus abgeleitete Modelle gehören nicht in dieses Repository (der Ordner `private/` und DICOM/NIfTI-Dateien sind per `.gitignore` ausgeschlossen).

## Projektstruktur

```
printcheck.py              Startpunkt für die Kommandozeile
printcheck_core/
  checks.py                Prüfungen und Kennzahlen
  repair.py                automatische Reparatur
  report_terminal.py       Terminal-Bericht
  report_html.py           HTML-Bericht
  samples.py               Erzeugung der Testmodelle für die Tests
  model.py                 Datenstrukturen (Status, Ergebnis, Bericht)
  cli.py                   Kommandozeilen-Optionen
webapp/
  app.py                   lokaler Webserver (Flask) mit API
  static/                  Oberfläche (HTML, CSS, JavaScript) + three.js
examples/                  echte Beispiel-STLs + Quellenangaben
tests/                     automatische Tests (pytest)
```

## Verwendete Bibliotheken

[trimesh](https://trimesh.org), NumPy, SciPy, networkx, Rtree, [Flask](https://flask.palletsprojects.com) und [three.js](https://threejs.org) (MIT-Lizenz, liegt unverändert in `webapp/static/vendor/`).

---

Entwickelt mit KI-Unterstützung (Claude Code).

## Lizenz

[MIT](LICENSE) – frei verwendbar, auch zum Weiterentwickeln.
