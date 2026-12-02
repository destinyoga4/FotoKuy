"""Engine AI penghapus background & penggabung 1 latar tempat untuk mode Play Together.

Menggunakan model ringan OpenCV Zoo PP-HumanSeg (`models/human_segmentation_pphumanseg_2023mar.onnx`)
melalui `cv2.dnn.readNetFromONNX` sehingga berjalan real-time di CPU tanpa dependensi tambahan
dan tetap kompatibel dengan Python 3.14.
"""

from __future__ import annotations

from dataclasses import dataclass
import logging
import os
import re
import threading
from typing import Optional

import cv2
import numpy as np
from PIL import Image, ImageOps


SUPPORTED_BG_EXTS = (".jpg", ".jpeg", ".png", ".webp", ".bmp")
MODEL_FILENAME = "human_segmentation_pphumanseg_2023mar.onnx"


@dataclass
class BackgroundAsset:
    name: str
    label: str
    path: str


def _format_bg_label(filename: str) -> str:
    stem = os.path.splitext(os.path.basename(filename))[0]
    stem = re.sub(r"^\d+[_-]+", "", stem)
    stem = stem.replace("_", " ").replace("-", " ").strip()
    return stem.title() if stem else "Background"


def get_default_backgrounds_dir() -> str:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base_dir, "assets", "backgrounds")


def get_default_model_path() -> str:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base_dir, "models", MODEL_FILENAME)


def _generate_starter_backgrounds(target_dir: str) -> None:
    """Buat beberapa latar studio estetis bawaan jika folder assets/backgrounds masih kosong."""
    os.makedirs(target_dir, exist_ok=True)
    w, h = 1600, 1000
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    nx = xx / float(w)
    ny = yy / float(h)

    def _save(filename: str, bgr: np.ndarray) -> None:
        out = os.path.join(target_dir, filename)
        if not os.path.exists(out):
            cv2.imwrite(out, np.clip(bgr, 0, 255).astype(np.uint8), [int(cv2.IMWRITE_JPEG_QUALITY), 92])

    def _radial_glow(cx: float, cy: float, radius: float) -> np.ndarray:
        d = np.sqrt(((nx - cx) / radius) ** 2 + ((ny - cy) / (radius * 1.4)) ** 2)
        return np.clip(1.0 - d, 0.0, 1.0) ** 2.2

    # 1. Studio Cream (hangat, bersih, seperti photostudio Korea)
    base = np.zeros((h, w, 3), dtype=np.float32)
    base[:, :, 0] = 216 - 24 * ny  # B
    base[:, :, 1] = 228 - 22 * ny  # G
    base[:, :, 2] = 240 - 18 * ny  # R
    glow = _radial_glow(0.5, 0.32, 0.68)[:, :, None]
    base += glow * np.array([14.0, 16.0, 14.0], dtype=np.float32)
    vignette = 1.0 - 0.14 * np.clip(((nx - 0.5) ** 2 + (ny - 0.5) ** 2) * 2.2, 0.0, 1.0)
    _save("01_studio_cream.jpg", base * vignette[:, :, None])

    # 2. Midnight Studio (gelap elegan dengan spotlight lembut)
    base = np.zeros((h, w, 3), dtype=np.float32)
    base[:, :, 0] = 44 - 16 * ny
    base[:, :, 1] = 30 - 12 * ny
    base[:, :, 2] = 24 - 10 * ny
    spot_l = _radial_glow(0.28, 0.35, 0.52)[:, :, None]
    spot_r = _radial_glow(0.72, 0.35, 0.52)[:, :, None]
    base += spot_l * np.array([92.0, 74.0, 32.0], dtype=np.float32)
    base += spot_r * np.array([76.0, 42.0, 88.0], dtype=np.float32)
    _save("02_midnight_studio.jpg", base)

    # 3. Sunset Beach (langit senja keemasan + laut lembut + bokeh)
    sky_mask = np.clip((0.64 - ny) / 0.06, 0.0, 1.0)
    sky = np.zeros((h, w, 3), dtype=np.float32)
    t_sky = np.clip(ny / 0.64, 0.0, 1.0)
    sky[:, :, 0] = 128 * (1 - t_sky) + 95 * t_sky    # B
    sky[:, :, 1] = 88 * (1 - t_sky) + 158 * t_sky    # G
    sky[:, :, 2] = 92 * (1 - t_sky) + 245 * t_sky    # R
    sun = _radial_glow(0.5, 0.56, 0.24)[:, :, None]
    sky += sun * np.array([70.0, 120.0, 110.0], dtype=np.float32)

    sea = np.zeros((h, w, 3), dtype=np.float32)
    t_sea = np.clip((ny - 0.64) / 0.36, 0.0, 1.0)
    sea[:, :, 0] = 115 * (1 - t_sea) + 64 * t_sea
    sea[:, :, 1] = 104 * (1 - t_sea) + 52 * t_sea
    sea[:, :, 2] = 148 * (1 - t_sea) + 56 * t_sea
    shimmer = np.exp(-((nx - 0.5) ** 2) / 0.015) * (0.5 + 0.5 * np.sin(ny * 160.0))
    sea += shimmer[:, :, None] * np.array([45.0, 80.0, 95.0], dtype=np.float32)
    sunset = sky * sky_mask[:, :, None] + sea * (1.0 - sky_mask[:, :, None])
    sunset = cv2.GaussianBlur(sunset, (21, 21), 0)
    _save("03_sunset_beach.jpg", sunset)

    # 4. Sakura Pastel (soft pink & sky blue bokeh)
    base = np.zeros((h, w, 3), dtype=np.float32)
    base[:, :, 0] = 232 - 26 * nx
    base[:, :, 1] = 204 + 14 * (1 - ny)
    base[:, :, 2] = 246 - 10 * ny
    rng = np.random.default_rng(7)
    bokeh = base.copy()
    for _ in range(36):
        cx = int(rng.integers(40, w - 40))
        cy = int(rng.integers(40, h - 40))
        rad = int(rng.integers(24, 95))
        color = (int(rng.integers(210, 255)), int(rng.integers(190, 240)), 255)
        cv2.circle(bokeh, (cx, cy), rad, color, -1, cv2.LINE_AA)
    bokeh = cv2.GaussianBlur(bokeh, (51, 51), 0)
    sakura = cv2.addWeighted(base, 0.62, bokeh, 0.38, 0)
    _save("04_sakura_pastel.jpg", sakura)

    # 5. Warm Cafe Bokeh (suasana kafe hangat dengan lampu bokeh emas)
    base = np.zeros((h, w, 3), dtype=np.float32)
    base[:, :, 0] = 28 + 18 * (1 - ny)
    base[:, :, 1] = 44 + 26 * (1 - ny)
    base[:, :, 2] = 68 + 38 * (1 - ny)
    rng = np.random.default_rng(21)
    lights = np.zeros((h, w, 3), dtype=np.float32)
    for _ in range(42):
        cx = int(rng.integers(30, w - 30))
        cy = int(rng.integers(30, int(h * 0.78)))
        rad = int(rng.integers(16, 68))
        b_col = int(rng.integers(60, 120))
        g_col = int(rng.integers(165, 220))
        r_col = int(rng.integers(225, 255))
        cv2.circle(lights, (cx, cy), rad, (b_col, g_col, r_col), -1, cv2.LINE_AA)
    lights = cv2.GaussianBlur(lights, (45, 45), 0)
    cafe = np.clip(base + lights * 0.55, 0, 255)
    _save("05_warm_cafe.jpg", cafe)

    # 6. Neon Studio (gradient cyan-magenta halus untuk vibe photobox modern)
    base = np.zeros((h, w, 3), dtype=np.float32)
    base[:, :, 0] = 68 + 60 * (1 - nx)
    base[:, :, 1] = 26 + 24 * ny
    base[:, :, 2] = 36 + 78 * nx
    g1 = _radial_glow(0.2, 0.25, 0.55)[:, :, None]
    g2 = _radial_glow(0.82, 0.72, 0.58)[:, :, None]
    base += g1 * np.array([150.0, 145.0, 25.0], dtype=np.float32)
    base += g2 * np.array([115.0, 35.0, 155.0], dtype=np.float32)
    _save("06_neon_studio.jpg", base)


def load_available_backgrounds(backgrounds_dir: Optional[str] = None) -> list[BackgroundAsset]:
    """Muat semua gambar background dari `assets/backgrounds/`. Auto-buat preset jika kosong."""
    target_dir = backgrounds_dir or get_default_backgrounds_dir()

    def _scan(folder: str) -> list[BackgroundAsset]:
        if not os.path.isdir(folder):
            return []
        found: list[BackgroundAsset] = []
        for fname in sorted(os.listdir(folder)):
            if not fname.lower().endswith(SUPPORTED_BG_EXTS):
                continue
            full_path = os.path.join(folder, fname)
            if not os.path.isfile(full_path):
                continue
            found.append(
                BackgroundAsset(
                    name=os.path.splitext(fname)[0],
                    label=_format_bg_label(fname),
                    path=full_path,
                )
            )
        return found

    items = _scan(target_dir)
    if not items and backgrounds_dir is None:
        try:
            _generate_starter_backgrounds(target_dir)
            items = _scan(target_dir)
        except Exception:
            logging.exception("Gagal membuat background bawaan")
    return items


def load_background_bgr(image_path: str) -> Optional[np.ndarray]:
    """Baca gambar background ke format BGR (mendukung orientasi EXIF & path Unicode)."""
    if not image_path or not os.path.isfile(image_path):
        return None
    try:
        with Image.open(image_path) as raw:
            oriented = ImageOps.exif_transpose(raw).convert("RGB")
            rgb = np.array(oriented, dtype=np.uint8)
        return cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
    except Exception:
        logging.exception("Gagal membuka gambar background: %s", image_path)
        return None


def _center_crop_resize(img: np.ndarray, target_w: int, target_h: int, fast: bool = False) -> np.ndarray:
    h, w = img.shape[:2]
    if w <= 0 or h <= 0:
        return np.zeros((target_h, target_w, 3), dtype=np.uint8)

    target_ratio = target_w / float(target_h)
    src_ratio = w / float(h)
    if src_ratio > target_ratio:
        new_w = max(1, int(round(h * target_ratio)))
        x0 = max(0, (w - new_w) // 2)
        cropped = img[:, x0 : x0 + new_w]
    else:
        new_h = max(1, int(round(w / target_ratio)))
        y0 = max(0, (h - new_h) // 2)
        cropped = img[y0 : y0 + new_h, :]

    interp = cv2.INTER_LINEAR if fast else (cv2.INTER_AREA if cropped.shape[1] > target_w else cv2.INTER_CUBIC)
    return cv2.resize(cropped, (target_w, target_h), interpolation=interp)


class PersonSegmenter:
    """
    Penghapus background orang real-time berbasis OpenCV Zoo PP-HumanSeg (ONNX).
    Menghasilkan soft alpha matte (0.0..1.0) dengan penghalusan tepi dan EMA temporal
    untuk video live agar bebas kedip.
    """

    INPUT_SIZE = 192

    def __init__(self, model_path: Optional[str] = None):
        self.model_path = model_path or get_default_model_path()
        self._net = None
        self._lock = threading.Lock()
        self._load_error: Optional[str] = None
        # Cache temporal untuk live preview per peran ("host" / "guest")
        self._prev_masks: dict[str, np.ndarray] = {}
        self._seq_cache: dict[str, tuple[int, np.ndarray]] = {}

    @property
    def available(self) -> bool:
        return os.path.isfile(self.model_path)

    def _ensure_loaded(self):
        if self._net is not None:
            return self._net
        if not os.path.isfile(self.model_path):
            self._load_error = f"Model segmentasi tidak ditemukan: {self.model_path}"
            raise FileNotFoundError(self._load_error)
        net = cv2.dnn.readNetFromONNX(self.model_path)
        net.setPreferableBackend(cv2.dnn.DNN_BACKEND_OPENCV)
        net.setPreferableTarget(cv2.dnn.DNN_TARGET_CPU)
        self._net = net
        logging.info("[BgRemoval] Model PP-HumanSeg siap (%s)", os.path.basename(self.model_path))
        return net

    def reset_temporal(self, role: Optional[str] = None) -> None:
        with self._lock:
            if role is None:
                self._prev_masks.clear()
                self._seq_cache.clear()
            else:
                self._prev_masks.pop(role, None)
                self._seq_cache.pop(role, None)

    def _infer_raw_matte(self, frame_bgr: np.ndarray) -> np.ndarray:
        """Jalankan inferensi 192x192 dan kembalikan soft probability foreground (192x192 float32)."""
        small = cv2.resize(frame_bgr, (self.INPUT_SIZE, self.INPUT_SIZE), interpolation=cv2.INTER_LINEAR)
        rgb = cv2.cvtColor(small, cv2.COLOR_BGR2RGB).astype(np.float32)
        rgb = (rgb / 255.0 - 0.5) / 0.5
        blob = cv2.dnn.blobFromImage(rgb)

        with self._lock:
            net = self._ensure_loaded()
            net.setInput(blob)
            out = net.forward()

        # PP-HumanSeg output shape: (1, 2, 192, 192) -> channel 1 = probabilitas orang
        if out.ndim == 4 and out.shape[1] >= 2:
            prob = out[0, 1]
        else:
            prob = np.squeeze(out)
        return np.clip(prob.astype(np.float32, copy=False), 0.0, 1.0)

    def segment_alpha(
        self,
        frame_bgr: np.ndarray,
        target_size: tuple[int, int],
        role: Optional[str] = None,
        frame_seq: Optional[int] = None,
        fast: bool = True,
    ) -> np.ndarray:
        """
        Kembalikan alpha matte float32 berukuran `(target_h, target_w)` bernilai 0.0..1.0.
        Jika `role` & `frame_seq` diberikan, hasil di-cache agar tidak dihitung ulang untuk frame sama.
        """
        out_w, out_h = int(target_size[0]), int(target_size[1])

        if role is not None and frame_seq is not None and fast:
            with self._lock:
                cached = self._seq_cache.get(role)
                if cached is not None and cached[0] == frame_seq and cached[1].shape == (out_h, out_w):
                    return cached[1]

        prob_192 = self._infer_raw_matte(frame_bgr)

        # Pembersihan ringan bintik noise di luar siluet orang
        if not fast:
            binary = (prob_192 > 0.35).astype(np.uint8)
            kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
            cleaned = cv2.morphologyEx(binary, cv2.MORPH_OPEN, kernel)
            cleaned = cv2.morphologyEx(cleaned, cv2.MORPH_CLOSE, kernel)
            cleaned_f = cv2.GaussianBlur(cleaned.astype(np.float32), (5, 5), 0)
            prob_192 = np.clip(prob_192 * 0.72 + cleaned_f * 0.28, 0.0, 1.0)

        # Temporal EMA pada video live agar tepi rambut tidak berkedip
        if role is not None and fast:
            with self._lock:
                prev = self._prev_masks.get(role)
                if prev is not None and prev.shape == prob_192.shape:
                    prob_192 = 0.72 * prob_192 + 0.28 * prev
                self._prev_masks[role] = prob_192.copy()

        # Kurva lembut untuk menghilangkan halo abu-abu tipis sambil menjaga anti-alias tepi
        matte_192 = np.clip((prob_192 - 0.16) / 0.70, 0.0, 1.0)

        interp = cv2.INTER_LINEAR if fast else cv2.INTER_CUBIC
        alpha = cv2.resize(matte_192, (out_w, out_h), interpolation=interp)

        # Feathering halus proporsional terhadap ukuran output
        blur_k = 5 if fast else max(5, (min(out_w, out_h) // 110) | 1)
        if blur_k % 2 == 0:
            blur_k += 1
        alpha = cv2.GaussianBlur(alpha, (blur_k, blur_k), 0)
        alpha = np.clip(alpha, 0.0, 1.0)

        if role is not None and frame_seq is not None and fast:
            with self._lock:
                self._seq_cache[role] = (frame_seq, alpha)

        return alpha


def _draw_waiting_pill(canvas_bgr: np.ndarray, x0: int, width: int, height: int) -> None:
    """Tampilkan label halus di sisi kanan ketika Guest belum bergabung (tanpa merusak background)."""
    cx = x0 + width // 2
    cy = height // 2
    pill_w = min(width - 28, 250)
    pill_h = 56
    px1 = max(x0 + 8, cx - pill_w // 2)
    py1 = max(8, cy - pill_h // 2)
    px2 = min(x0 + width - 8, cx + pill_w // 2)
    py2 = min(height - 8, cy + pill_h // 2)
    if px2 <= px1 or py2 <= py1:
        return

    overlay = canvas_bgr.copy()
    cv2.rectangle(overlay, (px1, py1), (px2, py2), (17, 24, 39), -1)
    cv2.addWeighted(overlay, 0.65, canvas_bgr, 0.35, 0, canvas_bgr)
    cv2.rectangle(canvas_bgr, (px1, py1), (px2, py2), (99, 120, 155), 1, cv2.LINE_AA)

    label = "Menunggu Guest..."
    scale = max(0.45, min(0.68, pill_w / 320.0))
    (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, scale, 1)
    cv2.putText(
        canvas_bgr,
        label,
        (cx - tw // 2, cy + th // 2),
        cv2.FONT_HERSHEY_SIMPLEX,
        scale,
        (236, 242, 250),
        1,
        cv2.LINE_AA,
    )


def compose_unified_scene(
    host_bgr: Optional[np.ndarray],
    guest_bgr: Optional[np.ndarray],
    background_bgr: Optional[np.ndarray],
    segmenter: PersonSegmenter,
    target_size: tuple[int, int] = (1280, 800),
    fast: bool = False,
    host_seq: Optional[int] = None,
    guest_seq: Optional[int] = None,
    show_waiting_hint: bool = True,
) -> np.ndarray:
    """
    Gabungkan orang dari kamera Host (kiri) dan Guest (kanan) tanpa background asli
    ke dalam SATU background tempat yang sama secara menyatu tanpa garis pemisah tengah.
    """
    out_w, out_h = int(target_size[0]), int(target_size[1])
    out_w = max(80, out_w - (out_w % 2))
    out_h = max(60, out_h)
    half_w = out_w // 2
    right_w = out_w - half_w

    if background_bgr is not None and background_bgr.size > 0:
        scene = _center_crop_resize(background_bgr, out_w, out_h, fast=fast).astype(np.float32)
    else:
        # Latar studio gelap fallback bila gambar background belum tersedia
        scene = np.full((out_h, out_w, 3), (38, 28, 22), dtype=np.float32)

    def _blend_person(person_bgr: np.ndarray, x0: int, slot_w: int, role: str, seq: Optional[int]) -> None:
        cropped = _center_crop_resize(person_bgr, slot_w, out_h, fast=fast)
        try:
            alpha = segmenter.segment_alpha(
                cropped,
                target_size=(slot_w, out_h),
                role=role if fast else None,
                frame_seq=seq if fast else None,
                fast=fast,
            )
        except Exception:
            logging.exception("[BgRemoval] Segmentasi %s gagal; memakai frame asli", role)
            scene[:, x0 : x0 + slot_w] = cropped.astype(np.float32)
            return

        # Sedikit feather di tepi dalam tengah (6-8px) agar bila bahu menyentuh batas slot tidak terasa terpotong tajam.
        # Salin array agar cache alpha di PersonSegmenter tidak teredam berulang kali.
        seam = min(8, slot_w // 24)
        if seam > 1:
            alpha = alpha.copy()
            ramp = np.linspace(0.0, 1.0, seam, dtype=np.float32)
            if role == "host":
                alpha[:, -seam:] *= ramp[::-1]
            else:
                alpha[:, :seam] *= ramp

        a3 = alpha[:, :, None]
        bg_slice = scene[:, x0 : x0 + slot_w]
        scene[:, x0 : x0 + slot_w] = cropped.astype(np.float32) * a3 + bg_slice * (1.0 - a3)

    if host_bgr is not None and host_bgr.size > 0:
        _blend_person(host_bgr, 0, half_w, "host", host_seq)

    if guest_bgr is not None and guest_bgr.size > 0:
        _blend_person(guest_bgr, half_w, right_w, "guest", guest_seq)

    result = np.clip(scene, 0, 255).astype(np.uint8)
    if (guest_bgr is None or guest_bgr.size == 0) and show_waiting_hint:
        _draw_waiting_pill(result, half_w, right_w, out_h)

    return result
