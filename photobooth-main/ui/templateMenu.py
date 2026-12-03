import math
import os
import queue
import threading
import tkinter as tk
import customtkinter as ctk
from PIL import Image, ImageTk

from ui.theme import (
    BG_CARD,
    BG_DARK,
    BG_INPUT,
<<<<<<< HEAD
    BG_SURFACE,
    BG_SURFACE_HOVER,
    BLUE,
    BLUE_HOVER,
=======
    BG_MID,
    BG_SURFACE,
    BLUE,
    BLUE_HOVER,
    BLUE_LIGHT,
>>>>>>> 2ea9b28ebfcba275ca05cc99dd84fc8ae4f8ea00
    BORDER,
    BORDER_GLOW,
    CYAN,
    FG_MUTED,
    FG_SOFT,
    FG_TEXT,
<<<<<<< HEAD
    ROYAL_BLUE_BRIGHT,
    YELLOW,
    bind_smooth_scroll,
    get_heading_font,
    get_ui_font,
    render_brand_camera_icon,
    render_dashed_create_card,
    render_pill_button_image,
    render_slot_badge_bg,
=======
    bind_smooth_scroll,
    draw_step_pills,
    render_brand_camera_icon,
    render_dashed_create_card,
    render_pill_button_image,
    render_search_icon,
    render_slot_badge,
>>>>>>> 2ea9b28ebfcba275ca05cc99dd84fc8ae4f8ea00
    render_template_card_bg,
    render_wave_strip,
)


# Cache thumbnail PIL lintas kunjungan halaman agar masuk Pilih Template instan
_GLOBAL_THUMB_CACHE: dict[tuple[str, float, int, int], Image.Image] = {}
_GLOBAL_THUMB_LOCK = threading.Lock()

TEMPLATE_CATEGORIES = ("Semua", "Y2K", "Aesthetic", "Minimalis", "Frame Strip")

_Y2K_KEYWORDS = ("about", "candy", "comic", "robot", "petir", "halloween", "laper", "sarmintong", "game", "virtual")
_AESTHETIC_KEYWORDS = ("air", "angin", "api", "daun", "es", "shadow", "tanah", "healink", "sakura", "sunset")
_MINIMALIS_KEYWORDS = ("classic", "modern", "netral", "wide", "baru", "about", "minimal")


def _extract_slot_count(template_data: dict) -> int:
    for key in ("layout", "slots", "photo_slots", "positions", "frames"):
        val = template_data.get(key)
        if isinstance(val, list) and val:
            return len(val)
        if isinstance(val, int) and val > 0:
            return val
    try:
        return max(1, int(template_data.get("photo_count", 1)))
    except (TypeError, ValueError):
        return 1


def _classify_template_categories(template_data: dict) -> set[str]:
    cats: set[str] = {"Semua"}
    explicit = template_data.get("category") or template_data.get("categories")
    if isinstance(explicit, str) and explicit.strip():
        cats.add(explicit.strip())
    elif isinstance(explicit, (list, tuple)):
        for c in explicit:
            if str(c).strip():
                cats.add(str(c).strip())

    name_lower = str(template_data.get("name", "")).lower()
    folder_lower = os.path.basename(str(template_data.get("folder_path", ""))).lower()
    hay = f"{name_lower} {folder_lower}"

    if any(k in hay for k in _Y2K_KEYWORDS):
        cats.add("Y2K")
    if any(k in hay for k in _AESTHETIC_KEYWORDS):
        cats.add("Aesthetic")
    if any(k in hay for k in _MINIMALIS_KEYWORDS):
        cats.add("Minimalis")

    try:
        w = float(template_data.get("width", 0) or 0)
        h = float(template_data.get("height", 0) or 0)
        if w > 0 and (h / w) >= 1.95:
            cats.add("Frame Strip")
    except (TypeError, ValueError):
        pass
    if "strip" in hay:
        cats.add("Frame Strip")

    return cats


class TemplatePage(ctk.CTkFrame):
    """Halaman Pilih Template pada satu Canvas mulus dengan filter kategori, badge slot, & hover zoom."""

    CARD_HEIGHT = 272
    CARD_GAP_X = 20
    CARD_GAP_Y = 20
    GRID_PAD_X = 12
    GRID_PAD_Y = 10

    def __init__(
        self,
        parent,
        templates,
        on_back=None,
        on_select=None,
        mode="solo",
        on_create=None,
    ):
        super().__init__(
            parent,
            fg_color=BG_DARK,
            corner_radius=0,
        )

        self.templates = list(templates or [])
        self._filtered_templates = list(self.templates)
        self.active_category = "Semua"
        self.on_back = on_back
        self.on_select = on_select
        self.mode = mode
        self.on_create = on_create

        self._destroyed = False
        self._load_generation = 0
        self._thumb_queue: queue.Queue = queue.Queue()
        self._thumb_poll_after = None
        self._pending_thumb_count = 0

        # Referensi image Tk agar tidak kena garbage collector
        self._header_bg_tk = None
        self._footer_bg_tk = None
        self._brand_icon_tk = None
        self._underline_tk = None
        self._back_normal_tk = None
        self._back_hover_tk = None
        self._back_img_id = None
        self._back_rect = (0, 0, 0, 0)
        self._back_hovered = False

        self._create_normal_tk = None
        self._create_hover_tk = None
        self._card_normal_tk = None
        self._card_hover_tk = None
        self._slot_badge_tk = None
        self._thumb_tk_refs: dict[str, ImageTk.PhotoImage] = {}
        self._thumb_zoom_tk_refs: dict[str, ImageTk.PhotoImage] = {}
        self._thumb_pil_refs: dict[str, Image.Image] = {}

<<<<<<< HEAD
        # Tombol filter kategori
        self._category_buttons: dict[str, ctk.CTkButton] = {}
        self._result_count_lbl = None

        # Metadata kartu aktif di grid_canvas untuk hit-testing & hover zoom instan
=======
        # Filter chip jumlah foto ("all" | "3" | "4" | "other")
        self._slot_filter = "all"
        self._slot_filter_buttons: dict[str, ctk.CTkButton] = {}

        # Metadata kartu aktif di grid_canvas untuk hit-testing & hover instan
>>>>>>> 2ea9b28ebfcba275ca05cc99dd84fc8ae4f8ea00
        self._card_items: list[dict] = []
        self._hovered_card_idx: int | None = None
        self._last_grid_w = 0
        self._last_card_size = (0, 0)

        self._header_resize_after = None
        self._grid_resize_after = None
        self._footer_resize_after = None
        self._filter_after = None
        self._last_header_w = 0
        self._last_footer_w = 0

        self.build_ui()
        self.bind("<Destroy>", self._on_destroy, add="+")

    def _on_destroy(self, event=None):
        if event is not None and event.widget is not self:
            return
        self._destroyed = True
        self._load_generation += 1
        for attr in ("_header_resize_after", "_grid_resize_after", "_footer_resize_after", "_filter_after", "_thumb_poll_after"):
            after_id = getattr(self, attr, None)
            if after_id is not None:
                try:
                    self.after_cancel(after_id)
                except tk.TclError:
                    pass
                setattr(self, attr, None)

    def build_ui(self):
        self.build_header()
        self.build_content()
        self.build_bottom_wave()

<<<<<<< HEAD
    # ── Header Gelombang Royal-Blue (DPI-Safe, Tanpa Kotak Siku) ──

    def build_header(self):
        self._header_h = 126
=======
    # ── Header Studio Biru Minimalis ──────────────────────────────

    def build_header(self):
        self._header_h = 84
>>>>>>> 2ea9b28ebfcba275ca05cc99dd84fc8ae4f8ea00
        self.header_canvas = tk.Canvas(
            self,
            height=self._header_h,
            bg=BG_DARK,
            highlightthickness=0,
            bd=0,
        )
        self.header_canvas.pack(fill="x")

        self._brand_icon_tk = ImageTk.PhotoImage(render_brand_camera_icon(26), master=self)
<<<<<<< HEAD
        self._underline_tk = ImageTk.PhotoImage(render_underline_accent(176, 13), master=self)
        self._back_normal_tk = ImageTk.PhotoImage(render_pill_button_image(128, 38, hovered=False), master=self)
        self._back_hover_tk = ImageTk.PhotoImage(render_pill_button_image(128, 38, hovered=True), master=self)
        self._slot_badge_tk = ImageTk.PhotoImage(render_slot_badge_bg(74, 24), master=self)
=======
        self._back_normal_tk = ImageTk.PhotoImage(render_pill_button_image(118, 36, hovered=False), master=self)
        self._back_hover_tk = ImageTk.PhotoImage(render_pill_button_image(118, 36, hovered=True), master=self)
>>>>>>> 2ea9b28ebfcba275ca05cc99dd84fc8ae4f8ea00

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
        if self._destroyed:
            return
        try:
            if not self.winfo_exists() or not self.header_canvas.winfo_exists():
                return
        except tk.TclError:
            return

        w = max(self.header_canvas.winfo_width(), 1)
        if w < 120:
            w = 1280
        if abs(w - self._last_header_w) < 8 and self._header_bg_tk is not None:
            return
        self._last_header_w = w
        h = self._header_h

        heading_font = get_heading_font()
        ui_font = get_ui_font()

        bg_pil = render_wave_strip(w, h, style="header_template")
        self._header_bg_tk = ImageTk.PhotoImage(bg_pil, master=self)

        c = self.header_canvas
        c.delete("all")
        c.create_image(0, 0, anchor="nw", image=self._header_bg_tk)

<<<<<<< HEAD
        # Baris 1: Logo FotoSkuy pojok kiri atas
        c.create_image(36, 20, image=self._brand_icon_tk)
        foto_id = c.create_text(55, 20, text="Foto", anchor="w", font=(heading_font, 13, "bold"), fill=FG_TEXT)
        foto_bbox = c.bbox(foto_id)
        skuy_x = (foto_bbox[2] + 1) if foto_bbox else 96
        c.create_text(skuy_x, 20, text="Skuy", anchor="w", font=(heading_font, 13, "bold"), fill=CYAN)

        # Baris 2: Tombol pill "← Kembali" transparan langsung di atas Canvas
        bx0, by0 = 24, 44
        bw, bh = 128, 38
=======
        # Tombol Kembali bersih di kiri
        bx0, by0 = 24, (h - 36) // 2
        bw, bh = 118, 36
>>>>>>> 2ea9b28ebfcba275ca05cc99dd84fc8ae4f8ea00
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
            font=(ui_font, 11, "bold"),
            fill=FG_TEXT,
        )

<<<<<<< HEAD
        # Garis pemisah tipis
        div_x = bx0 + bw + 20
        c.create_line(div_x, by0 + 4, div_x, by0 + bh - 4, fill="#60A5FA", width=1)

        # Judul "PILIH TEMPLATE" + garis bawah lengkung kuning + garis burst kuning
        title_text = (
            "PILIH TEMPLATE  •  PLAY TOGETHER"
            if self.mode == "together"
            else "PILIH TEMPLATE"
        )
        title_id = c.create_text(
            div_x + 22,
            by0 + bh // 2 - 2,
            text=title_text,
            anchor="w",
            font=(heading_font, 21, "bold"),
            fill=FG_TEXT,
        )
        tb = c.bbox(title_id)
        if tb:
            tx0, ty0, tx1, ty1 = tb
            c.create_image((tx0 + tx1) // 2, ty1 + 3, image=self._underline_tk)
            bx = tx1 + 14
            by = (ty0 + ty1) // 2 - 4
            for ang_deg in (-38, -10, 18):
                rad = math.radians(ang_deg)
                c.create_line(
                    bx + math.cos(rad) * 4,
                    by + math.sin(rad) * 4,
                    bx + math.cos(rad) * 18,
                    by + math.sin(rad) * 18,
                    fill=YELLOW,
                    width=3,
                    capstyle="round",
                )

        # Baris 3: Counter jumlah template
        star_id = c.create_text(28, 108, text="✦", anchor="w", font=(ui_font, 13, "bold"), fill=YELLOW)
        sb = c.bbox(star_id)
        sub_x = (sb[2] + 8) if sb else 48
        c.create_text(
            sub_x,
            108,
            text=f"{len(self.templates)} template tersedia. Pilih template untuk melihat preview.",
            anchor="w",
            font=(ui_font, 11, "bold"),
            fill=FG_SOFT,
=======
        # Garis pemisah vertikal tipis
        div_x = bx0 + bw + 18
        c.create_line(div_x, 22, div_x, h - 22, fill=BORDER, width=1)

        # Judul & subjudul bersih dengan indikator titik biru hidup
        mode_tag = "Play Together" if self.mode == "together" else "Solo Studio"
        c.create_text(
            div_x + 20,
            h // 2 - 11,
            text="Pilih Template",
            anchor="w",
            font=("Segoe UI", 19, "bold"),
            fill=FG_TEXT,
        )
        dot_x = div_x + 24
        dot_y = h // 2 + 15
        c.create_oval(dot_x - 3, dot_y - 3, dot_x + 3, dot_y + 3, fill=CYAN, outline="")
        c.create_text(
            dot_x + 9,
            dot_y,
            text=f"{mode_tag}  •  {len(self.templates)} template tersedia",
            anchor="w",
            font=("Segoe UI", 10),
            fill=FG_MUTED,
>>>>>>> 2ea9b28ebfcba275ca05cc99dd84fc8ae4f8ea00
        )

        # Indikator progres 3 langkah studio di tengah header pada layar lebar
        if w >= 940:
            draw_step_pills(c, max(w // 2 + 24, 590), h // 2, active_step=1)

        # Logo FotoSkuy rapi di kanan
        if w > 640:
            c.create_image(w - 134, h // 2, image=self._brand_icon_tk)
            f_id = c.create_text(w - 114, h // 2, text="Foto", anchor="w", font=("Segoe UI", 13, "bold"), fill=FG_TEXT)
            fb = c.bbox(f_id)
            c.create_text((fb[2] + 1) if fb else w - 72, h // 2, text="Skuy", anchor="w", font=("Segoe UI", 13, "bold"), fill=CYAN)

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

    # ── Search Bar + Filter Kategori Pill + Single-Canvas Grid ────

    def build_content(self):
        ui_font = get_ui_font()
        content = ctk.CTkFrame(self, fg_color=BG_DARK, corner_radius=0)
        content.pack(fill="both", expand=True, padx=24, pady=(14, 6))

        # Toolbar atas: Search bar rapi + chip filter jumlah foto di kanan
        toolbar = ctk.CTkFrame(content, fg_color="transparent")
        toolbar.pack(fill="x", padx=12, pady=(0, 12))

<<<<<<< HEAD
        # Search bar pill royal-blue bercahaya
=======
>>>>>>> 2ea9b28ebfcba275ca05cc99dd84fc8ae4f8ea00
        search_box = ctk.CTkFrame(
            toolbar,
            fg_color=BG_INPUT,
            corner_radius=12,
            border_width=1,
            border_color=BORDER,
            height=42,
        )
<<<<<<< HEAD
        search_box.pack(fill="x", padx=6, pady=(2, 10))
=======
        search_box.pack(side="left", fill="x", expand=True)
>>>>>>> 2ea9b28ebfcba275ca05cc99dd84fc8ae4f8ea00
        search_box.pack_propagate(False)

        search_icon_pil = render_search_icon(16)
        self._search_icon_ctk = ctk.CTkImage(
            light_image=search_icon_pil,
            dark_image=search_icon_pil,
            size=(16, 16),
        )
        ctk.CTkLabel(
            search_box,
<<<<<<< HEAD
            text="🔍",
            font=(ui_font, 14),
            text_color=FG_SOFT,
            width=36,
=======
            text="",
            image=self._search_icon_ctk,
            width=26,
>>>>>>> 2ea9b28ebfcba275ca05cc99dd84fc8ae4f8ea00
        ).pack(side="left", padx=(12, 2))

        self.search_entry = ctk.CTkEntry(
            search_box,
<<<<<<< HEAD
            placeholder_text="Cari template berdasarkan nama...",
            height=34,
=======
            placeholder_text="Cari nama template photobooth...",
            height=32,
>>>>>>> 2ea9b28ebfcba275ca05cc99dd84fc8ae4f8ea00
            border_width=0,
            fg_color="transparent",
            text_color=FG_TEXT,
            placeholder_text_color=FG_MUTED,
<<<<<<< HEAD
            font=(ui_font, 13),
=======
            font=("Segoe UI", 12),
>>>>>>> 2ea9b28ebfcba275ca05cc99dd84fc8ae4f8ea00
        )
        self.search_entry.pack(side="left", fill="both", expand=True, padx=(2, 12))
        self.search_entry.bind("<KeyRelease>", self._schedule_filter)

<<<<<<< HEAD
        # Bar filter kategori berbentuk pill (Semua, Y2K, Aesthetic, Minimalis, Frame Strip)
        cat_bar = ctk.CTkFrame(content, fg_color="transparent")
        cat_bar.pack(fill="x", padx=6, pady=(0, 10))

        self._category_buttons.clear()
        for cat in TEMPLATE_CATEGORIES:
            btn = ctk.CTkButton(
                cat_bar,
                text=cat,
                height=32,
                width=max(76, len(cat) * 9 + 28),
                corner_radius=16,
                font=(ui_font, 11, "bold"),
                border_width=1,
                command=lambda c=cat: self.set_category(c),
            )
            btn.pack(side="left", padx=(0, 8))
            self._category_buttons[cat] = btn

        self._result_count_lbl = ctk.CTkLabel(
            cat_bar,
            text=f"{len(self.templates)} template",
            font=(ui_font, 11, "bold"),
            text_color=FG_MUTED,
        )
        self._result_count_lbl.pack(side="right", padx=(8, 4))
        self._sync_category_pills()
=======
        filter_bar = ctk.CTkFrame(toolbar, fg_color="transparent")
        filter_bar.pack(side="right", padx=(12, 0))

        self._slot_filter_buttons.clear()
        for key, label, width in (
            ("all", "Semua", 70),
            ("3", "3 Foto", 68),
            ("4", "4 Foto", 68),
            ("other", "Lainnya", 76),
        ):
            btn = ctk.CTkButton(
                filter_bar,
                text=label,
                width=width,
                height=36,
                corner_radius=18,
                font=("Segoe UI", 11, "bold"),
                border_width=1,
                command=lambda k=key: self._set_slot_filter(k),
            )
            btn.pack(side="left", padx=(0, 6) if key != "other" else 0)
            self._slot_filter_buttons[key] = btn
        self._refresh_filter_chips()
>>>>>>> 2ea9b28ebfcba275ca05cc99dd84fc8ae4f8ea00

        # Wrapper grid: 1 tk.Canvas murni + 1 CTkScrollbar ramping (0 lag, 0 ghosting)
        grid_wrap = ctk.CTkFrame(content, fg_color=BG_DARK, corner_radius=0)
        grid_wrap.pack(fill="both", expand=True)
        grid_wrap.grid_rowconfigure(0, weight=1)
        grid_wrap.grid_columnconfigure(0, weight=1)

        self.grid_canvas = tk.Canvas(
            grid_wrap,
            bg=BG_DARK,
            highlightthickness=0,
            bd=0,
        )
        self.grid_canvas.grid(row=0, column=0, sticky="nsew")

        self.scrollbar = ctk.CTkScrollbar(
            grid_wrap,
            orientation="vertical",
            command=self.grid_canvas.yview,
<<<<<<< HEAD
            fg_color="#081642",
            button_color=BLUE,
            button_hover_color=BLUE_HOVER,
            width=12,
=======
            fg_color=BG_MID,
            button_color=BORDER,
            button_hover_color=BLUE,
            width=10,
>>>>>>> 2ea9b28ebfcba275ca05cc99dd84fc8ae4f8ea00
        )
        self.scrollbar.grid(row=0, column=1, sticky="ns", padx=(6, 0), pady=4)
        self.grid_canvas.configure(yscrollcommand=self.scrollbar.set)

        self.template_grid = self.grid_canvas

        self.grid_canvas.bind("<Configure>", self._on_grid_resize)
        self.grid_canvas.bind("<Motion>", self._on_grid_motion)
        self.grid_canvas.bind("<Leave>", self._on_grid_leave)
        self.grid_canvas.bind("<Button-1>", self._on_grid_click)

        bind_smooth_scroll(
            self.grid_canvas,
            orientation="vertical",
            speed=1.2,
            container=grid_wrap,
        )

        self.after(20, lambda: self.render_templates(self._filtered_templates))

    def _sync_category_pills(self):
        for cat, btn in self._category_buttons.items():
            active = cat == self.active_category
            try:
                if active:
                    btn.configure(
                        fg_color=ROYAL_BLUE_BRIGHT,
                        hover_color=BLUE_HOVER,
                        border_color=CYAN,
                        text_color=FG_TEXT,
                    )
                else:
                    btn.configure(
                        fg_color=BG_CARD,
                        hover_color=BG_SURFACE,
                        border_color=BORDER,
                        text_color=FG_SOFT,
                    )
            except tk.TclError:
                pass

    def set_category(self, category: str):
        if category not in TEMPLATE_CATEGORIES:
            category = "Semua"
        self.active_category = category
        self._sync_category_pills()
        self.filter_templates()

    def build_bottom_wave(self):
        self.footer_canvas = tk.Canvas(
            self,
<<<<<<< HEAD
            height=20,
=======
            height=8,
>>>>>>> 2ea9b28ebfcba275ca05cc99dd84fc8ae4f8ea00
            bg=BG_DARK,
            highlightthickness=0,
            bd=0,
        )
        self.footer_canvas.pack(fill="x", side="bottom")
        self.footer_canvas.bind("<Configure>", self._on_footer_resize)
        self.after(25, self._render_footer)

    def _on_footer_resize(self, _event=None):
        if self._footer_resize_after is not None:
            try:
                self.after_cancel(self._footer_resize_after)
            except tk.TclError:
                pass
        self._footer_resize_after = self.after(70, self._render_footer)

    def _render_footer(self):
        self._footer_resize_after = None
        if self._destroyed:
            return
        try:
            if not self.winfo_exists() or not self.footer_canvas.winfo_exists():
                return
        except tk.TclError:
            return
        w = max(self.footer_canvas.winfo_width(), 1)
        if w < 120:
            w = 1280
        if abs(w - self._last_footer_w) < 12 and self._footer_bg_tk is not None:
            return
        self._last_footer_w = w
        self._footer_bg_tk = ImageTk.PhotoImage(
<<<<<<< HEAD
            render_wave_strip(w, 20, style="footer_studio"),
=======
            render_wave_strip(w, 8, style="footer_studio"),
>>>>>>> 2ea9b28ebfcba275ca05cc99dd84fc8ae4f8ea00
            master=self,
        )
        self.footer_canvas.delete("all")
        self.footer_canvas.create_image(0, 0, anchor="nw", image=self._footer_bg_tk)

    def _on_grid_resize(self, _event=None):
        if self._grid_resize_after is not None:
            try:
                self.after_cancel(self._grid_resize_after)
            except tk.TclError:
                pass
        self._grid_resize_after = self.after(70, self._relayout_grid_if_needed)

    def _relayout_grid_if_needed(self):
        self._grid_resize_after = None
        if self._destroyed:
            return
        try:
            w = self.grid_canvas.winfo_width()
        except tk.TclError:
            return
        if w > 120 and abs(w - self._last_grid_w) >= 14:
            self.render_templates(self._filtered_templates, keep_scroll=True)

    # ── Render Kartu Template pada Satu Canvas + Async Thumbnails ─

    def _ensure_card_skins(self, card_w: int, card_h: int):
        if (card_w, card_h) == self._last_card_size and self._card_normal_tk is not None:
            return
        self._last_card_size = (card_w, card_h)
        self._create_normal_tk = ImageTk.PhotoImage(
            render_dashed_create_card(card_w, card_h, hovered=False),
            master=self,
        )
        self._create_hover_tk = ImageTk.PhotoImage(
            render_dashed_create_card(card_w, card_h, hovered=True),
            master=self,
        )
        self._card_normal_tk = ImageTk.PhotoImage(
            render_template_card_bg(card_w, card_h, hovered=False),
            master=self,
        )
        self._card_hover_tk = ImageTk.PhotoImage(
            render_template_card_bg(card_w, card_h, hovered=True),
            master=self,
        )
        if self._slot_badge_tk is None:
            self._slot_badge_tk = ImageTk.PhotoImage(
                render_slot_badge(56, 20),
                master=self,
            )

    @staticmethod
    def _get_slot_count(template_data: dict) -> int:
        for key in ("slots", "photo_slots", "positions", "frames", "layout"):
            val = template_data.get(key)
            if isinstance(val, list) and val:
                return len(val)
            if isinstance(val, int) and val > 0:
                return val
        return int(template_data.get("photo_count", 4) or 4)

    @staticmethod
    def _resolve_thumb_path(template_data: dict) -> str:
        p = template_data.get("thumbnail_path")
        if p and os.path.exists(p):
            return p
        p2 = template_data.get("overlay_full_path")
        if p2 and os.path.exists(p2):
            return p2
        return ""

    @staticmethod
    def _truncate_title(name: str, max_chars: int = 22) -> str:
        text = (name or "Template").strip()
        if len(text) <= max_chars:
            return text
        return text[: max_chars - 1].rstrip() + "…"

    def _get_zoomed_thumb_tk(self, tk_key: str) -> ImageTk.PhotoImage | None:
        """Buat versi zoom halus 1.06x secara lazy saat kartu di-hover (terklip rapi di area preview)."""
        cached = self._thumb_zoom_tk_refs.get(tk_key)
        if cached is not None:
            return cached
        pil_base = self._thumb_pil_refs.get(tk_key)
        if pil_base is None:
            return None
        bw, bh = pil_base.size
        zw, zh = max(1, int(round(bw * 1.06))), max(1, int(round(bh * 1.06)))
        zoomed = pil_base.resize((zw, zh), Image.BILINEAR)
        # Crop balik ke ukuran stage agar efek zoom halus tetap rapi di dalam kotak preview
        left = max(0, (zw - bw) // 2)
        top = max(0, (zh - bh) // 2)
        cropped = zoomed.crop((left, top, left + bw, top + bh))
        tk_zoom = ImageTk.PhotoImage(cropped, master=self)
        self._thumb_zoom_tk_refs[tk_key] = tk_zoom
        return tk_zoom

    def render_templates(self, templates, keep_scroll: bool = False):
        if self._destroyed:
            return
        try:
            if not self.winfo_exists() or not self.grid_canvas.winfo_exists():
                return
        except tk.TclError:
            return

        self._filtered_templates = list(templates or [])
        self._load_generation += 1
        gen = self._load_generation

        if self._result_count_lbl is not None:
            try:
                if len(self._filtered_templates) == len(self.templates):
                    self._result_count_lbl.configure(text=f"{len(self.templates)} template")
                else:
                    self._result_count_lbl.configure(
                        text=f"Menampilkan {len(self._filtered_templates)} dari {len(self.templates)}"
                    )
            except tk.TclError:
                pass

        prev_y = self.grid_canvas.yview()[0] if keep_scroll else 0.0

        w = max(self.grid_canvas.winfo_width(), 1)
        if w < 200:
            w = 1180
        self._last_grid_w = w

        cols = 3 if w >= 720 else (2 if w >= 460 else 1)
        avail_w = w - 2 * self.GRID_PAD_X - (cols - 1) * self.CARD_GAP_X
        card_w = max(210, int(avail_w // cols))
        card_h = max(246, min(290, int(card_w * 0.76)))
        self._ensure_card_skins(card_w, card_h)

        thumb_max_w = max(120, card_w - 48)
        thumb_max_h = max(110, int(card_h * 0.63))

        heading_font = get_heading_font()
        ui_font = get_ui_font()

        c = self.grid_canvas
        c.delete("all")
        self._card_items.clear()
        self._hovered_card_idx = None

        total_grid_w = cols * card_w + (cols - 1) * self.CARD_GAP_X
        origin_x = max(self.GRID_PAD_X, (w - total_grid_w) // 2)

        # ── Kartu 0: Buat Template (Template Studio) ──
        x0 = origin_x
        y0 = self.GRID_PAD_Y
        bg0 = c.create_image(x0, y0, anchor="nw", image=self._create_normal_tk)
        c.create_text(
            x0 + card_w // 2,
            y0 + int(card_h * 0.64),
<<<<<<< HEAD
            text="BUAT TEMPLATE",
            font=(heading_font, 15, "bold"),
=======
            text="Buat Template",
            font=("Segoe UI", 14, "bold"),
>>>>>>> 2ea9b28ebfcba275ca05cc99dd84fc8ae4f8ea00
            fill=FG_TEXT,
        )
        c.create_text(
            x0 + card_w // 2,
<<<<<<< HEAD
            y0 + int(card_h * 0.76),
            text="Template Studio",
            font=(ui_font, 11, "bold"),
=======
            y0 + int(card_h * 0.75),
            text="Desain bingkai sendiri",
            font=("Segoe UI", 10),
>>>>>>> 2ea9b28ebfcba275ca05cc99dd84fc8ae4f8ea00
            fill=CYAN,
        )
        self._card_items.append(
            {
                "kind": "create",
                "rect": (x0, y0, x0 + card_w, y0 + card_h),
                "bg_id": bg0,
                "data": None,
            }
        )

        pending_loads: list[tuple[int, str, int, int]] = []

        if not self._filtered_templates:
            empty_x = origin_x + card_w + self.CARD_GAP_X + (total_grid_w - card_w - self.CARD_GAP_X) // 2
            empty_msg = (
                "Belum ada template untuk filter ini.\nPilih 'Semua' atau coba kata kunci lain."
                if self._slot_filter != "all"
                else "Template tidak ditemukan.\nCoba kata kunci lain atau buat template baru."
            )
            c.create_text(
                empty_x if cols > 1 else w // 2,
                y0 + card_h // 2 if cols > 1 else y0 + card_h + 70,
<<<<<<< HEAD
                text="Tidak ada template pada filter ini.\nCoba kategori 'Semua' atau kata kunci lain.",
                font=(ui_font, 13, "bold"),
                fill=YELLOW,
=======
                text=empty_msg,
                font=("Segoe UI", 12),
                fill=FG_SOFT,
>>>>>>> 2ea9b28ebfcba275ca05cc99dd84fc8ae4f8ea00
                justify="center",
            )
            total_h = y0 + card_h + (140 if cols == 1 else 28)
            c.configure(scrollregion=(0, 0, w, total_h))
            c.yview_moveto(0.0)
            return

        # ── Kartu 1..N: Template Photobooth + Badge Jumlah Slot ──
        for idx, tmpl in enumerate(self._filtered_templates, start=1):
            row = idx // cols
            col = idx % cols
            cx0 = origin_x + col * (card_w + self.CARD_GAP_X)
            cy0 = self.GRID_PAD_Y + row * (card_h + self.CARD_GAP_Y)

            bg_id = c.create_image(cx0, cy0, anchor="nw", image=self._card_normal_tk)

            stage_cx = cx0 + card_w // 2
            stage_cy = cy0 + int(card_h * 0.405)

            thumb_path = self._resolve_thumb_path(tmpl)
            thumb_tk = None
            tk_key = ""
            if thumb_path:
                try:
                    mtime = os.path.getmtime(thumb_path)
                except OSError:
                    mtime = 0.0
                cache_key = (thumb_path, mtime, thumb_max_w, thumb_max_h)
                with _GLOBAL_THUMB_LOCK:
                    cached_pil = _GLOBAL_THUMB_CACHE.get(cache_key)
                if cached_pil is not None:
                    tk_key = f"{thumb_path}|{thumb_max_w}x{thumb_max_h}"
                    self._thumb_pil_refs[tk_key] = cached_pil
                    thumb_tk = self._thumb_tk_refs.get(tk_key)
                    if thumb_tk is None:
                        thumb_tk = ImageTk.PhotoImage(cached_pil, master=self)
                        self._thumb_tk_refs[tk_key] = thumb_tk

            if thumb_tk is not None:
                thumb_id = c.create_image(stage_cx, stage_cy, image=thumb_tk)
                placeholder_id = None
            else:
                thumb_id = c.create_image(stage_cx, stage_cy)
                placeholder_id = c.create_text(
                    stage_cx,
                    stage_cy,
<<<<<<< HEAD
                    text="🖼️" if not thumb_path else "Memuat...",
                    font=(ui_font, 11 if thumb_path else 28, "bold"),
=======
                    text="Tanpa Preview" if not thumb_path else "Memuat...",
                    font=("Segoe UI", 10),
>>>>>>> 2ea9b28ebfcba275ca05cc99dd84fc8ae4f8ea00
                    fill=FG_MUTED,
                )
                if thumb_path:
                    tk_key = f"{thumb_path}|{thumb_max_w}x{thumb_max_h}"
                    pending_loads.append((len(self._card_items), thumb_path, thumb_max_w, thumb_max_h))

<<<<<<< HEAD
            # Badge jumlah slot foto ("3 Foto" / "4 Foto") di pojok kanan atas preview
            slot_count = _extract_slot_count(tmpl)
            badge_x = cx0 + card_w - 22 - 37
            badge_y = cy0 + 20 + 12
            if self._slot_badge_tk is not None:
                c.create_image(badge_x, badge_y, image=self._slot_badge_tk)
            c.create_text(
                badge_x,
                badge_y,
                text=f"✦ {slot_count} Foto",
                font=(ui_font, 9, "bold"),
                fill=FG_TEXT,
            )

            # Judul template bersih di bawah
=======
            # Lencana kecil jumlah slot foto (terpisah rapi dari siku viewfinder kanan-atas)
            slot_count = self._get_slot_count(tmpl)
            if self._slot_badge_tk is not None:
                bx = cx0 + card_w - 60
                by = cy0 + 31
                c.create_image(bx, by, image=self._slot_badge_tk)
                c.create_text(
                    bx,
                    by,
                    text=f"{slot_count} Foto",
                    font=("Segoe UI", 9, "bold"),
                    fill=CYAN,
                )

            # Judul template bersih di bawah (disisakan ruang untuk ikon panah di kanan)
>>>>>>> 2ea9b28ebfcba275ca05cc99dd84fc8ae4f8ea00
            title_x = cx0 + (card_w - 28) // 2
            title_y = cy0 + int(card_h * 0.885)
            max_chars = max(14, int((card_w - 78) / 8.2))
            c.create_text(
                title_x,
                title_y,
                text=self._truncate_title(tmpl.get("name", "Template"), max_chars=max_chars),
                font=(heading_font, 13, "bold"),
                fill=FG_TEXT,
            )

            self._card_items.append(
                {
                    "kind": "template",
                    "rect": (cx0, cy0, cx0 + card_w, cy0 + card_h),
                    "bg_id": bg_id,
                    "thumb_id": thumb_id,
                    "tk_key": tk_key,
                    "placeholder_id": placeholder_id,
                    "data": tmpl,
                }
            )

        total_rows = (len(self._filtered_templates) + 1 + cols - 1) // cols
        total_h = self.GRID_PAD_Y * 2 + total_rows * card_h + max(0, total_rows - 1) * self.CARD_GAP_Y + 12
        c.configure(scrollregion=(0, 0, w, total_h))
        c.yview_moveto(prev_y if keep_scroll else 0.0)

        self._pending_thumb_count = len(pending_loads)
        if pending_loads:
            threading.Thread(
                target=self._decode_thumbnails_worker,
                args=(gen, pending_loads),
                daemon=True,
            ).start()
            self._schedule_thumb_poll()

    def _schedule_thumb_poll(self):
        if self._destroyed or self._thumb_poll_after is not None:
            return
        try:
            self._thumb_poll_after = self.after(20, self._poll_thumb_queue)
        except tk.TclError:
            pass

    def _poll_thumb_queue(self):
        self._thumb_poll_after = None
        if self._destroyed:
            return
        processed = 0
        try:
            while processed < 6:
                gen, card_idx, path, max_w, max_h, pil_thumb = self._thumb_queue.get_nowait()
                processed += 1
                if gen == self._load_generation:
                    self._pending_thumb_count = max(0, self._pending_thumb_count - 1)
                    if pil_thumb is not None:
                        self._apply_decoded_thumbnail(gen, card_idx, path, max_w, max_h, pil_thumb)
        except queue.Empty:
            pass
        if not self._destroyed and (self._pending_thumb_count > 0 or not self._thumb_queue.empty()):
            self._schedule_thumb_poll()

    def _decode_thumbnails_worker(self, gen: int, jobs: list[tuple[int, str, int, int]]):
        for card_idx, path, max_w, max_h in jobs:
            if self._destroyed or gen != self._load_generation:
                return
            pil_thumb = None
            try:
                mtime = os.path.getmtime(path)
                cache_key = (path, mtime, max_w, max_h)
                with _GLOBAL_THUMB_LOCK:
                    pil_thumb = _GLOBAL_THUMB_CACHE.get(cache_key)
                if pil_thumb is None:
                    with Image.open(path) as src:
                        pil_thumb = src.convert("RGBA")
                    pil_thumb.thumbnail((max_w, max_h), Image.LANCZOS)
                    with _GLOBAL_THUMB_LOCK:
                        _GLOBAL_THUMB_CACHE[cache_key] = pil_thumb
            except Exception as err:
                print(f"Gagal memuat thumbnail '{path}': {err}")
            if not self._destroyed and gen == self._load_generation:
                self._thumb_queue.put((gen, card_idx, path, max_w, max_h, pil_thumb))

    def _apply_decoded_thumbnail(self, gen: int, card_idx: int, path: str, max_w: int, max_h: int, pil_thumb: Image.Image):
        if self._destroyed or gen != self._load_generation:
            return
        if not (0 <= card_idx < len(self._card_items)):
            return
        try:
            if not self.grid_canvas.winfo_exists():
                return
            item = self._card_items[card_idx]
            tk_key = f"{path}|{max_w}x{max_h}"
            item["tk_key"] = tk_key
            self._thumb_pil_refs[tk_key] = pil_thumb
            tk_img = self._thumb_tk_refs.get(tk_key)
            if tk_img is None:
                tk_img = ImageTk.PhotoImage(pil_thumb, master=self)
                self._thumb_tk_refs[tk_key] = tk_img
            self.grid_canvas.itemconfigure(item["thumb_id"], image=tk_img)
            if item.get("placeholder_id") is not None:
                self.grid_canvas.delete(item["placeholder_id"])
                item["placeholder_id"] = None
        except tk.TclError:
            pass

    # ── Interaksi Hover (Border Glow + Zoom Halus) & Klik ─────────

    def _find_card_at(self, canvas_x: float, canvas_y: float) -> int | None:
        for idx, item in enumerate(self._card_items):
            x0, y0, x1, y1 = item["rect"]
            if x0 <= canvas_x <= x1 and y0 <= canvas_y <= y1:
                return idx
        return None

    def _set_card_hover(self, new_idx: int | None):
        if new_idx == self._hovered_card_idx:
            return
        prev = self._hovered_card_idx
        self._hovered_card_idx = new_idx
        try:
            if prev is not None and 0 <= prev < len(self._card_items):
                p_item = self._card_items[prev]
                normal_img = self._create_normal_tk if p_item["kind"] == "create" else self._card_normal_tk
                self.grid_canvas.itemconfigure(p_item["bg_id"], image=normal_img)
                if p_item["kind"] == "template":
                    tk_key = p_item.get("tk_key", "")
                    normal_thumb = self._thumb_tk_refs.get(tk_key)
                    if normal_thumb is not None:
                        self.grid_canvas.itemconfigure(p_item["thumb_id"], image=normal_thumb)

            if new_idx is not None and 0 <= new_idx < len(self._card_items):
                n_item = self._card_items[new_idx]
                hover_img = self._create_hover_tk if n_item["kind"] == "create" else self._card_hover_tk
                self.grid_canvas.itemconfigure(n_item["bg_id"], image=hover_img)
                if n_item["kind"] == "template":
                    tk_key = n_item.get("tk_key", "")
                    zoom_thumb = self._get_zoomed_thumb_tk(tk_key)
                    if zoom_thumb is not None:
                        self.grid_canvas.itemconfigure(n_item["thumb_id"], image=zoom_thumb)

            self.grid_canvas.configure(cursor="hand2" if new_idx is not None else "")
        except tk.TclError:
            pass

    def _on_grid_motion(self, event):
        cx = self.grid_canvas.canvasx(event.x)
        cy = self.grid_canvas.canvasy(event.y)
        self._set_card_hover(self._find_card_at(cx, cy))

    def _on_grid_leave(self, _event=None):
        self._set_card_hover(None)

    def _on_grid_click(self, event):
        cx = self.grid_canvas.canvasx(event.x)
        cy = self.grid_canvas.canvasy(event.y)
        idx = self._find_card_at(cx, cy)
        if idx is None:
            return
        item = self._card_items[idx]
        if item["kind"] == "create":
            self.open_template_setup()
        elif item["data"] is not None:
            self.select_template(item["data"])

    # ── Pencarian, Filter Kategori, & Navigasi ────────────────────

    def _refresh_filter_chips(self):
        for key, btn in self._slot_filter_buttons.items():
            active = key == self._slot_filter
            btn.configure(
                fg_color=BLUE if active else BG_CARD,
                hover_color=BLUE_HOVER if active else BG_SURFACE,
                text_color=FG_TEXT if active else FG_SOFT,
                border_color=CYAN if active else BORDER,
            )

    def _set_slot_filter(self, key: str):
        if key == self._slot_filter:
            return
        self._slot_filter = key
        self._refresh_filter_chips()
        self.filter_templates()

    def _schedule_filter(self, _event=None):
        if self._filter_after is not None:
            try:
                self.after_cancel(self._filter_after)
            except tk.TclError:
                pass
        self._filter_after = self.after(110, self.filter_templates)

    def filter_templates(self, event=None):
        self._filter_after = None
        keyword = self.search_entry.get().strip().lower()
<<<<<<< HEAD
        cat = self.active_category

        filtered = []
        for template in self.templates:
            if cat != "Semua" and cat not in _classify_template_categories(template):
                continue
            if keyword and keyword not in str(template.get("name", "")).lower():
                continue
            filtered.append(template)

=======
        filtered = []
        for template in self.templates:
            if keyword and keyword not in template.get("name", "").lower():
                continue
            if self._slot_filter != "all":
                slots = self._get_slot_count(template)
                if self._slot_filter == "3" and slots != 3:
                    continue
                if self._slot_filter == "4" and slots != 4:
                    continue
                if self._slot_filter == "other" and slots in (3, 4):
                    continue
            filtered.append(template)
>>>>>>> 2ea9b28ebfcba275ca05cc99dd84fc8ae4f8ea00
        self.render_templates(filtered, keep_scroll=False)

    def select_template(self, template_data):
        if self.on_select:
            self.on_select(template_data)

    def go_back(self):
        if self.on_back:
            self.on_back()

    def open_template_setup(self):
        if self.on_create:
            self.on_create()
