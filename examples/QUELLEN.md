# Beispielmodelle – Herkunft und Lizenzen

Beide Modelle stammen aus **echten CT-Scans** und sind öffentlich, anonymisiert und
frei lizenziert. Sie sind **nicht** Teil der MIT-Lizenz dieses Repositorys,
sondern stehen unter den unten genannten Lizenzen.

## `Beckenfraktur_PENGWIN-006.stl`
- **Inhalt:** Becken mit echter Fraktur (Fall 006): Kreuzbein in 4 Fragmenten,
  rechtes Hüftbein in 2 Fragmenten, alle Fragmente in einer Datei.
- **Quelle:** PENGWIN-Challenge (MICCAI 2024), *Task 1: Pelvic Fracture Segmentation on CT*,
  Trainingsdaten. CT-Aufnahmen vor einer Becken-Operation; die Fragmente wurden
  halbautomatisch segmentiert und von Ärzt:innen geprüft.
  https://zenodo.org/records/10927452
- **Lizenz:** [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
- **Änderungen:** Label-Volumen (.mha) mit Marching Cubes in eine Oberfläche umgewandelt
  und leicht geglättet (Taubin). Einheit mm.

## `Femur_NIH-3DPX-000168.stl`
- **Inhalt:** Oberschenkelknochen, segmentiert aus dem CT eines ganzen Beins.
- **Quelle:** NIH 3D, Eintrag 3DPX-000168. https://3d.nih.gov/entries/3DPX-000168
- **Lizenz:** Public Domain ([CC0](https://creativecommons.org/publicdomain/zero/1.0/))
- **Änderungen:** keine.
- NIH-3D-Nutzungsbedingungen: https://3d.nih.gov/terms (u. a. nicht für Diagnose oder Behandlung).

## Testmodelle
Die früheren, selbst erzeugten Testmodelle (Würfel mit Loch usw.) werden nicht mehr als
Dateien mitgeliefert. Sie entstehen bei jedem Testlauf neu aus
`printcheck_core/samples.py` – mit jeweils einem bekannten Fehler, damit die Tests
prüfen können, ob jede Prüfung richtig anschlägt.
