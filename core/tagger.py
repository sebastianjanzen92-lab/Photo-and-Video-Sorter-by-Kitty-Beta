"""CLIP-based zero-shot auto-tagging + XMP sidecar writer."""

import json
import logging
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import List, Dict, Optional, TYPE_CHECKING
import numpy as np

if TYPE_CHECKING:
    from core.ai_models import AIModels
    from core.database import DatabaseManager

_logger = logging.getLogger("PhotoSortAI.tagger")

# ─── Tag-Kategorien ──────────────────────────────────────────────────────────
# Jede Kategorie: (label_für_DB, [CLIP-Prompts])
# Mehrere Prompts → gemitteltes Embedding (robustere Klassifikation)

TAG_DEFINITIONS: List[tuple] = [
    # Szenen
    ("outdoor",         ["an outdoor photo", "outside in nature or a city"]),
    ("indoor",          ["an indoor photo", "inside a room or building"]),
    ("landscape",       ["a landscape photo", "scenic nature view"]),
    ("cityscape",       ["a cityscape", "urban street photography"]),
    ("beach",           ["a beach photo", "ocean or sea shore"]),
    ("forest",          ["a forest", "trees in nature"]),
    ("mountain",        ["a mountain", "hiking in the mountains"]),
    ("sunset",          ["a sunset or sunrise photo", "golden hour photography"]),
    ("night",           ["a night photo", "photo taken at night"]),
    ("snow",            ["snow or winter landscape", "snowy scene"]),
    # Personen
    ("people",          ["a photo with people", "people in the picture"]),
    ("portrait",        ["a portrait photo", "close-up of a person's face"]),
    ("group",           ["a group of people", "crowd of people"]),
    ("children",        ["children playing", "a photo of kids"]),
    ("selfie",          ["a selfie", "person taking photo of themselves"]),
    # Tiere
    ("animals",         ["a photo with animals", "wildlife or pets"]),
    ("dog",             ["a dog", "a photo of a dog"]),
    ("cat",             ["a cat", "a photo of a cat"]),
    # Objekte / Aktivitäten
    ("food",            ["a photo of food", "meal or dish photography"]),
    ("car",             ["a car or vehicle", "automotive photo"]),
    ("sport",           ["a sports activity", "athletic event"]),
    ("travel",          ["travel photography", "tourist attraction"]),
    ("architecture",    ["architecture", "building or structure"]),
    ("celebration",     ["a celebration or party", "birthday or wedding"]),
    ("art",             ["artwork or painting", "creative art"]),
    # Qualität / Stimmung
    ("blurry",          ["a blurry or out-of-focus photo"]),
    ("bright",          ["a bright and well-lit photo"]),
    ("dark",            ["a dark or low-light photo"]),
    ("black_and_white", ["a black and white photo", "monochrome photography"]),
]

# Schwellwert: Kosinus-Ähnlichkeit ≥ THRESHOLD → Tag wird gesetzt
TAG_THRESHOLD = 0.22

# Max. Anzahl Tags pro Bild
MAX_TAGS = 10

# XMP-Namespace
_XMP_NS = "http://ns.adobe.com/xap/1.0/"
_DC_NS  = "http://purl.org/dc/elements/1.1/"
_RDF_NS = "http://www.w3.org/1999/02/22-rdf-syntax-ns#"


class AutoTagger:
    """Berechnet CLIP-basierte Tags und schreibt optional XMP-Sidecars."""

    def __init__(self, ai: "AIModels", log_fn=None):
        self.ai = ai
        self.log = log_fn or _logger.info
        self._tag_embeddings: Optional[Dict[str, np.ndarray]] = None

    # ─── Setup ───────────────────────────────────────────────────────────

    def build_tag_embeddings(self):
        """Einmalig beim ersten Aufruf: Text-Embeddings für alle Tags berechnen."""
        if self._tag_embeddings is not None:
            return
        self.log("Building tag embeddings...")
        result: Dict[str, np.ndarray] = {}
        for tag, prompts in TAG_DEFINITIONS:
            emb = self.ai.clip_text_embedding(prompts)
            if emb is not None:
                result[tag] = emb
        self._tag_embeddings = result
        self.log(f"  {len(result)} tag embeddings ready.")

    # ─── Einzelbild ──────────────────────────────────────────────────────

    def tag_embedding(self, clip_emb: np.ndarray) -> List[str]:
        """Berechne Tags für ein bereits vorhandenes CLIP-Embedding."""
        if self._tag_embeddings is None:
            self.build_tag_embeddings()
        scores: List[tuple] = []
        for tag, temb in self._tag_embeddings.items():
            sim = float(np.dot(clip_emb, temb))
            if sim >= TAG_THRESHOLD:
                scores.append((sim, tag))
        scores.sort(reverse=True)
        return [tag for _, tag in scores[:MAX_TAGS]]

    # ─── Batch über DB ───────────────────────────────────────────────────

    def run_batch(self, photo_db: "DatabaseManager",
                  video_db: "DatabaseManager",
                  write_xmp: bool = False) -> int:
        """
        Tags für alle indizierten Medien berechnen und in DB speichern.
        Überspringt Medien, die bereits auto_tags haben.
        Returns: Anzahl neu getaggter Medien.
        """
        self.build_tag_embeddings()

        tagged_total = 0
        for db, label in [(photo_db, "photos"), (video_db, "videos")]:
            already = set(db.get_all_auto_tags().keys())
            with db.lock:
                cur = db.conn.execute(
                    "SELECT file_path, clip_embedding FROM media "
                    "WHERE clip_embedding IS NOT NULL")
                rows = cur.fetchall()

            batch: Dict[str, List[str]] = {}
            for fp, raw in rows:
                if fp in already:
                    continue
                emb = np.frombuffer(raw, dtype=np.float32).copy()
                tags = self.tag_embedding(emb)
                batch[fp] = tags
                if write_xmp:
                    self._write_xmp(fp, tags)

            if batch:
                db.update_auto_tags_batch(batch)
                tagged_total += len(batch)
                self.log(f"  Tagged {len(batch)} {label}.")

        return tagged_total

    # ─── XMP-Sidecar ─────────────────────────────────────────────────────

    @staticmethod
    def _write_xmp(file_path: str, tags: List[str]):
        """Schreibe/aktualisiere .xmp Sidecar neben der Originaldatei."""
        if not tags:
            return
        xmp_path = Path(file_path).with_suffix(".xmp")
        try:
            # Vorhandene XMP laden oder neu erstellen
            if xmp_path.exists():
                try:
                    tree = ET.parse(str(xmp_path))
                    root = tree.getroot()
                except ET.ParseError:
                    root = _new_xmp_root()
            else:
                root = _new_xmp_root()

            # dc:subject (Keywords) setzen
            ET.register_namespace("x",   "adobe:ns:meta/")
            ET.register_namespace("rdf", _RDF_NS)
            ET.register_namespace("dc",  _DC_NS)
            ET.register_namespace("xmp", _XMP_NS)

            rdf = root.find(f"{{{_RDF_NS}}}RDF")
            if rdf is None:
                rdf = ET.SubElement(root, f"{{{_RDF_NS}}}RDF")

            desc = rdf.find(f"{{{_RDF_NS}}}Description")
            if desc is None:
                desc = ET.SubElement(rdf, f"{{{_RDF_NS}}}Description",
                                     {f"{{{_RDF_NS}}}about": ""})

            # dc:subject entfernen und neu schreiben
            old = desc.find(f"{{{_DC_NS}}}subject")
            if old is not None:
                desc.remove(old)

            subj = ET.SubElement(desc, f"{{{_DC_NS}}}subject")
            bag  = ET.SubElement(subj, f"{{{_RDF_NS}}}Bag")
            for tag in tags:
                li = ET.SubElement(bag, f"{{{_RDF_NS}}}li")
                li.text = tag

            ET.indent(root, space="  ")
            tree = ET.ElementTree(root)
            tree.write(str(xmp_path), encoding="utf-8", xml_declaration=True)
        except Exception as e:
            _logger.warning(f"  XMP write failed for {Path(file_path).name}: {e}")


def _new_xmp_root() -> ET.Element:
    root = ET.Element("x:xmpmeta", {
        "xmlns:x": "adobe:ns:meta/",
        "x:xmptk": "PhotoSortAI"
    })
    rdf = ET.SubElement(root, f"{{{_RDF_NS}}}RDF")
    ET.SubElement(rdf, f"{{{_RDF_NS}}}Description",
                  {f"{{{_RDF_NS}}}about": ""})
    return root
