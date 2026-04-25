# PhotoSort AI v3

**KI-gestützte Foto- und Video-Sortierung für Windows.**

PhotoSort AI analysiert deine Fotos und Videos mit CLIP + Gesichtserkennung und sortiert sie automatisch in deine bestehende Ordnerstruktur — ohne manuelle Regeln, ohne Cloud.

## Screenshots

<table>
  <tr>
    <td align="center">
      <img src="docs/screenshot_sort.png" width="380"/><br/>
      <sub><b>Sort</b> — KI-Sortierung in Referenzstruktur</sub>
    </td>
    <td align="center">
      <img src="docs/screenshot_duplicates.png" width="380"/><br/>
      <sub><b>Duplikate</b> — SHA256 + pHash Erkennung</sub>
    </td>
  </tr>
  <tr>
    <td align="center">
      <img src="docs/screenshot_exif.png" width="380"/><br/>
      <sub><b>EXIF</b> — Metadaten bereinigen</sub>
    </td>
    <td align="center">
      <img src="docs/screenshot_integrity.png" width="380"/><br/>
      <sub><b>Integrität</b> — Datei-Prüfsummen</sub>
    </td>
  </tr>
  <tr>
    <td align="center">
      <img src="docs/screenshot_statistics.png" width="380"/><br/>
      <sub><b>Statistiken</b> — Projektübersicht & HTML-Report</sub>
    </td>
    <td></td>
  </tr>
</table>

---

## Warum nützlich?

- **Kein manuelles Sortieren mehr** — du zeigst der App einmal deine Referenzordner, sie lernt dein Schema
- **Lokal & privat** — alle KI-Modelle laufen auf deinem Rechner, keine Daten verlassen das Gerät
- **Fotos & Videos** — inkl. Duplikatserkennung, EXIF-Verwaltung und Integritätsprüfung

---

## Voraussetzungen

- Python 3.10+
- Windows 10/11
- NVIDIA GPU optional (beschleunigt die Indexierung massiv)

---

## Installation

```bash
git clone https://github.com/DEINNAME/PhotoSortAI_v3.git
cd PhotoSortAI_v3
```

**Windows (empfohlen):**
```
Doppelklick auf start.bat
```

**Manuell:**
```bash
python photosort_ai.py
```

Beim ersten Start werden alle Abhängigkeiten automatisch installiert (PyTorch ~2 GB, InsightFace ~500 MB). Dauer: ca. 5–15 Min je nach Verbindung.

---

## Quickstart

1. App starten → `start.bat`
2. Neues Projekt anlegen
3. **Referenzordner wählen** — z. B. `D:\Fotos\` mit Unterordnern wie `Urlaub 2023`, `Familie`, `Arbeit`
4. **Referenz indizieren** — App lernt die Struktur (einmalig)
5. **Zu sortierende Fotos wählen** — z. B. `D:\Kamera-Import\`
6. **Sortieren starten** — Fotos landen automatisch im passenden Unterordner

---

## Features

- **KI-Sortierung** — CLIP ViT-B/32 + FAISS Vektorsuche + Gesichtserkennung (InsightFace buffalo_l)
- **Duplikaterkennung** — SHA256 + pHash, mit Wiederherstellungsoption
- **EXIF-Verwaltung** — Metadaten lesen, bearbeiten, löschen (GPS, Gerätedaten, Zeitstempel)
- **Integritätsprüfung** — erkennt beschädigte Dateien via Prüfsummen
- **Statistiken** — Übersicht über sortierte Dateien, Trefferquoten, Verteilung + HTML-Export

---

## Roadmap / TODO

Feedback und Ideen sind ausdrücklich willkommen!

- [ ] macOS-Support
- [ ] Batch-Export-Report als CSV/Excel
- [ ] Drag & Drop für Referenzordner
- [ ] Konfigurierbarer Ähnlichkeits-Schwellwert per Ordner
- [ ] Installer / One-click EXE

---

## Mitmachen

Bugs, Ideen, Kritik — alles willkommen. Kein PR nötig, auch ein kurzes Issue hilft sehr.

→ [CONTRIBUTING.md](CONTRIBUTING.md)

---

## Lizenz

MIT — siehe [LICENSE](LICENSE)

---

*[English Version](README.md)*
