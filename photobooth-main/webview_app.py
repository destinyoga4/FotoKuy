"""
FotoSkuy Desktop — PyWebView (HTML/CSS/JS) + Python Backend Server.

Menggunakan engine eksisting secara penuh tanpa mengubah logika inti:
- camera_engine.PhotoBoothEngine & list_available_cameras
- filter_engine.apply_filter / FILTER_NAMES
- meme_manager.MemeManager
- upscale_engine.AIUpscaler
- upload_manager.UploadManager + naming.build_paths
- print_manager (list_printers, get_default_printer, print_image)
- Play Together diluncurkan lewat `app.py --together-template <folder>`
  sehingga modul `together` tetap utuh 100%.
"""

from __future__ import annotations

import base64
import ctypes
from datetime import datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import logging
from logging.handlers import RotatingFileHandler
import mimetypes
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.parse
import webbrowser

import cv2
import numpy as np
from PIL import Image

from camera_engine import (
    PhotoBoothEngine,
    get_group_guide_box,
    list_available_cameras,
)
from filter_engine import FILTER_COUNT, FILTER_NAMES, apply_filter, get_filter_name
from meme_manager import MemeManager
from naming import build_paths, new_sid, slug
from print_manager import PrintError, get_default_printer, list_printers, print_image
from upscale_engine import AIUpscaler
from upload_manager import UploadManager

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DESKTOP_UI_DIR = os.path.join(BASE_DIR, "desktop_ui")
ASSETS_DIR = os.path.join(BASE_DIR, "assets")
TEMPLATES_DIR = os.path.join(ASSETS_DIR, "templates")
STICKERS_DIR = os.path.join(ASSETS_DIR, "stickers")
FONTS_DIR = os.path.join(ASSETS_DIR, "fonts")
RIWAYAT_DIR = os.path.join(BASE_DIR, "riwayat")
ICON_ICO_PATH = os.path.join(ASSETS_DIR, "fotoskuy_icon.ico")
ICON_PNG_PATH = os.path.join(ASSETS_DIR, "fotoskuy_icon.png")

os.makedirs(RIWAYAT_DIR, exist_ok=True)


# ══════════════════════════════════════════════════════════════════
# Helpers
# ══════════════════════════════════════════════════════════════════


def _safe_join(root_dir: str, relative_path: str) -> str | None:
    """Resolve a URL relative path safely inside root_dir."""
    clean = urllib.parse.unquote(relative_path or "").lstrip("/\\")
    if not clean or ".." in clean.replace("\\", "/").split("/"):
        return None
    root_real = os.path.realpath(root_dir)
    target = os.path.realpath(os.path.join(root_real, clean))
    if target == root_real or target.startswith(root_real + os.sep):
        return target
    return None


def _categorize_template(folder_id: str, cfg: dict) -> list[str]:
    """Derive clean filter categories for template search pills."""
    raw_cats = cfg.get("categories")
    if isinstance(raw_cats, list) and raw_cats:
        return [str(c) for c in raw_cats]

    name_l = f"{folder_id} {cfg.get('name', '')}".lower()
    w = int(cfg.get("width", 600) or 600)
    h = int(cfg.get("height", 1500) or 1500)
    slots = len(cfg.get("layout", [])) or int(cfg.get("photo_count", 1) or 1)
    ratio = h / max(1, w)

    cats: list[str] = []

    if ratio >= 1.9 or "strip" in name_l or (slots >= 3 and w <= 800 and h >= 1400):
        cats.append("Frame Strip")

    y2k_keys = (
        "about", "comic", "robot", "petir", "shadow", "api", "air", "angin",
        "es", "tanah", "halloween", "sarmintong", "game", "cyber", "retro", "y2k",
    )
    if any(k in name_l for k in y2k_keys):
        cats.append("Y2K")

    aesthetic_keys = (
        "candy", "daun", "healink", "laper", "cute", "pink", "pastel",
        "flower", "bloom", "ocean", "sea", "sky", "aesthetic", "air",
    )
    if any(k in name_l for k in aesthetic_keys):
        cats.append("Aesthetic")

    minimal_keys = (
        "classic", "modern", "netral", "wide", "minimal", "clean", "grid",
        "template-baru", "about",
    )
    if any(k in name_l for k in minimal_keys) or not cats:
        cats.append("Minimalis")

    return list(dict.fromkeys(cats))


def _encode_bgr_jpeg(frame_bgr: np.ndarray, quality: int = 82, max_width: int = 1280) -> bytes | None:
    if frame_bgr is None or frame_bgr.size == 0:
        return None
    h, w = frame_bgr.shape[:2]
    if w > max_width:
        scale = max_width / float(w)
        frame_bgr = cv2.resize(
            frame_bgr,
            (max_width, max(1, int(round(h * scale)))),
            interpolation=cv2.INTER_AREA,
        )
    ok, buf = cv2.imencode(".jpg", frame_bgr, [int(cv2.IMWRITE_JPEG_QUALITY), quality])
    if not ok:
        return None
    return buf.tobytes()


def _make_standby_jpeg(message: str = "Menghubungkan kamera...") -> bytes:
    canvas = np.zeros((540, 960, 3), dtype=np.uint8)
    # Deep studio navy gradient (#07102B -> #0B1B59)
    y_grad = np.linspace(0.0, 1.0, 540, dtype=np.float32)[:, None]
    canvas[:, :, 0] = np.clip(43 + y_grad * 46, 0, 255).astype(np.uint8)  # B
    canvas[:, :, 1] = np.clip(16 + y_grad * 12, 0, 255).astype(np.uint8)  # G
    canvas[:, :, 2] = np.clip(7 + y_grad * 5, 0, 255).astype(np.uint8)    # R

    # Subtle camera circle
    cx, cy = 480, 235
    cv2.circle(canvas, (cx, cy), 56, (180, 110, 45), 2, cv2.LINE_AA)
    cv2.circle(canvas, (cx, cy), 24, (240, 190, 95), 2, cv2.LINE_AA)

    font = cv2.FONT_HERSHEY_SIMPLEX
    (tw, _), _ = cv2.getTextSize(message, font, 0.72, 2)
    cv2.putText(
        canvas,
        message,
        ((960 - tw) // 2, 345),
        font,
        0.72,
        (235, 240, 250),
        2,
        cv2.LINE_AA,
    )
    ok, buf = cv2.imencode(".jpg", canvas, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
    return buf.tobytes() if ok else b""


def _riwayat_url(filepath: str | None, version: int = 1) -> str | None:
    if not filepath:
        return None
    abs_file = os.path.abspath(filepath)
    abs_root = os.path.abspath(RIWAYAT_DIR)
    try:
        rel = os.path.relpath(abs_file, abs_root)
    except ValueError:
        return None
    if rel.startswith(".."):
        return None
    rel_url = "/".join(urllib.parse.quote(p) for p in rel.replace("\\", "/").split("/"))
    return f"/riwayat/{rel_url}?v={version}"


def _decode_data_url_image(data_url: str) -> Image.Image:
    if not data_url or "," not in data_url:
        raise ValueError("Data gambar tidak valid.")
    _, b64_part = data_url.split(",", 1)
    raw = base64.b64decode(b64_part)
    img = Image.open(io.BytesIO(raw))
    img.load()
    return img


# ══════════════════════════════════════════════════════════════════
# PhotoboothBackend (Thread-Safe State + Live Cam + Session Engine)
# ══════════════════════════════════════════════════════════════════


class PhotoboothBackend:
    def __init__(self):
        self._lock = threading.RLock()
        self._frame_cond = threading.Condition()
        self._shutdown_event = threading.Event()
        self._stream_gen: int = 1
        self._last_engine_stream_ts: float = 0.0
        self._latest_jpeg: bytes = _make_standby_jpeg("Siap memulai live preview")
        self._frame_seq: int = 1

        # Live camera state
        self._camera_index: int = 0
        self._cameras_cache: list[int] | None = None
        self._camera_probe_running: bool = False
        self._live_running: bool = False
        self._live_stop_event = threading.Event()
        self._live_thread: threading.Thread | None = None
        self._camera_status: str = "idle"  # idle | connecting | live | unavailable
        self._camera_error: str = ""

        # Filter & live face sticker state
        self._filter_idx: int = 0
        self._meme_manager = MemeManager()

        # Active photo session state
        self._phase: str = "idle"  # idle | capturing | upscale | processing | preview | retaking
        self._status_text: str = "Siap"
        self._error_text: str = ""
        self._owner_name: str = ""
        self._selected_template: dict | None = None
        self._selected_scale: int = 1
        self._timer_seconds: int = 6
        self._challenge_mode: bool = False
        self._session_cancel = threading.Event()
        self._engine: PhotoBoothEngine | None = None
        self._raw_photos_bgr: list[np.ndarray] = []
        self._raw_photo_urls: list[str] = []
        self._composite_path: str | None = None
        self._gif_path: str | None = None
        self._asset_version: int = 1

        # Shared upload / QR cache
        self._session_sid: str | None = None
        self._session_now: datetime | None = None
        self._upload_cache: dict | None = None
        self._upload_lock = threading.Lock()
        self._upscaler = AIUpscaler()
        self._together_proc: subprocess.Popen | None = None

        # Pre-probe cameras asynchronously at startup so UI opens instantaneously
        self._start_camera_probe_async()

    # ── Frame publishing ───────────────────────────────────────

    def _publish_jpeg(self, jpeg_bytes: bytes | None):
        if not jpeg_bytes:
            return
        with self._frame_cond:
            self._latest_jpeg = jpeg_bytes
            self._frame_seq += 1
            self._frame_cond.notify_all()

    def _on_engine_frame(self, frame_bgr: np.ndarray):
        # Batasi laju encoding stream ke ~30 FPS agar loop capture/countdown tetap responsif
        now = time.monotonic()
        if now - self._last_engine_stream_ts < 0.030:
            return
        self._last_engine_stream_ts = now
        jpeg = _encode_bgr_jpeg(frame_bgr, quality=76, max_width=960)
        if jpeg:
            self._publish_jpeg(jpeg)

    def get_frame_wait(self, last_seq: int, expected_gen: int, timeout: float = 0.8) -> tuple[int, bytes, bool]:
        with self._frame_cond:
            if self._shutdown_event.is_set() or self._stream_gen != expected_gen:
                return self._frame_seq, b"", False
            if self._frame_seq == last_seq:
                self._frame_cond.wait(timeout=timeout)
            alive = (not self._shutdown_event.is_set()) and (self._stream_gen == expected_gen)
            return self._frame_seq, self._latest_jpeg, alive

    def current_stream_gen(self) -> int:
        with self._frame_cond:
            return self._stream_gen

    def _bump_stream_gen(self):
        with self._frame_cond:
            self._stream_gen += 1
            self._frame_cond.notify_all()

    # ── Camera discovery ───────────────────────────────────────

    @staticmethod
    def _parse_cameras(raw_list) -> list[dict]:
        parsed: list[dict] = []
        seen: set[int] = set()
        for item in raw_list or []:
            if isinstance(item, int):
                idx, label = item, f"Camera {item}"
            else:
                text = str(item).strip()
                m = re.search(r"(\d+)", text)
                idx = int(m.group(1)) if m else len(parsed)
                label = text or f"Camera {idx}"
            if idx not in seen:
                seen.add(idx)
                parsed.append({"index": idx, "label": label})
        return parsed or [{"index": 0, "label": "Camera 0"}]

    def _start_camera_probe_async(self):
        with self._lock:
            if self._camera_probe_running:
                return
            self._camera_probe_running = True

        def _worker():
            try:
                cams = self._parse_cameras(list_available_cameras(max_tests=5))
            except Exception:
                logging.exception("Gagal memindai kamera")
                cams = [{"index": 0, "label": "Camera 0"}]
            should_restart = False
            new_idx = None
            with self._lock:
                self._cameras_cache = cams
                valid_ids = [c["index"] for c in cams]
                if self._camera_index not in valid_ids:
                    self._camera_index = valid_ids[0]
                    new_idx = valid_ids[0]
                    if self._phase == "idle" and self._camera_status in ("connecting", "unavailable"):
                        should_restart = True
                self._camera_probe_running = False
            if should_restart and new_idx is not None:
                self.start_live_camera(new_idx)

        threading.Thread(target=_worker, daemon=True).start()

    def get_cameras(self, refresh: bool = False) -> dict:
        if refresh or self._cameras_cache is None:
            if refresh:
                try:
                    cams = self._parse_cameras(list_available_cameras(max_tests=5))
                except Exception:
                    cams = [{"index": 0, "label": "Camera 0"}]
                with self._lock:
                    self._cameras_cache = cams
                    valid_ids = [c["index"] for c in cams]
                    if self._camera_index not in valid_ids:
                        self._camera_index = valid_ids[0]
            else:
                self._start_camera_probe_async()
        with self._lock:
            cams = list(self._cameras_cache or [{"index": 0, "label": "Camera 0"}])
            return {
                "cameras": cams,
                "selected": int(self._camera_index),
                "probing": self._camera_probe_running,
            }

    # ── Live camera preview loop ───────────────────────────────

    def _detach_live_thread_locked(self) -> threading.Thread | None:
        """Signal live thread to stop without blocking while holding self._lock."""
        self._live_running = False
        self._live_stop_event.set()
        thread = self._live_thread
        self._live_thread = None
        self._camera_status = "idle"
        return thread

    @staticmethod
    def _join_thread_outside_lock(thread: threading.Thread | None, timeout: float = 1.5):
        if thread and thread.is_alive() and thread is not threading.current_thread():
            thread.join(timeout=timeout)

    def start_live_camera(self, camera_index: int | None = None) -> dict:
        old_thread = None
        with self._lock:
            if self._phase in ("capturing", "retaking"):
                return self.get_state()
            if camera_index is not None:
                try:
                    camera_index = int(camera_index)
                except (TypeError, ValueError):
                    camera_index = self._camera_index
                if camera_index != self._camera_index and self._live_running:
                    self._camera_index = camera_index
                    old_thread = self._detach_live_thread_locked()
                else:
                    self._camera_index = camera_index

            if old_thread is None and self._live_running and self._live_thread and self._live_thread.is_alive():
                return self.get_state()

        # Tunggu thread kamera lama selesai DI LUAR lock agar API tidak freeze
        self._join_thread_outside_lock(old_thread, timeout=1.5)

        with self._lock:
            if self._phase in ("capturing", "retaking"):
                return self.get_state()
            if self._live_running and self._live_thread and self._live_thread.is_alive():
                return self.get_state()
            self._live_stop_event.clear()
            self._live_running = True
            self._camera_status = "connecting"
            self._camera_error = ""
            cam_idx = self._camera_index
            self._publish_jpeg(_make_standby_jpeg(f"Membuka Camera {cam_idx}..."))
            self._live_thread = threading.Thread(
                target=self._live_loop,
                args=(cam_idx,),
                daemon=True,
            )
            self._live_thread.start()
            return self.get_state()

    def stop_live_camera(self) -> dict:
        with self._lock:
            old_thread = self._detach_live_thread_locked()
        self._join_thread_outside_lock(old_thread, timeout=1.5)
        self._publish_jpeg(_make_standby_jpeg("Kamera dijeda"))
        self._bump_stream_gen()
        return self.get_state()

    def _live_loop(self, cam_idx: int):
        cap = None
        try:
            cap = cv2.VideoCapture(cam_idx, cv2.CAP_DSHOW)
            if not cap.isOpened():
                cap.release()
                cap = cv2.VideoCapture(cam_idx)
            if not cap.isOpened():
                with self._lock:
                    self._camera_status = "unavailable"
                    self._camera_error = f"Camera {cam_idx} tidak dapat dibuka. Periksa koneksi webcam."
                    self._live_running = False
                self._publish_jpeg(_make_standby_jpeg(f"Camera {cam_idx} tidak terdeteksi"))
                return

            cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)

            with self._lock:
                self._camera_status = "live"
                self._camera_error = ""

            failed_reads = 0
            while not self._live_stop_event.is_set():
                t_start = time.monotonic()
                ok, frame = cap.read()
                if not ok or frame is None or frame.size == 0:
                    failed_reads += 1
                    if failed_reads > 40:
                        with self._lock:
                            self._camera_status = "unavailable"
                            self._camera_error = "Koneksi kamera terputus."
                        self._publish_jpeg(_make_standby_jpeg("Koneksi kamera terputus"))
                        break
                    time.sleep(0.03)
                    continue

                failed_reads = 0
                frame = cv2.flip(frame, 1)

                # Downscale live preview ke maks 854px sebelum filter/sticker agar
                # bilateralFilter (Beauty), CLAHE (Vivid), & Haar cascade tetap 30 FPS ringan
                fh, fw = frame.shape[:2]
                if fw > 854:
                    sc = 854.0 / float(fw)
                    frame = cv2.resize(
                        frame,
                        (854, max(1, int(round(fh * sc)))),
                        interpolation=cv2.INTER_AREA,
                    )

                with self._lock:
                    fidx = self._filter_idx
                    meme_on = self._meme_manager.meme_mode
                if meme_on:
                    frame = self._meme_manager.apply_meme(frame)
                frame = apply_filter(frame, fidx)

                jpeg = _encode_bgr_jpeg(frame, quality=78, max_width=854)
                if jpeg:
                    self._publish_jpeg(jpeg)

                elapsed = time.monotonic() - t_start
                sleep_s = max(0.005, 0.033 - elapsed)
                self._live_stop_event.wait(sleep_s)
        except Exception as exc:
            logging.exception("Live camera loop error")
            with self._lock:
                self._camera_status = "unavailable"
                self._camera_error = str(exc)
            self._publish_jpeg(_make_standby_jpeg("Kamera mengalami kendala"))
        finally:
            if cap is not None:
                try:
                    cap.release()
                except Exception:
                    pass
            with self._lock:
                if self._live_thread is threading.current_thread():
                    self._live_running = False

    # ── Filters & live hotkeys ─────────────────────────────────

    def set_filter(self, filter_idx: int) -> dict:
        idx = int(filter_idx) % FILTER_COUNT
        with self._lock:
            self._filter_idx = idx
            if self._engine is not None and self._phase in ("capturing", "retaking"):
                self._engine.filter_idx = idx
        return {
            "filter_idx": idx,
            "filter_name": get_filter_name(idx),
            "filters": [{"index": i, "name": n} for i, n in enumerate(FILTER_NAMES)],
        }

    def handle_session_key(self, key: str) -> dict:
        k = (key or "").strip().lower()
        with self._lock:
            engine = self._engine if self._phase in ("capturing", "retaking") else None
            if k == "f":
                new_idx = (self._filter_idx + 1) % FILTER_COUNT
                self._filter_idx = new_idx
                if engine is not None:
                    engine.filter_idx = new_idx
                return {"action": "filter", "filter_idx": new_idx, "filter_name": get_filter_name(new_idx)}
            if k == "m":
                mgr = engine.meme_manager if engine is not None else self._meme_manager
                enabled = mgr.toggle_mode()
                self._meme_manager.meme_mode = enabled
                return {"action": "meme_toggle", "meme_mode": enabled}
            if k == "s":
                mgr = engine.meme_manager if engine is not None else self._meme_manager
                if not mgr.meme_mode:
                    mgr.toggle_mode()
                    self._meme_manager.meme_mode = True
                mgr.cycle_sticker()
                return {"action": "meme_cycle", "meme_mode": mgr.meme_mode}
        return {"action": "noop"}

    # ── Templates ──────────────────────────────────────────────

    def list_templates(self) -> list[dict]:
        templates: list[dict] = []
        if not os.path.isdir(TEMPLATES_DIR):
            return templates

        for folder in sorted(os.listdir(TEMPLATES_DIR)):
            folder_path = os.path.join(TEMPLATES_DIR, folder)
            if not os.path.isdir(folder_path):
                continue
            cfg_path = os.path.join(folder_path, "config.json")
            if not os.path.isfile(cfg_path):
                continue
            try:
                with open(cfg_path, "r", encoding="utf-8") as fh:
                    cfg = json.load(fh)
            except Exception:
                logging.warning("Gagal membaca config template: %s", cfg_path)
                continue

            overlay_rel = cfg.get("overlay_path", "overlay.png")
            thumb_rel = cfg.get("thumbnail_path", "thumbnail.png")
            overlay_full = os.path.join(folder_path, overlay_rel)
            thumb_full = os.path.join(folder_path, thumb_rel)
            if not os.path.isfile(thumb_full):
                thumb_full = overlay_full
            if not os.path.isfile(overlay_full):
                continue

            layout = cfg.get("layout", [])
            photo_count = int(cfg.get("photo_count") or len(layout) or 1)
            q_folder = urllib.parse.quote(folder)
            q_overlay = urllib.parse.quote(os.path.basename(overlay_full))
            q_thumb = urllib.parse.quote(os.path.basename(thumb_full))

            templates.append({
                "id": folder,
                "folder_path": folder_path,
                "name": cfg.get("name") or folder.replace("_", " ").replace("-", " ").title(),
                "width": int(cfg.get("width", 600)),
                "height": int(cfg.get("height", 1500)),
                "photo_count": photo_count,
                "layout": layout,
                "overlay_path": overlay_rel,
                "overlay_full_path": overlay_full,
                "thumbnail_url": f"/assets/templates/{q_folder}/{q_thumb}",
                "overlay_url": f"/assets/templates/{q_folder}/{q_overlay}",
                "categories": _categorize_template(folder, cfg),
            })
        return templates

    def get_template_by_id(self, template_id: str) -> dict | None:
        for tpl in self.list_templates():
            if tpl["id"] == template_id:
                return tpl
        return None

    def create_template(self, payload: dict) -> dict:
        name = str(payload.get("name", "")).strip()
        if not name:
            raise ValueError("Nama template tidak boleh kosong.")
        width = max(300, min(3600, int(payload.get("width", 1080))))
        height = max(300, min(4800, int(payload.get("height", 1920))))
        slots = payload.get("slots") or []
        if not isinstance(slots, list) or len(slots) < 1:
            raise ValueError("Tambahkan minimal 1 slot foto pada template.")
        bg_data = payload.get("background_data", "")
        bg_img = _decode_data_url_image(bg_data).convert("RGBA")
        if bg_img.size != (width, height):
            bg_img = bg_img.resize((width, height), Image.LANCZOS)

        base_slug = slug(name, n=32, fallback="custom-template")
        folder_name = base_slug
        counter = 2
        while os.path.exists(os.path.join(TEMPLATES_DIR, folder_name)):
            folder_name = f"{base_slug}-{counter}"
            counter += 1
        target_dir = os.path.join(TEMPLATES_DIR, folder_name)

        try:
            os.makedirs(target_dir, exist_ok=False)
            overlay_img = bg_img.copy()
            alpha = overlay_img.getchannel("A")
            clean_layout = []
            for s in slots:
                sx = max(0, min(width - 10, int(round(float(s["x"])))))
                sy = max(0, min(height - 10, int(round(float(s["y"])))))
                sw = max(10, min(width - sx, int(round(float(s["width"])))))
                sh = max(10, min(height - sy, int(round(float(s["height"])))))
                alpha.paste(0, (sx, sy, sx + sw, sy + sh))
                clean_layout.append([sx, sy, sw, sh])
            overlay_img.putalpha(alpha)

            overlay_path = os.path.join(target_dir, "overlay.png")
            thumb_path = os.path.join(target_dir, "thumbnail.png")
            config_path = os.path.join(target_dir, "config.json")

            overlay_img.save(overlay_path, format="PNG")
            thumb_img = bg_img.convert("RGB")
            thumb_img.thumbnail((420, 420), Image.LANCZOS)
            thumb_img.save(thumb_path, format="PNG")

            config_data = {
                "name": name,
                "width": width,
                "height": height,
                "overlay_path": "overlay.png",
                "thumbnail_path": "thumbnail.png",
                "photo_count": len(clean_layout),
                "layout": clean_layout,
                "draft": False,
            }
            with open(config_path, "w", encoding="utf-8") as fh:
                json.dump(config_data, fh, indent=2, ensure_ascii=False)

            created = self.get_template_by_id(folder_name)
            return created or {"id": folder_name, "name": name}
        except Exception:
            if os.path.isdir(target_dir):
                shutil.rmtree(target_dir, ignore_errors=True)
            raise

    # ── Stickers ───────────────────────────────────────────────

    def list_stickers(self) -> list[dict]:
        items: list[dict] = []
        if not os.path.isdir(STICKERS_DIR):
            return items
        for fname in sorted(os.listdir(STICKERS_DIR)):
            if not fname.lower().endswith((".png", ".webp")):
                continue
            stem = os.path.splitext(fname)[0]
            label = re.sub(r"^\d+[_-]+", "", stem).replace("_", " ").replace("-", " ").title()
            items.append({
                "id": fname,
                "label": label or stem,
                "url": f"/assets/stickers/{urllib.parse.quote(fname)}",
            })
        return items

    # ── Capture Session ────────────────────────────────────────

    def start_session(self, payload: dict) -> dict:
        template_id = str(payload.get("template_id") or "").strip()
        tpl = self.get_template_by_id(template_id)
        if tpl is None:
            raise ValueError("Template tidak ditemukan. Pilih template terlebih dahulu.")

        try:
            timer_sec = max(2, min(10, int(payload.get("timer_seconds", 6))))
        except (TypeError, ValueError):
            timer_sec = 6
        owner_name = str(payload.get("owner_name", "")).strip()
        challenge_mode = bool(payload.get("challenge_mode", False))
        camera_index = payload.get("camera_index")
        if camera_index is not None:
            try:
                camera_index = int(camera_index)
            except (TypeError, ValueError):
                camera_index = self._camera_index
        else:
            camera_index = self._camera_index

        with self._lock:
            if self._phase in ("capturing", "processing", "retaking"):
                raise RuntimeError("Sesi foto masih berjalan.")
            self._selected_template = tpl
            self._owner_name = owner_name
            self._timer_seconds = timer_sec
            self._challenge_mode = challenge_mode
            self._camera_index = camera_index
            self._phase = "capturing"
            self._status_text = "Menyiapkan kamera untuk sesi foto..."
            self._error_text = ""
            self._session_cancel.clear()
            self._composite_path = None
            self._gif_path = None
            self._raw_photos_bgr = []
            self._raw_photo_urls = []
            self._upload_cache = None
            self._session_sid = new_sid()
            self._session_now = datetime.now()
            fidx = self._filter_idx
            meme_on = self._meme_manager.meme_mode

            # Lepaskan live preview camera sebelum DirectShow dibuka oleh PhotoBoothEngine
            old_thread = self._detach_live_thread_locked()
            self._publish_jpeg(_make_standby_jpeg("Memulai sesi foto..."))

        self._join_thread_outside_lock(old_thread, timeout=1.5)

        threading.Thread(
            target=self._run_capture_worker,
            args=(tpl, camera_index, timer_sec, challenge_mode, fidx, meme_on),
            daemon=True,
        ).start()
        return self.get_state()

    def _run_capture_worker(
        self,
        tpl: dict,
        camera_index: int,
        timer_sec: int,
        challenge_mode: bool,
        filter_idx: int,
        meme_on: bool,
    ):
        try:
            # Beri jeda bagi driver DirectShow Windows untuk benar-benar menutup preview cam
            if self._session_cancel.wait(0.42):
                self._reset_to_idle("Sesi dibatalkan", restart_cam=True)
                return

            engine = PhotoBoothEngine(
                tpl,
                camera_index=camera_index,
                cancel_event=self._session_cancel,
                timer_seconds=timer_sec,
                challenge_mode=challenge_mode,
                frame_callback=self._on_engine_frame,
            )
            engine.filter_idx = filter_idx
            engine.meme_manager.meme_mode = meme_on

            with self._lock:
                self._engine = engine
                self._status_text = f"Sesi foto berlangsung ({tpl['photo_count']} foto)..."

            success = engine.capture()
            with self._lock:
                self._filter_idx = engine.filter_idx

            if not success or self._session_cancel.is_set():
                self._reset_to_idle("Sesi dibatalkan", restart_cam=True)
                return

            with self._lock:
                self._raw_photos_bgr = [img.copy() for img in engine.photos]
                self._asset_version += 1
                v = self._asset_version
                self._raw_photo_urls = [
                    u for p in engine.raw_photo_paths
                    if (u := _riwayat_url(p, v)) is not None
                ]
                self._phase = "upscale"
                self._status_text = "Pilih skala AI Upscale (1x / 2x / 3x)"
        except Exception as exc:
            logging.exception("Sesi foto gagal")
            self._reset_to_idle("Gagal mengambil foto", error=str(exc), restart_cam=True)

    def cancel_session(self) -> dict:
        self._session_cancel.set()
        with self._lock:
            phase = self._phase
            if phase in ("upscale", "preview"):
                self._phase = "idle"
                self._status_text = "Siap"
                self._error_text = ""
                restart = True
            else:
                self._status_text = "Membatalkan sesi..."
                restart = False
        if restart:
            self.start_live_camera()
        return self.get_state()

    def _reset_to_idle(self, status_text: str = "Siap", error: str = "", restart_cam: bool = True):
        with self._lock:
            self._phase = "idle"
            self._status_text = status_text
            self._error_text = error
            self._session_cancel.clear()
        if restart_cam:
            self.start_live_camera()

    # ── AI Upscale & Compose ───────────────────────────────────

    def confirm_upscale(self, scale: int) -> dict:
        scale_int = int(scale)
        if scale_int not in (1, 2, 3):
            raise ValueError("Skala upscale harus 1, 2, atau 3.")

        with self._lock:
            if self._engine is None or not self._raw_photos_bgr:
                raise RuntimeError("Belum ada foto mentah untuk diproses.")
            if self._phase == "processing":
                return self.get_state()
            self._selected_scale = scale_int
            self._phase = "processing"
            self._error_text = ""
            self._status_text = (
                "Menyusun template foto..."
                if scale_int == 1
                else f"Memproses AI Super-Resolution {scale_int}x..."
            )
            engine = self._engine
            raw_copies = [img.copy() for img in self._raw_photos_bgr]

        threading.Thread(
            target=self._run_upscale_worker,
            args=(engine, raw_copies, scale_int),
            daemon=True,
        ).start()
        return self.get_state()

    def _run_upscale_worker(self, engine: PhotoBoothEngine, raw_copies: list[np.ndarray], scale: int):
        try:
            if scale > 1:
                def _progress(done: int, total: int):
                    with self._lock:
                        self._status_text = f"AI Upscale {scale}x: foto {done}/{total}..."

                upscaled = self._upscaler.upscale_batch(raw_copies, scale, progress_callback=_progress)
            else:
                upscaled = raw_copies

            if self._session_cancel.is_set():
                self._reset_to_idle("Sesi dibatalkan", restart_cam=True)
                return

            engine.output_scale = scale
            engine.photos = upscaled
            engine.photo_boxes = [
                get_group_guide_box(img.shape[1], img.shape[0])
                for img in upscaled
            ]

            with self._lock:
                self._status_text = f"Memasukkan foto ({scale}x) ke template & membuat GIF..."

            if scale > 1:
                engine.save_raw_photos(suffix=f"upscale_{scale}x")

            result = engine.process()
            if not result:
                raise RuntimeError("Gagal memproses komposit foto.")
            composite_path, gif_path = result

            with self._lock:
                self._composite_path = composite_path
                self._gif_path = gif_path
                self._asset_version += 1
                self._upload_cache = None
                self._phase = "preview"
                self._status_text = "Foto siap!"
        except Exception as exc:
            logging.exception("Upscale/compose gagal")
            with self._lock:
                self._phase = "upscale"
                self._error_text = str(exc)
                self._status_text = "Upscale gagal — coba lagi atau pilih 1x"

    # ── Single-photo Retake ────────────────────────────────────

    def retake_one(self, photo_index: int) -> dict:
        idx = int(photo_index)
        with self._lock:
            engine = self._engine
            if engine is None or not (0 <= idx < len(engine.photos)):
                raise ValueError("Index foto tidak valid.")
            if self._phase in ("capturing", "processing", "retaking"):
                raise RuntimeError("Sedang memproses sesi.")
            self._phase = "retaking"
            self._error_text = ""
            self._status_text = f"Mengambil ulang Foto {idx + 1}..."
            self._session_cancel.clear()
            scale = self._selected_scale
            old_thread = self._detach_live_thread_locked()
            self._publish_jpeg(_make_standby_jpeg(f"Siapkan pose untuk Foto {idx + 1}..."))

        self._join_thread_outside_lock(old_thread, timeout=1.5)

        threading.Thread(
            target=self._run_retake_worker,
            args=(engine, idx, scale),
            daemon=True,
        ).start()
        return self.get_state()

    def _run_retake_worker(self, engine: PhotoBoothEngine, idx: int, scale: int):
        try:
            time.sleep(0.35)
            candidate = engine.retake_photo(idx)
            if candidate is None or self._session_cancel.is_set():
                with self._lock:
                    self._phase = "preview"
                    self._status_text = "Retake dibatalkan — foto sebelumnya tetap aman"
                return

            with self._lock:
                self._phase = "processing"
                self._status_text = f"Memperbarui Foto {idx + 1} ({scale}x)..."

            new_raw = candidate.photos[idx].copy()
            candidate.output_scale = scale
            if scale > 1:
                up_img = self._upscaler.upscale_image(new_raw, scale)
                candidate.photos[idx] = up_img
                candidate.photo_boxes[idx] = get_group_guide_box(up_img.shape[1], up_img.shape[0])
                candidate.save_raw_photos(suffix=f"upscale_{scale}x")

            result = candidate.process()
            if not result:
                raise RuntimeError("Hasil foto ulang tidak dapat diproses.")
            new_composite, new_gif = result

            with self._lock:
                self._engine = candidate
                if idx < len(self._raw_photos_bgr):
                    self._raw_photos_bgr[idx] = new_raw
                self._composite_path = new_composite
                self._gif_path = new_gif
                self._asset_version += 1
                v = self._asset_version
                self._raw_photo_urls = [
                    u for p in candidate.raw_photo_paths
                    if (u := _riwayat_url(p, v)) is not None
                ]
                self._upload_cache = None
                self._phase = "preview"
                self._status_text = f"Foto {idx + 1} berhasil diperbarui!"
        except Exception as exc:
            logging.exception("Retake satu foto gagal")
            with self._lock:
                self._phase = "preview"
                self._error_text = f"Retake gagal: {exc}"
                self._status_text = "Foto sebelumnya tetap tersedia"

    # ── Sticker / Custom Image Edit Save ───────────────────────

    def save_edited_composite(self, image_data: str) -> dict:
        with self._lock:
            target = self._composite_path
            if not target or not os.path.isfile(target):
                raise RuntimeError("Belum ada hasil foto untuk diedit.")

        img = _decode_data_url_image(image_data)
        if img.mode in ("RGBA", "LA"):
            bg = Image.new("RGB", img.size, (255, 255, 255))
            bg.paste(img, mask=img.split()[-1])
            img = bg
        else:
            img = img.convert("RGB")
        from print_manager import compute_print_dpi

        img.save(target, format="JPEG", quality=95, subsampling=0, dpi=compute_print_dpi(img.size))

        with self._lock:
            self._asset_version += 1
            self._upload_cache = None  # Paksa upload ulang saat klik Download QR
            self._status_text = "Edit stiker berhasil disimpan!"
            return self.get_state()

    # ── Supabase Upload & QR ───────────────────────────────────

    def upload_and_get_qr(self, force: bool = False) -> dict:
        with self._upload_lock:
            with self._lock:
                if not force and self._upload_cache is not None:
                    return dict(self._upload_cache)
                engine = self._engine
                composite_path = self._composite_path
                gif_path = self._gif_path
                owner_name = (self._owner_name or "").strip() or "guest"
                tpl_name = (self._selected_template or {}).get("name", "template")
                if force or not self._session_sid:
                    self._session_sid = new_sid()
                    self._session_now = datetime.now()
                sid = self._session_sid
                now = self._session_now or datetime.now()

            if not composite_path or not os.path.isfile(composite_path):
                raise RuntimeError("File foto final tidak ditemukan.")

            um = engine.upload_manager if engine is not None else UploadManager()
            paths = build_paths(owner_name, "solo", tpl_name, now=now, sid=sid)

            final_ext = os.path.splitext(composite_path)[1] or ".jpg"
            final_remote = paths["file_path"]("final", final_ext)
            final_link = um.upload_file(composite_path, remote_path=final_remote, upsert=True)
            if not final_link:
                raise RuntimeError(
                    um.last_error
                    or "Upload ke Supabase gagal. Periksa koneksi internet & konfigurasi .env."
                )

            gif_remote = None
            if gif_path and os.path.isfile(gif_path):
                gif_ext = os.path.splitext(gif_path)[1] or ".gif"
                gif_remote = paths["file_path"]("gif", gif_ext)
                if not um.upload_file(gif_path, remote_path=gif_remote, upsert=True):
                    gif_remote = None

            raw_files = list(getattr(engine, "raw_photo_paths", None) or []) if engine else []
            uploaded_raws = []
            for idx, rpath in enumerate(raw_files, start=1):
                if os.path.isfile(rpath):
                    rext = os.path.splitext(rpath)[1] or ".jpg"
                    rremote = paths["file_path"](f"raw-{idx}", rext)
                    if um.upload_file(rpath, remote_path=rremote, upsert=True):
                        uploaded_raws.append(rremote)

            session_ok = um.insert_photo_session(
                session_id=paths["sid"],
                owner_name=paths["owner_name"],
                mode=paths["mode"],
                template=paths["template_slug"],
                final_path=final_remote,
                gif_path=gif_remote,
                raw_paths=uploaded_raws,
            )
            landing_url = um.build_landing_url(paths["sid"]) if session_ok else final_link

            qr_path = os.path.join(RIWAYAT_DIR, f"qr_{paths['sid']}.png")
            um.generate_qr(landing_url, output_path=qr_path)
            with open(qr_path, "rb") as fh:
                qr_b64 = "data:image/png;base64," + base64.b64encode(fh.read()).decode("ascii")

            payload = {
                "ok": True,
                "landing_url": landing_url,
                "photo_url": final_link,
                "owner_name": paths["owner_name"],
                "session_id": paths["sid"],
                "qr_data_url": qr_b64,
                "qr_url": _riwayat_url(qr_path, int(time.time())),
                "warning": "" if session_ok else (um.last_error or "Landing page fallback ke foto final."),
            }
            with self._lock:
                self._upload_cache = payload
            return dict(payload)

    # ── Print ──────────────────────────────────────────────────

    def get_printers(self) -> dict:
        try:
            printers = list_printers()
            default_p = get_default_printer()
            return {"printers": printers, "default": default_p or (printers[0] if printers else None)}
        except Exception as exc:
            return {"printers": [], "default": None, "error": str(exc)}

    def print_current(self, printer_name: str | None, copies: int = 1) -> dict:
        with self._lock:
            target = self._composite_path
        if not target or not os.path.isfile(target):
            raise PrintError("Belum ada hasil foto untuk dicetak.")
        return print_image(target, printer_name=printer_name, copies=copies)

    # ── Play Together Bridge ───────────────────────────────────

    def launch_play_together(self, template_id: str, owner_name: str = "") -> dict:
        tpl = self.get_template_by_id(template_id)
        if tpl is None:
            raise ValueError("Template untuk Play Together tidak ditemukan.")
        # Bebaskan webcam agar TogetherRoomPage dapat membuka kamera tanpa konflik
        self.stop_live_camera()
        with self._lock:
            existing = self._together_proc
            if existing is not None and existing.poll() is None:
                return {
                    "ok": True,
                    "template": tpl["name"],
                    "already_open": True,
                }
            cmd = [
                sys.executable,
                os.path.join(BASE_DIR, "app.py"),
                "--together-template",
                tpl["id"],
            ]
            if owner_name.strip():
                cmd.extend(["--owner-name", owner_name.strip()])
            self._together_proc = subprocess.Popen(cmd, cwd=BASE_DIR)
        return {"ok": True, "template": tpl["name"], "already_open": False}

    # ── Snapshot State ─────────────────────────────────────────

    def finish_preview(self, clear_result: bool = False) -> dict:
        with self._lock:
            self._phase = "idle"
            self._status_text = "Siap"
            self._error_text = ""
            self._session_cancel.clear()
            if clear_result:
                self._engine = None
                self._composite_path = None
                self._gif_path = None
                self._raw_photos_bgr = []
                self._raw_photo_urls = []
                self._upload_cache = None
        return self.get_state()

    def get_state(self) -> dict:
        with self._lock:
            v = self._asset_version
            captured_count = len(self._engine.photos) if self._engine is not None else 0
            return {
                "phase": self._phase,
                "status_text": self._status_text,
                "error_text": self._error_text,
                "camera_status": self._camera_status,
                "camera_error": self._camera_error,
                "camera_index": self._camera_index,
                "filter_idx": self._filter_idx,
                "filter_name": get_filter_name(self._filter_idx),
                "filters": [{"index": i, "name": n} for i, n in enumerate(FILTER_NAMES)],
                "meme_mode": bool(self._meme_manager.meme_mode),
                "timer_seconds": self._timer_seconds,
                "challenge_mode": self._challenge_mode,
                "owner_name": self._owner_name,
                "selected_scale": self._selected_scale,
                "template": self._selected_template,
                "captured_count": captured_count,
                "raw_photos": list(self._raw_photo_urls),
                "composite_url": _riwayat_url(self._composite_path, v),
                "gif_url": _riwayat_url(self._gif_path, v),
                "has_composite": bool(self._composite_path and os.path.isfile(self._composite_path)),
                "asset_version": v,
            }

    def shutdown(self):
        self._shutdown_event.set()
        self._session_cancel.set()
        with self._lock:
            old_thread = self._detach_live_thread_locked()
        self._bump_stream_gen()
        self._join_thread_outside_lock(old_thread, timeout=1.5)


# ══════════════════════════════════════════════════════════════════
# HTTP + MJPEG Request Handler
# ══════════════════════════════════════════════════════════════════


def _make_handler(backend: PhotoboothBackend):
    class FotoSkuyHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, format, *args):
            # Keep console clean; only log errors
            pass

        def _send_json(self, payload: dict | list, status: int = HTTPStatus.OK):
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _send_file(self, filepath: str, cache_seconds: int = 0):
            if not filepath or not os.path.isfile(filepath):
                self.send_error(HTTPStatus.NOT_FOUND, "Not found")
                return
            ctype, _ = mimetypes.guess_type(filepath)
            ext = os.path.splitext(filepath)[1].lower()
            if ext == ".ttf":
                ctype = "font/ttf"
            elif ext == ".svg":
                ctype = "image/svg+xml"
            elif ext == ".js":
                ctype = "application/javascript; charset=utf-8"
            elif ext == ".css":
                ctype = "text/css; charset=utf-8"
            elif ext == ".html":
                ctype = "text/html; charset=utf-8"
            ctype = ctype or "application/octet-stream"

            with open(filepath, "rb") as fh:
                data = fh.read()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            if cache_seconds > 0:
                self.send_header("Cache-Control", f"public, max-age={cache_seconds}")
            else:
                self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def _read_json_body(self) -> dict:
            length = int(self.headers.get("Content-Length") or 0)
            if length <= 0:
                return {}
            if length > 40 * 1024 * 1024:
                raise ValueError("Payload terlalu besar (maks 40MB).")
            raw = self.rfile.read(length)
            return json.loads(raw.decode("utf-8"))

        def _stream_mjpeg(self):
            boundary = b"fotoskuyframe"
            gen = backend.current_stream_gen()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=fotoskuyframe")
            self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
            self.send_header("Pragma", "no-cache")
            self.send_header("Connection", "close")
            self.end_headers()

            last_seq = -1
            try:
                while True:
                    seq, jpeg, alive = backend.get_frame_wait(last_seq, gen, timeout=0.8)
                    if not alive:
                        return
                    if seq == last_seq or not jpeg:
                        continue
                    last_seq = seq
                    part = (
                        b"--" + boundary + b"\r\n"
                        b"Content-Type: image/jpeg\r\n"
                        b"Content-Length: " + str(len(jpeg)).encode("ascii") + b"\r\n\r\n"
                        + jpeg + b"\r\n"
                    )
                    self.wfile.write(part)
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
                return

        def do_GET(self):
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            query = urllib.parse.parse_qs(parsed.query)

            if path == "/stream/camera":
                self._stream_mjpeg()
                return

            if path == "/api/health":
                self._send_json({"ok": True})
                return
            if path == "/api/templates":
                self._send_json({"templates": backend.list_templates()})
                return
            if path == "/api/cameras":
                refresh = query.get("refresh", ["0"])[0] in ("1", "true", "yes")
                self._send_json(backend.get_cameras(refresh=refresh))
                return
            if path == "/api/session/state":
                self._send_json(backend.get_state())
                return
            if path == "/api/stickers":
                self._send_json({"stickers": backend.list_stickers()})
                return
            if path == "/api/printers":
                self._send_json(backend.get_printers())
                return

            # Static routes
            if path in ("/", "/index.html"):
                self._send_file(os.path.join(DESKTOP_UI_DIR, "index.html"))
                return
            if path.startswith("/fonts/"):
                fp = _safe_join(FONTS_DIR, path[len("/fonts/"):])
                self._send_file(fp or "", cache_seconds=86400)
                return
            if path.startswith("/assets/"):
                fp = _safe_join(ASSETS_DIR, path[len("/assets/"):])
                self._send_file(fp or "", cache_seconds=300)
                return
            if path.startswith("/riwayat/"):
                fp = _safe_join(RIWAYAT_DIR, path[len("/riwayat/"):])
                self._send_file(fp or "", cache_seconds=0)
                return

            fp = _safe_join(DESKTOP_UI_DIR, path.lstrip("/"))
            if fp and os.path.isfile(fp):
                self._send_file(fp, cache_seconds=0)
                return

            self.send_error(HTTPStatus.NOT_FOUND, "Not found")

        def do_POST(self):
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            try:
                body = self._read_json_body()
                if path == "/api/camera/start":
                    self._send_json(backend.start_live_camera(body.get("camera_index")))
                elif path == "/api/camera/stop":
                    self._send_json(backend.stop_live_camera())
                elif path == "/api/camera/select":
                    self._send_json(backend.start_live_camera(body.get("camera_index", 0)))
                elif path == "/api/camera/filter":
                    self._send_json(backend.set_filter(body.get("filter_idx", 0)))
                elif path == "/api/session/start":
                    self._send_json(backend.start_session(body))
                elif path == "/api/session/cancel":
                    self._send_json(backend.cancel_session())
                elif path == "/api/session/finish":
                    self._send_json(backend.finish_preview(clear_result=bool(body.get("clear_result", False))))
                elif path == "/api/session/key":
                    self._send_json(backend.handle_session_key(body.get("key", "")))
                elif path == "/api/upscale/confirm":
                    self._send_json(backend.confirm_upscale(body.get("scale", 1)))
                elif path == "/api/retake/one":
                    self._send_json(backend.retake_one(body.get("index", 0)))
                elif path == "/api/preview/save-edit":
                    self._send_json(backend.save_edited_composite(body.get("image_data", "")))
                elif path == "/api/upload/qr":
                    self._send_json(backend.upload_and_get_qr(force=bool(body.get("force", False))))
                elif path == "/api/print":
                    res = backend.print_current(body.get("printer_name"), int(body.get("copies", 1)))
                    self._send_json({"ok": True, **res})
                elif path == "/api/templates/create":
                    tpl = backend.create_template(body)
                    self._send_json({"ok": True, "template": tpl})
                elif path == "/api/together/launch":
                    res = backend.launch_play_together(
                        body.get("template_id", ""),
                        body.get("owner_name", ""),
                    )
                    self._send_json(res)
                elif path == "/api/open-url":
                    url = str(body.get("url", "")).strip()
                    if url.startswith(("http://", "https://")):
                        webbrowser.open(url)
                    self._send_json({"ok": True})
                else:
                    self._send_json({"error": "Endpoint tidak ditemukan."}, status=HTTPStatus.NOT_FOUND)
            except (ValueError, PrintError) as exc:
                self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            except Exception as exc:
                logging.exception("API POST %s gagal", path)
                self._send_json({"error": str(exc)}, status=HTTPStatus.INTERNAL_SERVER_ERROR)

    return FotoSkuyHandler


def start_local_server(backend: PhotoboothBackend, port: int = 0) -> tuple[ThreadingHTTPServer, int]:
    server = ThreadingHTTPServer(("127.0.0.1", port), _make_handler(backend))
    server.daemon_threads = True
    actual_port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.25}, daemon=True)
    thread.start()
    return server, actual_port


# ══════════════════════════════════════════════════════════════════
# PyWebView JS Bridge & Desktop Launcher
# ══════════════════════════════════════════════════════════════════


class DesktopJsApi:
    def __init__(self, backend: PhotoboothBackend):
        self._backend = backend
        self._window = None

    def attach_window(self, window):
        self._window = window

    def toggle_fullscreen(self) -> bool:
        if self._window is not None:
            self._window.toggle_fullscreen()
            return True
        return False

    def open_external_url(self, url: str) -> bool:
        if isinstance(url, str) and url.startswith(("http://", "https://")):
            webbrowser.open(url)
            return True
        return False


def _setup_logging():
    log_path = os.path.join(BASE_DIR, "photobooth.log")
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        handlers=[
            RotatingFileHandler(log_path, maxBytes=1_000_000, backupCount=2, encoding="utf-8"),
            logging.StreamHandler(),
        ],
    )


def run_desktop_app(debug: bool = False):
    import webview

    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("FotoSkuy.PhotoBooth.App")
        except Exception:
            pass

    backend = PhotoboothBackend()
    server, port = start_local_server(backend, port=0)
    url = f"http://127.0.0.1:{port}/"
    js_api = DesktopJsApi(backend)

    window = webview.create_window(
        "FotoSkuy",
        url=url,
        js_api=js_api,
        width=1360,
        height=820,
        min_size=(1024, 640),
        resizable=True,
        background_color="#07102B",
        text_select=False,
    )
    js_api.attach_window(window)

    def _on_closed():
        backend.shutdown()
        try:
            server.shutdown()
            server.server_close()
        except Exception:
            pass

    window.events.closed += _on_closed

    icon_arg = ICON_ICO_PATH if os.path.isfile(ICON_ICO_PATH) else (
        ICON_PNG_PATH if os.path.isfile(ICON_PNG_PATH) else None
    )
    try:
        webview.start(gui="edgechromium", debug=debug, icon=icon_arg)
    except Exception:
        logging.exception("Gagal menjalankan edgechromium, fallback default GUI")
        webview.start(debug=debug, icon=icon_arg)
    finally:
        _on_closed()


if __name__ == "__main__":
    _setup_logging()
    if "--serve-only" in sys.argv:
        port_val = 8765
        if "--port" in sys.argv:
            idx = sys.argv.index("--port")
            if idx + 1 < len(sys.argv):
                port_val = int(sys.argv[idx + 1])
        backend = PhotoboothBackend()
        server, actual_port = start_local_server(backend, port=port_val)
        print(f"FOTOSKUY_SERVER_READY http://127.0.0.1:{actual_port}/", flush=True)
        try:
            while True:
                time.sleep(1.0)
        except KeyboardInterrupt:
            backend.shutdown()
            server.shutdown()
    else:
        run_desktop_app(debug="--debug" in sys.argv)
