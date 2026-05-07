"""Persons page: face-cluster grid + naming UI."""

import threading
import logging
from pathlib import Path
from typing import Dict, List, Optional

import customtkinter as ctk
from PIL import Image, ImageDraw, ImageOps
from core.platform import get_font_family

_FONT = get_font_family()

_logger = logging.getLogger("PhotoSortAI.persons")

CARD_WIDTH   = 160
GRID_COLS    = 4
PLACEHOLDER_COLOR = "#2a2a3a"
COLLAGE_SIZE = (CARD_WIDTH - 20, CARD_WIDTH - 20)


class PersonsPage:

    def __init__(self, parent, main_window):
        self.parent = parent
        self.mw = main_window
        self._cards: List[_ClusterCard] = []
        self._build_ui()

    def _build_ui(self):
        t = self.mw.t
        header = ctk.CTkFrame(self.parent)
        header.pack(fill="x", padx=10, pady=(10, 0))
        ctk.CTkLabel(header, text=t["persons_title"],
                     font=(_FONT, 14, "bold")).pack(side="left", padx=10)
        self.btn_refresh = ctk.CTkButton(
            header, text=t["persons_btn_refresh"],
            width=110, command=self._refresh)
        self.btn_refresh.pack(side="right", padx=5)
        self.btn_save = ctk.CTkButton(
            header, text=t["persons_btn_save"],
            width=110, command=self._save_all,
            fg_color="#2a6a2a", hover_color="#3a8a3a")
        self.btn_save.pack(side="right", padx=5)
        self.btn_gen = ctk.CTkButton(
            header, text="Generate Thumbnails",
            width=150, command=self._generate_thumbnails,
            fg_color="#2a4a6a", hover_color="#3a6a9a")
        self.btn_gen.pack(side="right", padx=5)

        self.hint_label = ctk.CTkLabel(
            self.parent, text=t["persons_hint"],
            font=(_FONT, 11), text_color="#909090")
        self.hint_label.pack(fill="x", padx=14, pady=(4, 0))
        self.status_label = ctk.CTkLabel(
            self.parent, text="", font=(_FONT, 11), text_color="#60b060")
        self.status_label.pack(fill="x", padx=14)
        self.scroll = ctk.CTkScrollableFrame(self.parent)
        self.scroll.pack(fill="both", expand=True, padx=10, pady=(6, 10))
        self.summary_frame = ctk.CTkFrame(self.parent, height=36)
        self.summary_frame.pack(fill="x", padx=10, pady=(0, 6))
        self.summary_frame.pack_propagate(False)
        self.summary_label = ctk.CTkLabel(
            self.summary_frame, text="", font=(_FONT, 11))
        self.summary_label.pack(side="left", padx=10)

    # ----------------------------------------------------------------- Load

    def _refresh(self):
        t = self.mw.t
        if not self.mw.photo_db:
            self.status_label.configure(text=t["persons_no_project"])
            return
        self.status_label.configure(text="Loading...")
        threading.Thread(target=self._load_clusters, daemon=True).start()

    def _load_clusters(self):
        try:
            photo_ids = self.mw.photo_db.get_all_cluster_ids()
            video_ids = (self.mw.video_db.get_all_cluster_ids()
                         if self.mw.video_db else [])
            all_ids = sorted(set(photo_ids + video_ids))

            persons_by_cluster: Dict[int, str] = {}
            for db in [self.mw.photo_db, self.mw.video_db]:
                if db is None:
                    continue
                for p in db.get_all_persons():
                    persons_by_cluster[p["cluster_id"]] = p["name"]

            cluster_data = []
            for cid in all_ids:
                thumb_paths = self.mw.photo_db.get_cluster_thumbnails(cid)
                if not thumb_paths and self.mw.video_db:
                    thumb_paths = self.mw.video_db.get_cluster_thumbnails(cid)
                count = (self.mw.photo_db.get_cluster_photo_count(cid)
                         + (self.mw.video_db.get_cluster_photo_count(cid)
                            if self.mw.video_db else 0))
                name = persons_by_cluster.get(cid, "")
                cluster_data.append((cid, thumb_paths, count, name))

            self.parent.after(0, lambda: self._render_grid(cluster_data))
        except Exception as e:
            _logger.exception("Load clusters failed")
            self.parent.after(
                0, lambda: self.status_label.configure(text=f"Error: {e}"))

    # --------------------------------------------------------------- Render

    def _render_grid(self, cluster_data: list):
        t = self.mw.t
        for card in self._cards:
            card.frame.destroy()
        self._cards.clear()

        if not cluster_data:
            ctk.CTkLabel(self.scroll, text=t["persons_no_clusters"],
                         font=(_FONT, 12),
                         text_color="#909090").grid(
                             row=0, column=0, padx=20, pady=20)
            self.status_label.configure(text="")
            return

        for col in range(GRID_COLS):
            self.scroll.columnconfigure(col, weight=1)

        for idx, (cid, thumb_paths, count, name) in enumerate(cluster_data):
            row, col = divmod(idx, GRID_COLS)
            collage = _build_collage(thumb_paths)
            card = _ClusterCard(
                self.scroll, cid, collage, count, name, t,
                row=row, col=col, thumb_paths=thumb_paths)
            self._cards.append(card)

        named = sum(1 for c in self._cards if c.get_name().strip())
        self.status_label.configure(text="")
        self._update_summary(named)

    def _update_summary(self, named: int):
        t = self.mw.t
        total = len(self._cards)
        self.summary_label.configure(
            text=f"{t['persons_named_label']}  {named} / {total}")

    # --------------------------------------------------------------- Save

    def _save_all(self):
        if not self.mw.photo_db:
            return
        for card in self._cards:
            name = card.get_name().strip()
            cid  = card.cluster_id
            for db in [self.mw.photo_db, self.mw.video_db]:
                if db is None:
                    continue
                if name:
                    db.upsert_person(cid, name)
                else:
                    db.delete_person(cid)
        for db in [self.mw.photo_db, self.mw.video_db]:
            if db:
                db.flush_to_disk()
        named = sum(1 for c in self._cards if c.get_name().strip())
        self._update_summary(named)
        self.status_label.configure(text=self.mw.t["persons_save_ok"])

    # -------------------------------------------------------- Gen Thumbnails

    def _generate_thumbnails(self):
        if not self.mw.photo_db:
            self.status_label.configure(text="Kein Projekt geladen.")
            return
        ai = self.mw.ai
        if not getattr(ai, "_loaded", False) or ai.face_app is None:
            self.status_label.configure(text="AI-Modelle nicht geladen (erst Indexieren starten).")
            return
        self.btn_gen.configure(state="disabled", text="Generating...")
        self.status_label.configure(text="Generating face thumbnails...")
        threading.Thread(target=self._run_generate_thumbnails, daemon=True).start()

    def _run_generate_thumbnails(self):
        import cv2
        try:
            ref_base = self.mw.get_ref_base()
            proj_dir = self.mw.get_project_dir()
            if not proj_dir:
                raise RuntimeError("Kein Projektverzeichnis.")
            thumb_dir = proj_dir / "face_thumbs"
            thumb_dir.mkdir(exist_ok=True)

            photo_ids = self.mw.photo_db.get_all_cluster_ids()
            video_ids = (self.mw.video_db.get_all_cluster_ids()
                         if self.mw.video_db else [])
            all_ids = sorted(set(photo_ids + video_ids))

            # cluster_id -> max 5 rel_paths (aus photo_db + video_db)
            from collections import defaultdict
            cluster_files: dict = defaultdict(list)
            for db in [self.mw.photo_db, self.mw.video_db]:
                if db is None:
                    continue
                for cid in db.get_all_cluster_ids():
                    existing = cluster_files[cid]
                    if len(existing) >= 5:
                        continue
                    needed = 5 - len(existing)
                    paths = db.get_photos_by_cluster(cid)[:needed]
                    existing.extend(paths)

            CROP_SIZE = 120
            done = 0
            total = len(cluster_files)

            def _candidates(rel):
                """Gibt moegliche absolute Pfade ohne exists()-Check zurueck."""
                if not rel:
                    return []
                p = Path(rel)
                if p.is_absolute():
                    return [str(p)]
                candidates = []
                if ref_base:
                    candidates.append(str(ref_base / rel))
                    candidates.append(str(ref_base.parent / rel))
                return candidates

            n_saved_total = 0
            n_no_img = 0
            n_no_face = 0
            n_error = 0

            for cid, rel_paths in cluster_files.items():
                saved = []
                for idx, rel in enumerate(rel_paths):
                    tried = _candidates(rel)
                    if not tried:
                        _logger.warning("GenThumb: no candidates for rel=%r", rel)
                        continue
                    try:
                        img_bgr = None
                        for candidate in tried:
                            try:
                                # PIL statt cv2 wegen Unicode-Pfad-Bug auf Windows
                                pil = Image.open(candidate).convert("RGB")
                                import numpy as np
                                img_bgr = cv2.cvtColor(np.array(pil), cv2.COLOR_RGB2BGR)
                                break
                            except Exception:
                                pass
                        if img_bgr is None:
                            n_no_img += 1
                            _logger.warning("GenThumb: load failed for %r", tried)
                            continue
                        faces = self.mw.ai.face_app.get(img_bgr)
                        if not faces:
                            n_no_face += 1
                            continue
                        face = max(faces,
                                   key=lambda f: (f.bbox[2]-f.bbox[0])*(f.bbox[3]-f.bbox[1]))
                        x1,y1,x2,y2 = [int(v) for v in face.bbox]
                        pad = int(max(x2-x1, y2-y1) * 0.2)
                        h, w = img_bgr.shape[:2]
                        x1 = max(0, x1-pad); y1 = max(0, y1-pad)
                        x2 = min(w, x2+pad); y2 = min(h, y2+pad)
                        crop = img_bgr[y1:y2, x1:x2]
                        crop = cv2.resize(crop, (CROP_SIZE, CROP_SIZE),
                                          interpolation=cv2.INTER_LANCZOS4)
                        out = thumb_dir / f"cluster_{cid}_{idx}.jpg"
                        cv2.imwrite(str(out), crop, [cv2.IMWRITE_JPEG_QUALITY, 85])
                        saved.append(str(out))
                        n_saved_total += 1
                    except Exception as e:
                        n_error += 1
                        _logger.warning("GenThumb crop error (%r): %s", rel, e)

                if saved:
                    self.mw.photo_db.save_cluster_thumbnails(cid, saved)
                    if self.mw.video_db:
                        self.mw.video_db.save_cluster_thumbnails(cid, saved)
                done += 1
                self.parent.after(0, lambda d=done, t=total: self.status_label.configure(
                    text=f"Generating... {d}/{t} clusters"))

            _logger.info("GenThumb done: saved=%d no_img=%d no_face=%d errors=%d",
                         n_saved_total, n_no_img, n_no_face, n_error)

            for db in [self.mw.photo_db, self.mw.video_db]:
                if db:
                    db.flush_to_disk()

            self.parent.after(0, self._on_generate_done)

        except Exception as e:
            _logger.exception("Generate thumbnails failed")
            self.parent.after(0, lambda: self.status_label.configure(
                text=f"Fehler: {e}"))
            self.parent.after(0, lambda: self.btn_gen.configure(
                state="normal", text="Generate Thumbnails"))

    def _on_generate_done(self):
        self.btn_gen.configure(state="normal", text="Generate Thumbnails")
        self.status_label.configure(text="Thumbnails generiert.")
        # Grid neu laden
        self._refresh()

    # ---------------------------------------------------------------- Lang

    def apply_lang(self, t: dict):
        self.hint_label.configure(text=t["persons_hint"])
        self.btn_refresh.configure(text=t["persons_btn_refresh"])
        self.btn_save.configure(text=t["persons_btn_save"])
        for card in self._cards:
            card.apply_lang(t)


# ================================================================ ClusterCard

class _ClusterCard:

    def __init__(self, parent, cluster_id: int,
                 collage: Optional[ctk.CTkImage],
                 photo_count: int, name: str, t: dict,
                 row: int, col: int,
                 thumb_paths: Optional[List[str]] = None):
        self.cluster_id = cluster_id
        self._t = t
        self._thumb_paths = thumb_paths or []

        self.frame = ctk.CTkFrame(parent, width=CARD_WIDTH, corner_radius=8)
        self.frame.grid(row=row, column=col, padx=8, pady=8, sticky="nsew")
        self.frame.grid_propagate(False)
        self.frame.configure(width=CARD_WIDTH, height=230)

        if collage:
            self.img_label = ctk.CTkLabel(self.frame, image=collage, text="",
                                          cursor="hand2")
            self.img_label.bind("<Button-1>", lambda e: self._open_preview())
        else:
            self.img_label = ctk.CTkLabel(
                self.frame, text="?",
                font=(_FONT, 40),
                text_color="#606070",
                fg_color=PLACEHOLDER_COLOR,
                width=COLLAGE_SIZE[0], height=COLLAGE_SIZE[1])
        self.img_label.pack(pady=(10, 4))

        self.info_label = ctk.CTkLabel(
            self.frame,
            text=(f"{t['persons_cluster_label']} {cluster_id}"
                  f"  .  {photo_count} {t['persons_photos_label']}"),
            font=(_FONT, 10), text_color="#909090")
        self.info_label.pack()

        self._name_var = ctk.StringVar(value=name)
        self.name_entry = ctk.CTkEntry(
            self.frame, textvariable=self._name_var,
            placeholder_text="Name...",
            width=CARD_WIDTH - 20, font=(_FONT, 12))
        self.name_entry.pack(pady=(6, 10))

    def get_name(self) -> str:
        return self._name_var.get()

    def apply_lang(self, t: dict):
        self._t = t

    def _open_preview(self):
        if not self._thumb_paths:
            return
        PREVIEW_SIZE = 150
        win = ctk.CTkToplevel(self.frame)
        win.title(f"Cluster {self.cluster_id}")
        win.resizable(False, False)
        win.grab_set()

        frame = ctk.CTkFrame(win)
        frame.pack(padx=12, pady=12)

        ctk_imgs = []
        for i, p in enumerate(self._thumb_paths):
            try:
                img = Image.open(p).convert("RGB")
                iw, ih = img.size
                side = min(iw, ih)
                img = img.crop(((iw - side) // 2, (ih - side) // 2,
                                 (iw + side) // 2, (ih + side) // 2))
                img = img.resize((PREVIEW_SIZE, PREVIEW_SIZE), Image.LANCZOS)
                ctkimg = ctk.CTkImage(light_image=img, dark_image=img,
                                      size=(PREVIEW_SIZE, PREVIEW_SIZE))
                ctk_imgs.append(ctkimg)
                lbl = ctk.CTkLabel(frame, image=ctkimg, text="")
            except Exception:
                lbl = ctk.CTkLabel(frame, text="?", width=PREVIEW_SIZE,
                                   height=PREVIEW_SIZE)
            lbl.grid(row=0, column=i, padx=6, pady=6)

        win._ctk_imgs = ctk_imgs


# ============================================================= Collage helper

def _build_collage(paths: List[str]) -> Optional[ctk.CTkImage]:
    imgs = []
    for p in paths:
        try:
            img = Image.open(p).convert("RGBA")
            imgs.append(img)
        except Exception as exc:
            _logger.debug("Collage load failed (%s): %s", p, exc)

    if not imgs:
        return None

    n = len(imgs)
    cw, ch = COLLAGE_SIZE
    canvas = Image.new("RGBA", (cw, ch), (30, 30, 46, 255))
    positions = _collage_positions(n, cw, ch)

    for img, (x, y, w, h) in zip(imgs, positions):
        iw, ih = img.size
        side = min(iw, ih)
        img = img.crop(((iw - side) // 2, (ih - side) // 2,
                         (iw + side) // 2, (ih + side) // 2))
        img = img.resize((w, h), Image.LANCZOS)
        mask = Image.new("L", (w, h), 0)
        ImageDraw.Draw(mask).rounded_rectangle(
            (0, 0, w - 1, h - 1), radius=8, fill=255)
        img.putalpha(mask)
        canvas.paste(img, (x, y), img)

    return ctk.CTkImage(light_image=canvas, dark_image=canvas,
                        size=COLLAGE_SIZE)


def _collage_positions(n: int, cw: int, ch: int) -> List:
    gap = 4
    if n == 1:
        return [(0, 0, cw, ch)]
    if n == 2:
        w = (cw - gap) // 2
        return [(0, 0, w, ch), (cw - w, 0, w, ch)]
    if n == 3:
        w2 = (cw - gap) // 2
        h2 = (ch - gap) // 2
        return [
            (0,              0,       w2, h2),
            (cw - w2,        0,       w2, h2),
            ((cw - w2) // 2, ch - h2, w2, h2),
        ]
    if n == 4:
        w2 = (cw - gap) // 2
        h2 = (ch - gap) // 2
        return [
            (0,       0,       w2, h2),
            (cw - w2, 0,       w2, h2),
            (0,       ch - h2, w2, h2),
            (cw - w2, ch - h2, w2, h2),
        ]
    w2 = (cw - gap) // 2
    h2 = (ch - gap) // 2
    w3 = (cw - 2 * gap) // 3
    return [
        (0,              0,       w2, h2),
        (cw - w2,        0,       w2, h2),
        (0,              ch - h2, w3, h2),
        ((cw - w3) // 2, ch - h2, w3, h2),
        (cw - w3,        ch - h2, w3, h2),
    ]
