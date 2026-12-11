import json
import os
import re
import shutil
import tkinter as tk
from tkinter import messagebox

import customtkinter as ctk
from PIL import Image, ImageTk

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
    ORANGE,
    bind_smooth_scroll,
    render_pill_button_image,
    render_wave_strip,
)


class TemplateSlotEditorPage(ctk.CTkFrame):
    """Halaman langkah 3 Template Studio: mengatur posisi & ukuran kotak slot foto."""

    def __init__(
        self,
        parent,
        editor_data,
        on_back=None,
        on_saved=None,
    ):
        super().__init__(
            parent,
            fg_color=BG_DARK,
            corner_radius=0,
        )

        self.editor_data = editor_data
        self.on_back = on_back
        self.on_saved = on_saved

        self.output_width = int(editor_data["width"])
        self.output_height = int(editor_data["height"])
        self.background_path = editor_data["cropped_image_path"]

        self.background_image = None
        self.background_tk_image = None
        self._cached_bg_size: tuple[int, int] | None = None
        self._bg_item_id: int | None = None
        self._resize_after = None

        self.canvas_scale = 1.0
        self.canvas_origin_x = 0.0
        self.canvas_origin_y = 0.0

        self.slots: list[dict] = []
        self.selected_slot_id: str | None = None
        self.next_slot_number = 1

        self.drag_start_x = 0
        self.drag_start_y = 0
        self.drag_slot_start_x = 0
        self.drag_slot_start_y = 0

        self.slot_width_var = ctk.StringVar(value="300")
        self.slot_height_var = ctk.StringVar(value="300")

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
        self.bind("<Destroy>", self._on_destroy, add="+")
        self.load_background()

    def _on_destroy(self, event=None):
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

        self._back_normal_tk = ImageTk.PhotoImage(
            render_pill_button_image(118, 36, hovered=False),
            master=self,
        )
        self._back_hover_tk = ImageTk.PhotoImage(
            render_pill_button_image(118, 36, hovered=True),
            master=self,
        )

        self.save_button = ctk.CTkButton(
            self.header_canvas,
            text="💾  Simpan Template",
            width=184,
            height=38,
            corner_radius=12,
            fg_color=GREEN,
            hover_color=GREEN_HOVER,
            text_color=FG_DARK,
            font=("Segoe UI", 12, "bold"),
            command=self.save_template,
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
            text="Atur Slot Foto",
            anchor="w",
            font=("Segoe UI", 16, "bold"),
            fill=FG_TEXT,
        )

        c.create_window(w - 22, h // 2, window=self.save_button, anchor="e")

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
        content = ctk.CTkFrame(self, fg_color="transparent")
        content.pack(fill="both", expand=True, padx=28, pady=(16, 20))

        content.grid_columnconfigure(0, weight=0, minsize=336)
        content.grid_columnconfigure(1, weight=1)
        content.grid_rowconfigure(0, weight=1)

        self.build_control_panel(content)
        self.build_canvas_panel(content)

    def build_control_panel(self, parent):
        self.control_panel = ctk.CTkScrollableFrame(
            parent,
            width=322,
            fg_color=BG_MID,
            corner_radius=18,
            border_width=1,
            border_color=BORDER,
            scrollbar_fg_color=BG_MID,
            scrollbar_button_color=BG_SURFACE,
            scrollbar_button_hover_color=BLUE,
        )
        self.control_panel.grid(row=0, column=0, padx=(0, 18), sticky="nsew")
        bind_smooth_scroll(self.control_panel, orientation="vertical", speed=1.0)

        # Kartu ringkasan template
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
            text=self.editor_data.get("name", "Template Baru"),
            font=("Segoe UI", 14, "bold"),
            text_color=FG_TEXT,
        ).pack(anchor="w", padx=14, pady=(12, 2))

        meta_row = ctk.CTkFrame(info_card, fg_color="transparent")
        meta_row.pack(fill="x", padx=14, pady=(2, 12))

        ctk.CTkLabel(
            meta_row,
            text=f"{self.output_width} × {self.output_height} px",
            font=("Segoe UI", 11, "bold"),
            text_color=BLUE_LIGHT,
            fg_color=BG_INPUT,
            corner_radius=7,
            padx=8,
            pady=2,
        ).pack(side="left")

        self.slot_count_label = ctk.CTkLabel(
            meta_row,
            text="Jumlah slot: 0",
            font=("Segoe UI", 11, "bold"),
            text_color=CYAN,
        )
        self.slot_count_label.pack(side="right")

        # Kartu Tambah Slot Baru
        add_card = ctk.CTkFrame(
            self.control_panel,
            fg_color=BG_CARD,
            corner_radius=14,
            border_width=1,
            border_color=BORDER,
        )
        add_card.pack(fill="x", padx=14, pady=(0, 12))

        ctk.CTkLabel(
            add_card,
            text="TAMBAH KOTAK FOTO",
            font=("Segoe UI", 10, "bold"),
            text_color=CYAN,
        ).pack(anchor="w", padx=14, pady=(12, 2))

        ctk.CTkLabel(
            add_card,
            text="Tentukan ukuran awal slot foto (piksel)",
            font=("Segoe UI", 11),
            text_color=FG_MUTED,
        ).pack(anchor="w", padx=14, pady=(0, 10))

        size_row = ctk.CTkFrame(add_card, fg_color="transparent")
        size_row.pack(fill="x", padx=14, pady=(0, 10))
        size_row.grid_columnconfigure(0, weight=1)
        size_row.grid_columnconfigure(1, weight=0)
        size_row.grid_columnconfigure(2, weight=1)

        self.slot_width_entry = ctk.CTkEntry(
            size_row,
            textvariable=self.slot_width_var,
            placeholder_text="Lebar",
            justify="center",
            height=38,
            corner_radius=10,
            fg_color=BG_INPUT,
            border_color=BORDER,
            text_color=FG_TEXT,
            font=("Segoe UI", 12, "bold"),
        )
        self.slot_width_entry.grid(row=0, column=0, sticky="ew")

        ctk.CTkLabel(
            size_row,
            text="×",
            font=("Segoe UI", 16, "bold"),
            text_color=FG_MUTED,
        ).grid(row=0, column=1, padx=8)

        self.slot_height_entry = ctk.CTkEntry(
            size_row,
            textvariable=self.slot_height_var,
            placeholder_text="Tinggi",
            justify="center",
            height=38,
            corner_radius=10,
            fg_color=BG_INPUT,
            border_color=BORDER,
            text_color=FG_TEXT,
            font=("Segoe UI", 12, "bold"),
        )
        self.slot_height_entry.grid(row=0, column=2, sticky="ew")

        add_slot_button = ctk.CTkButton(
            add_card,
            text="+  Tambah Slot Foto",
            height=42,
            corner_radius=11,
            fg_color=BLUE,
            hover_color=BLUE_HOVER,
            text_color=FG_TEXT,
            font=("Segoe UI", 12, "bold"),
            command=self.add_slot,
        )
        add_slot_button.pack(fill="x", padx=14, pady=(0, 14))

        # Kartu Slot Terpilih
        self.selected_card = ctk.CTkFrame(
            self.control_panel,
            fg_color=BG_CARD,
            corner_radius=14,
            border_width=1,
            border_color=BORDER,
        )
        self.selected_card.pack(fill="x", padx=14, pady=(0, 12))

        ctk.CTkLabel(
            self.selected_card,
            text="SLOT TERPILIH",
            font=("Segoe UI", 10, "bold"),
            text_color=CYAN,
        ).pack(anchor="w", padx=14, pady=(12, 4))

        self.selected_slot_label = ctk.CTkLabel(
            self.selected_card,
            text="Belum ada slot yang dipilih.\nKlik kotak slot di kanvas untuk mengedit.",
            font=("Segoe UI", 11),
            text_color=FG_MUTED,
            wraplength=260,
            justify="left",
        )
        self.selected_slot_label.pack(anchor="w", padx=14, pady=(0, 10))

        selected_size_row = ctk.CTkFrame(self.selected_card, fg_color="transparent")
        selected_size_row.pack(fill="x", padx=14, pady=(0, 10))
        selected_size_row.grid_columnconfigure(0, weight=1)
        selected_size_row.grid_columnconfigure(1, weight=0)
        selected_size_row.grid_columnconfigure(2, weight=1)

        self.selected_width_entry = ctk.CTkEntry(
            selected_size_row,
            placeholder_text="Lebar",
            justify="center",
            height=36,
            corner_radius=10,
            fg_color=BG_INPUT,
            border_color=BORDER,
            text_color=FG_TEXT,
            font=("Segoe UI", 12, "bold"),
        )
        self.selected_width_entry.grid(row=0, column=0, sticky="ew")

        ctk.CTkLabel(
            selected_size_row,
            text="×",
            font=("Segoe UI", 15, "bold"),
            text_color=FG_MUTED,
        ).grid(row=0, column=1, padx=8)

        self.selected_height_entry = ctk.CTkEntry(
            selected_size_row,
            placeholder_text="Tinggi",
            justify="center",
            height=36,
            corner_radius=10,
            fg_color=BG_INPUT,
            border_color=BORDER,
            text_color=FG_TEXT,
            font=("Segoe UI", 12, "bold"),
        )
        self.selected_height_entry.grid(row=0, column=2, sticky="ew")

        update_size_button = ctk.CTkButton(
            self.selected_card,
            text="Terapkan Ukuran",
            height=36,
            corner_radius=10,
            fg_color=BG_SURFACE,
            hover_color=BG_SURFACE_HOVER,
            border_width=1,
            border_color=BORDER,
            text_color=FG_TEXT,
            font=("Segoe UI", 12, "bold"),
            command=self.update_selected_slot_size,
        )
        update_size_button.pack(fill="x", padx=14, pady=(0, 8))

        delete_slot_button = ctk.CTkButton(
            self.selected_card,
            text="🗑️  Hapus Slot Terpilih",
            height=36,
            corner_radius=10,
            fg_color="#381427",
            hover_color=ACCENT,
            border_width=1,
            border_color="#6b1d3d",
            text_color="#fecdd3",
            font=("Segoe UI", 12, "bold"),
            command=self.delete_selected_slot,
        )
        delete_slot_button.pack(fill="x", padx=14, pady=(0, 14))

        # Panduan singkat
        tips_card = ctk.CTkFrame(
            self.control_panel,
            fg_color=BG_INPUT,
            corner_radius=12,
            border_width=1,
            border_color=BORDER,
        )
        tips_card.pack(fill="x", padx=14, pady=(0, 16))

        ctk.CTkLabel(
            tips_card,
            text=(
                "Panduan cepat:\n"
                "1. Klik '+ Tambah Slot Foto' untuk menambah kotak.\n"
                "2. Klik & seret kotak slot langsung di kanvas.\n"
                "3. Ubah ukuran slot terpilih lewat panel kiri.\n"
                "4. Klik 'Simpan Template' di pojok kanan atas."
            ),
            font=("Segoe UI", 11),
            text_color=FG_MUTED,
            wraplength=264,
            justify="left",
        ).pack(anchor="w", padx=14, pady=12)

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
            text="PREVIEW & POSISI SLOT FOTO",
            font=("Segoe UI", 11, "bold"),
            text_color=CYAN,
        ).pack(side="left")

        ctk.CTkLabel(
            header_row,
            text="Klik & seret kotak slot untuk mengatur posisinya",
            font=("Segoe UI", 11),
            text_color=FG_SOFT,
        ).pack(side="right")

        stage_frame = ctk.CTkFrame(
            canvas_panel,
            fg_color="#050a14",
            corner_radius=14,
            border_width=1,
            border_color=BORDER,
        )
        stage_frame.pack(fill="both", expand=True, padx=20, pady=(0, 20))

        self.canvas = tk.Canvas(
            stage_frame,
            bg="#050a14",
            highlightthickness=0,
            bd=0,
        )
        self.canvas.pack(fill="both", expand=True, padx=4, pady=4)

        self.canvas.bind("<Configure>", self.on_canvas_resize)
        self.canvas.bind("<ButtonPress-1>", self.on_canvas_press)
        self.canvas.bind("<B1-Motion>", self.on_canvas_drag)
        self.canvas.bind("<ButtonRelease-1>", self.on_canvas_release)

    # ── Render Kanvas & Slot (Cached Background Anti-Lag) ─────────

    def load_background(self):
        if not os.path.exists(self.background_path):
            messagebox.showerror(
                "Gambar tidak ditemukan",
                f"File desain template tidak ditemukan:\n{self.background_path}",
            )
            return

        try:
            self.background_image = Image.open(self.background_path).convert("RGBA")
            self._cached_bg_size = None
            self.after(60, self.redraw_canvas)
        except Exception as error:
            messagebox.showerror("Gambar gagal dibuka", str(error))

    def on_canvas_resize(self, _event=None):
        if self._resize_after is not None:
            try:
                self.after_cancel(self._resize_after)
            except tk.TclError:
                pass
        self._resize_after = self.after(90, self.redraw_canvas)

    def calculate_canvas_transform(self):
        canvas_width = max(self.canvas.winfo_width(), 2)
        canvas_height = max(self.canvas.winfo_height(), 2)
        available_width = max(canvas_width - 40, 1)
        available_height = max(canvas_height - 40, 1)

        self.canvas_scale = min(
            available_width / self.output_width,
            available_height / self.output_height,
        )

        display_width = max(1, int(round(self.output_width * self.canvas_scale)))
        display_height = max(1, int(round(self.output_height * self.canvas_scale)))
        self.canvas_origin_x = (canvas_width - display_width) / 2.0
        self.canvas_origin_y = (canvas_height - display_height) / 2.0
        return display_width, display_height

    def redraw_canvas(self, slots_only: bool = False):
        self._resize_after = None
        if self.background_image is None:
            return
        try:
            if not self.canvas.winfo_exists():
                return
        except tk.TclError:
            return

        display_width, display_height = self.calculate_canvas_transform()
        target_size = (display_width, display_height)

        if not slots_only or self._cached_bg_size != target_size or self._bg_item_id is None:
            resized_background = self.background_image.resize(
                target_size,
                Image.Resampling.BILINEAR,
            )
            self.background_tk_image = ImageTk.PhotoImage(
                resized_background,
                master=self.canvas,
            )
            self._cached_bg_size = target_size
            self.canvas.delete("all")
            self.canvas.create_rectangle(
                self.canvas_origin_x - 2,
                self.canvas_origin_y - 2,
                self.canvas_origin_x + display_width + 2,
                self.canvas_origin_y + display_height + 2,
                outline=BORDER,
                width=2,
                tags="paper_border",
            )
            self._bg_item_id = self.canvas.create_image(
                self.canvas_origin_x,
                self.canvas_origin_y,
                image=self.background_tk_image,
                anchor="nw",
                tags="background",
            )
        else:
            self.canvas.delete("slot")

        for slot in self.slots:
            self.draw_slot(slot)

    def draw_slot(self, slot):
        left = self.canvas_origin_x + slot["x"] * self.canvas_scale
        top = self.canvas_origin_y + slot["y"] * self.canvas_scale
        right = left + slot["width"] * self.canvas_scale
        bottom = top + slot["height"] * self.canvas_scale

        is_selected = slot["id"] == self.selected_slot_id
        fill_color = BLUE if is_selected else CYAN
        outline_color = ORANGE if is_selected else CYAN
        outline_width = 3 if is_selected else 2

        self.canvas.create_rectangle(
            left,
            top,
            right,
            bottom,
            fill=fill_color,
            stipple="gray50",
            outline=outline_color,
            width=outline_width,
            tags=("slot", slot["id"]),
        )

        cx = (left + right) / 2.0
        cy = (top + bottom) / 2.0
        self.canvas.create_text(
            cx,
            cy - 8,
            text=f"FOTO {slot['order']}",
            fill=FG_TEXT,
            font=("Segoe UI", 12, "bold"),
            tags=("slot", slot["id"]),
        )
        self.canvas.create_text(
            cx,
            cy + 10,
            text=f"{slot['width']}×{slot['height']}",
            fill=FG_SOFT,
            font=("Segoe UI", 9, "bold"),
            tags=("slot", slot["id"]),
        )

    # ── Manajemen Slot ────────────────────────────────────────────

    def add_slot(self):
        try:
            slot_width = int(self.slot_width_var.get())
            slot_height = int(self.slot_height_var.get())
        except ValueError:
            messagebox.showwarning(
                "Ukuran tidak valid",
                "Lebar dan tinggi slot harus berupa angka.",
            )
            return

        if slot_width < 50 or slot_height < 50:
            messagebox.showwarning(
                "Slot terlalu kecil",
                "Ukuran slot minimal 50 × 50 piksel.",
            )
            return

        if slot_width > self.output_width or slot_height > self.output_height:
            messagebox.showwarning(
                "Slot terlalu besar",
                "Ukuran slot tidak boleh melebihi kanvas.",
            )
            return

        slot_id = f"slot_{self.next_slot_number}"
        slot = {
            "id": slot_id,
            "order": self.next_slot_number,
            "x": (self.output_width - slot_width) // 2,
            "y": (self.output_height - slot_height) // 2,
            "width": slot_width,
            "height": slot_height,
        }

        self.slots.append(slot)
        self.next_slot_number += 1

        self.select_slot(slot_id)
        self.update_slot_count()
        self.redraw_canvas(slots_only=True)

    def find_slot(self, slot_id):
        for slot in self.slots:
            if slot["id"] == slot_id:
                return slot
        return None

    def select_slot(self, slot_id):
        slot = self.find_slot(slot_id)
        if slot is None:
            return

        self.selected_slot_id = slot_id
        self.selected_card.configure(border_color=BORDER_GLOW)
        self.selected_slot_label.configure(
            text=(
                f"Foto {slot['order']}\n"
                f"Posisi: {slot['x']}, {slot['y']} px\n"
                f"Ukuran: {slot['width']} × {slot['height']} px"
            ),
            text_color=FG_TEXT,
        )

        self.selected_width_entry.delete(0, "end")
        self.selected_width_entry.insert(0, str(slot["width"]))

        self.selected_height_entry.delete(0, "end")
        self.selected_height_entry.insert(0, str(slot["height"]))

        self.redraw_canvas(slots_only=True)

    def canvas_to_template_position(self, canvas_x, canvas_y):
        template_x = (canvas_x - self.canvas_origin_x) / max(self.canvas_scale, 1e-6)
        template_y = (canvas_y - self.canvas_origin_y) / max(self.canvas_scale, 1e-6)
        return template_x, template_y

    def get_slot_at_position(self, canvas_x, canvas_y):
        template_x, template_y = self.canvas_to_template_position(canvas_x, canvas_y)
        for slot in reversed(self.slots):
            if (
                slot["x"] <= template_x <= slot["x"] + slot["width"]
                and slot["y"] <= template_y <= slot["y"] + slot["height"]
            ):
                return slot
        return None

    def on_canvas_press(self, event):
        slot = self.get_slot_at_position(event.x, event.y)
        if slot is None:
            self.selected_slot_id = None
            self.selected_card.configure(border_color=BORDER)
            self.selected_slot_label.configure(
                text="Belum ada slot yang dipilih.\nKlik kotak slot di kanvas untuk mengedit.",
                text_color=FG_MUTED,
            )
            self.redraw_canvas(slots_only=True)
            return

        self.select_slot(slot["id"])
        self.drag_start_x = event.x
        self.drag_start_y = event.y
        self.drag_slot_start_x = slot["x"]
        self.drag_slot_start_y = slot["y"]

    def on_canvas_drag(self, event):
        if self.selected_slot_id is None:
            return
        slot = self.find_slot(self.selected_slot_id)
        if slot is None:
            return

        delta_template_x = (event.x - self.drag_start_x) / max(self.canvas_scale, 1e-6)
        delta_template_y = (event.y - self.drag_start_y) / max(self.canvas_scale, 1e-6)

        new_x = int(self.drag_slot_start_x + delta_template_x)
        new_y = int(self.drag_slot_start_y + delta_template_y)

        max_x = self.output_width - slot["width"]
        max_y = self.output_height - slot["height"]

        slot["x"] = max(0, min(new_x, max_x))
        slot["y"] = max(0, min(new_y, max_y))

        self.selected_slot_label.configure(
            text=(
                f"Foto {slot['order']}\n"
                f"Posisi: {slot['x']}, {slot['y']} px\n"
                f"Ukuran: {slot['width']} × {slot['height']} px"
            )
        )
        self.redraw_canvas(slots_only=True)

    def on_canvas_release(self, _event):
        if self.selected_slot_id is not None:
            self.select_slot(self.selected_slot_id)

    def update_selected_slot_size(self):
        if self.selected_slot_id is None:
            messagebox.showwarning(
                "Belum ada slot terpilih",
                "Klik salah satu slot terlebih dahulu.",
            )
            return

        slot = self.find_slot(self.selected_slot_id)
        if slot is None:
            return

        try:
            new_width = int(self.selected_width_entry.get())
            new_height = int(self.selected_height_entry.get())
        except ValueError:
            messagebox.showwarning(
                "Ukuran tidak valid",
                "Lebar dan tinggi harus berupa angka.",
            )
            return

        if new_width < 50 or new_height < 50:
            messagebox.showwarning(
                "Slot terlalu kecil",
                "Ukuran slot minimal 50 × 50 piksel.",
            )
            return

        if new_width > self.output_width or new_height > self.output_height:
            messagebox.showwarning(
                "Slot terlalu besar",
                "Ukuran slot tidak boleh melebihi kanvas.",
            )
            return

        slot["width"] = new_width
        slot["height"] = new_height
        slot["x"] = min(slot["x"], self.output_width - new_width)
        slot["y"] = min(slot["y"], self.output_height - new_height)
        self.select_slot(slot["id"])

    def delete_selected_slot(self):
        if self.selected_slot_id is None:
            messagebox.showwarning(
                "Belum ada slot terpilih",
                "Klik slot yang ingin dihapus.",
            )
            return

        self.slots = [s for s in self.slots if s["id"] != self.selected_slot_id]
        self.reorder_slots()
        self.selected_slot_id = None
        self.selected_card.configure(border_color=BORDER)
        self.selected_slot_label.configure(
            text="Belum ada slot yang dipilih.\nKlik kotak slot di kanvas untuk mengedit.",
            text_color=FG_MUTED,
        )
        self.update_slot_count()
        self.redraw_canvas(slots_only=True)

    def reorder_slots(self):
        for index, slot in enumerate(self.slots, start=1):
            slot["order"] = index
            slot["id"] = f"slot_{index}"
        self.next_slot_number = len(self.slots) + 1

    def update_slot_count(self):
        self.slot_count_label.configure(text=f"Jumlah slot: {len(self.slots)}")

    # ── Simpan Template ───────────────────────────────────────────

    def make_folder_name(self, template_name):
        folder_name = re.sub(r"[^a-z0-9]+", "-", template_name.strip().lower()).strip("-")
        return folder_name or "template-baru"

    def save_template(self):
        if not self.slots:
            messagebox.showwarning(
                "Slot masih kosong",
                "Tambahkan minimal satu slot foto.",
            )
            return

        template_name = self.editor_data["name"].strip()
        project_directory = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        templates_directory = os.path.join(project_directory, "assets", "templates")
        os.makedirs(templates_directory, exist_ok=True)

        base_folder_name = self.make_folder_name(template_name)
        folder_name = base_folder_name
        duplicate_number = 2
        template_directory = os.path.join(templates_directory, folder_name)

        while os.path.exists(template_directory):
            folder_name = f"{base_folder_name}-{duplicate_number}"
            duplicate_number += 1
            template_directory = os.path.join(templates_directory, folder_name)

        try:
            os.makedirs(template_directory, exist_ok=False)

            overlay_path = os.path.join(template_directory, "overlay.png")
            thumbnail_path = os.path.join(template_directory, "thumbnail.png")
            config_path = os.path.join(template_directory, "config.json")

            overlay_image = Image.open(self.background_path).convert("RGBA")
            if overlay_image.size != (self.output_width, self.output_height):
                overlay_image = overlay_image.resize(
                    (self.output_width, self.output_height),
                    Image.Resampling.LANCZOS,
                )

            alpha_channel = overlay_image.getchannel("A")
            for slot in self.slots:
                slot_x = int(slot["x"])
                slot_y = int(slot["y"])
                slot_width = int(slot["width"])
                slot_height = int(slot["height"])
                alpha_channel.paste(
                    0,
                    (slot_x, slot_y, slot_x + slot_width, slot_y + slot_height),
                )
            overlay_image.putalpha(alpha_channel)
            overlay_image.save(overlay_path, format="PNG")

            thumbnail = Image.open(self.background_path).convert("RGB")
            thumbnail.thumbnail((400, 400), Image.Resampling.LANCZOS)
            thumbnail.save(thumbnail_path, format="PNG")

            layout = [
                [int(s["x"]), int(s["y"]), int(s["width"]), int(s["height"])]
                for s in self.slots
            ]

            config_data = {
                "name": template_name,
                "width": self.output_width,
                "height": self.output_height,
                "overlay_path": "overlay.png",
                "thumbnail_path": "thumbnail.png",
                "photo_count": len(layout),
                "layout": layout,
                "draft": False,
            }

            with open(config_path, "w", encoding="utf-8") as config_file:
                json.dump(config_data, config_file, indent=2, ensure_ascii=False)

            messagebox.showinfo(
                "Template berhasil disimpan",
                f"Template '{template_name}' berhasil disimpan.\n\n"
                f"Jumlah foto: {len(self.slots)}",
            )

            if self.on_saved:
                self.on_saved()

        except Exception as error:
            if os.path.isdir(template_directory):
                shutil.rmtree(template_directory, ignore_errors=True)
            messagebox.showerror(
                "Gagal menyimpan template",
                f"Template tidak dapat disimpan.\n\n{error}",
            )

    def go_back(self):
        if self.on_back:
            self.on_back(self.editor_data)
