"""Komponen editor stiker interaktif untuk fitur Edit Foto pada PreviewWindow.

Menyediakan:
- `load_available_stickers`: memuat seluruh file PNG/WEBP stiker dari `assets/stickers/`.
- `PlacedSticker`: representasi stiker pada foto dengan koordinat ternormalisasi (0..1).
- `render_edited_photo`: komposit resolusi penuh semua stiker ke file foto akhir.
- `StickerEditorCanvas`: kanvas interaktif untuk menambah, memilih, geser (drag),
  ubah ukuran (resize handle / scroll), putar, dan hapus stiker langsung di preview.
- `StickerEditorSidebar`: panel samping "Tambahkan Stiker" dengan galeri gambar stiker,
  kontrol ukuran/rotasi, serta tombol Simpan & Batal.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import math
import os
import re
import tkinter as tk
from tkinter import filedialog, messagebox
from typing import Callable, Optional

import customtkinter as ctk
from PIL import Image, ImageOps, ImageTk
from ui.theme import (
    ACCENT,
    ACCENT_HOVER,
    BG_CARD,
    BG_DARK,
    BG_MID,
    BG_SURFACE,
    BLUE,
    BORDER,
    FG_MUTED,
    FG_TEXT,
    GREEN,
    GREEN_HOVER,
    INDIGO,
    INDIGO_HOVER,
    ORANGE,
    bind_smooth_scroll,
)

MIN_STICKER_SCALE = 0.06
MAX_STICKER_SCALE = 0.85
DEFAULT_STICKER_SCALE = 0.24


@dataclass
class StickerAsset:
    name: str
    label: str
    path: str


@dataclass
class PlacedSticker:
    uid: int
    asset: StickerAsset
    pil_image: Image.Image
    cx: float = 0.5
    cy: float = 0.5
    scale: float = DEFAULT_STICKER_SCALE
    angle: float = 0.0
    # Cache tampilan canvas (diisi saat render di StickerEditorCanvas)
    _preview_source: Image.Image | None = field(default=None, repr=False)
    _cached_key: tuple | None = field(default=None, repr=False)
    _cached_tk: ImageTk.PhotoImage | None = field(default=None, repr=False)
    _cached_size: tuple[int, int] = field(default=(0, 0), repr=False)


def _format_sticker_label(filename: str) -> str:
    stem = os.path.splitext(filename)[0]
    stem = re.sub(r"^\d+[_-]+", "", stem)
    stem = stem.replace("_", " ").replace("-", " ").strip()
    return stem.title() if stem else "Stiker"


def get_default_stickers_dir() -> str:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base_dir, "assets", "stickers")


def load_available_stickers(stickers_dir: Optional[str] = None) -> list[StickerAsset]:
    """Muat daftar aset stiker dari `assets/stickers/`. Auto-generate jika belum ada."""
    target_dir = stickers_dir or get_default_stickers_dir()

    def _scan(folder: str) -> list[StickerAsset]:
        if not os.path.isdir(folder):
            return []
        found: list[StickerAsset] = []
        for fname in sorted(os.listdir(folder)):
            if not fname.lower().endswith((".png", ".webp")):
                continue
            full_path = os.path.join(folder, fname)
            if not os.path.isfile(full_path):
                continue
            found.append(
                StickerAsset(
                    name=os.path.splitext(fname)[0],
                    label=_format_sticker_label(fname),
                    path=full_path,
                )
            )
        return found

    stickers = _scan(target_dir)
    if not stickers and stickers_dir is None:
        try:
            from create_sticker_assets import generate_all

            generate_all(target_dir)
            stickers = _scan(target_dir)
        except Exception:
            pass

    if not stickers:
        # Fallback ke folder assets/meme bila ada file PNG transparan
        fallback_dir = os.path.join(
            os.path.dirname(os.path.abspath(__file__)), "assets", "meme"
        )
        stickers = _scan(fallback_dir)

    return stickers


def _composite_rgba_clipped(base: Image.Image, overlay: Image.Image, x0: int, y0: int) -> None:
    """Tempel `overlay` (RGBA) ke `base` (RGBA) secara aman meskipun sebagian di luar batas."""
    bw, bh = base.size
    ow, oh = overlay.size

    src_x0 = max(0, -x0)
    src_y0 = max(0, -y0)
    dst_x0 = max(0, x0)
    dst_y0 = max(0, y0)

    vis_w = min(ow - src_x0, bw - dst_x0)
    vis_h = min(oh - src_y0, bh - dst_y0)
    if vis_w <= 0 or vis_h <= 0:
        return

    crop = overlay.crop((src_x0, src_y0, src_x0 + vis_w, src_y0 + vis_h))
    base.alpha_composite(crop, dest=(dst_x0, dst_y0))


def render_edited_photo(
    base_image_path: str,
    placed_stickers: list[PlacedSticker],
    output_path: Optional[str] = None,
) -> str:
    """Komposit seluruh stiker ke foto resolusi penuh dan simpan hasilnya ke disk."""
    target_path = output_path or base_image_path

    with Image.open(base_image_path) as raw:
        base_rgba = raw.convert("RGBA")

    base_w, base_h = base_rgba.size

    for stk in placed_stickers:
        src = stk.pil_image.convert("RGBA")
        target_w = max(8, int(round(base_w * stk.scale)))
        aspect = src.height / max(1, src.width)
        target_h = max(8, int(round(target_w * aspect)))
        transformed = src.resize((target_w, target_h), Image.LANCZOS)

        if abs(stk.angle) > 0.01:
            # Rotasi searah jarum jam (positif di UI -> negatif di PIL)
            transformed = transformed.rotate(-stk.angle, resample=Image.BICUBIC, expand=True)

        center_x = int(round(stk.cx * base_w))
        center_y = int(round(stk.cy * base_h))
        x0 = center_x - transformed.width // 2
        y0 = center_y - transformed.height // 2
        _composite_rgba_clipped(base_rgba, transformed, x0, y0)

    ext = os.path.splitext(target_path)[1].lower()
    os.makedirs(os.path.dirname(os.path.abspath(target_path)), exist_ok=True)
    if ext in (".jpg", ".jpeg"):
        from print_manager import compute_print_dpi

        base_rgba.convert("RGB").save(
            target_path,
            format="JPEG",
            quality=95,
            subsampling=0,
            dpi=compute_print_dpi(base_rgba.size),
        )
    else:
        base_rgba.save(target_path)

    return target_path


class StickerEditorCanvas(tk.Frame):
    """Kanvas interaktif untuk menempel, menggeser, mengubah ukuran, dan memutar stiker."""

    HANDLE_RADIUS = 8

    def __init__(
        self,
        master,
        image_path: str,
        max_size: tuple[int, int] = (520, 620),
        on_selection_change: Optional[Callable[[Optional[PlacedSticker]], None]] = None,
        on_interaction: Optional[Callable[[], None]] = None,
        bg: str = BG_CARD,
    ):
        super().__init__(master, bg=bg)
        self.image_path = image_path
        self.max_size = max_size
        self.on_selection_change = on_selection_change
        self.on_interaction = on_interaction

        self.placed_stickers: list[PlacedSticker] = []
        self._selected_uid: Optional[int] = None
        self._next_uid: int = 1

        # Drag / resize state
        self._mode: Optional[str] = None  # "drag" | "resize"
        self._drag_offset: tuple[float, float] = (0.0, 0.0)
        self._resize_start_dist: float = 1.0
        self._resize_start_scale: float = DEFAULT_STICKER_SCALE
        self._handle_bounds: dict[str, tuple[float, float, float, float]] = {}

        # Muat foto dasar ke ukuran tampilan
        with Image.open(self.image_path) as raw:
            self._orig_size = raw.size
            preview = raw.convert("RGB")
            preview.thumbnail(self.max_size, Image.LANCZOS)
            self._display_w, self._display_h = preview.size
            self._base_tk = ImageTk.PhotoImage(preview)

        self.canvas = tk.Canvas(
            self,
            width=self._display_w,
            height=self._display_h,
            bg=BG_DARK,
            highlightthickness=1,
            highlightbackground=BORDER,
            bd=0,
            cursor="arrow",
        )
        self.canvas.pack()

        self.canvas.bind("<ButtonPress-1>", self._on_press)
        self.canvas.bind("<B1-Motion>", self._on_motion)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)
        self.canvas.bind("<Motion>", self._on_hover)
        self.canvas.bind("<MouseWheel>", self._on_mousewheel)
        try:
            self.canvas.bind("<TouchpadScroll>", self._on_touchpad_scroll)
        except tk.TclError:
            pass
        self.canvas.bind("<Delete>", lambda _e: self.delete_selected())
        self.canvas.bind("<BackSpace>", lambda _e: self.delete_selected())

        self._redraw()

    # ── Public API ────────────────────────────────────────────────

    def add_sticker(self, asset: StickerAsset) -> Optional[PlacedSticker]:
        """Tambahkan stiker atau gambar sendiri ke tengah preview."""
        try:
            with Image.open(asset.path) as img:
                oriented = ImageOps.exif_transpose(img)
                pil_img = oriented.convert("RGBA")
        except Exception:
            return None

        preview_src = pil_img
        if max(pil_img.size) > 1024:
            preview_src = pil_img.copy()
            preview_src.thumbnail((1024, 1024), Image.LANCZOS)

        # Offset bertahap agar penambahan beberapa stiker/gambar mudah dilihat & digeser
        step = len(self.placed_stickers) % 5
        offset = (step - 2) * 0.04
        cx = min(0.85, max(0.15, 0.5 + offset))
        cy = min(0.85, max(0.15, 0.5 + offset))

        placed = PlacedSticker(
            uid=self._next_uid,
            asset=asset,
            pil_image=pil_img,
            cx=cx,
            cy=cy,
            scale=DEFAULT_STICKER_SCALE,
            angle=0.0,
            _preview_source=preview_src,
        )
        self._next_uid += 1
        self.placed_stickers.append(placed)
        self._select(placed.uid)
        self._touch()
        self.canvas.focus_set()
        return placed

    def get_selected(self) -> Optional[PlacedSticker]:
        if self._selected_uid is None:
            return None
        for stk in self.placed_stickers:
            if stk.uid == self._selected_uid:
                return stk
        return None

    def set_selected_scale(self, scale: float) -> None:
        stk = self.get_selected()
        if stk is None:
            return
        clamped = max(MIN_STICKER_SCALE, min(MAX_STICKER_SCALE, float(scale)))
        if abs(stk.scale - clamped) < 1e-4:
            return
        stk.scale = clamped
        self._redraw()
        self._touch()

    def set_selected_angle(self, angle: float) -> None:
        stk = self.get_selected()
        if stk is None:
            return
        clamped = max(-180.0, min(180.0, float(angle)))
        if abs(stk.angle - clamped) < 1e-2:
            return
        stk.angle = clamped
        self._redraw()
        self._touch()

    def delete_selected(self) -> bool:
        if self._selected_uid is None:
            return False
        before = len(self.placed_stickers)
        self.placed_stickers = [s for s in self.placed_stickers if s.uid != self._selected_uid]
        if len(self.placed_stickers) == before:
            return False
        self._selected_uid = self.placed_stickers[-1].uid if self.placed_stickers else None
        self._redraw()
        self._notify_selection()
        self._touch()
        return True

    def clear_all(self) -> None:
        if not self.placed_stickers:
            return
        self.placed_stickers.clear()
        self._selected_uid = None
        self._redraw()
        self._notify_selection()
        self._touch()

    def export_to_file(self, output_path: Optional[str] = None) -> str:
        """Simpan hasil edit resolusi penuh ke `output_path` (default: `self.image_path`)."""
        return render_edited_photo(
            self.image_path,
            self.placed_stickers,
            output_path=output_path or self.image_path,
        )

    # ── Internal Rendering ────────────────────────────────────────

    def _touch(self):
        if self.on_interaction:
            self.on_interaction()

    def _select(self, uid: Optional[int]):
        self._selected_uid = uid
        if uid is not None:
            # Naikkan stiker terpilih ke layer teratas
            idx = next((i for i, s in enumerate(self.placed_stickers) if s.uid == uid), None)
            if idx is not None and idx != len(self.placed_stickers) - 1:
                stk = self.placed_stickers.pop(idx)
                self.placed_stickers.append(stk)
        self._redraw()
        self._notify_selection()

    def _notify_selection(self):
        if self.on_selection_change:
            self.on_selection_change(self.get_selected())

    def _get_sticker_render(self, stk: PlacedSticker) -> tuple[ImageTk.PhotoImage, int, int]:
        target_w = max(12, int(round(self._display_w * stk.scale)))
        aspect = stk.pil_image.height / max(1, stk.pil_image.width)
        target_h = max(12, int(round(target_w * aspect)))
        angle_key = round(stk.angle, 1)
        cache_key = (target_w, target_h, angle_key)

        if stk._cached_key != cache_key or stk._cached_tk is None:
            src = stk._preview_source if stk._preview_source is not None else stk.pil_image
            img = src.resize((target_w, target_h), Image.LANCZOS)
            if abs(angle_key) > 0.05:
                img = img.rotate(-angle_key, resample=Image.BICUBIC, expand=True)
            stk._cached_tk = ImageTk.PhotoImage(img)
            stk._cached_size = img.size
            stk._cached_key = cache_key

        return stk._cached_tk, stk._cached_size[0], stk._cached_size[1]

    def _sticker_bbox(self, stk: PlacedSticker) -> tuple[float, float, float, float]:
        _, w, h = self._get_sticker_render(stk)
        px = stk.cx * self._display_w
        py = stk.cy * self._display_h
        return (px - w / 2, py - h / 2, px + w / 2, py + h / 2)

    def _redraw(self):
        self.canvas.delete("all")
        self._handle_bounds.clear()

        self.canvas.create_image(0, 0, image=self._base_tk, anchor="nw")

        for stk in self.placed_stickers:
            tk_img, w, h = self._get_sticker_render(stk)
            px = stk.cx * self._display_w
            py = stk.cy * self._display_h
            self.canvas.create_image(px, py, image=tk_img, anchor="center")

            if stk.uid == self._selected_uid:
                x0, y0, x1, y1 = px - w / 2, py - h / 2, px + w / 2, py + h / 2
                # Border seleksi putus-putus
                self.canvas.create_rectangle(
                    x0 - 3, y0 - 3, x1 + 3, y1 + 3,
                    outline=GREEN,
                    width=2,
                    dash=(5, 3),
                )
                r = self.HANDLE_RADIUS

                # Handle hapus (pojok kanan atas)
                dx, dy = x1 + 3, y0 - 3
                self.canvas.create_oval(
                    dx - r, dy - r, dx + r, dy + r,
                    fill=ACCENT, outline="#ffffff", width=2,
                )
                self.canvas.create_text(
                    dx, dy, text="✕", fill="#ffffff", font=("Segoe UI", 8, "bold"),
                )
                self._handle_bounds["delete"] = (dx - r - 3, dy - r - 3, dx + r + 3, dy + r + 3)

                # Handle resize (pojok kanan bawah)
                rx, ry = x1 + 3, y1 + 3
                self.canvas.create_oval(
                    rx - r, ry - r, rx + r, ry + r,
                    fill=GREEN, outline="#0b1220", width=2,
                )
                self.canvas.create_text(
                    rx, ry, text="⤡", fill="#0b1220", font=("Segoe UI", 9, "bold"),
                )
                self._handle_bounds["resize"] = (rx - r - 4, ry - r - 4, rx + r + 4, ry + r + 4)

    # ── Hit Testing & Mouse Events ────────────────────────────────

    @staticmethod
    def _point_in_box(x: float, y: float, box: tuple[float, float, float, float]) -> bool:
        return box[0] <= x <= box[2] and box[1] <= y <= box[3]

    def _hit_test_sticker(self, x: float, y: float) -> Optional[PlacedSticker]:
        for stk in reversed(self.placed_stickers):
            if self._point_in_box(x, y, self._sticker_bbox(stk)):
                return stk
        return None

    def _on_press(self, event):
        self.canvas.focus_set()
        self._touch()
        x, y = float(event.x), float(event.y)

        # Cek handle aksi pada stiker terpilih terlebih dahulu
        if "delete" in self._handle_bounds and self._point_in_box(x, y, self._handle_bounds["delete"]):
            self.delete_selected()
            self._mode = None
            return

        if "resize" in self._handle_bounds and self._point_in_box(x, y, self._handle_bounds["resize"]):
            stk = self.get_selected()
            if stk is not None:
                px = stk.cx * self._display_w
                py = stk.cy * self._display_h
                self._mode = "resize"
                self._resize_start_dist = max(12.0, math.hypot(x - px, y - py))
                self._resize_start_scale = stk.scale
                return

        hit = self._hit_test_sticker(x, y)
        if hit is not None:
            self._select(hit.uid)
            self._mode = "drag"
            px = hit.cx * self._display_w
            py = hit.cy * self._display_h
            self._drag_offset = (px - x, py - y)
        else:
            self._mode = None
            if self._selected_uid is not None:
                self._select(None)

    def _on_motion(self, event):
        stk = self.get_selected()
        if stk is None or self._mode is None:
            return
        x, y = float(event.x), float(event.y)

        if self._mode == "drag":
            new_px = x + self._drag_offset[0]
            new_py = y + self._drag_offset[1]
            stk.cx = max(0.02, min(0.98, new_px / max(1, self._display_w)))
            stk.cy = max(0.02, min(0.98, new_py / max(1, self._display_h)))
            self._redraw()
        elif self._mode == "resize":
            px = stk.cx * self._display_w
            py = stk.cy * self._display_h
            dist = max(8.0, math.hypot(x - px, y - py))
            ratio = dist / max(1.0, self._resize_start_dist)
            stk.scale = max(
                MIN_STICKER_SCALE,
                min(MAX_STICKER_SCALE, self._resize_start_scale * ratio),
            )
            self._redraw()
            self._notify_selection()

    def _on_release(self, _event):
        if self._mode is not None:
            self._touch()
        self._mode = None

    def _on_hover(self, event):
        x, y = float(event.x), float(event.y)
        if "delete" in self._handle_bounds and self._point_in_box(x, y, self._handle_bounds["delete"]):
            self.canvas.configure(cursor="hand2")
        elif "resize" in self._handle_bounds and self._point_in_box(x, y, self._handle_bounds["resize"]):
            self.canvas.configure(cursor="size_nw_se")
        elif self._hit_test_sticker(x, y) is not None:
            self.canvas.configure(cursor="fleur")
        else:
            self.canvas.configure(cursor="arrow")

    def _on_mousewheel(self, event):
        stk = self.get_selected()
        if stk is None:
            return
        delta = 0.025 if event.delta > 0 else -0.025
        self.set_selected_scale(stk.scale + delta)
        self._notify_selection()

    def _on_touchpad_scroll(self, event):
        stk = self.get_selected()
        if stk is None:
            return
        raw_y = getattr(event, "delta", 0) & 0xFFFF
        dy = raw_y - 0x10000 if raw_y >= 0x8000 else raw_y
        if dy == 0:
            return
        self.set_selected_scale(stk.scale + (dy / 120.0) * 0.04)
        self._notify_selection()


class StickerEditorSidebar(ctk.CTkFrame):
    """Panel samping pengganti Preview & Controls saat pengguna masuk ke mode Edit Foto."""

    def __init__(
        self,
        master,
        on_add_sticker: Callable[[StickerAsset], None],
        on_scale_change: Callable[[float], None],
        on_angle_change: Callable[[float], None],
        on_delete_selected: Callable[[], None],
        on_clear_all: Callable[[], None],
        on_save: Callable[[], None],
        on_cancel: Callable[[], None],
        on_interaction: Optional[Callable[[], None]] = None,
        stickers: Optional[list[StickerAsset]] = None,
        width: int = 340,
    ):
        super().__init__(master, fg_color=BG_MID, corner_radius=0, width=width)
        self.on_add_sticker = on_add_sticker
        self.on_scale_change = on_scale_change
        self.on_angle_change = on_angle_change
        self.on_delete_selected = on_delete_selected
        self.on_clear_all = on_clear_all
        self.on_save = on_save
        self.on_cancel = on_cancel
        self.on_interaction = on_interaction
        self.stickers = list(stickers) if stickers is not None else load_available_stickers()

        self._gallery_open = False
        self._adjust_visible = False
        self._thumb_refs: list[ctk.CTkImage] = []
        self._syncing_controls = False

        self._build_ui()

    def _build_ui(self):
        # ── Header ──
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=16, pady=(16, 8))
        ctk.CTkLabel(
            header,
            text="EDIT MODE",
            font=("Segoe UI", 10, "bold"),
            text_color=GREEN,
        ).pack(anchor="w")
        ctk.CTkLabel(
            header,
            text="✏️  Edit Hasil Foto",
            font=("Segoe UI", 17, "bold"),
            text_color=FG_TEXT,
        ).pack(anchor="w", pady=(1, 0))

        # ── Footer (Save & Batal selalu terlihat di bawah panel samping) ──
        footer = ctk.CTkFrame(self, fg_color="transparent")
        footer.pack(side="bottom", fill="x", padx=14, pady=(8, 14))

        self.save_btn = ctk.CTkButton(
            footer,
            text="💾  Simpan Hasil Edit",
            command=self.on_save,
            fg_color=GREEN,
            hover_color=GREEN_HOVER,
            text_color=BG_DARK,
            font=("Segoe UI", 12, "bold"),
            height=42,
            corner_radius=10,
        )
        self.save_btn.pack(fill="x", pady=(0, 8))

        self.cancel_btn = ctk.CTkButton(
            footer,
            text="←  Batal",
            command=self.on_cancel,
            fg_color=BG_SURFACE,
            hover_color=BORDER,
            text_color=FG_TEXT,
            font=("Segoe UI", 11, "bold"),
            height=36,
            corner_radius=10,
        )
        self.cancel_btn.pack(fill="x")

        # ── Menu Utama: Tombol "Tambahkan Stiker" & "Tambahkan Gambar Sendiri" ──
        self.add_sticker_btn = ctk.CTkButton(
            self,
            text="✨  Tambahkan Stiker  ▾",
            command=self.toggle_sticker_gallery,
            fg_color=INDIGO,
            hover_color=INDIGO_HOVER,
            text_color="#ffffff",
            font=("Segoe UI", 13, "bold"),
            height=42,
            corner_radius=12,
        )
        self.add_sticker_btn.pack(fill="x", padx=14, pady=(4, 6))

        self.add_custom_image_btn = ctk.CTkButton(
            self,
            text="🖼️  Tambahkan Gambar Sendiri",
            command=self.pick_custom_image,
            fg_color=BG_SURFACE,
            hover_color=BORDER,
            text_color=FG_TEXT,
            border_width=1,
            border_color=BLUE,
            font=("Segoe UI", 12, "bold"),
            height=38,
            corner_radius=10,
        )
        self.add_custom_image_btn.pack(fill="x", padx=14, pady=(0, 8))

        # Container area tengah untuk petunjuk atau galeri stiker
        self.gallery_container = ctk.CTkFrame(self, fg_color="transparent")
        self.gallery_container.pack(fill="both", expand=True, padx=14, pady=(0, 4))

        self.hint_card = ctk.CTkFrame(
            self.gallery_container,
            fg_color=BG_CARD,
            corner_radius=12,
            border_width=1,
            border_color=BORDER,
        )
        self.hint_card.pack(fill="x", pady=(4, 0))
        ctk.CTkLabel(
            self.hint_card,
            text="🎨  Stiker & Gambar Siap Dipakai",
            font=("Segoe UI", 12, "bold"),
            text_color=FG_TEXT,
        ).pack(anchor="w", padx=14, pady=(12, 4))
        ctk.CTkLabel(
            self.hint_card,
            text=(
                "Tekan 'Tambahkan Stiker' untuk memilih stiker bawaan, "
                "atau 'Tambahkan Gambar Sendiri' untuk memasukkan gambar dari perangkatmu.\n\n"
                "• Klik gambar/stiker untuk menempel ke preview.\n"
                "• Drag di preview untuk mengatur posisi.\n"
                "• Pilih stiker/gambar di preview untuk memunculkan "
                "opsi atur Ukuran & Putar.\n"
                "• Klik 'Simpan Hasil Edit' untuk menyimpan & kembali."
            ),
            font=("Segoe UI", 10),
            text_color=FG_MUTED,
            justify="left",
            wraplength=280,
        ).pack(anchor="w", padx=14, pady=(0, 12))

        self.sticker_gallery: Optional[ctk.CTkScrollableFrame] = None

        # ── Kartu Kontrol Ukuran & Putar (hanya tampil saat stiker/gambar dipilih) ──
        self.adjust_card = ctk.CTkFrame(
            self,
            fg_color=BG_CARD,
            corner_radius=12,
            border_width=1,
            border_color=GREEN,
        )

        self.selected_lbl = ctk.CTkLabel(
            self.adjust_card,
            text="Stiker aktif",
            font=("Segoe UI", 10, "bold"),
            text_color=GREEN,
            wraplength=280,
            justify="left",
        )
        self.selected_lbl.pack(anchor="w", padx=12, pady=(10, 6))

        # Slider Ukuran
        size_row = ctk.CTkFrame(self.adjust_card, fg_color="transparent")
        size_row.pack(fill="x", padx=12, pady=(0, 2))
        ctk.CTkLabel(
            size_row, text="Ukuran", font=("Segoe UI", 10), text_color=FG_MUTED
        ).pack(side="left")
        self.size_val_lbl = ctk.CTkLabel(
            size_row, text="24%", font=("Segoe UI", 10, "bold"), text_color=ORANGE
        )
        self.size_val_lbl.pack(side="right")

        self.size_slider = ctk.CTkSlider(
            self.adjust_card,
            from_=MIN_STICKER_SCALE,
            to=MAX_STICKER_SCALE,
            number_of_steps=79,
            command=self._handle_scale_slider,
            button_color=GREEN,
            button_hover_color=GREEN_HOVER,
            progress_color=GREEN,
            fg_color=BG_SURFACE,
        )
        self.size_slider.set(DEFAULT_STICKER_SCALE)
        self.size_slider.pack(fill="x", padx=12, pady=(0, 6))

        # Slider Rotasi
        rot_row = ctk.CTkFrame(self.adjust_card, fg_color="transparent")
        rot_row.pack(fill="x", padx=12, pady=(0, 2))
        ctk.CTkLabel(
            rot_row, text="Putar", font=("Segoe UI", 10), text_color=FG_MUTED
        ).pack(side="left")
        self.angle_val_lbl = ctk.CTkLabel(
            rot_row, text="0°", font=("Segoe UI", 10, "bold"), text_color=BLUE
        )
        self.angle_val_lbl.pack(side="right")

        self.angle_slider = ctk.CTkSlider(
            self.adjust_card,
            from_=-180,
            to=180,
            number_of_steps=72,
            command=self._handle_angle_slider,
            button_color=BLUE,
            button_hover_color="#93c5fd",
            progress_color=BLUE,
            fg_color=BG_SURFACE,
        )
        self.angle_slider.set(0)
        self.angle_slider.pack(fill="x", padx=12, pady=(0, 8))

        # Tombol Hapus & Reset
        action_row = ctk.CTkFrame(self.adjust_card, fg_color="transparent")
        action_row.pack(fill="x", padx=12, pady=(0, 10))

        self.delete_btn = ctk.CTkButton(
            action_row,
            text="🗑 Hapus",
            command=self.on_delete_selected,
            fg_color=BG_SURFACE,
            hover_color=ACCENT,
            text_color=FG_TEXT,
            font=("Segoe UI", 10, "bold"),
            height=30,
            corner_radius=8,
        )
        self.delete_btn.pack(side="left", fill="x", expand=True, padx=(0, 4))

        self.reset_btn = ctk.CTkButton(
            action_row,
            text="↺ Reset Semua",
            command=self.on_clear_all,
            fg_color=BG_SURFACE,
            hover_color=BORDER,
            text_color=ORANGE,
            font=("Segoe UI", 10, "bold"),
            height=30,
            corner_radius=8,
        )
        self.reset_btn.pack(side="left", fill="x", expand=True, padx=(4, 0))

        self.sync_selected_sticker(None)

    def _touch(self):
        if self.on_interaction:
            self.on_interaction()

    def pick_custom_image(self):
        """Buka dialog pilih gambar dari perangkat untuk dimasukkan seperti stiker."""
        self._touch()
        parent_win = None
        try:
            parent_win = self.winfo_toplevel()
        except tk.TclError:
            parent_win = None

        file_path = filedialog.askopenfilename(
            parent=parent_win,
            title="Pilih Gambar untuk Ditambahkan ke Foto",
            filetypes=[
                ("File Gambar", "*.png *.jpg *.jpeg *.webp *.bmp *.gif"),
                ("PNG Transparan", "*.png"),
                ("JPEG", "*.jpg *.jpeg"),
                ("Semua File", "*.*"),
            ],
        )
        self._touch()
        if not file_path:
            return
        try:
            asset = self.add_custom_image_from_path(file_path)
            if asset is None:
                raise ValueError("File gambar tidak valid.")
        except Exception as exc:
            messagebox.showerror(
                "Gagal Membuka Gambar",
                f"Gambar yang dipilih tidak dapat dimuat:\n{exc}",
                parent=parent_win,
            )

    def add_custom_image_from_path(self, file_path: str) -> Optional[StickerAsset]:
        """Validasi file gambar lokal, tambahkan ke galeri sesi, lalu tempel ke preview."""
        abs_path = os.path.abspath(file_path)
        if not os.path.isfile(abs_path):
            raise FileNotFoundError(f"File tidak ditemukan: {abs_path}")

        # Verifikasi file benar-benar gambar yang bisa dibuka Pillow
        with Image.open(abs_path) as check_img:
            check_img.load()

        filename = os.path.basename(abs_path)
        label = _format_sticker_label(filename)
        asset = StickerAsset(
            name=f"custom_{os.path.splitext(filename)[0]}",
            label=label,
            path=abs_path,
        )

        # Simpan ke daftar stiker sesi (di urutan atas) agar mudah dipakai lagi
        normalized = os.path.normcase(abs_path)
        if not any(os.path.normcase(os.path.abspath(s.path)) == normalized for s in self.stickers):
            self.stickers.insert(0, asset)
            if self.sticker_gallery is not None:
                self._rebuild_sticker_gallery()

        self.on_add_sticker(asset)
        return asset

    def toggle_sticker_gallery(self):
        """Tampilkan atau sembunyikan pilihan gambar stiker saat menu Tambahkan Stiker ditekan."""
        self._touch()
        if self._gallery_open:
            self._gallery_open = False
            self.add_sticker_btn.configure(text="✨  Tambahkan Stiker  ▾")
            if self.sticker_gallery is not None:
                self.sticker_gallery.pack_forget()
            self.hint_card.pack(fill="x", pady=(4, 0))
            return

        self._gallery_open = True
        self.add_sticker_btn.configure(text="✨  Tambahkan Stiker  ▴")
        self.hint_card.pack_forget()

        if self.sticker_gallery is None:
            self._build_sticker_gallery()

        if self.sticker_gallery is not None:
            self.sticker_gallery.pack(fill="both", expand=True)

    def _rebuild_sticker_gallery(self):
        was_open = self._gallery_open
        if self.sticker_gallery is not None:
            try:
                self.sticker_gallery.destroy()
            except tk.TclError:
                pass
            self.sticker_gallery = None
        self._thumb_refs.clear()
        if was_open:
            self._build_sticker_gallery()
            if self.sticker_gallery is not None:
                self.sticker_gallery.pack(fill="both", expand=True)

    def _build_sticker_gallery(self):
        self.sticker_gallery = ctk.CTkScrollableFrame(
            self.gallery_container,
            fg_color=BG_CARD,
            corner_radius=12,
            border_width=1,
            border_color=BORDER,
            scrollbar_button_color=BLUE,
            scrollbar_button_hover_color=INDIGO_HOVER,
        )
        self.sticker_gallery.grid_columnconfigure((0, 1), weight=1)
        bind_smooth_scroll(self.sticker_gallery, orientation="vertical", speed=1.1)

        if not self.stickers:
            ctk.CTkLabel(
                self.sticker_gallery,
                text="Belum ada gambar stiker di folder assets/stickers/",
                font=("Segoe UI", 11),
                text_color=ORANGE,
                wraplength=240,
            ).grid(row=0, column=0, columnspan=2, padx=12, pady=20)
            return

        for idx, asset in enumerate(self.stickers):
            row = idx // 2
            col = idx % 2
            try:
                with Image.open(asset.path) as raw:
                    thumb = ImageOps.exif_transpose(raw).convert("RGBA")
                    thumb.thumbnail((72, 72), Image.LANCZOS)
                ctk_img = ctk.CTkImage(light_image=thumb, dark_image=thumb, size=thumb.size)
                self._thumb_refs.append(ctk_img)
            except Exception:
                ctk_img = None

            btn = ctk.CTkButton(
                self.sticker_gallery,
                text=asset.label,
                image=ctk_img,
                compound="top",
                command=lambda a=asset: self.on_add_sticker(a),
                fg_color=BG_SURFACE,
                hover_color=BORDER,
                text_color=FG_TEXT,
                font=("Segoe UI", 10, "bold"),
                height=104,
                corner_radius=10,
                border_width=1,
                border_color=BORDER,
            )
            btn.grid(row=row, column=col, padx=5, pady=5, sticky="nsew")

    def sync_selected_sticker(self, stk: Optional[PlacedSticker]):
        """Tampilkan opsi adjust ukuran & putar hanya saat stiker/gambar sedang terpilih."""
        self._syncing_controls = True
        try:
            if stk is None:
                if self._adjust_visible:
                    self.adjust_card.pack_forget()
                    self._adjust_visible = False
            else:
                self.selected_lbl.configure(
                    text=f"Aktif: {stk.asset.label}",
                    text_color=GREEN,
                )
                self.size_slider.set(stk.scale)
                self.angle_slider.set(stk.angle)
                self.size_val_lbl.configure(text=f"{int(round(stk.scale * 100))}%")
                self.angle_val_lbl.configure(text=f"{int(round(stk.angle))}°")
                if not self._adjust_visible:
                    self.adjust_card.pack(
                        side="bottom",
                        fill="x",
                        padx=14,
                        pady=(6, 4),
                        before=self.gallery_container,
                    )
                    self._adjust_visible = True
        finally:
            self._syncing_controls = False

    def _handle_scale_slider(self, value: float):
        if self._syncing_controls:
            return
        self.size_val_lbl.configure(text=f"{int(round(value * 100))}%")
        self.on_scale_change(float(value))

    def _handle_angle_slider(self, value: float):
        if self._syncing_controls:
            return
        self.angle_val_lbl.configure(text=f"{int(round(value))}°")
        self.on_angle_change(float(value))
