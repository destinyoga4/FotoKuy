import os
import tkinter as tk
from tkinter import filedialog, messagebox

import customtkinter as ctk
from PIL import Image, ImageTk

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
    FG_DARK,
    FG_MUTED,
    FG_SOFT,
    FG_TEXT,
    GREEN,
    GREEN_HOVER,
    bind_smooth_scroll,
    render_brand_camera_icon,
    render_pill_button_image,
    render_wave_strip,
)


class TemplateUploadPage(ctk.CTkFrame):
    """Halaman langkah 2 Template Studio (Mode Upload): unggah & crop desain template."""

    def __init__(
        self,
        parent,
        setup_data,
        on_back=None,
        on_continue=None,
    ):
        super().__init__(
            parent,
            fg_color=BG_DARK,
            corner_radius=0,
        )

        self.setup_data = setup_data
        self.on_back = on_back
        self.on_continue = on_continue

        # Data gambar
        self.image_path = None
        self.original_image = None
        self.preview_image = None
        self.preview_tk_image = None

        # Data crop
        self.crop_zoom = 1.0
        self.crop_offset_x = 0.0
        self.crop_offset_y = 0.0

        # Data drag mouse
        self.drag_start_x = 0
        self.drag_start_y = 0
        self.image_start_offset_x = 0.0
        self.image_start_offset_y = 0.0

        # Ukuran area crop di layar
        self.crop_display_width = 1
        self.crop_display_height = 1
        self.crop_left = 0
        self.crop_top = 0
        self.crop_right = 0
        self.crop_bottom = 0

        # Variabel CustomTkinter
        self.zoom_var = ctk.DoubleVar(value=1.0)
        self._resize_after = None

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

        self.build_ui()
        self.bind("<Destroy>", self._on_destroy, add="+")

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
            text="Upload Desain Template",
            anchor="w",
            font=("Segoe UI", 16, "bold"),
            fill=FG_TEXT,
        )

        if w >= 1060:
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
        content = ctk.CTkFrame(self, fg_color="transparent")
        content.pack(fill="both", expand=True, padx=32, pady=(18, 22))

        content.grid_columnconfigure(0, weight=0, minsize=345)
        content.grid_columnconfigure(1, weight=1)
        content.grid_rowconfigure(0, weight=1)

        self.build_control_panel(content)
        self.build_preview_panel(content)

    def build_control_panel(self, parent):
        self.control_panel = ctk.CTkScrollableFrame(
            parent,
            width=330,
            fg_color=BG_MID,
            corner_radius=18,
            border_width=1,
            border_color=BORDER,
            scrollbar_fg_color=BG_MID,
            scrollbar_button_color=BG_SURFACE,
            scrollbar_button_hover_color=BLUE,
        )
        self.control_panel.grid(row=0, column=0, padx=(0, 20), sticky="nsew")
        bind_smooth_scroll(self.control_panel, orientation="vertical", speed=1.15)

        control_panel = self.control_panel

        ctk.CTkLabel(
            control_panel,
            text="DESAIN GAMBAR",
            font=("Segoe UI", 10, "bold"),
            text_color=CYAN,
        ).pack(anchor="w", padx=22, pady=(20, 2))

        ctk.CTkLabel(
            control_panel,
            text="Upload & Sesuaikan",
            font=("Segoe UI", 19, "bold"),
            text_color=FG_TEXT,
        ).pack(anchor="w", padx=22, pady=(0, 14))

        # Kartu info template
        information_card = ctk.CTkFrame(
            control_panel,
            fg_color=BG_CARD,
            corner_radius=14,
            border_width=1,
            border_color=BORDER,
        )
        information_card.pack(fill="x", padx=18, pady=(0, 16))

        template_name = self.setup_data["name"]
        canvas_width = self.setup_data["width"]
        canvas_height = self.setup_data["height"]

        self.create_information_row(information_card, "Nama", template_name, first=True)
        self.create_information_row(information_card, "Kanvas", f"{canvas_width} × {canvas_height} px")
        self.create_information_row(information_card, "Format", "PNG, JPG, WebP", last=True)

        # Tombol Pilih & Hapus Gambar
        upload_button = ctk.CTkButton(
            control_panel,
            text="⬆  Pilih Gambar Template",
            height=46,
            corner_radius=12,
            fg_color=BLUE,
            hover_color=BLUE_HOVER,
            text_color=FG_TEXT,
            font=("Segoe UI", 13, "bold"),
            command=self.choose_image,
        )
        upload_button.pack(fill="x", padx=18, pady=(0, 8))

        remove_button = ctk.CTkButton(
            control_panel,
            text="✕  Hapus Gambar",
            height=38,
            corner_radius=12,
            fg_color=BG_SURFACE,
            hover_color=BG_SURFACE_HOVER,
            border_width=1,
            border_color=BORDER,
            text_color=FG_SOFT,
            font=("Segoe UI", 12, "bold"),
            command=self.remove_image,
        )
        remove_button.pack(fill="x", padx=18, pady=(0, 16))

        # Kartu kontrol crop & zoom
        crop_control = ctk.CTkFrame(
            control_panel,
            fg_color=BG_CARD,
            corner_radius=14,
            border_width=1,
            border_color=BORDER,
        )
        crop_control.pack(fill="x", padx=18, pady=(0, 16))

        ctk.CTkLabel(
            crop_control,
            text="Atur Crop & Zoom",
            font=("Segoe UI", 13, "bold"),
            text_color=FG_TEXT,
        ).pack(anchor="w", padx=16, pady=(14, 2))

        ctk.CTkLabel(
            crop_control,
            text="Seret gambar langsung di area preview untuk mengatur posisi.",
            font=("Segoe UI", 11),
            text_color=FG_MUTED,
            wraplength=260,
            justify="left",
        ).pack(anchor="w", padx=16, pady=(0, 10))

        zoom_row = ctk.CTkFrame(crop_control, fg_color="transparent")
        zoom_row.pack(fill="x", padx=16)

        ctk.CTkLabel(
            zoom_row,
            text="Zoom",
            font=("Segoe UI", 11, "bold"),
            text_color=FG_SOFT,
        ).pack(side="left")

        self.zoom_value_label = ctk.CTkLabel(
            zoom_row,
            text="100%",
            font=("Segoe UI", 11, "bold"),
            text_color=CYAN,
        )
        self.zoom_value_label.pack(side="right")

        self.zoom_slider = ctk.CTkSlider(
            crop_control,
            from_=1.0,
            to=3.0,
            number_of_steps=40,
            variable=self.zoom_var,
            button_color=BLUE,
            button_hover_color=BLUE_HOVER,
            progress_color=CYAN,
            fg_color=BG_INPUT,
            command=self.on_zoom_changed,
        )
        self.zoom_slider.pack(fill="x", padx=16, pady=(6, 12))

        reset_crop_button = ctk.CTkButton(
            crop_control,
            text="Reset Posisi & Zoom",
            height=34,
            corner_radius=10,
            fg_color=BG_SURFACE,
            hover_color=BG_SURFACE_HOVER,
            border_width=1,
            border_color=BORDER,
            text_color=FG_TEXT,
            font=("Segoe UI", 11, "bold"),
            command=self.reset_crop,
        )
        reset_crop_button.pack(fill="x", padx=16, pady=(0, 14))

        # Status file terpilih
        file_card = ctk.CTkFrame(
            control_panel,
            fg_color=BG_INPUT,
            corner_radius=12,
            border_width=1,
            border_color=BORDER,
        )
        file_card.pack(fill="x", padx=18, pady=(0, 16))

        self.file_name_label = ctk.CTkLabel(
            file_card,
            text="Belum ada gambar yang dipilih",
            font=("Segoe UI", 11, "bold"),
            text_color=FG_MUTED,
            wraplength=260,
            justify="left",
        )
        self.file_name_label.pack(anchor="w", padx=14, pady=(10, 2))

        self.image_size_label = ctk.CTkLabel(
            file_card,
            text="Pilih file PNG, JPG, atau WebP",
            font=("Segoe UI", 10),
            text_color=FG_MUTED,
            justify="left",
        )
        self.image_size_label.pack(anchor="w", padx=14, pady=(0, 10))

        self.continue_button = ctk.CTkButton(
            control_panel,
            text="Lanjut Atur Slot Foto  →",
            height=48,
            corner_radius=14,
            fg_color=GREEN,
            hover_color=GREEN_HOVER,
            text_color=FG_DARK,
            font=("Segoe UI", 13, "bold"),
            state="disabled",
            command=self.continue_to_editor,
        )
        self.continue_button.pack(fill="x", padx=18, pady=(4, 22))

    def create_information_row(self, parent, label, value, first=False, last=False):
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(
            fill="x",
            padx=14,
            pady=((12 if first else 5), (12 if last else 5)),
        )

        ctk.CTkLabel(
            row,
            text=label,
            font=("Segoe UI", 11),
            text_color=FG_MUTED,
        ).pack(side="left")

        ctk.CTkLabel(
            row,
            text=value,
            font=("Segoe UI", 11, "bold"),
            text_color=FG_TEXT,
        ).pack(side="right")

    def build_preview_panel(self, parent):
        preview_panel = ctk.CTkFrame(
            parent,
            fg_color=BG_MID,
            corner_radius=18,
            border_width=1,
            border_color=BORDER,
        )
        preview_panel.grid(row=0, column=1, sticky="nsew")

        header_bar = ctk.CTkFrame(preview_panel, fg_color="transparent")
        header_bar.pack(fill="x", padx=24, pady=(18, 10))

        title_col = ctk.CTkFrame(header_bar, fg_color="transparent")
        title_col.pack(side="left")

        ctk.CTkLabel(
            title_col,
            text="PREVIEW & CROP TEMPLATE",
            font=("Segoe UI", 10, "bold"),
            text_color=CYAN,
        ).pack(anchor="w")

        self.preview_title = ctk.CTkLabel(
            title_col,
            text=self.setup_data["name"],
            font=("Segoe UI", 18, "bold"),
            text_color=FG_TEXT,
        )
        self.preview_title.pack(anchor="w")

        self.preview_resolution = ctk.CTkLabel(
            header_bar,
            text=f"{self.setup_data['width']} × {self.setup_data['height']} px",
            font=("Segoe UI", 12, "bold"),
            text_color=BLUE_LIGHT,
            fg_color=BG_CARD,
            corner_radius=10,
            padx=12,
            pady=6,
        )
        self.preview_resolution.pack(side="right", pady=4)

        self.preview_area = ctk.CTkFrame(
            preview_panel,
            fg_color="#050a14",
            corner_radius=14,
            border_width=1,
            border_color=BORDER,
        )
        self.preview_area.pack(fill="both", expand=True, padx=22, pady=(0, 22))

        self.preview_canvas = tk.Canvas(
            self.preview_area,
            bg="#050a14",
            highlightthickness=0,
            bd=0,
            cursor="fleur",
        )
        self.preview_canvas.pack(fill="both", expand=True, padx=6, pady=6)

        self.preview_canvas.bind("<ButtonPress-1>", self.start_drag)
        self.preview_canvas.bind("<B1-Motion>", self.drag_image)
        self.preview_canvas.bind("<ButtonRelease-1>", self.stop_drag)
        self.preview_area.bind("<Configure>", self.handle_preview_resize)
        self.preview_canvas.bind("<Configure>", self.handle_preview_resize)

        self.after(30, self._draw_empty_state)

    def _draw_empty_state(self):
        if self.original_image is not None:
            return
        try:
            if not self.preview_canvas.winfo_exists():
                return
            w = max(self.preview_canvas.winfo_width(), 320)
            h = max(self.preview_canvas.winfo_height(), 240)
        except tk.TclError:
            return

        self.preview_canvas.delete("all")
        cx, cy = w // 2, h // 2

        box_w = min(380, w - 60)
        box_h = min(210, h - 60)
        self.preview_canvas.create_rectangle(
            cx - box_w // 2,
            cy - box_h // 2,
            cx + box_w // 2,
            cy + box_h // 2,
            fill=BG_MID,
            outline=BORDER_GLOW,
            dash=(6, 4),
            width=2,
            tags="empty_message",
        )
        self.preview_canvas.create_text(
            cx,
            cy - 34,
            text="🖼️",
            fill=CYAN,
            font=("Segoe UI", 30),
            tags="empty_message",
        )
        self.preview_canvas.create_text(
            cx,
            cy + 14,
            text="Belum ada gambar template",
            fill=FG_TEXT,
            font=("Segoe UI", 14, "bold"),
            tags="empty_message",
        )
        self.preview_canvas.create_text(
            cx,
            cy + 44,
            text="Klik 'Pilih Gambar Template' di panel kiri untuk mulai.",
            fill=FG_MUTED,
            font=("Segoe UI", 11),
            tags="empty_message",
        )

    def choose_image(self):
        selected_path = filedialog.askopenfilename(
            title="Pilih gambar template",
            filetypes=[
                ("File gambar", "*.png *.jpg *.jpeg *.webp"),
                ("PNG", "*.png"),
                ("JPEG", "*.jpg *.jpeg"),
                ("WebP", "*.webp"),
            ],
        )

        if not selected_path:
            return

        try:
            image = Image.open(selected_path)
            image.load()

            if image.width < 100 or image.height < 100:
                messagebox.showwarning(
                    "Gambar terlalu kecil",
                    "Ukuran gambar minimal 100 × 100 piksel.",
                )
                return

            self.image_path = selected_path
            self.original_image = image.convert("RGBA")

            self.crop_zoom = 1.0
            self.crop_offset_x = 0.0
            self.crop_offset_y = 0.0
            self.zoom_var.set(1.0)
            self.zoom_value_label.configure(text="100%")

            self.file_name_label.configure(
                text=os.path.basename(selected_path),
                text_color=FG_TEXT,
            )
            self.image_size_label.configure(
                text=f"Ukuran asli: {image.width} × {image.height} px",
                text_color=BLUE_LIGHT,
            )
            self.continue_button.configure(state="normal")
            self.update_image_preview()

        except Exception as error:
            self.image_path = None
            self.original_image = None
            messagebox.showerror(
                "Gambar gagal dibuka",
                f"File gambar tidak dapat dibuka.\n\n{error}",
            )

    def update_image_preview(self, fast: bool = False):
        if self.original_image is None:
            self._draw_empty_state()
            return

        canvas_width = self.preview_canvas.winfo_width()
        canvas_height = self.preview_canvas.winfo_height()

        if canvas_width <= 10 or canvas_height <= 10:
            self.after(80, self.update_image_preview)
            return

        source_width = self.original_image.width
        source_height = self.original_image.height
        if source_width <= 0 or source_height <= 0:
            return

        canvas_ratio = self.setup_data["width"] / self.setup_data["height"]
        available_width = max(canvas_width - 44, 1)
        available_height = max(canvas_height - 44, 1)

        if available_width / available_height > canvas_ratio:
            crop_display_height = available_height
            crop_display_width = int(crop_display_height * canvas_ratio)
        else:
            crop_display_width = available_width
            crop_display_height = int(crop_display_width / canvas_ratio)

        self.crop_display_width = max(crop_display_width, 1)
        self.crop_display_height = max(crop_display_height, 1)

        self.crop_left = (canvas_width - self.crop_display_width) // 2
        self.crop_top = (canvas_height - self.crop_display_height) // 2
        self.crop_right = self.crop_left + self.crop_display_width
        self.crop_bottom = self.crop_top + self.crop_display_height

        base_scale = max(
            self.crop_display_width / source_width,
            self.crop_display_height / source_height,
        )
        final_scale = base_scale * self.crop_zoom

        display_width = max(int(source_width * final_scale), 1)
        display_height = max(int(source_height * final_scale), 1)

        resample = Image.Resampling.BILINEAR if fast else Image.Resampling.LANCZOS
        preview = self.original_image.resize((display_width, display_height), resample)
        self.preview_tk_image = ImageTk.PhotoImage(preview, master=self.preview_canvas)

        self.limit_crop_offsets(display_width, display_height)

        image_center_x = canvas_width / 2 + self.crop_offset_x
        image_center_y = canvas_height / 2 + self.crop_offset_y

        self.preview_canvas.delete("all")
        self.preview_canvas.create_image(
            image_center_x,
            image_center_y,
            image=self.preview_tk_image,
            anchor="center",
            tags="uploaded_image",
        )
        self.draw_crop_overlay()

    def handle_preview_resize(self, _event=None):
        if self._resize_after is not None:
            try:
                self.after_cancel(self._resize_after)
            except tk.TclError:
                pass
        self._resize_after = self.after(
            90,
            self.update_image_preview if self.original_image is not None else self._draw_empty_state,
        )

    def remove_image(self):
        self.image_path = None
        self.original_image = None
        self.preview_image = None
        self.preview_tk_image = None

        self.crop_zoom = 1.0
        self.crop_offset_x = 0.0
        self.crop_offset_y = 0.0
        self.drag_start_x = 0
        self.drag_start_y = 0
        self.image_start_offset_x = 0.0
        self.image_start_offset_y = 0.0

        self.zoom_var.set(1.0)
        self.zoom_value_label.configure(text="100%")

        self.file_name_label.configure(
            text="Belum ada gambar yang dipilih",
            text_color=FG_MUTED,
        )
        self.image_size_label.configure(
            text="Pilih file PNG, JPG, atau WebP",
            text_color=FG_MUTED,
        )
        self.continue_button.configure(state="disabled")
        self._draw_empty_state()

    def limit_crop_offsets(self, display_width, display_height):
        overflow_x = max(display_width - self.crop_display_width, 0)
        overflow_y = max(display_height - self.crop_display_height, 0)
        max_offset_x = overflow_x / 2
        max_offset_y = overflow_y / 2

        self.crop_offset_x = max(-max_offset_x, min(self.crop_offset_x, max_offset_x))
        self.crop_offset_y = max(-max_offset_y, min(self.crop_offset_y, max_offset_y))

    def draw_crop_overlay(self):
        canvas_width = self.preview_canvas.winfo_width()
        canvas_height = self.preview_canvas.winfo_height()
        overlay_color = "#050a14"

        for rx0, ry0, rx1, ry1 in (
            (0, 0, canvas_width, self.crop_top),
            (0, self.crop_bottom, canvas_width, canvas_height),
            (0, self.crop_top, self.crop_left, self.crop_bottom),
            (self.crop_right, self.crop_top, canvas_width, self.crop_bottom),
        ):
            self.preview_canvas.create_rectangle(
                rx0,
                ry0,
                rx1,
                ry1,
                fill=overlay_color,
                outline="",
                stipple="gray50",
                tags="crop_overlay",
            )

        self.preview_canvas.create_rectangle(
            self.crop_left,
            self.crop_top,
            self.crop_right,
            self.crop_bottom,
            outline=CYAN,
            width=2,
            tags="crop_border",
        )

        one_third_x = self.crop_display_width / 3
        one_third_y = self.crop_display_height / 3

        for index in (1, 2):
            x = self.crop_left + one_third_x * index
            self.preview_canvas.create_line(
                x, self.crop_top, x, self.crop_bottom,
                fill="#ffffff", width=1, dash=(4, 4), tags="crop_grid",
            )
            y = self.crop_top + one_third_y * index
            self.preview_canvas.create_line(
                self.crop_left, y, self.crop_right, y,
                fill="#ffffff", width=1, dash=(4, 4), tags="crop_grid",
            )

    def start_drag(self, event):
        if self.original_image is None:
            return
        self.drag_start_x = event.x
        self.drag_start_y = event.y
        self.image_start_offset_x = self.crop_offset_x
        self.image_start_offset_y = self.crop_offset_y

    def drag_image(self, event):
        if self.original_image is None:
            return
        self.crop_offset_x = self.image_start_offset_x + (event.x - self.drag_start_x)
        self.crop_offset_y = self.image_start_offset_y + (event.y - self.drag_start_y)
        self.update_image_preview(fast=True)

    def stop_drag(self, _event):
        if self.original_image is None:
            return
        self.update_image_preview(fast=False)

    def on_zoom_changed(self, value):
        if self.original_image is None:
            return
        self.crop_zoom = float(value)
        self.zoom_value_label.configure(text=f"{round(self.crop_zoom * 100)}%")
        self.update_image_preview(fast=True)

    def reset_crop(self):
        self.crop_zoom = 1.0
        self.crop_offset_x = 0.0
        self.crop_offset_y = 0.0
        self.zoom_var.set(1.0)
        self.zoom_value_label.configure(text="100%")
        if self.original_image is not None:
            self.update_image_preview(fast=False)

    def render_cropped_image(self):
        if self.original_image is None:
            return None

        output_width = int(self.setup_data["width"])
        output_height = int(self.setup_data["height"])

        source_width = self.original_image.width
        source_height = self.original_image.height

        base_scale = max(output_width / source_width, output_height / source_height)
        final_scale = base_scale * self.crop_zoom

        resized_width = max(int(source_width * final_scale), 1)
        resized_height = max(int(source_height * final_scale), 1)

        resized_image = self.original_image.resize(
            (resized_width, resized_height),
            Image.Resampling.LANCZOS,
        )

        if self.crop_display_width <= 0 or self.crop_display_height <= 0:
            final_offset_x = 0.0
            final_offset_y = 0.0
        else:
            final_offset_x = self.crop_offset_x * (output_width / self.crop_display_width)
            final_offset_y = self.crop_offset_y * (output_height / self.crop_display_height)

        crop_left = int((resized_width - output_width) / 2 - final_offset_x)
        crop_top = int((resized_height - output_height) / 2 - final_offset_y)

        crop_left = max(0, min(crop_left, max(resized_width - output_width, 0)))
        crop_top = max(0, min(crop_top, max(resized_height - output_height, 0)))

        return resized_image.crop(
            (crop_left, crop_top, crop_left + output_width, crop_top + output_height)
        )

    def continue_to_editor(self):
        if self.original_image is None:
            messagebox.showwarning(
                "Gambar belum dipilih",
                "Pilih gambar terlebih dahulu.",
            )
            return

        cropped_image = self.render_cropped_image()
        if cropped_image is None:
            messagebox.showerror(
                "Crop gagal",
                "Gambar hasil crop tidak dapat dibuat.",
            )
            return

        project_directory = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        temporary_directory = os.path.join(project_directory, "temp")
        os.makedirs(temporary_directory, exist_ok=True)

        cropped_image_path = os.path.join(
            temporary_directory,
            "template_crop_preview.png",
        )
        cropped_image.save(cropped_image_path, format="PNG")

        editor_data = dict(self.setup_data)
        editor_data["editor_mode"] = "upload"
        editor_data["image_path"] = self.image_path
        editor_data["cropped_image_path"] = cropped_image_path
        editor_data["crop_zoom"] = self.crop_zoom
        editor_data["crop_offset_x"] = self.crop_offset_x
        editor_data["crop_offset_y"] = self.crop_offset_y

        if self.on_continue:
            self.on_continue(editor_data)

    def go_back(self):
        if self.on_back:
            self.on_back()
