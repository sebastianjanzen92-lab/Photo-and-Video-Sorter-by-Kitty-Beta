"""FAISS-based vector similarity search with centroid matching, top-k voting,
face cluster support, and CLIP text prompt scoring."""

import os
import numpy as np
import faiss
from collections import defaultdict, Counter
from typing import List, Tuple, Optional, Dict
import logging

_logger = logging.getLogger("PhotoSortAI.faiss")

# Gewichtung der Score-Komponenten
W_CENTROID = 0.50
W_VOTING   = 0.30
W_FACE     = 0.15
W_TEXT     = 0.05

# Voting-Score combination: weight on hit-frequency vs. avg similarity
VOTE_FREQ_WEIGHT = 0.6
VOTE_SIM_WEIGHT = 0.4

# Face score: half centroid + half k-NN average
FACE_CENTROID_SHARE = 0.5
FACE_KNN_SHARE = 0.5

# Top-2 consistency: if best and second-best are within this gap,
# multiply best score by the penalty.
CONSISTENCY_GAP = 0.05
CONFIDENCE_PENALTY = 0.85

# Cluster bonus when DBSCAN agrees with the nearest neighbour folder.
CLUSTER_BONUS_FACTOR = 1.10

FACE_KNN_K = 5


class FAISSIndex:
    """FAISS indices with centroid matching, top-k voting, face clusters,
    and text prompt scoring. All matches use top-level folders only."""

    def __init__(self):
        self.clip_index: Optional[faiss.IndexFlatIP] = None
        self.face_index: Optional[faiss.IndexFlatIP] = None
        self.clip_folders: List[str] = []       # top-level folder per CLIP vector
        self.face_folders: List[str] = []       # top-level folder per Face vector
        self.face_cluster_ids: List[Optional[int]] = []  # cluster_id per Face vector (parallel)

        # Enhanced matching data
        self.top_level_folders: List[str] = []
        self.folder_centroids: Dict[str, np.ndarray] = {}       # folder -> CLIP centroid
        self.face_centroids: Dict[str, np.ndarray] = {}         # folder -> Face centroid
        self.folder_text_embs: Dict[str, np.ndarray] = {}       # folder -> text embedding
        self.face_cluster_folder_map: Dict[int, str] = {}       # cluster_id -> folder

    # --- Helpers ---------------------------------------------------------

    @staticmethod
    def _top_folder(rel_folder: str) -> str:
        """Extract top-level folder from relative path."""
        parts = rel_folder.replace("\\", "/").strip("/").split("/")
        return parts[0] if parts and parts[0] else rel_folder

    # --- Build -----------------------------------------------------------

    def build(self, ref_embeddings: List[Tuple],
              text_embeddings: Optional[Dict[str, np.ndarray]] = None,
              face_cluster_map: Optional[Dict[int, str]] = None):
        """Build FAISS indices + centroids from reference embeddings.

        Args:
            ref_embeddings: [(rel_folder, clip_emb, face_emb[, cluster_id]), ...]
                cluster_id is optional; if missing, treated as None.
            text_embeddings: {top_folder: text_embedding} from CLIP text encoder
            face_cluster_map: {cluster_id: top_folder} from DBSCAN
        """
        clip_vecs, face_vecs = [], []
        self.clip_folders, self.face_folders = [], []
        self.face_cluster_ids = []

        # Collect per top-level folder for centroid computation
        folder_clips: Dict[str, List[np.ndarray]] = defaultdict(list)
        folder_faces: Dict[str, List[np.ndarray]] = defaultdict(list)

        for entry in ref_embeddings:
            if len(entry) == 4:
                folder, clip_emb, face_emb, cluster_id = entry
            else:
                folder, clip_emb, face_emb = entry
                cluster_id = None
            top = self._top_folder(folder)
            if clip_emb is not None:
                clip_vecs.append(clip_emb)
                self.clip_folders.append(top)
                folder_clips[top].append(clip_emb)
            if face_emb is not None:
                face_vecs.append(face_emb)
                self.face_folders.append(top)
                folder_faces[top].append(face_emb)
                # Only keep "real" cluster IDs (DBSCAN noise = -1 -> None)
                self.face_cluster_ids.append(
                    cluster_id if (cluster_id is not None and cluster_id >= 0) else None
                )

        # -- CLIP FAISS Index --
        if clip_vecs:
            m = np.array(clip_vecs, dtype=np.float32)
            faiss.normalize_L2(m)
            self.clip_index = faiss.IndexFlatIP(m.shape[1])
            self.clip_index.add(m)
            _logger.info(f"  FAISS CLIP index: {self.clip_index.ntotal} vectors")

        # -- Face FAISS Index --
        if face_vecs:
            m = np.array(face_vecs, dtype=np.float32)
            faiss.normalize_L2(m)
            self.face_index = faiss.IndexFlatIP(m.shape[1])
            self.face_index.add(m)
            _logger.info(f"  FAISS face index: {self.face_index.ntotal} vectors")

        # -- CLIP Centroids per top-level folder --
        self.folder_centroids = {}
        for folder, vecs in folder_clips.items():
            c = np.mean(vecs, axis=0).astype(np.float32)
            norm = np.linalg.norm(c)
            if norm > 1e-8:
                c /= norm
            self.folder_centroids[folder] = c

        # -- Face Centroids per top-level folder --
        self.face_centroids = {}
        for folder, vecs in folder_faces.items():
            c = np.mean(vecs, axis=0).astype(np.float32)
            norm = np.linalg.norm(c)
            if norm > 1e-8:
                c /= norm
            self.face_centroids[folder] = c

        self.top_level_folders = sorted(
            set(list(self.folder_centroids.keys()) + list(self.face_centroids.keys()))
        )
        _logger.info(f"  Centroids: {len(self.folder_centroids)} CLIP, "
                     f"{len(self.face_centroids)} Face top-level folders")

        # -- Text embeddings & cluster map --
        self.folder_text_embs = text_embeddings or {}
        self.face_cluster_folder_map = face_cluster_map or {}
        if self.folder_text_embs:
            _logger.info(f"  Text prompts: {len(self.folder_text_embs)} folders")
        if self.face_cluster_folder_map:
            _logger.info(f"  Face clusters: {len(self.face_cluster_folder_map)} clusters")

    # --- Combined Search -------------------------------------------------

    def search_combined(self, clip_emb: Optional[np.ndarray],
                        face_emb: Optional[np.ndarray],
                        k: int = 10) -> Tuple[float, Optional[str], Dict[str, float]]:
        """Combined search with weighted scoring.

        Score = centroid*0.50 + voting*0.30 + face*0.15 + text*0.05

        Returns:
            (best_score, best_folder, {folder: final_score})
        """
        if not self.top_level_folders:
            return 0.0, None, {}

        scores = {f: {"centroid": 0.0, "voting": 0.0, "face": 0.0, "text": 0.0}
                  for f in self.top_level_folders}

        # -- 1. CLIP Centroid Similarity (*0.50) --
        if clip_emb is not None and self.folder_centroids:
            q = clip_emb.reshape(-1).astype(np.float32).copy()
            norm = np.linalg.norm(q)
            if norm > 1e-8:
                q /= norm
            for folder, centroid in self.folder_centroids.items():
                sim = float(np.dot(q, centroid))
                scores[folder]["centroid"] = max(0.0, sim)

        # -- 2. Top-K Voting (*0.30) --
        if self.clip_index is not None and clip_emb is not None:
            q = clip_emb.reshape(1, -1).astype(np.float32).copy()
            faiss.normalize_L2(q)
            k_actual = min(k, self.clip_index.ntotal)
            dists, idxs = self.clip_index.search(q, k_actual)

            vote_counts: Counter = Counter()
            vote_sim_sum: Dict[str, float] = defaultdict(float)

            for j in range(k_actual):
                idx = int(idxs[0][j])
                if idx == -1:
                    break
                folder = self.clip_folders[idx]
                vote_counts[folder] += 1
                vote_sim_sum[folder] += float(dists[0][j])

            if vote_counts:
                max_votes = max(vote_counts.values())
                for folder in vote_counts:
                    avg_sim = vote_sim_sum[folder] / vote_counts[folder]
                    vote_ratio = vote_counts[folder] / max_votes
                    scores[folder]["voting"] = (
                        vote_ratio * VOTE_FREQ_WEIGHT + avg_sim * VOTE_SIM_WEIGHT
                    )

        # -- 3. Face Matching (*0.15) --
        if face_emb is not None:
            self._score_face(face_emb, scores)

        # -- 4. Text Prompt Similarity (*0.05) --
        if clip_emb is not None and self.folder_text_embs:
            q = clip_emb.reshape(-1).astype(np.float32).copy()
            norm = np.linalg.norm(q)
            if norm > 1e-8:
                q /= norm
            for folder, text_emb in self.folder_text_embs.items():
                if folder in scores:
                    sim = float(np.dot(q, text_emb))
                    scores[folder]["text"] = max(0.0, sim)

        # -- Weighted Combination --
        final_scores: Dict[str, float] = {}
        for folder, s in scores.items():
            final_scores[folder] = (
                s["centroid"] * W_CENTROID +
                s["voting"]   * W_VOTING +
                s["face"]     * W_FACE +
                s["text"]     * W_TEXT
            )

        if not final_scores:
            return 0.0, None, {}

        best_folder = max(final_scores, key=final_scores.get)
        best_score = final_scores[best_folder]

        # -- Konsistenz-Check: Top-2 zu nah beieinander -> Konfidenz senken --
        sorted_vals = sorted(final_scores.values(), reverse=True)
        if len(sorted_vals) >= 2 and (sorted_vals[0] - sorted_vals[1]) < CONSISTENCY_GAP:
            best_score *= CONFIDENCE_PENALTY

        return best_score, best_folder, final_scores

    def _score_face(self, face_emb: np.ndarray, scores: Dict[str, Dict[str, float]]):
        """Score face component using centroids + FAISS k-NN voting.
        FAISS search wird nur EINMAL ausgefuehrt, Ergebnisse per Folder aggregiert."""
        q = face_emb.reshape(-1).astype(np.float32).copy()
        norm = np.linalg.norm(q)
        if norm > 1e-8:
            q /= norm

        # -- A) Centroid similarity pro Folder (einmal berechnen) --
        centroid_scores: Dict[str, float] = {}
        for folder, centroid in self.face_centroids.items():
            centroid_scores[folder] = max(0.0, float(np.dot(q, centroid)))

        # -- B) k-NN voting (EINE FAISS-Suche, dann per Folder aufteilen) --
        knn_scores: Dict[str, float] = {}
        cluster_bonus_folder = None

        if self.face_index is not None:
            q2 = face_emb.reshape(1, -1).astype(np.float32).copy()
            faiss.normalize_L2(q2)
            k_face = min(FACE_KNN_K, self.face_index.ntotal)
            dists, idxs = self.face_index.search(q2, k_face)

            # Ergebnisse per Folder sammeln
            folder_hits: Dict[str, int] = defaultdict(int)
            folder_sim_sum: Dict[str, float] = defaultdict(float)
            cluster_hits: Counter = Counter()
            nn_folder = None

            for j in range(k_face):
                idx = int(idxs[0][j])
                if idx == -1:
                    break
                folder = self.face_folders[idx]
                folder_hits[folder] += 1
                folder_sim_sum[folder] += float(dists[0][j])
                # Track cluster of each k-NN hit (skip noise/None)
                if idx < len(self.face_cluster_ids):
                    cid = self.face_cluster_ids[idx]
                    if cid is not None:
                        cluster_hits[cid] += 1
                if j == 0:
                    nn_folder = folder  # naechster Nachbar

            for folder in folder_hits:
                knn_scores[folder] = folder_sim_sum[folder] / folder_hits[folder]

            # -- C) Cluster-Bonus: DBSCAN-Mehrheit der k-NN stimmt mit nn_folder ueberein --
            # Mehrheits-Cluster der k-NN-Treffer ermitteln, dessen Top-Folder mit nn_folder vergleichen.
            if nn_folder and cluster_hits and self.face_cluster_folder_map:
                majority_cid, _ = cluster_hits.most_common(1)[0]
                cluster_top_folder = self.face_cluster_folder_map.get(majority_cid)
                if cluster_top_folder == nn_folder:
                    cluster_bonus_folder = nn_folder

        # -- Assign combined face score to each folder --
        for folder in scores:
            cs = centroid_scores.get(folder, 0.0)
            ks = knn_scores.get(folder, 0.0)
            face_score = cs * FACE_CENTROID_SHARE + ks * FACE_KNN_SHARE

            if cluster_bonus_folder == folder:
                face_score = min(1.0, face_score * CLUSTER_BONUS_FACTOR)

            scores[folder]["face"] = face_score

    # --- Legacy Methods (backward compatible) ----------------------------

    def search_clip(self, query_emb: Optional[np.ndarray], k: int = 1) -> Tuple[float, Optional[str]]:
        """Legacy: Search CLIP index. Returns (score, folder_name)."""
        if self.clip_index is None or query_emb is None:
            return 0.0, None
        q = query_emb.reshape(1, -1).astype(np.float32).copy()
        faiss.normalize_L2(q)
        s, idx = self.clip_index.search(q, k)
        if idx[0][0] == -1:
            return 0.0, None
        return float(s[0][0]), self.clip_folders[idx[0][0]]

    def search_face(self, query_emb: Optional[np.ndarray], k: int = 1) -> Tuple[float, Optional[str]]:
        """Legacy: Search face index. Returns (score, folder_name)."""
        if self.face_index is None or query_emb is None:
            return 0.0, None
        q = query_emb.reshape(1, -1).astype(np.float32).copy()
        faiss.normalize_L2(q)
        s, idx = self.face_index.search(q, k)
        if idx[0][0] == -1:
            return 0.0, None
        return float(s[0][0]), self.face_folders[idx[0][0]]
