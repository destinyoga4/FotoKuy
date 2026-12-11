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
import random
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
import qrcode

from background_engine import (
    BackgroundAsset,
    load_available_backgrounds,
    load_background_bgr,
)
from camera_engine import (
    MOTION_MAX_HEIGHT,
    MOTION_MAX_WIDTH,
    POSE_CHALLENGES,
    PRE_ROLL_FRAMES,
    PhotoBoothEngine,
    _beep,
    _shrink_motion_frame,
    configure_camera,
    get_group_guide_box,
    list_available_cameras,
    overlay_png,
)
from filter_engine import FILTER_COUNT, FILTER_NAMES, apply_filter, get_filter_name
from meme_manager import MemeManager
from naming import build_paths, new_sid, slug
from print_manager import PrintError, get_default_printer, list_printers, print_image
from together_server import TogetherRoom, TogetherServer
from tunnel_manager import TunnelManager, get_local_ip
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
        self._camera_hw_lock = threading.Lock()
        self._last_cam_release_ts: float = 0.0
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

        # Native Play Together state (memakai TogetherRoom + TogetherServer + TunnelManager + WebRTC utuh)
        self._together_room: TogetherRoom | None = None
        self._together_server: TogetherServer | None = None
        self._together_tunnel: TunnelManager | None = None
        self._together_port: int = 0
        self._together_share_url: str = ""
        self._together_local_url: str = ""
        self._together_tunnel_state: str = "idle"  # idle | connecting | online | local
        self._together_tunnel_status: str = ""
        self._together_qr_b64: str = ""
        self._together_bgs: list[BackgroundAsset] = []
        self._together_custom_bgs: list[dict] = []
        self._together_bg_selected_id: str = ""
        self._together_bg_bgr: np.ndarray | None = None
        self._together_bg_thumb_url: str = ""
        self._together_latest_host_hd: np.ndarray | None = None
        self._together_host_seq: int = 0
        self._together_countdown: str = ""
        self._together_countdown_take: str = ""
        self._together_pose: dict | None = None
        self._together_pose_until: float = 0.0
        self._together_flash_until: float = 0.0
        self._together_take_preview: np.ndarray | None = None
        self._together_take_preview_until: float = 0.0
        self._together_completed_takes: int = 0
        self._together_active_take: int = 0
        self._together_used_poses: list[str] = []
        self._together_pose_img_cache: dict = {}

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

    def _probe_cameras_safe(self, max_tests: int = 4) -> list[dict] | None:
        """Pindai kamera satu per satu tanpa pernah bentrok dengan live camera yang sedang berjalan."""
        found: list[dict] = []
        for idx in range(max_tests):
            if self._shutdown_event.is_set() or self._live_running:
                return None
            with self._camera_hw_lock:
                if self._shutdown_event.is_set() or self._live_running:
                    return None
                cap = None
                try:
                    cap = cv2.VideoCapture(idx, cv2.CAP_DSHOW)
                    if cap.isOpened():
                        found.append({"index": idx, "label": f"Camera {idx}"})
                except Exception:
                    pass
                finally:
                    if cap is not None:
                        try:
                            cap.release()
                        except Exception:
                            pass
                    self._last_cam_release_ts = time.monotonic()
        return found or [{"index": 0, "label": "Camera 0"}]

    def _start_camera_probe_async(self):
        with self._lock:
            if self._camera_probe_running or self._live_running:
                return
            self._camera_probe_running = True

        def _worker():
            try:
                cams = self._probe_cameras_safe(max_tests=4)
            except Exception:
                logging.exception("Gagal memindai kamera")
                cams = [{"index": 0, "label": "Camera 0"}]
            should_restart = False
            new_idx = None
            with self._lock:
                if cams is not None:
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
            if refresh and not self._live_running:
                try:
                    cams = self._probe_cameras_safe(max_tests=4)
                except Exception:
                    cams = [{"index": 0, "label": "Camera 0"}]
                if cams is not None:
                    with self._lock:
                        self._cameras_cache = cams
                        valid_ids = [c["index"] for c in cams]
                        if self._camera_index not in valid_ids:
                            self._camera_index = valid_ids[0]
            elif not refresh:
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

    def start_live_camera(self, camera_index: int | None = None, force: bool = False) -> dict:
        old_thread = None
        with self._lock:
            if self._together_room is None and self._phase in ("capturing", "retaking"):
                return self.get_state()
            if camera_index is not None:
                try:
                    camera_index = int(camera_index)
                except (TypeError, ValueError):
                    camera_index = self._camera_index
                if (force or camera_index != self._camera_index) and self._live_running:
                    self._camera_index = camera_index
                    old_thread = self._detach_live_thread_locked()
                else:
                    self._camera_index = camera_index
            elif force and self._live_running:
                old_thread = self._detach_live_thread_locked()

            if old_thread is None and self._live_running and self._live_thread and self._live_thread.is_alive():
                return self.get_state()

        # Tunggu thread kamera lama selesai DI LUAR lock agar DirectShow benar-benar lepas
        self._join_thread_outside_lock(old_thread, timeout=2.5)

        with self._lock:
            if self._together_room is None and self._phase in ("capturing", "retaking"):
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

    @staticmethod
    def _is_black_frame(frame: np.ndarray | None) -> bool:
        """Deteksi frame hitam murni (all-zero) yang sering muncul saat driver DirectShow macet."""
        if frame is None or frame.size == 0:
            return True
        sample = frame[::16, ::16]
        return int(sample.max()) <= 3

    @staticmethod
    def _normalize_bgr_frame(frame: np.ndarray | None) -> np.ndarray | None:
        """Pastikan frame selalu 3-channel uint8 BGR contiguous agar tidak pernah korup saat resize/crop."""
        if frame is None or frame.size == 0:
            return None
        if frame.dtype == np.uint16:
            frame = (frame >> 8).astype(np.uint8)
        elif frame.dtype != np.uint8:
            frame = np.clip(frame, 0, 255).astype(np.uint8)

        if frame.ndim == 2:
            frame = cv2.cvtColor(frame, cv2.COLOR_GRAY2BGR)
        elif frame.ndim == 3:
            ch = frame.shape[2]
            if ch == 4:
                frame = cv2.cvtColor(frame, cv2.COLOR_BGRA2BGR)
            elif ch == 2:
                frame = cv2.cvtColor(frame, cv2.COLOR_YUV2BGR_YUY2)
            elif ch == 1:
                frame = cv2.cvtColor(frame[:, :, 0], cv2.COLOR_GRAY2BGR)
            elif ch != 3:
                return None
        else:
            return None
        return np.ascontiguousarray(frame)

    def _open_live_capture(self, cam_idx: int, strategy: int = 0) -> tuple[cv2.VideoCapture | None, str, int]:
        """Buka webcam memakai konfigurasi teruji (`configure_camera` CAP_DSHOW -> CAP_MSMF native -> AUTO).

        Menghindari pemaksaan resolusi tanpa MJPG pada CAP_DSHOW yang menyebabkan garis diagonal.
        """
        msmf = getattr(cv2, "CAP_MSMF", None)
        plan: list[tuple[str, int | None, bool]] = [
            ("DSHOW-CONFIG", cv2.CAP_DSHOW, True),
        ]
        if msmf is not None:
            plan.append(("MSMF-NATIVE", msmf, False))
        plan.append(("AUTO", None, False))

        for idx in range(max(0, strategy), len(plan)):
            if self._live_stop_event.is_set() or self._shutdown_event.is_set():
                return None, "STOPPED", len(plan)
            label, backend_id, use_configure = plan[idx]
            cap = None
            try:
                cap = cv2.VideoCapture(cam_idx, backend_id) if backend_id is not None else cv2.VideoCapture(cam_idx)
                if not cap.isOpened():
                    cap.release()
                    continue
                if use_configure:
                    w, h = configure_camera(cap, candidates=[(1280, 720), (640, 480)])
                    logging.info("[Camera] %s Camera %d terkonfigurasi (%sx%s)", label, cam_idx, w, h)
                return cap, label, idx
            except Exception:
                logging.exception("[Camera] Gagal membuka Camera %d di mode %s", cam_idx, label)
                if cap is not None:
                    try:
                        cap.release()
                    except Exception:
                        pass
        return None, "NONE", len(plan)

    def _live_loop(self, cam_idx: int):
        cap = None
        max_strategies = 3 if getattr(cv2, "CAP_MSMF", None) is not None else 2
        try:
            while not self._live_stop_event.is_set() and not self._shutdown_event.is_set():
                # Jeda aman setelah release sebelumnya agar driver DirectShow Windows selesai melepas handle
                since_release = time.monotonic() - self._last_cam_release_ts
                if since_release < 0.45:
                    if self._live_stop_event.wait(0.45 - since_release):
                        return

                with self._camera_hw_lock:
                    if self._live_stop_event.is_set() or self._shutdown_event.is_set():
                        return
                    cap, mode_name, strategy_idx = self._open_live_capture(cam_idx, 0)

                if cap is None or not cap.isOpened():
                    err_msg = (
                        f"Camera {cam_idx} tidak tersedia (mungkin dipakai Zoom/Teams atau pilih kamera lain)."
                    )
                    logging.warning("[Camera] %s", err_msg)
                    with self._lock:
                        self._camera_status = "unavailable"
                        self._camera_error = err_msg
                        room = self._together_room

                    # Tetap aktif & coba sambung ulang otomatis setiap 2 detik (tanpa perlu restart app!)
                    retry_until = time.monotonic() + 2.0
                    while time.monotonic() < retry_until and not self._live_stop_event.is_set():
                        with self._lock:
                            cur_room = self._together_room
                            host_seq = self._together_host_seq
                        if cur_room is not None:
                            stage_bgr = self._render_together_stage_frame(cur_room, None, host_seq)
                            jpeg = _encode_bgr_jpeg(stage_bgr, quality=76, max_width=900)
                            if jpeg:
                                self._publish_jpeg(jpeg)
                        else:
                            self._publish_jpeg(
                                _make_standby_jpeg(f"Camera {cam_idx} offline — tutup Zoom/pilih kamera lain")
                            )
                            self._live_stop_event.wait(0.35)
                            continue
                        self._live_stop_event.wait(0.10)
                    continue

                logging.info("[Camera] Camera %d terbuka dengan mode %s", cam_idx, mode_name)
                with self._lock:
                    self._camera_status = "live"
                    self._camera_error = ""

                failed_reads = 0
                got_valid_frame = False
                black_streak = 0
                while not self._live_stop_event.is_set() and not self._shutdown_event.is_set():
                    t_start = time.monotonic()
                    ok, frame = cap.read()
                    if not ok or frame is None or frame.size == 0:
                        failed_reads += 1
                        if failed_reads >= 35:
                            logging.warning(
                                "[Camera] Camera %d gagal baca frame di mode %s (%d kali), mencoba ulang...",
                                cam_idx,
                                mode_name,
                                failed_reads,
                            )
                            try:
                                cap.release()
                            except Exception:
                                pass
                            cap = None
                            self._last_cam_release_ts = time.monotonic()
                            if strategy_idx + 1 < max_strategies:
                                if self._live_stop_event.wait(0.45):
                                    return
                                with self._camera_hw_lock:
                                    if self._live_stop_event.is_set():
                                        return
                                    cap, mode_name, strategy_idx = self._open_live_capture(cam_idx, strategy_idx + 1)
                                failed_reads = 0
                                black_streak = 0
                                if cap is None or not cap.isOpened():
                                    break
                                continue
                            with self._lock:
                                self._camera_status = "unavailable"
                                self._camera_error = f"Camera {cam_idx} terputus — mencoba menyambung ulang..."
                            break
                        self._live_stop_event.wait(0.03)
                        continue

                    failed_reads = 0
                    frame = self._normalize_bgr_frame(frame)
                    if frame is None:
                        continue

                    # Beri waktu warmup panjang (60 frame / ~2 detik) sebelum pindah ke MSMF bila tetap hitam murni
                    if not got_valid_frame:
                        if self._is_black_frame(frame):
                            black_streak += 1
                            if black_streak >= 60 and strategy_idx + 1 < max_strategies:
                                logging.warning(
                                    "[Camera] Camera %d tetap hitam setelah 60 frame di %s, pindah ke backend berikutnya...",
                                    cam_idx,
                                    mode_name,
                                )
                                try:
                                    cap.release()
                                except Exception:
                                    pass
                                cap = None
                                self._last_cam_release_ts = time.monotonic()
                                if self._live_stop_event.wait(0.45):
                                    return
                                with self._camera_hw_lock:
                                    if self._live_stop_event.is_set():
                                        return
                                    cap, mode_name, strategy_idx = self._open_live_capture(cam_idx, strategy_idx + 1)
                                black_streak = 0
                                if cap is None or not cap.isOpened():
                                    break
                                continue
                            if black_streak == 65 and strategy_idx + 1 >= max_strategies:
                                with self._lock:
                                    self._camera_error = (
                                        f"Camera {cam_idx} mengirim gambar hitam — coba pilih perangkat kamera lain di kanan atas."
                                    )
                        else:
                            got_valid_frame = True
                            black_streak = 0
                            logging.info(
                                "[Camera] Camera %d frame valid pertama di %s (shape=%s)",
                                cam_idx,
                                mode_name,
                                frame.shape,
                            )
                            with self._lock:
                                self._camera_error = ""

                    frame = cv2.flip(frame, 1)

                    with self._lock:
                        fidx = self._filter_idx
                        meme_on = self._meme_manager.meme_mode
                        room = self._together_room

                    if room is not None:
                        hd_frame = self._meme_manager.apply_meme(frame) if meme_on else frame
                        hd_frame = apply_filter(hd_frame, fidx)

                        fh, fw = hd_frame.shape[:2]
                        if fw > 640:
                            sc = 640.0 / float(fw)
                            preview_host = cv2.resize(
                                hd_frame,
                                (640, max(1, int(round(fh * sc)))),
                                interpolation=cv2.INTER_LINEAR,
                            )
                        else:
                            preview_host = hd_frame

                        with self._lock:
                            self._together_latest_host_hd = hd_frame
                            self._together_host_seq += 1
                            host_seq = self._together_host_seq

                        room.send_host_preview(preview_host)
                        stage_bgr = self._render_together_stage_frame(room, preview_host, host_seq)
                        jpeg = _encode_bgr_jpeg(stage_bgr, quality=78, max_width=900)
                        if jpeg:
                            self._publish_jpeg(jpeg)
                    else:
                        fh, fw = frame.shape[:2]
                        if fw > 854:
                            sc = 854.0 / float(fw)
                            frame = cv2.resize(
                                frame,
                                (854, max(1, int(round(fh * sc)))),
                                interpolation=cv2.INTER_AREA,
                            )

                        if meme_on:
                            frame = self._meme_manager.apply_meme(frame)
                        frame = apply_filter(frame, fidx)

                        jpeg = _encode_bgr_jpeg(frame, quality=78, max_width=854)
                        if jpeg:
                            self._publish_jpeg(jpeg)

                    elapsed = time.monotonic() - t_start
                    sleep_s = max(0.005, 0.033 - elapsed)
                    self._live_stop_event.wait(sleep_s)

                # Bersihkan handle sebelum retry jika loop dalam keluar karena kamera terputus
                if cap is not None:
                    try:
                        cap.release()
                    except Exception:
                        pass
                    cap = None
                    self._last_cam_release_ts = time.monotonic()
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
                self._last_cam_release_ts = time.monotonic()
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
            room = self._together_room
            self._selected_template = tpl
            self._owner_name = owner_name
            self._timer_seconds = timer_sec
            self._challenge_mode = challenge_mode
            self._camera_index = camera_index
            self._phase = "capturing"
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

            if room is not None:
                if self._together_latest_host_hd is None:
                    self._phase = "idle"
                    raise RuntimeError("Kamera Host belum siap. Periksa pilihan kamera terlebih dahulu.")
                room.set_host_name(owner_name or "guest")
                room.timer_seconds = timer_sec
                self._together_completed_takes = 0
                self._together_active_take = 1
                self._together_used_poses = []
                self._status_text = f"Bersiap foto bersama ({tpl['photo_count']} foto)..."
                old_thread = None
            else:
                self._status_text = "Menyiapkan kamera untuk sesi foto..."
                # Lepaskan live preview camera sebelum DirectShow dibuka oleh PhotoBoothEngine
                old_thread = self._detach_live_thread_locked()
                self._publish_jpeg(_make_standby_jpeg("Memulai sesi foto..."))

        if room is not None:
            threading.Thread(
                target=self._run_together_capture_worker,
                args=(room, tpl, timer_sec, challenge_mode),
                daemon=True,
            ).start()
            return self.get_state()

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
        room_to_reset = None
        with self._lock:
            phase = self._phase
            room = self._together_room
            if phase in ("upscale", "preview"):
                self._phase = "idle"
                self._error_text = ""
                if room is not None:
                    self._together_completed_takes = 0
                    self._together_active_take = 0
                    self._together_take_preview = None
                    self._status_text = "Sesi dibatalkan. Siap mengulang di room yang sama."
                    room_to_reset = room
                    restart = not self._live_running
                else:
                    self._status_text = "Siap"
                    restart = True
            else:
                self._status_text = "Membatalkan sesi..."
                restart = False
        if room_to_reset is not None:
            room_to_reset.reset_for_retake()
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
            if getattr(engine, "is_together", False):
                engine.photo_boxes = [
                    (0, 0, img.shape[1], img.shape[0])
                    for img in upscaled
                ]
                together_room = getattr(engine, "together_room", None)
                if together_room is not None:
                    together_room.notify_processing(
                        f"Host sedang menyusun template ({scale}x)..."
                    )
            else:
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
                room = self._together_room

            if room is not None:
                room.set_final_result(composite_path, gif_path, uploading=True)
                threading.Thread(
                    target=self._auto_upload_together_result,
                    args=(room,),
                    daemon=True,
                ).start()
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
            room = self._together_room
            if engine is None or not (0 <= idx < len(engine.photos)):
                raise ValueError("Index foto tidak valid.")
            if self._phase in ("capturing", "processing", "retaking"):
                raise RuntimeError("Sedang memproses sesi.")
            self._phase = "retaking"
            self._error_text = ""
            self._status_text = f"Mengambil ulang Foto {idx + 1}..."
            self._session_cancel.clear()
            scale = self._selected_scale
            timer_sec = self._timer_seconds
            challenge_mode = self._challenge_mode
            if room is not None:
                self._together_active_take = idx + 1
                old_thread = None
            else:
                old_thread = self._detach_live_thread_locked()
                self._publish_jpeg(_make_standby_jpeg(f"Siapkan pose untuk Foto {idx + 1}..."))

        if room is not None:
            self.start_live_camera()
            threading.Thread(
                target=self._run_together_retake_worker,
                args=(room, engine, idx, scale, timer_sec, challenge_mode),
                daemon=True,
            ).start()
            return self.get_state()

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
            room = self._together_room
            gif_path = self._gif_path

        if room is not None:
            room.set_final_result(target, gif_path, uploading=True)
            threading.Thread(
                target=self._auto_upload_together_result,
                args=(room, True),
                daemon=True,
            ).start()
        return self.get_state()

    # ── Supabase Upload & QR ───────────────────────────────────

    def upload_and_get_qr(self, force: bool = False) -> dict:
        with self._upload_lock:
            with self._lock:
                if not force and self._upload_cache is not None:
                    return dict(self._upload_cache)
                engine = self._engine
                room = self._together_room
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
            mode_label = "together" if room is not None else "solo"
            paths = build_paths(owner_name, mode_label, tpl_name, now=now, sid=sid)

            final_ext = os.path.splitext(composite_path)[1] or ".jpg"
            final_remote = paths["file_path"]("final", final_ext)
            final_link = um.upload_file(composite_path, remote_path=final_remote, upsert=True)
            if not final_link:
                raise RuntimeError(
                    um.last_error
                    or "Upload ke Supabase gagal. Periksa koneksi internet & konfigurasi .env."
                )

            gif_remote = None
            gif_link = None
            if gif_path and os.path.isfile(gif_path):
                gif_ext = os.path.splitext(gif_path)[1] or ".gif"
                gif_remote = paths["file_path"]("gif", gif_ext)
                gif_link = um.upload_file(gif_path, remote_path=gif_remote, upsert=True)
                if not gif_link:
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
            if room is not None:
                room.set_shared_download_links(
                    {
                        "landing": landing_url,
                        "photo": final_link,
                        "gif": gif_link,
                    },
                    uploading=False,
                )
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

    # ── Native Play Together (Inside PyWebView Studio) ─────────

    @staticmethod
    def _make_qr_data_url(url: str, size: int = 160) -> str:
        if not url:
            return ""
        try:
            qr = qrcode.QRCode(box_size=6, border=2)
            qr.add_data(url)
            qr.make(fit=True)
            img = qr.make_image(fill_color="#060e1f", back_color="white").convert("RGB")
            img = img.resize((size, size), Image.LANCZOS)
            buf = io.BytesIO()
            img.save(buf, format="PNG")
            return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
        except Exception:
            logging.exception("Gagal membuat QR room Play Together")
            return ""

    @staticmethod
    def _make_bg_thumb_data_url(bg_bgr: np.ndarray | None) -> str:
        if bg_bgr is None or bg_bgr.size == 0:
            return ""
        try:
            th, tw = 96, 160
            h, w = bg_bgr.shape[:2]
            scale = max(tw / max(1, w), th / max(1, h))
            rw, rh = max(tw, int(round(w * scale))), max(th, int(round(h * scale)))
            resized = cv2.resize(bg_bgr, (rw, rh), interpolation=cv2.INTER_AREA)
            x0 = max(0, (rw - tw) // 2)
            y0 = max(0, (rh - th) // 2)
            crop = resized[y0:y0 + th, x0:x0 + tw]
            ok, buf = cv2.imencode(".jpg", crop, [int(cv2.IMWRITE_JPEG_QUALITY), 84])
            if not ok:
                return ""
            return "data:image/jpeg;base64," + base64.b64encode(buf.tobytes()).decode("ascii")
        except Exception:
            return ""

    @staticmethod
    def _together_motion_size(room: TogetherRoom) -> tuple[int, int]:
        fw, fh = room.frame_size
        scale = min(1.0, MOTION_MAX_WIDTH / max(1, fw), MOTION_MAX_HEIGHT / max(1, fh))
        w = max(2, int(round(fw * scale)) // 2 * 2)
        h = max(2, int(round(fh * scale)) // 2 * 2)
        return w, h

    def _pick_together_pose(self, challenge_mode: bool) -> dict | None:
        if not challenge_mode:
            return None
        pool = [p for p in POSE_CHALLENGES if p["title"] not in self._together_used_poses] or POSE_CHALLENGES
        pose = random.choice(pool)
        self._together_used_poses.append(pose["title"])
        return pose

    def _get_together_pose_img(self, pose: dict):
        title = pose["title"]
        if title not in self._together_pose_img_cache:
            path = os.path.join(BASE_DIR, pose["image"])
            self._together_pose_img_cache[title] = cv2.imread(path, cv2.IMREAD_UNCHANGED)
        return self._together_pose_img_cache[title]

    def _draw_together_pose_overlay(self, frame_bgr: np.ndarray, pose: dict) -> np.ndarray:
        h, w = frame_bgr.shape[:2]
        out = cv2.addWeighted(np.zeros_like(frame_bgr), 0.56, frame_bgr, 0.44, 0)
        scale = max(0.5, min(w, h) / 600.0)
        size = max(60, int(min(w, h) * 0.36))
        top = int(h * 0.18)
        icon_src = self._get_together_pose_img(pose)
        if icon_src is not None:
            icon = cv2.resize(icon_src, (size, size), interpolation=cv2.INTER_AREA)
            out = overlay_png(out, icon, (w - size) // 2, top)

        def centered(text: str, y: int, sc: float, color: tuple[int, int, int], thick: int, font=cv2.FONT_HERSHEY_DUPLEX):
            (tw, _), _ = cv2.getTextSize(text, font, sc, thick)
            cv2.putText(out, text, (max(8, (w - tw) // 2), y), font, sc, color, thick, cv2.LINE_AA)

        centered("CHALLENGE POSE", int(h * 0.11), 0.85 * scale, (248, 189, 56), 2)
        base = top + size + int(42 * scale)
        centered(pose["title"], base, 1.05 * scale, (255, 255, 255), 2)
        centered(pose["desc"], base + int(36 * scale), 0.56 * scale, (220, 228, 240), 1, cv2.FONT_HERSHEY_SIMPLEX)
        centered("Get Ready!", base + int(78 * scale), 0.78 * scale, (129, 185, 16), 2)
        return out

    @staticmethod
    def _draw_stage_pill(
        img: np.ndarray,
        text: str,
        x: int,
        y: int,
        text_bgr: tuple[int, int, int],
        border_bgr: tuple[int, int, int],
        align_right: bool = False,
        align_center: bool = False,
        font_scale: float = 0.52,
        thickness: int = 1,
    ):
        font = cv2.FONT_HERSHEY_SIMPLEX
        (tw, th), _ = cv2.getTextSize(text, font, font_scale, thickness)
        pad_x, pad_y = 12, 7
        bw = tw + pad_x * 2
        bh = th + pad_y * 2
        h, w = img.shape[:2]
        if align_center:
            x0 = max(6, min(w - bw - 6, x - bw // 2))
        elif align_right:
            x0 = max(6, x - bw)
        else:
            x0 = max(6, min(w - bw - 6, x))
        y0 = max(6, min(h - bh - 6, y))
        x1, y1 = min(w - 1, x0 + bw), min(h - 1, y0 + bh)
        roi = img[y0:y1, x0:x1]
        if roi.size > 0:
            dark = np.full_like(roi, (31, 14, 6), dtype=np.uint8)
            cv2.addWeighted(dark, 0.78, roi, 0.22, 0, dst=roi)
        cv2.rectangle(img, (x0, y0), (x1, y1), border_bgr, 1, cv2.LINE_AA)
        cv2.putText(
            img,
            text,
            (x0 + pad_x, y0 + pad_y + th - 1),
            font,
            font_scale,
            text_bgr,
            thickness,
            cv2.LINE_AA,
        )

    def _render_together_stage_frame(
        self,
        room: TogetherRoom,
        host_preview: np.ndarray | None,
        host_seq: int,
    ) -> np.ndarray:
        fw, fh = room.frame_size
        ratio = fw / max(1, fh)
        if ratio >= 1.25:
            draw_w = 860
            draw_h = int(round(draw_w / ratio))
        else:
            draw_h = 620
            draw_w = int(round(draw_h * ratio))
            if draw_w > 860:
                draw_w = 860
                draw_h = int(round(draw_w / ratio))
        draw_w = max(240, draw_w - (draw_w % 2))
        draw_h = max(180, draw_h - (draw_h % 2))

        now = time.monotonic()
        with self._lock:
            is_flash = now < self._together_flash_until
            take_preview = self._together_take_preview
            is_take_preview = take_preview is not None and now < self._together_take_preview_until
            pose = self._together_pose
            is_pose = pose is not None and now < self._together_pose_until
            countdown_text = self._together_countdown
            countdown_take = self._together_countdown_take

        if is_flash:
            return np.full((draw_h, draw_w, 3), 255, dtype=np.uint8)

        if is_take_preview and take_preview is not None:
            frame_bgr = cv2.resize(take_preview, (draw_w, draw_h), interpolation=cv2.INTER_LINEAR)
        else:
            guest_frame = room.get_latest_guest_frame()
            guest_seq = room.guest_frame_seq
            if room.bg_removal_enabled and draw_w > 640:
                comp_w = 640
                comp_h = max(120, int(round(comp_w * (draw_h / max(1, draw_w)))))
                comp_h -= comp_h % 2
                composed = room.compose_frame(
                    host_preview,
                    guest_frame,
                    target_size=(comp_w, comp_h),
                    draw_divider=False,
                    fast=True,
                    host_seq=host_seq,
                    guest_seq=guest_seq,
                    show_waiting_hint=True,
                )
                frame_bgr = cv2.resize(composed, (draw_w, draw_h), interpolation=cv2.INTER_LINEAR)
            else:
                frame_bgr = room.compose_frame(
                    host_preview,
                    guest_frame,
                    target_size=(draw_w, draw_h),
                    draw_divider=True,
                    fast=True,
                    host_seq=host_seq,
                    guest_seq=guest_seq,
                    show_waiting_hint=True,
                )

        if is_pose and pose is not None:
            frame_bgr = self._draw_together_pose_overlay(frame_bgr, pose)

        # Siku viewfinder Midnight Studio di 4 sudut frame
        vf_arm = 18
        vf_col = (248, 189, 56) if room.bg_removal_enabled else (250, 165, 96)  # BGR: sky/blue
        for (vx, vy, dx, dy) in (
            (2, 2, 1, 1),
            (draw_w - 3, 2, -1, 1),
            (2, draw_h - 3, 1, -1),
            (draw_w - 3, draw_h - 3, -1, -1),
        ):
            cv2.line(frame_bgr, (vx, vy), (vx + dx * vf_arm, vy), vf_col, 2, cv2.LINE_AA)
            cv2.line(frame_bgr, (vx, vy), (vx, vy + dy * vf_arm), vf_col, 2, cv2.LINE_AA)

        # Label status kamera sudut bawah agar tidak bertabrakan dengan HUD top
        tag_y = draw_h - 40
        if room.bg_removal_enabled:
            self._draw_stage_pill(
                frame_bgr,
                "1 TEMPAT AKTIF",
                14,
                tag_y,
                text_bgr=(129, 185, 16),     # emerald
                border_bgr=(129, 185, 16),
            )
            if not room.guest_connected:
                self._draw_stage_pill(
                    frame_bgr,
                    "MENUNGGU GUEST",
                    draw_w - 14,
                    tag_y,
                    text_bgr=(36, 191, 251),  # amber
                    border_bgr=(92, 53, 31),
                    align_right=True,
                )
        else:
            self._draw_stage_pill(
                frame_bgr,
                "HOST (KAMU)",
                14,
                tag_y,
                text_bgr=(252, 250, 248),
                border_bgr=(92, 53, 31),
            )
            guest_col = (129, 185, 16) if room.guest_connected else (36, 191, 251)
            guest_label = f"GUEST ({room.guest_name[:12]})" if room.guest_connected else "MENUNGGU GUEST"
            self._draw_stage_pill(
                frame_bgr,
                guest_label,
                draw_w - 14,
                tag_y,
                text_bgr=guest_col,
                border_bgr=(92, 53, 31),
                align_right=True,
            )

        # Overlay countdown sinkron (tengah stage)
        if countdown_text:
            cx, cy = draw_w // 2, draw_h // 2
            radius = max(48, min(72, min(draw_w, draw_h) // 6))
            overlay = frame_bgr.copy()
            cv2.circle(overlay, (cx, cy), radius, (31, 14, 6), -1, cv2.LINE_AA)
            cv2.addWeighted(overlay, 0.78, frame_bgr, 0.22, 0, dst=frame_bgr)
            cv2.circle(frame_bgr, (cx, cy), radius, (248, 189, 56), 3, cv2.LINE_AA)
            font = cv2.FONT_HERSHEY_DUPLEX
            sc = max(1.4, radius / 30.0)
            (tw, th), _ = cv2.getTextSize(countdown_text, font, sc, 3)
            cv2.putText(
                frame_bgr,
                countdown_text,
                (cx - tw // 2, cy + th // 2),
                font,
                sc,
                (255, 255, 255),
                3,
                cv2.LINE_AA,
            )
            if countdown_take:
                self._draw_stage_pill(
                    frame_bgr,
                    countdown_take,
                    cx,
                    16,
                    text_bgr=(248, 189, 56),
                    border_bgr=(248, 189, 56),
                    align_center=True,
                    font_scale=0.58,
                    thickness=2,
                )
            if pose is not None:
                self._draw_stage_pill(
                    frame_bgr,
                    f"POSE: {pose['title']}",
                    cx,
                    draw_h - 46,
                    text_bgr=(36, 191, 251),
                    border_bgr=(36, 191, 251),
                    align_center=True,
                    font_scale=0.6,
                    thickness=2,
                )

        return frame_bgr

    def _run_together_pose_step(
        self,
        room: TogetherRoom,
        take_num: int,
        total_takes: int,
        challenge_mode: bool,
    ) -> dict | None:
        pose = self._pick_together_pose(challenge_mode)
        with self._lock:
            self._together_pose = pose
        if pose is None:
            return None
        hold = 2.0
        end = time.monotonic() + hold
        with self._lock:
            self._together_pose_until = end
        room.notify_pose(pose, take_num, total_takes, int(hold * 1000))
        while time.monotonic() < end:
            if self._session_cancel.is_set() or self._shutdown_event.is_set() or self._together_room is not room:
                with self._lock:
                    self._together_pose_until = 0.0
                return None
            time.sleep(0.05)
        with self._lock:
            self._together_pose_until = 0.0
        return pose

    def _run_together_capture_worker(
        self,
        room: TogetherRoom,
        tpl: dict,
        timer_sec: int,
        challenge_mode: bool,
    ):
        photo_count = room.photo_count
        target_size = room.frame_size
        motion_size = self._together_motion_size(room)
        captured_photos: list[np.ndarray] = []
        motion_clips: list[list[np.ndarray]] = []

        try:
            for take_idx in range(1, photo_count + 1):
                if self._session_cancel.is_set() or self._shutdown_event.is_set() or self._together_room is not room:
                    break

                with self._lock:
                    self._together_active_take = take_idx
                    self._status_text = f"Bersiap untuk Take {take_idx} dari {photo_count}..."

                pose = self._run_together_pose_step(room, take_idx, photo_count, challenge_mode)
                if self._session_cancel.is_set() or self._shutdown_event.is_set() or self._together_room is not room:
                    break

                pre_roll: list[np.ndarray] = []
                for sec in range(timer_sec, 0, -1):
                    if self._session_cancel.is_set() or self._shutdown_event.is_set() or self._together_room is not room:
                        break
                    with self._lock:
                        self._together_countdown_take = f"TAKE {take_idx} / {photo_count}"
                        self._together_countdown = str(sec)
                        self._status_text = f"Take {take_idx}/{photo_count} — hitung mundur {sec}..."
                    room.notify_countdown(
                        take_idx,
                        photo_count,
                        sec,
                        pose_title=(pose or {}).get("title"),
                    )
                    threading.Thread(target=lambda: _beep(760, 75), daemon=True).start()

                    step_end = time.monotonic() + 1.0
                    while time.monotonic() < step_end:
                        if self._session_cancel.is_set() or self._shutdown_event.is_set() or self._together_room is not room:
                            break
                        if len(pre_roll) < PRE_ROLL_FRAMES:
                            with self._lock:
                                h_frame = self._together_latest_host_hd
                            g_frame = room.get_latest_guest_frame()
                            if h_frame is not None:
                                mini = room.compose_frame(
                                    h_frame,
                                    g_frame,
                                    target_size=motion_size,
                                    draw_divider=False,
                                    fast=True,
                                    show_waiting_hint=False,
                                )
                                pre_roll.append(_shrink_motion_frame(mini))
                        time.sleep(0.14)

                if self._session_cancel.is_set() or self._shutdown_event.is_set() or self._together_room is not room:
                    break

                # Momen JEPRET sinkron Host & Guest!
                with self._lock:
                    self._together_countdown = None
                    self._together_countdown_take = None
                    self._together_pose = None
                    host_hd = self._together_latest_host_hd.copy() if self._together_latest_host_hd is not None else None
                    self._together_flash_until = time.monotonic() + 0.14
                    self._status_text = f"Menyimpan Take {take_idx} dari {photo_count}..."

                room.prepare_take_capture(take_idx)
                room.notify_capture_now(take_idx, photo_count)
                threading.Thread(target=lambda: _beep(1250, 95), daemon=True).start()

                guest_hd = room.wait_guest_capture(take_idx, timeout=4.0)
                merged_bgr = room.compose_frame(
                    host_hd,
                    guest_hd,
                    target_size=target_size,
                    draw_divider=False,
                    fast=False,
                    show_waiting_hint=False,
                )
                captured_photos.append(merged_bgr)
                motion_clips.append(pre_roll + [_shrink_motion_frame(merged_bgr)])

                with self._lock:
                    self._together_completed_takes = take_idx
                    self._together_active_take = 0
                    self._together_take_preview = merged_bgr
                    self._together_take_preview_until = time.monotonic() + 1.1
                room.notify_take_saved(take_idx, photo_count, merged_bgr)

                if take_idx < photo_count:
                    pause_end = time.monotonic() + 1.25
                    while time.monotonic() < pause_end:
                        if self._session_cancel.is_set() or self._shutdown_event.is_set() or self._together_room is not room:
                            break
                        time.sleep(0.05)

            with self._lock:
                self._together_countdown = None
                self._together_countdown_take = None
                self._together_pose = None

            if (
                self._session_cancel.is_set()
                or self._shutdown_event.is_set()
                or self._together_room is not room
                or len(captured_photos) != photo_count
            ):
                room.reset_for_retake()
                with self._lock:
                    self._together_completed_takes = 0
                    self._together_active_take = 0
                    self._phase = "idle"
                    self._status_text = "Sesi dibatalkan. Siap dicoba lagi."
                    self._session_cancel.clear()
                return

            room.notify_processing("Host sedang memilih AI Upscale & menyusun template...")

            with self._lock:
                cam_idx = self._camera_index
                fidx = self._filter_idx

            engine = PhotoBoothEngine(
                tpl,
                camera_index=cam_idx,
                cancel_event=self._session_cancel,
                timer_seconds=timer_sec,
            )
            engine.filter_idx = fidx
            engine.is_together = True
            engine.together_room = room
            engine.photos = list(captured_photos)
            engine.motion_clips = list(motion_clips)
            engine.photo_boxes = [
                (0, 0, img.shape[1], img.shape[0]) for img in engine.photos
            ]
            engine.save_raw_photos(suffix="raw")

            with self._lock:
                self._engine = engine
                self._raw_photos_bgr = [img.copy() for img in captured_photos]
                self._asset_version += 1
                v = self._asset_version
                self._raw_photo_urls = [
                    u for p in engine.raw_photo_paths
                    if (u := _riwayat_url(p, v)) is not None
                ]
                self._phase = "upscale"
                self._status_text = "Semua take selesai! Pilih skala AI Upscale (1x / 2x / 3x)"
        except Exception as exc:
            logging.exception("Sesi foto Play Together gagal")
            with self._lock:
                self._together_countdown = None
                self._together_countdown_take = None
                self._together_pose = None
                self._together_completed_takes = 0
                self._together_active_take = 0
                self._phase = "idle"
                self._error_text = f"Gagal foto bersama: {exc}"
                self._status_text = "Sesi foto bersama gagal"
                self._session_cancel.clear()
            try:
                room.reset_for_retake()
            except Exception:
                pass

    def _run_together_retake_worker(
        self,
        room: TogetherRoom,
        engine: PhotoBoothEngine,
        idx: int,
        scale: int,
        timer_sec: int,
        challenge_mode: bool,
    ):
        photo_count = room.photo_count
        take_num = idx + 1
        motion_size = self._together_motion_size(room)
        try:
            pose = self._run_together_pose_step(room, take_num, photo_count, challenge_mode)
            if self._session_cancel.is_set() or self._shutdown_event.is_set() or self._together_room is not room:
                with self._lock:
                    self._phase = "preview"
                    self._together_active_take = 0
                    self._status_text = "Retake dibatalkan — foto sebelumnya tetap aman"
                return

            pre_roll: list[np.ndarray] = []
            for sec in range(timer_sec, 0, -1):
                if self._session_cancel.is_set() or self._shutdown_event.is_set() or self._together_room is not room:
                    break
                with self._lock:
                    self._together_countdown_take = f"ULANG FOTO {take_num} / {photo_count}"
                    self._together_countdown = str(sec)
                    self._status_text = f"Ulang Foto {take_num}/{photo_count} — hitung mundur {sec}..."
                room.notify_countdown(
                    take_num,
                    photo_count,
                    sec,
                    pose_title=(pose or {}).get("title"),
                )
                threading.Thread(target=lambda: _beep(760, 75), daemon=True).start()

                step_end = time.monotonic() + 1.0
                while time.monotonic() < step_end:
                    if self._session_cancel.is_set() or self._shutdown_event.is_set() or self._together_room is not room:
                        break
                    if len(pre_roll) < PRE_ROLL_FRAMES:
                        with self._lock:
                            h_frame = self._together_latest_host_hd
                        g_frame = room.get_latest_guest_frame()
                        if h_frame is not None:
                            mini = room.compose_frame(
                                h_frame,
                                g_frame,
                                target_size=motion_size,
                                draw_divider=False,
                                fast=True,
                                show_waiting_hint=False,
                            )
                            pre_roll.append(_shrink_motion_frame(mini))
                    time.sleep(0.14)

            with self._lock:
                self._together_countdown = None
                self._together_countdown_take = None
                self._together_pose = None

            if self._session_cancel.is_set() or self._shutdown_event.is_set() or self._together_room is not room:
                with self._lock:
                    self._phase = "preview"
                    self._together_active_take = 0
                    self._status_text = "Retake dibatalkan — foto sebelumnya tetap aman"
                return

            with self._lock:
                host_hd = self._together_latest_host_hd.copy() if self._together_latest_host_hd is not None else None
                self._together_flash_until = time.monotonic() + 0.14
                self._phase = "processing"
                self._status_text = f"Memperbarui Foto {take_num} ({scale}x)..."

            room.prepare_take_capture(take_num)
            room.notify_capture_now(take_num, photo_count)
            threading.Thread(target=lambda: _beep(1250, 95), daemon=True).start()

            guest_hd = room.wait_guest_capture(take_num, timeout=4.0)
            merged_bgr = room.compose_frame(
                host_hd,
                guest_hd,
                target_size=room.frame_size,
                draw_divider=False,
                fast=False,
                show_waiting_hint=False,
            )
            motion_clip = pre_roll + [_shrink_motion_frame(merged_bgr)]

            with self._lock:
                self._together_take_preview = merged_bgr
                self._together_take_preview_until = time.monotonic() + 1.0
                self._together_active_take = 0
            room.notify_take_saved(take_num, photo_count, merged_bgr)
            room.notify_processing(f"Memperbarui Foto {take_num} ke template...")

            photo_img = merged_bgr
            engine.output_scale = scale
            if scale > 1:
                photo_img = self._upscaler.upscale_image(merged_bgr, scale)
            engine.photos[idx] = photo_img
            engine.photo_boxes[idx] = (0, 0, photo_img.shape[1], photo_img.shape[0])
            if motion_clip and idx < len(engine.motion_clips):
                engine.motion_clips[idx] = motion_clip
            engine.save_raw_photos(suffix=f"upscale_{scale}x" if scale > 1 else "raw")

            result = engine.process()
            if not result:
                raise RuntimeError("Hasil foto ulang tidak dapat diproses.")
            new_composite, new_gif = result

            with self._lock:
                if idx < len(self._raw_photos_bgr):
                    self._raw_photos_bgr[idx] = merged_bgr.copy()
                self._composite_path = new_composite
                self._gif_path = new_gif
                self._asset_version += 1
                v = self._asset_version
                self._raw_photo_urls = [
                    u for p in engine.raw_photo_paths
                    if (u := _riwayat_url(p, v)) is not None
                ]
                self._upload_cache = None
                self._phase = "preview"
                self._status_text = f"Foto {take_num} berhasil diperbarui!"

            room.set_final_result(new_composite, new_gif, uploading=True)
            threading.Thread(
                target=self._auto_upload_together_result,
                args=(room, True),
                daemon=True,
            ).start()
        except Exception as exc:
            logging.exception("Retake 1 foto Play Together gagal")
            with self._lock:
                self._together_countdown = None
                self._together_countdown_take = None
                self._together_pose = None
                self._together_active_take = 0
                self._phase = "preview"
                self._error_text = f"Retake gagal: {exc}"
                self._status_text = "Foto sebelumnya tetap tersedia"

    def _auto_upload_together_result(self, room: TogetherRoom, force: bool = False):
        try:
            if self._together_room is not room:
                return
            self.upload_and_get_qr(force=force)
        except Exception as exc:
            logging.warning("Auto-upload Play Together gagal: %s", exc)
            try:
                room.broadcast_download_links(uploading=False, error=str(exc))
            except Exception:
                pass

    def _start_together_tunnel_for(self, room: TogetherRoom, server: TogetherServer, port: int):
        tunnel = TunnelManager(port)
        with self._lock:
            if self._together_room is not room:
                return
            old_tunnel = self._together_tunnel
            self._together_tunnel = tunnel
            self._together_tunnel_state = "connecting"
            self._together_tunnel_status = "Menghubungkan tunnel internet (HTTPS)..."

        if old_tunnel is not None:
            threading.Thread(target=old_tunnel.stop, daemon=True).start()

        def _on_ready(public_base_url: str, provider: str):
            full_url = f"{public_base_url}{server.room_path()}"
            qr_b64 = self._make_qr_data_url(full_url)
            with self._lock:
                if self._together_room is not room:
                    return
                self._together_share_url = full_url
                self._together_tunnel_state = "online"
                self._together_tunnel_status = f"Online via {provider} (HTTPS)"
                self._together_qr_b64 = qr_b64

        def _on_error(err_msg: str):
            lan_ip = get_local_ip()
            fallback_url = f"http://{lan_ip}:{port}{server.room_path()}"
            qr_b64 = self._make_qr_data_url(fallback_url)
            logging.warning("[PlayTogether] Tunnel error: %s", err_msg)
            with self._lock:
                if self._together_room is not room:
                    return
                self._together_share_url = fallback_url
                self._together_tunnel_state = "local"
                self._together_tunnel_status = "Mode LAN Lokal (tunnel internet belum tersambung)"
                self._together_qr_b64 = qr_b64

        tunnel.start_async(on_ready=_on_ready, on_error=_on_error, timeout=18.0)

    def _apply_together_bg_locked(self, room: TogetherRoom, enabled: bool) -> None:
        all_assets = list(self._together_bgs) + list(self._together_custom_bgs)
        chosen = None
        for asset in all_assets:
            if asset.name == self._together_bg_selected_id:
                chosen = asset
                break
        if chosen is None and all_assets:
            chosen = all_assets[0]
            self._together_bg_selected_id = chosen.name

        if chosen is not None:
            bgr = load_background_bgr(chosen.path)
            if bgr is not None:
                self._together_bg_bgr = bgr
                self._together_bg_thumb_url = self._make_bg_thumb_data_url(bgr)

        active = bool(enabled) and bool(room.segmenter.available)
        if active:
            bg_name = chosen.label if chosen is not None else "Studio"
            room.set_virtual_background(True, bg_bgr=self._together_bg_bgr, bg_name=bg_name)
        else:
            room.set_virtual_background(False)

    def open_together_room(
        self,
        template_id: str,
        owner_name: str = "",
        camera_index: int | None = None,
    ) -> dict:
        tpl = self.get_template_by_id(template_id)
        if tpl is None:
            raise ValueError("Template untuk Play Together tidak ditemukan.")

        self.close_together_room()

        cleaned_owner = (owner_name or "").strip()
        with self._lock:
            timer_sec = self._timer_seconds
        room = TogetherRoom(tpl, timer_seconds=timer_sec)
        room.set_host_name(cleaned_owner or "guest")

        def _on_guest_change(connected: bool, guest_name: str):
            with self._lock:
                if self._together_room is not room or self._phase != "idle":
                    return
                if connected:
                    self._status_text = f"{guest_name} bergabung — menyambungkan video WebRTC..."
                else:
                    self._status_text = "Menunggu teman membuka link room..."

        def _on_transport_change(transport: str):
            with self._lock:
                if self._together_room is not room or self._phase != "idle":
                    return
                if transport == "webrtc":
                    self._status_text = f"{room.guest_name} terhubung (WebRTC) — siap foto bersama!"
                elif room.guest_connected:
                    self._status_text = f"{room.guest_name} terhubung (WebSocket) — siap foto bersama!"

        room.on_guest_change = _on_guest_change
        room.on_transport_change = _on_transport_change
        room.on_guest_upload_request = lambda _kind: threading.Thread(
            target=self._auto_upload_together_result,
            args=(room, False),
            daemon=True,
        ).start()

        server = TogetherServer(room)
        port = server.start()
        lan_ip = get_local_ip()
        local_url = f"http://127.0.0.1:{port}{server.room_path()}"
        lan_url = f"http://{lan_ip}:{port}{server.room_path()}"
        qr_b64 = self._make_qr_data_url(lan_url)

        bgs = load_available_backgrounds()
        default_bg_id = bgs[0].name if bgs else ""
        default_bg_bgr = load_background_bgr(bgs[0].path) if bgs else None
        default_bg_thumb = self._make_bg_thumb_data_url(default_bg_bgr) if default_bg_bgr is not None else ""

        with self._lock:
            self._selected_template = tpl
            self._owner_name = cleaned_owner
            self._phase = "idle"
            self._error_text = ""
            self._session_cancel.clear()
            self._engine = None
            self._composite_path = None
            self._gif_path = None
            self._raw_photos_bgr = []
            self._raw_photo_urls = []
            self._upload_cache = None

            self._together_room = room
            self._together_server = server
            self._together_tunnel = None
            self._together_port = port
            self._together_share_url = lan_url
            self._together_local_url = local_url
            self._together_tunnel_state = "connecting"
            self._together_tunnel_status = "Menghubungkan tunnel internet (HTTPS)..."
            self._together_qr_b64 = qr_b64
            self._together_bgs = bgs
            self._together_custom_bgs = []
            self._together_bg_selected_id = default_bg_id
            self._together_bg_bgr = default_bg_bgr
            self._together_bg_thumb_url = default_bg_thumb
            self._together_latest_host_hd = None
            self._together_host_seq = 0
            self._together_countdown = None
            self._together_countdown_take = None
            self._together_pose = None
            self._together_pose_until = 0.0
            self._together_flash_until = 0.0
            self._together_take_preview = None
            self._together_take_preview_until = 0.0
            self._together_completed_takes = 0
            self._together_active_take = 0
            self._together_used_poses = []
            self._status_text = "Room Play Together aktif — bagikan link atau QR ke teman"

        try:
            self._start_together_tunnel_for(room, server, port)
            self.start_live_camera(camera_index)
            return self.get_state()
        except Exception:
            self.close_together_room()
            raise

    def launch_play_together(self, template_id: str, owner_name: str = "") -> dict:
        state = self.open_together_room(template_id, owner_name)
        return {
            "ok": True,
            "native": True,
            "template": (state.get("template") or {}).get("name", ""),
            "already_open": False,
            "state": state,
        }

    def close_together_room(self) -> dict:
        with self._lock:
            room = self._together_room
            server = self._together_server
            tunnel = self._together_tunnel
            self._together_room = None
            self._together_server = None
            self._together_tunnel = None
            self._together_port = 0
            self._together_share_url = ""
            self._together_local_url = ""
            self._together_tunnel_state = "idle"
            self._together_tunnel_status = ""
            self._together_qr_b64 = ""
            self._together_latest_host_hd = None
            self._together_countdown = None
            self._together_countdown_take = None
            self._together_pose = None
            self._together_pose_until = 0.0
            self._together_flash_until = 0.0
            self._together_take_preview = None
            self._together_take_preview_until = 0.0
            self._together_completed_takes = 0
            self._together_active_take = 0
            self._together_used_poses = []

        if room is not None:
            had_guest = bool(room.guest_connected)
            room.on_guest_change = None
            room.on_transport_change = None
            room.on_guest_upload_request = None
            room._closed_event.set()
            room._host_send_event.set()
            room_id = room.room_id

            def _teardown():
                if server is not None:
                    try:
                        server.stop()
                    except Exception:
                        logging.exception("Gagal menghentikan server room %s", room_id)
                if had_guest:
                    time.sleep(0.15)
                if tunnel is not None:
                    try:
                        tunnel.stop()
                    except Exception:
                        logging.exception("Gagal menghentikan tunnel room %s", room_id)
                logging.info("[PlayTogether] Room %s berhasil ditutup.", room_id)

            threading.Thread(target=_teardown, daemon=True, name=f"TogetherClose-{room_id}").start()
        return self.get_state()

    def retry_together_tunnel(self) -> dict:
        with self._lock:
            room = self._together_room
            server = self._together_server
            port = self._together_port
        if room is None or server is None or not port:
            raise RuntimeError("Room Play Together belum aktif.")
        self._start_together_tunnel_for(room, server, port)
        return self.get_state()

    def set_together_owner_name(self, owner_name: str) -> dict:
        cleaned = (owner_name or "").strip()
        with self._lock:
            self._owner_name = cleaned
            room = self._together_room
        if room is not None:
            room.set_host_name(cleaned or "guest")
        return self.get_state()

    def set_together_background(self, payload: dict) -> dict:
        with self._lock:
            room = self._together_room
            if room is None:
                raise RuntimeError("Room Play Together belum aktif.")
            if self._phase in ("capturing", "retaking"):
                raise RuntimeError("Tidak bisa mengubah background saat sesi foto berlangsung.")

        if payload.get("reload"):
            reloaded = load_available_backgrounds()
            with self._lock:
                self._together_bgs = reloaded

        custom_data = payload.get("custom_image_data")
        if custom_data:
            img = _decode_data_url_image(str(custom_data)).convert("RGB")
            raw_name = str(payload.get("custom_name") or "Latar Kustom").strip()
            stem = os.path.splitext(os.path.basename(raw_name))[0]
            clean_stem = re.sub(r"[^a-zA-Z0-9 _-]+", "", stem).strip() or "Gambar"
            save_path = os.path.join(RIWAYAT_DIR, f"custom_bg_{int(time.time() * 1000)}.jpg")
            img.save(save_path, format="JPEG", quality=92)
            asset_id = f"custom_{int(time.time() * 1000)}"
            asset = BackgroundAsset(
                name=asset_id,
                label=f"Kustom: {clean_stem[:24]}",
                path=save_path,
            )
            with self._lock:
                self._together_custom_bgs.append(asset)
                self._together_bg_selected_id = asset_id

        with self._lock:
            room = self._together_room
            if room is None:
                return self.get_state()
            if payload.get("bg_id"):
                self._together_bg_selected_id = str(payload["bg_id"])
            if "enabled" in payload:
                want_enabled = bool(payload["enabled"])
                if want_enabled and not room.segmenter.available:
                    raise ValueError("Model AI penghapus background tidak ditemukan di folder models/.")
            else:
                want_enabled = bool(room.bg_removal_enabled)
            self._apply_together_bg_locked(room, want_enabled)
            if self._phase == "idle":
                if room.bg_removal_enabled:
                    self._status_text = f"Mode 1 Tempat aktif ({room.bg_name or 'Studio'})."
                else:
                    self._status_text = "Mode Split-2 standar aktif."

        return self.get_state()

    # ── Snapshot State ─────────────────────────────────────────

    def finish_preview(self, clear_result: bool = False, close_room: bool = False) -> dict:
        if close_room:
            self.close_together_room()

        room_to_reset = None
        with self._lock:
            self._phase = "idle"
            self._error_text = ""
            self._session_cancel.clear()
            if clear_result:
                self._engine = None
                self._composite_path = None
                self._gif_path = None
                self._raw_photos_bgr = []
                self._raw_photo_urls = []
                self._upload_cache = None
            room = self._together_room
            if room is not None:
                self._together_completed_takes = 0
                self._together_active_take = 0
                self._together_take_preview = None
                self._status_text = "Siap mengulang foto bersama di room yang sama!"
                room_to_reset = room
            else:
                self._status_text = "Siap"

        if room_to_reset is not None:
            room_to_reset.reset_for_retake()
        return self.get_state()

    def get_state(self) -> dict:
        with self._lock:
            v = self._asset_version
            captured_count = len(self._engine.photos) if self._engine is not None else 0
            room = self._together_room
            together_payload = None
            if room is not None:
                all_bgs = list(self._together_bgs) + list(self._together_custom_bgs)
                if not room.guest_connected:
                    transport_mode = "waiting"
                    transport_label = "Menunggu Guest..."
                elif room.webrtc_connected:
                    transport_mode = "webrtc"
                    transport_label = f"{room.guest_name} · WebRTC"
                elif room.webrtc_negotiating:
                    transport_mode = "connecting"
                    transport_label = f"{room.guest_name} · Menyambung..."
                else:
                    transport_mode = "websocket"
                    transport_label = f"{room.guest_name} · WebSocket"

                together_payload = {
                    "active": True,
                    "room_id": room.room_id,
                    "share_url": self._together_share_url,
                    "local_url": self._together_local_url,
                    "tunnel_state": self._together_tunnel_state,
                    "tunnel_status": self._together_tunnel_status,
                    "qr_data_url": self._together_qr_b64,
                    "guest_connected": bool(room.guest_connected),
                    "guest_name": room.guest_name,
                    "transport": transport_mode,
                    "transport_label": transport_label,
                    "split_vertical": bool(room.split_vertical),
                    "bg_available": bool(room.segmenter.available),
                    "bg_enabled": bool(room.bg_removal_enabled),
                    "bg_name": room.bg_name or "",
                    "bg_selected_id": self._together_bg_selected_id,
                    "bg_thumb_url": self._together_bg_thumb_url,
                    "backgrounds": [{"id": a.name, "label": a.label} for a in all_bgs],
                    "photo_count": room.photo_count,
                    "completed_takes": self._together_completed_takes,
                    "active_take": self._together_active_take,
                }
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
                "together": together_payload,
            }

    def shutdown(self):
        self._shutdown_event.set()
        self._session_cancel.set()
        self.close_together_room()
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
                    self._send_json(
                        backend.start_live_camera(
                            body.get("camera_index", 0),
                            force=bool(body.get("force", False)),
                        )
                    )
                elif path == "/api/camera/filter":
                    self._send_json(backend.set_filter(body.get("filter_idx", 0)))
                elif path == "/api/session/start":
                    self._send_json(backend.start_session(body))
                elif path == "/api/session/cancel":
                    self._send_json(backend.cancel_session())
                elif path == "/api/session/finish":
                    self._send_json(
                        backend.finish_preview(
                            clear_result=bool(body.get("clear_result", False)),
                            close_room=bool(body.get("close_room", False)),
                        )
                    )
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
                elif path == "/api/together/open":
                    self._send_json(
                        backend.open_together_room(
                            body.get("template_id", ""),
                            body.get("owner_name", ""),
                            camera_index=body.get("camera_index"),
                        )
                    )
                elif path == "/api/together/close":
                    self._send_json(backend.close_together_room())
                elif path == "/api/together/retry-tunnel":
                    self._send_json(backend.retry_together_tunnel())
                elif path == "/api/together/background":
                    self._send_json(backend.set_together_background(body))
                elif path == "/api/together/owner":
                    self._send_json(backend.set_together_owner_name(body.get("owner_name", "")))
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
