"""RAM-first SQLite database with automatic migration and periodic flush."""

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
    ("face_cluster_id", "INTEGER"),          # ← NEU: DBSCAN Cluster-ID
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
        """Create media table if it doesn't exist."""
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
                    face_cluster_id INTEGER
                )""")
            self.conn.execute("CREATE INDEX IF NOT EXISTS idx_path ON media(file_path)")
            self.conn.execute("CREATE INDEX IF NOT EXISTS idx_sha256 ON media(sha256_hash)")
            self.conn.execute("CREATE INDEX IF NOT EXISTS idx_phash ON media(phash)")
            self.conn.commit()

    def _migrate(self):
        """Add missing columns to existing databases (ALTER TABLE)."""
        with self.lock:
            cur = self.conn.execute("PRAGMA table_info(media)")
            existing = {row[1] for row in cur.fetchall()}
            for col_name, col_type in SCHEMA_COLUMNS:
                if col_name not in existing and col_name != "id":
                    try:
                        self.conn.execute(f"ALTER TABLE media ADD COLUMN {col_name} {col_type.split()[0]}")
                        _logger.info(f"  Migrated: added column '{col_name}'")
                    except sqlite3.OperationalError:
                        pass
            self.conn.commit()

    def flush_to_disk(self):
        """Write RAM database to disk file."""
        with self.lock:
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
            disk = sqlite3.connect(str(self.db_path))
            self.conn.backup(disk)
            disk.close()

    def upsert(self, file_path: str, rel_folder: str, mod_time: float,
               clip_emb: Optional[bytes] = None, face_emb: Optional[bytes] = None,
               sha256: Optional[str] = None, phash: Optional[str] = None):
        """Insert or update a single media entry."""
        with self.lock:
            self.conn.execute("""
                INSERT INTO media (file_path, rel_folder, mod_time, clip_embedding,
                                   face_embedding, sha256_hash, phash, indexed_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(file_path) DO UPDATE SET
                    rel_folder=excluded.rel_folder, mod_time=excluded.mod_time,
                    clip_embedding=excluded.clip_embedding, face_embedding=excluded.face_embedding,
                    sha256_hash=excluded.sha256_hash, phash=excluded.phash,
                    indexed_at=excluded.indexed_at
            """, (file_path, rel_folder, mod_time, clip_emb, face_emb,
                  sha256, phash, datetime.now().isoformat()))
            self.conn.commit()

    def upsert_batch(self, entries: List[Tuple]):
        """Batch insert/update. Each entry: (file_path, rel_folder, mod_time, clip_bytes, face_bytes, sha256, phash)."""
        with self.lock:
            now = datetime.now().isoformat()
            self.conn.executemany("""
                INSERT INTO media (file_path, rel_folder, mod_time, clip_embedding,
                                   face_embedding, sha256_hash, phash, indexed_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(file_path) DO UPDATE SET
                    rel_folder=excluded.rel_folder, mod_time=excluded.mod_time,
                    clip_embedding=excluded.clip_embedding, face_embedding=excluded.face_embedding,
                    sha256_hash=excluded.sha256_hash, phash=excluded.phash,
                    indexed_at=excluded.indexed_at
            """, [(fp, rf, mt, ce, fe, sh, ph, now) for fp, rf, mt, ce, fe, sh, ph in entries])
            self.conn.commit()

    def get_all_embeddings(self) -> List[Tuple[str, Optional[np.ndarray], Optional[np.ndarray]]]:
        """Return all (rel_folder, clip_embedding, face_embedding) tuples."""
        with self.lock:
            cur = self.conn.execute(
                "SELECT rel_folder, clip_embedding, face_embedding FROM media "
                "WHERE clip_embedding IS NOT NULL")
            results = []
            for row in cur.fetchall():
                clip = np.frombuffer(row[1], dtype=np.float32).copy() if row[1] else None
                face = np.frombuffer(row[2], dtype=np.float32).copy() if row[2] else None
                results.append((row[0], clip, face))
            return results

    def get_all_hashes(self) -> Dict[str, Tuple[str, str, int]]:
        """Return {sha256: (file_path, rel_folder, file_size_placeholder)}."""
        with self.lock:
            cur = self.conn.execute(
                "SELECT file_path, rel_folder, sha256_hash FROM media WHERE sha256_hash IS NOT NULL")
            return {row[2]: (row[0], row[1]) for row in cur.fetchall()}

    def get_all_phashes(self) -> List[Tuple[str, str, str]]:
        """Return [(file_path, rel_folder, phash)] for all entries with phash."""
        with self.lock:
            cur = self.conn.execute(
                "SELECT file_path, rel_folder, phash FROM media WHERE phash IS NOT NULL")
            return cur.fetchall()

    def get_indexed_hash_map(self) -> Dict[str, Tuple[Optional[str], Optional[str]]]:
        """Return ``{rel_path: (sha256, phash)}`` for every indexed file."""
        with self.lock:
            cur = self.conn.execute(
                "SELECT file_path, sha256_hash, phash FROM media")
            return {row[0]: (row[1], row[2]) for row in cur.fetchall()}

    def get_indexed_paths(self) -> Dict[str, float]:
        """Return {file_path: mod_time} for all indexed files."""
        with self.lock:
            cur = self.conn.execute("SELECT file_path, mod_time FROM media")
            return {row[0]: row[1] for row in cur.fetchall()}

    def get_entries_missing_hashes(self) -> List[Tuple[str, str]]:
        """Return [(file_path, rel_folder)] where sha256 or phash is NULL."""
        with self.lock:
            cur = self.conn.execute(
                "SELECT file_path, rel_folder FROM media "
                "WHERE sha256_hash IS NULL OR phash IS NULL")
            return cur.fetchall()

    # ─── NEU: Face-Cluster Methoden ──────────────────────────────────────

    def get_all_face_embeddings_with_info(self) -> List[Tuple[str, str, np.ndarray]]:
        """Return [(file_path, rel_folder, face_embedding)] für alle mit Face."""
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
        """Update face_cluster_id für gegebene file_paths.

        Args:
            assignments: {file_path: cluster_id}
        """
        with self.lock:
            for fp, cid in assignments.items():
                self.conn.execute(
                    "UPDATE media SET face_cluster_id = ? WHERE file_path = ?",
                    (cid, fp))
            self.conn.commit()
        _logger.info(f"  Face clusters updated: {len(assignments)} entries")

    def get_face_cluster_assignments(self) -> List[Tuple[int, str]]:
        """Return [(cluster_id, rel_folder)] für alle mit Cluster-ID."""
        with self.lock:
            cur = self.conn.execute(
                "SELECT face_cluster_id, rel_folder FROM media "
                "WHERE face_cluster_id IS NOT NULL AND face_cluster_id >= 0")
            return cur.fetchall()

    # ─── Stats & Close ───────────────────────────────────────────────────

    def get_stats(self) -> Dict:
        """Return statistics about the database."""
        with self.lock:
            total = self.conn.execute("SELECT COUNT(*) FROM media").fetchone()[0]
            with_clip = self.conn.execute("SELECT COUNT(*) FROM media WHERE clip_embedding IS NOT NULL").fetchone()[0]
            with_face = self.conn.execute("SELECT COUNT(*) FROM media WHERE face_embedding IS NOT NULL").fetchone()[0]
            with_sha = self.conn.execute("SELECT COUNT(*) FROM media WHERE sha256_hash IS NOT NULL").fetchone()[0]
            with_cluster = self.conn.execute("SELECT COUNT(*) FROM media WHERE face_cluster_id IS NOT NULL AND face_cluster_id >= 0").fetchone()[0]
            folders = self.conn.execute("SELECT DISTINCT rel_folder FROM media").fetchall()
            return {
                "total": total, "with_clip": with_clip, "with_face": with_face,
                "with_sha256": with_sha, "with_cluster": with_cluster,
                "folders": [f[0] for f in folders]
            }

    def close(self):
        """Flush to disk and close."""
        self.flush_to_disk()
        self.conn.close()
