"""AI model management: CLIP ViT-B/32 + InsightFace with GPU support and batch processing."""

import os
import gc
import numpy as np
import torch
import open_clip
import cv2
from PIL import Image
from pathlib import Path
from typing import Optional, List, Tuple, Dict
import logging

_logger = logging.getLogger("PhotoSortAI.ai")

FRAME_INTERVAL_SEC = 15
DBSCAN_EPS = 0.55
DBSCAN_MIN_SAMPLES = 3
FACE_DET_SIZE = (640, 640)

# Descriptive CLIP prompts per folder (averaged)
FOLDER_PROMPT_TEMPLATES = [
    "a photo of {}",
    "a picture showing {}",
    "an image of {}",
    "{}",
]


class AIModels:
    """Manages CLIP and InsightFace models with GPU/CPU support."""

    def __init__(self, models_dir: Path, log_fn=None, use_gpu: bool = False):
        self.models_dir = models_dir
        self.log = log_fn or _logger.info
        self._use_gpu = use_gpu
        self.device = "cpu"
        self.clip_model = None
        self.clip_preprocess = None
        self.clip_tokenizer = None
        self.face_app = None
        self._loaded = False

    def set_gpu(self, use_gpu: bool):
        if self._loaded and use_gpu != self._use_gpu:
            self._loaded = False
        self._use_gpu = use_gpu

    @property
    def cuda_available(self) -> bool:
        return torch.cuda.is_available()

    @property
    def gpu_name(self) -> str:
        if self.cuda_available:
            return torch.cuda.get_device_name(0)
        return "None"

    @property
    def vram_gb(self) -> float:
        if self.cuda_available:
            return torch.cuda.get_device_properties(0).total_memory / (1024 ** 3)
        return 0.0

    def release_gpu_cache(self):
        """Release VRAM held by torch's cache. Safe no-op on CPU."""
        if self.device == "cuda":
            try:
                torch.cuda.empty_cache()
            except Exception:
                pass

    def load(self):
        """Load both models. Downloads on first run."""
        if self._loaded:
            return
        self.device = "cuda" if (self._use_gpu and self.cuda_available) else "cpu"
        self.models_dir.mkdir(parents=True, exist_ok=True)

        self.log(f"Loading CLIP ViT-B/32 on {self.device}...")
        self.clip_model, _, self.clip_preprocess = open_clip.create_model_and_transforms(
            "ViT-B-32", pretrained="laion2b_s34b_b79k", cache_dir=str(self.models_dir))
        self.clip_model.to(self.device).eval()
        self.clip_tokenizer = open_clip.get_tokenizer("ViT-B-32")

        if self.device == "cuda":
            try:
                compiled = torch.compile(self.clip_model)
                self.clip_model = compiled
                self.log("  CLIP torch.compile: enabled")
            except Exception as e:
                self.log(f"  CLIP torch.compile: skipped ({type(e).__name__}: {e})")

        self.log("Loading InsightFace (buffalo_l)...")
        os.environ["INSIGHTFACE_HOME"] = str(self.models_dir)
        from insightface.app import FaceAnalysis
        providers = (["CUDAExecutionProvider", "CPUExecutionProvider"]
                     if self.device == "cuda" else ["CPUExecutionProvider"])
        self.face_app = FaceAnalysis(name="buffalo_l", root=str(self.models_dir),
                                     providers=providers)
        self.face_app.prepare(ctx_id=0 if self.device == "cuda" else -1,
                              det_size=FACE_DET_SIZE)

        self._log_insightface_providers()
        self._loaded = True
        self.log(f"Models loaded on {self.device}.")

    def _log_insightface_providers(self):
        try:
            try:
                import onnxruntime as ort
                avail = ort.get_available_providers()
                self.log(f"  ONNXRuntime available providers: {avail}")
                if self.device == "cuda" and "CUDAExecutionProvider" not in avail:
                    self.log("  ⚠ CUDAExecutionProvider NOT available – "
                             "install onnxruntime-gpu (pip install onnxruntime-gpu)")
            except ImportError:
                self.log("  ⚠ onnxruntime not importable")

            models = getattr(self.face_app, "models", {}) or {}
            if not models:
                self.log("  ⚠ InsightFace: no models loaded")
                return

            cuda_count = 0
            cpu_count = 0
            for name, model in models.items():
                session = getattr(model, "session", None)
                if session is None:
                    self.log(f"  InsightFace [{name}]: no session")
                    continue
                try:
                    provs = session.get_providers()
                except Exception as e:
                    self.log(f"  InsightFace [{name}]: provider query failed ({e})")
                    continue
                primary = provs[0] if provs else "unknown"
                if primary == "CUDAExecutionProvider":
                    cuda_count += 1
                else:
                    cpu_count += 1
                self.log(f"  InsightFace [{name}]: primary={primary} all={provs}")

            total = cuda_count + cpu_count
            if self.device == "cuda":
                if cuda_count == total and total > 0:
                    self.log(f"  ✓ InsightFace GPU OK: all {total} models on CUDA")
                elif cuda_count > 0:
                    self.log(f"  ⚠ InsightFace MIXED: {cuda_count}/{total} on CUDA, "
                             f"{cpu_count}/{total} on CPU")
                else:
                    self.log(f"  ⚠ InsightFace FALLBACK: all {total} models on CPU "
                             f"(onnxruntime-gpu fehlt?)")
            else:
                self.log(f"  InsightFace CPU mode: {total} models")
        except Exception as e:
            self.log(f"  InsightFace provider diagnostic failed: {e}")

    # ─── Image Embeddings ────────────────────────────────────────────────

    def clip_embedding_batch(self, images_pil: List[Image.Image]) -> List[np.ndarray]:
        """Compute CLIP embeddings for a batch of PIL images. GPU: fp16 autocast."""
        if not images_pil:
            return []
        tensors = torch.stack([self.clip_preprocess(img) for img in images_pil]).to(self.device)
        with torch.no_grad():
            if self.device == "cuda":
                with torch.autocast(device_type="cuda", dtype=torch.float16):
                    embs = self.clip_model.encode_image(tensors)
                embs = embs.float()
            else:
                embs = self.clip_model.encode_image(tensors)
            embs = embs / embs.norm(dim=-1, keepdim=True)
        arr = embs.cpu().numpy().astype(np.float32)
        del tensors, embs
        return [arr[i] for i in range(len(images_pil))]

    def clip_embedding_single(self, img_pil: Image.Image) -> np.ndarray:
        return self.clip_embedding_batch([img_pil])[0]

    # ─── Text Embeddings ─────────────────────────────────────────────────

    def clip_text_embedding(self, texts: List[str]) -> Optional[np.ndarray]:
        if not texts or self.clip_tokenizer is None:
            return None
        tokens = self.clip_tokenizer(texts).to(self.device)
        with torch.no_grad():
            embs = self.clip_model.encode_text(tokens)
            embs = embs / embs.norm(dim=-1, keepdim=True)
        arr = embs.cpu().numpy().astype(np.float32)
        del tokens, embs
        avg = np.mean(arr, axis=0)
        avg /= np.linalg.norm(avg) + 1e-8
        return avg

    def generate_folder_text_embeddings(self, folder_names: List[str]) -> Dict[str, np.ndarray]:
        result: Dict[str, np.ndarray] = {}
        for name in folder_names:
            prompts = [tmpl.format(name) for tmpl in FOLDER_PROMPT_TEMPLATES]
            emb = self.clip_text_embedding(prompts)
            if emb is not None:
                result[name] = emb
        if result:
            self.log(f"Text embeddings generated for {len(result)} folders")
        return result

    # ─── Face Clustering ─────────────────────────────────────────────────

    @staticmethod
    def cluster_faces_dbscan(embeddings: List[np.ndarray],
                             eps: float = DBSCAN_EPS,
                             min_samples: int = DBSCAN_MIN_SAMPLES) -> List[int]:
        if len(embeddings) < min_samples:
            return [-1] * len(embeddings)

        from sklearn.cluster import DBSCAN

        mat = np.array(embeddings, dtype=np.float32)
        norms = np.linalg.norm(mat, axis=1, keepdims=True)
        norms[norms < 1e-8] = 1.0
        mat = mat / norms

        clustering = DBSCAN(eps=eps, min_samples=min_samples, metric="cosine",
                            n_jobs=-1).fit(mat)

        labels = clustering.labels_.tolist()
        n_clusters = len(set(labels) - {-1})
        n_noise = labels.count(-1)
        _logger.info(f"  DBSCAN: {n_clusters} clusters, {n_noise} noise "
                     f"(eps={eps}, min_samples={min_samples})")
        return labels

    # ─── Face Embedding ──────────────────────────────────────────────────

    def face_embedding(self, img_bgr: Optional[np.ndarray]) -> Optional[np.ndarray]:
        """Extract face embedding from BGR image. Returns largest face or None."""
        if img_bgr is None:
            return None
        try:
            faces = self.face_app.get(img_bgr)
        except Exception as e:
            _logger.debug(f"face_app.get failed: {e}")
            return None
        if not faces:
            return None
        largest = max(faces,
                      key=lambda f: (f.bbox[2] - f.bbox[0]) * (f.bbox[3] - f.bbox[1]))
        return largest.embedding.astype(np.float32)

    # ─── Process Image / Video ───────────────────────────────────────────

    def process_image(self, file_path: str) -> Tuple[Optional[np.ndarray], Optional[np.ndarray]]:
        """Process single image: returns (clip_emb, face_emb).

        Loads the image once via PIL and derives the BGR view, avoiding
        the prior double load (PIL.open + cv2.imread).
        """
        try:
            img_pil = Image.open(file_path).convert("RGB")
            clip_emb = self.clip_embedding_single(img_pil)
            img_bgr = cv2.cvtColor(np.array(img_pil), cv2.COLOR_RGB2BGR)
            face_emb = self.face_embedding(img_bgr)
            return clip_emb, face_emb
        except Exception as e:
            self.log(f"  Error: {Path(file_path).name}: {e}")
            return None, None

    def process_video(self, file_path: str) -> Tuple[Optional[np.ndarray], Optional[np.ndarray]]:
        """Process video: extract frames every FRAME_INTERVAL_SEC, batch through CLIP,
        sequential face detection. Sequential face calls keep VRAM bounded."""
        cap = None
        try:
            cap = cv2.VideoCapture(str(file_path))
            fps = cap.get(cv2.CAP_PROP_FPS) or 30
            frame_interval = int(fps * FRAME_INTERVAL_SEC)
            frames_pil, frames_bgr = [], []
            idx = 0
            while True:
                ret, frame = cap.read()
                if not ret:
                    break
                if idx % frame_interval == 0:
                    frames_pil.append(Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)))
                    frames_bgr.append(frame)
                idx += 1
            cap.release()
            cap = None

            if not frames_pil:
                return None, None

            clip_embs = self.clip_embedding_batch(frames_pil)

            face_embs: List[np.ndarray] = []
            for bgr in frames_bgr:
                emb = self.face_embedding(bgr)
                if emb is not None:
                    face_embs.append(emb)

            clip_avg = np.mean(clip_embs, axis=0).astype(np.float32) if clip_embs else None
            face_avg = np.mean(face_embs, axis=0).astype(np.float32) if face_embs else None

            del frames_pil, frames_bgr, clip_embs, face_embs
            gc.collect()
            self.release_gpu_cache()
            return clip_avg, face_avg
        except Exception as e:
            self.log(f"  Error video: {Path(file_path).name}: {e}")
            return None, None
        finally:
            if cap is not None:
                cap.release()
