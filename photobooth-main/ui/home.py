import tkinter as tk

import customtkinter as ctk
from PIL import Image, ImageDraw, ImageTk

from ui.theme import (
    BG_DARK,
    BLUE_LIGHT,
    CYAN,
    FG_MUTED,
    FG_SOFT,
    FG_TEXT,
    render_brand_camera_icon,
    render_home_background,
    render_mode_card_image,
)


class HomePage(ctk.CTkFrame):
    """Halaman utama FotoSkuy bergaya Studio Photobooth biru yang simpel, elegan, dan nyaman."""

    def __init__(self, parent, on_solo=None, on_together=None):
        super().__init__(parent, fg_color=BG_DARK, corner_radius=0)

        self.on_solo = on_solo
        self.on_together = on_together

        self._resize_after = None
        self._last_size = (0, 0)
        self._bg_tk = None
        self._logo_tk = None
        self._eyebrow_pill_tk = None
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
    def _render_eyebrow_pill(width: int, height: int) -> Image.Image:
        s = 2
        W, H = width * s, height * s
        img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.rounded_rectangle(
            (2, 2, W - 3, H - 3),
            radius=H // 2 - 2,
            fill=(16, 33, 62, 225),
            outline=(37, 99, 235, 165),
            width=2,
        )
        return img.resize((width, height), Image.LANCZOS)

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

        scale = max(0.72, min(1.16, min(w / 1200.0, h / 720.0)))

        # 1. Latar Studio Biru Elegan
        self._bg_tk = ImageTk.PhotoImage(render_home_background(w, h), master=self)

        # 2. Emblem lensa geometris minimalis
        logo_size = max(40, int(52 * scale))
        self._logo_tk = ImageTk.PhotoImage(render_brand_camera_icon(logo_size), master=self)

        # 3. Dua kartu mode biru studio yang proporsional dan lapang
        card_w = max(290, min(412, int(376 * scale)))
        card_h = max(232, min(292, int(264 * scale)))
        card_gap = max(22, int(32 * scale))

        self._solo_normal_tk = ImageTk.PhotoImage(
            render_mode_card_image(card_w, card_h, variant="solo", hovered=False),
            master=self,
        )
        self._solo_hover_tk = ImageTk.PhotoImage(
            render_mode_card_image(card_w, card_h, variant="solo", hovered=True),
            master=self,
        )
        self._together_normal_tk = ImageTk.PhotoImage(
            render_mode_card_image(card_w, card_h, variant="together", hovered=False),
            master=self,
        )
        self._together_hover_tk = ImageTk.PhotoImage(
            render_mode_card_image(card_w, card_h, variant="together", hovered=True),
            master=self,
        )

        c = self.canvas
        c.delete("all")
        c.create_image(0, 0, anchor="nw", image=self._bg_tk)

        cx = w // 2

        # Pill kategori kecil elegan di atas judul
        eyebrow_y = int(h * 0.145)
        eye_id = c.create_text(
            cx,
            eyebrow_y,
            text="STUDIO PHOTOBOOTH",
            font=("Segoe UI", max(9, int(10 * scale)), "bold"),
            fill=CYAN,
        )
        eb = c.bbox(eye_id)
        if eb:
            pw = (eb[2] - eb[0]) + int(34 * scale)
            ph = max(28, (eb[3] - eb[1]) + int(12 * scale))
            self._eyebrow_pill_tk = ImageTk.PhotoImage(self._render_eyebrow_pill(pw, ph), master=self)
            pill_id = c.create_image(cx, eyebrow_y, image=self._eyebrow_pill_tk)
            c.tag_lower(pill_id, eye_id)

        # Baris Hero Brand: [Emblem Kamera] FotoSkuy (diukur bbox agar selalu presisi di segala DPI)
        brand_y = int(h * 0.245)
        brand_font = ("Segoe UI", max(26, int(38 * scale)), "bold")
        foto_tmp = c.create_text(0, -200, text="Foto", font=brand_font, anchor="w")
        skuy_tmp = c.create_text(0, -200, text="Skuy", font=brand_font, anchor="w")
        fb = c.bbox(foto_tmp)
        sb = c.bbox(skuy_tmp)
        c.delete(foto_tmp)
        c.delete(skuy_tmp)

        foto_w = (fb[2] - fb[0]) if fb else int(92 * scale)
        skuy_w = (sb[2] - sb[0]) if sb else int(96 * scale)
        logo_gap = int(16 * scale)
        total_brand_w = logo_size + logo_gap + foto_w + skuy_w
        start_x = cx - total_brand_w // 2

        c.create_image(start_x + logo_size // 2, brand_y, image=self._logo_tk)
        text_x = start_x + logo_size + logo_gap
        foto_id = c.create_text(text_x, brand_y, text="Foto", font=brand_font, fill=FG_TEXT, anchor="w")
        c.create_text(text_x + foto_w, brand_y, text="Skuy", font=brand_font, fill=CYAN, anchor="w")

        # Subtitle bersih 1 baris (posisinya mengikuti tinggi aktual hero brand agar anti-tumpuk)
        brand_box = c.bbox(foto_id)
        subtitle_y = (brand_box[3] + max(14, int(18 * scale))) if brand_box else int(h * 0.34)
        sub_id = c.create_text(
            cx,
            subtitle_y,
            text="Abadikan momen terbaikmu — foto sendiri atau bareng teman secara online.",
            font=("Segoe UI", max(10, int(12 * scale))),
            fill=FG_SOFT,
            anchor="n",
        )
        sub_box = c.bbox(sub_id)
        min_cards_top = (sub_box[3] + max(22, int(28 * scale))) if sub_box else int(h * 0.42)

        # Dua kartu mode besar (Solo Studio & Play Together)
        cards_cy = max(int(h * 0.625), min_cards_top + card_h // 2)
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

        pad_x = max(22, int(card_w * 0.09))
        card_top = cards_cy - card_h // 2
        title_top = card_top + int(card_h * 0.405)
        foot_y = card_top + int(card_h * 0.87)
        text_wrap_w = max(180, card_w - 2 * pad_x)
        title_font = ("Segoe UI", max(14, int(17 * scale)), "bold")
        desc_font = ("Segoe UI", max(9, int(10 * scale)))
        foot_font = ("Segoe UI", max(10, int(11 * scale)), "bold")
        arrow_font = ("Segoe UI", max(12, int(14 * scale)), "bold")

        # ── Kartu 1: Solo Studio ──
        self._solo_img_id = c.create_image(
            solo_cx,
            cards_cy,
            image=self._solo_hover_tk if self._solo_hovered else self._solo_normal_tk,
        )
        solo_left = self._solo_rect[0] + pad_x
        solo_right = self._solo_rect[2] - pad_x
        solo_title_id = c.create_text(
            solo_left,
            title_top,
            text="Solo Studio",
            font=title_font,
            fill=FG_TEXT,
            anchor="nw",
        )
        stb = c.bbox(solo_title_id)
        solo_desc_top = (stb[3] + max(6, int(7 * scale))) if stb else (title_top + 28)
        c.create_text(
            solo_left,
            solo_desc_top,
            text="Foto sendiri dengan pilihan template, filter kamera, dan editor stiker.",
            font=desc_font,
            fill=FG_SOFT,
            anchor="nw",
            justify="left",
            width=text_wrap_w,
        )
        c.create_text(
            solo_left,
            foot_y,
            text="Mulai sesi solo",
            font=foot_font,
            fill=BLUE_LIGHT,
            anchor="w",
        )
        c.create_text(
            solo_right,
            foot_y,
            text="→",
            font=arrow_font,
            fill=BLUE_LIGHT,
            anchor="e",
        )

        # ── Kartu 2: Play Together ──
        self._together_img_id = c.create_image(
            together_cx,
            cards_cy,
            image=self._together_hover_tk if self._together_hovered else self._together_normal_tk,
        )
        tog_left = self._together_rect[0] + pad_x
        tog_right = self._together_rect[2] - pad_x
        tog_title_id = c.create_text(
            tog_left,
            title_top,
            text="Play Together",
            font=title_font,
            fill=FG_TEXT,
            anchor="nw",
        )
        ttb = c.bbox(tog_title_id)
        tog_desc_top = (ttb[3] + max(6, int(7 * scale))) if ttb else (title_top + 28)
        c.create_text(
            tog_left,
            tog_desc_top,
            text="Foto bareng teman secara online. Dukung mode Split-2 & 1 Tempat.",
            font=desc_font,
            fill=FG_SOFT,
            anchor="nw",
            justify="left",
            width=text_wrap_w,
        )
        c.create_text(
            tog_left,
            foot_y,
            text="Buat room online",
            font=foot_font,
            fill=CYAN,
            anchor="w",
        )
        c.create_text(
            tog_right,
            foot_y,
            text="→",
            font=arrow_font,
            fill=CYAN,
            anchor="e",
        )

        # Keterangan bawah tenang & minimalis (selalu aman di bawah kartu)
        footer_hint_y = max(int(h * 0.90), cards_cy + card_h // 2 + max(20, int(24 * scale)))
        c.create_text(
            cx,
            min(footer_hint_y, h - 18),
            text="Pilih mode di atas untuk mulai memilih template photobooth",
            font=("Segoe UI", max(9, int(10 * scale))),
            fill=FG_MUTED,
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
