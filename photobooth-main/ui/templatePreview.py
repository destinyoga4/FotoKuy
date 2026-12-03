import os
import tkinter as tk
import customtkinter as ctk
from PIL import Image, ImageTk

_PREVIEW_IMG_CACHE: dict[tuple[str, float], Image.Image] = {}

from ui.theme import (
    BG_CARD,
    BG_DARK,
    BG_MID,
    BG_SURFACE,
    BLUE,
    BLUE_HOVER,
    BLUE_LIGHT,
    BORDER,
    CYAN,
    FG_MUTED,
    FG_SOFT,
    FG_TEXT,
    ORANGE,
    draw_step_pills,
    render_brand_camera_icon,
    render_pill_button_image,
    render_showcase_backdrop,
    render_wave_strip,
)


class TemplatePreviewPage(ctk.CTkFrame):
    def __init__(
        self,
        parent,
        template_data,
        on_back=None,
        on_use=None,
        mode="solo",
    ):
        super().__init__(
            parent,
            fg_color=BG_DARK,
            corner_radius=0,
        )

        self.template_data = template_data
        self.on_back = on_back
        self.on_use = on_use
        self.mode = mode
        self.preview_image = None
        self._orig_preview_pil = None
        self._showcase_bg_tk = None
        self._showcase_resize_after = None
        self._last_showcase_size = (0, 0)
        self.showcase_canvas = None
        self._return_bind_id = None
        self._header_bg_tk = None
        self._brand_icon_tk = None
        self._underline_tk = None
        self._back_normal_tk = None
        self._back_hover_tk = None
        self._back_img_id = None
        self._back_rect = (0, 0, 0, 0)
        self._back_hovered = False
        self._header_resize_after = None
        self._last_header_w = 0

        self.build_ui()
        self._bind_enter_shortcut()

    def _bind_enter_shortcut(self):
        top = self.winfo_toplevel()
        self._return_bind_id = top.bind("<Return>", self._handle_enter_key, add="+")
        self.bind("<Destroy>", self._unbind_enter_shortcut, add="+")

    def _handle_enter_key(self, _event=None):
        if self.winfo_exists():
            self.use_template()
            return "break"
        return None

    def _unbind_enter_shortcut(self, event=None):
        if event is not None and event.widget is not self:
            return
        for attr in ("_header_resize_after", "_showcase_resize_after"):
            after_id = getattr(self, attr, None)
            if after_id is not None:
                try:
                    self.after_cancel(after_id)
                except tk.TclError:
                    pass
                setattr(self, attr, None)
        if self._return_bind_id is not None:
            try:
                self.winfo_toplevel().unbind("<Return>", self._return_bind_id)
            except Exception:
                pass
            self._return_bind_id = None

    def build_ui(self):
        self.build_header()
        self.build_content()

    def build_header(self):
        self._header_h = 74
        self.header_canvas = tk.Canvas(
            self,
            height=self._header_h,
            bg=BG_DARK,
            highlightthickness=0,
            bd=0,
        )
        self.header_canvas.pack(fill="x")

        self._brand_icon_tk = ImageTk.PhotoImage(
            render_brand_camera_icon(26),
            master=self,
        )
        self._back_normal_tk = ImageTk.PhotoImage(
            render_pill_button_image(118, 36, hovered=False),
            master=self,
        )
        self._back_hover_tk = ImageTk.PhotoImage(
            render_pill_button_image(118, 36, hovered=True),
            master=self,
        )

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
        self._header_resize_after = self.after(60, self._render_header)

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
            render_wave_strip(w, h, style="header_sub"),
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
        c.create_line(div_x, 20, div_x, h - 20, fill=BORDER, width=1)
        c.create_text(
            div_x + 20,
            h // 2,
            text="Preview Template",
            anchor="w",
            font=("Segoe UI", 18, "bold"),
            fill=FG_TEXT,
        )

        # Indikator 3 langkah studio (langkah ke-2 aktif)
        if w >= 900:
            draw_step_pills(c, max(w // 2 + 12, 560), h // 2, active_step=2)

        if w > 640:
            c.create_image(w - 134, h // 2, image=self._brand_icon_tk)
            f_id = c.create_text(w - 114, h // 2, text="Foto", anchor="w", font=("Segoe UI", 13, "bold"), fill=FG_TEXT)
            fb = c.bbox(f_id)
            c.create_text((fb[2] + 1) if fb else w - 72, h // 2, text="Skuy", anchor="w", font=("Segoe UI", 13, "bold"), fill=CYAN)

    def _on_header_motion(self, event):
        r = self._back_rect
        hov = r[0] <= event.x <= r[2] and r[1] <= event.y <= r[3]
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
        r = self._back_rect
        if r[0] <= event.x <= r[2] and r[1] <= event.y <= r[3]:
            self.go_back()

    def build_content(self):
        content = ctk.CTkFrame(
            self,
            fg_color="transparent",
        )
        content.pack(
            fill="both",
            expand=True,
            padx=48,
            pady=(22, 32),
        )

        content.grid_columnconfigure(0, weight=3)
        content.grid_columnconfigure(1, weight=2)
        content.grid_rowconfigure(0, weight=1)

        self.build_image_panel(content)
        self.build_information_panel(content)

    def build_image_panel(self, parent):
        image_panel = ctk.CTkFrame(
            parent,
            fg_color=BG_MID,
            corner_radius=18,
            border_width=1,
            border_color=BORDER,
        )
        image_panel.grid(
            row=0,
            column=0,
            padx=(0, 20),
            sticky="nsew",
        )

        overlay_path = self.template_data.get("overlay_full_path", "")

        if overlay_path and os.path.exists(overlay_path):
            try:
                try:
                    mtime = os.path.getmtime(overlay_path)
                except OSError:
                    mtime = 0.0
                cache_key = (overlay_path, mtime)
                cached = _PREVIEW_IMG_CACHE.get(cache_key)
                if cached is None:
                    with Image.open(overlay_path) as src:
                        cached = src.convert("RGBA")
                    cached.thumbnail((680, 680), Image.LANCZOS)
                    if len(_PREVIEW_IMG_CACHE) > 24:
                        _PREVIEW_IMG_CACHE.clear()
                    _PREVIEW_IMG_CACHE[cache_key] = cached
                self._orig_preview_pil = cached

                self.showcase_canvas = tk.Canvas(
                    image_panel,
                    bg=BG_MID,
                    highlightthickness=0,
                    bd=0,
                )
                self.showcase_canvas.pack(fill="both", expand=True, padx=4, pady=4)
                self.showcase_canvas.bind("<Configure>", self._on_showcase_resize)
                self.after(20, self._render_showcase)
            except Exception as error:
                self.show_image_error(
                    image_panel,
                    f"Gambar template gagal dibuka.\n{error}",
                )
        else:
            self.show_image_error(
                image_panel,
                "Gambar template tidak ditemukan.",
            )

    def _on_showcase_resize(self, _event=None):
        if self._showcase_resize_after is not None:
            try:
                self.after_cancel(self._showcase_resize_after)
            except tk.TclError:
                pass
        self._showcase_resize_after = self.after(55, self._render_showcase)

    def _render_showcase(self):
        self._showcase_resize_after = None
        if self.showcase_canvas is None or self._orig_preview_pil is None:
            return
        try:
            if not self.winfo_exists() or not self.showcase_canvas.winfo_exists():
                return
        except tk.TclError:
            return

        w = max(self.showcase_canvas.winfo_width(), 1)
        h = max(self.showcase_canvas.winfo_height(), 1)
        if w < 120 or h < 120:
            w, h = 640, 560
        if abs(w - self._last_showcase_size[0]) < 8 and abs(h - self._last_showcase_size[1]) < 8 and self._showcase_bg_tk is not None:
            return
        self._last_showcase_size = (w, h)

        self._showcase_bg_tk = ImageTk.PhotoImage(
            render_showcase_backdrop(w, h),
            master=self,
        )

        max_pw = max(140, w - 84)
        max_ph = max(140, h - 92)
        fitted = self._orig_preview_pil.copy()
        fitted.thumbnail((max_pw, max_ph), Image.LANCZOS)
        self.preview_image = ImageTk.PhotoImage(fitted, master=self)

        c = self.showcase_canvas
        c.delete("all")
        c.create_image(0, 0, anchor="nw", image=self._showcase_bg_tk)

        cx = w // 2
        cy = h // 2 - 8
        pw, ph = fitted.size

        # Efek panggung bayangan lembut & garis tepi tipis di sekitar bingkai template
        c.create_rectangle(
            cx - pw // 2 + 5,
            cy - ph // 2 + 7,
            cx + pw // 2 + 5,
            cy + ph // 2 + 7,
            fill="#040914",
            outline="",
        )
        c.create_rectangle(
            cx - pw // 2 - 2,
            cy - ph // 2 - 2,
            cx + pw // 2 + 2,
            cy + ph // 2 + 2,
            fill="#0a162c",
            outline="#2b4c80",
            width=1,
        )
        c.create_image(cx, cy, image=self.preview_image)

        # Caption studio minimalis di bawah panggung preview
        c.create_text(
            cx,
            h - 18,
            text="STUDIO PREVIEW  •  BINGKAI SIAP DIGUNAKAN",
            font=("Segoe UI", 9, "bold"),
            fill=FG_MUTED,
        )

    def show_image_error(self, parent, text):
        error_label = ctk.CTkLabel(
            parent,
            text=text,
            font=("Segoe UI", 15),
            text_color=ORANGE,
        )
        error_label.pack(
            expand=True,
            padx=30,
            pady=30,
        )

    def build_information_panel(self, parent):
        information_panel = ctk.CTkFrame(
            parent,
            fg_color=BG_CARD,
            corner_radius=18,
            border_width=1,
            border_color=BORDER,
        )
        information_panel.grid(
            row=0,
            column=1,
            sticky="nsew",
        )

        template_name = self.template_data.get("name", "Template")
        slot_count = self.get_slot_count()
        is_together = self.mode == "together"

        # Garis aksen biru tipis di bagian atas panel info
        ctk.CTkFrame(
            information_panel,
            fg_color=BLUE,
            height=3,
            corner_radius=2,
        ).pack(fill="x", padx=28, pady=(20, 14))

        # Baris badge mode + label kategori
        badge_row = ctk.CTkFrame(information_panel, fg_color="transparent")
        badge_row.pack(fill="x", padx=28, pady=(0, 6))

        mode_pill = ctk.CTkFrame(
            badge_row,
            fg_color=BG_SURFACE,
            corner_radius=999,
            border_width=1,
            border_color=BORDER,
        )
        mode_pill.pack(side="left")
        ctk.CTkLabel(
            mode_pill,
            text="●  PLAY TOGETHER" if is_together else "●  SOLO STUDIO",
            font=("Segoe UI", 10, "bold"),
            text_color=CYAN if is_together else BLUE_LIGHT,
        ).pack(padx=12, pady=3)

        ctk.CTkLabel(
            information_panel,
            text=template_name,
            font=("Segoe UI", 24, "bold"),
            text_color=FG_TEXT,
            wraplength=340,
            justify="left",
        ).pack(
            anchor="w",
            padx=28,
            pady=(4, 12),
        )

        # Dua kartu ringkasan cepat agar informasi langsung terbaca sekilas
        stats_row = ctk.CTkFrame(information_panel, fg_color="transparent")
        stats_row.pack(fill="x", padx=26, pady=(0, 12))
        stats_row.grid_columnconfigure(0, weight=1)
        stats_row.grid_columnconfigure(1, weight=1)

        stat_left = ctk.CTkFrame(
            stats_row,
            fg_color=BG_MID,
            corner_radius=12,
            border_width=1,
            border_color=BORDER,
        )
        stat_left.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        ctk.CTkLabel(
            stat_left,
            text=f"{slot_count} Foto",
            font=("Segoe UI", 16, "bold"),
            text_color=CYAN,
        ).pack(anchor="w", padx=14, pady=(10, 0))
        ctk.CTkLabel(
            stat_left,
            text="Jumlah jepretan",
            font=("Segoe UI", 10),
            text_color=FG_MUTED,
        ).pack(anchor="w", padx=14, pady=(0, 10))

        stat_right = ctk.CTkFrame(
            stats_row,
            fg_color=BG_MID,
            corner_radius=12,
            border_width=1,
            border_color=BORDER,
        )
        stat_right.grid(row=0, column=1, sticky="ew", padx=(6, 0))
        ctk.CTkLabel(
            stat_right,
            text="Split / 1 Tempat" if is_together else "Foto + GIF",
            font=("Segoe UI", 14 if is_together else 16, "bold"),
            text_color=BLUE_LIGHT,
        ).pack(anchor="w", padx=14, pady=(11 if is_together else 10, 0))
        ctk.CTkLabel(
            stat_right,
            text="Mode kamera" if is_together else "Format hasil",
            font=("Segoe UI", 10),
            text_color=FG_MUTED,
        ).pack(anchor="w", padx=14, pady=(0, 10))

        detail_heading = "Detail Play Together" if is_together else "Detail Sesi Foto"
        warning_text = (
            f"Room online akan dibuat untuk {slot_count} kali foto bersama "
            "(Split-2 atau Gabung 1 Tempat)."
            if is_together
            else f"Kamera akan mengambil {slot_count} foto berurutan sesuai bingkai template ini."
        )
        button_text = (
            "Buat Room & Gunakan Template  →"
            if is_together
            else "Gunakan Template  →"
        )

        detail_card = ctk.CTkFrame(
            information_panel,
            fg_color=BG_MID,
            corner_radius=14,
            border_width=1,
            border_color=BORDER,
        )
        detail_card.pack(fill="x", padx=26, pady=(0, 10))

        ctk.CTkLabel(
            detail_card,
            text=detail_heading,
            font=("Segoe UI", 12, "bold"),
            text_color=CYAN,
        ).pack(
            anchor="w",
            padx=18,
            pady=(12, 6),
        )

        self.create_information_row(detail_card, "Jumlah foto", f"{slot_count} kali")
        if is_together:
            self.create_information_row(detail_card, "Mode kamera", "Split-2 / 1 Tempat")
        self.create_information_row(detail_card, "Filter kamera", "Bisa diganti saat sesi")
        self.create_information_row(detail_card, "Hasil unduhan", "Foto komposit & GIF")
        ctk.CTkLabel(detail_card, text="", height=6).pack()

        warning = ctk.CTkLabel(
            information_panel,
            text=warning_text,
            font=("Segoe UI", 12),
            text_color=FG_SOFT,
            wraplength=340,
            justify="left",
        )
        warning.pack(
            anchor="w",
            padx=28,
            pady=(6, 10),
        )

        cta_wrap = ctk.CTkFrame(information_panel, fg_color="transparent")
        cta_wrap.pack(side="bottom", fill="x", padx=26, pady=(8, 18))

        use_button = ctk.CTkButton(
            cta_wrap,
            text=button_text,
            height=50,
            corner_radius=12,
            font=("Segoe UI", 14, "bold"),
            fg_color=BLUE,
            hover_color=BLUE_HOVER,
            text_color=FG_TEXT,
            command=self.use_template,
        )
        use_button.pack(fill="x")

        ctk.CTkLabel(
            cta_wrap,
            text="Tekan Enter untuk langsung lanjut",
            font=("Segoe UI", 10),
            text_color=FG_MUTED,
        ).pack(pady=(6, 0))

    def create_information_row(self, parent, label, value):
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", padx=18, pady=5)

        ctk.CTkLabel(
            row,
            text=label,
            font=("Segoe UI", 13),
            text_color=FG_MUTED,
        ).pack(side="left")

        ctk.CTkLabel(
            row,
            text=value,
            font=("Segoe UI", 13, "bold"),
            text_color=FG_TEXT,
        ).pack(side="right")

    def get_slot_count(self):
        possible_slot_keys = (
            "slots",
            "photo_slots",
            "positions",
            "frames",
            "layout",
        )
        for key in possible_slot_keys:
            value = self.template_data.get(key)
            if isinstance(value, list) and value:
                return len(value)
            if isinstance(value, int):
                return value
        return self.template_data.get("photo_count", 4)

    def go_back(self):
        if self.on_back:
            self.on_back()

    def use_template(self):
        if self.on_use:
            self.on_use(self.template_data)
