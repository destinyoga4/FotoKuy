import math
import tkinter as tk

import customtkinter as ctk
from PIL import Image, ImageDraw, ImageTk

from ui.theme import (
    BG_DARK,
    HOME_SUB_DARK,
    HOME_TEXT_DARK,
    YELLOW,
    _draw_cute_camera,
    render_glossy_button_image,
    render_home_background,
    render_underline_accent,
)


class HomePage(ctk.CTkFrame):
    """Halaman utama FotoSkuy tema laut cerah dengan tata letak DPI-safe & kartu mode glossy."""

    def __init__(self, parent, on_solo=None, on_together=None):
        super().__init__(parent, fg_color=BG_DARK, corner_radius=0)

        self.on_solo = on_solo
        self.on_together = on_together

        self._resize_after = None
        self._last_size = (0, 0)
        self._bg_tk = None
        self._cam_tk = None
        self._underline_tk = None
        self._pill_tk = None
        self._solo_normal_tk = None
        self._solo_hover_tk = None
        self._together_normal_tk = None
        self._together_hover_tk = None
        self._solo_hovered = False
        self._together_hovered = False
        self._solo_img_id = None
        self._together_img_id = None
        self._solo_rect = (0, 0, 0, 0)
        self._together_rect = (0, 0, 0, 0)

        self.build_ui()

    def build_ui(self):
        self.canvas = tk.Canvas(
            self,
            bg=BG_DARK,
            highlightthickness=0,
            bd=0,
        )
        self.canvas.pack(fill="both", expand=True)

        self.canvas.bind("<Configure>", self._on_resize)
        self.canvas.bind("<Motion>", self._on_motion)
        self.canvas.bind("<Leave>", self._on_leave)
        self.canvas.bind("<Button-1>", self._on_click)
        self.bind("<Destroy>", self._on_destroy, add="+")

        self.after(15, self._render_scene)

    def _on_resize(self, _event=None):
        if self._resize_after is not None:
            try:
                self.after_cancel(self._resize_after)
            except tk.TclError:
                pass
        self._resize_after = self.after(70, self._render_scene)

    def _on_destroy(self, event=None):
        if event is not None and event.widget is not self:
            return
        if self._resize_after is not None:
            try:
                self.after_cancel(self._resize_after)
            except tk.TclError:
                pass
            self._resize_after = None

    @staticmethod
    def _render_question_pill(width: int, height: int) -> Image.Image:
        s = 2
        W, H = width * s, height * s
        img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.rounded_rectangle(
            (3, 3, W - 4, H - 4),
            radius=H // 2 - 2,
            fill=(208, 230, 255, 224),
            outline=(132, 182, 255, 245),
            width=4,
        )
        return img.resize((width, height), Image.LANCZOS)

    @staticmethod
    def _render_logo_camera(cam_w: int) -> Image.Image:
        canvas_w = int(cam_w * 1.45)
        canvas_h = int(cam_w * 1.2)
        img = Image.new("RGBA", (canvas_w, canvas_h), (0, 0, 0, 0))
        _draw_cute_camera(img, canvas_w // 2, int(canvas_h * 0.56), cam_w, 13, outline_only=False)
        return img

    def _draw_canvas_burst(self, cx: float, cy: float, angles_deg: tuple[float, ...], length: float, width: float):
        for ang_deg in angles_deg:
            rad = math.radians(ang_deg)
            self.canvas.create_line(
                cx + math.cos(rad) * (length * 0.35),
                cy + math.sin(rad) * (length * 0.35),
                cx + math.cos(rad) * (length * 1.25),
                cy + math.sin(rad) * (length * 1.25),
                fill=YELLOW,
                width=width,
                capstyle="round",
            )

    def _render_scene(self):
        self._resize_after = None
        try:
            if not self.winfo_exists() or not self.canvas.winfo_exists():
                return
        except tk.TclError:
            return

        w = max(self.canvas.winfo_width(), 1)
        h = max(self.canvas.winfo_height(), 1)
        if w < 120 or h < 120:
            w, h = 1200, 750

        size_key = (w, h)
        if size_key == self._last_size and self._bg_tk is not None:
            return
        self._last_size = size_key

        scale = max(0.68, min(1.18, min(w / 1200.0, h / 720.0)))

        # 1. Background tema laut cerah (di-cache di ui.theme)
        self._bg_tk = ImageTk.PhotoImage(render_home_background(w, h), master=self)

        # 2. Aset ikon kamera logo + garis bawah kuning + pil pertanyaan
        cam_w = max(50, int(76 * scale))
        self._cam_tk = ImageTk.PhotoImage(self._render_logo_camera(cam_w), master=self)
        self._underline_tk = ImageTk.PhotoImage(
            render_underline_accent(max(130, int(196 * scale)), max(12, int(18 * scale))),
            master=self,
        )

        # 3. Kartu SOLO & PLAY TOGETHER glossy
        card_w = max(240, min(370, int(336 * scale)))
        card_h = max(148, min(215, int(194 * scale)))
        card_gap = max(20, int(30 * scale))
        radius = max(18, int(26 * scale))

        self._solo_normal_tk = ImageTk.PhotoImage(
            render_glossy_button_image(
                card_w, card_h, (66, 168, 255), (20, 108, 255), (150, 212, 255), radius=radius
            ),
            master=self,
        )
        self._solo_hover_tk = ImageTk.PhotoImage(
            render_glossy_button_image(
                card_w, card_h, (94, 186, 255), (38, 130, 255), (214, 238, 255), radius=radius
            ),
            master=self,
        )
        self._together_normal_tk = ImageTk.PhotoImage(
            render_glossy_button_image(
                card_w, card_h, (255, 118, 164), (244, 54, 116), (255, 178, 206), radius=radius
            ),
            master=self,
        )
        self._together_hover_tk = ImageTk.PhotoImage(
            render_glossy_button_image(
                card_w, card_h, (255, 144, 182), (255, 76, 136), (255, 214, 230), radius=radius
            ),
            master=self,
        )

        # 4. Gambar ulang seluruh elemen secara DPI-safe menggunakan bbox teks asli
        c = self.canvas
        c.delete("all")
        c.create_image(0, 0, anchor="nw", image=self._bg_tk)

        cx = w // 2

        # Judul "FotoSkuy" + kamera miring di sebelah kiri + garis lengkung kuning tepat di bawahnya
        brand_y = int(h * 0.165)
        brand_id = c.create_text(
            cx + int(42 * scale),
            brand_y,
            text="FotoSkuy",
            font=("Segoe UI", max(26, int(44 * scale)), "bold"),
            fill=HOME_TEXT_DARK,
        )
        bb = c.bbox(brand_id)
        if bb:
            cam_cx = bb[0] - int(cam_w * 0.62)
            c.create_image(cam_cx, brand_y, image=self._cam_tk)
            self._draw_canvas_burst(
                cam_cx + int(cam_w * 0.44),
                brand_y - int(cam_w * 0.36),
                (-66, -40, -14),
                max(10, 15 * scale),
                max(3, 4 * scale),
            )
            c.create_image((bb[0] + bb[2]) // 2, bb[3] + int(4 * scale), image=self._underline_tk)

        # "Welcome to FotoSkuy!" + burst kuning tepat di kiri & kanan teks
        welcome_y = int(h * 0.315)
        welcome_id = c.create_text(
            cx,
            welcome_y,
            text="Welcome to FotoSkuy!",
            font=("Segoe UI", max(19, int(29 * scale)), "bold"),
            fill=HOME_TEXT_DARK,
        )
        wb = c.bbox(welcome_id)
        if wb:
            self._draw_canvas_burst(wb[0] - 18, welcome_y, (162, 194), max(14, 22 * scale), max(4, 5 * scale))
            self._draw_canvas_burst(wb[2] + 18, welcome_y, (-14, 18), max(14, 22 * scale), max(4, 5 * scale))

        # Subtitle
        c.create_text(
            cx,
            int(h * 0.382),
            text="Software Photobooth terseru sedunia.",
            font=("Segoe UI", max(11, int(14 * scale)), "bold"),
            fill=HOME_SUB_DARK,
        )

        # Pill pertanyaan (ukuran menyesuaikan teks asli agar tidak pernah kepotong di DPI 125/150%)
        pill_y = int(h * 0.455)
        q_id = c.create_text(
            cx,
            pill_y,
            text="Apakah anda ingin foto sendiri atau bersama teman?",
            font=("Segoe UI", max(10, int(13 * scale)), "bold"),
            fill=HOME_TEXT_DARK,
        )
        qb = c.bbox(q_id)
        if qb:
            pill_w = min(w - 60, (qb[2] - qb[0]) + int(64 * scale))
            pill_h = max(36, (qb[3] - qb[1]) + int(18 * scale))
            self._pill_tk = ImageTk.PhotoImage(self._render_question_pill(pill_w, pill_h), master=self)
            pill_id = c.create_image(cx, pill_y, image=self._pill_tk)
            c.tag_lower(pill_id, q_id)

        # Dua kartu mode besar
        cards_cy = int(h * 0.675)
        solo_cx = cx - (card_w // 2 + card_gap // 2)
        together_cx = cx + (card_w // 2 + card_gap // 2)

        self._solo_rect = (
            solo_cx - card_w // 2,
            cards_cy - card_h // 2,
            solo_cx + card_w // 2,
            cards_cy + card_h // 2,
        )
        self._together_rect = (
            together_cx - card_w // 2,
            cards_cy - card_h // 2,
            together_cx + card_w // 2,
            cards_cy + card_h // 2,
        )

        # Kartu SOLO
        self._solo_img_id = c.create_image(
            solo_cx,
            cards_cy,
            image=self._solo_hover_tk if self._solo_hovered else self._solo_normal_tk,
        )
        c.create_text(
            solo_cx,
            cards_cy - int(card_h * 0.22),
            text="📸",
            font=("Segoe UI", max(18, int(28 * scale))),
            fill="#ffffff",
        )
        c.create_text(
            solo_cx,
            cards_cy + int(card_h * 0.05),
            text="SOLO",
            font=("Segoe UI", max(18, int(27 * scale)), "bold"),
            fill="#ffffff",
        )
        c.create_text(
            solo_cx,
            cards_cy + int(card_h * 0.28),
            text="Foto Sendiri  •  Pilih Template & Pose",
            font=("Segoe UI", max(9, int(11 * scale)), "bold"),
            fill="#e4f2ff",
        )

        # Kartu PLAY TOGETHER
        self._together_img_id = c.create_image(
            together_cx,
            cards_cy,
            image=self._together_hover_tk if self._together_hovered else self._together_normal_tk,
        )
        c.create_text(
            together_cx,
            cards_cy - int(card_h * 0.22),
            text="👥",
            font=("Segoe UI", max(18, int(28 * scale))),
            fill="#ffffff",
        )
        c.create_text(
            together_cx,
            cards_cy + int(card_h * 0.05),
            text="PLAY TOGETHER",
            font=("Segoe UI", max(16, int(22 * scale)), "bold"),
            fill="#ffffff",
        )
        c.create_text(
            together_cx,
            cards_cy + int(card_h * 0.28),
            text="Foto Bareng Online  •  Mode Split-2",
            font=("Segoe UI", max(9, int(11 * scale)), "bold"),
            fill="#ffe5ef",
        )

    @staticmethod
    def _point_in_rect(x: int, y: int, rect: tuple[int, int, int, int]) -> bool:
        return rect[0] <= x <= rect[2] and rect[1] <= y <= rect[3]

    def _set_hover_state(self, solo: bool, together: bool):
        if solo != self._solo_hovered:
            self._solo_hovered = solo
            if self._solo_img_id is not None:
                self.canvas.itemconfigure(
                    self._solo_img_id,
                    image=self._solo_hover_tk if solo else self._solo_normal_tk,
                )
        if together != self._together_hovered:
            self._together_hovered = together
            if self._together_img_id is not None:
                self.canvas.itemconfigure(
                    self._together_img_id,
                    image=self._together_hover_tk if together else self._together_normal_tk,
                )
        self.canvas.configure(cursor="hand2" if (solo or together) else "")

    def _on_motion(self, event):
        in_solo = self._point_in_rect(event.x, event.y, self._solo_rect)
        in_together = self._point_in_rect(event.x, event.y, self._together_rect)
        self._set_hover_state(in_solo, in_together)

    def _on_leave(self, _event=None):
        self._set_hover_state(False, False)

    def _on_click(self, event):
        if self._point_in_rect(event.x, event.y, self._solo_rect):
            self.handle_solo()
        elif self._point_in_rect(event.x, event.y, self._together_rect):
            self.handle_together()

    def handle_solo(self):
        if self.on_solo:
            self.on_solo()

    def handle_together(self):
        if self.on_together:
            self.on_together()
