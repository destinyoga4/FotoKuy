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
import ctypes
import math
import os
import sys
import tkinter as tk
from typing import Optional

import customtkinter as ctk
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps, ImageTk


# ── Palet Warna Terpadu FotoSkuy (Deep Studio Sapphire Blue) ──────
BG_DARK = "#070e1c"           # Deep midnight navy — tenang & nyaman di mata
BG_MID = "#0c172b"            # Header / sidebar / panel studio
BG_CARD = "#111f38"           # Kartu utama (template, kontrol, QR)
BG_SURFACE = "#182b4d"        # Permukaan tombol sekunder / chip
BG_SURFACE_HOVER = "#213a66"  # Hover permukaan biru lembut
BG_INPUT = "#091326"          # Kolom input (search, nama, timer)

BORDER = "#1e3356"            # Garis tepi tipis & elegan (1px)
BORDER_GLOW = "#3b82f6"       # Garis tepi aktif / hover biru terang
BORDER_DASHED = "#38bdf8"     # Garis tepi putus-putus sky-blue untuk Buat Template

FG_TEXT = "#f8fafc"           # Teks utama putih bersih
FG_SOFT = "#cbd5e1"           # Teks sekunder kontras nyaman
FG_MUTED = "#7f96b8"          # Teks label kecil / keterangan
FG_DARK = "#071021"           # Teks gelap di atas aksen terang

BLUE = "#2563eb"              # Biru studio dominan (aksi utama)
BLUE_HOVER = "#3b82f6"        # Hover biru terang
BLUE_LIGHT = "#60a5fa"        # Biru lembut untuk highlight teks
CYAN = "#38bdf8"              # Sky-blue aksen brand & badge

ACCENT = "#e11d48"            # Merah rose halus — khusus tombol Batal / destruktif
ACCENT_HOVER = "#f43f5e"

GREEN = "#10b981"             # Emerald tenang (status siap / terhubung / tersimpan)
GREEN_HOVER = "#34d399"

ORANGE = "#f59e0b"            # Amber hangat (countdown / menunggu / retake)
YELLOW = "#fbbf24"

INDIGO = "#4f46e5"
INDIGO_HOVER = "#6366f1"

# Token kompatibilitas untuk teks Home
HOME_TEXT_DARK = "#f8fafc"
HOME_SUB_DARK = "#94a3b8"
HOME_PILL_BG = "#10203d"
HOME_PILL_BORDER = "#243d68"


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


def _win32_redraw_widget(widget):
    """Paksa Windows GDI me-repaint seluruh child HWND di dalam widget tanpa flicker."""
    if sys.platform != "win32" or not _widget_exists(widget):
        return
    try:
        hwnd = widget.winfo_id()
        if hwnd:
            # RDW_INVALIDATE (0x0001) | RDW_ALLCHILDREN (0x0080) | RDW_UPDATENOW (0x0100)
            ctypes.windll.user32.RedrawWindow(hwnd, None, None, 0x0181)
    except Exception:
        pass


def _flush_scroll_entry(entry: dict):
    """Terapkan akumulasi scroll sekali per frame (~60fps) agar bebas ghosting."""
    entry["flush_after"] = None
    custom_target = entry.get("custom_target")
    if custom_target is not None:
        if not _widget_exists(custom_target):
            return
        dx = entry["accum_x"]
        dy = entry["accum_y"]
        entry["accum_x"] = 0.0
        entry["accum_y"] = 0.0
        if dx != 0.0 or dy != 0.0:
            try:
                moved = custom_target.scroll_by_pixels(dx, dy)
            except tk.TclError:
                return
            if moved:
                on_scroll = entry.get("on_scroll")
                if on_scroll:
                    try:
                        on_scroll()
                    except Exception:
                        pass
        return

    canvas: tk.Canvas = entry["canvas"]
    if not _widget_exists(canvas):
        return

    moved = False
    try:
        if entry["accum_y"] != 0.0 and canvas.yview() != (0.0, 1.0):
            steps_y = int(entry["accum_y"])
            if steps_y != 0:
                entry["accum_y"] -= steps_y
                canvas.yview_scroll(steps_y, "units")
                moved = True
        else:
            entry["accum_y"] = 0.0

        if entry["accum_x"] != 0.0 and canvas.xview() != (0.0, 1.0):
            steps_x = int(entry["accum_x"])
            if steps_x != 0:
                entry["accum_x"] -= steps_x
                canvas.xview_scroll(steps_x, "units")
                moved = True
        else:
            entry["accum_x"] = 0.0
    except tk.TclError:
        return

    if moved:
        try:
            canvas.update_idletasks()
        except tk.TclError:
            pass
        if entry.get("coalesce"):
            _win32_redraw_widget(canvas)
        on_scroll = entry.get("on_scroll")
        if on_scroll:
            try:
                on_scroll()
            except Exception:
                pass


def _apply_scroll_px(entry: dict, px_x: float = 0.0, px_y: float = 0.0):
    """Terapkan perpindahan scroll dalam piksel halus dengan akumulator sub-piksel."""
    custom_target = entry.get("custom_target")
    if custom_target is not None:
        if not _widget_exists(custom_target):
            return
        if px_y != 0.0:
            entry["accum_y"] += px_y
        if px_x != 0.0:
            entry["accum_x"] += px_x
        if entry.get("flush_after") is None and (abs(entry["accum_y"]) >= 0.5 or abs(entry["accum_x"]) >= 0.5):
            try:
                entry["flush_after"] = custom_target.after(12, lambda e=entry: _flush_scroll_entry(e))
            except tk.TclError:
                pass
        return

    canvas: tk.Canvas = entry["canvas"]
    orientation: str = entry["orientation"]

    # Jika scroller khusus horizontal dan user scroll vertikal, alihkan delta Y ke sumbu X
    if orientation == "horizontal" and px_x == 0.0 and px_y != 0.0:
        px_x, px_y = px_y, 0.0
    elif px_y != 0.0 and canvas.yview() == (0.0, 1.0) and canvas.xview() != (0.0, 1.0) and px_x == 0.0:
        px_x, px_y = px_y, 0.0

    if entry.get("coalesce"):
        if px_y != 0.0 and canvas.yview() != (0.0, 1.0):
            entry["accum_y"] += px_y
        if px_x != 0.0 and canvas.xview() != (0.0, 1.0):
            entry["accum_x"] += px_x
        if entry.get("flush_after") is None and (abs(entry["accum_y"]) >= 1.0 or abs(entry["accum_x"]) >= 1.0):
            try:
                entry["flush_after"] = canvas.after(16, lambda e=entry: _flush_scroll_entry(e))
            except tk.TclError:
                pass
        return

    moved = False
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
        try:
            canvas.update_idletasks()
        except tk.TclError:
            pass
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


class TearFreeScrollFrame(ctk.CTkFrame):
    """
    Container scroll vertikal bebas tearing/smearing untuk Windows Tk 9.0 + CustomTkinter.

    Menggantikan `CTkScrollableFrame` (yang memakai `tk.Canvas.yview()` -> Win32 `ScrollWindowEx`
    `BitBlt` sehingga sering menggandakan/mengiris kartu bersarang saat di-scroll sambil live video).
    Container ini memotong area pandang lewat native `tk.Frame` viewport dan memindahkan frame
    konten secara atomik melalui `place(x=0, y=-offset, relwidth=1.0)` + `CTkScrollbar`.
    """

    def __init__(
        self,
        master,
        fg_color: str = BG_MID,
        scrollbar_fg_color: str = BG_MID,
        scrollbar_button_color: str = BORDER,
        scrollbar_button_hover_color: str = BLUE,
        on_scroll=None,
        **kwargs,
    ):
        super().__init__(master, fg_color=fg_color, corner_radius=0, **kwargs)
        self._bg_hex = fg_color if isinstance(fg_color, str) else BG_MID
        self._on_scroll_cb = on_scroll
        self._scroll_y: float = 0.0
        self._sync_after = None
        self._redraw_after = None

        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=0)

        self._viewport = tk.Frame(
            self,
            bg=self._bg_hex,
            highlightthickness=0,
            bd=0,
        )
        self._viewport.grid(row=0, column=0, sticky="nsew")
        self._viewport.pack_propagate(False)
        self._viewport.grid_propagate(False)

        self._scrollbar = ctk.CTkScrollbar(
            self,
            orientation="vertical",
            command=self._on_scrollbar_cmd,
            fg_color=scrollbar_fg_color,
            button_color=scrollbar_button_color,
            button_hover_color=scrollbar_button_hover_color,
        )
        self._scrollbar.grid(row=0, column=1, sticky="ns", padx=(0, 2), pady=4)

        self.content = ctk.CTkFrame(
            self._viewport,
            fg_color=fg_color,
            corner_radius=0,
        )
        tk.Widget.place(self.content, x=0, y=0, relwidth=1.0)

        self._viewport.bind("<Configure>", self._schedule_sync, add="+")
        self.content.bind("<Configure>", self._schedule_sync, add="+")
        self.bind("<Destroy>", self._on_destroy, add="+")
        self._schedule_sync()

    def _on_destroy(self, event=None):
        if event is not None and event.widget is not self:
            return
        for attr in ("_sync_after", "_redraw_after"):
            aid = getattr(self, attr, None)
            if aid is not None:
                try:
                    self.after_cancel(aid)
                except tk.TclError:
                    pass
                setattr(self, attr, None)

    def _metrics(self) -> tuple[int, int, int]:
        try:
            vh = max(1, int(self._viewport.winfo_height()))
            ch = max(1, int(self.content.winfo_reqheight()))
        except tk.TclError:
            return 1, 1, 0
        max_scroll = max(0, ch - vh)
        return vh, ch, max_scroll

    def _schedule_sync(self, _event=None):
        if self._sync_after is not None:
            return
        try:
            self._sync_after = self.after(15, self.refresh_layout)
        except tk.TclError:
            pass

    def _schedule_settled_redraw(self):
        if sys.platform != "win32":
            return
        if self._redraw_after is not None:
            try:
                self.after_cancel(self._redraw_after)
            except tk.TclError:
                pass
        try:
            self._redraw_after = self.after(45, self._run_settled_redraw)
        except tk.TclError:
            self._redraw_after = None

    def _run_settled_redraw(self):
        self._redraw_after = None
        _win32_redraw_widget(self._viewport)

    def refresh_layout(self):
        """Sinkronkan batas scroll & posisi thumb scrollbar saat ukuran/isi berubah."""
        self._sync_after = None
        if not _widget_exists(self) or not _widget_exists(self._viewport) or not _widget_exists(self.content):
            return
        vh, ch, max_scroll = self._metrics()
        clamped = max(0.0, min(float(max_scroll), self._scroll_y))
        self._scroll_y = clamped
        try:
            tk.Widget.place(self.content, x=0, y=-int(round(self._scroll_y)), relwidth=1.0)
            if max_scroll <= 0 or ch <= vh:
                self._scrollbar.set(0.0, 1.0)
            else:
                first = self._scroll_y / float(ch)
                last = min(1.0, (self._scroll_y + float(vh)) / float(ch))
                self._scrollbar.set(first, last)
        except tk.TclError:
            pass

    def _apply_scroll_y(self, new_y: float) -> bool:
        if not _widget_exists(self) or not _widget_exists(self._viewport) or not _widget_exists(self.content):
            return False
        vh, ch, max_scroll = self._metrics()
        if max_scroll <= 0:
            if self._scroll_y != 0.0:
                self._scroll_y = 0.0
                self.refresh_layout()
            return False

        clamped = max(0.0, min(float(max_scroll), float(new_y)))
        old_px = int(round(self._scroll_y))
        new_px = int(round(clamped))
        self._scroll_y = clamped
        if new_px == old_px:
            return False

        try:
            tk.Widget.place(self.content, x=0, y=-new_px, relwidth=1.0)
            first = clamped / float(ch)
            last = min(1.0, (clamped + float(vh)) / float(ch))
            self._scrollbar.set(first, last)
            self._viewport.update_idletasks()
        except tk.TclError:
            return False

        self._schedule_settled_redraw()
        if self._on_scroll_cb:
            try:
                self._on_scroll_cb()
            except Exception:
                pass
        return True

    def scroll_by_pixels(self, _px_x: float = 0.0, px_y: float = 0.0) -> bool:
        """Geser posisi vertikal dalam satuan piksel (dipanggil oleh bind_smooth_scroll)."""
        if px_y == 0.0:
            return False
        return self._apply_scroll_y(self._scroll_y + px_y)

    def _on_scrollbar_cmd(self, action: str, *args):
        vh, ch, max_scroll = self._metrics()
        if max_scroll <= 0:
            return
        if action == "moveto" and args:
            try:
                frac = float(args[0])
            except ValueError:
                return
            self._apply_scroll_y(frac * float(ch))
        elif action == "scroll" and len(args) >= 2:
            try:
                amount = int(args[0])
            except ValueError:
                return
            what = str(args[1]).lower()
            step = float(vh) * 0.85 if what.startswith("page") else 42.0
            self._apply_scroll_y(self._scroll_y + amount * step)


def bind_smooth_scroll(
    target,
    orientation: str = "vertical",
    speed: float = 1.0,
    container=None,
    on_scroll=None,
):
    """Aktifkan scroll halus untuk touchpad (Windows/macOS) dan mouse wheel."""
    is_custom_scroll = hasattr(target, "scroll_by_pixels") and isinstance(target, tk.Widget)
    is_ctk_scroll = isinstance(target, ctk.CTkScrollableFrame)
    if is_custom_scroll:
        canvas = target
        scroll_container = container or target
    elif is_ctk_scroll:
        canvas = target._parent_canvas
        scroll_container = container or target._parent_frame
        orientation = getattr(target, "_orientation", orientation)
        # Matikan handler <MouseWheel> bawaan CTkScrollableFrame secara nyata (mencegah double-scroll & tearing)
        target._mouse_wheel_all = lambda _event: None
        if hasattr(target, "_check_if_valid_scroll"):
            target._check_if_valid_scroll = lambda _widget: False
    elif isinstance(target, tk.Canvas):
        canvas = target
        scroll_container = container or target
    else:
        return

    if not is_custom_scroll:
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
            existing["coalesce"] = is_ctk_scroll
            existing["custom_target"] = target if is_custom_scroll else None
            return

    entry = {
        "canvas": canvas,
        "container": scroll_container,
        "orientation": orientation,
        "speed": speed,
        "accum_x": 0.0,
        "accum_y": 0.0,
        "on_scroll": on_scroll,
        "coalesce": is_ctk_scroll,
        "custom_target": target if is_custom_scroll else None,
        "flush_after": None,
    }
    _REGISTERED_SCROLLERS.append(entry)
    _ensure_global_scroll_bindings(canvas)

    def _cleanup(event):
        if event.widget is canvas:
            after_id = entry.get("flush_after")
            if after_id is not None:
                try:
                    canvas.after_cancel(after_id)
                except tk.TclError:
                    pass
                entry["flush_after"] = None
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


# ── Generator Latar Studio Biru Elegan (Cepat + Di-Cache) ─────────

def _draw_minimal_filmstrip(base: Image.Image, cx: int, cy: int, strip_w: int, angle: float, alpha_scale: float = 1.0):
    """Gambar siluet photobooth strip transparan halus sebagai aksen latar studio."""
    strip_h = int(strip_w * 2.55)
    pad = 24
    card = Image.new("RGBA", (strip_w + pad * 2, strip_h + pad * 2), (0, 0, 0, 0))
    d = ImageDraw.Draw(card)
    x0, y0 = pad, pad
    x1, y1 = x0 + strip_w, y0 + strip_h
    r = max(6, strip_w // 10)
    fill_a = int(16 * alpha_scale)
    stroke_a = int(42 * alpha_scale)
    slot_a = int(24 * alpha_scale)

    d.rounded_rectangle((x0, y0, x1, y1), radius=r, fill=(96, 165, 250, fill_a), outline=(147, 197, 253, stroke_a), width=2)
    inner_pad = max(8, int(strip_w * 0.12))
    gap = max(6, int(strip_w * 0.08))
    slot_w = strip_w - inner_pad * 2
    slot_h = int((strip_h - inner_pad * 2 - gap * 2 - int(strip_w * 0.28)) / 3)
    for i in range(3):
        sy0 = y0 + inner_pad + i * (slot_h + gap)
        d.rounded_rectangle(
            (x0 + inner_pad, sy0, x0 + inner_pad + slot_w, sy0 + slot_h),
            radius=max(3, r // 2),
            fill=(15, 34, 68, slot_a),
            outline=(96, 165, 250, int(28 * alpha_scale)),
            width=1,
        )

    rotated = card.rotate(angle, resample=Image.BICUBIC, expand=True)
    base.alpha_composite(rotated, (int(cx - rotated.width / 2), int(cy - rotated.height / 2)))


_HOME_BG_IMAGE_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "assets",
    "home_bg_aurora.jpg",
)


def render_home_background(width: int, height: int) -> Image.Image:
    """Render latar Home tema 3D kaca & gelombang aurora biru gelap (dengan fallback prosedural)."""
    w = max(320, int(width))
    h = max(240, int(height))
    key = ("home_studio_aurora_v3", w, h)
    cached = _cache_get(key)
    if cached is not None:
        return cached

    pil_img = None
    if os.path.isfile(_HOME_BG_IMAGE_PATH):
        try:
            with Image.open(_HOME_BG_IMAGE_PATH) as raw_bg:
                fitted = ImageOps.fit(raw_bg.convert("RGBA"), (w, h), method=Image.LANCZOS)
            veil = Image.new("RGBA", (w, h), (4, 10, 24, 58))
            pil_img = Image.alpha_composite(fitted, veil)
        except Exception:
            pil_img = None

    if pil_img is None:
        gw, gh = max(240, w // 2), max(160, h // 2)
        yy, xx = np.mgrid[0:gh, 0:gw].astype(np.float32)
        nx = xx / max(gw - 1, 1)
        ny = yy / max(gh - 1, 1)

        # Gradasi vertikal tenang: midnight sapphire -> deep navy
        top_col = np.array([10, 22, 46], dtype=np.float32)
        bot_col = np.array([6, 12, 26], dtype=np.float32)
        v = np.clip(ny, 0.0, 1.0)[..., None]

        arr = np.zeros((gh, gw, 4), dtype=np.float32)
        arr[..., 3] = 255.0
        arr[..., :3] = top_col * (1.0 - v) + bot_col * v

        softbox_top = np.exp(-(((nx - 0.50) * 1.65) ** 2 + ((ny - 0.14) * 2.1) ** 2) * 1.45)
        _blend_layer(arr, softbox_top, (37, 99, 235), 0.24)

        softbox_core = np.exp(-(((nx - 0.50) * 2.5) ** 2 + ((ny - 0.10) * 3.0) ** 2) * 1.8)
        _blend_layer(arr, softbox_core, (56, 189, 248), 0.12)

        glow_bl = np.exp(-(((nx - 0.14) * 2.1) ** 2 + ((ny - 0.88) * 2.2) ** 2) * 1.6)
        _blend_layer(arr, glow_bl, (29, 78, 216), 0.16)

        glow_br = np.exp(-(((nx - 0.86) * 2.1) ** 2 + ((ny - 0.86) * 2.2) ** 2) * 1.6)
        _blend_layer(arr, glow_br, (14, 165, 233), 0.13)

        pil_img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGBA").resize((w, h), Image.BILINEAR)

    # Aksen halus viewfinder kamera di 4 sudut layar (alpha-composited agar benar-benar lembut)
    vf_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(vf_layer)
    m = max(22, int(min(w, h) * 0.036))
    arm = max(18, int(min(w, h) * 0.032))
    vf_col = (148, 197, 255, 68)
    for (cx, cy, dx, dy) in (
        (m, m, 1, 1),
        (w - m, m, -1, 1),
        (m, h - m, 1, -1),
        (w - m, h - m, -1, -1),
    ):
        draw.line([(cx, cy), (cx + dx * arm, cy)], fill=vf_col, width=2)
        draw.line([(cx, cy), (cx, cy + dy * arm)], fill=vf_col, width=2)
    pil_img = Image.alpha_composite(pil_img, vf_layer)

    return _cache_put(key, pil_img.convert("RGB"))


def render_wave_strip(width: int, height: int, style: str = "header_sub") -> Image.Image:
    """Render banner header/footer studio biru gelap minimalis dengan garis hairline rapi."""
    w = max(320, int(width))
    h = max(18, int(height))
    key = ("strip_v3", style, w, h)
    cached = _cache_get(key)
    if cached is not None:
        return cached

    gw, gh = max(240, w // 2), max(12, h // 2)
    yy, xx = np.mgrid[0:gh, 0:gw].astype(np.float32)
    nx = xx / max(gw - 1, 1)
    ny = yy / max(gh - 1, 1)

    arr = np.zeros((gh, gw, 4), dtype=np.float32)
    arr[..., 3] = 255.0

    if style == "footer_studio":
        top_c = np.array([10, 20, 38], dtype=np.float32)
        bot_c = np.array([8, 16, 32], dtype=np.float32)
        v = ny[..., None]
        arr[..., :3] = top_c * (1.0 - v) + bot_c * v
        pil_img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGBA").resize((w, h), Image.BILINEAR)
        draw = ImageDraw.Draw(pil_img)
        draw.line([(0, 0), (w, 0)], fill=(30, 51, 86, 255), width=1)
        return _cache_put(key, pil_img.convert("RGB"))

    # Header studio biru gelap dengan atmosfer lembut & aksen cincin lensa halus
    top_c = np.array([14, 28, 54], dtype=np.float32)
    bot_c = np.array([10, 20, 40], dtype=np.float32)
    v = np.clip(ny, 0.0, 1.0)[..., None]
    arr[..., :3] = top_c * (1.0 - v) + bot_c * v

    tr_glow = np.exp(-(((nx - 0.88) * 1.9) ** 2 + ((ny - 0.25) * 1.7) ** 2) * 1.7)
    _blend_layer(arr, tr_glow, (37, 99, 235), 0.22)

    mid_glow = np.exp(-(((nx - 0.50) * 2.2) ** 2 + ((ny - 0.10) * 2.5) ** 2) * 1.9)
    _blend_layer(arr, mid_glow, (56, 189, 248), 0.11)

    pil_img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGBA").resize((w, h), Image.BILINEAR)
    accent_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(accent_layer)

    # Aksen cincin lensa geometris transparan sangat halus di sisi kanan (alpha-composited)
    if w >= 720 and h >= 56:
        rcx = int(w * 0.80)
        rcy = int(h * 0.50)
        for rad, alp in ((int(h * 0.58), 32), (int(h * 0.92), 20), (int(h * 1.28), 12)):
            draw.ellipse((rcx - rad, rcy - rad, rcx + rad, rcy + rad), outline=(96, 165, 250, alp), width=1)

    # Garis hairline biru bawah dengan aksen sorot lembut di tengah
    draw.line([(0, h - 1), (w, h - 1)], fill=(30, 51, 86, 255), width=1)
    glow_x0 = int(w * 0.22)
    glow_x1 = int(w * 0.78)
    draw.line([(glow_x0, h - 1), (glow_x1, h - 1)], fill=(56, 189, 248, 92), width=1)

    pil_img = Image.alpha_composite(pil_img, accent_layer)
    return _cache_put(key, pil_img.convert("RGB"))


def render_showcase_backdrop(width: int, height: int) -> Image.Image:
    """Latar panggung studio biru berpendar halus untuk Preview Template."""
    w, h = max(200, int(width)), max(200, int(height))
    key = ("showcase_bg_v2", w, h)
    cached = _cache_get(key)
    if cached is not None:
        return cached

    gw, gh = max(90, w // 4), max(90, h // 4)
    yy, xx = np.mgrid[0:gh, 0:gw].astype(np.float32)
    nx = xx / max(gw - 1, 1)
    ny = yy / max(gh - 1, 1)

    base_top = np.array([13, 25, 48], dtype=np.float32)
    base_bot = np.array([8, 16, 33], dtype=np.float32)
    v = ny[..., None]
    arr = np.zeros((gh, gw, 4), dtype=np.float32)
    arr[..., 3] = 255.0
    arr[..., :3] = base_top * (1.0 - v) + base_bot * v

    # Spotlight lembut di belakang bingkai template agar template terlihat menonjol
    spot = np.exp(-(((nx - 0.50) * 1.75) ** 2 + ((ny - 0.48) * 1.65) ** 2) * 1.8)
    _blend_layer(arr, spot, (37, 99, 235), 0.28)
    core = np.exp(-(((nx - 0.50) * 2.7) ** 2 + ((ny - 0.46) * 2.5) ** 2) * 2.0)
    _blend_layer(arr, core, (56, 189, 248), 0.14)

    pil_img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGBA").resize((w, h), Image.BILINEAR)
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    # Cincin halus di belakang panggung + siku viewfinder kamera di 4 sudut (alpha-composited)
    cx, cy = w // 2, h // 2
    r_main = int(min(w, h) * 0.41)
    r_inner = int(min(w, h) * 0.28)
    draw.ellipse((cx - r_main, cy - r_main, cx + r_main, cy + r_main), outline=(96, 165, 250, 34), width=1)
    draw.ellipse((cx - r_inner, cy - r_inner, cx + r_inner, cy + r_inner), outline=(56, 189, 248, 22), width=1)

    m = 18
    arm = 18
    vf = (96, 165, 250, 115)
    for (x, y, dx, dy) in ((m, m, 1, 1), (w - m, m, -1, 1), (m, h - m, 1, -1), (w - m, h - m, -1, -1)):
        draw.line([(x, y), (x + dx * arm, y)], fill=vf, width=2)
        draw.line([(x, y), (x, y + dy * arm)], fill=vf, width=2)

    pil_img = Image.alpha_composite(pil_img, overlay)
    return _cache_put(key, pil_img.convert("RGB"))


def render_slot_badge(width: int = 56, height: int = 20) -> Image.Image:
    """Latar pill kaca biru gelap transparan untuk badge jumlah foto pada kartu template."""
    w, h = max(44, int(width)), max(18, int(height))
    key = ("slot_badge_v1", w, h)
    cached = _cache_get(key)
    if cached is not None:
        return cached
    s = 2
    W, H = w * s, h * s
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle(
        (2, 2, W - 3, H - 3),
        radius=H // 2 - 2,
        fill=(11, 24, 48, 225),
        outline=(56, 189, 248, 160),
        width=2,
    )
    return _cache_put(key, img.resize((w, h), Image.LANCZOS))


def render_search_icon(size: int = 16) -> Image.Image:
    """Ikon kaca pembesar garis tipis minimalis (anti-aliased, tanpa ketergantungan font)."""
    key = ("search_icon_v1", size)
    cached = _cache_get(key)
    if cached is not None:
        return cached
    s = max(12, int(size)) * 2
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    col = (96, 165, 250, 235)
    lw = max(3, s // 10)
    r = int(s * 0.28)
    cx = cy = int(s * 0.42)
    d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=col, width=lw)
    x0 = cx + int(r * 0.72)
    y0 = cy + int(r * 0.72)
    x1 = int(s * 0.84)
    y1 = int(s * 0.84)
    d.line([(x0, y0), (x1, y1)], fill=col, width=lw)
    return _cache_put(key, img.resize((size, size), Image.LANCZOS))


def draw_step_pills(
    canvas: tk.Canvas,
    cx: int,
    cy: int,
    active_step: int = 1,
    steps: tuple[str, ...] = ("Template", "Preview", "Studio"),
):
    """Gambar indikator langkah photobooth minimalis (1 Template · 2 Preview · 3 Studio) di Canvas header."""
    font_num = ("Segoe UI", 9, "bold")
    font_lbl = ("Segoe UI", 10, "bold")
    gap = 10
    sep_w = 18
    items = []
    total_w = 0

    for idx, label in enumerate(steps, start=1):
        tmp = canvas.create_text(0, -200, text=label, font=font_lbl, anchor="w")
        tb = canvas.bbox(tmp)
        canvas.delete(tmp)
        lw = (tb[2] - tb[0]) if tb else 56
        item_w = 22 + 6 + lw
        items.append((idx, label, item_w))
        total_w += item_w
        if idx < len(steps):
            total_w += gap * 2 + sep_w

    cur_x = cx - total_w // 2
    for idx, label, item_w in items:
        is_active = idx == active_step
        is_done = idx < active_step

        # Lingkaran nomor / centang
        r = 10
        ncx = cur_x + r
        if is_active:
            dot_fill, dot_outline, dot_fg = BLUE, CYAN, FG_TEXT
            lbl_fg = FG_TEXT
        elif is_done:
            dot_fill, dot_outline, dot_fg = "#132c52", BLUE_LIGHT, CYAN
            lbl_fg = FG_SOFT
        else:
            dot_fill, dot_outline, dot_fg = BG_CARD, BORDER, FG_MUTED
            lbl_fg = FG_MUTED

        canvas.create_oval(ncx - r, cy - r, ncx + r, cy + r, fill=dot_fill, outline=dot_outline, width=1)
        if is_done:
            # Tanda centang vektor presisi (bebas masalah font glyph di semua OS)
            canvas.create_line(
                ncx - 4, cy, ncx - 1, cy + 3, ncx + 4, cy - 3,
                fill=dot_fg, width=2, capstyle="round", joinstyle="round",
            )
        else:
            canvas.create_text(ncx, cy, text=str(idx), font=font_num, fill=dot_fg)
        canvas.create_text(cur_x + 28, cy, text=label, font=font_lbl, fill=lbl_fg, anchor="w")

        cur_x += item_w
        if idx < len(steps):
            line_x0 = cur_x + gap
            line_x1 = line_x0 + sep_w
            line_col = BLUE_LIGHT if is_done else BORDER
            canvas.create_line(line_x0, cy, line_x1, cy, fill=line_col, width=1)
            cur_x = line_x1 + gap


# ── Komponen Kartu & Ikon Anti-Aliased ────────────────────────────

def render_pill_button_image(
    width: int,
    height: int,
    hovered: bool = False,
) -> Image.Image:
    """Render tombol pill '← Kembali' bergaya studio modern (bersih, tipis, elegan)."""
    w, h = max(60, int(width)), max(28, int(height))
    key = ("pill_btn_v2", w, h, hovered)
    cached = _cache_get(key)
    if cached is not None:
        return cached

    s = 2
    W, H = w * s, h * s
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    r = max(16, int(H * 0.28))

    fill = (29, 53, 96, 242) if hovered else (20, 36, 66, 235)
    stroke = (59, 130, 246, 255) if hovered else (38, 64, 108, 240)

    d.rounded_rectangle((2, 2, W - 3, H - 3), radius=r, fill=fill, outline=stroke, width=2)
    return _cache_put(key, img.resize((w, h), Image.LANCZOS))


def _draw_vector_camera_icon(draw: ImageDraw.ImageDraw, cx: int, cy: int, size: int, stroke=(248, 250, 252, 255), accent=(96, 165, 250, 255)):
    """Ikon garis minimalis 1 orang untuk mode SOLO (hanya 2 bentuk geometris bersih)."""
    lw = max(4, size // 12)
    hr = max(8, int(size * 0.20))
    hy = cy - int(size * 0.16)
    draw.ellipse((cx - hr, hy - hr, cx + hr, hy + hr), outline=stroke, width=lw)

    sw = int(size * 0.64)
    sh = int(size * 0.38)
    ay = cy + int(size * 0.10)
    draw.arc((cx - sw // 2, ay, cx + sw // 2, ay + sh * 2), 192, 348, fill=accent, width=lw)


def _draw_vector_together_icon(draw: ImageDraw.ImageDraw, cx: int, cy: int, size: int, stroke=(248, 250, 252, 255), accent=(56, 189, 248, 255)):
    """Ikon garis minimalis 2 orang untuk mode PLAY TOGETHER (bersih tanpa kotak berlebih)."""
    lw = max(4, size // 13)
    hr = max(7, int(size * 0.165))
    hy = cy - int(size * 0.16)
    dx = int(size * 0.21)

    # Orang kiri (putih)
    lx = cx - dx
    draw.ellipse((lx - hr, hy - hr, lx + hr, hy + hr), outline=stroke, width=lw)
    sw = int(size * 0.48)
    sh = int(size * 0.32)
    ay = cy + int(size * 0.09)
    draw.arc((lx - sw // 2, ay, lx + sw // 2, ay + sh * 2), 194, 346, fill=stroke, width=lw)

    # Orang kanan (sky-blue)
    rx = cx + dx
    draw.ellipse((rx - hr, hy - hr, rx + hr, hy + hr), outline=accent, width=lw)
    draw.arc((rx - sw // 2, ay, rx + sw // 2, ay + sh * 2), 194, 346, fill=accent, width=lw)


def render_mode_card_image(
    width: int,
    height: int,
    variant: str = "solo",
    hovered: bool = False,
) -> Image.Image:
    """Render kartu pilihan mode Home (SOLO / PLAY TOGETHER) bergaya Studio Biru elegan."""
    w, h = max(180, int(width)), max(140, int(height))
    key = ("mode_card_v3", w, h, variant, hovered)
    cached = _cache_get(key)
    if cached is not None:
        return cached

    is_solo = variant == "solo"
    gw, gh = max(90, w // 2), max(70, h // 2)
    yy, xx = np.mgrid[0:gh, 0:gw].astype(np.float32)
    nx = xx / max(gw - 1, 1)
    ny = yy / max(gh - 1, 1)

    if is_solo:
        top_rgb = (24, 48, 88) if hovered else (16, 32, 60)
        bot_rgb = (16, 32, 62) if hovered else (12, 23, 44)
        glow_rgb = (59, 130, 246)
        border_col = (59, 130, 246, 255) if hovered else (35, 60, 102, 235)
        badge_fill = (37, 99, 235, 64) if hovered else (37, 99, 235, 38)
        badge_ring = (96, 165, 250, 210) if hovered else (59, 130, 246, 135)
    else:
        top_rgb = (22, 52, 96) if hovered else (15, 34, 64)
        bot_rgb = (14, 34, 66) if hovered else (11, 24, 46)
        glow_rgb = (56, 189, 248)
        border_col = (56, 189, 248, 255) if hovered else (34, 64, 108, 235)
        badge_fill = (14, 165, 233, 64) if hovered else (14, 165, 233, 36)
        badge_ring = (125, 211, 252, 210) if hovered else (56, 189, 248, 135)

    v = ny[..., None]
    arr = np.zeros((gh, gw, 4), dtype=np.float32)
    arr[..., 3] = 255.0
    arr[..., :3] = np.array(top_rgb, dtype=np.float32) * (1.0 - v) + np.array(bot_rgb, dtype=np.float32) * v

    # Ambient studio light lembut dari sudut kiri atas
    spot = np.exp(-(((nx - 0.18) * 1.9) ** 2 + ((ny - 0.15) * 2.1) ** 2) * 1.9)
    _blend_layer(arr, spot, glow_rgb, 0.22 if hovered else 0.12)

    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGBA").resize((w, h), Image.BILINEAR)

    s = 2
    W, H = w * s, h * s
    rad = max(24, int(min(W, H) * 0.10))
    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).rounded_rectangle((2, 2, W - 3, H - 3), radius=rad, fill=255)
    img.putalpha(mask.resize((w, h), Image.LANCZOS))

    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    # Border 1px tajam (2px pada 2x supersampling) + highlight tipis atas
    d.rounded_rectangle((2, 2, W - 3, H - 3), radius=rad, outline=border_col, width=3 if hovered else 2)
    d.line([(rad, 4), (W - rad, 4)], fill=(147, 197, 253, 95 if hovered else 42), width=2)

    # Lencana lingkaran transparan halus dengan ikon garis minimalis di kiri atas kartu
    badge_size = max(72, int(H * 0.24))
    bx = max(44, int(W * 0.09))
    by = max(38, int(H * 0.13))
    d.ellipse(
        (bx, by, bx + badge_size, by + badge_size),
        fill=badge_fill,
        outline=badge_ring,
        width=2,
    )
    icx, icy = bx + badge_size // 2, by + badge_size // 2
    if is_solo:
        _draw_vector_camera_icon(d, icx, icy, int(badge_size * 0.62))
    else:
        _draw_vector_together_icon(d, icx, icy, int(badge_size * 0.68))

    # Garis pemisah tipis halus di atas area aksi bawah
    foot_y = int(H * 0.74)
    d.line([(bx, foot_y), (W - bx, foot_y)], fill=(59, 130, 246, 56 if hovered else 30), width=2)

    img = Image.alpha_composite(img, overlay.resize((w, h), Image.LANCZOS))
    return _cache_put(key, img)


def render_glossy_button_image(
    width: int,
    height: int,
    top_rgb: tuple[int, int, int],
    bot_rgb: tuple[int, int, int],
    border_rgb: tuple[int, int, int],
    radius: int = 20,
) -> Image.Image:
    """Render kartu tombol bergradien halus (dipertahankan untuk kompatibilitas)."""
    w, h = max(40, int(width)), max(40, int(height))
    key = ("glossy_v2", w, h, top_rgb, bot_rgb, border_rgb, radius)
    cached = _cache_get(key)
    if cached is not None:
        return cached

    gw, gh = max(40, w // 2), max(40, h // 2)
    yy, xx = np.mgrid[0:gh, 0:gw].astype(np.float32)
    ny = yy / max(gh - 1, 1)
    nx = xx / max(gw - 1, 1)

    t = np.clip(ny * 0.85 + nx * 0.15, 0.0, 1.0)[..., None]
    arr = np.zeros((gh, gw, 4), dtype=np.float32)
    arr[..., :3] = np.array(top_rgb, dtype=np.float32) * (1.0 - t) + np.array(bot_rgb, dtype=np.float32) * t
    arr[..., 3] = 255.0

    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGBA").resize((w, h), Image.BILINEAR)
    mask = Image.new("L", (w * 2, h * 2), 0)
    ImageDraw.Draw(mask).rounded_rectangle((2, 2, w * 2 - 3, h * 2 - 3), radius=radius * 2, fill=255)
    img.putalpha(mask.resize((w, h), Image.LANCZOS))

    border_layer = Image.new("RGBA", (w * 2, h * 2), (0, 0, 0, 0))
    ImageDraw.Draw(border_layer).rounded_rectangle(
        (2, 2, w * 2 - 3, h * 2 - 3), radius=radius * 2, outline=border_rgb + (210,), width=3
    )
    img = Image.alpha_composite(img, border_layer.resize((w, h), Image.LANCZOS))
    return _cache_put(key, img)


def render_create_template_icon(size: int = 64) -> Image.Image:
    s = size * 2
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    # Lingkaran lembut biru studio dengan tanda '+' bersih di tengah
    pad = int(s * 0.12)
    d.ellipse(
        (pad, pad, s - pad, s - pad),
        fill=(22, 46, 88, 225),
        outline=(56, 189, 248, 220),
        width=max(3, s // 28),
    )
    cx = cy = s // 2
    arm = int(s * 0.18)
    lw = max(4, s // 20)
    d.line([(cx - arm, cy), (cx + arm, cy)], fill=(248, 250, 252, 255), width=lw)
    d.line([(cx, cy - arm), (cx, cy + arm)], fill=(248, 250, 252, 255), width=lw)
    return img.resize((size, size), Image.LANCZOS)


def render_brand_camera_icon(size: int = 32) -> Image.Image:
    """Logo lensa minimalis ultra-bersih FotoSkuy (bingkai viewfinder tipis + titik lensa biru)."""
    key = ("brand_cam_v3", size)
    cached = _cache_get(key)
    if cached is not None:
        return cached
    s = max(24, int(size)) * 2
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    # Bingkai lensa terbuka yang sangat simpel (tanpa blok warna padat berat)
    pad = max(6, int(s * 0.11))
    lw = max(4, s // 15)
    d.rounded_rectangle(
        (pad, pad, s - pad, s - pad),
        radius=int(s * 0.24),
        fill=(15, 32, 62, 165),
        outline=(96, 165, 250, 240),
        width=lw,
    )
    # Satu titik lensa biru langit lembut di tengah
    cx = cy = s // 2
    r_dot = max(5, int(s * 0.145))
    d.ellipse((cx - r_dot, cy - r_dot, cx + r_dot, cy + r_dot), fill=(56, 189, 248, 255))

    return _cache_put(key, img.resize((size, size), Image.LANCZOS))


def render_underline_accent(width: int = 160, height: int = 10) -> Image.Image:
    """Garis aksen biru minimalis tipis (menggantikan lengkungan kuning kartun)."""
    key = ("underline_v2", width, height)
    cached = _cache_get(key)
    if cached is not None:
        return cached
    w, h = max(40, int(width)) * 2, max(6, int(height)) * 2
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    cy = h // 2
    d.rounded_rectangle((4, cy - 3, w - 4, cy + 3), radius=3, fill=(56, 189, 248, 210))
    return _cache_put(key, img.resize((width, height), Image.LANCZOS))


def render_arrow_circle_icon(size: int = 28, hovered: bool = False) -> Image.Image:
    key = ("arrow_circle_v2", size, hovered)
    cached = _cache_get(key)
    if cached is not None:
        return cached
    s = size * 2
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    fill = (37, 99, 235, 255) if hovered else (24, 43, 77, 255)
    ring = (96, 165, 250, 255) if hovered else (46, 76, 128, 210)
    d.ellipse((3, 3, s - 4, s - 4), fill=fill, outline=ring, width=2)
    cy = s // 2
    lw = max(3, s // 13)
    arrow_col = (248, 250, 252, 255) if hovered else (147, 197, 253, 240)
    d.line([(s * 0.32, cy), (s * 0.66, cy)], fill=arrow_col, width=lw)
    d.line([(s * 0.52, s * 0.34), (s * 0.68, cy)], fill=arrow_col, width=lw)
    d.line([(s * 0.52, s * 0.66), (s * 0.68, cy)], fill=arrow_col, width=lw)
    return _cache_put(key, img.resize((size, size), Image.LANCZOS))


def render_dashed_create_card(width: int, height: int, hovered: bool = False) -> Image.Image:
    """Render kartu 'Buat Template' bergaya studio dengan pendar biru halus."""
    w, h = max(160, int(width)), max(160, int(height))
    key = ("dashed_card_v3", w, h, hovered)
    cached = _cache_get(key)
    if cached is not None:
        return cached

    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    nx = xx / max(w - 1, 1)
    ny = yy / max(h - 1, 1)

    arr = np.zeros((h, w, 4), dtype=np.float32)
    arr[..., 3] = 255.0
    top_rgb = (21, 42, 78) if hovered else (14, 28, 52)
    bot_rgb = (13, 27, 52) if hovered else (10, 20, 38)
    v = ny[..., None]
    arr[..., :3] = np.array(top_rgb, dtype=np.float32) * (1.0 - v) + np.array(bot_rgb, dtype=np.float32) * v

    # Pendar spotlight lembut di belakang ikon '+' agar kartu terasa hidup
    glow = np.exp(-(((nx - 0.50) * 2.1) ** 2 + ((ny - 0.38) * 2.1) ** 2) * 2.0)
    _blend_layer(arr, glow, (56, 189, 248), 0.24 if hovered else 0.13)

    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGBA")

    s = 2
    W, H = w * s, h * s
    mask = Image.new("L", (W, H), 0)
    rad = 30
    ImageDraw.Draw(mask).rounded_rectangle((2, 2, W - 3, H - 3), radius=rad, fill=255)
    img.putalpha(mask.resize((w, h), Image.LANCZOS))

    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    border_col = (56, 189, 248, 250) if hovered else (59, 130, 246, 165)

    pad = 8
    dash = 20
    gap = 14
    lw = 3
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

    icon = render_create_template_icon(size=int(min(w, h) * 0.25))
    icon_2x = icon.resize((icon.width * 2, icon.height * 2), Image.LANCZOS)
    ix = (W - icon_2x.width) // 2
    iy = int(H * 0.23)
    overlay.alpha_composite(icon_2x, (ix, iy))

    img = Image.alpha_composite(img, overlay.resize((w, h), Image.LANCZOS))
    return _cache_put(key, img)


def render_template_card_bg(width: int, height: int, hovered: bool = False) -> Image.Image:
    """Render kartu template studio biru hidup dengan panggung berpendar & aksen viewfinder saat hover."""
    w, h = max(160, int(width)), max(160, int(height))
    key = ("tmpl_card_bg_v3", w, h, hovered)
    cached = _cache_get(key)
    if cached is not None:
        return cached

    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    nx = xx / max(w - 1, 1)
    ny = yy / max(h - 1, 1)

    arr = np.zeros((h, w, 4), dtype=np.float32)
    arr[..., 3] = 255.0
    top_rgb = (24, 46, 84) if hovered else (17, 32, 59)
    bot_rgb = (15, 29, 54) if hovered else (12, 23, 44)
    v = ny[..., None]
    arr[..., :3] = np.array(top_rgb, dtype=np.float32) * (1.0 - v) + np.array(bot_rgb, dtype=np.float32) * v

    # Pendar cahaya biru lembut di area atas kartu agar terasa berdimensi & hidup
    top_spot = np.exp(-(((nx - 0.50) * 1.9) ** 2 + ((ny - 0.34) * 2.1) ** 2) * 1.8)
    _blend_layer(arr, top_spot, (59, 130, 246), 0.24 if hovered else 0.11)

    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGBA")

    s = 2
    W, H = w * s, h * s
    mask = Image.new("L", (W, H), 0)
    rad = 30
    ImageDraw.Draw(mask).rounded_rectangle((2, 2, W - 3, H - 3), radius=rad, fill=255)
    img.putalpha(mask.resize((w, h), Image.LANCZOS))

    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    border_col = (59, 130, 246, 255) if hovered else (34, 58, 98, 225)
    d.rounded_rectangle((2, 2, W - 3, H - 3), radius=rad, outline=border_col, width=3 if hovered else 2)
    # Kilau kaca tipis di tepi atas kartu
    d.line([(rad, 4), (W - rad, 4)], fill=(147, 197, 253, 95 if hovered else 42), width=2)

    # Panggung gelap biru dengan sorot lembut di tengah untuk thumbnail template
    pad_x = 24
    pad_top = 22
    stage_bot = int(H * 0.77)
    stage_fill = (10, 20, 40, 225) if hovered else (8, 16, 32, 225)
    stage_outline = (56, 189, 248, 135) if hovered else (30, 51, 86, 135)
    d.rounded_rectangle(
        (pad_x, pad_top, W - pad_x, stage_bot),
        radius=18,
        fill=stage_fill,
        outline=stage_outline,
        width=2,
    )

    # Siku viewfinder kamera halus di sudut dalam panggung (terang lembut saat hover!)
    vm = 14
    varm = 16
    vcol = (56, 189, 248, 210) if hovered else (96, 165, 250, 55)
    sx0, sy0, sx1, sy1 = pad_x + vm, pad_top + vm, W - pad_x - vm, stage_bot - vm
    for (vx, vy, dx, dy) in ((sx0, sy0, 1, 1), (sx1, sy0, -1, 1), (sx0, sy1, 1, -1), (sx1, sy1, -1, -1)):
        d.line([(vx, vy), (vx + dx * varm, vy)], fill=vcol, width=2)
        d.line([(vx, vy), (vx, vy + dy * varm)], fill=vcol, width=2)

    img = Image.alpha_composite(img, overlay.resize((w, h), Image.LANCZOS))

    arrow = render_arrow_circle_icon(28, hovered=hovered)
    ax = w - 28 - 14
    ay = int(h * 0.885) - 14
    img.alpha_composite(arrow, (ax, ay))

    return _cache_put(key, img)
