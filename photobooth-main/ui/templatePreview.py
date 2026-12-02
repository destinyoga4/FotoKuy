import os
import tkinter as tk
import customtkinter as ctk
from PIL import Image, ImageTk

from ui.theme import (
    ACCENT,
    ACCENT_HOVER,
    BG_CARD,
    BG_DARK,
    BG_MID,
    BG_SURFACE,
    BG_SURFACE_HOVER,
    BORDER,
    BORDER_GLOW,
    CYAN,
    FG_DARK,
    FG_MUTED,
    FG_SOFT,
    FG_TEXT,
    GREEN,
    GREEN_HOVER,
    YELLOW,
    render_brand_camera_icon,
    render_pill_button_image,
    render_underline_accent,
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
        if self._header_resize_after is not None:
            try:
                self.after_cancel(self._header_resize_after)
            except tk.TclError:
                pass
            self._header_resize_after = None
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
        self._header_h = 88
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
        self._underline_tk = ImageTk.PhotoImage(
            render_underline_accent(160, 12),
            master=self,
        )
        self._back_normal_tk = ImageTk.PhotoImage(
            render_pill_button_image(128, 38, hovered=False),
            master=self,
        )
        self._back_hover_tk = ImageTk.PhotoImage(
            render_pill_button_image(128, 38, hovered=True),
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

        bx0, by0 = 24, (h - 38) // 2
        bw, bh = 128, 38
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

        div_x = bx0 + bw + 20
        c.create_line(div_x, 24, div_x, h - 24, fill="#5b8de6", width=1)
        title_id = c.create_text(
            div_x + 22,
            h // 2 - 4,
            text="PREVIEW TEMPLATE",
            anchor="w",
            font=("Segoe UI", 21, "bold"),
            fill=FG_TEXT,
        )
        tb = c.bbox(title_id)
        if tb:
            c.create_image((tb[0] + tb[2]) // 2, tb[3] + 3, image=self._underline_tk)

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
            corner_radius=20,
            border_width=2,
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
                pil_image = Image.open(overlay_path)
                pil_image.thumbnail((620, 540), Image.LANCZOS)

                self.preview_image = ctk.CTkImage(
                    light_image=pil_image,
                    dark_image=pil_image,
                    size=pil_image.size,
                )

                image_label = ctk.CTkLabel(
                    image_panel,
                    text="",
                    image=self.preview_image,
                )
                image_label.pack(
                    expand=True,
                    padx=28,
                    pady=28,
                )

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

    def show_image_error(self, parent, text):
        error_label = ctk.CTkLabel(
            parent,
            text=text,
            font=("Segoe UI", 16),
            text_color=YELLOW,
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
            corner_radius=20,
            border_width=2,
            border_color=BORDER,
        )
        information_panel.grid(
            row=0,
            column=1,
            sticky="nsew",
        )

        template_name = self.template_data.get("name", "Template")
        slot_count = self.get_slot_count()

        ctk.CTkLabel(
            information_panel,
            text="TEMPLATE TERPILIH",
            font=("Segoe UI", 11, "bold"),
            text_color=CYAN,
        ).pack(anchor="w", padx=30, pady=(32, 2))

        ctk.CTkLabel(
            information_panel,
            text=template_name,
            font=("Segoe UI", 28, "bold"),
            text_color=FG_TEXT,
            wraplength=340,
            justify="left",
        ).pack(
            anchor="w",
            padx=30,
            pady=(0, 12),
        )

        is_together = self.mode == "together"
        detail_heading = "Detail Play Together" if is_together else "Detail sesi foto"
        warning_text = (
            f"Room online akan dibuat untuk {slot_count} kali foto bersama "
            "(1 frame split kiri-kanan). Tekan Enter atau tombol di bawah untuk membuat room."
            if is_together
            else f"Kamera akan mengambil {slot_count} foto sesuai jumlah slot pada template."
        )
        button_text = (
            "🌐  BUAT ROOM & GUNAKAN TEMPLATE"
            if is_together
            else "▶  GUNAKAN TEMPLATE"
        )

        detail_card = ctk.CTkFrame(
            information_panel,
            fg_color=BG_MID,
            corner_radius=14,
            border_width=1,
            border_color=BORDER,
        )
        detail_card.pack(fill="x", padx=26, pady=(8, 12))

        ctk.CTkLabel(
            detail_card,
            text=detail_heading,
            font=("Segoe UI", 13, "bold"),
            text_color=GREEN,
        ).pack(
            anchor="w",
            padx=18,
            pady=(14, 8),
        )

        self.create_information_row(detail_card, "Jumlah foto", f"{slot_count} kali")
        if is_together:
            self.create_information_row(detail_card, "Mode kamera", "Split 2 (Host & Guest)")
        self.create_information_row(detail_card, "Filter", "Bisa diganti saat sesi")
        self.create_information_row(detail_card, "Hasil", "Foto komposit dan GIF")
        ctk.CTkLabel(detail_card, text="", height=6).pack()

        warning = ctk.CTkLabel(
            information_panel,
            text=warning_text,
            font=("Segoe UI", 13),
            text_color=FG_SOFT,
            wraplength=340,
            justify="left",
        )
        warning.pack(
            anchor="w",
            padx=30,
            pady=(14, 16),
        )

        use_button = ctk.CTkButton(
            information_panel,
            text=button_text,
            height=54,
            corner_radius=27,
            font=("Segoe UI", 15 if is_together else 16, "bold"),
            fg_color=ACCENT if is_together else GREEN,
            hover_color=ACCENT_HOVER if is_together else GREEN_HOVER,
            text_color=FG_TEXT if is_together else FG_DARK,
            command=self.use_template,
        )
        use_button.pack(
            side="bottom",
            fill="x",
            padx=26,
            pady=26,
        )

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
