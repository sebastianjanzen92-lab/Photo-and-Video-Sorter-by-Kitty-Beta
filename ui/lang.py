"""Language strings for PhotoSort AI v3 UI.
Add new keys here, then reference via LANG[current_lang]["key"].
"""

LANG = {
    "en": {
        # Top bar
        "project_label": "Project:",
        "tooltip_new_project": "Create new project",
        "tooltip_del_project": "Delete current project",
        "tooltip_export_project": "Export project as ZIP",
        "tooltip_no_gpu": "No GPU detected (NVIDIA CUDA / Apple MPS)",

        # Tabs
        "tab_sort": "Sort",
        "tab_duplicates": "Duplicates",
        "tab_exif": "EXIF",
        "tab_integrity": "Integrity",
        "tab_statistics": "Statistics",

        # Common
        "btn_export_csv": "Export CSV",
        "btn_export_xlsx": "Export XLSX",
        "threshold_label": "Threshold:",

        # Sort page
        "sort_ref_title": "1) Reference Structure (sorted)",
        "sort_unsorted_title": "2) Unsorted Media",
        "sort_output_title": "3) Output Folder",
        "sort_threshold": "Threshold:",
        "sort_btn_start": "Start Sorting",
        "sort_btn_pause": "Pause",
        "sort_btn_resume": "Resume",
        "sort_btn_stop": "Stop",
        "sort_btn_browse": "Browse",
        "sort_btn_index": "Index",
        "sort_tooltip_index": "Index all media in reference folder",
        "sort_tooltip_threshold": "Minimum similarity score for matching (default: 75%)",
        "sort_btn_per_folder": "Per-Folder Threshold",
        "sort_per_folder_title": "Per-Folder Similarity Threshold",
        "sort_per_folder_hint": "Override the global threshold for individual folders (0.50–0.99). Empty = use global.",
        "sort_log_no_project": "Select a project and reference folder first.",
        "sort_log_paused": "Paused.",
        "sort_log_resumed": "Resumed.",
        "sort_log_stopping": "Stopping...",
        "sort_log_select_all": "Please select project, reference, unsorted, and output folders.",

        # Duplicate page
        "dup_ref_title": "Reference Folder (optional – protected, never modified)",
        "dup_ref_hint": "Leave empty → deduplicate within check folders (highest resolution kept).",
        "dup_check_title": "Check Folders (duplicates will be moved from these)",
        "dup_add_folder": "+ Add Folder",
        "dup_hint": "You can add multiple folders. Each will be checked for duplicates.",
        "dup_clear_all": "Clear All",
        "dup_output_title": "Duplicates Output Folder",
        "dup_mode_label": "Mode:",
        "dup_mode_exact": "Exact (SHA256)",
        "dup_mode_visual": "Visual (pHash)",
        "dup_cache_label": "Use DB-Cache",
        "dup_cache_tooltip": (
            "Use already indexed hashes from project DB\n"
            "instead of re-hashing. Only for files within the\n"
            "project reference folder. Falls back to hashing on cache miss."),
        "dup_import_db": "Import DB...",
        "dup_import_tooltip": (
            "Load external photos.db / videos.db as reference.\n"
            "Files in check folders whose hash is in the DB\n"
            "are treated as duplicates."),
        "dup_btn_start": "Find Duplicates",
        "dup_btn_pause": "Pause",
        "dup_btn_resume": "Resume",
        "dup_btn_stop": "Stop",
        "dup_btn_browse": "Browse",
        "dup_restore_title": "Restore",
        "dup_restore_select": "– Select log –",
        "dup_restore_no_logs": "– No logs –",
        "dup_restore_btn": "Restore Selected",
        "dup_restore_tooltip": "Move all files back to original locations",
        "dup_log_select": "Please select check folders and output folder.",
        "dup_log_stopping": "Stopping...",
        "dup_db_cleared": "Imported DBs removed.",

        # EXIF page
        "exif_folder_title": "Folder to Process",
        "exif_options_title": "Select data to erase:",
        "exif_gps": "GPS / Geolocation",
        "exif_gps_tooltip": "Removes latitude, longitude, altitude, and all GPS metadata",
        "exif_device": "Device Info (phone model, serial number, software)",
        "exif_device_tooltip": "Removes Make, Model, Software, serial numbers",
        "exif_date": "Date / Time",
        "exif_date_tooltip": "Removes creation and modification timestamps. Keep for sorting!",
        "exif_camera": "Camera Settings (aperture, ISO, focal length)",
        "exif_camera_tooltip": "Removes technical photo settings like F-number, exposure, ISO",
        "exif_warning": (
            "⚠ WARNING: EXIF erasure is permanent and cannot be undone!\n"
            "The original EXIF bytes are securely overwritten."),
        "exif_btn_erase": "Erase Selected EXIF",
        "exif_btn_stop": "Stop",
        "exif_btn_browse": "Browse",
        "exif_log_select": "Select a folder first.",
        "exif_log_select_category": "Select at least one category to erase.",
        "exif_log_stopping": "Stopping...",
        "exif_confirm1_title": "Confirm EXIF Erasure",
        "exif_confirm1_yes": "Yes, Continue",
        "exif_confirm1_cancel": "Cancel",
        "exif_confirm2_title": "FINAL WARNING",
        "exif_confirm2_yes": "YES, ERASE",
        "exif_confirm2_cancel": "Cancel",

        # Integrity page
        "integ_folder_title": "Folder to Check",
        "integ_btn_start": "Start Integrity Check",
        "integ_btn_pause": "Pause",
        "integ_btn_resume": "Resume",
        "integ_btn_stop": "Stop",
        "integ_btn_browse": "Browse",
        "integ_results_title": "Results",
        "integ_no_check": "No check performed yet.",
        "integ_btn_export": "Export Checksums",
        "integ_export_tooltip": "Export sha256sum-compatible checksum file for archival (M-Disc)",
        "integ_log_select": "Select a folder first.",
        "integ_log_stopping": "Stopping...",
        "integ_btn_repair": "Repair",
        "integ_repair_tooltip": "Repair failed files (PIL+piexif for images, ffmpeg for videos). Output to <folder>/_repaired/",
        "integ_log_no_failed": "No failed files to repair.",
        "integ_log_no_ffmpeg": "ffmpeg not found in PATH - video repair will be skipped.",

        # Statistics page
        "stats_title": "Project Statistics",
        "stats_btn_refresh": "Refresh",
        "stats_refresh_tooltip": "Reload statistics from project database",
        "stats_btn_export_html": "Export HTML Report",
        "stats_export_tooltip": "Export statistics as standalone HTML file",
        "stats_placeholder": "Select a project and click Refresh to view statistics.",
        "stats_no_project": "No project loaded.",

        # Persons page
        "tab_persons": "Persons",
        "persons_title": "Face Recognition – Name Persons",
        "persons_hint": "Each card shows a cluster of similar faces. Enter a name and click Save.",
        "persons_btn_refresh": "Refresh",
        "persons_btn_save": "Save",
        "persons_btn_clear": "Clear",
        "persons_no_clusters": "No face clusters found. Index reference folder first.",
        "persons_no_project": "No project loaded.",
        "persons_cluster_label": "Cluster",
        "persons_photos_label": "photos",
        "persons_named_label": "Named persons:",
        "persons_save_ok": "Persons saved.",
    },

    "de": {
        # Top bar
        "project_label": "Projekt:",
        "tooltip_new_project": "Neues Projekt erstellen",
        "tooltip_del_project": "Aktuelles Projekt löschen",
        "tooltip_export_project": "Projekt als ZIP exportieren",
        "tooltip_no_gpu": "Keine GPU erkannt (NVIDIA CUDA / Apple MPS)",

        # Tabs
        "tab_sort": "Sortieren",
        "tab_duplicates": "Duplikate",
        "tab_exif": "EXIF",
        "tab_integrity": "Integrität",
        "tab_statistics": "Statistiken",

        # Common
        "btn_export_csv": "CSV exportieren",
        "btn_export_xlsx": "XLSX exportieren",
        "threshold_label": "Schwellwert:",

        # Sort page
        "sort_ref_title": "1) Referenzstruktur (sortiert)",
        "sort_unsorted_title": "2) Unsortierte Medien",
        "sort_output_title": "3) Ausgabeordner",
        "sort_threshold": "Schwellwert:",
        "sort_btn_start": "Sortierung starten",
        "sort_btn_pause": "Pause",
        "sort_btn_resume": "Weiter",
        "sort_btn_stop": "Stop",
        "sort_btn_browse": "Durchsuchen",
        "sort_btn_index": "Indizieren",
        "sort_tooltip_index": "Alle Medien im Referenzordner indizieren",
        "sort_tooltip_threshold": "Mindest-Ähnlichkeitswert für Treffer (Standard: 75%)",
        "sort_btn_per_folder": "Schwellwert pro Ordner",
        "sort_per_folder_title": "Schwellwert pro Ordner",
        "sort_per_folder_hint": "Globalen Schwellwert pro Ordner überschreiben (0,50–0,99). Leer = global verwenden.",
        "sort_log_no_project": "Bitte Projekt und Referenzordner auswählen.",
        "sort_log_paused": "Pausiert.",
        "sort_log_resumed": "Fortgesetzt.",
        "sort_log_stopping": "Wird gestoppt...",
        "sort_log_select_all": "Bitte Projekt, Referenz-, Unsortiert- und Ausgabeordner wählen.",

        # Duplicate page
        "dup_ref_title": "Referenzordner (optional – geschützt, wird nie verändert)",
        "dup_ref_hint": "Leer lassen → innerhalb der Prüfordner deduplizieren (höchste Auflösung wird behalten).",
        "dup_check_title": "Prüfordner (Duplikate werden aus diesen verschoben)",
        "dup_add_folder": "+ Ordner hinzufügen",
        "dup_hint": "Mehrere Ordner möglich. Jeder wird auf Duplikate geprüft.",
        "dup_clear_all": "Alle löschen",
        "dup_output_title": "Ausgabeordner für Duplikate",
        "dup_mode_label": "Modus:",
        "dup_mode_exact": "Exakt (SHA256)",
        "dup_mode_visual": "Visuell (pHash)",
        "dup_cache_label": "DB-Cache nutzen",
        "dup_cache_tooltip": (
            "Bereits indexierte Hashes aus der Projekt-DB verwenden,\n"
            "statt erneut zu hashen. Nur für Dateien innerhalb des\n"
            "Projekt-Referenzordners. Bei Cache-Miss wird normal gehasht."),
        "dup_import_db": "DB importieren...",
        "dup_import_tooltip": (
            "Externe photos.db / videos.db als Referenz laden.\n"
            "Dateien in Prüfordnern, deren Hash in der DB steht,\n"
            "werden als Duplikate behandelt."),
        "dup_btn_start": "Duplikate suchen",
        "dup_btn_pause": "Pause",
        "dup_btn_resume": "Weiter",
        "dup_btn_stop": "Stop",
        "dup_btn_browse": "Durchsuchen",
        "dup_restore_title": "Wiederherstellen",
        "dup_restore_select": "– Protokoll wählen –",
        "dup_restore_no_logs": "– Keine Protokolle –",
        "dup_restore_btn": "Ausgewähltes wiederherstellen",
        "dup_restore_tooltip": "Alle Dateien an ursprüngliche Orte zurückverschieben",
        "dup_log_select": "Bitte Prüf- und Ausgabeordner wählen.",
        "dup_log_stopping": "Wird gestoppt...",
        "dup_db_cleared": "Importierte DBs entfernt.",

        # EXIF page
        "exif_folder_title": "Zu verarbeitender Ordner",
        "exif_options_title": "Zu löschende Daten auswählen:",
        "exif_gps": "GPS / Geostandort",
        "exif_gps_tooltip": "Entfernt Breiten-/Längengrad, Höhe und alle GPS-Metadaten",
        "exif_device": "Geräteinfo (Handymodell, Seriennummer, Software)",
        "exif_device_tooltip": "Entfernt Hersteller, Modell, Software, Seriennummern",
        "exif_date": "Datum / Uhrzeit",
        "exif_date_tooltip": "Entfernt Erstellungs- und Änderungszeitstempel. Für Sortierung behalten!",
        "exif_camera": "Kameraeinstellungen (Blende, ISO, Brennweite)",
        "exif_camera_tooltip": "Entfernt technische Fotoeinstellungen wie Blende, Belichtung, ISO",
        "exif_warning": (
            "⚠ WARNUNG: EXIF-Löschung ist permanent und kann nicht rückgängig gemacht werden!\n"
            "Die originalen EXIF-Bytes werden sicher überschrieben."),
        "exif_btn_erase": "Ausgewählte EXIF löschen",
        "exif_btn_stop": "Stop",
        "exif_btn_browse": "Durchsuchen",
        "exif_log_select": "Bitte zuerst einen Ordner auswählen.",
        "exif_log_select_category": "Bitte mindestens eine Kategorie zum Löschen wählen.",
        "exif_log_stopping": "Wird gestoppt...",
        "exif_confirm1_title": "EXIF-Löschung bestätigen",
        "exif_confirm1_yes": "Ja, weiter",
        "exif_confirm1_cancel": "Abbrechen",
        "exif_confirm2_title": "LETZTE WARNUNG",
        "exif_confirm2_yes": "JA, LÖSCHEN",
        "exif_confirm2_cancel": "Abbrechen",

        # Integrity page
        "integ_folder_title": "Zu prüfender Ordner",
        "integ_btn_start": "Integritätsprüfung starten",
        "integ_btn_pause": "Pause",
        "integ_btn_resume": "Weiter",
        "integ_btn_stop": "Stop",
        "integ_btn_browse": "Durchsuchen",
        "integ_results_title": "Ergebnisse",
        "integ_no_check": "Noch keine Prüfung durchgeführt.",
        "integ_btn_export": "Prüfsummen exportieren",
        "integ_export_tooltip": "sha256sum-kompatible Prüfsummendatei exportieren (M-Disc)",
        "integ_log_select": "Bitte zuerst einen Ordner auswählen.",
        "integ_log_stopping": "Wird gestoppt...",
        "integ_btn_repair": "Reparieren",
        "integ_repair_tooltip": "Defekte Dateien reparieren (PIL+piexif für Bilder, ffmpeg für Videos). Ausgabe in <Ordner>/_repaired/",
        "integ_log_no_failed": "Keine defekten Dateien zum Reparieren.",
        "integ_log_no_ffmpeg": "ffmpeg nicht im PATH gefunden - Videoreparatur wird übersprungen.",

        # Statistics page
        "stats_title": "Projektstatistiken",
        "stats_btn_refresh": "Aktualisieren",
        "stats_refresh_tooltip": "Statistiken aus der Projektdatenbank neu laden",
        "stats_btn_export_html": "HTML-Report exportieren",
        "stats_export_tooltip": "Statistiken als eigenständige HTML-Datei exportieren",
        "stats_placeholder": "Projekt auswählen und Aktualisieren klicken.",
        "stats_no_project": "Kein Projekt geladen.",

        # Persons page
        "tab_persons": "Personen",
        "persons_title": "Gesichtserkennung – Personen benennen",
        "persons_hint": "Jede Karte zeigt einen Cluster ähnlicher Gesichter. Name eingeben und Speichern klicken.",
        "persons_btn_refresh": "Aktualisieren",
        "persons_btn_save": "Speichern",
        "persons_btn_clear": "Löschen",
        "persons_no_clusters": "Keine Gesichts-Cluster gefunden. Zuerst Referenzordner indizieren.",
        "persons_no_project": "Kein Projekt geladen.",
        "persons_cluster_label": "Cluster",
        "persons_photos_label": "Fotos",
        "persons_named_label": "Benannte Personen:",
        "persons_save_ok": "Personen gespeichert.",
    },
}
