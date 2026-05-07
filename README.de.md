# PhotoSort AI v3

**KI-gestützte Foto- und Video-Sortierung für Windows, macOS und Linux.**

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
    <td align="center">
      <img src="docs/screenshot_persons.png" width="380"/><br/>
      <sub><b>Personen</b> — Gesichtscluster benennen</sub>
    </td>
  </tr>
</table>

---

## Warum nützlich?

- **Kein manuelles Sortieren mehr** — du zeigst der App einmal deine Referenzordner, sie lernt dein Schema
- **Lokal & privat** — alle KI-Modelle laufen auf deinem Rechner, keine Daten verlassen das Gerät
- **Fotos & Videos** — inkl. Duplikatserkennung, EXIF-Verwaltung, Integritätsprüfung und Gesichtserkennung

---

## Voraussetzungen

- Python **3.10.x** (beliebige Patch-Version — `insightface` / `onnxruntime-gpu` liefern nur cp310-Wheels, 3.11+ wird **nicht** unterstützt)
- Windows 10/11, macOS 12+ (Intel oder Apple Silicon) oder Linux (getestet: Ubuntu 22.04, Fedora 38+)
- GPU optional: NVIDIA (CUDA 12.1) unter Win/Linux, Apple Silicon MPS unter macOS — beschleunigt Indexierung ~5–10×

---

## Installation

```bash
git clone https://github.com/DEINNAME/PhotoSortAI_v3.git
cd PhotoSortAI_v3
```

**Windows:**
```
Doppelklick auf start.bat
```

**macOS / Linux:**
```bash
chmod +x start.sh && ./start.sh
```

**Manuell (jedes OS):**
```bash
py -3.10 photosort_ai.py        # Windows
python3.10 photosort_ai.py      # macOS / Linux
```

Beim ersten Start werden alle Abhängigkeiten automatisch installiert (PyTorch ~2 GB, InsightFace ~500 MB). Dauer: ca. 5–15 Min je nach Verbindung. Der Installer validiert die gepinnten Versionen und erzwingt ein Force-Reinstall bei ABI-Konflikten (z. B. numpy 2.x ⇆ faiss-cpu 1.8.0), um Boot-Loops zu verhindern.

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

### KI-Sortierung
CLIP ViT-B/32 + FAISS Vektorsuche + InsightFace Gesichtserkennung. Komposit-Scoring: Zentroid-Ähnlichkeit (50%), Top-k Voting (30%), Gesichtsabgleich (15%), Text-Prompts (5%). Schwellwert pro Ordner konfigurierbar.

### Duplikaterkennung
SHA256 (exakt) und pHash (visuell). Referenzbasiert oder qualitätsbasiert. Vollständige Wiederherstellung aus JSON-Logs.

### EXIF-Verwaltung
Selektive Löschung von GPS, Geräteinfos, Zeitstempeln und Kameraeinstellungen. Doppelte Bestätigung. Permanent und sicher.

### Integritätsprüfung
SHA256 + Lesbarkeit + Magic-Byte-Validierung. Prüfsummen-Export (`sha256sum`-kompatibel). Automatische Reparatur via PIL/ffmpeg.

### Statistiken & Export
Projektübersicht mit Dateien pro Ordner. Eigenständiger HTML-Report. CSV- und XLSX-Export für Sortierergebnisse, Duplikat-Logs und Integritätsprüfungen.

### Personen
Gesichtscluster-Grid. Erkannte Personen benennen. Gesichts-Embeddings verbessern die Sortiergenauigkeit.

### Auto-Tagging
CLIP Zero-Shot-Klassifikation über 50+ Tags (Szenen, Personen, Tiere, Events, Essen, Objekte). XMP-Sidecar-Ausgabe.

### Adaptiver Ressourcen-Monitor
Echtzeit-Überwachung von CPU/RAM/VRAM. Automatische Skalierung von Workern, Batchgröße und Queue-Tiefe. Cooldown bei kritischen Events. Sauberes Herunterfahren mit Thread-Join.

---

## Architektur

```
io_reader (Thread)  →  prefetch_q  →  gpu_processor (Thread)  →  result_q  →  cpu_processor
```

Multi-Thread-Pipeline mit adaptiver Ressourcenverwaltung. RAM-first SQLite-Datenbank. Details im [Architektur-Wiki](docs/wiki/Architecture.md).

---

## Roadmap

- [x] Batch-Export-Report als CSV/Excel
- [x] macOS- / Linux-Support (3.0.2)
- [ ] Drag & Drop für Referenzordner
- [ ] Installer / One-click EXE
- [ ] Notarized DMG / Linux AppImage

---

## Dokumentation

- [FAQ](FAQ.md)
- [Changelog](CHANGELOG.md)
- [Wiki](docs/wiki/Home.md)
- [Mitmachen](CONTRIBUTING.md)

---

## Mitmachen

Bugs, Ideen, Kritik — alles willkommen. Kein PR nötig, auch ein kurzes Issue hilft sehr.

→ [CONTRIBUTING.md](CONTRIBUTING.md)

---

## Lizenz

MIT — siehe [LICENSE](LICENSE)

---

*[English Version](README.md)*
