import json
import os
import re
import shutil
import tkinter as tk

import customtkinter as ctk

from tkinter import messagebox
from PIL import Image, ImageTk
from ui.theme import bind_smooth_scroll


class TemplateSlotEditorPage(ctk.CTkFrame):
    def __init__(
        self,
        parent,
        editor_data,
        on_back=None,
        on_saved=None
    ):
        super().__init__(
            parent,
            fg_color="#070e1c"
        )

        self.editor_data = editor_data
        self.on_back = on_back
        self.on_saved = on_saved

        self.output_width = int(
            editor_data["width"]
        )

        self.output_height = int(
            editor_data["height"]
        )

        self.background_path = editor_data[
            "cropped_image_path"
        ]

        self.background_image = None
        self.background_tk_image = None

        self.canvas_scale = 1.0
        self.canvas_origin_x = 0
        self.canvas_origin_y = 0

        self.slots = []
        self.selected_slot_id = None
        self.next_slot_number = 1

        self.drag_start_x = 0
        self.drag_start_y = 0
        self.drag_slot_start_x = 0
        self.drag_slot_start_y = 0

        self.slot_width_var = ctk.StringVar(
            value="300"
        )

        self.slot_height_var = ctk.StringVar(
            value="300"
        )

        self.build_ui()
        self.load_background()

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
            text="Atur Slot Foto",
            font=("Segoe UI", 24, "bold"),
            text_color="#f4f7fb"
        ).pack(anchor="w")

        self.save_button = ctk.CTkButton(
            header,
            text="SIMPAN TEMPLATE",
            width=180,
            height=42,
            corner_radius=10,
            fg_color="#29d9a4",
            hover_color="#2bbf9d",
            text_color="#07111d",
            font=("Segoe UI", 13, "bold"),
            command=self.save_template
        )
        self.save_button.pack(
            side="right",
            padx=24,
            pady=20
        )

    def build_content(self):
        content = ctk.CTkFrame(
            self,
            fg_color="transparent"
        )
        content.pack(
            fill="both",
            expand=True,
            padx=35,
            pady=25
        )

        content.grid_columnconfigure(
            0,
            weight=0,
            minsize=320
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
        self.build_canvas_panel(content)

    def build_control_panel(self, parent):
        self.control_panel = ctk.CTkScrollableFrame(
            parent,
            width=310,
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

        ctk.CTkLabel(
            self.control_panel,
            text="4. Atur Slot Foto",
            font=("Segoe UI", 21, "bold"),
            text_color="#f4f7fb"
        ).pack(
            anchor="w",
            padx=22,
            pady=(25, 8)
        )

        ctk.CTkLabel(
            self.control_panel,
            text=(
                "Slot adalah area tempat hasil foto "
                "akan ditempelkan pada template."
            ),
            font=("Segoe UI", 12),
            text_color="#91a2bb",
            wraplength=250,
            justify="left"
        ).pack(
            anchor="w",
            padx=22,
            pady=(0, 20)
        )

        info_card = ctk.CTkFrame(
            self.control_panel,
            fg_color="#111f38",
            corner_radius=14,
            border_width=1,
            border_color="#1e3356"
        )
        info_card.pack(
            fill="x",
            padx=18,
            pady=(0, 18)
        )

        ctk.CTkLabel(
            info_card,
            text="Ukuran template",
            font=("Segoe UI", 11),
            text_color="#91a2bb"
        ).pack(
            anchor="w",
            padx=15,
            pady=(13, 2)
        )

        ctk.CTkLabel(
            info_card,
            text=(
                f"{self.output_width} × "
                f"{self.output_height} px"
            ),
            font=("Segoe UI", 13, "bold"),
            text_color="#f4f7fb"
        ).pack(
            anchor="w",
            padx=15,
            pady=(0, 12)
        )

        self.slot_count_label = ctk.CTkLabel(
            info_card,
            text="Jumlah slot: 0",
            font=("Segoe UI", 12, "bold"),
            text_color="#29d9a4"
        )
        self.slot_count_label.pack(
            anchor="w",
            padx=15,
            pady=(0, 13)
        )

        ctk.CTkLabel(
            self.control_panel,
            text="Ukuran slot baru",
            font=("Segoe UI", 13, "bold"),
            text_color="#f4f7fb"
        ).pack(
            anchor="w",
            padx=22,
            pady=(0, 8)
        )

        size_row = ctk.CTkFrame(
            self.control_panel,
            fg_color="transparent"
        )
        size_row.pack(
            fill="x",
            padx=18,
            pady=(0, 12)
        )

        size_row.grid_columnconfigure(0, weight=1)
        size_row.grid_columnconfigure(1, weight=0)
        size_row.grid_columnconfigure(2, weight=1)

        self.slot_width_entry = ctk.CTkEntry(
            size_row,
            textvariable=self.slot_width_var,
            placeholder_text="Lebar",
            justify="center",
            height=40,
            fg_color="#111f38",
            border_color="#1e3356"
        )
        self.slot_width_entry.grid(
            row=0,
            column=0,
            sticky="ew"
        )

        ctk.CTkLabel(
            size_row,
            text="×",
            font=("Segoe UI", 18, "bold"),
            text_color="#91a2bb"
        ).grid(
            row=0,
            column=1,
            padx=8
        )

        self.slot_height_entry = ctk.CTkEntry(
            size_row,
            textvariable=self.slot_height_var,
            placeholder_text="Tinggi",
            justify="center",
            height=40,
            fg_color="#111f38",
            border_color="#1e3356"
        )
        self.slot_height_entry.grid(
            row=0,
            column=2,
            sticky="ew"
        )

        add_slot_button = ctk.CTkButton(
            self.control_panel,
            text="+ TAMBAH SLOT FOTO",
            height=46,
            corner_radius=11,
            fg_color="#29d9a4",
            hover_color="#2bbf9d",
            text_color="#07111d",
            font=("Segoe UI", 13, "bold"),
            command=self.add_slot
        )
        add_slot_button.pack(
            fill="x",
            padx=18,
            pady=(0, 14)
        )

        ctk.CTkLabel(
            self.control_panel,
            text="Slot terpilih",
            font=("Segoe UI", 13, "bold"),
            text_color="#f4f7fb"
        ).pack(
            anchor="w",
            padx=22,
            pady=(8, 8)
        )

        self.selected_slot_label = ctk.CTkLabel(
            self.control_panel,
            text="Belum ada slot yang dipilih",
            font=("Segoe UI", 11),
            text_color="#91a2bb",
            wraplength=250,
            justify="left"
        )
        self.selected_slot_label.pack(
            anchor="w",
            padx=22,
            pady=(0, 12)
        )

        selected_size_row = ctk.CTkFrame(
            self.control_panel,
            fg_color="transparent"
        )
        selected_size_row.pack(
            fill="x",
            padx=18,
            pady=(0, 12)
        )

        selected_size_row.grid_columnconfigure(
            0,
            weight=1
        )
        selected_size_row.grid_columnconfigure(
            1,
            weight=1
        )

        self.selected_width_entry = ctk.CTkEntry(
            selected_size_row,
            placeholder_text="Lebar",
            justify="center",
            height=38,
            fg_color="#111f38",
            border_color="#1e3356"
        )
        self.selected_width_entry.grid(
            row=0,
            column=0,
            padx=(0, 5),
            sticky="ew"
        )

        self.selected_height_entry = ctk.CTkEntry(
            selected_size_row,
            placeholder_text="Tinggi",
            justify="center",
            height=38,
            fg_color="#111f38",
            border_color="#1e3356"
        )
        self.selected_height_entry.grid(
            row=0,
            column=1,
            padx=(5, 0),
            sticky="ew"
        )

        update_size_button = ctk.CTkButton(
            self.control_panel,
            text="Terapkan Ukuran",
            height=38,
            fg_color="#182b4d",
            hover_color="#1e3356",
            command=self.update_selected_slot_size
        )
        update_size_button.pack(
            fill="x",
            padx=18,
            pady=(0, 8)
        )

        delete_slot_button = ctk.CTkButton(
            self.control_panel,
            text="HAPUS SLOT TERPILIH",
            height=40,
            fg_color="#f54b7e",
            hover_color="#ff7f96",
            command=self.delete_selected_slot
        )
        delete_slot_button.pack(
            fill="x",
            padx=18,
            pady=(0, 18)
        )

        ctk.CTkLabel(
            self.control_panel,
            text=(
                "Cara menggunakan:\n"
                "1. Tambahkan slot.\n"
                "2. Klik slot untuk memilih.\n"
                "3. Drag slot ke posisi yang diinginkan.\n"
                "4. Atur ukuran dari panel kiri."
            ),
            font=("Segoe UI", 11),
            text_color="#91a2bb",
            wraplength=250,
            justify="left"
        ).pack(
            anchor="w",
            padx=22,
            pady=(5, 25)
        )

    def build_canvas_panel(self, parent):
        canvas_panel = ctk.CTkFrame(
            parent,
            fg_color="#0c172b",
            corner_radius=18,
            border_width=1,
            border_color="#1e3356"
        )
        canvas_panel.grid(
            row=0,
            column=1,
            sticky="nsew"
        )

        ctk.CTkLabel(
            canvas_panel,
            text="PREVIEW SLOT FOTO",
            font=("Segoe UI", 12, "bold"),
            text_color="#29d9a4"
        ).pack(
            pady=(20, 3)
        )

        ctk.CTkLabel(
            canvas_panel,
            text=(
                "Drag kotak slot untuk mengatur posisinya"
            ),
            font=("Segoe UI", 11),
            text_color="#91a2bb"
        ).pack(
            pady=(0, 12)
        )

        self.canvas = tk.Canvas(
            canvas_panel,
            bg="#07101f",
            highlightthickness=0,
            bd=0
        )
        self.canvas.pack(
            fill="both",
            expand=True,
            padx=25,
            pady=(0, 25)
        )

        self.canvas.bind(
            "<Configure>",
            self.on_canvas_resize
        )

        self.canvas.bind(
            "<ButtonPress-1>",
            self.on_canvas_press
        )

        self.canvas.bind(
            "<B1-Motion>",
            self.on_canvas_drag
        )

        self.canvas.bind(
            "<ButtonRelease-1>",
            self.on_canvas_release
        )

    def load_background(self):
        if not os.path.exists(self.background_path):
            messagebox.showerror(
                "Gambar tidak ditemukan",
                f"File hasil crop tidak ditemukan:\n"
                f"{self.background_path}"
            )
            return

        try:
            self.background_image = Image.open(
                self.background_path
            ).convert("RGBA")

            self.after(
                100,
                self.redraw_canvas
            )

        except Exception as error:
            messagebox.showerror(
                "Gambar gagal dibuka",
                str(error)
            )

    def on_canvas_resize(self, event=None):
        if not hasattr(self, "_resize_after"):
            self._resize_after = None

        if self._resize_after is not None:
            try:
                self.after_cancel(
                    self._resize_after
                )
            except Exception:
                pass

        self._resize_after = self.after(
            100,
            self.redraw_canvas
        )

    def calculate_canvas_transform(self):
        canvas_width = max(
            self.canvas.winfo_width(),
            2
        )

        canvas_height = max(
            self.canvas.winfo_height(),
            2
        )

        available_width = max(
            canvas_width - 40,
            1
        )

        available_height = max(
            canvas_height - 40,
            1
        )

        self.canvas_scale = min(
            available_width / self.output_width,
            available_height / self.output_height
        )

        display_width = (
            self.output_width * self.canvas_scale
        )

        display_height = (
            self.output_height * self.canvas_scale
        )

        self.canvas_origin_x = (
            canvas_width - display_width
        ) / 2

        self.canvas_origin_y = (
            canvas_height - display_height
        ) / 2

        return (
            int(display_width),
            int(display_height)
        )

    def redraw_canvas(self):
        if self.background_image is None:
            return

        display_width, display_height = (
            self.calculate_canvas_transform()
        )

        resized_background = (
            self.background_image.resize(
                (
                    max(display_width, 1),
                    max(display_height, 1)
                ),
                Image.LANCZOS
            )
        )

        self.background_tk_image = ImageTk.PhotoImage(
            resized_background
        )

        self.canvas.delete("all")

        self.canvas.create_image(
            self.canvas_origin_x,
            self.canvas_origin_y,
            image=self.background_tk_image,
            anchor="nw",
            tags="background"
        )

        for slot in self.slots:
            self.draw_slot(slot)

    def draw_slot(self, slot):
        left = (
            self.canvas_origin_x
            + slot["x"] * self.canvas_scale
        )

        top = (
            self.canvas_origin_y
            + slot["y"] * self.canvas_scale
        )

        right = left + (
            slot["width"] * self.canvas_scale
        )

        bottom = top + (
            slot["height"] * self.canvas_scale
        )

        is_selected = (
            slot["id"] == self.selected_slot_id
        )

        outline_color = (
            "#f6b756"
            if is_selected
            else "#29d9a4"
        )

        outline_width = (
            4
            if is_selected
            else 3
        )

        self.canvas.create_rectangle(
            left,
            top,
            right,
            bottom,
            fill="#29d9a4",
            stipple="gray50",
            outline=outline_color,
            width=outline_width,
            tags=(
                "slot",
                slot["id"]
            )
        )

        self.canvas.create_text(
            (left + right) / 2,
            (top + bottom) / 2,
            text=f"FOTO {slot['order']}",
            fill="#ffffff",
            font=("Segoe UI", 13, "bold"),
            tags=(
                "slot",
                slot["id"]
            )
        )

    def add_slot(self):
        try:
            slot_width = int(
                self.slot_width_var.get()
            )

            slot_height = int(
                self.slot_height_var.get()
            )

        except ValueError:
            messagebox.showwarning(
                "Ukuran tidak valid",
                "Lebar dan tinggi slot harus berupa angka."
            )
            return

        if slot_width < 50 or slot_height < 50:
            messagebox.showwarning(
                "Slot terlalu kecil",
                "Ukuran slot minimal 50 × 50 piksel."
            )
            return

        if (
            slot_width > self.output_width
            or slot_height > self.output_height
        ):
            messagebox.showwarning(
                "Slot terlalu besar",
                "Ukuran slot tidak boleh melebihi kanvas."
            )
            return

        slot_id = f"slot_{self.next_slot_number}"

        slot = {
            "id": slot_id,
            "order": self.next_slot_number,
            "x": (
                self.output_width - slot_width
            ) // 2,
            "y": (
                self.output_height - slot_height
            ) // 2,
            "width": slot_width,
            "height": slot_height
        }

        self.slots.append(slot)
        self.next_slot_number += 1

        self.select_slot(slot_id)
        self.update_slot_count()
        self.redraw_canvas()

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

        self.selected_slot_label.configure(
            text=(
                f"Foto {slot['order']}\n"
                f"Posisi: {slot['x']}, {slot['y']}\n"
                f"Ukuran: {slot['width']} × "
                f"{slot['height']} px"
            ),
            text_color="#f4f7fb"
        )

        self.selected_width_entry.delete(
            0,
            "end"
        )

        self.selected_width_entry.insert(
            0,
            str(slot["width"])
        )

        self.selected_height_entry.delete(
            0,
            "end"
        )

        self.selected_height_entry.insert(
            0,
            str(slot["height"])
        )

        self.redraw_canvas()

    def canvas_to_template_position(
        self,
        canvas_x,
        canvas_y
    ):
        template_x = (
            canvas_x - self.canvas_origin_x
        ) / self.canvas_scale

        template_y = (
            canvas_y - self.canvas_origin_y
        ) / self.canvas_scale

        return template_x, template_y

    def get_slot_at_position(
        self,
        canvas_x,
        canvas_y
    ):
        template_x, template_y = (
            self.canvas_to_template_position(
                canvas_x,
                canvas_y
            )
        )

        for slot in reversed(self.slots):
            if (
                slot["x"]
                <= template_x
                <= slot["x"] + slot["width"]
                and slot["y"]
                <= template_y
                <= slot["y"] + slot["height"]
            ):
                return slot

        return None

    def on_canvas_press(self, event):
        slot = self.get_slot_at_position(
            event.x,
            event.y
        )

        if slot is None:
            self.selected_slot_id = None

            self.selected_slot_label.configure(
                text="Belum ada slot yang dipilih",
                text_color="#91a2bb"
            )

            self.redraw_canvas()
            return

        self.select_slot(slot["id"])

        self.drag_start_x = event.x
        self.drag_start_y = event.y

        self.drag_slot_start_x = slot["x"]
        self.drag_slot_start_y = slot["y"]

    def on_canvas_drag(self, event):
        if self.selected_slot_id is None:
            return

        slot = self.find_slot(
            self.selected_slot_id
        )

        if slot is None:
            return

        delta_canvas_x = (
            event.x - self.drag_start_x
        )

        delta_canvas_y = (
            event.y - self.drag_start_y
        )

        delta_template_x = (
            delta_canvas_x / self.canvas_scale
        )

        delta_template_y = (
            delta_canvas_y / self.canvas_scale
        )

        new_x = int(
            self.drag_slot_start_x
            + delta_template_x
        )

        new_y = int(
            self.drag_slot_start_y
            + delta_template_y
        )

        max_x = (
            self.output_width
            - slot["width"]
        )

        max_y = (
            self.output_height
            - slot["height"]
        )

        slot["x"] = max(
            0,
            min(
                new_x,
                max_x
            )
        )

        slot["y"] = max(
            0,
            min(
                new_y,
                max_y
            )
        )

        self.selected_slot_label.configure(
            text=(
                f"Foto {slot['order']}\n"
                f"Posisi: {slot['x']}, {slot['y']}\n"
                f"Ukuran: {slot['width']} × "
                f"{slot['height']} px"
            )
        )

        self.redraw_canvas()

    def on_canvas_release(self, event):
        if self.selected_slot_id is not None:
            self.select_slot(
                self.selected_slot_id
            )

    def update_selected_slot_size(self):
        if self.selected_slot_id is None:
            messagebox.showwarning(
                "Belum ada slot terpilih",
                "Klik salah satu slot terlebih dahulu."
            )
            return

        slot = self.find_slot(
            self.selected_slot_id
        )

        if slot is None:
            return

        try:
            new_width = int(
                self.selected_width_entry.get()
            )

            new_height = int(
                self.selected_height_entry.get()
            )

        except ValueError:
            messagebox.showwarning(
                "Ukuran tidak valid",
                "Lebar dan tinggi harus berupa angka."
            )
            return

        if new_width < 50 or new_height < 50:
            messagebox.showwarning(
                "Slot terlalu kecil",
                "Ukuran slot minimal 50 × 50 piksel."
            )
            return

        if (
            new_width > self.output_width
            or new_height > self.output_height
        ):
            messagebox.showwarning(
                "Slot terlalu besar",
                "Ukuran slot tidak boleh melebihi kanvas."
            )
            return

        slot["width"] = new_width
        slot["height"] = new_height

        slot["x"] = min(
            slot["x"],
            self.output_width - new_width
        )

        slot["y"] = min(
            slot["y"],
            self.output_height - new_height
        )

        self.select_slot(
            slot["id"]
        )

    def delete_selected_slot(self):
        if self.selected_slot_id is None:
            messagebox.showwarning(
                "Belum ada slot terpilih",
                "Klik slot yang ingin dihapus."
            )
            return

        self.slots = [
            slot
            for slot in self.slots
            if slot["id"] != self.selected_slot_id
        ]

        self.reorder_slots()

        self.selected_slot_id = None

        self.selected_slot_label.configure(
            text="Belum ada slot yang dipilih",
            text_color="#91a2bb"
        )

        self.update_slot_count()
        self.redraw_canvas()

    def reorder_slots(self):
        for index, slot in enumerate(
            self.slots,
            start=1
        ):
            slot["order"] = index
            slot["id"] = f"slot_{index}"

        self.next_slot_number = (
            len(self.slots) + 1
        )

    def update_slot_count(self):
        self.slot_count_label.configure(
            text=f"Jumlah slot: {len(self.slots)}"
        )

    def make_folder_name(self, template_name):
        folder_name = template_name.strip().lower()

        folder_name = re.sub(
            r"[^a-z0-9]+",
            "-",
            folder_name
        )

        folder_name = folder_name.strip("-")

        if not folder_name:
            folder_name = "template-baru"

        return folder_name

    def save_template(self):
        if not self.slots:
            messagebox.showwarning(
                "Slot masih kosong",
                "Tambahkan minimal satu slot foto."
            )
            return

        template_name = self.editor_data[
            "name"
        ].strip()

        project_directory = os.path.dirname(
            os.path.dirname(
                os.path.abspath(__file__)
            )
        )

        templates_directory = os.path.join(
            project_directory,
            "assets",
            "templates"
        )

        os.makedirs(
            templates_directory,
            exist_ok=True
        )

        base_folder_name = self.make_folder_name(
            template_name
        )

        folder_name = base_folder_name
        duplicate_number = 2

        template_directory = os.path.join(
            templates_directory,
            folder_name
        )

        while os.path.exists(template_directory):
            folder_name = (
                f"{base_folder_name}-"
                f"{duplicate_number}"
            )

            duplicate_number += 1

            template_directory = os.path.join(
                templates_directory,
                folder_name
            )

        try:
            os.makedirs(
                template_directory,
                exist_ok=False
            )

            overlay_path = os.path.join(
                template_directory,
                "overlay.png"
            )

            thumbnail_path = os.path.join(
                template_directory,
                "thumbnail.png"
            )

            config_path = os.path.join(
                template_directory,
                "config.json"
            )

            overlay_image = Image.open(
                self.background_path
            ).convert("RGBA")

            if overlay_image.size != (
                self.output_width,
                self.output_height
            ):
                overlay_image = overlay_image.resize(
                    (
                        self.output_width,
                        self.output_height
                    ),
                    Image.LANCZOS
                )

            alpha_channel = overlay_image.getchannel("A")

            for slot in self.slots:
                slot_x = int(slot["x"])
                slot_y = int(slot["y"])
                slot_width = int(slot["width"])
                slot_height = int(slot["height"])

                alpha_channel.paste(
                    0,
                    (
                        slot_x,
                        slot_y,
                        slot_x + slot_width,
                        slot_y + slot_height
                    )
                )

            overlay_image.putalpha(alpha_channel)

            overlay_image.save(
                overlay_path,
                format="PNG"
            )

            thumbnail = self.background_image.copy()

            thumbnail = Image.open(
                self.background_path
            ).convert("RGB")

            thumbnail.thumbnail(
                (
                    400,
                    400
                ),
                Image.LANCZOS
            )

            thumbnail.save(
                thumbnail_path,
                format="PNG"
            )


            layout = []

            for slot in self.slots:
                layout.append([
                    int(slot["x"]),
                    int(slot["y"]),
                    int(slot["width"]),
                    int(slot["height"])
                ])

            config_data = {
                "name": template_name,
                "width": self.output_width,
                "height": self.output_height,
                "overlay_path": "overlay.png",
                "thumbnail_path": "thumbnail.png",
                "photo_count": len(layout),
                "layout": layout,
                "draft": False
            }

            with open(
                config_path,
                "w",
                encoding="utf-8"
            ) as config_file:
                json.dump(
                    config_data,
                    config_file,
                    indent=2,
                    ensure_ascii=False
                )

            messagebox.showinfo(
                "Template berhasil disimpan",
                f"Template '{template_name}' "
                f"berhasil disimpan.\n\n"
                f"Jumlah foto: {len(self.slots)}"
            )

            if self.on_saved:
                self.on_saved()

        except Exception as error:
            if os.path.isdir(
                template_directory
            ):
                shutil.rmtree(
                    template_directory,
                    ignore_errors=True
                )

            messagebox.showerror(
                "Gagal menyimpan template",
                f"Template tidak dapat disimpan.\n\n"
                f"{error}"
            )

    def go_back(self):
        if self.on_back:
            self.on_back(
                self.editor_data
            )