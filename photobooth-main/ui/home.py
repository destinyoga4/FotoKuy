import time
import tkinter as tk

import customtkinter as ctk
from PIL import ImageTk

from ui.theme import (
    BG_DARK,
    WELCOME_THEME,
    render_welcome_cta_card,
    render_welcome_hero_scene,
)


class HomePage(ctk.CTkFrame):
    """Welcome screen FotoSkuy sesuai spesifikasi referensi (Baloo 2, ombak organik, kartu glossy + hover 150ms ease-out)."""

    HOVER_LIFT_PX = WELCOME_THEME["card_hover_lift_px"]
    HOVER_DURATION_MS = WELCOME_THEME["card_hover_duration_ms"]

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
        self._destroyed = True
        for attr in ("_resize_after", "_anim_after"):
            after_id = getattr(self, attr, None)
            if after_id is not None:
                try:
                    self.after_cancel(after_id)
                except tk.TclError:
                    pass
                setattr(self, attr, None)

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
