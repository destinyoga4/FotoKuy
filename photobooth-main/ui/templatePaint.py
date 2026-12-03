import math
import os
import tkinter as tk
from tkinter import colorchooser, messagebox

import customtkinter as ctk
from PIL import Image, ImageColor, ImageDraw, ImageTk


from ui.theme import (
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
    BORDER_GLOW,
    CYAN,
    FG_DARK,
    FG_MUTED,
    FG_SOFT,
    FG_TEXT,
    GREEN,
    GREEN_HOVER,
    bind_smooth_scroll,
    render_pill_button_image,
    render_wave_strip,
)

MIN_CROP_SIZE = 50
MAX_UNDO_STEPS = 25

PALETTE_COLORS = [
    "#000000",
    "#ffffff",
    "#ef4444",
    "#f0627b",
    "#f97316",
    "#facc15",
    "#22c55e",
    "#34d3ad",
    "#38bdf8",
    "#3b82f6",
    "#8b5cf6",
    "#ec4899",
    "#94a3b8",
    "#fef3c7",
]

SHAPE_TOOLS = {"line", "rectangle", "oval", "triangle", "diamond", "star"}

TOOL_HINTS = {
    "brush": "Klik & geser pada kanvas untuk menggambar dengan kuas.",
    "eraser": "Klik & geser untuk menghapus kembali ke warna latar.",
    "line": "Geser untuk membuat garis • Tahan Shift untuk sudut 45°.",
    "rectangle": "Geser untuk membuat kotak • Tahan Shift untuk persegi.",
    "oval": "Geser untuk membuat lingkaran • Tahan Shift untuk bulat sempurna.",
    "triangle": "Geser untuk membuat segitiga • Tahan Shift untuk proporsi 1:1.",
    "diamond": "Geser untuk membuat belah ketupat • Tahan Shift untuk 1:1.",
    "star": "Geser untuk membuat bintang • Tahan Shift untuk proporsi 1:1.",
    "crop": "Geser kotak area crop • Tekan Enter untuk potong, Esc untuk batal.",
}


def hex_to_rgba(color_hex: str, alpha: int = 255) -> tuple[int, int, int, int]:
    """Konversi string hex warna menjadi tuple RGBA."""
    rgb = ImageColor.getrgb(color_hex)
    return (rgb[0], rgb[1], rgb[2], alpha)


def constrain_end_point(
    start_pt: tuple[float, float],
    end_pt: tuple[float, float],
    tool: str,
    shift_pressed: bool = False,
    aspect_ratio: float | None = None,
) -> tuple[float, float]:
    """Sesuaikan titik akhir saat Shift ditekan (1:1 untuk shape atau snap 45° untuk garis)."""
    if not shift_pressed:
        return end_pt

    x0, y0 = start_pt
    x1, y1 = end_pt
    dx = x1 - x0
    dy = y1 - y0

    if tool == "line":
        length = math.hypot(dx, dy)
        if length == 0:
            return end_pt
        angle = math.atan2(dy, dx)
        snapped = round(angle / (math.pi / 4)) * (math.pi / 4)
        return (x0 + length * math.cos(snapped), y0 + length * math.sin(snapped))

    if tool == "crop" and aspect_ratio and aspect_ratio > 0:
        abs_dx = abs(dx)
        abs_dy = abs(dy)
        if abs_dx / aspect_ratio >= abs_dy:
            new_w = abs_dx
            new_h = abs_dx / aspect_ratio
        else:
            new_h = abs_dy
            new_w = abs_dy * aspect_ratio
        sx = 1.0 if dx >= 0 else -1.0
        sy = 1.0 if dy >= 0 else -1.0
        return (x0 + sx * new_w, y0 + sy * new_h)

    side = max(abs(dx), abs(dy))
    sx = 1.0 if dx >= 0 else -1.0
    sy = 1.0 if dy >= 0 else -1.0
    return (x0 + sx * side, y0 + sy * side)


def normalize_box(
    p0: tuple[float, float],
    p1: tuple[float, float],
) -> tuple[float, float, float, float]:
    """Normalisasi dua titik menjadi (left, top, right, bottom)."""
    x0, y0 = p0
    x1, y1 = p1
    return (min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))


def compute_triangle_points(
    left: float, top: float, right: float, bottom: float
) -> list[tuple[float, float]]:
    """Hitung titik segitiga sama kaki di dalam bounding box."""
    mid_x = (left + right) / 2.0
    return [(mid_x, top), (right, bottom), (left, bottom)]


def compute_diamond_points(
    left: float, top: float, right: float, bottom: float
) -> list[tuple[float, float]]:
    """Hitung titik belah ketupat di dalam bounding box."""
    mid_x = (left + right) / 2.0
    mid_y = (top + bottom) / 2.0
    return [(mid_x, top), (right, mid_y), (mid_x, bottom), (left, mid_y)]


def compute_star_points(
    left: float,
    top: float,
    right: float,
    bottom: float,
    num_points: int = 5,
    inner_ratio: float = 0.4,
) -> list[tuple[float, float]]:
    """Hitung koordinat bintang berujung lima di dalam bounding box."""
    cx = (left + right) / 2.0
    cy = (top + bottom) / 2.0
    rx = max((right - left) / 2.0, 0.5)
    ry = max((bottom - top) / 2.0, 0.5)
    pts: list[tuple[float, float]] = []
    step = math.pi / num_points
    for i in range(num_points * 2):
        angle = -math.pi / 2.0 + i * step
        factor = 1.0 if i % 2 == 0 else inner_ratio
        pts.append((cx + rx * factor * math.cos(angle), cy + ry * factor * math.sin(angle)))
    return pts


def compute_stroke_bbox(
    points: list[tuple[float, float]],
    stroke_width: int,
    image_size: tuple[int, int],
) -> tuple[int, int, int, int]:
    """Hitung bounding box kotor (x0, y0, x1, y1) untuk daftar titik, terklip ke ukuran gambar."""
    w, h = image_size
    if not points:
        return (0, 0, w, h)
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    pad = max(2, stroke_width // 2 + 4)
    x0 = max(0, int(math.floor(min(xs))) - pad)
    y0 = max(0, int(math.floor(min(ys))) - pad)
    x1 = min(w, int(math.ceil(max(xs))) + pad)
    y1 = min(h, int(math.ceil(max(ys))) + pad)
    if x1 <= x0:
        x1 = min(w, x0 + 1)
    if y1 <= y0:
        y1 = min(h, y0 + 1)
    return (x0, y0, x1, y1)


def draw_brush_stroke_pil(
    image: Image.Image,
    points: list[tuple[float, float]],
    color_hex: str,
    size: int,
) -> None:
    """Render goresan kuas halus berujung bulat langsung ke image PIL."""
    if not points:
        return

    rgba = hex_to_rgba(color_hex)
    draw = ImageDraw.Draw(image)
    brush_size = max(1, int(round(size)))
    radius = brush_size / 2.0

    int_pts = [(int(round(px)), int(round(py))) for px, py in points]

    if len(int_pts) == 1:
        px, py = int_pts[0]
        if brush_size <= 1:
            draw.point((px, py), fill=rgba)
        else:
            draw.ellipse(
                (px - radius, py - radius, px + radius, py + radius),
                fill=rgba,
            )
        return

    draw.line(int_pts, fill=rgba, width=brush_size)

    if brush_size > 2:
        for px, py in int_pts:
            draw.ellipse(
                (px - radius, py - radius, px + radius, py + radius),
                fill=rgba,
            )


def draw_shape_pil(
    image: Image.Image,
    shape_type: str,
    start_pt: tuple[float, float],
    end_pt: tuple[float, float],
    color_hex: str,
    stroke_width: int,
    filled: bool = False,
) -> None:
    """Render shape (garis, kotak, lingkaran, segitiga, ketupat, bintang) ke image PIL."""
    rgba = hex_to_rgba(color_hex)
    draw = ImageDraw.Draw(image)
    width = max(1, int(round(stroke_width)))

    if shape_type == "line":
        x0, y0 = int(round(start_pt[0])), int(round(start_pt[1]))
        x1, y1 = int(round(end_pt[0])), int(round(end_pt[1]))
        draw.line([(x0, y0), (x1, y1)], fill=rgba, width=width)
        if width > 2:
            r = width / 2.0
            draw.ellipse((x0 - r, y0 - r, x0 + r, y0 + r), fill=rgba)
            draw.ellipse((x1 - r, y1 - r, x1 + r, y1 + r), fill=rgba)
        return

    left, top, right, bottom = normalize_box(start_pt, end_pt)
    fill_color = rgba if filled else None
    outline_color = None if filled else rgba
    outline_width = 0 if filled else width

    if shape_type == "rectangle":
        draw.rectangle(
            [left, top, right, bottom],
            fill=fill_color,
            outline=outline_color,
            width=outline_width,
        )
    elif shape_type == "oval":
        draw.ellipse(
            [left, top, right, bottom],
            fill=fill_color,
            outline=outline_color,
            width=outline_width,
        )
    elif shape_type == "triangle":
        pts = compute_triangle_points(left, top, right, bottom)
        draw.polygon(
            pts,
            fill=fill_color,
            outline=outline_color,
            width=outline_width,
        )
    elif shape_type == "diamond":
        pts = compute_diamond_points(left, top, right, bottom)
        draw.polygon(
            pts,
            fill=fill_color,
            outline=outline_color,
            width=outline_width,
        )
    elif shape_type == "star":
        pts = compute_star_points(left, top, right, bottom)
        draw.polygon(
            pts,
            fill=fill_color,
            outline=outline_color,
            width=outline_width,
        )


def apply_crop_pil(
    image: Image.Image,
    crop_rect: tuple[float, float, float, float],
    fit_size: tuple[int, int] | None = None,
) -> Image.Image:
    """Potong gambar ke area crop_rect; bila fit_size diisi, resize ke fit_size."""
    left, top, right, bottom = crop_rect
    x0 = max(0, min(int(round(min(left, right))), image.width - 1))
    y0 = max(0, min(int(round(min(top, bottom))), image.height - 1))
    x1 = max(x0 + 1, min(int(round(max(left, right))), image.width))
    y1 = max(y0 + 1, min(int(round(max(top, bottom))), image.height))

    cropped = image.crop((x0, y0, x1, y1))
    if fit_size is not None and cropped.size != fit_size:
        cropped = cropped.resize(fit_size, Image.Resampling.LANCZOS)
    return cropped


class TemplatePaintPage(ctk.CTkFrame):
    """Halaman Paint untuk menggambar desain template baru secara cepat dan responsif."""

    def __init__(
        self,
        parent,
        setup_data,
        on_back=None,
        on_continue=None,
    ):
        super().__init__(parent, fg_color=BG_DARK)

        self.setup_data = dict(setup_data)
        self.on_back = on_back
        self.on_continue = on_continue

        self.initial_width = int(self.setup_data.get("initial_width", self.setup_data["width"]))
        self.initial_height = int(self.setup_data.get("initial_height", self.setup_data["height"]))
        self.img_width = int(self.setup_data["width"])
        self.img_height = int(self.setup_data["height"])

        self.canvas_bg_color = "#ffffff"
        self.active_color = "#111c31"
        self.active_tool = "brush"
        self.brush_size = 10
        self.shape_filled = False

        # Backing store full-res + display cache (hybrid rendering untuk anti-lag)
        self.canvas_image = self._load_initial_image()
        self.img_width, self.img_height = self.canvas_image.size
        self._display_image: Image.Image | None = None
        self._tk_image: ImageTk.PhotoImage | None = None
        self._bg_item_id: int | None = None
        self._paper_border_id: int | None = None
        self._cursor_ring_id: int | None = None

        self.canvas_scale = 1.0
        self.origin_x = 0.0
        self.origin_y = 0.0
        self.disp_width = 1
        self.disp_height = 1

        # State interaksi aktif (hanya vector canvas item selama drag)
        self._is_drawing = False
        self._stroke_points: list[tuple[float, float]] = []
        self._last_canvas_pt: tuple[float, float] | None = None
        self._shape_start: tuple[float, float] | None = None
        self._shape_preview_id: int | None = None

        # State crop
        self._crop_rect: tuple[int, int, int, int] | None = None
        self._crop_drag_start: tuple[float, float] | None = None

        # Undo / Redo stack
        self.undo_stack: list[dict] = []
        self.redo_stack: list[dict] = []

        # UI variables
        self.brush_size_var = ctk.IntVar(value=self.brush_size)
        self.shape_fill_var = ctk.StringVar(value="Outline")
        self.tool_buttons: dict[str, ctk.CTkButton] = {}
        self.color_swatches: dict[str, ctk.CTkButton] = {}
        self._resize_after = None
        self._shortcut_binds: list[tuple[str, str]] = []

        # State header canvas
        self._header_h = 74
        self._header_bg_tk = None
        self._back_normal_tk = None
        self._back_hover_tk = None
        self._back_img_id = None
        self._back_rect = (0, 0, 0, 0)
        self._back_hovered = False
        self._header_resize_after = None
        self._last_header_w = 0

        self.build_ui()
        self._bind_shortcuts()
        self.select_tool("brush")
        self.select_color(self.active_color)
        self.after(60, self.refresh_full_display)

    def _load_initial_image(self) -> Image.Image:
        existing_path = self.setup_data.get("paint_image_path") or self.setup_data.get(
            "cropped_image_path"
        )
        if existing_path and os.path.isfile(existing_path):
            try:
                with Image.open(existing_path) as loaded:
                    return loaded.convert("RGBA")
            except Exception:
                pass
        return Image.new(
            "RGBA",
            (self.img_width, self.img_height),
            hex_to_rgba(self.canvas_bg_color),
        )

    def _bind_shortcuts(self):
        top = self.winfo_toplevel()
        bindings = [
            ("<Control-z>", self._on_undo_key),
            ("<Control-Z>", self._on_undo_key),
            ("<Control-y>", self._on_redo_key),
            ("<Control-Y>", self._on_redo_key),
            ("<Control-Shift-z>", self._on_redo_key),
            ("<Control-Shift-Z>", self._on_redo_key),
            ("<Return>", self._on_enter_key),
            ("<Escape>", self._on_escape_key),
        ]
        for seq, handler in bindings:
            funcid = top.bind(seq, handler, add="+")
            if funcid:
                self._shortcut_binds.append((seq, funcid))
        self.bind("<Destroy>", self._unbind_shortcuts, add="+")

    def _unbind_shortcuts(self, event=None):
        if event is not None and event.widget is not self:
            return
        for attr in ("_resize_after", "_header_resize_after"):
            after_id = getattr(self, attr, None)
            if after_id is not None:
                try:
                    self.after_cancel(after_id)
                except tk.TclError:
                    pass
                setattr(self, attr, None)
        try:
            top = self.winfo_toplevel()
        except Exception:
            return
        for seq, funcid in self._shortcut_binds:
            try:
                top.unbind(seq, funcid)
            except Exception:
                pass
        self._shortcut_binds.clear()

    def _on_undo_key(self, _event=None):
        if not self.winfo_exists():
            return None
        self.undo()
        return "break"

    def _on_redo_key(self, _event=None):
        if not self.winfo_exists():
            return None
        self.redo()
        return "break"

    def _on_enter_key(self, _event=None):
        if not self.winfo_exists():
            return None
        if self.active_tool == "crop" and self._crop_rect is not None:
            self.apply_crop(fit_to_initial=False)
            return "break"
        return None

    def _on_escape_key(self, _event=None):
        if not self.winfo_exists():
            return None
        if self._crop_rect is not None:
            self.clear_crop_selection()
            return "break"
        return None

    def build_ui(self):
        self.build_header()
        self.build_content()

    def build_header(self):
        self.header_canvas = tk.Canvas(
            self,
            height=self._header_h,
            bg=BG_DARK,
            highlightthickness=0,
            bd=0,
        )
        self.header_canvas.pack(fill="x")

        self._back_normal_tk = ImageTk.PhotoImage(
            render_pill_button_image(118, 36, hovered=False),
            master=self,
        )
        self._back_hover_tk = ImageTk.PhotoImage(
            render_pill_button_image(118, 36, hovered=True),
            master=self,
        )

        self._header_actions = ctk.CTkFrame(
            self.header_canvas,
            fg_color=BG_MID,
            corner_radius=14,
            border_width=1,
            border_color=BORDER,
        )

        self.undo_button = ctk.CTkButton(
            self._header_actions,
            text="↶ Undo",
            width=84,
            height=34,
            corner_radius=10,
            fg_color=BG_SURFACE,
            hover_color=BG_SURFACE_HOVER,
            text_color=FG_TEXT,
            font=("Segoe UI", 12, "bold"),
            state="disabled",
            command=self.undo,
        )
        self.undo_button.pack(side="left", padx=(6, 4), pady=5)

        self.redo_button = ctk.CTkButton(
            self._header_actions,
            text="↷ Redo",
            width=84,
            height=34,
            corner_radius=10,
            fg_color=BG_SURFACE,
            hover_color=BG_SURFACE_HOVER,
            text_color=FG_TEXT,
            font=("Segoe UI", 12, "bold"),
            state="disabled",
            command=self.redo,
        )
        self.redo_button.pack(side="left", padx=4, pady=5)

        self.continue_button = ctk.CTkButton(
            self._header_actions,
            text="Lanjut Atur Slot Foto  →",
            width=196,
            height=36,
            corner_radius=10,
            fg_color=GREEN,
            hover_color=GREEN_HOVER,
            text_color=FG_DARK,
            font=("Segoe UI", 12, "bold"),
            command=self.continue_to_slot_editor,
        )
        self.continue_button.pack(side="left", padx=(6, 6), pady=5)

        self.header_canvas.bind("<Configure>", self._on_header_resize)
        self.header_canvas.bind("<Motion>", self._on_header_motion)
        self.header_canvas.bind("<Leave>", self._on_header_leave)
        self.header_canvas.bind("<Button-1>", self._on_header_click)
        self.after(10, self._render_header)

    def _on_header_resize(self, _event=None):
        if self._header_resize_after is not None:
            try:
                self.after_cancel(self._header_resize_after)
            except tk.TclError:
                pass
        self._header_resize_after = self.after(55, self._render_header)

    def _render_header(self):
        self._header_resize_after = None
        try:
            if not self.winfo_exists() or not self.header_canvas.winfo_exists():
                return
        except tk.TclError:
            return

        w = max(self.header_canvas.winfo_width(), 1)
        if w < 120:
            w = 1200
        if abs(w - self._last_header_w) < 8 and self._header_bg_tk is not None:
            return
        self._last_header_w = w
        h = self._header_h

        self._header_bg_tk = ImageTk.PhotoImage(
            render_wave_strip(w, h, style="header_studio"),
            master=self,
        )

        c = self.header_canvas
        c.delete("all")
        c.create_image(0, 0, anchor="nw", image=self._header_bg_tk)

        bx0, by0 = 24, (h - 36) // 2
        bw, bh = 118, 36
        self._back_rect = (bx0, by0, bx0 + bw, by0 + bh)
        self._back_img_id = c.create_image(
            bx0,
            by0,
            anchor="nw",
            image=self._back_hover_tk if self._back_hovered else self._back_normal_tk,
        )
        c.create_text(
            bx0 + bw // 2,
            by0 + bh // 2,
            text="←  Kembali",
            font=("Segoe UI", 11, "bold"),
            fill=FG_TEXT,
        )

        div_x = bx0 + bw + 18
        c.create_line(div_x, by0 + 4, div_x, by0 + bh - 4, fill=BORDER, width=1)

        c.create_text(
            div_x + 18,
            h // 2 - 12,
            text="TEMPLATE STUDIO",
            anchor="w",
            font=("Segoe UI", 9, "bold"),
            fill=CYAN,
        )
        c.create_text(
            div_x + 18,
            h // 2 + 9,
            text="Gambar Template (Paint)",
            anchor="w",
            font=("Segoe UI", 16, "bold"),
            fill=FG_TEXT,
        )

        c.create_window(w - 20, h // 2, window=self._header_actions, anchor="e")

    def _point_in_back(self, x: int, y: int) -> bool:
        r = self._back_rect
        return r[0] <= x <= r[2] and r[1] <= y <= r[3]

    def _on_header_motion(self, event):
        hov = self._point_in_back(event.x, event.y)
        if hov != self._back_hovered:
            self._back_hovered = hov
            if self._back_img_id is not None:
                self.header_canvas.itemconfigure(
                    self._back_img_id,
                    image=self._back_hover_tk if hov else self._back_normal_tk,
                )
        self.header_canvas.configure(cursor="hand2" if hov else "")

    def _on_header_leave(self, _event=None):
        if self._back_hovered:
            self._back_hovered = False
            if self._back_img_id is not None:
                self.header_canvas.itemconfigure(self._back_img_id, image=self._back_normal_tk)
        self.header_canvas.configure(cursor="")

    def _on_header_click(self, event):
        if self._point_in_back(event.x, event.y):
            self.go_back()

    def build_content(self):
        content = ctk.CTkFrame(self, fg_color="transparent")
        content.pack(fill="both", expand=True, padx=26, pady=(16, 20))

        content.grid_columnconfigure(0, weight=0, minsize=330)
        content.grid_columnconfigure(1, weight=1)
        content.grid_rowconfigure(0, weight=1)

        self.build_control_panel(content)
        self.build_canvas_panel(content)

    def build_control_panel(self, parent):
        self.control_panel = ctk.CTkScrollableFrame(
            parent,
            width=318,
            fg_color=BG_MID,
            corner_radius=18,
            border_width=1,
            border_color=BORDER,
            scrollbar_fg_color=BG_MID,
            scrollbar_button_color=BG_SURFACE,
            scrollbar_button_hover_color=BLUE,
        )
        self.control_panel.grid(row=0, column=0, padx=(0, 18), sticky="nsew")
        bind_smooth_scroll(self.control_panel, orientation="vertical", speed=1.15)

        # Info Ringkas Template
        info_card = ctk.CTkFrame(
            self.control_panel,
            fg_color=BG_CARD,
            corner_radius=14,
            border_width=1,
            border_color=BORDER,
        )
        info_card.pack(fill="x", padx=14, pady=(14, 12))

        ctk.CTkLabel(
            info_card,
            text=self.setup_data["name"],
            font=("Segoe UI", 14, "bold"),
            text_color=FG_TEXT,
        ).pack(anchor="w", padx=14, pady=(12, 2))

        self.canvas_size_label = ctk.CTkLabel(
            info_card,
            text=f"Kanvas: {self.img_width} × {self.img_height} px",
            font=("Segoe UI", 12, "bold"),
            text_color=CYAN,
        )
        self.canvas_size_label.pack(anchor="w", padx=14, pady=(0, 12))

        # Section: Alat Gambar & Crop
        ctk.CTkLabel(
            self.control_panel,
            text="ALAT GAMBAR & CROP",
            font=("Segoe UI", 10, "bold"),
            text_color=CYAN,
        ).pack(anchor="w", padx=18, pady=(2, 6))

        tools_grid = ctk.CTkFrame(self.control_panel, fg_color="transparent")
        tools_grid.pack(fill="x", padx=12, pady=(0, 12))
        tools_grid.grid_columnconfigure(0, weight=1)
        tools_grid.grid_columnconfigure(1, weight=1)

        tool_specs = [
            ("brush", "🖌️ Kuas"),
            ("eraser", "🧹 Penghapus"),
            ("crop", "✂️ Crop"),
            ("line", "╱ Garis"),
            ("rectangle", "▭ Kotak"),
            ("oval", "◯ Lingkaran"),
            ("triangle", "△ Segitiga"),
            ("star", "★ Bintang"),
            ("diamond", "◇ Ketupat"),
        ]

        for idx, (tool_id, label) in enumerate(tool_specs):
            row = idx // 2
            col = idx % 2
            btn = ctk.CTkButton(
                tools_grid,
                text=label,
                height=38,
                corner_radius=10,
                fg_color=BG_CARD,
                hover_color=BG_SURFACE,
                border_width=1,
                border_color=BORDER,
                text_color=FG_TEXT,
                font=("Segoe UI", 12, "bold"),
                command=lambda tid=tool_id: self.select_tool(tid),
            )
            btn.grid(row=row, column=col, padx=4, pady=4, sticky="ew")
            self.tool_buttons[tool_id] = btn

        # Section: Gaya Bentuk & Ukuran Kuas
        stroke_card = ctk.CTkFrame(
            self.control_panel,
            fg_color=BG_CARD,
            corner_radius=14,
            border_width=1,
            border_color=BORDER,
        )
        stroke_card.pack(fill="x", padx=14, pady=(0, 12))

        size_header = ctk.CTkFrame(stroke_card, fg_color="transparent")
        size_header.pack(fill="x", padx=14, pady=(12, 4))

        ctk.CTkLabel(
            size_header,
            text="Ukuran Kuas / Garis",
            font=("Segoe UI", 12, "bold"),
            text_color=FG_TEXT,
        ).pack(side="left")

        self.brush_size_label = ctk.CTkLabel(
            size_header,
            text=f"{self.brush_size} px",
            font=("Segoe UI", 12, "bold"),
            text_color=BLUE_LIGHT,
        )
        self.brush_size_label.pack(side="right")

        self.size_slider = ctk.CTkSlider(
            stroke_card,
            from_=1,
            to=60,
            number_of_steps=59,
            variable=self.brush_size_var,
            button_color=BLUE,
            button_hover_color=BLUE_HOVER,
            progress_color=CYAN,
            fg_color=BG_INPUT,
            command=self.on_brush_size_changed,
        )
        self.size_slider.pack(fill="x", padx=14, pady=(4, 12))

        ctk.CTkLabel(
            stroke_card,
            text="Mode Bentuk (Shape)",
            font=("Segoe UI", 12, "bold"),
            text_color=FG_TEXT,
        ).pack(anchor="w", padx=14, pady=(2, 6))

        self.shape_mode_seg = ctk.CTkSegmentedButton(
            stroke_card,
            values=["Outline", "Isi Penuh"],
            variable=self.shape_fill_var,
            selected_color=BLUE,
            selected_hover_color=BLUE_HOVER,
            unselected_color=BG_SURFACE,
            unselected_hover_color=BG_SURFACE_HOVER,
            text_color=FG_TEXT,
            command=self.on_shape_mode_changed,
        )
        self.shape_mode_seg.pack(fill="x", padx=14, pady=(0, 14))

        # Section: Warna
        color_card = ctk.CTkFrame(
            self.control_panel,
            fg_color=BG_CARD,
            corner_radius=14,
            border_width=1,
            border_color=BORDER,
        )
        color_card.pack(fill="x", padx=14, pady=(0, 12))

        color_header = ctk.CTkFrame(color_card, fg_color="transparent")
        color_header.pack(fill="x", padx=14, pady=(12, 8))

        ctk.CTkLabel(
            color_header,
            text="Warna",
            font=("Segoe UI", 12, "bold"),
            text_color=FG_TEXT,
        ).pack(side="left")

        self.active_color_badge = ctk.CTkFrame(
            color_header,
            width=28,
            height=22,
            corner_radius=6,
            fg_color=self.active_color,
            border_width=2,
            border_color=FG_TEXT,
        )
        self.active_color_badge.pack(side="right")

        self.active_color_hex_label = ctk.CTkLabel(
            color_header,
            text=self.active_color.upper(),
            font=("Consolas", 10, "bold"),
            text_color=FG_MUTED,
        )
        self.active_color_hex_label.pack(side="right", padx=(0, 8))

        palette_frame = ctk.CTkFrame(color_card, fg_color="transparent")
        palette_frame.pack(fill="x", padx=12, pady=(0, 8))
        for col in range(7):
            palette_frame.grid_columnconfigure(col, weight=1)

        for idx, hex_color in enumerate(PALETTE_COLORS):
            r = idx // 7
            c = idx % 7
            swatch = ctk.CTkButton(
                palette_frame,
                text="",
                width=30,
                height=28,
                corner_radius=7,
                fg_color=hex_color,
                hover_color=hex_color,
                border_width=2,
                border_color=BORDER,
                command=lambda ch=hex_color: self.select_color(ch),
            )
            swatch.grid(row=r, column=c, padx=3, pady=3)
            self.color_swatches[hex_color] = swatch

        pick_color_btn = ctk.CTkButton(
            color_card,
            text="🎨  Pilih Warna Bebas...",
            height=34,
            corner_radius=10,
            fg_color=BG_SURFACE,
            hover_color=BG_SURFACE_HOVER,
            border_width=1,
            border_color=BORDER,
            text_color=FG_TEXT,
            font=("Segoe UI", 12, "bold"),
            command=self.choose_custom_color,
        )
        pick_color_btn.pack(fill="x", padx=14, pady=(4, 14))

        # Section: Crop Controls
        self.crop_card = ctk.CTkFrame(
            self.control_panel,
            fg_color=BG_CARD,
            corner_radius=14,
            border_width=1,
            border_color=BORDER,
        )
        self.crop_card.pack(fill="x", padx=14, pady=(0, 12))

        ctk.CTkLabel(
            self.crop_card,
            text="Potong Kanvas (Crop)",
            font=("Segoe UI", 12, "bold"),
            text_color=FG_TEXT,
        ).pack(anchor="w", padx=14, pady=(12, 4))

        self.crop_info_label = ctk.CTkLabel(
            self.crop_card,
            text="Pilih alat Crop lalu seret di kanvas.",
            font=("Segoe UI", 11),
            text_color=FG_MUTED,
            wraplength=260,
            justify="left",
        )
        self.crop_info_label.pack(anchor="w", padx=14, pady=(0, 10))

        self.apply_crop_btn = ctk.CTkButton(
            self.crop_card,
            text="✂️  Potong Kanvas",
            height=36,
            corner_radius=10,
            fg_color=BLUE,
            hover_color=BLUE_HOVER,
            text_color=FG_TEXT,
            font=("Segoe UI", 12, "bold"),
            state="disabled",
            command=lambda: self.apply_crop(fit_to_initial=False),
        )
        self.apply_crop_btn.pack(fill="x", padx=14, pady=(0, 6))

        self.apply_crop_fit_btn = ctk.CTkButton(
            self.crop_card,
            text="⤢  Crop & Fit ke Resolusi Awal",
            height=36,
            corner_radius=10,
            fg_color=BG_SURFACE,
            hover_color=BG_SURFACE_HOVER,
            border_width=1,
            border_color=BORDER,
            text_color=FG_TEXT,
            font=("Segoe UI", 11, "bold"),
            state="disabled",
            command=lambda: self.apply_crop(fit_to_initial=True),
        )
        self.apply_crop_fit_btn.pack(fill="x", padx=14, pady=(0, 6))

        self.cancel_crop_btn = ctk.CTkButton(
            self.crop_card,
            text="Batal Seleksi",
            height=32,
            corner_radius=10,
            fg_color="transparent",
            hover_color=BG_SURFACE,
            border_width=1,
            border_color=BORDER,
            text_color=FG_MUTED,
            font=("Segoe UI", 11),
            state="disabled",
            command=self.clear_crop_selection,
        )
        self.cancel_crop_btn.pack(fill="x", padx=14, pady=(0, 14))

        # Section: Latar Belakang & Reset
        bg_card = ctk.CTkFrame(
            self.control_panel,
            fg_color=BG_CARD,
            corner_radius=14,
            border_width=1,
            border_color=BORDER,
        )
        bg_card.pack(fill="x", padx=14, pady=(0, 16))

        ctk.CTkLabel(
            bg_card,
            text="Kanvas & Latar",
            font=("Segoe UI", 12, "bold"),
            text_color=FG_TEXT,
        ).pack(anchor="w", padx=14, pady=(12, 8))

        ctk.CTkButton(
            bg_card,
            text="🪣  Isi Latar dengan Warna Aktif",
            height=36,
            corner_radius=10,
            fg_color=BG_SURFACE,
            hover_color=BG_SURFACE_HOVER,
            border_width=1,
            border_color=BORDER,
            text_color=FG_TEXT,
            font=("Segoe UI", 12, "bold"),
            command=self.fill_background_with_active_color,
        ).pack(fill="x", padx=14, pady=(0, 6))

        ctk.CTkButton(
            bg_card,
            text="🗑️  Bersihkan Kanvas (Putih)",
            height=36,
            corner_radius=10,
            fg_color="#381427",
            hover_color=ACCENT,
            border_width=1,
            border_color="#6b1d3d",
            text_color="#fecdd3",
            font=("Segoe UI", 12, "bold"),
            command=self.clear_canvas,
        ).pack(fill="x", padx=14, pady=(0, 14))

    def build_canvas_panel(self, parent):
        canvas_panel = ctk.CTkFrame(
            parent,
            fg_color=BG_MID,
            corner_radius=18,
            border_width=1,
            border_color=BORDER,
        )
        canvas_panel.grid(row=0, column=1, sticky="nsew")

        header_row = ctk.CTkFrame(canvas_panel, fg_color="transparent")
        header_row.pack(fill="x", padx=22, pady=(16, 8))

        ctk.CTkLabel(
            header_row,
            text="KANVAS GAMBAR",
            font=("Segoe UI", 11, "bold"),
            text_color=CYAN,
        ).pack(side="left")

        self.hint_label = ctk.CTkLabel(
            header_row,
            text=TOOL_HINTS["brush"],
            font=("Segoe UI", 12),
            text_color=FG_SOFT,
        )
        self.hint_label.pack(side="right")

        stage_frame = ctk.CTkFrame(
            canvas_panel,
            fg_color="#050a14",
            corner_radius=14,
            border_width=1,
            border_color=BORDER,
        )
        stage_frame.pack(fill="both", expand=True, padx=20, pady=(0, 20))

        self.paint_canvas = tk.Canvas(
            stage_frame,
            bg="#050a14",
            highlightthickness=0,
            bd=0,
        )
        self.paint_canvas.pack(fill="both", expand=True, padx=4, pady=4)

        self.paint_canvas.bind("<Configure>", self.on_canvas_resize)
        self.paint_canvas.bind("<ButtonPress-1>", self.on_canvas_press)
        self.paint_canvas.bind("<B1-Motion>", self.on_canvas_drag)
        self.paint_canvas.bind("<ButtonRelease-1>", self.on_canvas_release)
        self.paint_canvas.bind("<Motion>", self.on_canvas_hover)
        self.paint_canvas.bind("<Leave>", self.on_canvas_leave)

    def select_tool(self, tool_id: str):
        if self.active_tool == "crop" and tool_id != "crop":
            self.clear_crop_selection()

        self.active_tool = tool_id

        for tid, btn in self.tool_buttons.items():
            if tid == tool_id:
                btn.configure(
                    fg_color=BLUE,
                    border_color=CYAN,
                    border_width=2,
                    text_color=FG_TEXT,
                )
            else:
                btn.configure(
                    fg_color=BG_CARD,
                    border_color=BORDER,
                    border_width=1,
                    text_color=FG_SOFT,
                )

        if hasattr(self, "crop_card"):
            self.crop_card.configure(
                border_color=BORDER_GLOW if tool_id == "crop" else BORDER
            )

        self.hint_label.configure(text=TOOL_HINTS.get(tool_id, ""))

        if tool_id in ("brush", "eraser"):
            self.paint_canvas.configure(cursor="tcross")
        else:
            self.paint_canvas.configure(cursor="crosshair")
            self._hide_cursor_ring()

    def select_color(self, hex_color: str):
        self.active_color = hex_color
        self.active_color_badge.configure(fg_color=hex_color)
        if hasattr(self, "active_color_hex_label"):
            self.active_color_hex_label.configure(text=hex_color.upper())
        for ch, swatch in self.color_swatches.items():
            if ch.lower() == hex_color.lower():
                swatch.configure(border_color=CYAN, border_width=3)
            else:
                swatch.configure(border_color=BORDER, border_width=2)

    def choose_custom_color(self):
        _, hex_color = colorchooser.askcolor(
            color=self.active_color,
            title="Pilih Warna Kuas / Bentuk",
        )
        if hex_color:
            self.select_color(hex_color)

    def on_brush_size_changed(self, value):
        self.brush_size = max(1, int(round(float(value))))
        self.brush_size_label.configure(text=f"{self.brush_size} px")

    def on_shape_mode_changed(self, value: str):
        self.shape_filled = value == "Isi Penuh"

    def on_canvas_resize(self, _event=None):
        if self._resize_after is not None:
            try:
                self.after_cancel(self._resize_after)
            except Exception:
                pass
        self._resize_after = self.after(90, self.refresh_full_display)

    def calculate_canvas_transform(self) -> tuple[int, int]:
        canvas_w = max(self.paint_canvas.winfo_width(), 2)
        canvas_h = max(self.paint_canvas.winfo_height(), 2)
        avail_w = max(canvas_w - 40, 1)
        avail_h = max(canvas_h - 40, 1)

        self.canvas_scale = min(
            avail_w / max(self.img_width, 1),
            avail_h / max(self.img_height, 1),
        )

        self.disp_width = max(1, int(round(self.img_width * self.canvas_scale)))
        self.disp_height = max(1, int(round(self.img_height * self.canvas_scale)))
        self.origin_x = (canvas_w - self.disp_width) / 2.0
        self.origin_y = (canvas_h - self.disp_height) / 2.0
        return self.disp_width, self.disp_height

    def canvas_to_image(self, cx: float, cy: float, clamp: bool = True) -> tuple[float, float]:
        ix = (cx - self.origin_x) / max(self.canvas_scale, 1e-6)
        iy = (cy - self.origin_y) / max(self.canvas_scale, 1e-6)
        if clamp:
            ix = max(0.0, min(ix, float(self.img_width)))
            iy = max(0.0, min(iy, float(self.img_height)))
        return ix, iy

    def image_to_canvas(self, ix: float, iy: float) -> tuple[float, float]:
        return (
            self.origin_x + ix * self.canvas_scale,
            self.origin_y + iy * self.canvas_scale,
        )

    def _is_inside_paper(self, cx: float, cy: float) -> bool:
        return (
            self.origin_x <= cx <= self.origin_x + self.disp_width
            and self.origin_y <= cy <= self.origin_y + self.disp_height
        )

    def refresh_full_display(self):
        self._resize_after = None
        if not self.winfo_exists():
            return
        if self.paint_canvas.winfo_width() <= 10 or self.paint_canvas.winfo_height() <= 10:
            self.after(60, self.refresh_full_display)
            return

        disp_w, disp_h = self.calculate_canvas_transform()
        self._display_image = self.canvas_image.resize(
            (disp_w, disp_h),
            Image.Resampling.BILINEAR,
        )
        self._tk_image = ImageTk.PhotoImage(
            self._display_image,
            master=self.paint_canvas,
        )

        self.paint_canvas.delete("all")
        self._cursor_ring_id = None
        self._shape_preview_id = None

        self._paper_border_id = self.paint_canvas.create_rectangle(
            self.origin_x - 2,
            self.origin_y - 2,
            self.origin_x + disp_w + 2,
            self.origin_y + disp_h + 2,
            outline=BORDER,
            width=2,
            tags="paper_border",
        )
        self._bg_item_id = self.paint_canvas.create_image(
            self.origin_x,
            self.origin_y,
            image=self._tk_image,
            anchor="nw",
            tags="paint_surface",
        )

        if self._crop_rect is not None:
            self._draw_crop_overlay()

    def refresh_dirty_display(self, bbox: tuple[int, int, int, int]):
        """Perbarui hanya area kotor pada cache tampilan untuk menghindari resize penuh."""
        if (
            self._display_image is None
            or self._bg_item_id is None
            or self._display_image.size != (self.disp_width, self.disp_height)
        ):
            self.refresh_full_display()
            return

        x0, y0, x1, y1 = bbox
        dx0 = max(0, int(math.floor(x0 * self.canvas_scale)) - 2)
        dy0 = max(0, int(math.floor(y0 * self.canvas_scale)) - 2)
        dx1 = min(self.disp_width, int(math.ceil(x1 * self.canvas_scale)) + 2)
        dy1 = min(self.disp_height, int(math.ceil(y1 * self.canvas_scale)) + 2)

        if dx1 <= dx0 or dy1 <= dy0:
            return

        sx0 = max(0, int(math.floor(dx0 / self.canvas_scale)))
        sy0 = max(0, int(math.floor(dy0 / self.canvas_scale)))
        sx1 = min(self.img_width, int(math.ceil(dx1 / self.canvas_scale)))
        sy1 = min(self.img_height, int(math.ceil(dy1 / self.canvas_scale)))

        if sx1 <= sx0 or sy1 <= sy0:
            self.refresh_full_display()
            return

        patch = self.canvas_image.crop((sx0, sy0, sx1, sy1)).resize(
            (dx1 - dx0, dy1 - dy0),
            Image.Resampling.BILINEAR,
        )
        self._display_image.paste(patch, (dx0, dy0))
        self._tk_image = ImageTk.PhotoImage(
            self._display_image,
            master=self.paint_canvas,
        )
        self.paint_canvas.itemconfig(self._bg_item_id, image=self._tk_image)

    def _push_undo(self, entry: dict):
        self.undo_stack.append(entry)
        if len(self.undo_stack) > MAX_UNDO_STEPS:
            self.undo_stack.pop(0)
        self.redo_stack.clear()
        self._update_history_buttons()

    def _update_history_buttons(self):
        self.undo_button.configure(state="normal" if self.undo_stack else "disabled")
        self.redo_button.configure(state="normal" if self.redo_stack else "disabled")

    def undo(self):
        if not self.undo_stack:
            return
        entry = self.undo_stack.pop()
        self.redo_stack.append(entry)
        self._apply_history_entry(entry, direction="undo")
        self._update_history_buttons()

    def redo(self):
        if not self.redo_stack:
            return
        entry = self.redo_stack.pop()
        self.undo_stack.append(entry)
        self._apply_history_entry(entry, direction="redo")
        self._update_history_buttons()

    def _apply_history_entry(self, entry: dict, direction: str):
        if entry["kind"] == "patch":
            patch = entry["before"] if direction == "undo" else entry["after"]
            bbox = entry["bbox"]
            self.canvas_image.paste(patch, (bbox[0], bbox[1]))
            self.refresh_dirty_display(bbox)
        elif entry["kind"] == "full":
            img = entry["before"] if direction == "undo" else entry["after"]
            if "before_bg" in entry and "after_bg" in entry:
                self.canvas_bg_color = (
                    entry["before_bg"] if direction == "undo" else entry["after_bg"]
                )
            self.canvas_image = img.copy()
            self.img_width, self.img_height = self.canvas_image.size
            self._update_canvas_size_label()
            self.clear_crop_selection()
            self.refresh_full_display()

    def _update_canvas_size_label(self):
        self.canvas_size_label.configure(
            text=f"Kanvas: {self.img_width} × {self.img_height} px"
        )

    def _active_stroke_color(self) -> str:
        return self.canvas_bg_color if self.active_tool == "eraser" else self.active_color

    def _hide_cursor_ring(self):
        if self._cursor_ring_id is not None:
            self.paint_canvas.delete(self._cursor_ring_id)
            self._cursor_ring_id = None

    def on_canvas_hover(self, event):
        if self.active_tool not in ("brush", "eraser") or not self._is_inside_paper(
            event.x, event.y
        ):
            self._hide_cursor_ring()
            return

        r = max(2.0, (self.brush_size * self.canvas_scale) / 2.0)
        x0, y0, x1, y1 = event.x - r, event.y - r, event.x + r, event.y + r
        ring_color = "#64748b" if self.active_tool == "eraser" else self.active_color
        if self._cursor_ring_id is None:
            self._cursor_ring_id = self.paint_canvas.create_oval(
                x0,
                y0,
                x1,
                y1,
                outline=ring_color,
                width=1,
                tags="cursor_ring",
            )
        else:
            self.paint_canvas.coords(self._cursor_ring_id, x0, y0, x1, y1)
            self.paint_canvas.itemconfig(self._cursor_ring_id, outline=ring_color)
            self.paint_canvas.tag_raise(self._cursor_ring_id)

    def on_canvas_leave(self, _event=None):
        self._hide_cursor_ring()

    def on_canvas_press(self, event):
        if self.active_tool in ("brush", "eraser"):
            ix, iy = self.canvas_to_image(event.x, event.y, clamp=False)
            self._is_drawing = True
            self._stroke_points = [(ix, iy)]
            self._last_canvas_pt = (event.x, event.y)

            disp_r = max(1.0, (self.brush_size * self.canvas_scale) / 2.0)
            color = self._active_stroke_color()
            self.paint_canvas.create_oval(
                event.x - disp_r,
                event.y - disp_r,
                event.x + disp_r,
                event.y + disp_r,
                fill=color,
                outline="",
                tags="active_stroke",
            )
            return

        if self.active_tool in SHAPE_TOOLS:
            ix, iy = self.canvas_to_image(event.x, event.y, clamp=True)
            self._is_drawing = True
            self._shape_start = (ix, iy)
            return

        if self.active_tool == "crop":
            ix, iy = self.canvas_to_image(event.x, event.y, clamp=True)
            self._is_drawing = True
            self._crop_drag_start = (ix, iy)
            self._crop_rect = None
            self._update_crop_controls()
            self._draw_crop_overlay()

    def on_canvas_drag(self, event):
        if not self._is_drawing:
            return

        if self.active_tool in ("brush", "eraser"):
            if self._last_canvas_pt is not None:
                dx = event.x - self._last_canvas_pt[0]
                dy = event.y - self._last_canvas_pt[1]
                # Skip micro-movements < 1.5px di layar agar Canvas item minimal & ultra-responsif
                if (dx * dx + dy * dy) < 2.25:
                    return

            ix, iy = self.canvas_to_image(event.x, event.y, clamp=False)
            self._stroke_points.append((ix, iy))

            color = self._active_stroke_color()
            disp_w = max(1, int(round(self.brush_size * self.canvas_scale)))
            lx, ly = self._last_canvas_pt or (event.x, event.y)
            self.paint_canvas.create_line(
                lx,
                ly,
                event.x,
                event.y,
                fill=color,
                width=disp_w,
                capstyle=tk.ROUND,
                joinstyle=tk.ROUND,
                tags="active_stroke",
            )
            self._last_canvas_pt = (event.x, event.y)
            self.on_canvas_hover(event)
            return

        shift_pressed = bool(event.state & 0x0001)

        if self.active_tool in SHAPE_TOOLS and self._shape_start is not None:
            raw_end = self.canvas_to_image(event.x, event.y, clamp=True)
            end_pt = constrain_end_point(
                self._shape_start,
                raw_end,
                self.active_tool,
                shift_pressed=shift_pressed,
            )
            end_pt = (
                max(0.0, min(end_pt[0], float(self.img_width))),
                max(0.0, min(end_pt[1], float(self.img_height))),
            )
            self._update_shape_preview(self._shape_start, end_pt)
            return

        if self.active_tool == "crop" and self._crop_drag_start is not None:
            raw_end = self.canvas_to_image(event.x, event.y, clamp=True)
            ratio = self.initial_width / max(self.initial_height, 1)
            end_pt = constrain_end_point(
                self._crop_drag_start,
                raw_end,
                "crop",
                shift_pressed=shift_pressed,
                aspect_ratio=ratio,
            )
            left, top, right, bottom = normalize_box(
                self._crop_drag_start,
                (
                    max(0.0, min(end_pt[0], float(self.img_width))),
                    max(0.0, min(end_pt[1], float(self.img_height))),
                ),
            )
            self._crop_rect = (
                int(round(left)),
                int(round(top)),
                int(round(right)),
                int(round(bottom)),
            )
            self._draw_crop_overlay()
            self._update_crop_controls()

    def on_canvas_release(self, event):
        if not self._is_drawing:
            return
        self._is_drawing = False

        if self.active_tool in ("brush", "eraser"):
            points = list(self._stroke_points)
            self._stroke_points.clear()
            self._last_canvas_pt = None
            self.paint_canvas.delete("active_stroke")

            if not points:
                return

            bbox = compute_stroke_bbox(
                points,
                self.brush_size,
                (self.img_width, self.img_height),
            )
            before_patch = self.canvas_image.crop(bbox)
            draw_brush_stroke_pil(
                self.canvas_image,
                points,
                self._active_stroke_color(),
                self.brush_size,
            )
            after_patch = self.canvas_image.crop(bbox)
            self._push_undo({"kind": "patch", "bbox": bbox, "before": before_patch, "after": after_patch})
            self.refresh_dirty_display(bbox)
            return

        shift_pressed = bool(event.state & 0x0001)

        if self.active_tool in SHAPE_TOOLS and self._shape_start is not None:
            start_pt = self._shape_start
            self._shape_start = None
            if self._shape_preview_id is not None:
                self.paint_canvas.delete(self._shape_preview_id)
                self._shape_preview_id = None

            raw_end = self.canvas_to_image(event.x, event.y, clamp=True)
            end_pt = constrain_end_point(
                start_pt,
                raw_end,
                self.active_tool,
                shift_pressed=shift_pressed,
            )
            end_pt = (
                max(0.0, min(end_pt[0], float(self.img_width))),
                max(0.0, min(end_pt[1], float(self.img_height))),
            )

            if math.hypot(end_pt[0] - start_pt[0], end_pt[1] - start_pt[1]) < 2.0:
                return

            bbox = compute_stroke_bbox(
                [start_pt, end_pt],
                self.brush_size,
                (self.img_width, self.img_height),
            )
            before_patch = self.canvas_image.crop(bbox)
            draw_shape_pil(
                self.canvas_image,
                self.active_tool,
                start_pt,
                end_pt,
                self.active_color,
                self.brush_size,
                filled=self.shape_filled,
            )
            after_patch = self.canvas_image.crop(bbox)
            self._push_undo({"kind": "patch", "bbox": bbox, "before": before_patch, "after": after_patch})
            self.refresh_dirty_display(bbox)
            return

        if self.active_tool == "crop":
            self._crop_drag_start = None
            if self._crop_rect is not None:
                cw = self._crop_rect[2] - self._crop_rect[0]
                ch = self._crop_rect[3] - self._crop_rect[1]
                if cw < 5 or ch < 5:
                    self.clear_crop_selection()
                    return
            self._update_crop_controls()

    def _update_shape_preview(self, start_pt: tuple[float, float], end_pt: tuple[float, float]):
        disp_w = max(1, int(round(self.brush_size * self.canvas_scale)))
        fill_val = self.active_color if self.shape_filled else ""
        outline_val = self.active_color
        outline_w = 0 if self.shape_filled else disp_w

        if self._shape_preview_id is not None:
            self.paint_canvas.delete(self._shape_preview_id)
            self._shape_preview_id = None

        if self.active_tool == "line":
            cx0, cy0 = self.image_to_canvas(*start_pt)
            cx1, cy1 = self.image_to_canvas(*end_pt)
            self._shape_preview_id = self.paint_canvas.create_line(
                cx0,
                cy0,
                cx1,
                cy1,
                fill=self.active_color,
                width=disp_w,
                capstyle=tk.ROUND,
                tags="shape_preview",
            )
            return

        left, top, right, bottom = normalize_box(start_pt, end_pt)
        cl, ct = self.image_to_canvas(left, top)
        cr, cb = self.image_to_canvas(right, bottom)

        if self.active_tool == "rectangle":
            self._shape_preview_id = self.paint_canvas.create_rectangle(
                cl, ct, cr, cb, fill=fill_val, outline=outline_val, width=outline_w, tags="shape_preview"
            )
        elif self.active_tool == "oval":
            self._shape_preview_id = self.paint_canvas.create_oval(
                cl, ct, cr, cb, fill=fill_val, outline=outline_val, width=outline_w, tags="shape_preview"
            )
        else:
            if self.active_tool == "triangle":
                pts = compute_triangle_points(cl, ct, cr, cb)
            elif self.active_tool == "diamond":
                pts = compute_diamond_points(cl, ct, cr, cb)
            else:
                pts = compute_star_points(cl, ct, cr, cb)
            flat = [coord for pt in pts for coord in pt]
            self._shape_preview_id = self.paint_canvas.create_polygon(
                *flat,
                fill=fill_val,
                outline=outline_val,
                width=outline_w,
                joinstyle=tk.ROUND,
                tags="shape_preview",
            )

    def _draw_crop_overlay(self):
        self.paint_canvas.delete("crop_overlay")
        if self._crop_rect is None:
            return

        left, top, right, bottom = self._crop_rect
        cl, ct = self.image_to_canvas(left, top)
        cr, cb = self.image_to_canvas(right, bottom)

        px0, py0 = self.origin_x, self.origin_y
        px1, py1 = self.origin_x + self.disp_width, self.origin_y + self.disp_height

        # 4 area gelap di luar kotak crop
        for rx0, ry0, rx1, ry1 in [
            (px0, py0, px1, ct),
            (px0, cb, px1, py1),
            (px0, ct, cl, cb),
            (cr, ct, px1, cb),
        ]:
            if rx1 > rx0 and ry1 > ry0:
                self.paint_canvas.create_rectangle(
                    rx0,
                    ry0,
                    rx1,
                    ry1,
                    fill="#07101f",
                    outline="",
                    stipple="gray50",
                    tags="crop_overlay",
                )

        self.paint_canvas.create_rectangle(
            cl, ct, cr, cb, outline=GREEN, width=2, tags="crop_overlay"
        )

        w_third = (cr - cl) / 3.0
        h_third = (cb - ct) / 3.0
        for i in (1, 2):
            self.paint_canvas.create_line(
                cl + w_third * i, ct, cl + w_third * i, cb,
                fill="#ffffff", dash=(4, 4), width=1, tags="crop_overlay"
            )
            self.paint_canvas.create_line(
                cl, ct + h_third * i, cr, ct + h_third * i,
                fill="#ffffff", dash=(4, 4), width=1, tags="crop_overlay"
            )

        crop_w = right - left
        crop_h = bottom - top
        badge_y = max(py0 + 12, ct - 14)
        self.paint_canvas.create_text(
            (cl + cr) / 2.0,
            badge_y,
            text=f"{crop_w} × {crop_h} px",
            fill=GREEN,
            font=("Segoe UI", 11, "bold"),
            tags="crop_overlay",
        )

    def _update_crop_controls(self):
        if self._crop_rect is None:
            self.crop_info_label.configure(
                text="Pilih alat Crop lalu seret di kanvas.",
                text_color=FG_MUTED,
            )
            self.apply_crop_btn.configure(state="disabled")
            self.apply_crop_fit_btn.configure(state="disabled")
            self.cancel_crop_btn.configure(state="disabled")
            return

        cw = self._crop_rect[2] - self._crop_rect[0]
        ch = self._crop_rect[3] - self._crop_rect[1]
        self.crop_info_label.configure(
            text=f"Area terpilih: {cw} × {ch} px",
            text_color=GREEN,
        )
        self.apply_crop_btn.configure(state="normal")
        self.apply_crop_fit_btn.configure(state="normal")
        self.cancel_crop_btn.configure(state="normal")

    def clear_crop_selection(self):
        self._crop_rect = None
        self._crop_drag_start = None
        if hasattr(self, "paint_canvas"):
            self.paint_canvas.delete("crop_overlay")
        if hasattr(self, "crop_info_label"):
            self._update_crop_controls()

    def apply_crop(self, fit_to_initial: bool = False):
        if self._crop_rect is None:
            return
        left, top, right, bottom = self._crop_rect
        crop_w = right - left
        crop_h = bottom - top

        if crop_w < MIN_CROP_SIZE or crop_h < MIN_CROP_SIZE:
            messagebox.showwarning(
                "Area crop terlalu kecil",
                f"Ukuran area crop minimal {MIN_CROP_SIZE} × {MIN_CROP_SIZE} piksel.",
            )
            return

        before_img = self.canvas_image.copy()
        target_size = (self.initial_width, self.initial_height) if fit_to_initial else None
        cropped = apply_crop_pil(self.canvas_image, self._crop_rect, fit_size=target_size)

        self._push_undo(
            {
                "kind": "full",
                "before_size": before_img.size,
                "before": before_img,
                "after_size": cropped.size,
                "after": cropped.copy(),
            }
        )

        self.canvas_image = cropped
        self.img_width, self.img_height = cropped.size
        self._update_canvas_size_label()
        self.clear_crop_selection()
        self.refresh_full_display()

    def fill_background_with_active_color(self):
        before_img = self.canvas_image.copy()
        before_bg = self.canvas_bg_color
        self.canvas_bg_color = self.active_color
        filled = Image.new(
            "RGBA",
            (self.img_width, self.img_height),
            hex_to_rgba(self.active_color),
        )
        self._push_undo(
            {
                "kind": "full",
                "before_size": before_img.size,
                "before": before_img,
                "before_bg": before_bg,
                "after_size": filled.size,
                "after": filled.copy(),
                "after_bg": self.canvas_bg_color,
            }
        )
        self.canvas_image = filled
        self.refresh_full_display()

    def clear_canvas(self):
        before_img = self.canvas_image.copy()
        before_bg = self.canvas_bg_color
        self.canvas_bg_color = "#ffffff"
        cleared = Image.new(
            "RGBA",
            (self.img_width, self.img_height),
            hex_to_rgba("#ffffff"),
        )
        self._push_undo(
            {
                "kind": "full",
                "before_size": before_img.size,
                "before": before_img,
                "before_bg": before_bg,
                "after_size": cleared.size,
                "after": cleared.copy(),
                "after_bg": self.canvas_bg_color,
            }
        )
        self.canvas_image = cleared
        self.refresh_full_display()

    def export_canvas_png(self) -> str:
        """Simpan gambar kanvas ke folder temp dan kembalikan path PNG-nya."""
        project_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        temp_dir = os.path.join(project_dir, "temp")
        os.makedirs(temp_dir, exist_ok=True)
        out_path = os.path.join(temp_dir, "template_paint_preview.png")
        self.canvas_image.save(out_path, format="PNG")
        return out_path

    def continue_to_slot_editor(self):
        out_path = self.export_canvas_png()
        editor_data = dict(self.setup_data)
        editor_data["editor_mode"] = "paint"
        editor_data["initial_width"] = self.initial_width
        editor_data["initial_height"] = self.initial_height
        editor_data["width"] = self.img_width
        editor_data["height"] = self.img_height
        editor_data["resolution"] = f"{self.img_width}x{self.img_height}"
        editor_data["paint_image_path"] = out_path
        editor_data["cropped_image_path"] = out_path

        if self.on_continue:
            self.on_continue(editor_data)

    def go_back(self):
        if self.on_back:
            self.on_back()
