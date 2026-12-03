import os
import customtkinter as ctk

import tkinter as tk

from tkinter import filedialog, messagebox
from PIL import Image, ImageTk
from ui.theme import bind_smooth_scroll


class TemplateUploadPage(ctk.CTkFrame):
    def __init__(
        self,
        parent,
        setup_data,
        on_back=None,
        on_continue=None
    ):
        super().__init__(
            parent,
            fg_color="#070e1c"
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

        # Variabel CustomTkinter wajib dibuat sebelum build_ui()
        self.zoom_var = ctk.DoubleVar(
            value=1.0
        )

        self._resize_after = None

        # build_ui harus paling akhir
        self.build_ui()

    def build_ui(self):
        self.build_header()
        self.build_content()

    def build_header(self):
        header = ctk.CTkFrame(
            self,
            height=82,
            corner_radius=0,
            fg_color="#0c172b"
        )
        header.pack(fill="x")
        header.pack_propagate(False)

        back_button = ctk.CTkButton(
            header,
            text="← Kembali",
            width=120,
            height=40,
            corner_radius=10,
            fg_color="#182b4d",
            hover_color="#1e3356",
            command=self.go_back
        )
        back_button.pack(
            side="left",
            padx=24,
            pady=20
        )

        title_container = ctk.CTkFrame(
            header,
            fg_color="transparent"
        )
        title_container.pack(
            side="left",
            padx=10,
            pady=12
        )

        ctk.CTkLabel(
            title_container,
            text="TEMPLATE STUDIO",
            font=("Segoe UI", 11, "bold"),
            text_color="#29d9a4"
        ).pack(anchor="w")

        ctk.CTkLabel(
            title_container,
            text="Upload Desain Template",
            font=("Segoe UI", 24, "bold"),
            text_color="#f4f7fb"
        ).pack(anchor="w")

    def build_content(self):
        content = ctk.CTkFrame(
            self,
            fg_color="transparent"
        )
        content.pack(
            fill="both",
            expand=True,
            padx=55,
            pady=30
        )

        content.grid_columnconfigure(
            0,
            weight=0,
            minsize=350
        )
        content.grid_columnconfigure(
            1,
            weight=1
        )
        content.grid_rowconfigure(
            0,
            weight=1
        )

        self.build_control_panel(content)
        self.build_preview_panel(content)

    def build_control_panel(self, parent):
        self.control_panel = ctk.CTkScrollableFrame(
            parent,
            width=330,
            fg_color="#0c172b",
            corner_radius=18,
            border_width=1,
            border_color="#1e3356",
            scrollbar_button_color="#1e3356",
            scrollbar_button_hover_color="#29d9a4"
        )

        self.control_panel.grid(
            row=0,
            column=0,
            padx=(0, 20),
            sticky="nsew"
        )
        bind_smooth_scroll(self.control_panel, orientation="vertical", speed=1.15)

        control_panel = self.control_panel

        ctk.CTkLabel(
            control_panel,
            text="3. Upload Gambar",
            font=("Segoe UI", 21, "bold"),
            text_color="#f4f7fb"
        ).pack(
            anchor="w",
            padx=25,
            pady=(28, 8)
        )

        # Lanjutkan kode lama di bawah ini.

        information_card = ctk.CTkFrame(
            control_panel,
            fg_color="#111f38",
            corner_radius=14,
            border_width=1,
            border_color="#1e3356"
        )
        information_card.pack(
            fill="x",
            padx=22,
            pady=(0, 20)
        )

        template_name = self.setup_data["name"]
        canvas_width = self.setup_data["width"]
        canvas_height = self.setup_data["height"]

        self.create_information_row(
            information_card,
            "Nama",
            template_name,
            first=True
        )

        self.create_information_row(
            information_card,
            "Kanvas",
            f"{canvas_width} × {canvas_height} px"
        )

        self.create_information_row(
            information_card,
            "Format",
            "PNG atau JPG",
            last=True
        )

        upload_button = ctk.CTkButton(
            control_panel,
            text="⬆  PILIH GAMBAR",
            height=48,
            corner_radius=12,
            fg_color="#29d9a4",
            hover_color="#2bbf9d",
            text_color="#07111d",
            font=("Segoe UI", 13, "bold"),
            command=self.choose_image
        )
        upload_button.pack(
            fill="x",
            padx=22,
            pady=(0, 12)
        )

        remove_button = ctk.CTkButton(
            control_panel,
            text="✕  Hapus Gambar",
            height=42,
            corner_radius=12,
            fg_color="#182b4d",
            hover_color="#1e3356",
            text_color="#f4f7fb",
            font=("Segoe UI", 12, "bold"),
            command=self.remove_image
        )
        remove_button.pack(
            fill="x",
            padx=22,
            pady=(0, 20)
        )

        crop_control = ctk.CTkFrame(
            control_panel,
            fg_color="#111f38",
            corner_radius=14,
            border_width=1,
            border_color="#1e3356"
        )
        crop_control.pack(
            fill="x",
            padx=22,
            pady=(0, 18)
        )

        ctk.CTkLabel(
            crop_control,
            text="Atur Crop",
            font=("Segoe UI", 13, "bold"),
            text_color="#f4f7fb"
        ).pack(
            anchor="w",
            padx=16,
            pady=(14, 4)
        )

        ctk.CTkLabel(
            crop_control,
            text="Geser gambar dengan mouse",
            font=("Segoe UI", 11),
            text_color="#91a2bb"
        ).pack(
            anchor="w",
            padx=16,
            pady=(0, 10)
        )

        ctk.CTkLabel(
            crop_control,
            text="Zoom",
            font=("Segoe UI", 11),
            text_color="#91a2bb"
        ).pack(
            anchor="w",
            padx=16
        )

        self.zoom_slider = ctk.CTkSlider(
            crop_control,
            from_=1.0,
            to=3.0,
            number_of_steps=40,
            variable=self.zoom_var,
            command=self.on_zoom_changed
        )
        self.zoom_slider.pack(
            fill="x",
            padx=16,
            pady=(6, 12)
        )

        self.zoom_value_label = ctk.CTkLabel(
            crop_control,
            text="100%",
            font=("Segoe UI", 11, "bold"),
            text_color="#29d9a4"
        )
        self.zoom_value_label.pack(
            pady=(0, 10)
        )

        reset_crop_button = ctk.CTkButton(
            crop_control,
            text="Reset Posisi",
            height=34,
            fg_color="#182b4d",
            hover_color="#1e3356",
            command=self.reset_crop
        )
        reset_crop_button.pack(
            fill="x",
            padx=16,
            pady=(0, 14)
        )

        self.file_name_label = ctk.CTkLabel(
            control_panel,
            text="Belum ada gambar yang dipilih",
            font=("Segoe UI", 11),
            text_color="#91a2bb",
            wraplength=275,
            justify="left"
        )
        self.file_name_label.pack(
            anchor="w",
            padx=25,
            pady=(0, 10)
        )

        self.image_size_label = ctk.CTkLabel(
            control_panel,
            text="",
            font=("Segoe UI", 11),
            text_color="#91a2bb",
            justify="left"
        )
        self.image_size_label.pack(
            anchor="w",
            padx=25,
            pady=(0, 18)
        )

        self.continue_button = ctk.CTkButton(
            control_panel,
            text="LANJUT ATUR SLOT FOTO →",
            height=48,
            corner_radius=12,
            fg_color="#f54b7e",
            hover_color="#ff7f96",
            text_color="#ffffff",
            font=("Segoe UI", 13, "bold"),
            state="disabled",
            command=self.continue_to_editor
        )
        self.continue_button.pack(
            fill="x",
            padx=22,
            pady=(8, 22)
        )

    def create_information_row(
        self,
        parent,
        label,
        value,
        first=False,
        last=False
    ):
        row = ctk.CTkFrame(
            parent,
            fg_color="transparent"
        )
        row.pack(
            fill="x",
            padx=15,
            pady=(
                (14 if first else 6),
                (14 if last else 6)
            )
        )

        ctk.CTkLabel(
            row,
            text=label,
            font=("Segoe UI", 11),
            text_color="#91a2bb"
        ).pack(side="left")

        ctk.CTkLabel(
            row,
            text=value,
            font=("Segoe UI", 11, "bold"),
            text_color="#f4f7fb"
        ).pack(side="right")

    def build_preview_panel(self, parent):
        preview_panel = ctk.CTkFrame(
            parent,
            fg_color="#0c172b",
            corner_radius=18,
            border_width=1,
            border_color="#1e3356"
        )
        preview_panel.grid(
            row=0,
            column=1,
            sticky="nsew"
        )

        ctk.CTkLabel(
            preview_panel,
            text="PREVIEW TEMPLATE",
            font=("Segoe UI", 12, "bold"),
            text_color="#29d9a4"
        ).pack(
            pady=(24, 4)
        )

        self.preview_title = ctk.CTkLabel(
            preview_panel,
            text=self.setup_data["name"],
            font=("Segoe UI", 21, "bold"),
            text_color="#f4f7fb"
        )
        self.preview_title.pack()

        self.preview_resolution = ctk.CTkLabel(
            preview_panel,
            text=(
                f"{self.setup_data['width']} × "
                f"{self.setup_data['height']} px"
            ),
            font=("Segoe UI", 12),
            text_color="#91a2bb"
        )
        self.preview_resolution.pack(
            pady=(4, 16)
        )

        self.preview_area = ctk.CTkFrame(
            preview_panel,
            fg_color="#070e1c",
            corner_radius=14
        )
        self.preview_area.pack(
            fill="both",
            expand=True,
            padx=25,
            pady=(0, 25)
        )

        self.preview_canvas = tk.Canvas(
            self.preview_area,
            bg="#070e1c",
            highlightthickness=0,
            bd=0
        )

        self.preview_canvas.pack(
            fill="both",
            expand=True,
            padx=25,
            pady=25
        )

        self.preview_canvas.create_text(
            300,
            200,
            text=(
                "Belum ada gambar\n\n"
                "Klik PILIH GAMBAR untuk mengupload "
                "desain template."
            ),
            fill="#91a2bb",
            font=("Segoe UI", 14),
            justify="center",
            tags="empty_message"
        )

        self.preview_canvas.bind(
            "<ButtonPress-1>",
            self.start_drag
        )

        self.preview_canvas.bind(
            "<B1-Motion>",
            self.drag_image
        )

        self.preview_canvas.bind(
            "<ButtonRelease-1>",
            self.stop_drag
        )

        self.preview_canvas.configure(
            cursor="fleur"
        )

        self.preview_area.bind(
            "<Configure>",
            self.handle_preview_resize
        )

        self.preview_canvas.bind(
            "<Configure>",
            self.handle_preview_resize
        )

    def choose_image(self):
        selected_path = filedialog.askopenfilename(
            title="Pilih gambar template",
            filetypes=[
                (
                    "File gambar",
                    "*.png *.jpg *.jpeg *.webp"
                ),
                (
                    "PNG",
                    "*.png"
                ),
                (
                    "JPEG",
                    "*.jpg *.jpeg"
                ),
                (
                    "WebP",
                    "*.webp"
                )
            ]
        )

        if not selected_path:
            return

        try:
            image = Image.open(selected_path)

            image.load()

            if image.width < 100 or image.height < 100:
                messagebox.showwarning(
                    "Gambar terlalu kecil",
                    "Ukuran gambar minimal 100 × 100 piksel."
                )
                return

            self.image_path = selected_path
            self.original_image = image.convert("RGBA")

            self.crop_zoom = 1.0
            self.crop_offset_x = 0.0
            self.crop_offset_y = 0.0

            self.zoom_var.set(1.0)

            if hasattr(self, "zoom_value_label"):
                self.zoom_value_label.configure(
                    text="100%"
                )

            self.crop_zoom = 1.0
            self.crop_offset_x = 0.0
            self.crop_offset_y = 0.0

            self.zoom_var.set(1.0)

            if hasattr(self, "zoom_value_label"):
                self.zoom_value_label.configure(
                    text="100%"
                )

            self.file_name_label.configure(
                text=os.path.basename(selected_path),
                text_color="#f4f7fb"
            )

            self.image_size_label.configure(
                text=(
                    f"Ukuran gambar: "
                    f"{image.width} × {image.height} px"
                )
            )

            self.continue_button.configure(
                state="normal"
            )

            self.update_image_preview()

        except Exception as error:
            self.image_path = None
            self.original_image = None

            messagebox.showerror(
                "Gambar gagal dibuka",
                f"File gambar tidak dapat dibuka.\n\n{error}"
            )

    def update_image_preview(self):
        if self.original_image is None:
            return

        self.update_idletasks()

        canvas_width = self.preview_canvas.winfo_width()
        canvas_height = self.preview_canvas.winfo_height()

        if canvas_width <= 10 or canvas_height <= 10:
            self.after(
                100,
                self.update_image_preview
            )
            return

        source_width = self.original_image.width
        source_height = self.original_image.height

        if source_width <= 0 or source_height <= 0:
            return

        canvas_ratio = (
            self.setup_data["width"]
            / self.setup_data["height"]
        )

        available_width = max(
            canvas_width - 40,
            1
        )

        available_height = max(
            canvas_height - 40,
            1
        )

        if available_width / available_height > canvas_ratio:
            crop_display_height = available_height
            crop_display_width = int(
                crop_display_height * canvas_ratio
            )
        else:
            crop_display_width = available_width
            crop_display_height = int(
                crop_display_width / canvas_ratio
            )

        self.crop_display_width = max(
            crop_display_width,
            1
        )

        self.crop_display_height = max(
            crop_display_height,
            1
        )

        self.crop_left = (
            canvas_width - self.crop_display_width
        ) // 2

        self.crop_top = (
            canvas_height - self.crop_display_height
        ) // 2

        self.crop_right = (
            self.crop_left + self.crop_display_width
        )

        self.crop_bottom = (
            self.crop_top + self.crop_display_height
        )

        base_scale = max(
            self.crop_display_width / source_width,
            self.crop_display_height / source_height
        )

        final_scale = base_scale * self.crop_zoom

        display_width = max(
            int(source_width * final_scale),
            1
        )

        display_height = max(
            int(source_height * final_scale),
            1
        )

        preview = self.original_image.resize(
            (
                display_width,
                display_height
            ),
            Image.LANCZOS
        )

        self.preview_tk_image = ImageTk.PhotoImage(
            preview
        )

        self.limit_crop_offsets(
            display_width,
            display_height
        )

        image_center_x = (
            canvas_width / 2
            + self.crop_offset_x
        )

        image_center_y = (
            canvas_height / 2
            + self.crop_offset_y
        )

        self.preview_canvas.delete("all")

        self.preview_canvas.create_image(
            image_center_x,
            image_center_y,
            image=self.preview_tk_image,
            anchor="center",
            tags="uploaded_image"
        )

        self.draw_crop_overlay()

    def fit_image_to_canvas(
        self,
        source_image,
        canvas_width,
        canvas_height
    ):
        source_width, source_height = source_image.size

        source_ratio = source_width / source_height
        canvas_ratio = canvas_width / canvas_height

        if source_ratio > canvas_ratio:
            crop_width = int(
                source_height * canvas_ratio
            )

            left = (
                source_width - crop_width
            ) // 2

            source_image = source_image.crop(
                (
                    left,
                    0,
                    left + crop_width,
                    source_height
                )
            )

        else:
            crop_height = int(
                source_width / canvas_ratio
            )

            top = (
                source_height - crop_height
            ) // 2

            source_image = source_image.crop(
                (
                    0,
                    top,
                    source_width,
                    top + crop_height
                )
            )

        return source_image.resize(
            (
                canvas_width,
                canvas_height
            ),
            Image.LANCZOS
        )

    def handle_preview_resize(self, event=None):
        if self.original_image is None:
            return

        if self._resize_after is not None:
            try:
                self.after_cancel(
                    self._resize_after
                )
            except Exception:
                pass

        self._resize_after = self.after(
            120,
            self.update_image_preview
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

        if hasattr(self, "zoom_value_label"):
            self.zoom_value_label.configure(
                text="100%"
            )

        self.file_name_label.configure(
            text="Belum ada gambar yang dipilih",
            text_color="#91a2bb"
        )

        self.image_size_label.configure(
            text=""
        )

        self.preview_canvas.delete(
            "all"
        )

        canvas_width = max(
            self.preview_canvas.winfo_width(),
            300
        )

        canvas_height = max(
            self.preview_canvas.winfo_height(),
            200
        )

        self.preview_canvas.create_text(
            canvas_width // 2,
            canvas_height // 2,
            text=(
                "Belum ada gambar\n\n"
                "Klik PILIH GAMBAR untuk "
                "mengupload desain template."
            ),
            fill="#91a2bb",
            font=("Segoe UI", 14),
            justify="center"
        )

        self.continue_button.configure(
            state="disabled"
        )

        if hasattr(self, "save_button"):
            self.save_button.configure(
                state="disabled"
            )

    def render_cropped_image(self):
        if self.original_image is None:
            return None

        output_width = int(
            self.setup_data["width"]
        )   

        output_height = int(
            self.setup_data["height"]
        )

        source_width = self.original_image.width
        source_height = self.original_image.height

        base_scale = max(
            output_width / source_width,
            output_height / source_height
        )

        final_scale = base_scale * self.crop_zoom

        resized_width = max(
            int(source_width * final_scale),
            1
        )

        resized_height = max(
            int(source_height * final_scale),
            1
        )

        resized_image = self.original_image.resize(
            (
                resized_width,
                resized_height
            ),
            Image.LANCZOS
        )

        if (
            not hasattr(self, "crop_display_width")
            or self.crop_display_width <= 0
            or not hasattr(self, "crop_display_height")
            or self.crop_display_height <= 0
        ):
            final_offset_x = 0
            final_offset_y = 0
        else:
            preview_scale_x = (
                output_width
                / self.crop_display_width
            )

            preview_scale_y = (
                output_height
                / self.crop_display_height
            )

            final_offset_x = (
                self.crop_offset_x
                * preview_scale_x
            )

            final_offset_y = (
                self.crop_offset_y
                * preview_scale_y
            )

        crop_left = int(
            (
                resized_width - output_width
            ) / 2
            - final_offset_x
        )

        crop_top = int(
            (
                resized_height - output_height
            ) / 2
            - final_offset_y
        )

        max_crop_left = max(
            resized_width - output_width,
            0
        )

        max_crop_top = max(
            resized_height - output_height,
            0
        )

        crop_left = max(
            0,
            min(
                crop_left,
                max_crop_left
            )
        )

        crop_top = max(
            0,
            min(
                crop_top,
                max_crop_top
            )
        )

        crop_right = crop_left + output_width
        crop_bottom = crop_top + output_height

        cropped_image = resized_image.crop(
            (
                crop_left,
                crop_top,
                crop_right,
                crop_bottom
            )
        )

        return cropped_image

    def continue_to_editor(self):
        if self.original_image is None:
            messagebox.showwarning(
                "Gambar belum dipilih",
                "Pilih gambar terlebih dahulu."
            )
            return

        cropped_image = self.render_cropped_image()

        if cropped_image is None:
            messagebox.showerror(
                "Crop gagal",
                "Gambar hasil crop tidak dapat dibuat."
            )
            return

        project_directory = os.path.dirname(
            os.path.dirname(
                os.path.abspath(__file__)
            )
        )

        temporary_directory = os.path.join(
            project_directory,
            "temp"
        )

        os.makedirs(
            temporary_directory,
            exist_ok=True
        )

        cropped_image_path = os.path.join(
            temporary_directory,
            "template_crop_preview.png"
        )

        cropped_image.save(
            cropped_image_path,
            format="PNG"
        )

        editor_data = dict(
            self.setup_data
        )

        editor_data["image_path"] = (
            self.image_path
        )

        editor_data["cropped_image_path"] = (
            cropped_image_path
        )

        editor_data["crop_zoom"] = (
            self.crop_zoom
        )

        editor_data["crop_offset_x"] = (
            self.crop_offset_x
        )

        editor_data["crop_offset_y"] = (
            self.crop_offset_y
        )

        if self.on_continue:
            self.on_continue(
                editor_data
            )

    def limit_crop_offsets(
        self,
        display_width,
        display_height
    ):
        overflow_x = max(
            display_width - self.crop_display_width,
            0
        )

        overflow_y = max(
            display_height - self.crop_display_height,
            0
        )

        max_offset_x = overflow_x / 2
        max_offset_y = overflow_y / 2

        self.crop_offset_x = max(
            -max_offset_x,
            min(
                self.crop_offset_x,
                max_offset_x
            )
        )

        self.crop_offset_y = max(
            -max_offset_y,
            min(
                self.crop_offset_y,
                max_offset_y
            )
        )

    def draw_crop_overlay(self):
        canvas_width = self.preview_canvas.winfo_width()
        canvas_height = self.preview_canvas.winfo_height()

        overlay_color = "#07101f"

        self.preview_canvas.create_rectangle(
            0,
            0,
            canvas_width,
            self.crop_top,
            fill=overlay_color,
            outline="",
            stipple="gray50",
            tags="crop_overlay"
        )

        self.preview_canvas.create_rectangle(
            0,
            self.crop_bottom,
            canvas_width,
            canvas_height,
            fill=overlay_color,
            outline="",
            stipple="gray50",
            tags="crop_overlay"
        )

        self.preview_canvas.create_rectangle(
            0,
            self.crop_top,
            self.crop_left,
            self.crop_bottom,
            fill=overlay_color,
            outline="",
            stipple="gray50",
            tags="crop_overlay"
        )

        self.preview_canvas.create_rectangle(
            self.crop_right,
            self.crop_top,
            canvas_width,
            self.crop_bottom,
            fill=overlay_color,
            outline="",
            stipple="gray50",
            tags="crop_overlay"
        )

        self.preview_canvas.create_rectangle(
            self.crop_left,
            self.crop_top,
            self.crop_right,
            self.crop_bottom,
            outline="#29d9a4",
            width=3,
            tags="crop_border"
        )

        one_third_x = (
            self.crop_display_width / 3
        )

        one_third_y = (
            self.crop_display_height / 3
        )

        for index in (1, 2):
            x = (
                self.crop_left
                + one_third_x * index
            )

            self.preview_canvas.create_line(
                x,
                self.crop_top,
                x,
                self.crop_bottom,
                fill="#ffffff",
                width=1,
                dash=(4, 4),
                tags="crop_grid"
            )

            y = (
                self.crop_top
                + one_third_y * index
            )

            self.preview_canvas.create_line(
                self.crop_left,
                y,
                self.crop_right,
                y,
                fill="#ffffff",
                width=1,
                dash=(4, 4),
                tags="crop_grid"
            )

    def start_drag(self, event):
        if self.original_image is None:
            return

        self.drag_start_x = event.x
        self.drag_start_y = event.y

        self.image_start_offset_x = (
            self.crop_offset_x
        )

        self.image_start_offset_y = (
            self.crop_offset_y
        )


    def drag_image(self, event):
        if self.original_image is None:
            return

        delta_x = event.x - self.drag_start_x
        delta_y = event.y - self.drag_start_y

        self.crop_offset_x = (
            self.image_start_offset_x
            + delta_x
        )

        self.crop_offset_y = (
            self.image_start_offset_y
            + delta_y
        )

        self.update_image_preview()


    def stop_drag(self, event):
        if self.original_image is None:
            return

        self.update_image_preview()

    def on_zoom_changed(self, value):
        if self.original_image is None:
            return

        self.crop_zoom = float(value)

        zoom_percent = round(
            self.crop_zoom * 100
        )

        self.zoom_value_label.configure(
            text=f"{zoom_percent}%"
        )

        self.update_image_preview()


    def reset_crop(self):
        self.crop_zoom = 1.0
        self.crop_offset_x = 0.0
        self.crop_offset_y = 0.0

        self.zoom_var.set(1.0)

        self.zoom_value_label.configure(
            text="100%"
        )

        self.update_image_preview()

    def render_cropped_image(self):
        if self.original_image is None:
            return None

        canvas_width = int(
            self.setup_data["width"]
        )

        canvas_height = int(
            self.setup_data["height"]
        )

        source_width = self.original_image.width
        source_height = self.original_image.height

        base_scale = max(
            canvas_width / source_width,
            canvas_height / source_height
        )

        final_scale = (
            base_scale * self.crop_zoom
        )

        rendered_width = max(
            int(source_width * final_scale),
            1
        )

        rendered_height = max(
            int(source_height * final_scale),
            1
        )

        resized = self.original_image.resize(
            (
                rendered_width,
                rendered_height
            ),
            Image.LANCZOS
        )

        preview_scale_x = (
            canvas_width
            / self.crop_display_width
        )

        preview_scale_y = (
            canvas_height
            / self.crop_display_height
        )

        final_offset_x = (
            self.crop_offset_x
            * preview_scale_x
        )

        final_offset_y = (
            self.crop_offset_y
            * preview_scale_y
        )

        left = int(
            (
                rendered_width - canvas_width
            ) / 2
            - final_offset_x
        )

        top = int(
            (
                rendered_height - canvas_height
            ) / 2
            - final_offset_y
        )

        left = max(
            0,
            min(
                left,
                rendered_width - canvas_width
            )
        )

        top = max(
            0,
            min(
                top,
                rendered_height - canvas_height
            )
        )

        return resized.crop(
            (
                left,
                top,
                left + canvas_width,
                top + canvas_height
            )
        )

    def go_back(self):
        if self.on_back:
            self.on_back()