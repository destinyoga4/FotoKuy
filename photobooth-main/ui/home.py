<<<<<<< HEAD
import time
=======
>>>>>>> 2ea9b28ebfcba275ca05cc99dd84fc8ae4f8ea00
import tkinter as tk

import customtkinter as ctk
from PIL import ImageTk

from ui.theme import (
    BG_DARK,
<<<<<<< HEAD
    WELCOME_THEME,
    render_welcome_cta_card,
    render_welcome_hero_scene,
=======
    BLUE_LIGHT,
    CYAN,
    FG_MUTED,
    FG_SOFT,
    FG_TEXT,
    render_brand_camera_icon,
    render_home_background,
    render_mode_card_image,
>>>>>>> 2ea9b28ebfcba275ca05cc99dd84fc8ae4f8ea00
)


class HomePage(ctk.CTkFrame):
<<<<<<< HEAD
    """Welcome screen FotoSkuy sesuai spesifikasi referensi (Baloo 2, ombak organik, kartu glossy + hover 150ms ease-out)."""

    HOVER_LIFT_PX = WELCOME_THEME["card_hover_lift_px"]
    HOVER_DURATION_MS = WELCOME_THEME["card_hover_duration_ms"]
=======
    """Halaman utama FotoSkuy bergaya Studio Photobooth biru yang simpel, elegan, dan nyaman."""
>>>>>>> 2ea9b28ebfcba275ca05cc99dd84fc8ae4f8ea00

    def __init__(self, parent, on_solo=None, on_together=None):
        super().__init__(parent, fg_color=BG_DARK, corner_radius=0)

        self.on_solo = on_solo
        self.on_together = on_together

        self._destroyed = False
        self._resize_after = None
        self._anim_after = None
        self._last_size = (0, 0)
        self._scale = 1.0

        self._bg_tk = None
<<<<<<< HEAD
=======
        self._logo_tk = None
        self._eyebrow_pill_tk = None
>>>>>>> 2ea9b28ebfcba275ca05cc99dd84fc8ae4f8ea00
        self._solo_normal_tk = None
        self._solo_hover_tk = None
        self._together_normal_tk = None
        self._together_hover_tk = None

        self._solo_img_id = None
        self._together_img_id = None
        self._solo_rect = (0, 0, 0, 0)
        self._together_rect = (0, 0, 0, 0)
        self._solo_base_pos = (0, 0)
        self._together_base_pos = (0, 0)

        # State animasi hover 150ms ease-out (0.0 = diam, 1.0 = terangkat penuh 6px)
        self._solo_hovered = False
        self._together_hovered = False
        self._card_anim = {
            "solo": {"val": 0.0, "start": 0.0, "target": 0.0, "t0": 0.0},
            "group": {"val": 0.0, "start": 0.0, "target": 0.0, "t0": 0.0},
        }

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
<<<<<<< HEAD
        self._destroyed = True
        for attr in ("_resize_after", "_anim_after"):
            after_id = getattr(self, attr, None)
            if after_id is not None:
                try:
                    self.after_cancel(after_id)
                except tk.TclError:
                    pass
                setattr(self, attr, None)
=======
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
>>>>>>> 2ea9b28ebfcba275ca05cc99dd84fc8ae4f8ea00

    def _render_scene(self):
        self._resize_after = None
        if self._destroyed:
            return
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

<<<<<<< HEAD
        # 1. Render latar gelombang organik + hero Baloo 2 + dekorasi + pil pertanyaan
        bg_pil, metrics = render_welcome_hero_scene(w, h)
        self._bg_tk = ImageTk.PhotoImage(bg_pil, master=self)

        scale = metrics["scale"]
        self._scale = scale
        card_w = metrics["card_w"]
        card_h = metrics["card_h"]
        cards_cy = metrics["cards_cy"]
        solo_cx = metrics["solo_cx"]
        group_cx = metrics["group_cx"]

        # 2. Render kedua kartu CTA (normal & hover shadow) dengan padding 32px + auto-fit anti-overflow
        solo_n_img, pad_x, pad_top = render_welcome_cta_card(card_w, card_h, scale, variant="solo", hovered=False)
        solo_h_img, _, _ = render_welcome_cta_card(card_w, card_h, scale, variant="solo", hovered=True)
        grp_n_img, _, _ = render_welcome_cta_card(card_w, card_h, scale, variant="group", hovered=False)
        grp_h_img, _, _ = render_welcome_cta_card(card_w, card_h, scale, variant="group", hovered=True)

        self._solo_normal_tk = ImageTk.PhotoImage(solo_n_img, master=self)
        self._solo_hover_tk = ImageTk.PhotoImage(solo_h_img, master=self)
        self._together_normal_tk = ImageTk.PhotoImage(grp_n_img, master=self)
        self._together_hover_tk = ImageTk.PhotoImage(grp_h_img, master=self)
=======
        scale = max(0.72, min(1.16, min(w / 1200.0, h / 720.0)))

        # 1. Latar Studio Biru Elegan
        self._bg_tk = ImageTk.PhotoImage(render_home_background(w, h), master=self)

        # 2. Emblem lensa geometris minimalis
        logo_size = max(40, int(52 * scale))
        self._logo_tk = ImageTk.PhotoImage(render_brand_camera_icon(logo_size), master=self)

        # 3. Dua kartu mode biru studio yang proporsional dan lapang
        card_w = max(270, min(392, int(358 * scale)))
        card_h = max(198, min(262, int(236 * scale)))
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
        brand_y = int(h * 0.255)
        brand_font = ("Segoe UI", max(28, int(42 * scale)), "bold")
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
        c.create_text(text_x, brand_y, text="Foto", font=brand_font, fill=FG_TEXT, anchor="w")
        c.create_text(text_x + foto_w, brand_y, text="Skuy", font=brand_font, fill=CYAN, anchor="w")

        # Subtitle bersih 1 baris
        c.create_text(
            cx,
            int(h * 0.345),
            text="Abadikan momen terbaikmu — foto sendiri atau bareng teman secara online.",
            font=("Segoe UI", max(11, int(13 * scale))),
            fill=FG_SOFT,
        )

        # Dua kartu mode besar (Solo Studio & Play Together)
        cards_cy = int(h * 0.625)
        solo_cx = cx - (card_w // 2 + card_gap // 2)
        together_cx = cx + (card_w // 2 + card_gap // 2)
>>>>>>> 2ea9b28ebfcba275ca05cc99dd84fc8ae4f8ea00

        self._solo_rect = (
            solo_cx - card_w // 2,
            cards_cy - card_h // 2,
            solo_cx + card_w // 2,
            cards_cy + card_h // 2,
        )
        self._together_rect = (
            group_cx - card_w // 2,
            cards_cy - card_h // 2,
            group_cx + card_w // 2,
            cards_cy + card_h // 2,
        )

<<<<<<< HEAD
        # Anchor nw dikompensasi pad_x & pad_top bayangan agar tepi kartu tepat di rect
        self._solo_base_pos = (self._solo_rect[0] - pad_x, self._solo_rect[1] - pad_top)
        self._together_base_pos = (self._together_rect[0] - pad_x, self._together_rect[1] - pad_top)

        self._solo_hovered = False
        self._together_hovered = False
        for key in ("solo", "group"):
            self._card_anim[key] = {"val": 0.0, "start": 0.0, "target": 0.0, "t0": 0.0}

        c = self.canvas
        c.delete("all")
        c.create_image(0, 0, anchor="nw", image=self._bg_tk)
        self._solo_img_id = c.create_image(
            self._solo_base_pos[0],
            self._solo_base_pos[1],
            anchor="nw",
            image=self._solo_normal_tk,
        )
        self._together_img_id = c.create_image(
            self._together_base_pos[0],
            self._together_base_pos[1],
            anchor="nw",
            image=self._together_normal_tk,
=======
        pad_x = max(22, int(card_w * 0.09))
        title_y = cards_cy - card_h // 2 + int(card_h * 0.48)
        desc_y = cards_cy - card_h // 2 + int(card_h * 0.61)
        foot_y = cards_cy - card_h // 2 + int(card_h * 0.87)

        # ── Kartu 1: Solo Studio ──
        self._solo_img_id = c.create_image(
            solo_cx,
            cards_cy,
            image=self._solo_hover_tk if self._solo_hovered else self._solo_normal_tk,
        )
        solo_left = self._solo_rect[0] + pad_x
        solo_right = self._solo_rect[2] - pad_x
        c.create_text(
            solo_left,
            title_y,
            text="Solo Studio",
            font=("Segoe UI", max(16, int(20 * scale)), "bold"),
            fill=FG_TEXT,
            anchor="w",
        )
        c.create_text(
            solo_left,
            desc_y,
            text="Foto sendiri dengan pilihan template,\nfilter kamera, dan editor stiker.",
            font=("Segoe UI", max(9, int(11 * scale))),
            fill=FG_SOFT,
            anchor="w",
            justify="left",
        )
        c.create_text(
            solo_left,
            foot_y,
            text="Mulai sesi solo",
            font=("Segoe UI", max(10, int(11 * scale)), "bold"),
            fill=BLUE_LIGHT,
            anchor="w",
        )
        c.create_text(
            solo_right,
            foot_y,
            text="→",
            font=("Segoe UI", max(12, int(14 * scale)), "bold"),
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
        c.create_text(
            tog_left,
            title_y,
            text="Play Together",
            font=("Segoe UI", max(16, int(20 * scale)), "bold"),
            fill=FG_TEXT,
            anchor="w",
        )
        c.create_text(
            tog_left,
            desc_y,
            text="Foto bareng teman secara online.\nDukung mode Split-2 & 1 Tempat.",
            font=("Segoe UI", max(9, int(11 * scale))),
            fill=FG_SOFT,
            anchor="w",
            justify="left",
        )
        c.create_text(
            tog_left,
            foot_y,
            text="Buat room online",
            font=("Segoe UI", max(10, int(11 * scale)), "bold"),
            fill=CYAN,
            anchor="w",
        )
        c.create_text(
            tog_right,
            foot_y,
            text="→",
            font=("Segoe UI", max(12, int(14 * scale)), "bold"),
            fill=CYAN,
            anchor="e",
        )

        # Keterangan bawah tenang & minimalis
        c.create_text(
            cx,
            int(h * 0.895),
            text="Pilih mode di atas untuk mulai memilih template photobooth",
            font=("Segoe UI", max(9, int(10 * scale))),
            fill=FG_MUTED,
>>>>>>> 2ea9b28ebfcba275ca05cc99dd84fc8ae4f8ea00
        )

    @staticmethod
    def _point_in_rect(x: int, y: int, rect: tuple[int, int, int, int]) -> bool:
        return rect[0] <= x <= rect[2] and rect[1] <= y <= rect[3]

    def _start_hover_anim(self, card_key: str, active: bool):
        st = self._card_anim[card_key]
        target = 1.0 if active else 0.0
        if st["target"] == target:
            return
        st["start"] = st["val"]
        st["target"] = target
        st["t0"] = time.perf_counter()
        self._tick_hover_anim()

    def _tick_hover_anim(self):
        self._anim_after = None
        if self._destroyed:
            return
        try:
            if not self.canvas.winfo_exists():
                return
        except tk.TclError:
            return

        now = time.perf_counter()
        dur_s = max(0.01, self.HOVER_DURATION_MS / 1000.0)
        lift_px = max(3.0, self.HOVER_LIFT_PX * max(0.75, self._scale))
        still_running = False

        for key, img_id, base_pos in (
            ("solo", self._solo_img_id, self._solo_base_pos),
            ("group", self._together_img_id, self._together_base_pos),
        ):
            st = self._card_anim[key]
            if st["val"] != st["target"]:
                elapsed = now - st["t0"]
                t = min(1.0, max(0.0, elapsed / dur_s))
                # Cubic ease-out: 1 - (1 - t)^3
                eased = 1.0 - (1.0 - t) ** 3
                st["val"] = st["start"] + (st["target"] - st["start"]) * eased
                if t < 1.0:
                    still_running = True
                else:
                    st["val"] = st["target"]
            if img_id is not None:
                dy = -lift_px * st["val"]
                self.canvas.coords(img_id, base_pos[0], base_pos[1] + dy)

        if still_running:
            self._anim_after = self.after(15, self._tick_hover_anim)

    def _set_hover_state(self, solo: bool, together: bool):
        if solo != self._solo_hovered:
            self._solo_hovered = solo
            if self._solo_img_id is not None:
                self.canvas.itemconfigure(
                    self._solo_img_id,
                    image=self._solo_hover_tk if solo else self._solo_normal_tk,
                )
            self._start_hover_anim("solo", solo)

        if together != self._together_hovered:
            self._together_hovered = together
            if self._together_img_id is not None:
                self.canvas.itemconfigure(
                    self._together_img_id,
                    image=self._together_hover_tk if together else self._together_normal_tk,
                )
            self._start_hover_anim("group", together)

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
