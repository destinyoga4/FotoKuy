import math
import tkinter as tk
from tkinter import messagebox

import customtkinter as ctk
from PIL import ImageTk

from ui.theme import (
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
    FG_MUTED,
    FG_SOFT,
    FG_TEXT,
    bind_smooth_scroll,
    render_brand_camera_icon,
    render_pill_button_image,
    render_showcase_backdrop,
    render_wave_strip,
)


class TemplateSetupPage(ctk.CTkFrame):
    """Halaman langkah 1 Template Studio: nama template & pemilihan resolusi."""

    def __init__(
        self,
        parent,
        on_back=None,
        on_continue=None,
    ):
        super().__init__(
            parent,
            fg_color=BG_DARK,
            corner_radius=0,
        )

        self.on_back = on_back
        self.on_continue = on_continue

        self.template_name_var = ctk.StringVar(value="Template Baru")
        self.resolution_var = ctk.StringVar(value="600x1800")
        self.custom_width_var = ctk.StringVar(value="1080")
        self.custom_height_var = ctk.StringVar(value="1350")

        self.resolution_cards: dict[str, ctk.CTkButton] = {}

        # State header canvas
        self._header_h = 74
        self._header_bg_tk = None
        self._brand_icon_tk = None
        self._back_normal_tk = None
        self._back_hover_tk = None
        self._back_img_id = None
        self._back_rect = (0, 0, 0, 0)
        self._back_hovered = False
        self._header_resize_after = None
        self._last_header_w = 0

        # State preview stage backdrop
        self._preview_bg_tk = None
        self._preview_resize_after = None

        self.build_ui()
        self.bind("<Destroy>", self._on_destroy, add="+")
        self.select_resolution("600x1800")

    def _on_destroy(self, event=None):
        if event is not None and event.widget is not self:
            return
        for attr in ("_header_resize_after", "_preview_resize_after"):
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

    # ── Studio Header Canvas ──────────────────────────────────────

    def build_header(self):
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

        # Tombol pill Kembali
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
            text="Buat Template Baru",
            anchor="w",
            font=("Segoe UI", 17, "bold"),
            fill=FG_TEXT,
        )

        if w >= 1040:
            rx = w - 26
            c.create_text(rx, h // 2, text="Skuy", anchor="e", font=("Segoe UI", 13, "bold"), fill=CYAN)
            skuy_w = 38
            c.create_text(rx - skuy_w, h // 2, text="Foto", anchor="e", font=("Segoe UI", 13, "bold"), fill=FG_TEXT)
            c.create_image(rx - skuy_w - 48, h // 2, image=self._brand_icon_tk)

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

    # ── Konten Utama ──────────────────────────────────────────────

    def build_content(self):
        page_content = ctk.CTkFrame(
            self,
            fg_color="transparent",
        )
        page_content.pack(
            fill="both",
            expand=True,
            padx=32,
            pady=(16, 20),
        )

        page_content.grid_columnconfigure(0, weight=1)
        page_content.grid_columnconfigure(1, weight=0)
        page_content.grid_rowconfigure(0, weight=1)

        self.build_setup_panel(page_content)
        self.build_preview_panel(page_content)

    def build_setup_panel(self, parent):
        setup_panel = ctk.CTkScrollableFrame(
            parent,
            fg_color=BG_MID,
            corner_radius=18,
            border_width=1,
            border_color=BORDER,
            scrollbar_fg_color=BG_MID,
            scrollbar_button_color=BG_SURFACE,
            scrollbar_button_hover_color=BLUE,
        )
        setup_panel.grid(
            row=0,
            column=0,
            padx=(0, 20),
            sticky="nsew",
        )
        bind_smooth_scroll(setup_panel, orientation="vertical", speed=1.0)

        # Bagian 1: Informasi Template
        ctk.CTkLabel(
            setup_panel,
            text="LANGKAH 1  •  INFORMASI TEMPLATE",
            font=("Segoe UI", 10, "bold"),
            text_color=CYAN,
        ).pack(anchor="w", padx=24, pady=(16, 4))

        name_entry = ctk.CTkEntry(
            setup_panel,
            textvariable=self.template_name_var,
            height=40,
            corner_radius=12,
            fg_color=BG_INPUT,
            border_color=BORDER,
            border_width=1,
            text_color=FG_TEXT,
            placeholder_text="Contoh: Ocean Strip 4 Foto",
            placeholder_text_color=FG_MUTED,
            font=("Segoe UI", 13),
        )
        name_entry.pack(fill="x", padx=24, pady=(0, 14))

        # Divider halus
        ctk.CTkFrame(setup_panel, height=1, fg_color=BORDER).pack(fill="x", padx=24, pady=(0, 12))

        # Bagian 2: Pilih Resolusi
        ctk.CTkLabel(
            setup_panel,
            text="LANGKAH 2  •  PILIH RESOLUSI KANVAS",
            font=("Segoe UI", 10, "bold"),
            text_color=CYAN,
        ).pack(anchor="w", padx=24, pady=(0, 2))

        ctk.CTkLabel(
            setup_panel,
            text="Ukuran asli menentukan hasil cetak/render. Editor menyesuaikan otomatis.",
            font=("Segoe UI", 11),
            text_color=FG_MUTED,
            wraplength=660,
            justify="left",
        ).pack(anchor="w", padx=24, pady=(0, 8))

        resolution_grid = ctk.CTkFrame(setup_panel, fg_color="transparent")
        resolution_grid.pack(fill="x", padx=18, pady=(0, 8))

        for column in range(2):
            resolution_grid.grid_columnconfigure(column, weight=1)

        presets = [
            {
                "value": "600x1800",
                "title": "Photo Strip",
                "resolution": "600 × 1800 px",
                "description": "Cocok untuk 4 foto vertikal",
            },
            {
                "value": "600x1500",
                "title": "Short Strip",
                "resolution": "600 × 1500 px",
                "description": "Cocok untuk 3 foto vertikal",
            },
            {
                "value": "1200x1800",
                "title": "Grid Portrait",
                "resolution": "1200 × 1800 px",
                "description": "Cocok untuk grid 4 sampai 6 foto",
            },
            {
                "value": "1080x1080",
                "title": "Square",
                "resolution": "1080 × 1080 px",
                "description": "Cocok untuk layout persegi",
            },
            {
                "value": "1920x1080",
                "title": "Landscape",
                "resolution": "1920 × 1080 px",
                "description": "Cocok untuk hasil digital lebar",
            },
            {
                "value": "custom",
                "title": "Custom",
                "resolution": "Ukuran sendiri",
                "description": "Masukkan lebar dan tinggi manual",
            },
        ]

        for index, preset in enumerate(presets):
            self.create_resolution_card(
                resolution_grid,
                preset=preset,
                row=index // 2,
                column=index % 2,
            )

        self.custom_size_frame = ctk.CTkFrame(
            setup_panel,
            fg_color=BG_CARD,
            corner_radius=14,
            border_width=1,
            border_color=BORDER_GLOW,
        )
        self.build_custom_size_inputs()

        # Bagian 3: Pilih Metode Desain
        ctk.CTkFrame(setup_panel, height=1, fg_color=BORDER).pack(fill="x", padx=24, pady=(6, 12))

        ctk.CTkLabel(
            setup_panel,
            text="Pilih cara membuat desain template:",
            font=("Segoe UI", 12, "bold"),
            text_color=FG_SOFT,
        ).pack(anchor="w", padx=24, pady=(0, 8))

        action_row = ctk.CTkFrame(setup_panel, fg_color="transparent")
        action_row.pack(fill="x", padx=24, pady=(0, 16))
        action_row.grid_columnconfigure(0, weight=1)
        action_row.grid_columnconfigure(1, weight=1)

        self.paint_button = ctk.CTkButton(
            action_row,
            text="🎨  Gambar Template (Paint)  →",
            height=46,
            corner_radius=12,
            fg_color=BLUE,
            hover_color=BLUE_HOVER,
            text_color=FG_TEXT,
            font=("Segoe UI", 13, "bold"),
            command=lambda: self.continue_to_editor("paint"),
        )
        self.paint_button.grid(row=0, column=0, padx=(0, 8), sticky="ew")

        self.upload_button = ctk.CTkButton(
            action_row,
            text="⬆  Upload Gambar  →",
            height=46,
            corner_radius=12,
            fg_color=BG_SURFACE,
            hover_color=BG_SURFACE_HOVER,
            border_width=1,
            border_color=BORDER_GLOW,
            text_color=FG_TEXT,
            font=("Segoe UI", 13, "bold"),
            command=lambda: self.continue_to_editor("upload"),
        )
        self.upload_button.grid(row=0, column=1, padx=(8, 0), sticky="ew")

    def create_resolution_card(self, parent, preset, row, column):
        value = preset["value"]
        card = ctk.CTkFrame(
            parent,
            fg_color=BG_CARD,
            corner_radius=12,
            border_width=1,
            border_color=BORDER,
            cursor="hand2",
        )
        card.grid(row=row, column=column, padx=6, pady=5, sticky="nsew")

        top_row = ctk.CTkFrame(card, fg_color="transparent")
        top_row.pack(fill="x", padx=14, pady=(11, 3))

        title_lbl = ctk.CTkLabel(
            top_row,
            text=preset["title"],
            font=("Segoe UI", 13, "bold"),
            text_color=FG_TEXT,
            anchor="w",
        )
        title_lbl.pack(side="left")

        res_badge = ctk.CTkLabel(
            top_row,
            text=preset["resolution"],
            font=("Segoe UI", 10, "bold"),
            text_color=BLUE_LIGHT,
            fg_color=BG_INPUT,
            corner_radius=7,
            padx=8,
            pady=2,
        )
        res_badge.pack(side="right")

        desc_lbl = ctk.CTkLabel(
            card,
            text=preset["description"],
            font=("Segoe UI", 11),
            text_color=FG_MUTED,
            anchor="w",
            justify="left",
        )
        desc_lbl.pack(fill="x", padx=14, pady=(0, 11))

        def _on_click(_event=None, selected=value):
            self.select_resolution(selected)

        def _on_enter(_event=None, selected=value):
            if self.resolution_var.get() != selected:
                card.configure(fg_color=BG_SURFACE, border_color=BORDER_GLOW)

        def _on_leave(_event=None, selected=value):
            if self.resolution_var.get() != selected:
                card.configure(fg_color=BG_CARD, border_color=BORDER)

        for widget in (card, top_row, title_lbl, res_badge, desc_lbl):
            widget.bind("<Button-1>", _on_click)
            widget.bind("<Enter>", _on_enter)
            widget.bind("<Leave>", _on_leave)
            try:
                widget.configure(cursor="hand2")
            except Exception:
                pass

        self.resolution_cards[value] = {
            "card": card,
            "title": title_lbl,
            "badge": res_badge,
            "desc": desc_lbl,
        }

    def build_custom_size_inputs(self):
        ctk.CTkLabel(
            self.custom_size_frame,
            text="Ukuran Custom (300 – 5000 px)",
            font=("Segoe UI", 13, "bold"),
            text_color=CYAN,
        ).pack(anchor="w", padx=18, pady=(14, 10))

        input_row = ctk.CTkFrame(self.custom_size_frame, fg_color="transparent")
        input_row.pack(fill="x", padx=18, pady=(0, 16))
        input_row.grid_columnconfigure(0, weight=1)
        input_row.grid_columnconfigure(1, weight=0)
        input_row.grid_columnconfigure(2, weight=1)

        self.width_entry = ctk.CTkEntry(
            input_row,
            textvariable=self.custom_width_var,
            placeholder_text="Lebar (px)",
            height=40,
            corner_radius=10,
            justify="center",
            fg_color=BG_INPUT,
            border_color=BORDER,
            text_color=FG_TEXT,
            font=("Segoe UI", 13, "bold"),
        )
        self.width_entry.grid(row=0, column=0, sticky="ew")

        ctk.CTkLabel(
            input_row,
            text="×",
            font=("Segoe UI", 18, "bold"),
            text_color=FG_MUTED,
        ).grid(row=0, column=1, padx=12)

        self.height_entry = ctk.CTkEntry(
            input_row,
            textvariable=self.custom_height_var,
            placeholder_text="Tinggi (px)",
            height=40,
            corner_radius=10,
            justify="center",
            fg_color=BG_INPUT,
            border_color=BORDER,
            text_color=FG_TEXT,
            font=("Segoe UI", 13, "bold"),
        )
        self.height_entry.grid(row=0, column=2, sticky="ew")

        for entry in (self.width_entry, self.height_entry):
            entry.bind("<KeyRelease>", self.on_custom_size_changed)
            entry.bind("<FocusOut>", self.on_custom_size_changed)

    def on_custom_size_changed(self, _event=None):
        if self.resolution_var.get() != "custom":
            return
        width_text = self.custom_width_var.get().strip()
        height_text = self.custom_height_var.get().strip()
        if not width_text.isdigit() or not height_text.isdigit():
            return
        if int(width_text) <= 0 or int(height_text) <= 0:
            return
        self.update_preview()

    def build_preview_panel(self, parent):
        preview_panel = ctk.CTkFrame(
            parent,
            width=360,
            fg_color=BG_MID,
            corner_radius=18,
            border_width=1,
            border_color=BORDER,
        )
        preview_panel.grid(row=0, column=1, sticky="ns")
        preview_panel.grid_propagate(False)

        ctk.CTkLabel(
            preview_panel,
            text="PREVIEW UKURAN",
            font=("Segoe UI", 10, "bold"),
            text_color=CYAN,
        ).pack(pady=(24, 2))

        self.preview_title = ctk.CTkLabel(
            preview_panel,
            text="Photo Strip",
            font=("Segoe UI", 21, "bold"),
            text_color=FG_TEXT,
        )
        self.preview_title.pack()

        badge_row = ctk.CTkFrame(preview_panel, fg_color="transparent")
        badge_row.pack(pady=(6, 16))

        self.preview_resolution = ctk.CTkLabel(
            badge_row,
            text="600 × 1800 px",
            font=("Segoe UI", 12, "bold"),
            text_color=BLUE_LIGHT,
            fg_color=BG_CARD,
            corner_radius=10,
            padx=12,
            pady=4,
        )
        self.preview_resolution.pack(side="left", padx=4)

        self.preview_ratio_label = ctk.CTkLabel(
            badge_row,
            text="Rasio 1 : 3",
            font=("Segoe UI", 11, "bold"),
            text_color=FG_SOFT,
            fg_color=BG_SURFACE,
            corner_radius=10,
            padx=10,
            pady=4,
        )
        self.preview_ratio_label.pack(side="left", padx=4)

        preview_area = ctk.CTkFrame(
            preview_panel,
            fg_color=BG_DARK,
            corner_radius=14,
            border_width=1,
            border_color=BORDER,
        )
        preview_area.pack(
            fill="both",
            expand=True,
            padx=22,
            pady=(0, 16),
        )

        self.preview_canvas = tk.Canvas(
            preview_area,
            width=284,
            height=400,
            bg=BG_DARK,
            highlightthickness=0,
            bd=0,
        )
        self.preview_canvas.pack(fill="both", expand=True, padx=4, pady=4)
        self.preview_canvas.bind("<Configure>", self._on_preview_resize)

        self.preview_information = ctk.CTkLabel(
            preview_panel,
            text=(
                "Ukuran asli digunakan saat template disimpan, "
                "dirender, dan dicetak."
            ),
            font=("Segoe UI", 11),
            text_color=FG_MUTED,
            wraplength=290,
            justify="center",
        )
        self.preview_information.pack(padx=24, pady=(0, 22))

    def _on_preview_resize(self, _event=None):
        if self._preview_resize_after is not None:
            try:
                self.after_cancel(self._preview_resize_after)
            except tk.TclError:
                pass
        self._preview_resize_after = self.after(60, self.update_preview)

    def select_resolution(self, value):
        self.resolution_var.set(value)

        for card_value, refs in self.resolution_cards.items():
            card = refs["card"]
            badge = refs["badge"]
            desc = refs["desc"]
            if card_value == value:
                card.configure(
                    border_color=BORDER_GLOW,
                    border_width=2,
                    fg_color=BG_SURFACE,
                )
                badge.configure(fg_color=BLUE, text_color=FG_TEXT)
                desc.configure(text_color=FG_SOFT)
            else:
                card.configure(
                    border_color=BORDER,
                    border_width=1,
                    fg_color=BG_CARD,
                )
                badge.configure(fg_color=BG_INPUT, text_color=BLUE_LIGHT)
                desc.configure(text_color=FG_MUTED)

        if value == "custom":
            self.custom_size_frame.pack(fill="x", padx=28, pady=(0, 10))
        else:
            self.custom_size_frame.pack_forget()

        self.update_preview()

    def get_selected_size(self):
        selected = self.resolution_var.get()
        if selected == "custom":
            try:
                width = int(self.custom_width_var.get())
                height = int(self.custom_height_var.get())
                return width, height
            except ValueError:
                return None

        width_text, height_text = selected.split("x")
        return int(width_text), int(height_text)

    def update_preview(self):
        self._preview_resize_after = None
        selected_size = self.get_selected_size()
        if selected_size is None:
            return

        width, height = selected_size
        if width <= 0 or height <= 0:
            return

        title_mapping = {
            "600x1800": "Photo Strip",
            "600x1500": "Short Strip",
            "1200x1800": "Grid Portrait",
            "1080x1080": "Square",
            "1920x1080": "Landscape",
            "custom": "Custom",
        }

        self.preview_title.configure(
            text=title_mapping.get(self.resolution_var.get(), "Template")
        )
        self.preview_resolution.configure(text=f"{width} × {height} px")

        g = math.gcd(width, height)
        rw, rh = width // g, height // g
        if rw > 20 or rh > 20:
            ratio_text = f"Rasio {width / height:.2f} : 1"
        else:
            ratio_text = f"Rasio {rw} : {rh}"
        self.preview_ratio_label.configure(text=ratio_text)

        try:
            canvas_width = max(self.preview_canvas.winfo_width(), 284)
            canvas_height = max(self.preview_canvas.winfo_height(), 380)
        except tk.TclError:
            return

        self.preview_canvas.delete("all")

        backdrop = render_showcase_backdrop(canvas_width, canvas_height)
        self._preview_bg_tk = ImageTk.PhotoImage(backdrop, master=self.preview_canvas)
        self.preview_canvas.create_image(0, 0, anchor="nw", image=self._preview_bg_tk)

        available_width = max(canvas_width - 72, 60)
        available_height = max(canvas_height - 72, 60)
        scale = min(available_width / width, available_height / height)

        preview_width = max(24, width * scale)
        preview_height = max(24, height * scale)

        left = (canvas_width - preview_width) / 2
        top = (canvas_height - preview_height) / 2
        right = left + preview_width
        bottom = top + preview_height

        # Bayangan lembut kertas template
        self.preview_canvas.create_rectangle(
            left + 6,
            top + 8,
            right + 6,
            bottom + 8,
            fill="#040812",
            outline="",
        )

        # Kertas kanvas preview
        self.preview_canvas.create_rectangle(
            left,
            top,
            right,
            bottom,
            fill="#f8fafc",
            outline=CYAN,
            width=2,
        )

        self.preview_canvas.create_text(
            canvas_width / 2,
            canvas_height / 2,
            text=f"{width}\n×\n{height}\npx",
            fill=BG_MID,
            font=("Segoe UI", 13, "bold"),
            justify="center",
        )

    def continue_to_editor(self, editor_mode="upload"):
        template_name = self.template_name_var.get().strip()

        if not template_name:
            messagebox.showwarning(
                "Nama template kosong",
                "Masukkan nama template terlebih dahulu.",
            )
            return

        selected_size = self.get_selected_size()
        if selected_size is None:
            messagebox.showwarning(
                "Ukuran tidak valid",
                "Lebar dan tinggi harus berupa angka.",
            )
            return

        width, height = selected_size

        if width < 300 or height < 300:
            messagebox.showwarning(
                "Resolusi terlalu kecil",
                "Lebar dan tinggi minimal 300 piksel.",
            )
            return

        if width > 5000 or height > 5000:
            messagebox.showwarning(
                "Resolusi terlalu besar",
                "Lebar dan tinggi maksimal 5000 piksel.",
            )
            return

        setup_data = {
            "name": template_name,
            "width": width,
            "height": height,
            "resolution": f"{width}x{height}",
            "editor_mode": editor_mode,
        }

        if self.on_continue:
            self.on_continue(setup_data)
        else:
            messagebox.showinfo(
                "Konfigurasi template",
                f"Nama: {template_name}\n"
                f"Ukuran: {width} × {height} px\n\n"
                "Halaman editor akan dibuat berikutnya.",
            )

    def go_back(self):
        if self.on_back:
            self.on_back()
