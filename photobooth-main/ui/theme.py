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
    WELCOME_THEME,
    YELLOW,
    YELLOW_SOFT,
    get_display_font,
    get_heading_font,
    get_ui_font,
    load_welcome_font,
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


def _hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def _sample_cubic_bezier(p0, p1, p2, p3, steps: int = 40) -> list[tuple[float, float]]:
    pts = []
    for i in range(steps + 1):
        t = i / steps
        mt = 1.0 - t
        x = (mt**3) * p0[0] + 3 * (mt**2) * t * p1[0] + 3 * mt * (t**2) * p2[0] + (t**3) * p3[0]
        y = (mt**3) * p0[1] + 3 * (mt**2) * t * p1[1] + 3 * mt * (t**2) * p2[1] + (t**3) * p3[1]
        pts.append((x, y))
    return pts


def _draw_soft_wave_polygon(base: Image.Image, polygon: list[tuple[float, float]], rgba: tuple[int, int, int, int], feather_px: float = 2.0):
    """Gambar bentuk gelombang organik berbatas jelas dengan tepi lembut."""
    layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.polygon(polygon, fill=rgba)
    if feather_px > 0.2:
        layer = layer.filter(ImageFilter.GaussianBlur(radius=feather_px))
    return Image.alpha_composite(base, layer)


def _draw_curved_sparkle(draw: ImageDraw.ImageDraw, cx: float, cy: float, size: float, fill):
    """Gambar bintang 4-sudut lembut dengan kurva cekung halus."""
    r = size * 0.5
    ir = r * 0.28
    pts = []
    # 4 kuadran kurva halus
    corners = [
        ((cx, cy - r), (cx + ir * 0.55, cy - ir * 0.55), (cx + r, cy)),
        ((cx + r, cy), (cx + ir * 0.55, cy + ir * 0.55), (cx, cy + r)),
        ((cx, cy + r), (cx - ir * 0.55, cy + ir * 0.55), (cx - r, cy)),
        ((cx - r, cy), (cx - ir * 0.55, cy - ir * 0.55), (cx, cy - r)),
    ]
    for p0, pc, p2 in corners:
        for i in range(9):
            t = i / 8.0
            mt = 1.0 - t
            x = (mt**2) * p0[0] + 2 * mt * t * pc[0] + (t**2) * p2[0]
            y = (mt**2) * p0[1] + 2 * mt * t * pc[1] + (t**2) * p2[1]
            pts.append((x, y))
    draw.polygon(pts, fill=fill)


def _draw_clean_burst(
    draw: ImageDraw.ImageDraw,
    origin_x: float,
    origin_y: float,
    angles_deg: tuple[float, ...],
    inner_r: float,
    outer_r: float,
    color,
    thickness: int,
):
    """Gambar guratan burst kuning yang terpisah bersih & memancar keluar."""
    rad_cap = max(1.5, thickness / 2.0)
    for ang_deg in angles_deg:
        ang = math.radians(ang_deg)
        x0 = origin_x + math.cos(ang) * inner_r
        y0 = origin_y + math.sin(ang) * inner_r
        x1 = origin_x + math.cos(ang) * outer_r
        y1 = origin_y + math.sin(ang) * outer_r
        draw.line([(x0, y0), (x1, y1)], fill=color, width=thickness)
        draw.ellipse((x0 - rad_cap, y0 - rad_cap, x0 + rad_cap, y0 + rad_cap), fill=color)
        draw.ellipse((x1 - rad_cap, y1 - rad_cap, x1 + rad_cap, y1 + rad_cap), fill=color)


def _draw_dashed_curve(
    draw: ImageDraw.ImageDraw,
    pts: list[tuple[float, float]],
    dash_len: float,
    gap_len: float,
    width: int,
    colors: tuple[tuple[int, int, int, int], ...],
):
    """Gambar garis melengkung putus-putus (white / blue alternating)."""
    # Hitung panjang kumulatif
    cum = [0.0]
    for i in range(1, len(pts)):
        dx = pts[i][0] - pts[i - 1][0]
        dy = pts[i][1] - pts[i - 1][1]
        cum.append(cum[-1] + math.hypot(dx, dy))
    total = cum[-1]
    if total <= 1.0:
        return

    def sample_at(dist: float) -> tuple[float, float]:
        if dist <= 0:
            return pts[0]
        if dist >= total:
            return pts[-1]
        for idx in range(1, len(cum)):
            if cum[idx] >= dist:
                seg = max(1e-5, cum[idx] - cum[idx - 1])
                t = (dist - cum[idx - 1]) / seg
                return (
                    pts[idx - 1][0] + (pts[idx][0] - pts[idx - 1][0]) * t,
                    pts[idx - 1][1] + (pts[idx][1] - pts[idx - 1][1]) * t,
                )
        return pts[-1]

    d = 0.0
    step_idx = 0
    rad = max(1.0, width / 2.0)
    while d < total:
        d_end = min(total, d + dash_len)
        col = colors[step_idx % len(colors)]
        sub_pts = [sample_at(d + (d_end - d) * (k / 4.0)) for k in range(5)]
        draw.line(sub_pts, fill=col, width=width)
        p_start, p_end = sub_pts[0], sub_pts[-1]
        draw.ellipse((p_start[0] - rad, p_start[1] - rad, p_start[0] + rad, p_start[1] + rad), fill=col)
        draw.ellipse((p_end[0] - rad, p_end[1] - rad, p_end[0] + rad, p_end[1] + rad), fill=col)
        d += dash_len + gap_len
        step_idx += 1


def _draw_welcome_camera(base: Image.Image, cx: int, cy: int, width: int, angle: float, outline_only: bool = False):
    """Render ikon kamera khas FotoSkuy (solid bergradien dengan outline #14206B, atau outline 40% opacity)."""
    T = WELCOME_THEME
    h = int(width * 0.72)
    pad = int(width * 0.28)
    cw, ch = width + pad * 2, h + pad * 2
    s = 2
    W, H = cw * s, ch * s
    ox, oy = pad * s, int(pad * 1.1) * s
    bw, bh = width * s, h * s

    canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(canvas)

    if not outline_only:
        # Bayangan lembut
        sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        sd = ImageDraw.Draw(sh)
        sd.rounded_rectangle((ox + 6, oy + 14, ox + bw + 6, oy + bh + 14), radius=bw // 5, fill=(20, 32, 107, 100))
        sh = sh.filter(ImageFilter.GaussianBlur(radius=8))
        canvas = Image.alpha_composite(canvas, sh)

        # Gradien bodi kamera (#5AA2FF -> #1F5CE0)
        body_grad = render_glossy_button_image(
            bw, bh, _hex_to_rgb(T["solo_grad_top"]), _hex_to_rgb(T["solo_grad_bot"]), (140, 205, 255), radius=bw // 5
        )
        d = ImageDraw.Draw(canvas)
        ink = _hex_to_rgb(T["logo_color"]) + (255,)
        lw = max(6, int(bw * 0.042))

        # Tonjolan viewfinder atas
        d.rounded_rectangle(
            (ox + int(bw * 0.26), oy - int(bh * 0.16), ox + int(bw * 0.64), oy + int(bh * 0.18)),
            radius=bw // 10,
            fill=(76, 158, 255, 255),
            outline=ink,
            width=lw,
        )
        canvas.alpha_composite(body_grad, (ox, oy))
        d = ImageDraw.Draw(canvas)
        d.rounded_rectangle((ox, oy, ox + bw, oy + bh), radius=bw // 5, outline=ink, width=lw)

        # Lensa dengan ring putih + highlight kaca
        lr = int(bh * 0.35)
        lcx, lcy = ox + int(bw * 0.50), oy + int(bh * 0.52)
        d.ellipse((lcx - lr, lcy - lr, lcx + lr, lcy + lr), fill=(248, 252, 255, 255), outline=ink, width=max(4, lw - 2))
        ir = int(lr * 0.72)
        d.ellipse((lcx - ir, lcy - ir, lcx + ir, lcy + ir), fill=ink)
        # Highlight melengkung & titik kaca di lensa
        hr = max(4, int(ir * 0.25))
        d.ellipse(
            (lcx - int(ir * 0.46), lcy - int(ir * 0.46), lcx - int(ir * 0.46) + hr * 2, lcy - int(ir * 0.46) + hr * 2),
            fill=(196, 232, 255, 240),
        )
        # Lampu flash kanan atas
        fr = max(4, bw // 20)
        d.ellipse(
            (ox + int(bw * 0.77), oy + int(bh * 0.15), ox + int(bw * 0.77) + fr * 2, oy + int(bh * 0.15) + fr * 2),
            fill=(255, 244, 194, 255),
            outline=ink,
            width=max(2, lw // 2),
        )
    else:
        # Kamera outline besar kanan atas (~180px, ~40% opacity, soft glow)
        op = int(255 * T["outline_camera_opacity"])
        glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        gd = ImageDraw.Draw(glow)
        gd.rounded_rectangle((ox, oy, ox + bw, oy + bh), radius=bw // 5, fill=(180, 218, 255, 70))
        glow = glow.filter(ImageFilter.GaussianBlur(radius=14))
        canvas = Image.alpha_composite(canvas, glow)
        d = ImageDraw.Draw(canvas)

        stroke = (31, 92, 224, int(255 * 0.62))
        fill_soft = (130, 188, 255, op)
        lw = max(6, int(bw * 0.036))

        d.rounded_rectangle(
            (ox + int(bw * 0.24), oy - int(bh * 0.15), ox + int(bw * 0.62), oy + int(bh * 0.14)),
            radius=bw // 10,
            fill=fill_soft,
            outline=stroke,
            width=lw,
        )
        d.rounded_rectangle(
            (ox, oy, ox + bw, oy + bh),
            radius=bw // 5,
            fill=fill_soft,
            outline=stroke,
            width=lw,
        )
        lr = int(bh * 0.32)
        lcx, lcy = ox + int(bw * 0.50), oy + int(bh * 0.52)
        d.ellipse((lcx - lr, lcy - lr, lcx + lr, lcy + lr), fill=(216, 236, 255, int(op * 0.9)), outline=stroke, width=lw)
        ir = int(lr * 0.58)
        d.ellipse((lcx - ir, lcy - ir, lcx + ir, lcy + ir), fill=(47, 107, 255, int(op * 1.1)), outline=stroke, width=max(4, lw - 2))
        fr = max(4, bw // 22)
        d.ellipse((ox + int(bw * 0.13), oy + int(bh * 0.14), ox + int(bw * 0.13) + fr * 2, oy + int(bh * 0.14) + fr * 2), fill=(235, 246, 255, 190))

    small = canvas.resize((cw, ch), Image.LANCZOS)
    rotated = small.rotate(angle, resample=Image.BICUBIC, expand=True)
    base.alpha_composite(rotated, (int(cx - rotated.width / 2), int(cy - rotated.height / 2)))


def _draw_text_tracked(
    draw: ImageDraw.ImageDraw,
    x: float,
    y: float,
    text: str,
    font,
    fill,
    letter_spacing: float = 0.0,
):
    """Gambar teks dengan letter-spacing presisi."""
    if letter_spacing <= 0.1:
        draw.text((x, y), text, font=font, fill=fill)
        return
    cur_x = x
    for ch in text:
        draw.text((cur_x, y), ch, font=font, fill=fill)
        bb = draw.textbbox((0, 0), ch, font=font)
        cur_x += (bb[2] - bb[0]) + letter_spacing


def _measure_text_tracked(draw: ImageDraw.ImageDraw, text: str, font, letter_spacing: float = 0.0) -> tuple[float, float]:
    if not text:
        return (0.0, 0.0)
    if letter_spacing <= 0.1:
        bb = draw.textbbox((0, 0), text, font=font)
        return (float(bb[2] - bb[0]), float(bb[3] - bb[1]))
    total_w = 0.0
    max_h = 0.0
    for i, ch in enumerate(text):
        bb = draw.textbbox((0, 0), ch, font=font)
        total_w += (bb[2] - bb[0]) + (letter_spacing if i < len(text) - 1 else 0.0)
        max_h = max(max_h, float(bb[3] - bb[1]))
    return (total_w, max_h)


def _fit_text_block(
    draw: ImageDraw.ImageDraw,
    text: str,
    max_width: float,
    target_px: float,
    min_px: float,
    weight: int = 800,
    max_lines: int = 2,
    letter_spacing: float = 0.0,
) -> tuple[list[str], object, float]:
    """HARD RULE: Pastikan teks selalu muat dalam `max_width` via auto-shrink & auto-wrap."""
    # 1) Coba 1 baris dengan auto-shrink hingga batas nyaman (72% dari target_px)
    single_min = max(min_px, target_px * 0.72)
    sz = target_px
    while sz >= single_min:
        f = load_welcome_font(int(round(sz)), weight=weight)
        tw, th = _measure_text_tracked(draw, text, f, letter_spacing)
        if tw <= max_width:
            return ([text], f, th)
        sz -= 1.5

    # 2) Bila masih lebih lebar dan max_lines >= 2, bungkus per kata secara rapi & auto-shrink bila perlu
    if max_lines >= 2 and " " in text:
        sz = min(target_px * 0.90, target_px)
        while sz >= min_px:
            f = load_welcome_font(int(round(sz)), weight=weight)
            words = text.split()
            lines = []
            cur = ""
            ok = True
            for word in words:
                cand = f"{cur} {word}".strip()
                cw, _ = _measure_text_tracked(draw, cand, f, letter_spacing)
                if cw <= max_width:
                    cur = cand
                else:
                    if cur:
                        lines.append(cur)
                    cur = word
                    w_single, _ = _measure_text_tracked(draw, word, f, letter_spacing)
                    if w_single > max_width:
                        ok = False
                        break
            if cur:
                lines.append(cur)
            if ok and len(lines) <= max_lines:
                _, lh = _measure_text_tracked(draw, "Ag", f, letter_spacing)
                return (lines, f, lh)
            sz -= 1.5

    # 3) Fallback keras: kecilkan terus hingga 1 baris dijamin muat 100%
    sz = max(min_px, single_min)
    while sz >= 9:
        f = load_welcome_font(int(round(sz)), weight=weight)
        tw, th = _measure_text_tracked(draw, text, f, letter_spacing)
        if tw <= max_width:
            return ([text], f, th)
        sz -= 1.0
    f = load_welcome_font(9, weight=weight)
    _, th = _measure_text_tracked(draw, text, f, letter_spacing)
    return ([text], f, th)


# ── Generator Latar Gelombang Organik & Hero Welcome Screen ───────

def render_home_background(width: int, height: int) -> Image.Image:
    """Render latar Welcome Screen: gradien #D6E6FF -> #3F6BFF -> #1B2F9E + gelombang organik jelas + dekorasi."""
    T = WELCOME_THEME
    w = max(320, int(width))
    h = max(240, int(height))
    key = ("welcome_bg_v2", w, h)
    cached = _cache_get(key)
    if cached is not None:
        return cached

    # 1. Gradien pusat terang #D6E6FF -> mid #3F6BFF -> tepi/bawah #1B2F9E
    gw, gh = max(320, w // 2), max(180, h // 2)
    yy, xx = np.mgrid[0:gh, 0:gw].astype(np.float32)
    nx = xx / max(gw - 1, 1)
    ny = yy / max(gh - 1, 1)

    # Kombinasi gradien vertikal + radial dari top-center agar persis seperti REFERENCE
    dx = (nx - 0.50) * 1.10
    dy = (ny - 0.30) * 1.18
    rad_dist = np.sqrt(dx * dx + dy * dy)
    t = np.clip(rad_dist * 0.78 + ny * 0.36, 0.0, 1.0) ** 1.15

    c_top = np.array(_hex_to_rgb(T["bg_top_center"]), dtype=np.float32)
    c_mid = np.array(_hex_to_rgb(T["bg_mid"]), dtype=np.float32)
    c_edge = np.array(_hex_to_rgb(T["bg_edge"]), dtype=np.float32)

    arr = np.zeros((gh, gw, 4), dtype=np.float32)
    arr[..., 3] = 255.0
    t1 = np.clip(t * 1.9, 0.0, 1.0)[..., None]
    t2 = np.clip((t - 0.48) * 1.92, 0.0, 1.0)[..., None]
    arr[..., :3] = (c_top * (1.0 - t1) + c_mid * t1) * (1.0 - t2) + c_edge * t2

    # Kilau lembut terang di belakang area logo & headline
    hero_glow = np.exp(-(((nx - 0.50) * 1.75) ** 2 + ((ny - 0.28) * 2.15) ** 2) * 1.9)
    _blend_layer(arr, hero_glow, (238, 246, 255), 0.72)

    pil_half = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGBA")

    # 2. Lapisan gelombang organik berbatas jelas (digambar di setengah resolusi -> 7x lebih cepat, kontur tetap tajam & lembut)
    c_wlight = _hex_to_rgb(T["wave_light"])
    c_wmid = _hex_to_rgb(T["wave_mid"])
    c_wdeep = _hex_to_rgb(T["wave_deep"])
    c_edge_rgb = _hex_to_rgb(T["bg_edge"])
    feather = max(0.8, min(gw, gh) * 0.0020)

    tl_outer = (
        [(0, 0), (gw * 0.25, 0)]
        + _sample_cubic_bezier((gw * 0.25, 0), (gw * 0.21, gh * 0.14), (gw * 0.11, gh * 0.13), (gw * 0.06, gh * 0.26))
        + _sample_cubic_bezier((gw * 0.06, gh * 0.26), (gw * 0.03, gh * 0.34), (gw * 0.04, gh * 0.44), (0, gh * 0.52))
        + [(0, 0)]
    )
    pil_half = _draw_soft_wave_polygon(pil_half, tl_outer, c_wlight + (165,), feather_px=feather)

    tl_inner = (
        [(0, 0), (gw * 0.18, 0)]
        + _sample_cubic_bezier((gw * 0.18, 0), (gw * 0.14, gh * 0.11), (gw * 0.05, gh * 0.09), (0, gh * 0.27))
        + [(0, 0)]
    )
    pil_half = _draw_soft_wave_polygon(pil_half, tl_inner, c_wmid + (225,), feather_px=feather)

    tr_outer = (
        [(gw * 0.67, 0), (gw, 0), (gw, gh * 0.30)]
        + _sample_cubic_bezier((gw, gh * 0.30), (gw * 0.96, gh * 0.12), (gw * 0.85, gh * 0.13), (gw * 0.76, gh * 0.08))
        + _sample_cubic_bezier((gw * 0.76, gh * 0.08), (gw * 0.71, gh * 0.05), (gw * 0.69, gh * 0.02), (gw * 0.67, 0))
    )
    pil_half = _draw_soft_wave_polygon(pil_half, tr_outer, c_wmid + (195,), feather_px=feather)

    tr_inner = (
        [(gw * 0.79, 0), (gw, 0), (gw, gh * 0.18)]
        + _sample_cubic_bezier((gw, gh * 0.18), (gw * 0.96, gh * 0.07), (gw * 0.88, gh * 0.08), (gw * 0.79, 0))
    )
    pil_half = _draw_soft_wave_polygon(pil_half, tr_inner, c_wdeep + (225,), feather_px=feather)

    r_hill = (
        [(gw, gh * 0.36)]
        + _sample_cubic_bezier((gw, gh * 0.36), (gw * 0.90, gh * 0.42), (gw * 0.88, gh * 0.64), (gw * 0.95, gh * 0.82))
        + [(gw, gh * 0.85), (gw, gh * 0.36)]
    )
    pil_half = _draw_soft_wave_polygon(pil_half, r_hill, c_wmid + (165,), feather_px=feather * 1.3)

    bot_1 = (
        [(0, gh * 0.78)]
        + _sample_cubic_bezier((0, gh * 0.78), (gw * 0.16, gh * 0.72), (gw * 0.25, gh * 0.89), (gw * 0.48, gh * 0.87))
        + _sample_cubic_bezier((gw * 0.48, gh * 0.87), (gw * 0.70, gh * 0.85), (gw * 0.84, gh * 0.78), (gw, gh * 0.80))
        + [(gw, gh), (0, gh)]
    )
    pil_half = _draw_soft_wave_polygon(pil_half, bot_1, c_wmid + (210,), feather_px=feather)

    bot_2 = (
        [(0, gh * 0.85)]
        + _sample_cubic_bezier((0, gh * 0.85), (gw * 0.14, gh * 0.80), (gw * 0.30, gh * 0.96), (gw * 0.56, gh * 0.91))
        + _sample_cubic_bezier((gw * 0.56, gh * 0.91), (gw * 0.78, gh * 0.87), (gw * 0.90, gh * 0.84), (gw, gh * 0.89))
        + [(gw, gh), (0, gh)]
    )
    pil_half = _draw_soft_wave_polygon(pil_half, bot_2, c_edge_rgb + (235,), feather_px=feather)

    bot_3 = (
        [(0, gh * 0.93)]
        + _sample_cubic_bezier((0, gh * 0.93), (gw * 0.18, gh * 0.89), (gw * 0.36, gh * 0.98), (gw * 0.62, gh * 0.94))
        + _sample_cubic_bezier((gw * 0.62, gh * 0.94), (gw * 0.82, gh * 0.91), (gw * 0.93, gh * 0.93), (gw, gh * 0.96))
        + [(gw, gh), (0, gh)]
    )
    pil_half = _draw_soft_wave_polygon(pil_half, bot_3, c_wdeep + (248,), feather_px=feather)

    pil_img = pil_half.resize((w, h), Image.BILINEAR)

    # 3. Dekorasi resolusi penuh tajam
    scale = min(w / float(T["ref_width"]), h / float(T["ref_height"]))
    draw = ImageDraw.Draw(pil_img)
    yellow_rgba = _hex_to_rgb(T["yellow"]) + (255,)
    sp_primary = _hex_to_rgb(T["sparkle_primary"]) + (245,)
    sp_light = _hex_to_rgb(T["sparkle_light"]) + (245,)

    if w >= 820:
        # Garis lengkung putus-putus anti-aliased (2x supersampled untuk kelengkungan tajam)
        dash_w = max(4, int(round(T["dashed_line_width"] * scale * 2.8)))
        left_box_w, left_box_h = int(w * 0.14), int(h * 0.16)
        l_ov = Image.new("RGBA", (left_box_w * 2, left_box_h * 2), (0, 0, 0, 0))
        ld = ImageDraw.Draw(l_ov)
        lx0, ly0 = int(w * 0.055), int(h * 0.15)
        curve_left = _sample_cubic_bezier(
            ((w * 0.080 - lx0) * 2, (h * 0.252 - ly0) * 2),
            ((w * 0.115 - lx0) * 2, (h * 0.268 - ly0) * 2),
            ((w * 0.145 - lx0) * 2, (h * 0.228 - ly0) * 2),
            ((w * 0.156 - lx0) * 2, (h * 0.182 - ly0) * 2),
            steps=32,
        )
        _draw_dashed_curve(
            ld,
            curve_left,
            dash_len=max(14, 26 * scale),
            gap_len=max(8, 14 * scale),
            width=dash_w,
            colors=((255, 255, 255, 245), (47, 107, 255, 240)),
        )
        pil_img.alpha_composite(l_ov.resize((left_box_w, left_box_h), Image.LANCZOS), (lx0, ly0))

        right_box_w, right_box_h = int(w * 0.18), int(h * 0.28)
        r_ov = Image.new("RGBA", (right_box_w * 2, right_box_h * 2), (0, 0, 0, 0))
        rd = ImageDraw.Draw(r_ov)
        rx0, ry0 = int(w * 0.81), int(h * 0.33)
        curve_right = _sample_cubic_bezier(
            ((w * 0.955 - rx0) * 2, (h * 0.355 - ry0) * 2),
            ((w * 0.865 - rx0) * 2, (h * 0.378 - ry0) * 2),
            ((w * 0.848 - rx0) * 2, (h * 0.495 - ry0) * 2),
            ((w * 0.870 - rx0) * 2, (h * 0.568 - ry0) * 2),
            steps=36,
        )
        _draw_dashed_curve(
            rd,
            curve_right,
            dash_len=max(16, 30 * scale),
            gap_len=max(12, 22 * scale),
            width=dash_w,
            colors=((255, 255, 255, 240), (186, 224, 255, 235)),
        )
        pil_img.alpha_composite(r_ov.resize((right_box_w, right_box_h), Image.LANCZOS), (rx0, ry0))
        draw = ImageDraw.Draw(pil_img)

        # Kamera outline besar kanan atas (~180px di 1080p, 40% opacity)
        out_cam_w = max(92, int(round(T["outline_camera_size"] * scale)))
        _draw_welcome_camera(pil_img, int(w * 0.902), int(h * 0.215), out_cam_w, -11, outline_only=True)

        # Polaroid kiri bertumpuk (rotasi +8 / -12 deg) + 3 guratan burst kuning bersih
        p_size = max(72, int(round(138 * scale)))
        _draw_polaroid(pil_img, int(w * 0.068), int(h * 0.428), p_size, 8)
        _draw_polaroid(pil_img, int(w * 0.104), int(h * 0.525), int(p_size * 0.96), -12)
        draw = ImageDraw.Draw(pil_img)
        _draw_clean_burst(
            draw,
            w * 0.118,
            h * 0.398,
            angles_deg=(-58, -32, -6),
            inner_r=max(14, 24 * scale),
            outer_r=max(28, 52 * scale),
            color=yellow_rgba,
            thickness=max(4, int(round(7 * scale))),
        )

        # Polaroid kanan bawah bertumpuk (rotasi +8 / -12 deg) + 3 guratan burst kuning bersih
        _draw_polaroid(pil_img, int(w * 0.885), int(h * 0.675), int(p_size * 0.84), 8)
        _draw_polaroid(pil_img, int(w * 0.925), int(h * 0.635), int(p_size * 0.92), -12)
        draw = ImageDraw.Draw(pil_img)
        _draw_clean_burst(
            draw,
            w * 0.946,
            h * 0.562,
            angles_deg=(-92, -64, -36),
            inner_r=max(13, 22 * scale),
            outer_r=max(27, 48 * scale),
            color=yellow_rgba,
            thickness=max(4, int(round(6.5 * scale))),
        )

        # Sparkles 4-sudut (24-40px) di #2F6BFF & #7CC4FF
        _draw_curved_sparkle(draw, w * 0.785, h * 0.172, max(20, 40 * scale), sp_primary)
        _draw_curved_sparkle(draw, w * 0.854, h * 0.402, max(18, 34 * scale), sp_primary)
        _draw_curved_sparkle(draw, w * 0.138, h * 0.698, max(20, 38 * scale), sp_light)
        _draw_curved_sparkle(draw, w * 0.818, h * 0.728, max(14, 24 * scale), sp_light)

    return _cache_put(key, pil_img.convert("RGB"))


def render_welcome_hero_scene(width: int, height: int) -> tuple[Image.Image, dict]:
    """Render komposisi lengkap Welcome background + Baloo 2 hero header + pil pertanyaan kaca.

    Mengembalikan `(pil_rgb_image, layout_metrics)` agar posisi kartu CTA selalu sinkron presisi.
    """
    T = WELCOME_THEME
    w = max(320, int(width))
    h = max(240, int(height))
    scale = min(w / float(T["ref_width"]), h / float(T["ref_height"]))

    bg = render_home_background(w, h).convert("RGBA")
    draw = ImageDraw.Draw(bg)

    cx = w / 2.0
    logo_col = _hex_to_rgb(T["logo_color"]) + (255,)
    sub_col = _hex_to_rgb(T["subtitle_color"]) + (255,)
    yellow_col = _hex_to_rgb(T["yellow"]) + (255,)

    # ── 1. Logo "FotoSkuy" (96px, Baloo 2 ExtraBold 800, #14206B) + Kamera ~110px + Swoosh kuning ──
    logo_font = load_welcome_font(int(round(T["logo_size"] * scale)), weight=T["logo_weight"])
    logo_text = "FotoSkuy"
    lbb = draw.textbbox((0, 0), logo_text, font=logo_font)
    logo_w, logo_h = lbb[2] - lbb[0], lbb[3] - lbb[1]

    cam_w = max(58, int(round(T["logo_camera_size"] * scale)))
    cam_gap = max(14, int(round(26 * scale)))
    group_w = cam_w + cam_gap + logo_w
    group_x0 = cx - group_w / 2.0

    logo_cy = h * 0.168
    cam_cx = int(group_x0 + cam_w * 0.50)
    cam_cy = int(logo_cy + 4 * scale)
    _draw_welcome_camera(bg, cam_cx, cam_cy, cam_w, 12, outline_only=False)
    draw = ImageDraw.Draw(bg)

    # 3 guratan flash kuning di sudut kanan atas kamera logo
    _draw_clean_burst(
        draw,
        cam_cx + cam_w * 0.44,
        cam_cy - cam_w * 0.30,
        angles_deg=(-82, -52, -22),
        inner_r=max(9, 16 * scale),
        outer_r=max(20, 36 * scale),
        color=yellow_col,
        thickness=max(4, int(round(7 * scale))),
    )

    logo_x = group_x0 + cam_w + cam_gap - lbb[0]
    logo_y = logo_cy - logo_h / 2.0 - lbb[1]
    # Soft white halo halus di balik teks logo agar tajam di atas gradien
    draw.text((logo_x, logo_y + max(1, int(3 * scale))), logo_text, font=logo_font, fill=(255, 255, 255, 110))
    draw.text((logo_x, logo_y), logo_text, font=logo_font, fill=logo_col)

    # Garis lengkung kuning mulus meruncing (2x supersampled tapered polygon, tanpa titik patah)
    arc_x0 = group_x0 + cam_w + cam_gap + logo_w * 0.05
    arc_x1 = group_x0 + cam_w + cam_gap + logo_w * 0.78
    arc_w_px = max(80, int(round(arc_x1 - arc_x0)) + 24)
    arc_h_px = max(24, int(round(44 * scale)))
    arc_ov = Image.new("RGBA", (arc_w_px * 2, arc_h_px * 2), (0, 0, 0, 0))
    ad = ImageDraw.Draw(arc_ov)
    upper_pts, lower_pts = [], []
    span_w = (arc_x1 - arc_x0) * 2
    base_y = arc_h_px * 2 * 0.78
    lift_2x = max(14.0, 28.0 * scale)
    for i in range(41):
        t = i / 40.0
        px = 24 + span_w * t
        cy_a = base_y - lift_2x * math.sin(t * math.pi)
        half_thick = max(2.0, (2.0 + 14.0 * (math.sin(t * math.pi) ** 0.85)) * scale)
        upper_pts.append((px, cy_a - half_thick))
        lower_pts.append((px, cy_a + half_thick * 0.85))
    ad.polygon(upper_pts + list(reversed(lower_pts)), fill=yellow_col)
    bg.alpha_composite(
        arc_ov.resize((arc_w_px, arc_h_px), Image.LANCZOS),
        (int(round(arc_x0)) - 12, int(round(logo_cy + logo_h * 0.56 - arc_h_px * 0.78))),
    )
    draw = ImageDraw.Draw(bg)

    # ── 2. Headline "Welcome to FotoSkuy!" (56px, Baloo 2 800) + 2 guratan spark kuning terpisah ──
    head_font = load_welcome_font(int(round(T["headline_size"] * scale)), weight=T["headline_weight"])
    head_text = "Welcome to FotoSkuy!"
    hbb = draw.textbbox((0, 0), head_text, font=head_font)
    head_w, head_h = hbb[2] - hbb[0], hbb[3] - hbb[1]
    head_cy = h * 0.304
    head_x = cx - head_w / 2.0 - hbb[0]
    head_y = head_cy - head_h / 2.0 - hbb[1]
    draw.text((head_x, head_y + max(1, int(2 * scale))), head_text, font=head_font, fill=(255, 255, 255, 110))
    draw.text((head_x, head_y), head_text, font=head_font, fill=logo_col)

    # 2 guratan spark kuning tebal terpisah bersih memancar keluar (kiri & kanan headline)
    spark_thick = max(6, int(round(13 * scale)))
    _draw_clean_burst(
        draw,
        cx - head_w / 2.0 - 4 * scale,
        head_cy + 12 * scale,
        angles_deg=(196, 228),
        inner_r=max(20, 38 * scale),
        outer_r=max(46, 88 * scale),
        color=yellow_col,
        thickness=spark_thick,
    )
    _draw_clean_burst(
        draw,
        cx + head_w / 2.0 + 4 * scale,
        head_cy + 12 * scale,
        angles_deg=(-48, -16),
        inner_r=max(20, 38 * scale),
        outer_r=max(46, 88 * scale),
        color=yellow_col,
        thickness=spark_thick,
    )

    # ── 3. Subtitle "Software Photobooth terseru sedunia." (24px, Baloo 2 600, #1E3A9E) ──
    sub_font = load_welcome_font(int(round(T["subtitle_size"] * scale)), weight=T["subtitle_weight"])
    sub_text = "Software Photobooth terseru sedunia."
    sbb = draw.textbbox((0, 0), sub_text, font=sub_font)
    sub_w, sub_h = sbb[2] - sbb[0], sbb[3] - sbb[1]
    sub_cy = h * 0.368
    draw.text((cx - sub_w / 2.0 - sbb[0], sub_cy - sub_h / 2.0 - sbb[1]), sub_text, font=sub_font, fill=sub_col)

    # ── 4. Glass Question Pill (22px, 600, white 40%, border 1.5px #8FB4FF, radius 999px) ──
    card_w = int(round(T["card_width"] * scale))
    card_h = int(round(T["card_height"] * scale))
    card_gap = int(round(T["card_gap"] * scale))
    total_cards_w = card_w * 2 + card_gap

    pill_font = load_welcome_font(int(round(T["pill_text_size"] * scale)), weight=T["pill_text_weight"])
    pill_text = "Apakah anda ingin foto sendiri atau bersama teman?"
    pbb = draw.textbbox((0, 0), pill_text, font=pill_font)
    ptw, pth = pbb[2] - pbb[0], pbb[3] - pbb[1]

    pill_w = min(int(w * 0.84), max(int(ptw + 88 * scale), int(total_cards_w * 0.94)))
    pill_h = max(36, int(round(max(pth + 26 * scale, 58 * scale))))
    pill_cy = h * 0.448
    px0 = int(round(cx - pill_w / 2.0))
    py0 = int(round(pill_cy - pill_h / 2.0))

    # Bayangan kaca tipis di bawah pil
    pill_sh = Image.new("RGBA", bg.size, (0, 0, 0, 0))
    psd = ImageDraw.Draw(pill_sh)
    psd.rounded_rectangle(
        (px0, py0 + max(2, int(4 * scale)), px0 + pill_w, py0 + pill_h + max(2, int(4 * scale))),
        radius=pill_h // 2,
        fill=(20, 32, 107, 36),
    )
    pill_sh = pill_sh.filter(ImageFilter.GaussianBlur(radius=max(3, int(7 * scale))))
    bg = Image.alpha_composite(bg, pill_sh)

    # Badan pil kaca transparan (white 40% + border 1.5px #8FB4FF)
    pill_layer = Image.new("RGBA", bg.size, (0, 0, 0, 0))
    pld = ImageDraw.Draw(pill_layer)
    pld.rounded_rectangle(
        (px0, py0, px0 + pill_w, py0 + pill_h),
        radius=pill_h // 2,
        fill=T["pill_fill_rgba"],
        outline=_hex_to_rgb(T["pill_border_color"]) + (245,),
        width=max(1, int(round(T["pill_border_width"] * max(1.0, scale * 1.1)))),
    )
    bg = Image.alpha_composite(bg, pill_layer)

    draw = ImageDraw.Draw(bg)
    draw.text(
        (cx - ptw / 2.0 - pbb[0], pill_cy - pth / 2.0 - pbb[1]),
        pill_text,
        font=pill_font,
        fill=_hex_to_rgb(T["pill_text_color"]) + (255,),
    )

    cards_cy = int(round(h * 0.678))
    metrics = {
        "scale": scale,
        "card_w": card_w,
        "card_h": card_h,
        "card_gap": card_gap,
        "cards_cy": cards_cy,
        "solo_cx": int(round(cx - card_w / 2.0 - card_gap / 2.0)),
        "group_cx": int(round(cx + card_w / 2.0 + card_gap / 2.0)),
    }
    return bg.convert("RGB"), metrics


def render_welcome_cta_card(
    card_w: int,
    card_h: int,
    scale: float,
    variant: str = "solo",
    hovered: bool = False,
) -> tuple[Image.Image, int, int]:
    """Render kartu CTA lengkap (glossy gradient, shadow 0 20px 40px, ikon kiri, teks Baloo 2 anti-overflow).

    Mengembalikan `(rgba_image, pad_x, pad_top)` agar posisi kanvas tepat di `card_rect`.
    """
    T = WELCOME_THEME
    w, h = max(220, int(card_w)), max(130, int(card_h))
    sc = round(scale, 3)
    key = ("welcome_cta_v2", w, h, sc, variant, hovered)
    cached = _cache_get(key)
    pad_x = max(24, int(round(38 * scale)))
    pad_top = max(14, int(round(22 * scale)))
    pad_bot = max(36, int(round(58 * scale)))
    if cached is not None:
        return cached, pad_x, pad_top

    total_w = w + pad_x * 2
    total_h = h + pad_top + pad_bot
    radius = max(16, int(round(T["card_radius"] * scale)))
    pad_in = max(16, int(round(T["card_padding"] * scale)))

    if variant == "solo":
        top_rgb = _hex_to_rgb(T["solo_grad_top"])
        bot_rgb = _hex_to_rgb(T["solo_grad_bot"])
        label_txt = T["solo_label"]
        title_txt = T["solo_title"]
        sub_txt = T["solo_sub"]
        cta_txt = T["solo_cta"]
        border_rgb = (182, 222, 255) if hovered else (136, 194, 255)
    else:
        top_rgb = _hex_to_rgb(T["group_grad_top"])
        bot_rgb = _hex_to_rgb(T["group_grad_bot"])
        label_txt = T["group_label"]
        title_txt = T["group_title"]
        sub_txt = T["group_sub"]
        cta_txt = T["group_cta"]
        border_rgb = (255, 206, 226) if hovered else (255, 170, 202)

    if hovered:
        top_rgb = tuple(min(255, c + 14) for c in top_rgb)
        bot_rgb = tuple(min(255, c + 12) for c in bot_rgb)

    out = Image.new("RGBA", (total_w, total_h), (0, 0, 0, 0))

    # 1. Bayangan lembut (normal: 0 20px 40px rgba(20,32,107,0.25); hover: lebih dalam)
    sh = Image.new("RGBA", (total_w, total_h), (0, 0, 0, 0))
    sd = ImageDraw.Draw(sh)
    sh_off = int(round((T["card_hover_shadow_offset_y"] if hovered else T["card_shadow_offset_y"]) * scale))
    sh_blur = max(6, int(round((T["card_hover_shadow_blur"] if hovered else T["card_shadow_blur"]) * scale)))
    sh_col = T["card_hover_shadow_rgba"] if hovered else T["card_shadow_rgba"]
    sd.rounded_rectangle(
        (pad_x + 2, pad_top + sh_off, pad_x + w - 2, pad_top + h + sh_off),
        radius=radius,
        fill=sh_col,
    )
    sh = sh.filter(ImageFilter.GaussianBlur(radius=sh_blur))
    out = Image.alpha_composite(out, sh)

    # 2. Badan kartu glossy bergradien halus + highlight lengkung & diagonal lembut (seperti REFERENCE)
    gw, gh = max(64, w // 2), max(40, h // 2)
    yy, xx = np.mgrid[0:gh, 0:gw].astype(np.float32)
    nx = xx / max(gw - 1, 1)
    ny = yy / max(gh - 1, 1)
    t_grad = np.clip(ny * 0.88 + nx * 0.12, 0.0, 1.0)[..., None]

    arr = np.zeros((gh, gw, 4), dtype=np.float32)
    arr[..., :3] = np.array(top_rgb, dtype=np.float32) * (1.0 - t_grad) + np.array(bot_rgb, dtype=np.float32) * t_grad
    arr[..., 3] = 255.0

    # Kilau diagonal halus (bukan potongan tajam!) + lengkungan glossy sudut kiri-atas & kiri-bawah
    diag_band = np.exp(-(((nx * 0.72 + ny * 0.55) - 0.36) * 3.1) ** 2)
    _blend_layer(arr, diag_band, (255, 255, 255), 0.16 if hovered else 0.11)
    tl_arc = 1.0 - np.hypot((nx - 0.02) * 2.4, (ny - 0.04) * 2.2)
    _blend_layer(arr, np.clip(tl_arc * 5.0, 0.0, 1.0), (255, 255, 255), 0.22 if hovered else 0.16)
    bl_arc = 1.0 - np.hypot((nx - 0.06) * 3.2, (ny - 1.02) * 3.0)
    _blend_layer(arr, np.clip(bl_arc * 9.0, 0.0, 1.0), (255, 255, 255), 0.16)

    card_img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGBA").resize((w, h), Image.BILINEAR)

    # Mask sudut membulat 2x supersampled (radius 32px)
    s = 2
    mask = Image.new("L", (w * s, h * s), 0)
    md = ImageDraw.Draw(mask)
    md.rounded_rectangle((2, 2, w * s - 3, h * s - 3), radius=radius * s, fill=255)
    card_img.putalpha(mask.resize((w, h), Image.LANCZOS))

    # Garis tepi kaca tipis
    b_layer = Image.new("RGBA", (w * s, h * s), (0, 0, 0, 0))
    bd = ImageDraw.Draw(b_layer)
    bd.rounded_rectangle((3, 3, w * s - 4, h * s - 4), radius=radius * s, outline=border_rgb + (210,), width=4)
    card_img = Image.alpha_composite(card_img, b_layer.resize((w, h), Image.LANCZOS))

    # 3. Ikon lingkaran di sisi kiri kartu (person / two persons) dengan padding 32px
    icon_d = max(56, int(round(112 * scale)))
    icon_r = icon_d // 2
    icon_cx = pad_in + icon_r
    icon_cy = h // 2

    icon_ov = Image.new("RGBA", (w * s, h * s), (0, 0, 0, 0))
    idraw = ImageDraw.Draw(icon_ov)
    bcx, bcy, br = icon_cx * s, icon_cy * s, icon_r * s
    idraw.ellipse(
        (bcx - br, bcy - br, bcx + br, bcy + br),
        fill=(255, 255, 255, 58 if hovered else 46),
        outline=(255, 255, 255, 165),
        width=max(3, int(round(4 * scale))),
    )
    if variant == "solo":
        hr = int(br * 0.28)
        idraw.ellipse((bcx - hr, bcy - int(br * 0.46), bcx + hr, bcy - int(br * 0.46) + hr * 2), fill=(255, 255, 255, 248))
        sw, sh_b = int(br * 0.54), int(br * 0.44)
        idraw.pieslice((bcx - sw, bcy + int(br * 0.04), bcx + sw, bcy + int(br * 0.04) + sh_b * 2), 180, 360, fill=(255, 255, 255, 248))
        _draw_curved_sparkle(idraw, bcx + br * 0.72, bcy - br * 0.68, br * 0.46, _hex_to_rgb(T["yellow"]) + (255,))
    else:
        hr = int(br * 0.22)
        for sign, alpha in ((-0.25, 250), (0.25, 232)):
            px = bcx + int(br * sign)
            py = bcy - int(br * 0.34)
            idraw.ellipse((px - hr, py - hr, px + hr, py + hr), fill=(255, 255, 255, alpha))
            sw, sh_b = int(br * 0.37), int(br * 0.40)
            idraw.pieslice((px - sw, bcy + int(br * 0.02), px + sw, bcy + int(br * 0.02) + sh_b * 2), 180, 360, fill=(255, 255, 255, alpha))
        _draw_curved_sparkle(idraw, bcx, bcy - br * 0.76, br * 0.44, _hex_to_rgb(T["yellow"]) + (255,))

    card_img = Image.alpha_composite(card_img, icon_ov.resize((w, h), Image.LANCZOS))

    # 4. Kolom teks sisi kanan — HARD RULE: padding 32px semua sisi, auto-shrink/wrap, 0 overflow!
    draw = ImageDraw.Draw(card_img)
    col_x = pad_in + icon_d + max(14, int(round(24 * scale)))
    max_text_w = max(80.0, float(w - pad_in - col_x))

    label_spacing = max(0.5, T["card_label_spacing"] * scale)
    label_lines, label_font, label_h = _fit_text_block(
        draw, label_txt, max_text_w, T["card_label_size"] * scale, 10.0 * scale, weight=800, max_lines=1, letter_spacing=label_spacing
    )
    title_lines, title_font, title_h = _fit_text_block(
        draw, title_txt, max_text_w, T["card_title_size"] * scale, 18.0 * scale, weight=800, max_lines=2, letter_spacing=0.0
    )
    sub_lines, sub_font, sub_h = _fit_text_block(
        draw, sub_txt, max_text_w, T["card_sub_size"] * scale, 11.0 * scale, weight=600, max_lines=2, letter_spacing=0.0
    )
    cta_lines, cta_font, cta_th = _fit_text_block(
        draw, cta_txt, max_text_w - 28 * scale, T["card_cta_size"] * scale, 11.0 * scale, weight=700, max_lines=1
    )
    cta_tw, _ = _measure_text_tracked(draw, cta_lines[0], cta_font)

    title_line_gap = max(2.0, 4.0 * scale)
    sub_line_gap = max(2.0, 3.0 * scale)
    gap_1 = max(4.0, 8.0 * scale)
    gap_2 = max(6.0, 10.0 * scale)
    gap_3 = max(12.0, 20.0 * scale)
    cta_h = max(30, int(round(cta_th + 20 * scale)))
    cta_w = min(int(max_text_w), max(int(cta_tw + 38 * scale), int(124 * scale)))

    title_block_h = len(title_lines) * title_h + max(0, len(title_lines) - 1) * title_line_gap
    sub_block_h = len(sub_lines) * sub_h + max(0, len(sub_lines) - 1) * sub_line_gap
    total_content_h = label_h + gap_1 + title_block_h + gap_2 + sub_block_h + gap_3 + cta_h

    # Pusatkan vertikal di dalam area padding 32px
    cur_y = max(float(pad_in), (h - total_content_h) / 2.0)

    # Gambar Label ("SOLO MODE" / "GROUP • PLAY TOGETHER") dengan soft drop shadow agar kontras di kartu pink maupun biru
    l_bb = draw.textbbox((0, 0), label_lines[0], font=label_font)
    _draw_text_tracked(
        draw,
        col_x,
        cur_y - l_bb[1] + max(1, int(round(1.5 * scale))),
        label_lines[0],
        label_font,
        (20, 32, 107, 95),
        letter_spacing=label_spacing,
    )
    _draw_text_tracked(
        draw,
        col_x,
        cur_y - l_bb[1],
        label_lines[0],
        label_font,
        _hex_to_rgb(T["yellow"]) + (255,),
        letter_spacing=label_spacing,
    )
    cur_y += label_h + gap_1

    # Gambar Title ("Foto Sendiri" / "Foto Bareng Teman") — dijamin 100% di dalam batas kartu!
    for ln in title_lines:
        t_bb = draw.textbbox((0, 0), ln, font=title_font)
        draw.text((col_x - t_bb[0], cur_y - t_bb[1]), ln, font=title_font, fill=(255, 255, 255, 255))
        cur_y += title_h + title_line_gap
    cur_y = cur_y - title_line_gap + gap_2

    # Gambar Subtitle (white 85%)
    for ln in sub_lines:
        s_bb = draw.textbbox((0, 0), ln, font=sub_font)
        draw.text((col_x - s_bb[0], cur_y - s_bb[1]), ln, font=sub_font, fill=(255, 255, 255, T["card_sub_alpha"]))
        cur_y += sub_h + sub_line_gap
    cur_y = cur_y - sub_line_gap + gap_3

    # Gambar tombol glass pill ("Mulai Solo →" / "Buat Room →") sejajar rapi dengan col_x
    btn_x0 = int(round(col_x))
    btn_y0 = int(round(min(cur_y, h - pad_in - cta_h)))
    btn_layer = Image.new("RGBA", card_img.size, (0, 0, 0, 0))
    bdraw = ImageDraw.Draw(btn_layer)
    bdraw.rounded_rectangle(
        (btn_x0, btn_y0, btn_x0 + cta_w, btn_y0 + cta_h),
        radius=cta_h // 2,
        fill=(255, 255, 255, 78 if hovered else 54),
        outline=(255, 255, 255, 190 if hovered else 145),
        width=max(1, int(round(1.5 * scale))),
    )
    card_img = Image.alpha_composite(card_img, btn_layer)
    draw = ImageDraw.Draw(card_img)
    c_bb = draw.textbbox((0, 0), cta_lines[0], font=cta_font)
    ctw = c_bb[2] - c_bb[0]
    cth = c_bb[3] - c_bb[1]
    draw.text(
        (btn_x0 + (cta_w - ctw) / 2.0 - c_bb[0], btn_y0 + (cta_h - cth) / 2.0 - c_bb[1]),
        cta_lines[0],
        font=cta_font,
        fill=(255, 255, 255, 255),
    )

    out.alpha_composite(card_img, (pad_x, pad_top))
    _cache_put(key, out)
    return out, pad_x, pad_top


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
