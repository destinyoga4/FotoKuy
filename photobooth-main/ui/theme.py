"""Tema visual terpadu FotoSkuy (Tema Laut Royal-Blue) & utilitas touchpad smooth scroll.

Menyediakan:
- Palet warna Laut / Royal-Blue FotoSkuy yang konsisten dan kontras tinggi di seluruh halaman.
- Generator latar belakang bergelombang laut biru (PIL + NumPy setengah resolusi + LRU cache
  agar sangat cepat < 10ms dan bebas lag).
- Generator kartu glossy bergradien (SOLO & PLAY TOGETHER di Home), tombol pill transparan,
  kartu "BUAT TEMPLATE" bergaris putus-putus cyan, dan tile kartu template siap render di Canvas.
- Helper `bind_smooth_scroll` agar scroll menggunakan Windows Precision Touchpad,
  trackpad macOS, maupun mouse wheel berjalan mulus pixel-per-pixel.
"""

from __future__ import annotations

from collections import OrderedDict
import math
import os
import sys
import tkinter as tk
from typing import Optional

import customtkinter as ctk
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageTk

from ui.tokens import (
    ACCENT,
    ACCENT_HOVER,
    BG_CARD,
    BG_DARK,
    BG_INPUT,
    BG_MID,
    BG_SURFACE,
    BG_SURFACE_HOVER,
    BLUE,
    BLUE_HOVER,
    BLUE_LIGHT,
    BORDER,
    BORDER_DASHED,
    BORDER_GLOW,
    CYAN,
    EMERALD,
    EMERALD_HOVER,
    EMERALD_TEXT,
    FG_DARK,
    FG_MUTED,
    FG_SOFT,
    FG_TEXT,
    FONT_MONO,
    GREEN,
    GREEN_HOVER,
    HOME_PILL_BG,
    HOME_PILL_BORDER,
    HOME_SUB_DARK,
    HOME_TEXT_DARK,
    INDIGO,
    INDIGO_HOVER,
    ORANGE,
    PINK,
    PINK_DISABLED_BG,
    PINK_DISABLED_TEXT,
    PINK_HOVER,
    ROYAL_BLUE,
    ROYAL_BLUE_BRIGHT,
    YELLOW,
    YELLOW_SOFT,
    get_display_font,
    get_heading_font,
    get_ui_font,
)


# ── LRU Cache untuk gambar latar belakang agar pindah halaman instan ──
_BG_CACHE: OrderedDict[tuple, Image.Image] = OrderedDict()
_BG_CACHE_MAX = 18


def _cache_get(key: tuple) -> Optional[Image.Image]:
    img = _BG_CACHE.get(key)
    if img is not None:
        _BG_CACHE.move_to_end(key)
    return img


def _cache_put(key: tuple, img: Image.Image) -> Image.Image:
    _BG_CACHE[key] = img
    _BG_CACHE.move_to_end(key)
    while len(_BG_CACHE) > _BG_CACHE_MAX:
        _BG_CACHE.popitem(last=False)
    return img


# ── Smooth Touchpad & Mouse Wheel Scroll ──────────────────────────
_REGISTERED_SCROLLERS: list[dict] = []
_GLOBAL_SCROLL_BOUND_ROOTS: set[int] = set()


def _is_descendant(widget, ancestor) -> bool:
    cur = widget
    while cur is not None:
        if cur is ancestor:
            return True
        cur = getattr(cur, "master", None)
    return False


def _widget_exists(widget) -> bool:
    try:
        return widget is not None and bool(widget.winfo_exists())
    except tk.TclError:
        return False


def _find_scroll_entry(event):
    """Temukan scroller terdaftar di bawah posisi kursor/touchpad (fallback ke event.widget)."""
    alive = [entry for entry in _REGISTERED_SCROLLERS if _widget_exists(entry["canvas"])]
    if len(alive) != len(_REGISTERED_SCROLLERS):
        _REGISTERED_SCROLLERS[:] = alive
    if not alive:
        return None

    candidates = []
    try:
        top = event.widget.winfo_toplevel()
        under_cursor = top.winfo_containing(event.x_root, event.y_root)
        if under_cursor is not None:
            candidates.append(under_cursor)
    except Exception:
        pass
    ev_widget = getattr(event, "widget", None)
    if ev_widget is not None and ev_widget not in candidates:
        candidates.append(ev_widget)

    for candidate in candidates:
        for entry in reversed(alive):
            if _widget_exists(entry["container"]) and _is_descendant(candidate, entry["container"]):
                return entry
    return None


def _apply_scroll_px(entry: dict, px_x: float = 0.0, px_y: float = 0.0):
    """Terapkan perpindahan scroll dalam piksel halus dengan akumulator sub-piksel."""
    canvas: tk.Canvas = entry["canvas"]
    orientation: str = entry["orientation"]
    moved = False

    # Jika scroller khusus horizontal dan user scroll vertikal, alihkan delta Y ke sumbu X
    if orientation == "horizontal" and px_x == 0.0 and px_y != 0.0:
        px_x, px_y = px_y, 0.0
    elif px_y != 0.0 and canvas.yview() == (0.0, 1.0) and canvas.xview() != (0.0, 1.0) and px_x == 0.0:
        px_x, px_y = px_y, 0.0

    if px_y != 0.0 and canvas.yview() != (0.0, 1.0):
        entry["accum_y"] += px_y
        steps_y = int(entry["accum_y"])
        if steps_y != 0:
            entry["accum_y"] -= steps_y
            try:
                canvas.yview_scroll(steps_y, "units")
                moved = True
            except tk.TclError:
                pass

    if px_x != 0.0 and canvas.xview() != (0.0, 1.0):
        entry["accum_x"] += px_x
        steps_x = int(entry["accum_x"])
        if steps_x != 0:
            entry["accum_x"] -= steps_x
            try:
                canvas.xview_scroll(steps_x, "units")
                moved = True
            except tk.TclError:
                pass

    if moved:
        on_scroll = entry.get("on_scroll")
        if on_scroll:
            try:
                on_scroll()
            except Exception:
                pass


def _signed_int16(val: int) -> int:
    val &= 0xFFFF
    return val - 0x10000 if val >= 0x8000 else val


def _dispatch_touchpad_scroll(event):
    """Tangani event `<TouchpadScroll>` bawaan Tk 9.0+ (TIP 684) untuk Windows Precision Touchpad & macOS."""
    matched = _find_scroll_entry(event)
    if matched is None:
        return

    raw = getattr(event, "delta", 0)
    if not raw:
        return

    # Di Tk 9.0, <TouchpadScroll> mengemas 2 signed int16:
    # high 16-bit = horizontal (dx), low 16-bit = vertikal (dy)
    dx = _signed_int16((raw >> 16) & 0xFFFF)
    dy = _signed_int16(raw & 0xFFFF)

    speed: float = matched["speed"]
    if sys.platform == "darwin":
        px_x = -float(dx) * 8.0 * speed
        px_y = -float(dy) * 8.0 * speed
    else:
        # Windows Precision Touchpad mengirim delta beresolusi tinggi (skala 120 per notch)
        px_x = (-float(dx) / 120.0) * 110.0 * speed
        px_y = (-float(dy) / 120.0) * 110.0 * speed

    _apply_scroll_px(matched, px_x=px_x, px_y=px_y)


def _dispatch_global_scroll(event, axis_hint: Optional[str] = None, linux_dir: int = 0):
    """Arahkan event `<MouseWheel>` / X11 scroll ke scroller tepat di bawah kursor."""
    matched = _find_scroll_entry(event)
    if matched is None:
        return

    orientation: str = matched["orientation"]
    speed: float = matched["speed"]
    shift_pressed = bool(getattr(event, "state", 0) & 0x0001) or axis_hint == "x"

    if linux_dir != 0:
        raw_delta_px = linux_dir * 52.0 * speed
    else:
        raw_delta = getattr(event, "delta", 0)
        if not raw_delta:
            return
        if sys.platform == "darwin":
            raw_delta_px = -float(raw_delta) * 14.0 * speed
        else:
            raw_delta_px = (-float(raw_delta) / 120.0) * 76.0 * speed

    use_x = orientation == "horizontal" or (shift_pressed and orientation != "vertical_only")
    if use_x:
        _apply_scroll_px(matched, px_x=raw_delta_px)
    else:
        _apply_scroll_px(matched, px_y=raw_delta_px)


def _ensure_global_scroll_bindings(root_widget):
    top = root_widget.winfo_toplevel()
    top_id = id(top)
    if top_id in _GLOBAL_SCROLL_BOUND_ROOTS:
        return
    _GLOBAL_SCROLL_BOUND_ROOTS.add(top_id)

    def _on_destroy(event):
        if event.widget is top:
            _GLOBAL_SCROLL_BOUND_ROOTS.discard(top_id)

    top.bind("<Destroy>", _on_destroy, add="+")
    top.bind_all("<MouseWheel>", lambda e: _dispatch_global_scroll(e), add="+")
    top.bind_all("<Shift-MouseWheel>", lambda e: _dispatch_global_scroll(e, axis_hint="x"), add="+")
    top.bind_all("<Button-4>", lambda e: _dispatch_global_scroll(e, linux_dir=-1), add="+")
    top.bind_all("<Button-5>", lambda e: _dispatch_global_scroll(e, linux_dir=1), add="+")
    # Tk 9.0+ (Python 3.15) memisahkan scroll Precision Touchpad menjadi <TouchpadScroll>
    try:
        top.bind_all("<TouchpadScroll>", lambda e: _dispatch_touchpad_scroll(e), add="+")
    except tk.TclError:
        pass


def bind_smooth_scroll(
    target,
    orientation: str = "vertical",
    speed: float = 1.0,
    container=None,
    on_scroll=None,
):
    """Aktifkan scroll halus untuk touchpad (Windows/macOS) dan mouse wheel."""
    if isinstance(target, ctk.CTkScrollableFrame):
        canvas = target._parent_canvas
        scroll_container = container or target._parent_frame
        orientation = getattr(target, "_orientation", orientation)
        target._mouse_wheel_all = lambda _event: None
    elif isinstance(target, tk.Canvas):
        canvas = target
        scroll_container = container or target
    else:
        return

    try:
        canvas.configure(yscrollincrement=1, xscrollincrement=1)
    except tk.TclError:
        pass

    for existing in _REGISTERED_SCROLLERS:
        if existing["canvas"] is canvas:
            existing["container"] = scroll_container
            existing["orientation"] = orientation
            existing["speed"] = speed
            existing["on_scroll"] = on_scroll
            return

    entry = {
        "canvas": canvas,
        "container": scroll_container,
        "orientation": orientation,
        "speed": speed,
        "accum_x": 0.0,
        "accum_y": 0.0,
        "on_scroll": on_scroll,
    }
    _REGISTERED_SCROLLERS.append(entry)
    _ensure_global_scroll_bindings(canvas)

    def _cleanup(event):
        if event.widget is canvas:
            try:
                _REGISTERED_SCROLLERS.remove(entry)
            except ValueError:
                pass

    canvas.bind("<Destroy>", _cleanup, add="+")


# ── Primitif Gambar Vektor Anti-Aliased ───────────────────────────

def _blend_layer(base_rgba: np.ndarray, mask: np.ndarray, color_rgb: tuple[int, int, int], alpha: float):
    a = np.clip(mask, 0.0, 1.0) * alpha
    a3 = a[..., None]
    col = np.array(color_rgb, dtype=np.float32)
    base_rgba[..., :3] = base_rgba[..., :3] * (1.0 - a3) + col * a3


def _draw_sparkle(draw: ImageDraw.ImageDraw, cx: float, cy: float, r: float, fill):
    ir = r * 0.27
    pts = [
        (cx, cy - r),
        (cx + ir, cy - ir),
        (cx + r, cy),
        (cx + ir, cy + ir),
        (cx, cy + r),
        (cx - ir, cy + ir),
        (cx - r, cy),
        (cx - ir, cy - ir),
    ]
    draw.polygon(pts, fill=fill)


def _draw_burst_lines(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    angle_deg: float,
    count: int,
    length: float,
    color,
    width: int = 4,
):
    spread = 28.0
    start = angle_deg - spread * (count - 1) / 2.0
    for i in range(count):
        ang = math.radians(start + i * spread)
        x0 = cx + math.cos(ang) * (length * 0.40)
        y0 = cy + math.sin(ang) * (length * 0.40)
        x1 = cx + math.cos(ang) * (length * 1.32)
        y1 = cy + math.sin(ang) * (length * 1.32)
        draw.line([(x0, y0), (x1, y1)], fill=color, width=width)
        rad = width / 2.0
        draw.ellipse((x0 - rad, y0 - rad, x0 + rad, y0 + rad), fill=color)
        draw.ellipse((x1 - rad, y1 - rad, x1 + rad, y1 + rad), fill=color)


def _draw_polaroid(
    base: Image.Image,
    cx: int,
    cy: int,
    size: int,
    angle: float,
    sky_col=(104, 184, 255),
    hill_col=(34, 138, 184),
    sun_col=(251, 191, 36),
):
    pad = int(size * 0.12)
    pw = size
    ph = int(size * 1.15)
    card = Image.new("RGBA", (pw + 24, ph + 24), (0, 0, 0, 0))
    ox, oy = 12, 12

    shadow = Image.new("RGBA", card.size, (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    sd.rounded_rectangle((ox + 3, oy + 6, ox + pw + 3, oy + ph + 6), radius=max(6, size // 12), fill=(4, 15, 52, 115))
    shadow = shadow.filter(ImageFilter.GaussianBlur(radius=4))
    card = Image.alpha_composite(card, shadow)
    d = ImageDraw.Draw(card)

    d.rounded_rectangle((ox, oy, ox + pw, oy + ph), radius=max(5, size // 14), fill=(244, 249, 255, 255))

    ix0, iy0 = ox + pad, oy + pad
    ix1, iy1 = ox + pw - pad, oy + ph - int(pad * 2.2)
    d.rounded_rectangle((ix0, iy0, ix1, iy1), radius=3, fill=sky_col + (255,))
    iw, ih = ix1 - ix0, iy1 - iy0
    d.polygon(
        [(ix0, iy1), (ix0 + iw * 0.36, iy0 + ih * 0.38), (ix0 + iw * 0.72, iy1)],
        fill=hill_col + (255,),
    )
    d.polygon(
        [(ix0 + iw * 0.42, iy1), (ix0 + iw * 0.76, iy0 + ih * 0.50), (ix1, iy1)],
        fill=(24, 104, 158, 255),
    )
    sr = max(4, int(iw * 0.11))
    sx, sy = ix0 + int(iw * 0.72), iy0 + int(ih * 0.28)
    d.ellipse((sx - sr, sy - sr, sx + sr, sy + sr), fill=sun_col + (255,))

    rotated = card.rotate(angle, resample=Image.BICUBIC, expand=True)
    base.alpha_composite(rotated, (int(cx - rotated.width / 2), int(cy - rotated.height / 2)))


def _draw_cute_camera(base: Image.Image, cx: int, cy: int, width: int, angle: float, outline_only: bool = False):
    h = int(width * 0.72)
    canvas = Image.new("RGBA", (width + 32, h + 32), (0, 0, 0, 0))
    ox, oy = 16, 18
    d = ImageDraw.Draw(canvas)

    if not outline_only:
        sh = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        sd = ImageDraw.Draw(sh)
        sd.rounded_rectangle((ox + 2, oy + 6, ox + width + 2, oy + h + 6), radius=width // 6, fill=(4, 15, 56, 125))
        sh = sh.filter(ImageFilter.GaussianBlur(radius=4))
        canvas = Image.alpha_composite(canvas, sh)
        d = ImageDraw.Draw(canvas)

        d.rounded_rectangle(
            (ox + int(width * 0.24), oy - int(h * 0.14), ox + int(width * 0.62), oy + int(h * 0.18)),
            radius=width // 12,
            fill=(74, 168, 255, 255),
            outline=(236, 246, 255, 255),
            width=3,
        )
        d.rounded_rectangle(
            (ox, oy, ox + width, oy + h),
            radius=width // 6,
            fill=(42, 136, 255, 255),
            outline=(236, 246, 255, 255),
            width=4,
        )
        lr = int(h * 0.34)
        lcx, lcy = ox + int(width * 0.50), oy + int(h * 0.52)
        d.ellipse((lcx - lr, lcy - lr, lcx + lr, lcy + lr), fill=(236, 246, 255, 255))
        ir = int(lr * 0.72)
        d.ellipse((lcx - ir, lcy - ir, lcx + ir, lcy + ir), fill=(10, 34, 108, 255))
        hr = max(3, int(ir * 0.26))
        d.ellipse(
            (lcx - int(ir * 0.45), lcy - int(ir * 0.45), lcx - int(ir * 0.45) + hr * 2, lcy - int(ir * 0.45) + hr * 2),
            fill=(182, 226, 255, 235),
        )
        fr = max(3, width // 22)
        d.ellipse(
            (ox + int(width * 0.78), oy + int(h * 0.16), ox + int(width * 0.78) + fr * 2, oy + int(h * 0.16) + fr * 2),
            fill=(255, 234, 150, 255),
        )
    else:
        stroke = (32, 104, 228, 225)
        fill_soft = (146, 202, 255, 160)
        d.rounded_rectangle(
            (ox + int(width * 0.24), oy - int(h * 0.14), ox + int(width * 0.62), oy + int(h * 0.16)),
            radius=width // 12,
            fill=fill_soft,
            outline=stroke,
            width=4,
        )
        d.rounded_rectangle(
            (ox, oy, ox + width, oy + h),
            radius=width // 6,
            fill=fill_soft,
            outline=stroke,
            width=4,
        )
        lr = int(h * 0.31)
        lcx, lcy = ox + int(width * 0.50), oy + int(h * 0.52)
        d.ellipse((lcx - lr, lcy - lr, lcx + lr, lcy + lr), outline=stroke, width=4)
        ir = int(lr * 0.52)
        d.ellipse((lcx - ir, lcy - ir, lcx + ir, lcy + ir), outline=stroke, width=3)

    rotated = canvas.rotate(angle, resample=Image.BICUBIC, expand=True)
    base.alpha_composite(rotated, (int(cx - rotated.width / 2), int(cy - rotated.height / 2)))


# ── Generator Latar Gelombang Laut (Cepat + Di-Cache) ─────────────

def render_home_background(width: int, height: int) -> Image.Image:
    """Render latar Home tema laut cerah (setengah resolusi untuk gelombang + vektor tajam)."""
    w = max(320, int(width))
    h = max(240, int(height))
    key = ("home", w, h)
    cached = _cache_get(key)
    if cached is not None:
        return cached

    # Render gelombang halus di setengah resolusi -> 4x lebih cepat
    gw, gh = max(240, w // 2), max(160, h // 2)
    yy, xx = np.mgrid[0:gh, 0:gw].astype(np.float32)
    nx = xx / max(gw - 1, 1)
    ny = yy / max(gh - 1, 1)

    dx = (nx - 0.50) * 0.90
    dy = (ny - 0.45) * 1.26
    dist = np.sqrt(dx * dx + dy * dy)
    t = np.clip(dist / 0.88, 0.0, 1.0) ** 1.42

    center_col = np.array([234, 245, 255], dtype=np.float32)
    mid_col = np.array([154, 204, 255], dtype=np.float32)
    edge_col = np.array([30, 86, 218], dtype=np.float32)

    arr = np.zeros((gh, gw, 4), dtype=np.float32)
    arr[..., 3] = 255.0
    t1 = np.clip(t * 2.0, 0.0, 1.0)[..., None]
    t2 = np.clip((t - 0.5) * 2.0, 0.0, 1.0)[..., None]
    arr[..., :3] = (center_col * (1.0 - t1) + mid_col * t1) * (1.0 - t2) + edge_col * t2

    # Gelombang laut atas kiri & kanan
    wave_tl = (0.27 - 0.24 * nx + 0.055 * np.sin(nx * 8.8 + 0.6)) - ny
    _blend_layer(arr, np.clip(wave_tl * 26.0, 0.0, 1.0), (54, 122, 244), 0.55)
    wave_tl2 = (0.15 - 0.22 * nx + 0.042 * np.sin(nx * 7.8 + 1.4)) - ny
    _blend_layer(arr, np.clip(wave_tl2 * 28.0, 0.0, 1.0), (18, 56, 180), 0.84)

    wave_tr = (0.22 * nx - 0.08 + 0.052 * np.sin(nx * 7.5 + 2.2)) - ny
    _blend_layer(arr, np.clip(wave_tr * 26.0, 0.0, 1.0), (42, 106, 236), 0.52)
    wave_tr2 = (0.18 * nx - 0.11 + 0.038 * np.cos(nx * 9.0)) - ny
    _blend_layer(arr, np.clip(wave_tr2 * 28.0, 0.0, 1.0), (15, 46, 160), 0.82)

    # Gelombang laut bawah 3 lapis penuh lebar
    wave_b1 = ny - (0.81 + 0.05 * np.sin(nx * 6.5 - 0.5) + 0.028 * np.cos(nx * 10.5))
    _blend_layer(arr, np.clip(wave_b1 * 28.0, 0.0, 1.0), (44, 114, 242), 0.62)
    wave_b2 = ny - (0.875 + 0.042 * np.sin(nx * 5.8 + 1.1) - 0.02 * np.cos(nx * 9.5))
    _blend_layer(arr, np.clip(wave_b2 * 30.0, 0.0, 1.0), (16, 48, 162), 0.88)
    wave_b3 = ny - (0.935 + 0.028 * np.sin(nx * 7.0 + 2.4))
    _blend_layer(arr, np.clip(wave_b3 * 34.0, 0.0, 1.0), (7, 24, 96), 0.94)

    # Ombak samping lembut
    blob_r = 1.0 - np.hypot((nx - 1.06) * 3.1, (ny - 0.60) * 2.4)
    _blend_layer(arr, np.clip(blob_r * 4.5, 0.0, 1.0), (20, 58, 184), 0.50)
    blob_l = 1.0 - np.hypot((nx + 0.06) * 3.2, (ny - 0.72) * 2.4)
    _blend_layer(arr, np.clip(blob_l * 4.5, 0.0, 1.0), (26, 72, 204), 0.40)

    pil_img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGBA").resize((w, h), Image.BILINEAR)
    draw = ImageDraw.Draw(pil_img)

    scale = min(w / 1200.0, h / 720.0)
    if w >= 860:
        ps = max(56, int(92 * scale))
        _draw_polaroid(pil_img, int(w * 0.075), int(h * 0.43), ps, 14)
        _draw_polaroid(pil_img, int(w * 0.112), int(h * 0.53), int(ps * 0.95), -14)
        _draw_burst_lines(draw, int(w * 0.145), int(h * 0.365), -35, 3, max(12, 18 * scale), (251, 191, 36, 255), width=max(3, int(4 * scale)))

        _draw_polaroid(pil_img, int(w * 0.892), int(h * 0.68), int(ps * 0.84), 10)
        _draw_polaroid(pil_img, int(w * 0.932), int(h * 0.64), int(ps * 0.92), -14)
        _draw_burst_lines(draw, int(w * 0.962), int(h * 0.53), -55, 3, max(11, 16 * scale), (251, 191, 36, 255), width=max(3, int(4 * scale)))

        _draw_cute_camera(pil_img, int(w * 0.90), int(h * 0.22), max(74, int(116 * scale)), -12, outline_only=True)
        _draw_sparkle(draw, w * 0.785, h * 0.17, max(10, 16 * scale), (74, 156, 255, 240))
        _draw_sparkle(draw, w * 0.855, h * 0.40, max(9, 14 * scale), (38, 110, 242, 230))
        _draw_sparkle(draw, w * 0.14, h * 0.70, max(9, 15 * scale), (138, 216, 255, 240))

    return _cache_put(key, pil_img.convert("RGB"))


def render_wave_strip(width: int, height: int, style: str = "header_sub") -> Image.Image:
    """Render banner header/footer bergelombang tema laut (cepat + LRU cache)."""
    w = max(320, int(width))
    h = max(24, int(height))
    key = ("strip", style, w, h)
    cached = _cache_get(key)
    if cached is not None:
        return cached

    gw, gh = max(240, w // 2), max(24, h // 2)
    yy, xx = np.mgrid[0:gh, 0:gw].astype(np.float32)
    nx = xx / max(gw - 1, 1)
    ny = yy / max(gh - 1, 1)

    arr = np.zeros((gh, gw, 4), dtype=np.float32)
    arr[..., 3] = 255.0

    if style == "footer_studio":
        top_c = np.array([7, 16, 43], dtype=np.float32)
        bot_c = np.array([11, 27, 89], dtype=np.float32)
        v = ny[..., None]
        arr[..., :3] = top_c * (1.0 - v) + bot_c * v
        w1 = ny - (0.34 + 0.24 * np.sin(nx * 6.5 - 0.5))
        _blend_layer(arr, np.clip(w1 * 12.0, 0.0, 1.0), (29, 78, 216), 0.50)
        w2 = ny - (0.62 + 0.18 * np.cos(nx * 8.0 + 1.0))
        _blend_layer(arr, np.clip(w2 * 14.0, 0.0, 1.0), (59, 130, 246), 0.36)
        pil_img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGBA").resize((w, h), Image.BILINEAR)
        return _cache_put(key, pil_img.convert("RGB"))

    # Header royal-blue mengalir mulus ke Studio Deep Navy (#07102B) di bagian bawah
    top_c = np.array([11, 27, 89], dtype=np.float32)
    bot_c = np.array([7, 16, 43], dtype=np.float32)
    v = np.clip(ny, 0.0, 1.0)[..., None]
    arr[..., :3] = top_c * (1.0 - v) + bot_c * v

    # Gelombang royal-blue (#1D4ED8 & #3B82F6)
    w1 = (0.62 + 0.24 * np.sin(nx * 5.8 - 0.7) + 0.15 * nx) - ny
    _blend_layer(arr, np.clip(w1 * 12.0, 0.0, 1.0), (29, 78, 216), 0.56)

    w2 = (0.36 + 0.22 * np.sin(nx * 7.2 + 0.8) + 0.18 * nx) - ny
    _blend_layer(arr, np.clip(w2 * 12.0, 0.0, 1.0), (59, 130, 246), 0.45)

    # Kilau biru terang di sudut kanan atas
    tr_glow = np.exp(-(((nx - 0.88) * 2.2) ** 2 + ((ny - 0.22) * 1.8) ** 2) * 1.8)
    _blend_layer(arr, tr_glow, (96, 165, 250), 0.44)

    # Haluskan tepi bawah agar 100% menyatu ke #07102B (BG_DARK) tanpa garis potong
    fade = np.clip((ny - 0.80) / 0.20, 0.0, 1.0)
    _blend_layer(arr, fade, (7, 16, 43), 1.0)

    pil_img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGBA").resize((w, h), Image.BILINEAR)
    draw = ImageDraw.Draw(pil_img)

    if style == "header_template" and w >= 720:
        _draw_cute_camera(pil_img, int(w * 0.785), int(h * 0.50), max(64, int(h * 0.62)), -11)
        _draw_burst_lines(draw, int(w * 0.845), int(h * 0.26), -40, 3, max(10, h * 0.10), (251, 191, 36, 255), width=3)
        _draw_polaroid(pil_img, int(w * 0.922), int(h * 0.48), max(46, int(h * 0.42)), -14)
        _draw_polaroid(pil_img, int(w * 0.976), int(h * 0.70), max(38, int(h * 0.34)), 12)
        _draw_sparkle(draw, w * 0.68, h * 0.48, 10, (238, 248, 255, 240))
        _draw_sparkle(draw, w * 0.895, h * 0.80, 7, (195, 232, 255, 220))
    elif style == "header_studio" and w >= 700:
        _draw_sparkle(draw, w * 0.485, h * 0.52, 11, (96, 206, 255, 240))
        _draw_sparkle(draw, w * 0.51, h * 0.28, 5, (186, 234, 255, 215))
    else:
        _draw_sparkle(draw, w * 0.91, h * 0.46, 10, (130, 212, 255, 230))
        _draw_sparkle(draw, w * 0.94, h * 0.26, 5, (230, 246, 255, 210))

    return _cache_put(key, pil_img.convert("RGB"))


# ── Komponen Kartu & Ikon Anti-Aliased ────────────────────────────

def render_pill_button_image(
    width: int,
    height: int,
    hovered: bool = False,
) -> Image.Image:
    """Render tombol pill '← Kembali' transparan penuh dengan border biru bercahaya."""
    w, h = max(60, int(width)), max(28, int(height))
    key = ("pill_btn", w, h, hovered)
    cached = _cache_get(key)
    if cached is not None:
        return cached

    s = 2
    W, H = w * s, h * s
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    r = H // 2 - 4

    fill = (28, 76, 192, 235) if hovered else (16, 48, 134, 220)
    glow = (96, 186, 255, 115) if hovered else (68, 152, 255, 85)
    stroke = (128, 206, 255, 255) if hovered else (74, 158, 255, 240)

    d.rounded_rectangle((2, 2, W - 3, H - 3), radius=r + 2, outline=glow, width=6)
    d.rounded_rectangle((6, 6, W - 7, H - 7), radius=r, fill=fill, outline=stroke, width=4)

    return _cache_put(key, img.resize((w, h), Image.LANCZOS))


def render_glossy_button_image(
    width: int,
    height: int,
    top_rgb: tuple[int, int, int],
    bot_rgb: tuple[int, int, int],
    border_rgb: tuple[int, int, int],
    radius: int = 24,
) -> Image.Image:
    """Render kartu tombol glossy bergradien halus untuk HomePage."""
    w, h = max(40, int(width)), max(40, int(height))
    key = ("glossy", w, h, top_rgb, bot_rgb, border_rgb, radius)
    cached = _cache_get(key)
    if cached is not None:
        return cached

    gw, gh = max(40, w // 2), max(40, h // 2)
    yy, xx = np.mgrid[0:gh, 0:gw].astype(np.float32)
    ny = yy / max(gh - 1, 1)
    nx = xx / max(gw - 1, 1)

    t = np.clip(ny * 0.85 + nx * 0.15, 0.0, 1.0)[..., None]
    top = np.array(top_rgb, dtype=np.float32)
    bot = np.array(bot_rgb, dtype=np.float32)

    arr = np.zeros((gh, gw, 4), dtype=np.float32)
    arr[..., :3] = top * (1.0 - t) + bot * t
    arr[..., 3] = 255.0

    gloss_tl = np.exp(-(((nx - 0.16) * 2.1) ** 2 + ((ny - 0.12) * 2.6) ** 2) * 2.5)
    _blend_layer(arr, gloss_tl, (255, 255, 255), 0.25)
    arc_bl = 1.0 - np.hypot((nx - 0.08) * 3.0, (ny - 0.98) * 2.8)
    _blend_layer(arr, np.clip(arc_bl * 8.0, 0.0, 1.0), (255, 255, 255), 0.15)

    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGBA").resize((w, h), Image.BILINEAR)

    mask = Image.new("L", (w * 2, h * 2), 0)
    md = ImageDraw.Draw(mask)
    md.rounded_rectangle((2, 2, w * 2 - 3, h * 2 - 3), radius=radius * 2, fill=255)
    mask = mask.resize((w, h), Image.LANCZOS)
    img.putalpha(mask)

    border_layer = Image.new("RGBA", (w * 2, h * 2), (0, 0, 0, 0))
    bd = ImageDraw.Draw(border_layer)
    bd.rounded_rectangle((3, 3, w * 2 - 4, h * 2 - 4), radius=radius * 2, outline=border_rgb + (220,), width=4)
    border_layer = border_layer.resize((w, h), Image.LANCZOS)
    img = Image.alpha_composite(img, border_layer)
    return _cache_put(key, img)


def render_home_cta_card(
    width: int,
    height: int,
    variant: str = "solo",
    hovered: bool = False,
) -> Image.Image:
    """Render kartu CTA glossy Home (Solo Biru / Group Pink) lengkap dengan ikon vektor & shadow."""
    w, h = max(180, int(width)), max(120, int(height))
    key = ("home_cta", w, h, variant, hovered)
    cached = _cache_get(key)
    if cached is not None:
        return cached

    pad_x = 12
    pad_top = 8
    pad_bot = 16
    cw, ch = w, h
    total_w = cw + pad_x * 2
    total_h = ch + pad_top + pad_bot

    if variant == "solo":
        top_rgb = (96, 180, 255) if hovered else (68, 152, 255)
        bot_rgb = (34, 102, 238) if hovered else (24, 78, 214)
        border_rgb = (210, 238, 255) if hovered else (147, 197, 253)
        shadow_col = (14, 52, 168, 130 if hovered else 95)
    else:
        top_rgb = (255, 134, 174) if hovered else (251, 92, 136)
        bot_rgb = (236, 72, 153) if hovered else (225, 42, 108)
        border_rgb = (255, 214, 232) if hovered else (253, 164, 195)
        shadow_col = (150, 22, 78, 130 if hovered else 95)

    out = Image.new("RGBA", (total_w, total_h), (0, 0, 0, 0))

    # Bayangan lembut di bawah kartu
    sh = Image.new("RGBA", (total_w, total_h), (0, 0, 0, 0))
    sd = ImageDraw.Draw(sh)
    sh_y = pad_top + (10 if hovered else 7)
    sd.rounded_rectangle(
        (pad_x + 4, sh_y, pad_x + cw - 4, sh_y + ch),
        radius=26,
        fill=shadow_col,
    )
    sh = sh.filter(ImageFilter.GaussianBlur(radius=9 if hovered else 7))
    out = Image.alpha_composite(out, sh)

    # Badan kartu glossy
    card_img = render_glossy_button_image(cw, ch, top_rgb, bot_rgb, border_rgb, radius=24).copy()

    # Kilau diagonal halus + badge ikon vektor di kiri-tengah atas
    s = 2
    ov = Image.new("RGBA", (cw * s, ch * s), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)

    # Diagonal sheen
    sheen_a = 46 if hovered else 30
    od.polygon(
        [(0, 0), (int(cw * s * 0.52), 0), (int(cw * s * 0.28), ch * s), (0, ch * s)],
        fill=(255, 255, 255, sheen_a),
    )

    # Lingkaran kaca translucent untuk ikon vektor di sisi kiri kartu
    badge_r = int(min(cw, ch) * 0.245 * s)
    bcx = int(cw * s * 0.20)
    bcy = int(ch * s * 0.48)
    od.ellipse(
        (bcx - badge_r, bcy - badge_r, bcx + badge_r, bcy + badge_r),
        fill=(255, 255, 255, 58 if hovered else 46),
        outline=(255, 255, 255, 160),
        width=4,
    )

    if variant == "solo":
        # Ikon vektor 1 orang + bingkai viewfinder sudut
        head_r = int(badge_r * 0.29)
        od.ellipse(
            (bcx - head_r, bcy - int(badge_r * 0.48), bcx + head_r, bcy - int(badge_r * 0.48) + head_r * 2),
            fill=(255, 255, 255, 248),
        )
        # Bahu melengkung
        bw = int(badge_r * 0.56)
        bh = int(badge_r * 0.46)
        od.pieslice(
            (bcx - bw, bcy + int(badge_r * 0.04), bcx + bw, bcy + int(badge_r * 0.04) + bh * 2),
            180,
            360,
            fill=(255, 255, 255, 248),
        )
        # Sparkle kuning mungil di sudut lingkaran
        _draw_sparkle(od, bcx + badge_r * 0.72, bcy - badge_r * 0.68, badge_r * 0.24, (250, 204, 21, 255))
    else:
        # Ikon vektor 2 orang berdampingan (Group / Play Together)
        r_small = int(badge_r * 0.23)
        for dx_sign, alpha in ((-0.26, 250), (0.26, 232)):
            px = bcx + int(badge_r * dx_sign)
            py = bcy - int(badge_r * 0.36)
            od.ellipse((px - r_small, py - r_small, px + r_small, py + r_small), fill=(255, 255, 255, alpha))
            sw = int(badge_r * 0.38)
            sh_b = int(badge_r * 0.42)
            od.pieslice((px - sw, bcy + int(badge_r * 0.02), px + sw, bcy + int(badge_r * 0.02) + sh_b * 2), 180, 360, fill=(255, 255, 255, alpha))
        _draw_sparkle(od, bcx, bcy - badge_r * 0.76, badge_r * 0.24, (250, 204, 21, 255))

    # Pill action halus di kanan bawah ("Mulai →")
    pill_w = int(cw * s * 0.34)
    pill_h = int(ch * s * 0.19)
    px0 = int(cw * s * 0.39)
    py0 = int(ch * s * 0.71)
    od.rounded_rectangle(
        (px0, py0, px0 + pill_w, py0 + pill_h),
        radius=pill_h // 2,
        fill=(255, 255, 255, 62 if hovered else 44),
        outline=(255, 255, 255, 130),
        width=2,
    )

    # Klip overlay ke mask membulat kartu
    ov_small = ov.resize((cw, ch), Image.LANCZOS)
    ov_small.putalpha(Image.composite(ov_small.getchannel("A"), Image.new("L", (cw, ch), 0), card_img.getchannel("A")))
    card_img = Image.alpha_composite(card_img, ov_small)

    out.alpha_composite(card_img, (pad_x, pad_top))
    return _cache_put(key, out)


def render_slot_badge_bg(width: int = 74, height: int = 24) -> Image.Image:
    """Render pill glass gelap tipis untuk badge jumlah slot foto ('3 Foto', '4 Foto')."""
    key = ("slot_badge", width, height)
    cached = _cache_get(key)
    if cached is not None:
        return cached
    s = 2
    W, H = width * s, height * s
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle(
        (2, 2, W - 3, H - 3),
        radius=H // 2 - 2,
        fill=(7, 16, 43, 215),
        outline=(125, 211, 252, 165),
        width=3,
    )
    return _cache_put(key, img.resize((width, height), Image.LANCZOS))


def render_create_template_icon(size: int = 72) -> Image.Image:
    s = size * 2
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    pad = int(s * 0.16)
    x0, y0, x1, y1 = pad, pad, s - int(pad * 1.45), s - int(pad * 1.45)
    d.rounded_rectangle((x0, y0, x1, y1), radius=int(s * 0.10), outline=(245, 250, 255, 255), width=max(5, s // 22))
    iw, ih = x1 - x0, y1 - y0
    d.polygon(
        [(x0 + 8, y1 - 8), (x0 + iw * 0.36, y0 + ih * 0.48), (x0 + iw * 0.64, y1 - 8)],
        outline=(245, 250, 255, 255),
        width=max(4, s // 26),
    )
    sr = max(6, int(iw * 0.11))
    sx, sy = x0 + int(iw * 0.68), y0 + int(ih * 0.30)
    d.ellipse((sx - sr, sy - sr, sx + sr, sy + sr), fill=(245, 250, 255, 255))

    pr = int(s * 0.21)
    pcx, pcy = int(s * 0.72), int(s * 0.72)
    d.ellipse((pcx - pr - 4, pcy - pr - 4, pcx + pr + 4, pcy + pr + 4), fill=(11, 38, 110, 255))
    d.ellipse((pcx - pr, pcy - pr, pcx + pr, pcy + pr), fill=(62, 192, 255, 255))
    arm = int(pr * 0.48)
    lw = max(5, s // 22)
    d.line([(pcx - arm, pcy), (pcx + arm, pcy)], fill=(6, 22, 70, 255), width=lw)
    d.line([(pcx, pcy - arm), (pcx, pcy + arm)], fill=(6, 22, 70, 255), width=lw)

    return img.resize((size, size), Image.LANCZOS)


def render_brand_camera_icon(size: int = 34) -> Image.Image:
    key = ("brand_cam", size)
    cached = _cache_get(key)
    if cached is not None:
        return cached
    icon_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "fotoskuy_icon.png")
    if os.path.isfile(icon_path):
        try:
            with Image.open(icon_path) as src:
                resized = src.convert("RGBA").resize((size, size), Image.LANCZOS)
            return _cache_put(key, resized)
        except Exception:
            pass
    s = size * 2
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    _draw_cute_camera(img, s // 2, int(s * 0.54), int(s * 0.74), 0, outline_only=False)
    return _cache_put(key, img.resize((size, size), Image.LANCZOS))


def render_underline_accent(width: int = 180, height: int = 16) -> Image.Image:
    key = ("underline", width, height)
    cached = _cache_get(key)
    if cached is not None:
        return cached
    w, h = width * 2, height * 2
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    pts = []
    for i in range(25):
        t = i / 24.0
        x = 10 + (w - 20) * t
        y = h * 0.72 - (h * 0.42) * math.sin(t * math.pi)
        pts.append((x, y))
    for i in range(len(pts) - 1):
        t = i / (len(pts) - 1)
        thick = max(4, int(4 + 6 * math.sin(t * math.pi)))
        d.line([pts[i], pts[i + 1]], fill=(251, 191, 36, 255), width=thick)
    return _cache_put(key, img.resize((width, height), Image.LANCZOS))


def render_arrow_circle_icon(size: int = 30, hovered: bool = False) -> Image.Image:
    key = ("arrow_circle", size, hovered)
    cached = _cache_get(key)
    if cached is not None:
        return cached
    s = size * 2
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    fill = (78, 172, 255, 255) if hovered else (38, 132, 255, 255)
    ring = (176, 224, 255, 235) if hovered else (112, 188, 255, 190)
    d.ellipse((3, 3, s - 4, s - 4), fill=fill, outline=ring, width=3)
    cy = s // 2
    lw = max(4, s // 11)
    d.line([(s * 0.30, cy), (s * 0.68, cy)], fill=(255, 255, 255, 255), width=lw)
    d.line([(s * 0.52, s * 0.32), (s * 0.70, cy)], fill=(255, 255, 255, 255), width=lw)
    d.line([(s * 0.52, s * 0.68), (s * 0.70, cy)], fill=(255, 255, 255, 255), width=lw)
    return _cache_put(key, img.resize((size, size), Image.LANCZOS))


def render_dashed_create_card(width: int, height: int, hovered: bool = False) -> Image.Image:
    """Render kartu 'BUAT TEMPLATE' bergaris putus-putus cyan bercahaya dengan ombak bawah."""
    w, h = max(160, int(width)), max(160, int(height))
    key = ("dashed_card", w, h, hovered)
    cached = _cache_get(key)
    if cached is not None:
        return cached

    # Gradient + gelombang di ukuran normal, lalu border tajam 2x
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    nx = xx / max(w - 1, 1)
    ny = yy / max(h - 1, 1)

    arr = np.zeros((h, w, 4), dtype=np.float32)
    arr[..., 3] = 255.0
    top_rgb = (18, 60, 160) if hovered else (12, 42, 120)
    bot_rgb = (11, 38, 110) if hovered else (8, 28, 86)
    v = ny[..., None]
    arr[..., :3] = np.array(top_rgb, dtype=np.float32) * (1.0 - v) + np.array(bot_rgb, dtype=np.float32) * v

    wave = ny - (0.76 + 0.055 * np.sin(nx * 6.8 + 0.5))
    _blend_layer(arr, np.clip(wave * 18.0, 0.0, 1.0), (30, 92, 224), 0.52)

    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGBA")

    # Mask & dashed border 2x supersampled
    s = 2
    W, H = w * s, h * s
    mask = Image.new("L", (W, H), 0)
    md = ImageDraw.Draw(mask)
    rad = 34
    md.rounded_rectangle((4, 4, W - 5, H - 5), radius=rad, fill=255)
    img.putalpha(mask.resize((w, h), Image.LANCZOS))

    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    border_col = (110, 218, 255, 255) if hovered else (56, 192, 255, 240)
    glow_col = (72, 196, 255, 130) if hovered else (51, 177, 255, 95)
    d.rounded_rectangle((6, 6, W - 7, H - 7), radius=rad, outline=glow_col, width=7)

    pad = 16
    dash = 24
    gap = 15
    lw = 5
    x = pad + rad // 2
    while x < W - pad - rad // 2:
        x2 = min(x + dash, W - pad - rad // 2)
        d.line([(x, pad), (x2, pad)], fill=border_col, width=lw)
        d.line([(x, H - pad), (x2, H - pad)], fill=border_col, width=lw)
        x += dash + gap
    y = pad + rad // 2
    while y < H - pad - rad // 2:
        y2 = min(y + dash, H - pad - rad // 2)
        d.line([(pad, y), (pad, y2)], fill=border_col, width=lw)
        d.line([(W - pad, y), (W - pad, y2)], fill=border_col, width=lw)
        y += dash + gap

    cr = rad - 6
    d.arc((pad, pad, pad + cr * 2, pad + cr * 2), 180, 270, fill=border_col, width=lw)
    d.arc((W - pad - cr * 2, pad, W - pad, pad + cr * 2), 270, 360, fill=border_col, width=lw)
    d.arc((pad, H - pad - cr * 2, pad + cr * 2, H - pad), 90, 180, fill=border_col, width=lw)
    d.arc((W - pad - cr * 2, H - pad - cr * 2, W - pad, H - pad), 0, 90, fill=border_col, width=lw)

    icon = render_create_template_icon(size=int(min(w, h) * 0.28))
    icon_2x = icon.resize((icon.width * 2, icon.height * 2), Image.LANCZOS)
    ix = (W - icon_2x.width) // 2
    iy = int(H * 0.17)
    overlay.alpha_composite(icon_2x, (ix, iy))

    _draw_burst_lines(d, ix - 22, iy + icon_2x.height // 2, 180, 3, 18, (64, 198, 255, 225), width=6)
    _draw_burst_lines(d, ix + icon_2x.width + 22, iy + icon_2x.height // 2, 0, 3, 18, (64, 198, 255, 225), width=6)

    img = Image.alpha_composite(img, overlay.resize((w, h), Image.LANCZOS))
    return _cache_put(key, img)


def render_template_card_bg(width: int, height: int, hovered: bool = False) -> Image.Image:
    """Render latar kartu template biru laut berborder cahaya + panah lingkaran biru."""
    w, h = max(160, int(width)), max(160, int(height))
    key = ("tmpl_card_bg", w, h, hovered)
    cached = _cache_get(key)
    if cached is not None:
        return cached

    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    ny = yy / max(h - 1, 1)

    arr = np.zeros((h, w, 4), dtype=np.float32)
    arr[..., 3] = 255.0
    # Glass surface di atas Deep Studio Navy (#07102B -> #0B1B59)
    top_rgb = (24, 58, 156) if hovered else (15, 36, 102)
    bot_rgb = (14, 34, 96) if hovered else (10, 24, 72)
    v = ny[..., None]
    arr[..., :3] = np.array(top_rgb, dtype=np.float32) * (1.0 - v) + np.array(bot_rgb, dtype=np.float32) * v

    # Kilau bawah lembut di area judul kartu
    bot_band = np.clip((ny - 0.78) * 5.0, 0.0, 1.0)
    _blend_layer(arr, bot_band, (34, 82, 206) if hovered else (20, 50, 134), 0.36)

    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGBA")

    s = 2
    W, H = w * s, h * s
    mask = Image.new("L", (W, H), 0)
    md = ImageDraw.Draw(mask)
    rad = 36
    md.rounded_rectangle((4, 4, W - 5, H - 5), radius=rad, fill=255)
    img.putalpha(mask.resize((w, h), Image.LANCZOS))

    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    # Thin light-cyan glass border rgba(125, 211, 252, 0.25) -> bright glow on hover
    border_col = (125, 211, 252, 230) if hovered else (125, 211, 252, 92)
    glow_col = (59, 130, 246, 135) if hovered else (29, 78, 216, 65)
    d.rounded_rectangle((3, 3, W - 4, H - 4), radius=rad, outline=glow_col, width=7)
    d.rounded_rectangle((6, 6, W - 7, H - 7), radius=rad - 2, outline=border_col, width=4)

    # Kotak lembut area thumbnail di bagian atas kartu
    pad_x = 28
    pad_top = 24
    stage_bot = int(H * 0.77)
    d.rounded_rectangle(
        (pad_x, pad_top, W - pad_x, stage_bot),
        radius=24,
        fill=(7, 16, 43, 190),
        outline=(125, 211, 252, 72),
        width=2,
    )

    img = Image.alpha_composite(img, overlay.resize((w, h), Image.LANCZOS))

    # Tempel ikon panah lingkaran biru '→' di pojok kanan bawah kartu
    arrow = render_arrow_circle_icon(30, hovered=hovered)
    ax = w - 30 - 16
    ay = int(h * 0.885) - 15
    img.alpha_composite(arrow, (ax, ay))

    return _cache_put(key, img)
