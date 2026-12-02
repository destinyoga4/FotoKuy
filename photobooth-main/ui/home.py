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
    get_display_font,
    get_heading_font,
    get_ui_font,
    render_home_background,
    render_home_cta_card,
    render_underline_accent,
)


class HomePage(ctk.CTkFrame):
    """Halaman utama FotoSkuy — 'Playful Pop-Blue' dengan kartu CTA glossy & efek hover lift."""

    HOVER_LIFT_PX = 5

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
            fill=(219, 234, 254, 232),
            outline=(147, 197, 253, 250),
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
            w, h = 1280, 720

        size_key = (w, h)
        if size_key == self._last_size and self._bg_tk is not None:
            return
        self._last_size = size_key

        scale = max(0.72, min(1.25, min(w / 1280.0, h / 720.0)))
        display_font = get_display_font()
        heading_font = get_heading_font()
        ui_font = get_ui_font()

        # 1. Background tema Pop-Blue bergelombang (LRU cached)
        self._bg_tk = ImageTk.PhotoImage(render_home_background(w, h), master=self)

        # 2. Aset ikon kamera logo + garis bawah lengkung kuning
        cam_w = max(52, int(78 * scale))
        self._cam_tk = ImageTk.PhotoImage(self._render_logo_camera(cam_w), master=self)
        self._underline_tk = ImageTk.PhotoImage(
            render_underline_accent(max(138, int(206 * scale)), max(12, int(18 * scale))),
            master=self,
        )

        # 3. Kartu CTA raksasa (Solo Biru & Group Pink) dengan ikon vektor + shadow + glossy sheen
        card_w = max(290, min(440, int(390 * scale)))
        card_h = max(154, min(226, int(196 * scale)))
        card_gap = max(22, int(32 * scale))

        self._solo_normal_tk = ImageTk.PhotoImage(
            render_home_cta_card(card_w, card_h, variant="solo", hovered=False),
            master=self,
        )
        self._solo_hover_tk = ImageTk.PhotoImage(
            render_home_cta_card(card_w, card_h, variant="solo", hovered=True),
            master=self,
        )
        self._together_normal_tk = ImageTk.PhotoImage(
            render_home_cta_card(card_w, card_h, variant="group", hovered=False),
            master=self,
        )
        self._together_hover_tk = ImageTk.PhotoImage(
            render_home_cta_card(card_w, card_h, variant="group", hovered=True),
            master=self,
        )

        # 4. Gambar ulang seluruh elemen secara DPI-safe
        c = self.canvas
        c.delete("all")
        self._solo_hovered = False
        self._together_hovered = False
        c.create_image(0, 0, anchor="nw", image=self._bg_tk)

        cx = w // 2

        # Brand "FotoSkuy" (rounded display font) + kamera miring + swoosh kuning
        brand_y = int(h * 0.165)
        brand_id = c.create_text(
            cx + int(42 * scale),
            brand_y,
            text="FotoSkuy",
            font=(display_font, max(28, int(44 * scale)), "bold"),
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

        # "Welcome to FotoSkuy!" + burst kuning
        welcome_y = int(h * 0.312)
        welcome_id = c.create_text(
            cx,
            welcome_y,
            text="Welcome to FotoSkuy!",
            font=(display_font, max(20, int(29 * scale)), "bold"),
            fill=HOME_TEXT_DARK,
        )
        wb = c.bbox(welcome_id)
        if wb:
            self._draw_canvas_burst(wb[0] - 18, welcome_y, (162, 194), max(14, 22 * scale), max(4, 5 * scale))
            self._draw_canvas_burst(wb[2] + 18, welcome_y, (-14, 18), max(14, 22 * scale), max(4, 5 * scale))

        # Tagline
        c.create_text(
            cx,
            int(h * 0.378),
            text="Software Photobooth terseru sedunia.",
            font=(heading_font, max(11, int(14 * scale)), "bold"),
            fill=HOME_SUB_DARK,
        )

        # Pil pertanyaan
        pill_y = int(h * 0.452)
        q_id = c.create_text(
            cx,
            pill_y,
            text="Apakah anda ingin foto sendiri atau bersama teman?",
            font=(ui_font, max(10, int(13 * scale)), "bold"),
            fill=HOME_TEXT_DARK,
        )
        qb = c.bbox(q_id)
        if qb:
            pill_w = min(w - 60, (qb[2] - qb[0]) + int(68 * scale))
            pill_h = max(36, (qb[3] - qb[1]) + int(18 * scale))
            self._pill_tk = ImageTk.PhotoImage(self._render_question_pill(pill_w, pill_h), master=self)
            pill_id = c.create_image(cx, pill_y, image=self._pill_tk)
            c.tag_lower(pill_id, q_id)

        # Posisi dua kartu CTA besar
        cards_cy = int(h * 0.68)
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

        # ── Kartu 1: SOLO (Biru Royal Glossy) ──
        self._solo_img_id = c.create_image(
            solo_cx,
            cards_cy + 4,
            image=self._solo_normal_tk,
            tags=("solo_group",),
        )
        solo_text_x = solo_cx - card_w // 2 + int(card_w * 0.39)
        solo_top_y = cards_cy - card_h // 2
        c.create_text(
            solo_text_x,
            solo_top_y + int(card_h * 0.22),
            text="SOLO MODE",
            anchor="w",
            font=(ui_font, max(9, int(10 * scale)), "bold"),
            fill="#FEF08A",
            tags=("solo_group",),
        )
        c.create_text(
            solo_text_x,
            solo_top_y + int(card_h * 0.40),
            text="Foto Sendiri",
            anchor="w",
            font=(display_font, max(17, int(23 * scale)), "bold"),
            fill="#FFFFFF",
            tags=("solo_group",),
        )
        c.create_text(
            solo_text_x,
            solo_top_y + int(card_h * 0.57),
            text="Ekspresi bebas • Template & filter",
            anchor="w",
            font=(ui_font, max(9, int(10.5 * scale))),
            fill="#E0F2FE",
            tags=("solo_group",),
        )
        c.create_text(
            solo_text_x + int(card_w * 0.17),
            solo_top_y + int(card_h * 0.805),
            text="Mulai Solo  →",
            anchor="center",
            font=(ui_font, max(9, int(11 * scale)), "bold"),
            fill="#FFFFFF",
            tags=("solo_group",),
        )

        # ── Kartu 2: GROUP / PLAY TOGETHER (Pink-Coral Glossy) ──
        self._together_img_id = c.create_image(
            together_cx,
            cards_cy + 4,
            image=self._together_normal_tk,
            tags=("together_group",),
        )
        tog_text_x = together_cx - card_w // 2 + int(card_w * 0.39)
        tog_top_y = cards_cy - card_h // 2
        c.create_text(
            tog_text_x,
            tog_top_y + int(card_h * 0.22),
            text="GROUP • PLAY TOGETHER",
            anchor="w",
            font=(ui_font, max(9, int(10 * scale)), "bold"),
            fill="#FEF08A",
            tags=("together_group",),
        )
        c.create_text(
            tog_text_x,
            tog_top_y + int(card_h * 0.40),
            text="Foto Bareng Teman",
            anchor="w",
            font=(display_font, max(15, int(20 * scale)), "bold"),
            fill="#FFFFFF",
            tags=("together_group",),
        )
        c.create_text(
            tog_text_x,
            tog_top_y + int(card_h * 0.57),
            text="Split-2 online • Undang via link",
            anchor="w",
            font=(ui_font, max(9, int(10.5 * scale))),
            fill="#FCE7F3",
            tags=("together_group",),
        )
        c.create_text(
            tog_text_x + int(card_w * 0.17),
            tog_top_y + int(card_h * 0.805),
            text="Buat Room  →",
            anchor="center",
            font=(ui_font, max(9, int(11 * scale)), "bold"),
            fill="#FFFFFF",
            tags=("together_group",),
        )

    @staticmethod
    def _point_in_rect(x: int, y: int, rect: tuple[int, int, int, int]) -> bool:
        return rect[0] <= x <= rect[2] and rect[1] <= y <= rect[3]

    def _set_hover_state(self, solo: bool, together: bool):
        if solo != self._solo_hovered:
            self._solo_hovered = solo
            dy = -self.HOVER_LIFT_PX if solo else self.HOVER_LIFT_PX
            self.canvas.move("solo_group", 0, dy)
            if self._solo_img_id is not None:
                self.canvas.itemconfigure(
                    self._solo_img_id,
                    image=self._solo_hover_tk if solo else self._solo_normal_tk,
                )
        if together != self._together_hovered:
            self._together_hovered = together
            dy = -self.HOVER_LIFT_PX if together else self.HOVER_LIFT_PX
            self.canvas.move("together_group", 0, dy)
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
