"""RAM-first SQLite database with automatic migration and periodic flush."""

import json
import sqlite3
import threading
import numpy as np
from pathlib import Path
from datetime import datetime
from typing import Optional, Dict, List, Tuple
import logging

_logger = logging.getLogger("PhotoSortAI.db")

SCHEMA_COLUMNS = [
    ("id", "INTEGER PRIMARY KEY AUTOINCREMENT"),
    ("file_path", "TEXT UNIQUE NOT NULL"),
    ("rel_folder", "TEXT NOT NULL"),
    ("mod_time", "REAL NOT NULL"),
    ("clip_embedding", "BLOB"),
    ("face_embedding", "BLOB"),
    ("sha256_hash", "TEXT"),
    ("phash", "TEXT"),
    ("indexed_at", "TEXT NOT NULL"),
    ("face_cluster_id", "INTEGER"),
    ("auto_tags", "TEXT"),
]

class DatabaseManager:
    """SQLite database that operates in RAM and flushes to disk periodically."""

    def __init__(self, db_path: Path):
        self.db_path = db_path
        self.lock = threading.Lock()
        self.conn = sqlite3.connect(":memory:", check_same_thread=False)
        if db_path.exists():
            try:
                disk = sqlite3.connect(str(db_path))
                disk.backup(self.conn)
                disk.close()
                _logger.info(f"  DB loaded from {db_path.name}")
            except Exception as e:
                _logger.warning(
                    f"  DB '{db_path.name}' konnte nicht geladen werden "
                    f"(evtl. V2-Format oder defekt): {e} — starte mit leerer DB."
                )
        self._create_tables()
        self._migrate()

    def _create_tables(self):
        with self.lock:
            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS media (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    file_path TEXT UNIQUE NOT NULL,
                    rel_folder TEXT NOT NULL,
                    mod_time REAL NOT NULL,
                    clip_embedding BLOB,
                    face_embedding BLOB,
                    sha256_hash TEXT,
                    phash TEXT,
                    indexed_at TEXT NOT NULL,
                    face_cluster_id INTEGER,
                    auto_tags TEXT
                )""")
            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS persons (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    cluster_id INTEGER UNIQUE NOT NULL,
                    name TEXT NOT NULL,
                    thumbnail_path TEXT,
                    created_at TEXT NOT NULL
                )""")
            self.conn.execute("CREATE INDEX IF NOT EXISTS idx_path ON media(file_path)")
            self.conn.execute("CREATE INDEX IF NOT EXISTS idx_sha256 ON media(sha256_hash)")
            self.conn.execute("CREATE INDEX IF NOT EXISTS idx_phash ON media(phash)")
            self.conn.execute("CREATE INDEX IF NOT EXISTS idx_cluster ON media(face_cluster_id)")
            self.conn.commit()

    def _migrate(self):
        with self.lock:
            cur = self.conn.execute("PRAGMA table_info(media)")
            existing = {row[1] for row in cur.fetchall()}
            for col_name, col_type in SCHEMA_COLUMNS:
                if col_name not in existing and col_name != "id":
                    try:
                        self.conn.execute(
                            f"ALTER TABLE media ADD COLUMN {col_name} {col_type.split()[0]}")
                        _logger.info(f"  Migrated: added column '{col_name}'")
                    except sqlite3.OperationalError:
                        pass
            self.conn.commit()

    def flush_to_disk(self):
        with self.lock:
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
            disk = sqlite3.connect(str(self.db_path))
            self.conn.backup(disk)
            disk.close()

    def upsert(self, file_path: str, rel_folder: str, mod_time: float,
               clip_emb: Optional[bytes] = None, face_emb: Optional[bytes] = None,
               sha256: Optional[str] = None, phash: Optional[str] = None,
               auto_commit: bool = True):
        with self.lock:
            self.conn.execute("""
                INSERT INTO media (file_path, rel_folder, mod_time, clip_embedding,
                                   face_embedding, sha256_hash, phash, indexed_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(file_path) DO UPDATE SET
                    rel_folder=excluded.rel_folder, mod_time=excluded.mod_time,
                    clip_embedding=excluded.clip_embedding,
                    face_embedding=excluded.face_embedding,
                    sha256_hash=excluded.sha256_hash, phash=excluded.phash,
                    indexed_at=excluded.indexed_at
            """, (file_path, rel_folder, mod_time, clip_emb, face_emb,
                  sha256, phash, datetime.now().isoformat()))
            if auto_commit:
                self.conn.commit()

    def commit(self):
        """Explicit commit for callers that batch multiple upserts."""
        with self.lock:
            self.conn.commit()

    def upsert_batch(self, entries: List[Tuple]):
        with self.lock:
            now = datetime.now().isoformat()
            self.conn.executemany("""
                INSERT INTO media (file_path, rel_folder, mod_time, clip_embedding,
                                   face_embedding, sha256_hash, phash, indexed_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(file_path) DO UPDATE SET
                    rel_folder=excluded.rel_folder, mod_time=excluded.mod_time,
                    clip_embedding=excluded.clip_embedding,
                    face_embedding=excluded.face_embedding,
                    sha256_hash=excluded.sha256_hash, phash=excluded.phash,
                    indexed_at=excluded.indexed_at
            """, [(fp, rf, mt, ce, fe, sh, ph, now)
                  for fp, rf, mt, ce, fe, sh, ph in entries])
            self.conn.commit()

    def get_all_embeddings(self) -> List[Tuple]:
        with self.lock:
            cur = self.conn.execute(
                "SELECT rel_folder, clip_embedding, face_embedding, face_cluster_id "
                "FROM media WHERE clip_embedding IS NOT NULL")
            results = []
            for row in cur.fetchall():
                clip = np.frombuffer(row[1], dtype=np.float32).copy() if row[1] else None
                face = np.frombuffer(row[2], dtype=np.float32).copy() if row[2] else None
                results.append((row[0], clip, face, row[3]))
            return results

    def get_all_hashes(self) -> Dict[str, Tuple]:
        with self.lock:
            cur = self.conn.execute(
                "SELECT file_path, rel_folder, sha256_hash FROM media "
                "WHERE sha256_hash IS NOT NULL")
            return {row[2]: (row[0], row[1]) for row in cur.fetchall()}

    def get_all_phashes(self) -> List[Tuple]:
        with self.lock:
            cur = self.conn.execute(
                "SELECT file_path, rel_folder, phash FROM media "
                "WHERE phash IS NOT NULL")
            return cur.fetchall()

    def get_indexed_hash_map(self) -> Dict[str, Tuple]:
        with self.lock:
            cur = self.conn.execute(
                "SELECT file_path, sha256_hash, phash FROM media")
            return {row[0]: (row[1], row[2]) for row in cur.fetchall()}

    def get_indexed_paths(self) -> Dict[str, float]:
        with self.lock:
            cur = self.conn.execute("SELECT file_path, mod_time FROM media")
            return {row[0]: row[1] for row in cur.fetchall()}

    def get_entries_missing_hashes(self) -> List[Tuple]:
        with self.lock:
            cur = self.conn.execute(
                "SELECT file_path, rel_folder FROM media "
                "WHERE sha256_hash IS NULL OR phash IS NULL")
            return cur.fetchall()

    # ── Face-Cluster ────────────────────────────────────────────────────

    def get_all_face_embeddings_with_info(self) -> List[Tuple]:
        with self.lock:
            cur = self.conn.execute(
                "SELECT file_path, rel_folder, face_embedding FROM media "
                "WHERE face_embedding IS NOT NULL")
            results = []
            for row in cur.fetchall():
                emb = np.frombuffer(row[2], dtype=np.float32).copy()
                results.append((row[0], row[1], emb))
            return results

    def update_face_clusters(self, assignments: Dict[str, int]):
        with self.lock:
            for fp, cid in assignments.items():
                self.conn.execute(
                    "UPDATE media SET face_cluster_id = ? WHERE file_path = ?",
                    (cid, fp))
            self.conn.commit()
        _logger.info(f"  Face clusters updated: {len(assignments)} entries")

    def get_face_cluster_assignments(self) -> List[Tuple]:
        with self.lock:
            cur = self.conn.execute(
                "SELECT face_cluster_id, rel_folder FROM media "
                "WHERE face_cluster_id IS NOT NULL AND face_cluster_id >= 0")
            return cur.fetchall()

    def get_photos_by_cluster(self, cluster_id: int) -> List[str]:
        with self.lock:
            cur = self.conn.execute(
                "SELECT file_path FROM media WHERE face_cluster_id = ?",
                (cluster_id,))
            return [row[0] for row in cur.fetchall()]

    def get_cluster_thumbnail(self, cluster_id: int) -> Optional[str]:
        with self.lock:
            row = self.conn.execute(
                "SELECT file_path FROM media WHERE face_cluster_id = ? LIMIT 1",
                (cluster_id,)).fetchone()
            return row[0] if row else None

    def get_all_cluster_ids(self) -> List[int]:
        with self.lock:
            cur = self.conn.execute(
                "SELECT DISTINCT face_cluster_id FROM media "
                "WHERE face_cluster_id IS NOT NULL AND face_cluster_id >= 0 "
                "ORDER BY face_cluster_id")
            return [row[0] for row in cur.fetchall()]

    def get_cluster_photo_count(self, cluster_id: int) -> int:
        with self.lock:
            row = self.conn.execute(
                "SELECT COUNT(*) FROM media WHERE face_cluster_id = ?",
                (cluster_id,)).fetchone()
            return row[0] if row else 0

    # ── auto_tags ───────────────────────────────────────────────────────

    def update_auto_tags(self, file_path: str, tags: List[str]):
        with self.lock:
            self.conn.execute(
                "UPDATE media SET auto_tags = ? WHERE file_path = ?",
                (json.dumps(tags, ensure_ascii=False), file_path))
            self.conn.commit()

    def update_auto_tags_batch(self, assignments: Dict[str, List[str]]):
        with self.lock:
            self.conn.executemany(
                "UPDATE media SET auto_tags = ? WHERE file_path = ?",
                [(json.dumps(tags, ensure_ascii=False), fp)
                 for fp, tags in assignments.items()])
            self.conn.commit()
        _logger.info(f"  Auto-tags updated: {len(assignments)} entries")

    def get_auto_tags(self, file_path: str) -> List[str]:
        with self.lock:
            row = self.conn.execute(
                "SELECT auto_tags FROM media WHERE file_path = ?",
                (file_path,)).fetchone()
            if row and row[0]:
                try:
                    return json.loads(row[0])
                except Exception:
                    return []
            return []

    def get_all_auto_tags(self) -> Dict[str, List[str]]:
        with self.lock:
            cur = self.conn.execute(
                "SELECT file_path, auto_tags FROM media WHERE auto_tags IS NOT NULL")
            result = {}
            for fp, raw in cur.fetchall():
                try:
                    result[fp] = json.loads(raw)
                except Exception:
                    result[fp] = []
            return result

    def get_tagged_file_paths(self) -> set:
        """Return set of file_paths that already have auto_tags (keys only)."""
        with self.lock:
            cur = self.conn.execute(
                "SELECT file_path FROM media WHERE auto_tags IS NOT NULL")
            return {row[0] for row in cur.fetchall()}

    # ── persons ─────────────────────────────────────────────────────────

    def save_cluster_thumbnails(self, cluster_id: int, paths: List[str]):
        """Speichert bis zu 5 absolute Thumbnail-Pfade für einen Cluster (JSON)."""
        payload = json.dumps(paths[:5], ensure_ascii=False)
        with self.lock:
            self.conn.execute("""
                INSERT INTO persons (cluster_id, name, thumbnail_path, created_at)
                VALUES (?, '', ?, ?)
                ON CONFLICT(cluster_id) DO UPDATE SET
                    thumbnail_path=excluded.thumbnail_path
            """, (cluster_id, payload, datetime.now().isoformat()))
            self.conn.commit()

    def get_cluster_thumbnails(self, cluster_id: int) -> List[str]:
        """Gibt Liste von Thumbnail-Pfaden für einen Cluster zurück (max 5)."""
        with self.lock:
            row = self.conn.execute(
                "SELECT thumbnail_path FROM persons WHERE cluster_id = ?",
                (cluster_id,)).fetchone()
            if not row or not row[0]:
                return []
            try:
                val = json.loads(row[0])
                if isinstance(val, list):
                    return val
                return [val]  # Rückwärtskompatibilität: alter String-Wert
            except (json.JSONDecodeError, TypeError):
                return [row[0]] if row[0] else []

    def upsert_person(self, cluster_id: int, name: str,
                      thumbnail_path: Optional[str] = None):
        with self.lock:
            self.conn.execute("""
                INSERT INTO persons (cluster_id, name, thumbnail_path, created_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(cluster_id) DO UPDATE SET
                    name=excluded.name,
                    thumbnail_path=COALESCE(excluded.thumbnail_path,
                                            persons.thumbnail_path)
            """, (cluster_id, name, thumbnail_path, datetime.now().isoformat()))
            self.conn.commit()
        _logger.info(f"  Person upserted: cluster={cluster_id} name='{name}'")

    def delete_person(self, cluster_id: int):
        with self.lock:
            self.conn.execute(
                "DELETE FROM persons WHERE cluster_id = ?", (cluster_id,))
            self.conn.commit()

    def get_all_persons(self) -> List[Dict]:
        with self.lock:
            cur = self.conn.execute(
                "SELECT p.id, p.cluster_id, p.name, p.thumbnail_path, "
                "COUNT(m.id) AS photo_count "
                "FROM persons p "
                "LEFT JOIN media m ON m.face_cluster_id = p.cluster_id "
                "GROUP BY p.cluster_id ORDER BY p.name")
            cols = ["id", "cluster_id", "name", "thumbnail_path", "photo_count"]
            return [dict(zip(cols, row)) for row in cur.fetchall()]

    def get_person_by_cluster(self, cluster_id: int) -> Optional[Dict]:
        with self.lock:
            row = self.conn.execute(
                "SELECT id, cluster_id, name, thumbnail_path FROM persons "
                "WHERE cluster_id = ?", (cluster_id,)).fetchone()
            if row:
                return dict(zip(["id", "cluster_id", "name", "thumbnail_path"], row))
            return None

    # ── Stats & Close ────────────────────────────────────────────────────

    def get_stats(self) -> Dict:
        with self.lock:
            def count(q):
                return self.conn.execute(q).fetchone()[0]
            total        = count("SELECT COUNT(*) FROM media")
            with_clip    = count("SELECT COUNT(*) FROM media WHERE clip_embedding IS NOT NULL")
            with_face    = count("SELECT COUNT(*) FROM media WHERE face_embedding IS NOT NULL")
            with_sha     = count("SELECT COUNT(*) FROM media WHERE sha256_hash IS NOT NULL")
            with_cluster = count("SELECT COUNT(*) FROM media WHERE face_cluster_id IS NOT NULL AND face_cluster_id >= 0")
            with_tags    = count("SELECT COUNT(*) FROM media WHERE auto_tags IS NOT NULL")
            persons_n    = count("SELECT COUNT(*) FROM persons")
            folders = self.conn.execute(
                "SELECT DISTINCT rel_folder FROM media").fetchall()
            folder_counts = self.conn.execute(
                "SELECT rel_folder, COUNT(*) FROM media GROUP BY rel_folder"
            ).fetchall()
            return {
                "total": total, "with_clip": with_clip, "with_face": with_face,
                "with_sha256": with_sha, "with_cluster": with_cluster,
                "with_tags": with_tags, "persons": persons_n,
                "folders": [f[0] for f in folders],
                "folder_counts": {f[0]: f[1] for f in folder_counts},
            }

    def close(self):
        self.flush_to_disk()
        self.conn.close()
